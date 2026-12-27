import hashlib
import hmac
import json
import time
from typing import Any, Optional
from urllib.parse import parse_qsl


class TelegramAuthError(ValueError):
    pass


def validate_init_data(
    init_data: str,
    bot_token: str,
    max_age_seconds: int = 86400,
    now: Optional[int] = None,
) -> dict[str, Any]:
    try:
        pairs = parse_qsl(init_data, keep_blank_values=True, strict_parsing=True)
    except ValueError as error:
        raise TelegramAuthError("Malformed Telegram initialization data.") from error

    values = dict(pairs)
    if len(values) != len(pairs):
        raise TelegramAuthError("Duplicate Telegram initialization fields.")

    received_hash = values.pop("hash", None)
    auth_date_text = values.get("auth_date")
    user_text = values.get("user")
    if not received_hash or not auth_date_text or not user_text:
        raise TelegramAuthError("Required Telegram initialization fields are missing.")

    data_check_string = "\n".join(
        f"{key}={value}" for key, value in sorted(values.items())
    )
    secret_key = hmac.new(
        b"WebAppData",
        bot_token.encode("utf-8"),
        hashlib.sha256,
    ).digest()
    expected_hash = hmac.new(
        secret_key,
        data_check_string.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    if not received_hash.isascii() or not hmac.compare_digest(
        received_hash, expected_hash
    ):
        raise TelegramAuthError("Telegram initialization signature is invalid.")

    try:
        auth_date = int(auth_date_text)
        user = json.loads(user_text)
    except (ValueError, json.JSONDecodeError) as error:
        raise TelegramAuthError("Telegram initialization data is invalid.") from error

    current_time = int(time.time()) if now is None else now
    if auth_date > current_time + 60:
        raise TelegramAuthError("Telegram initialization data is from the future.")
    if current_time - auth_date > max_age_seconds:
        raise TelegramAuthError("Telegram initialization data has expired.")
    if not isinstance(user, dict):
        raise TelegramAuthError("Telegram user data is invalid.")
    user_id = user.get("id")
    if not isinstance(user_id, int) or isinstance(user_id, bool) or user_id <= 0:
        raise TelegramAuthError("Telegram user ID is invalid.")

    return user
