import asyncio
import logging
import sys

from aiogram import Bot, Dispatcher
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode

import config
from handlers import start, booking, info, admin, master
from middlewares.consent import ConsentMiddleware
from services.reminders import reminder_loop

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    stream=sys.stdout,
)
logger = logging.getLogger(__name__)


async def main():
    if not config.BOT_TOKEN:
        logger.error("BOT_TOKEN не задан в .env файле!")
        return

    bot = Bot(
        token=config.BOT_TOKEN,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    bot.admin_chat_ids = set()

    dp = Dispatcher(storage=MemoryStorage())

    # Register middleware
    dp.message.middleware(ConsentMiddleware())
    dp.callback_query.middleware(ConsentMiddleware())

    # Register routers: start MUST be first so /start always resets any FSM state
    dp.include_router(start.router)
    dp.include_router(admin.router)
    dp.include_router(master.router)
    dp.include_router(booking.router)
    dp.include_router(info.router)

    logger.info(f"Бот {config.SALON_NAME} запущен!")

    # Start reminder background task
    asyncio.create_task(reminder_loop(bot))

    # drop_pending_updates=True skips stale callbacks from previous session
    await dp.start_polling(bot, drop_pending_updates=True)


if __name__ == "__main__":
    asyncio.run(main())
