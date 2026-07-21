from __future__ import annotations

import hashlib
import hmac
import json
import time
from dataclasses import dataclass
from typing import Any
from urllib.parse import parse_qsl


class MiniAppAuthError(ValueError):
    pass


@dataclass(frozen=True)
class TelegramMiniAppIdentity:
    user_id: int
    first_name: str
    last_name: str = ""
    username: str = ""
    auth_date: int = 0
    raw_user: dict[str, Any] | None = None

    @property
    def display_name(self) -> str:
        return " ".join(part for part in (self.first_name, self.last_name) if part).strip() or self.username or str(self.user_id)


def validate_init_data(init_data: str, bot_token: str, *, max_age_seconds: int = 86400) -> TelegramMiniAppIdentity:
    if not init_data:
        raise MiniAppAuthError("Telegram initData is missing.")
    if not bot_token:
        raise MiniAppAuthError("BOT_TOKEN is not configured.")

    values = dict(parse_qsl(init_data, keep_blank_values=True, strict_parsing=True))
    received_hash = values.pop("hash", "")
    if not received_hash:
        raise MiniAppAuthError("Telegram initData hash is missing.")

    data_check_string = "\n".join(f"{key}={values[key]}" for key in sorted(values))
    secret_key = hmac.new(b"WebAppData", bot_token.encode("utf-8"), hashlib.sha256).digest()
    expected_hash = hmac.new(secret_key, data_check_string.encode("utf-8"), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected_hash, received_hash):
        raise MiniAppAuthError("Telegram initData signature is invalid.")

    try:
        auth_date = int(values.get("auth_date") or 0)
    except ValueError as exc:
        raise MiniAppAuthError("Telegram auth_date is invalid.") from exc
    if not auth_date or abs(int(time.time()) - auth_date) > max_age_seconds:
        raise MiniAppAuthError("Telegram initData has expired.")

    try:
        user = json.loads(values.get("user") or "{}")
        user_id = int(user["id"])
    except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
        raise MiniAppAuthError("Telegram user data is invalid.") from exc

    return TelegramMiniAppIdentity(
        user_id=user_id,
        first_name=str(user.get("first_name") or ""),
        last_name=str(user.get("last_name") or ""),
        username=str(user.get("username") or ""),
        auth_date=auth_date,
        raw_user=user,
    )
