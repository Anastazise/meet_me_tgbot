import unittest
from datetime import date, timedelta
from itertools import count
from unittest.mock import AsyncMock, MagicMock, patch
from urllib.parse import parse_qs, urlsplit

import asyncpg
from aiogram import Bot
from aiogram.client.session.base import BaseSession
from aiogram.exceptions import TelegramBadRequest, TelegramNetworkError
from aiogram.methods import AnswerCallbackQuery, EditMessageText, GetMe, SendMessage
from aiogram.types import Update, User

from bot import create_dispatcher, main
from config import Settings
from database import Database


CHAT_ID = -10012345
USER = {"id": 789, "is_bot": False, "first_name": "Test"}
SETTINGS = Settings(
    bot_token="123456:TEST",
    database_url="postgresql://example.invalid/test",
    webapp_url="https://example.invalid/app?theme=dark&invite=old#calendar",
    sqlite_migration_path="",
)


class TelegramStub(BaseSession):
    def __init__(self) -> None:
        super().__init__()
        self.calls = []
        self.failure = None

    async def close(self) -> None:
        pass

    async def make_request(self, bot, method, timeout=None):
        self.calls.append(method)
        if self.failure is not None and isinstance(method, self.failure[0]):
            _, exception, text = self.failure
            self.failure = None
            raise exception(method=method, message=text)
        if isinstance(method, GetMe):
            return User(id=bot.id, is_bot=True, first_name="Test Bot", username="test_bot")
        return True

    async def stream_content(self, *args, **kwargs):
        raise AssertionError("Unexpected download")


