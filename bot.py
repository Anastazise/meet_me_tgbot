import asyncio
import logging
from collections import OrderedDict

import asyncpg
from aiogram import BaseMiddleware, Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.exceptions import TelegramAPIError
from aiogram.filters import ExceptionTypeFilter
from aiogram.types import ErrorEvent, Update

from config import Settings, load_settings
from database import Database
from handlers.calendar import router as calendar_router
from handlers.start import router as start_router


logger = logging.getLogger(__name__)


class RecentUpdates(BaseMiddleware):
    def __init__(self) -> None:
        self.seen: OrderedDict[int, None] = OrderedDict()

    async def __call__(self, handler, event: Update, data):
        if event.update_id in self.seen:
            return None
        self.seen[event.update_id] = None
        if len(self.seen) > 1024:
            self.seen.popitem(last=False)
        return await handler(event, data)


async def handle_service_error(event: ErrorEvent) -> None:
    logger.warning("Update failed: %s", type(event.exception).__name__)
    text = "Сервис временно недоступен. Попробуйте ещё раз."
    try:
        if event.update.callback_query is not None:
            await event.update.callback_query.answer(text, show_alert=True)
        elif event.update.message is not None:
            await event.update.message.answer(text)
    except TelegramAPIError as error:
        logger.warning("Telegram could not receive error response: %s", type(error).__name__)


def create_dispatcher(db: Database, settings: Settings) -> Dispatcher:
    dp = Dispatcher(db=db, settings=settings)
    dp.update.outer_middleware(RecentUpdates())
    dp.errors.register(
        handle_service_error,
        ExceptionTypeFilter(
            TelegramAPIError,
            asyncpg.PostgresError,
            asyncpg.InterfaceError,
            OSError,
            asyncio.TimeoutError,
        ),
    )
    dp.include_router(start_router)
    dp.include_router(calendar_router)
    return dp


async def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )

    settings = load_settings()
    db = Database(settings.database_url)
    try:
        await db.init()
        dp = create_dispatcher(db, settings)
        async with Bot(
            settings.bot_token,
            default=DefaultBotProperties(parse_mode=ParseMode.HTML),
        ) as bot:
            await bot.delete_webhook(drop_pending_updates=False)
            await dp.start_polling(bot, handle_as_tasks=False, close_bot_session=False)
    finally:
        await db.close()


if __name__ == "__main__":
    asyncio.run(main())
