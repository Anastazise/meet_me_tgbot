from __future__ import annotations

from datetime import date, timedelta
from itertools import islice

from aiogram import F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from database import Database, SLOT_NAMES
from handlers.start import join_keyboard


router = Router(name="calendar")
GROUP_TYPES = ("group", "supergroup")
JOIN_REQUIRED = "Сначала вступите в группу."
CALENDAR_PROMPT = "Выберите дату:"


def calendar_keyboard(chat_id: int) -> InlineKeyboardMarkup:
    today = date.today()
    buttons = [
        [
            InlineKeyboardButton(
                text=day.strftime("%d.%m (%a)"),
                callback_data=f"day:{chat_id}:{day.isoformat()}",
            )
        ]
        for day in (today + timedelta(days=offset) for offset in range(14))
    ]
    buttons.append(
        [
            InlineKeyboardButton(
                text="Показать общие свободные слоты",
                callback_data=f"common:{chat_id}",
            )
        ]
    )
    buttons.extend(join_keyboard(chat_id, None).inline_keyboard)
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def day_keyboard(chat_id: int, day: date) -> InlineKeyboardMarkup:
    buttons = [
        [
            InlineKeyboardButton(
                text=slot_label,
                callback_data=f"slot:{chat_id}:{day.isoformat()}:{slot_id}",
            )
        ]
        for slot_id, slot_label in SLOT_NAMES.items()
    ]
    buttons.append(
        [
            InlineKeyboardButton(
                text="Назад к датам",
                callback_data=f"calendar:{chat_id}",
            )
        ]
    )
    buttons.extend(join_keyboard(chat_id, None).inline_keyboard)
    return InlineKeyboardMarkup(inline_keyboard=buttons)


async def group_callback(
    callback: CallbackQuery, action: str, argument_count: int = 0
) -> tuple[Message, list[str]] | None:
    message = callback.message
    parts = (callback.data or "").split(":")
    if (
        not isinstance(message, Message)
        or message.chat.type not in GROUP_TYPES
        or len(parts) != argument_count + 2
        or parts[:2] != [action, str(message.chat.id)]
    ):
        await callback.answer("Эта кнопка недоступна.", show_alert=True)
        return None
    return message, parts[2:]


def calendar_day(value: str) -> date | None:
    try:
        day = date.fromisoformat(value)
    except ValueError:
        return None
    today = date.today()
    if day.isoformat() != value or not today <= day <= today + timedelta(days=29):
        return None
    return day


async def edit_group_message(
    message: Message, text: str, keyboard: InlineKeyboardMarkup
) -> None:
    try:
        await message.edit_text(text, reply_markup=keyboard)
    except TelegramBadRequest as error:
        if "message is not modified" not in error.message:
            raise


@router.callback_query(F.data.regexp(r"^join(?::|$)"))
async def join_group(callback: CallbackQuery, db: Database) -> None:
    context = await group_callback(callback, "join")
    if context is None:
        return
    message, _ = context
    chat_id = message.chat.id
    user = callback.from_user
    name = user.full_name or user.username or str(user.id)
    await db.join_team(chat_id, user.id, name)
    await callback.answer("Вы вступили в группу!")


@router.message(Command("calendar"))
async def show_calendar(message: Message, db: Database) -> None:
    if message.chat.type not in GROUP_TYPES:
        await message.answer("Эту команду нужно использовать в групповом чате.")
        return

    await db.ensure_team(message.chat.id, message.chat.title or "Группа")
    await message.answer(
        CALENDAR_PROMPT,
        reply_markup=calendar_keyboard(message.chat.id),
    )


@router.callback_query(F.data.regexp(r"^calendar(?::|$)"))
async def back_to_calendar(callback: CallbackQuery, db: Database) -> None:
    context = await group_callback(callback, "calendar")
    if context is None:
        return
    message, _ = context
    chat_id = message.chat.id
    if not await db.is_member(chat_id, callback.from_user.id):
        await callback.answer(JOIN_REQUIRED, show_alert=True)
        return
    await edit_group_message(message, CALENDAR_PROMPT, calendar_keyboard(chat_id))
    await callback.answer()


@router.callback_query(F.data.regexp(r"^day(?::|$)"))
async def show_day(callback: CallbackQuery, db: Database) -> None:
    context = await group_callback(callback, "day", 1)
    if context is None:
        return
    message, (day_text,) = context
    day = calendar_day(day_text)
    if day is None:
        await callback.answer("Эта дата недоступна.", show_alert=True)
        return
    chat_id = message.chat.id
    user_id = callback.from_user.id
    if not await db.is_member(chat_id, user_id):
        await callback.answer(JOIN_REQUIRED, show_alert=True)
        return

    selected = await db.member_slots(chat_id, user_id, day)
    labels = [label for slot, label in SLOT_NAMES.items() if slot in selected]
    marks = f"Ваши отметки: {', '.join(labels)}" if labels else "У вас пока нет отметок."
    await edit_group_message(
        message,
        f"{day.strftime('%d.%m.%Y')} — выберите временной слот:",
        day_keyboard(chat_id, day),
    )
    await callback.answer(marks, show_alert=True)


@router.callback_query(F.data.regexp(r"^slot(?::|$)"))
async def toggle_slot(callback: CallbackQuery, db: Database) -> None:
    context = await group_callback(callback, "slot", 2)
    if context is None:
        return
    message, (day_text, slot) = context
    day = calendar_day(day_text)
    if day is None or slot not in SLOT_NAMES:
        await callback.answer("Этот временной слот недоступен.", show_alert=True)
        return
    chat_id = message.chat.id
    user_id = callback.from_user.id
    if not await db.is_member(chat_id, user_id):
        await callback.answer(JOIN_REQUIRED, show_alert=True)
        return

    try:
        is_free = await db.toggle_slot(chat_id, user_id, day, slot)
    except LookupError:
        await callback.answer(JOIN_REQUIRED, show_alert=True)
        return
    await callback.answer(
        "Отмечено свободным" if is_free else "Отметка снята",
        show_alert=True,
    )


@router.callback_query(F.data.regexp(r"^common(?::|$)"))
async def show_common(callback: CallbackQuery, db: Database) -> None:
    context = await group_callback(callback, "common")
    if context is None:
        return
    message, _ = context
    chat_id = message.chat.id
    today = date.today()
    calendar = await db.calendar_data(
        chat_id, callback.from_user.id, today, today + timedelta(days=29)
    )
    if calendar is None:
        await callback.answer(JOIN_REQUIRED, show_alert=True)
        return

    common = calendar["common"]
    text = "Общих свободных слотов пока нет."
    if len(calendar["members"]) == 1:
        if common:
            ranges = (
                f"{date.fromisoformat(day):%d.%m} {interval['start']}–{interval['end']}"
                for day, intervals in sorted(common.items())
                for interval in intervals
            )
            text = "Ваши отметки:\n" + "\n".join(islice(ranges, 3))
        await callback.answer(
            f"{text}\nПолный календарь доступен в мини-приложении.", show_alert=True
        )
        return
    if common:
        lines = ["Общие свободные слоты:"]
        for day, ranges in sorted(common.items()):
            labels = ", ".join(f"{interval['start']}–{interval['end']}" for interval in ranges)
            day_label = date.fromisoformat(day).strftime("%d.%m.%Y")
            lines.append(f"• {day_label}: {labels}")
        text = "\n".join(lines)
        if len(text) > 4096:
            more = "\n… Полный список доступен в мини-приложении."
            text = text[:4096 - len(more)].rsplit("\n", 1)[0] + more

    await edit_group_message(message, text, calendar_keyboard(chat_id))
    await callback.answer()
