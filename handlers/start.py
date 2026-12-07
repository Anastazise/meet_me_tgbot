from aiogram import Router
from aiogram.types import ChatMemberUpdated, InlineKeyboardButton, InlineKeyboardMarkup

from database import Database


router = Router(name="start")


def join_keyboard(chat_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="Вступить в группу",
                    callback_data=f"join:{chat_id}",
                )
            ]
        ]
    )


@router.my_chat_member()
async def bot_added(event: ChatMemberUpdated, db: Database) -> None:
    if event.chat.type not in ("group", "supergroup"):
        return
    if event.new_chat_member.status not in ("member", "administrator"):
        return

    await db.ensure_team(event.chat.id, event.chat.title or "Группа")
    await event.bot.send_message(
        event.chat.id,
        "Привет! Я помогу выбрать время встречи.\n\n"
        "Нажмите кнопку ниже, чтобы вступить в календарь.",
        reply_markup=join_keyboard(event.chat.id),
    )
