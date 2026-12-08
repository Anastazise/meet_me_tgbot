from dataclasses import dataclass
import os

from dotenv import load_dotenv


@dataclass(frozen=True)
class Settings:
    bot_token: str
    database_url: str
    webapp_url: str
    sqlite_migration_path: str


def load_settings() -> Settings:
    load_dotenv()
    bot_token = os.getenv("BOT_TOKEN", "").strip()
    if not bot_token:
        raise RuntimeError(
            "BOT_TOKEN is missing. Copy .env.example to .env and add the token "
            "received from @BotFather."
        )

    database_url = os.getenv(
        "DATABASE_URL",
        "postgresql://meetme:change-me@127.0.0.1:5432/meetme",
    ).strip()
    if not database_url.startswith(("postgresql://", "postgres://")):
        raise RuntimeError("DATABASE_URL must be a PostgreSQL connection URL.")

    webapp_url = os.getenv("WEBAPP_URL", "").strip().rstrip("/")
    if webapp_url and not webapp_url.startswith("https://"):
        raise RuntimeError("WEBAPP_URL must use HTTPS for Telegram Mini Apps.")

    return Settings(
        bot_token=bot_token,
        database_url=database_url,
        webapp_url=webapp_url,
        sqlite_migration_path=os.getenv(
            "SQLITE_MIGRATION_PATH",
            "meet_me.db",
        ).strip(),
    )
