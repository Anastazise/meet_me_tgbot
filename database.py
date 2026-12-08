from datetime import date, time
import hashlib
import secrets
from typing import Any, Optional

import asyncpg

from intervals import common_intervals


SLOT_RANGES = {
    "morning": (time(9), time(12)),
    "afternoon": (time(12), time(17)),
    "evening": (time(17), time(21)),
}

SLOT_NAMES = {
    "morning": "09:00–12:00",
    "afternoon": "12:00–17:00",
    "evening": "17:00–21:00",
}


SCHEMA = """
CREATE TABLE IF NOT EXISTS teams (
    chat_id BIGINT PRIMARY KEY,
    title TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS members (
    team_id BIGINT NOT NULL REFERENCES teams(chat_id) ON DELETE CASCADE,
    user_id BIGINT NOT NULL,
    name TEXT NOT NULL,
    PRIMARY KEY (team_id, user_id)
);

CREATE TABLE IF NOT EXISTS team_invites (
    token_hash TEXT PRIMARY KEY,
    team_id BIGINT NOT NULL REFERENCES teams(chat_id) ON DELETE CASCADE,
    active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS custom_slots (
    id BIGSERIAL PRIMARY KEY,
    team_id BIGINT NOT NULL,
    user_id BIGINT NOT NULL,
    start_time TIME NOT NULL,
    end_time TIME NOT NULL,
    FOREIGN KEY (team_id, user_id)
        REFERENCES members(team_id, user_id) ON DELETE CASCADE,
    UNIQUE (team_id, user_id, start_time, end_time),
    CHECK (start_time < end_time)
);

CREATE TABLE IF NOT EXISTS availability (
    team_id BIGINT NOT NULL,
    user_id BIGINT NOT NULL,
    day DATE NOT NULL,
    start_time TIME NOT NULL,
    end_time TIME NOT NULL,
    FOREIGN KEY (team_id, user_id)
        REFERENCES members(team_id, user_id) ON DELETE CASCADE,
    PRIMARY KEY (team_id, user_id, day, start_time, end_time),
    CHECK (start_time < end_time)
);

CREATE INDEX IF NOT EXISTS availability_team_day_idx
    ON availability(team_id, day);
"""


def _time_label(value: time) -> str:
    return value.strftime("%H:%M")


