"""Local polling entrypoint. PythonAnywhere uses webapp.py instead."""

import asyncio
import logging

from aiogram import Dispatcher

from adapters.telegram.bot import setup_handlers
from app_config import PROXY_URL
from engine.runtime import GameRuntime
from games.loader import register_discovered_games
from telegram_client import create_bot


async def main():
    logging.basicConfig(level=logging.INFO)

    runtime = GameRuntime()
    register_discovered_games(runtime)

    dispatcher = Dispatcher()
    setup_handlers(dispatcher, runtime)
    bot = create_bot()

    print("Bot is running in local polling mode...")
    print(f"Proxy enabled: {bool(PROXY_URL)}")
    print("Press Ctrl+C to stop.")

    try:
        await dispatcher.start_polling(bot)
    finally:
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
