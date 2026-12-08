from urllib.parse import quote
from typing import Optional

from aiogram import Router
from aiogram.filters import CommandStart
from aiogram.types import (
    ChatMemberUpdated,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
    WebAppInfo,
)

from config import Settings
from database import Database


router = Router(name="start")


def join_keyboard(
    chat_id: int,
    invite_url: Optional[str],
) -> InlineKeyboardMarkup:
    buttons = [
        InlineKeyboardButton(
            text="Вступить в группу",
            callback_data=f"join:{chat_id}",
        )
    ]
    if invite_url:
        buttons.append(
            InlineKeyboardButton(
                text="Открыть календарь",
                url=invite_url,
            )
        )
    return InlineKeyboardMarkup(
        inline_keyboard=[buttons]
    )


@router.my_chat_member()
async def bot_added(event: ChatMemberUpdated, db: Database) -> None:
    if event.chat.type not in ("group", "supergroup"):
        return
    if event.new_chat_member.status not in ("member", "administrator"):
        return

    await db.ensure_team(event.chat.id, event.chat.title or "Группа")
    invite_token = await db.create_invite(event.chat.id)
    bot_info = await event.bot.get_me()
    invite_url = (
        f"https://t.me/{bot_info.username}?start=join_{invite_token}"
        if bot_info.username
        else None
    )
    await event.bot.send_message(
        event.chat.id,
        "Привет! Я помогу выбрать время встречи.\n\n"
        "Вступите в группу и откройте календарь в приложении.",
        reply_markup=join_keyboard(event.chat.id, invite_url),
    )


@router.message(CommandStart())
async def start_private(
    message: Message,
    settings: Settings,
) -> None:
    if message.chat.type != "private":
        return
    if not settings.webapp_url:
        await message.answer(
            "Веб-приложение пока не настроено. "
            "Укажите WEBAPP_URL в файле .env."
        )
        return

    text = message.text or ""
    command_parts = text.split(maxsplit=1)
    payload = command_parts[1] if len(command_parts) > 1 else ""
    invite_token = payload.removeprefix("join_") if payload.startswith("join_") else ""
    app_url = settings.webapp_url
    if invite_token:
        separator = "&" if "?" in app_url else "?"
        app_url = f"{app_url}{separator}invite={quote(invite_token, safe='')}"

    await message.answer(
        "Откройте приложение, чтобы выбрать группу и отметить свободное время.",
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text="Открыть календарь",
                        web_app=WebAppInfo(url=app_url),
                    )
                ]
            ]
        ),
    )