class Database:
    def __init__(self, database_url: str) -> None:
        self.database_url = database_url
        self.pool: Optional[asyncpg.Pool] = None

    async def init(self) -> None:
        if self.pool is not None:
            return
        self.pool = await asyncpg.create_pool(self.database_url)
        initialized = False
        try:
            async with self.pool.acquire() as connection:
                await connection.execute(SCHEMA)
            initialized = True
        finally:
            if not initialized:
                await self.close()

    async def close(self) -> None:
        if self.pool is not None:
            await self.pool.close()
            self.pool = None

    def _pool(self) -> asyncpg.Pool:
        if self.pool is None:
            raise RuntimeError("Database.init() must be called before database use.")
        return self.pool

    async def ensure_team(self, chat_id: int, title: str) -> None:
        async with self._pool().acquire() as connection:
            await connection.execute(
                """
                INSERT INTO teams (chat_id, title)
                VALUES ($1, $2)
                ON CONFLICT (chat_id) DO UPDATE SET title = EXCLUDED.title
                """,
                chat_id,
                title,
            )

    async def join_team(self, chat_id: int, user_id: int, name: str) -> bool:
        async with self._pool().acquire() as connection:
            await connection.execute(
                """
                INSERT INTO members (team_id, user_id, name)
                VALUES ($1, $2, $3)
                ON CONFLICT (team_id, user_id)
                DO UPDATE SET name = EXCLUDED.name
                """,
                chat_id,
                user_id,
                name,
            )
        return True

    async def leave_team(self, chat_id: int, user_id: int) -> bool:
        async with self._pool().acquire() as connection:
            result = await connection.execute(
                "DELETE FROM members WHERE team_id = $1 AND user_id = $2",
                chat_id,
                user_id,
            )
        return result.endswith("1")

    async def is_member(self, chat_id: int, user_id: int) -> bool:
        async with self._pool().acquire() as connection:
            value = await connection.fetchval(
                """
                SELECT EXISTS (
                    SELECT 1 FROM members
                    WHERE team_id = $1 AND user_id = $2
                )
                """,
                chat_id,
                user_id,
            )
        return bool(value)

    async def members_count(self, chat_id: int) -> int:
        async with self._pool().acquire() as connection:
            value = await connection.fetchval(
                "SELECT COUNT(*) FROM members WHERE team_id = $1",
                chat_id,
            )
        return int(value or 0)

    async def create_invite(self, chat_id: int) -> str:
        token = secrets.token_urlsafe(32)
        token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
        async with self._pool().acquire() as connection:
            async with connection.transaction():
                await connection.execute(
                    "UPDATE team_invites SET active = FALSE WHERE team_id = $1",
                    chat_id,
                )
                await connection.execute(
                    """
                    INSERT INTO team_invites (token_hash, team_id)
                    VALUES ($1, $2)
                    """,
                    token_hash,
                    chat_id,
                )
        return token

    async def join_with_invite(
        self,
        token: str,
        user_id: int,
        name: str,
    ) -> Optional[int]:
        token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
        async with self._pool().acquire() as connection:
            async with connection.transaction():
                team_id = await connection.fetchval(
                    """
                    SELECT team_id FROM team_invites
                    WHERE token_hash = $1 AND active = TRUE
                    """,
                    token_hash,
                )
                if team_id is None:
                    return None
                await connection.execute(
                    """
                    INSERT INTO members (team_id, user_id, name)
                    VALUES ($1, $2, $3)
                    ON CONFLICT (team_id, user_id)
                    DO UPDATE SET name = EXCLUDED.name
                    """,
                    team_id,
                    user_id,
                    name,
                )
        return int(team_id)

    async def list_teams(self, user_id: int) -> list[dict[str, Any]]:
        async with self._pool().acquire() as connection:
            rows = await connection.fetch(
                """
                SELECT t.chat_id, t.title, COUNT(m2.user_id) AS member_count
                FROM teams AS t
                JOIN members AS mine
                  ON mine.team_id = t.chat_id AND mine.user_id = $1
                JOIN members AS m2 ON m2.team_id = t.chat_id
                GROUP BY t.chat_id, t.title
                ORDER BY t.title
                """,
                user_id,
            )
        return [
            {
                "chat_id": int(row["chat_id"]),
                "title": row["title"],
                "member_count": int(row["member_count"]),
            }
            for row in rows
        ]

    async def add_custom_slot(
        self,
        chat_id: int,
        user_id: int,
        start_time: time,
        end_time: time,
    ) -> bool:
        if start_time >= end_time:
            raise ValueError("The interval end must be later than its start.")
        async with self._pool().acquire() as connection:
            is_member = await connection.fetchval(
                """
                SELECT EXISTS (
                    SELECT 1 FROM members
                    WHERE team_id = $1 AND user_id = $2
                )
                """,
                chat_id,
                user_id,
            )
            if not is_member:
                raise LookupError("Join the group before creating a custom interval.")
            if (start_time, end_time) in SLOT_RANGES.values():
                return False
            row = await connection.fetchrow(
                """
                INSERT INTO custom_slots (team_id, user_id, start_time, end_time)
                VALUES ($1, $2, $3, $4)
                ON CONFLICT (team_id, user_id, start_time, end_time) DO NOTHING
                RETURNING id
                """,
                chat_id,
                user_id,
                start_time,
                end_time,
            )
        return row is not None

    async def remove_custom_slot(
        self,
        chat_id: int,
        user_id: int,
        start_time: time,
        end_time: time,
    ) -> bool:
        async with self._pool().acquire() as connection:
            async with connection.transaction():
                slot_id = await connection.fetchval(
                    """
                    SELECT id FROM custom_slots
                    WHERE team_id = $1 AND user_id = $2
                      AND start_time = $3 AND end_time = $4
                    """,
                    chat_id,
                    user_id,
                    start_time,
                    end_time,
                )
                if slot_id is None:
                    return False
                await connection.execute(
                    """
                    DELETE FROM availability
                    WHERE team_id = $1 AND user_id = $2
                      AND start_time = $3 AND end_time = $4
                    """,
                    chat_id,
                    user_id,
                    start_time,
                    end_time,
                )
                await connection.execute(
                    "DELETE FROM custom_slots WHERE id = $1",
                    slot_id,
                )
        return True

    async def set_availability(
        self,
        chat_id: int,
        user_id: int,
        day: date,
        start_time: time,
        end_time: time,
        available: bool,
    ) -> None:
        if start_time >= end_time:
            raise ValueError("The interval end must be later than its start.")

        async with self._pool().acquire() as connection:
            async with connection.transaction():
                if not await connection.fetchval(
                    """
                    SELECT EXISTS (
                        SELECT 1 FROM members
                        WHERE team_id = $1 AND user_id = $2
                    )
                    """,
                    chat_id,
                    user_id,
                ):
                    raise LookupError("Join the group before marking availability.")

                if available:
                    is_default = (start_time, end_time) in SLOT_RANGES.values()
                    is_custom = await connection.fetchval(
                        """
                        SELECT EXISTS (
                            SELECT 1 FROM custom_slots
                            WHERE team_id = $1 AND user_id = $2
                              AND start_time = $3 AND end_time = $4
                        )
                        """,
                        chat_id,
                        user_id,
                        start_time,
                        end_time,
                    )
                    if not is_default and not is_custom:
                        raise LookupError("Add this custom interval before selecting it.")
                    await connection.execute(
                        """
                        INSERT INTO availability
                            (team_id, user_id, day, start_time, end_time)
                        VALUES ($1, $2, $3, $4, $5)
                        ON CONFLICT DO NOTHING
                        """,
                        chat_id,
                        user_id,
                        day,
                        start_time,
                        end_time,
                    )
                else:
                    await connection.execute(
                        """
                        DELETE FROM availability
                        WHERE team_id = $1 AND user_id = $2 AND day = $3
                          AND start_time = $4 AND end_time = $5
                        """,
                        chat_id,
                        user_id,
                        day,
                        start_time,
                        end_time,
                    )

    async def toggle_slot(
        self,
        chat_id: int,
        user_id: int,
        day: date,
        slot: str,
    ) -> bool:
        interval = SLOT_RANGES.get(slot)
        if interval is None:
            raise ValueError("Unknown availability slot.")
        start_time, end_time = interval
        async with self._pool().acquire() as connection:
            async with connection.transaction():
                if not await connection.fetchval(
                    """
                    SELECT EXISTS (
                        SELECT 1 FROM members
                        WHERE team_id = $1 AND user_id = $2
                    )
                    """,
                    chat_id,
                    user_id,
                ):
                    raise LookupError("Join the group before marking availability.")
                existing = await connection.fetchval(
                    """
                    SELECT EXISTS (
                        SELECT 1 FROM availability
                        WHERE team_id = $1 AND user_id = $2 AND day = $3
                          AND start_time = $4 AND end_time = $5
                    )
                    """,
                    chat_id,
                    user_id,
                    day,
                    start_time,
                    end_time,
                )
                if existing:
                    await connection.execute(
                        """
                        DELETE FROM availability
                        WHERE team_id = $1 AND user_id = $2 AND day = $3
                          AND start_time = $4 AND end_time = $5
                        """,
                        chat_id,
                        user_id,
                        day,
                        start_time,
                        end_time,
                    )
                    return False
                await connection.execute(
                    """
                    INSERT INTO availability
                        (team_id, user_id, day, start_time, end_time)
                    VALUES ($1, $2, $3, $4, $5)
                    ON CONFLICT DO NOTHING
                    """,
                    chat_id,
                    user_id,
                    day,
                    start_time,
                    end_time,
                )
        return True

    async def member_slots(
        self,
        chat_id: int,
        user_id: int,
        day: date,
    ) -> set[str]:
        async with self._pool().acquire() as connection:
            rows = await connection.fetch(
                """
                SELECT start_time, end_time FROM availability
                WHERE team_id = $1 AND user_id = $2 AND day = $3
                """,
                chat_id,
                user_id,
                day,
            )
        by_range = {value: key for key, value in SLOT_RANGES.items()}
        return {
            by_range[(row["start_time"], row["end_time"])]
            for row in rows
            if (row["start_time"], row["end_time"]) in by_range
        }

    async def common_slots(self, chat_id: int) -> list[tuple[date, str]]:
        async with self._pool().acquire() as connection:
            member_count = await connection.fetchval(
                "SELECT COUNT(*) FROM members WHERE team_id = $1",
                chat_id,
            )
            if not member_count:
                return []
            rows = await connection.fetch(
                """
                SELECT day, start_time, end_time
                FROM availability
                WHERE team_id = $1
                GROUP BY day, start_time, end_time
                HAVING COUNT(DISTINCT user_id) = $2
                ORDER BY day, start_time
                """,
                chat_id,
                member_count,
            )
        by_range = {value: key for key, value in SLOT_RANGES.items()}
        return [
            (row["day"], by_range[(row["start_time"], row["end_time"])])
            for row in rows
            if (row["start_time"], row["end_time"]) in by_range
        ]

    async def calendar_data(
        self,
        chat_id: int,
        user_id: int,
        start_date: date,
        end_date: date,
    ) -> Optional[dict[str, Any]]:
        async with self._pool().acquire() as connection:
            team = await connection.fetchrow(
                """
                SELECT t.chat_id, t.title
                FROM teams AS t
                JOIN members AS m ON m.team_id = t.chat_id
                WHERE t.chat_id = $1 AND m.user_id = $2
                """,
                chat_id,
                user_id,
            )
            if team is None:
                return None

            rows = await connection.fetch(
                """
                SELECT m.user_id, m.name, a.day, a.start_time, a.end_time
                FROM members AS m
                LEFT JOIN availability AS a
                  ON a.team_id = m.team_id AND a.user_id = m.user_id
                 AND a.day BETWEEN $2 AND $3
                WHERE m.team_id = $1
                ORDER BY m.name, a.day, a.start_time
                """,
                chat_id,
                start_date,
                end_date,
            )
            custom_rows = await connection.fetch(
                """
                SELECT start_time, end_time
                FROM custom_slots
                WHERE team_id = $1 AND user_id = $2
                ORDER BY start_time, end_time
                """,
                chat_id,
                user_id,
            )

        members: dict[int, dict[str, Any]] = {}
        days: dict[str, dict[str, list[dict[str, str]]]] = {}
        member_ranges: dict[str, dict[int, list[tuple[time, time]]]] = {}
        for row in rows:
            member_id = int(row["user_id"])
            members[member_id] = {"user_id": member_id, "name": row["name"]}
            if row["day"] is None:
                continue
            day_text = row["day"].isoformat()
            member_key = str(member_id)
            days.setdefault(day_text, {}).setdefault(member_key, []).append(
                {
                    "start": _time_label(row["start_time"]),
                    "end": _time_label(row["end_time"]),
                }
            )
            member_ranges.setdefault(day_text, {}).setdefault(member_id, []).append(
                (row["start_time"], row["end_time"])
            )

        common: dict[str, list[dict[str, str]]] = {}
        for day_text, intervals_by_user in member_ranges.items():
            ranges = common_intervals(
                [
                    intervals_by_user.get(member_id, [])
                    for member_id in members
                ]
            )
            if ranges:
                common[day_text] = [
                    {"start": _time_label(start), "end": _time_label(end)}
                    for start, end in ranges
                ]

        return {
            "team": {"chat_id": int(team["chat_id"]), "title": team["title"]},
            "members": list(members.values()),
            "days": days,
            "common": common,
            "custom_slots": [
                {
                    "start": _time_label(row["start_time"]),
                    "end": _time_label(row["end_time"]),
                }
                for row in custom_rows
            ],
        }
