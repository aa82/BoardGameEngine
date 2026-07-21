"""Shared Telegram Bot client factory with PythonAnywhere proxy support."""

from __future__ import annotations

from aiogram import Bot
from aiogram.client.session.aiohttp import AiohttpSession

from app_config import PROXY_URL, require_bot_token


def create_bot() -> Bot:
    token = require_bot_token()
    session = AiohttpSession(proxy=PROXY_URL) if PROXY_URL else AiohttpSession()
    return Bot(token=token, session=session)
