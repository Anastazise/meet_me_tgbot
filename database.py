from datetime import date

import aiosqlite


SLOT_NAMES = {
    "morning": "09:00–12:00",
    "afternoon": "12:00–17:00",
    "evening": "17:00–21:00",
}


class Database:
    def __init__(self, path: str) -> None:
        self.path = path

    async def init(self) -> None:
        async with aiosqlite.connect(self.path) as db:
            await db.executescript(
                """
                CREATE TABLE IF NOT EXISTS teams (
                    chat_id INTEGER PRIMARY KEY,
                    title TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS members (
                    team_id INTEGER NOT NULL,
                    user_id INTEGER NOT NULL,
                    name TEXT NOT NULL,
                    PRIMARY KEY (team_id, user_id),
                    FOREIGN KEY (team_id) REFERENCES teams(chat_id)
                );

                CREATE TABLE IF NOT EXISTS availability (
                    team_id INTEGER NOT NULL,
                    user_id INTEGER NOT NULL,
                    day TEXT NOT NULL,
                    slot TEXT NOT NULL,
                    PRIMARY KEY (team_id, user_id, day, slot),
                    FOREIGN KEY (team_id) REFERENCES teams(chat_id)
                );
                """
            )
            await db.commit()

    async def ensure_team(self, chat_id: int, title: str) -> None:
        async with aiosqlite.connect(self.path) as db:
            await db.execute(
                """
                INSERT INTO teams (chat_id, title)
                VALUES (?, ?)
                ON CONFLICT(chat_id) DO UPDATE SET title = excluded.title
                """,
                (chat_id, title),
            )
            await db.commit()

    async def join_team(self, chat_id: int, user_id: int, name: str) -> bool:
        async with aiosqlite.connect(self.path) as db:
            cursor = await db.execute(
                """
                INSERT INTO members (team_id, user_id, name)
                VALUES (?, ?, ?)
                ON CONFLICT(team_id, user_id) DO UPDATE SET name = excluded.name
                """,
                (chat_id, user_id, name),
            )
            await db.commit()
            return cursor.rowcount > 0

    async def members_count(self, chat_id: int) -> int:
        async with aiosqlite.connect(self.path) as db:
            cursor = await db.execute(
                "SELECT COUNT(*) FROM members WHERE team_id = ?",
                (chat_id,),
            )
            row = await cursor.fetchone()
            return row[0] if row else 0

    async def toggle_slot(
        self,
        chat_id: int,
        user_id: int,
        day: date,
        slot: str,
    ) -> bool:
        day_text = day.isoformat()
        async with aiosqlite.connect(self.path) as db:
            cursor = await db.execute(
                """
                DELETE FROM availability
                WHERE team_id = ? AND user_id = ? AND day = ? AND slot = ?
                """,
                (chat_id, user_id, day_text, slot),
            )
            if cursor.rowcount:
                await db.commit()
                return False

            await db.execute(
                """
                INSERT INTO availability (team_id, user_id, day, slot)
                VALUES (?, ?, ?, ?)
                """,
                (chat_id, user_id, day_text, slot),
            )
            await db.commit()
            return True

    async def member_slots(
        self,
        chat_id: int,
        user_id: int,
        day: date,
    ) -> set[str]:
        async with aiosqlite.connect(self.path) as db:
            cursor = await db.execute(
                """
                SELECT slot FROM availability
                WHERE team_id = ? AND user_id = ? AND day = ?
                """,
                (chat_id, user_id, day.isoformat()),
            )
            rows = await cursor.fetchall()
            return {row[0] for row in rows}

    async def common_slots(self, chat_id: int) -> list[tuple[date, str]]:
        async with aiosqlite.connect(self.path) as db:
            cursor = await db.execute(
                "SELECT COUNT(*) FROM members WHERE team_id = ?",
                (chat_id,),
            )
            member_count = (await cursor.fetchone())[0]
            if member_count == 0:
                return []

            cursor = await db.execute(
                """
                SELECT day, slot
                FROM availability
                WHERE team_id = ?
                GROUP BY day, slot
                HAVING COUNT(DISTINCT user_id) = ?
                """,
                (chat_id, member_count),
            )
            rows = await cursor.fetchall()
            return [(date.fromisoformat(row[0]), row[1]) for row in rows]
