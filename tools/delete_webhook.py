"""Compatibility wrapper for deleting Telegram webhook."""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app_config import PROXY_URL  # noqa: E402
from telegram_client import create_bot  # noqa: E402


async def main() -> None:
    bot = create_bot()
    try:
        result = await bot.delete_webhook(drop_pending_updates=True)
        info = await bot.get_webhook_info()
    finally:
        await bot.session.close()
    print(f"Webhook deleted: {result}")
    print(f"Proxy enabled: {bool(PROXY_URL)}")
    print(json.dumps(info.model_dump(), ensure_ascii=False, indent=2, default=str))


if __name__ == "__main__":
    asyncio.run(main())
