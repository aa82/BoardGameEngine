"""Central configuration for local, PythonAnywhere, and Railway deployment."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent
ENV_FILE = PROJECT_ROOT / ".env"

# Local/PythonAnywhere can use .env. Railway injects Variables directly.
load_dotenv(ENV_FILE, override=False)


def _first_env(*names: str, default: str = "") -> str:
    for name in names:
        value = os.getenv(name)
        if value and value.strip():
            return value.strip()
    return default


BOT_TOKEN = _first_env("BOT_TOKEN")
WEBHOOK_SECRET = _first_env("WEBHOOK_SECRET", default="change-this-webhook-secret")
TELEGRAM_SECRET_TOKEN = _first_env("TELEGRAM_SECRET_TOKEN")
WEBHOOK_SETUP_SECRET = _first_env("WEBHOOK_SETUP_SECRET")

# Optional explicit public URL, useful for a custom domain.
APP_BASE_URL = _first_env("APP_BASE_URL")
RAILWAY_PUBLIC_DOMAIN = _first_env("RAILWAY_PUBLIC_DOMAIN")
PYTHONANYWHERE_DOMAIN = _first_env("PYTHONANYWHERE_DOMAIN")

# Railway does not require a proxy. PythonAnywhere Free may provide one.
PROXY_URL = _first_env(
    "PROXY_URL",
    "https_proxy",
    "http_proxy",
    "HTTPS_PROXY",
    "HTTP_PROXY",
)


def require_bot_token() -> str:
    if not BOT_TOKEN:
        raise RuntimeError(
            "BOT_TOKEN is not set. Add it in Railway Variables or the project .env file."
        )
    return BOT_TOKEN


def normalized_domain() -> str:
    domain = RAILWAY_PUBLIC_DOMAIN or PYTHONANYWHERE_DOMAIN
    domain = domain.strip().rstrip("/")
    if domain.startswith("https://"):
        domain = domain.removeprefix("https://")
    elif domain.startswith("http://"):
        domain = domain.removeprefix("http://")
    return domain.rstrip("/")


def public_base_url() -> str:
    if APP_BASE_URL:
        value = APP_BASE_URL.strip().rstrip("/")
        if not value.startswith(("https://", "http://")):
            value = f"https://{value}"
        return value

    domain = normalized_domain()
    if not domain:
        raise RuntimeError(
            "No public domain is available. Generate a Railway domain or set APP_BASE_URL."
        )
    return f"https://{domain}"


def webhook_url() -> str:
    return f"{public_base_url()}/telegram/webhook/{WEBHOOK_SECRET}"


DATABASE_PATH = _first_env("DATABASE_PATH", default=str(PROJECT_ROOT / "data" / "boardgame.sqlite3"))
MINIAPP_AUTH_MAX_AGE = int(_first_env("MINIAPP_AUTH_MAX_AGE", default="86400"))
DEV_MINIAPP_AUTH = _first_env("DEV_MINIAPP_AUTH", default="0") == "1"

MINIAPP_URL = _first_env("MINIAPP_URL")

def miniapp_url() -> str:
    if MINIAPP_URL:
        return MINIAPP_URL.rstrip("/")
    try:
        return f"{public_base_url()}/miniapp"
    except RuntimeError:
        return ""
