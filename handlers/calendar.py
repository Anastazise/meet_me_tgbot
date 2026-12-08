from datetime import date, timedelta

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from database import Database, SLOT_NAMES


router = Router(name="calendar")


def calendar_keyboard(chat_id: int) -> InlineKeyboardMarkup:
    today = date.today()
    buttons = []
    for offset in range(14):
        day = today + timedelta(days=offset)
        buttons.append(
            [
                InlineKeyboardButton(
                    text=day.strftime("%d.%m (%a)"),
                    callback_data=f"day:{chat_id}:{day.isoformat()}",
                )
            ]
        )
    buttons.append(
        [
            InlineKeyboardButton(
                text="Показать общие свободные слоты",
                callback_data=f"common:{chat_id}",
            )
        ]
    )
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def day_keyboard(
    chat_id: int,
    day: date,
    selected_slots: set[str],
) -> InlineKeyboardMarkup:
    buttons = []
    for slot_id, slot_label in SLOT_NAMES.items():
        mark = "✅ " if slot_id in selected_slots else ""
        buttons.append(
            [
                InlineKeyboardButton(
                    text=f"{mark}{slot_label}",
                    callback_data=f"slot:{chat_id}:{day.isoformat()}:{slot_id}",
                )
            ]
        )
    buttons.append(
        [
            InlineKeyboardButton(
                text="Назад к датам",
                callback_data=f"calendar:{chat_id}",
            )
        ]
    )
    return InlineKeyboardMarkup(inline_keyboard=buttons)


@router.callback_query(F.data.startswith("join:"))
async def join_group(callback: CallbackQuery, db: Database) -> None:
    chat_id = int(callback.data.split(":", 1)[1])
    user = callback.from_user
    name = user.full_name or user.username or str(user.id)
    await db.join_team(chat_id, user.id, name)
    await callback.answer("Вы вступили в группу!")


@router.message(Command("calendar"))
async def show_calendar(message: Message, db: Database) -> None:
    if message.chat.type not in ("group", "supergroup"):
        await message.answer("Эту команду нужно использовать в групповом чате.")
        return

    await db.ensure_team(message.chat.id, message.chat.title or "Группа")
    await message.answer(
        "Выберите дату:",
        reply_markup=calendar_keyboard(message.chat.id),
    )


@router.callback_query(F.data.startswith("calendar:"))
async def back_to_calendar(callback: CallbackQuery) -> None:
    chat_id = int(callback.data.split(":", 1)[1])
    await callback.message.edit_text(
        "Выберите дату:",
        reply_markup=calendar_keyboard(chat_id),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("day:"))
async def show_day(callback: CallbackQuery, db: Database) -> None:
    _, chat_id_text, day_text = callback.data.split(":")
    chat_id = int(chat_id_text)
    day = date.fromisoformat(day_text)

    selected = await db.member_slots(chat_id, callback.from_user.id, day)
    await callback.message.edit_text(
        f"{day.strftime('%d.%m.%Y')} — отметьте свободные временные слоты:",
        reply_markup=day_keyboard(chat_id, day, selected),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("slot:"))
async def toggle_slot(callback: CallbackQuery, db: Database) -> None:
    _, chat_id_text, day_text, slot = callback.data.split(":")
    chat_id = int(chat_id_text)
    day = date.fromisoformat(day_text)

    name = callback.from_user.full_name or callback.from_user.username or str(
        callback.from_user.id
    )
    await db.join_team(chat_id, callback.from_user.id, name)

    is_free = await db.toggle_slot(
        chat_id,
        callback.from_user.id,
        day,
        slot,
    )
    selected = await db.member_slots(chat_id, callback.from_user.id, day)
    await callback.message.edit_reply_markup(
        reply_markup=day_keyboard(chat_id, day, selected),
    )
    await callback.answer("Отмечено свободным" if is_free else "Отметка снята")


@router.callback_query(F.data.startswith("common:"))
async def show_common(callback: CallbackQuery, db: Database) -> None:
    chat_id = int(callback.data.split(":", 1)[1])
    common = await db.common_slots(chat_id)

    if not common:
        text = "Общих свободных слотов пока нет."
    else:
        grouped: dict[date, list[str]] = {}
        for day, slot in common:
            grouped.setdefault(day, []).append(slot)

        lines = ["Общие свободные слоты:"]
        for day in sorted(grouped):
            slot_labels = ", ".join(
                SLOT_NAMES[slot] for slot in grouped[day]
            )
            lines.append(f"• {day.strftime('%d.%m.%Y')}: {slot_labels}")
        text = "\n".join(lines)

    await callback.message.edit_text(
        text,
        reply_markup=calendar_keyboard(chat_id),
    )
    await callback.answer()
