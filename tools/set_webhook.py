"""Manage Telegram webhook with automatic PythonAnywhere proxy support.

Recommended:
    python tools/set_webhook.py
    python tools/set_webhook.py --info
    python tools/set_webhook.py --delete
    python tools/set_webhook.py --getme

Backward compatible:
    python tools/set_webhook.py https://USERNAME.pythonanywhere.com
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app_config import (  # noqa: E402
    PROXY_URL,
    TELEGRAM_SECRET_TOKEN,
    WEBHOOK_SECRET,
    public_base_url,
)
from telegram_client import create_bot  # noqa: E402


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Set, inspect, or delete Telegram webhook")
    p.add_argument("base_url", nargs="?", help="Optional https://USERNAME.pythonanywhere.com")
    group = p.add_mutually_exclusive_group()
    group.add_argument("--info", action="store_true", help="Show current webhook info")
    group.add_argument("--delete", action="store_true", help="Delete webhook")
    group.add_argument("--getme", action="store_true", help="Validate bot token")
    return p


async def main() -> None:
    args = parser().parse_args()
    bot = create_bot()

    try:
        if args.getme:
            me = await bot.get_me()
            print(json.dumps(me.model_dump(), ensure_ascii=False, indent=2, default=str))
            return

        if args.info:
            info = await bot.get_webhook_info()
            print(json.dumps(info.model_dump(), ensure_ascii=False, indent=2, default=str))
            return

        if args.delete:
            result = await bot.delete_webhook(drop_pending_updates=True)
            print(f"Webhook deleted: {result}")
            info = await bot.get_webhook_info()
            print(json.dumps(info.model_dump(), ensure_ascii=False, indent=2, default=str))
            return

        if args.base_url:
            base_url = args.base_url.rstrip("/")
        else:
            base_url = public_base_url()

        url = f"{base_url}/telegram/webhook/{WEBHOOK_SECRET}"
        result = await bot.set_webhook(
            url=url,
            secret_token=TELEGRAM_SECRET_TOKEN or None,
            max_connections=1,
            drop_pending_updates=True,
        )
        info = await bot.get_webhook_info()
        print(f"Webhook set: {result}")
        print(f"URL: {url}")
        print(f"Proxy enabled: {bool(PROXY_URL)}")
        print(json.dumps(info.model_dump(), ensure_ascii=False, indent=2, default=str))
    finally:
        await bot.session.close()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except Exception as exc:
        print(f"ERROR: {exc.__class__.__name__}: {exc}")
        print(f"Proxy enabled: {bool(PROXY_URL)}")
        print("Run `echo $http_proxy` in PythonAnywhere Bash. If it prints a value, rerun")
        print("tools/configure_pythonanywhere.py so PROXY_URL is saved in .env.")
        raise SystemExit(1)
