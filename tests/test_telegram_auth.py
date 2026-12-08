import hashlib
import hmac
import json
import unittest
from urllib.parse import urlencode

from api.auth import TelegramAuthError, validate_init_data


def signed_init_data(bot_token: str, auth_date: int) -> str:
    values = {
        "auth_date": str(auth_date),
        "user": json.dumps({"id": 12345, "first_name": "Test"}),
    }
    data_check_string = "\n".join(
        f"{key}={value}" for key, value in sorted(values.items())
    )
    secret_key = hmac.new(
        b"WebAppData",
        bot_token.encode("utf-8"),
        hashlib.sha256,
    ).digest()
    values["hash"] = hmac.new(
        secret_key,
        data_check_string.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    return urlencode(values)


class TelegramInitDataTests(unittest.TestCase):
    def test_accepts_valid_signed_data(self) -> None:
        data = signed_init_data("test-token", 1_700_000_000)
        user = validate_init_data(
            data,
            "test-token",
            now=1_700_000_010,
        )
        self.assertEqual(user["id"], 12345)

    def test_rejects_tampered_data(self) -> None:
        data = signed_init_data("test-token", 1_700_000_000)
        with self.assertRaises(TelegramAuthError):
            validate_init_data(
                data.replace("Test", "Other"),
                "test-token",
                now=1_700_000_010,
            )

    def test_rejects_expired_data(self) -> None:
        data = signed_init_data("test-token", 1_700_000_000)
        with self.assertRaises(TelegramAuthError):
            validate_init_data(
                data,
                "test-token",
                max_age_seconds=60,
                now=1_700_000_100,
            )


if __name__ == "__main__":
    unittest.main()