class BotTests(unittest.IsolatedAsyncioTestCase):
    dispatcher = None
    update_ids = count(1)

    async def asyncSetUp(self) -> None:
        if self.dispatcher is None:
            type(self).dispatcher = create_dispatcher(AsyncMock(spec=Database), SETTINGS)
        self.db = AsyncMock(spec=Database)
        self.db.is_member.return_value = True
        self.db.member_slots.return_value = {"morning"}
        self.telegram = TelegramStub()
        self.bot = Bot(SETTINGS.bot_token, session=self.telegram)

    def message(self, *, text="Календарь", private=False):
        chat = {"id": USER["id"], "type": "private"} if private else {
            "id": CHAT_ID,
            "type": "supergroup",
            "title": "Test group",
        }
        return {"message_id": 1, "date": 1700000000, "chat": chat, "from": USER, "text": text}

    def callback(self, data, *, message=None):
        return Update.model_validate({
            "update_id": next(self.update_ids),
            "callback_query": {
                "id": "test-query",
                "from": USER,
                "chat_instance": "test-chat",
                "message": self.message() if message is None else message,
                "data": data,
            },
        })

    async def feed(self, update):
        await self.dispatcher.feed_update(self.bot, update, db=self.db)

    def last_alert(self):
        alert = self.telegram.calls[-1]
        self.assertIsInstance(alert, AnswerCallbackQuery)
        self.assertTrue(alert.show_alert)
        return alert.text

    async def test_group_calendar_has_explicit_join_and_legacy_navigation(self):
        await self.feed(Update.model_validate({
            "update_id": next(self.update_ids),
            "message": self.message(text="/calendar"),
        }))
        self.db.ensure_team.assert_awaited_once_with(CHAT_ID, "Test group")
        self.db.join_team.assert_not_awaited()
        outgoing = self.telegram.calls[-1]
        self.assertIsInstance(outgoing, SendMessage)
        keys = [button.callback_data for row in outgoing.reply_markup.inline_keyboard for button in row]
        self.assertIn(f"join:{CHAT_ID}", keys)
        self.assertIn(f"common:{CHAT_ID}", keys)
        self.assertIn(f"day:{CHAT_ID}:{date.today().isoformat()}", keys)

        await self.feed(self.callback(f"join:{CHAT_ID}"))
        self.db.join_team.assert_awaited_once_with(CHAT_ID, USER["id"], "Test")
        await self.feed(self.callback(f"calendar:{CHAT_ID}"))
        self.assertIsInstance(self.telegram.calls[-2], EditMessageText)
        self.assertEqual(self.telegram.calls[-2].text, "Выберите дату:")

    async def test_day_keeps_standard_buttons_and_only_alert_contains_marks(self):
        day = date.today()
        await self.feed(self.callback(f"day:{CHAT_ID}:{day.isoformat()}"))
        self.db.member_slots.assert_awaited_once_with(CHAT_ID, USER["id"], day)
        self.assertEqual(self.last_alert(), "Ваши отметки: 09:00–12:00")
        edit = self.telegram.calls[-2]
        self.assertIsInstance(edit, EditMessageText)
        buttons = [button for row in edit.reply_markup.inline_keyboard for button in row]
        self.assertTrue(all("✅" not in button.text for button in buttons))
        self.assertIn(f"slot:{CHAT_ID}:{day.isoformat()}:morning", [b.callback_data for b in buttons])

    async def test_slot_requires_membership_and_repeat_update_does_not_toggle_again(self):
        day = date.today()
        data = f"slot:{CHAT_ID}:{day.isoformat()}:morning"
        self.db.is_member.return_value = False
        await self.feed(self.callback(data))
        self.assertIn("вступите", self.last_alert())
        self.db.toggle_slot.assert_not_awaited()
        self.db.join_team.assert_not_awaited()

        self.db.is_member.return_value = True
        self.db.toggle_slot.side_effect = [True, False]
        update = self.callback(data)
        await self.feed(update)
        await self.feed(update)
        self.assertEqual(self.last_alert(), "Отмечено свободным")
        self.db.toggle_slot.assert_awaited_once_with(CHAT_ID, USER["id"], day, "morning")
        await self.feed(self.callback(data))
        self.assertEqual(self.last_alert(), "Отметка снята")
        self.assertTrue(all(isinstance(call, AnswerCallbackQuery) for call in self.telegram.calls))

    async def test_malformed_wrong_group_private_and_stale_callbacks_do_not_access_db(self):
        for data in (
            "join",
            "join:abc",
            f"join:{CHAT_ID}:extra",
            "common:-999",
            f"day:{CHAT_ID}:invalid",
            f"day:{CHAT_ID}:{(date.today() - timedelta(days=1)).isoformat()}",
            f"slot:{CHAT_ID}:{date.today().isoformat()}:unknown",
        ):
            with self.subTest(data=data):
                await self.feed(self.callback(data))
                self.last_alert()

        await self.feed(self.callback(f"calendar:{CHAT_ID}", message=self.message(private=True)))
        self.last_alert()
        await self.feed(self.callback(f"join:{CHAT_ID}", message={
            "chat": {"id": CHAT_ID, "type": "supergroup"},
            "message_id": 42,
            "date": 0,
        }))
        self.last_alert()
        self.assertEqual(self.db.mock_calls, [])

    async def test_common_uses_calendar_window_and_renders_custom_intervals(self):
        today = date.today()
        self.db.calendar_data.return_value = {
            "common": {today.isoformat(): [{"start": "10:13", "end": "11:27"}]},
            "days": {"private": "do not show"},
            "members": [USER, {"id": 7890}],
        }
        await self.feed(self.callback(f"common:{CHAT_ID}"))
        self.db.calendar_data.assert_awaited_once_with(
            CHAT_ID, USER["id"], today, today + timedelta(days=29)
        )
        self.assertIn("10:13–11:27", self.telegram.calls[-2].text)
        self.assertNotIn("do not show", self.telegram.calls[-2].text)

        self.telegram.failure = (EditMessageText, TelegramBadRequest, "message is not modified")
        await self.feed(self.callback(f"common:{CHAT_ID}"))
        self.assertIsInstance(self.telegram.calls[-1], AnswerCallbackQuery)
        self.assertIsNone(self.telegram.calls[-1].text)

        self.db.calendar_data.return_value = None
        await self.feed(self.callback(f"common:{CHAT_ID}"))
        self.assertIn("вступите", self.last_alert())

    async def test_only_member_sees_a_preview_of_common_time_in_an_alert(self):
        self.db.calendar_data.return_value = {
            "common": {date.today().isoformat(): [
                {"start": "10:13", "end": "11:27"},
                {"start": "12:02", "end": "13:45"},
                {"start": "14:00", "end": "15:00"},
                {"start": "17:33", "end": "18:42"},
            ]},
            "members": [USER],
        }
        await self.feed(self.callback(f"common:{CHAT_ID}"))
        self.assertEqual(len(self.telegram.calls), 1)
        alert = self.last_alert()
        self.assertIn("10:13–11:27", alert)
        self.assertIn("мини-приложении", alert)
        self.assertNotIn("17:33–18:42", alert)
        self.assertLessEqual(len(alert), 200)

    async def test_private_start_preserves_url_query_and_fragment(self):
        await self.feed(Update.model_validate({
            "update_id": next(self.update_ids),
            "message": self.message(text="/start join_abc%+_123", private=True),
        }))
        outgoing = self.telegram.calls[-1]
        self.assertIsInstance(outgoing, SendMessage)
        url = urlsplit(outgoing.reply_markup.inline_keyboard[0][0].web_app.url)
        self.assertEqual(url.path, "/app")
        self.assertEqual(url.fragment, "calendar")
        self.assertEqual(parse_qs(url.query), {"theme": ["dark"], "invite": ["abc%+_123"]})

    async def test_bot_added_sends_deep_link_once_and_promotion_keeps_existing_invite(self):
        self.db.create_invite.return_value = "sample_invite"
        bot_user = {"id": self.bot.id, "is_bot": True, "first_name": "Test Bot"}
        member = {"user": bot_user, "status": "member"}

        def membership(old, new):
            return Update.model_validate({
                "update_id": next(self.update_ids),
                "my_chat_member": {
                    "chat": self.message()["chat"], "from": USER, "date": 1700000000,
                    "old_chat_member": old, "new_chat_member": new,
                },
            })

        update = membership({"user": bot_user, "status": "left"}, member)
        await self.feed(update)
        await self.feed(update)
        admin = {
            "user": bot_user,
            "status": "administrator",
            "can_be_edited": False,
            "is_anonymous": False,
            "can_manage_chat": True,
            "can_delete_messages": True,
            "can_manage_video_chats": True,
            "can_restrict_members": True,
            "can_promote_members": True,
            "can_change_info": True,
            "can_invite_users": True,
            "can_post_stories": True,
            "can_edit_stories": True,
            "can_delete_stories": True,
        }
        await self.feed(membership(member, admin))
        await self.feed(membership(admin, member))
        await self.feed(membership(member, {"user": bot_user, "status": "left"}))
        self.db.create_invite.assert_awaited_once_with(CHAT_ID)
        self.assertEqual([type(call) for call in self.telegram.calls], [GetMe, SendMessage])
        self.assertEqual(
            self.telegram.calls[-1].reply_markup.inline_keyboard[0][1].url,
            "https://t.me/test_bot?start=join_sample_invite",
        )

    async def test_db_and_telegram_failures_use_private_callback_feedback(self):
        self.db.calendar_data.side_effect = asyncpg.PostgresError("database internals")
        with self.assertLogs("bot", "WARNING") as logs:
            await self.feed(self.callback(f"common:{CHAT_ID}"))
        self.assertIn("временно недоступен", self.last_alert())
        self.assertNotIn("database internals", " ".join(logs.output))

        self.db.calendar_data.side_effect = None
        self.db.calendar_data.return_value = {"common": {}, "members": [USER, {"id": 7890}]}
        self.telegram.failure = (EditMessageText, TelegramNetworkError, "network internals")
        with self.assertLogs("bot", "WARNING") as logs:
            await self.feed(self.callback(f"common:{CHAT_ID}"))
        self.assertIn("временно недоступен", self.last_alert())
        self.assertNotIn("network internals", " ".join(logs.output))

    async def test_polling_preserves_pending_updates(self):
        fake_db = AsyncMock(spec=Database)
        fake_dispatcher = MagicMock(start_polling=AsyncMock())
        fake_bot = AsyncMock(spec=Bot)
        fake_bot.__aenter__.return_value = fake_bot
        with patch("bot.load_settings", return_value=SETTINGS), patch(
            "bot.Database", return_value=fake_db
        ), patch("bot.create_dispatcher", return_value=fake_dispatcher), patch(
            "bot.Bot", return_value=fake_bot
        ), patch(
            "bot.logging.basicConfig"
        ):
            await main()

        fake_bot.delete_webhook.assert_awaited_once_with(drop_pending_updates=False)
        fake_dispatcher.start_polling.assert_awaited_once_with(
            fake_bot, handle_as_tasks=False, close_bot_session=False
        )
        fake_db.close.assert_awaited_once()
