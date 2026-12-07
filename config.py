from dataclasses import dataclass
from pathlib import Path
import os

from dotenv import load_dotenv


@dataclass(frozen=True)
class Settings:
    bot_token: str
    database_path: str


def load_settings() -> Settings:
    load_dotenv()
    bot_token = os.getenv("BOT_TOKEN", "").strip()
    if not bot_token:
        raise RuntimeError(
            "BOT_TOKEN is missing. Copy .env.example to .env and add the token "
            "received from @BotFather."
        )

    return Settings(
        bot_token=bot_token,
        database_path=os.getenv("DATABASE_PATH", "meet_me.db"),
    )
