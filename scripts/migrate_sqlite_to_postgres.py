import asyncio
from datetime import date
from pathlib import Path
import sqlite3

from config import load_settings
from database import Database, SLOT_RANGES


async def migrate(source_path: Path) -> tuple[int, int, int]:
    if not source_path.is_file():
        raise FileNotFoundError(f"SQLite database not found: {source_path}")

    settings = load_settings()
    database = Database(settings.database_url)
    await database.init()
    try:
        with sqlite3.connect(f"file:{source_path}?mode=ro", uri=True) as source:
            teams = source.execute(
                "SELECT chat_id, title FROM teams ORDER BY chat_id"
            ).fetchall()
            members = source.execute(
                "SELECT team_id, user_id, name FROM members ORDER BY team_id, user_id"
            ).fetchall()
            availability = source.execute(
                """
                SELECT team_id, user_id, day, slot
                FROM availability
                ORDER BY team_id, user_id, day, slot
                """
            ).fetchall()

        for chat_id, title in teams:
            await database.ensure_team(chat_id, title)
        for team_id, user_id, name in members:
            await database.join_team(team_id, user_id, name)
        for team_id, user_id, day_text, slot in availability:
            interval = SLOT_RANGES.get(slot)
            if interval is None:
                raise ValueError(f"Unknown legacy slot identifier: {slot}")
            await database.set_availability(
                team_id,
                user_id,
                date.fromisoformat(day_text),
                interval[0],
                interval[1],
                True,
            )
        return len(teams), len(members), len(availability)
    finally:
        await database.close()


def main() -> None:
    settings = load_settings()
    source_path = Path(settings.sqlite_migration_path)
    team_count, member_count, slot_count = asyncio.run(migrate(source_path))
    print(
        "Migration complete: "
        f"{team_count} groups, {member_count} memberships, "
        f"{slot_count} availability entries."
    )


if __name__ == "__main__":
    main()
