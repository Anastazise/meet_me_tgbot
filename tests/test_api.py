"""Exercise the real ASGI app against an isolated PostgreSQL test database."""
import os
import secrets
import time
import unittest
from datetime import date
from unittest.mock import patch

from tests.test_telegram_auth import signed_init_data

TEST_URL = os.getenv("TEST_DATABASE_URL")


@unittest.skipUnless(TEST_URL, "set TEST_DATABASE_URL to a disposable database")
class CalendarAPI(unittest.TestCase):
    def setUp(self):
        from fastapi.testclient import TestClient
        from api.main import app

        env = patch.dict(os.environ, BOT_TOKEN="dummy", DATABASE_URL=TEST_URL,
                         WEBAPP_URL="", PYTHON_DOTENV_DISABLED="1")
        env.start()
        self.addCleanup(env.stop)
        self.client = TestClient(app)
        self.client.__enter__()
        self.addCleanup(self.client.__exit__, None, None, None)
        self.db = app.state.database
        self.call = self.client.portal.call
        self.team = -secrets.randbits(50)
        self.base = f"/api/teams/{self.team}"
        self.call(self.db.ensure_team, self.team, "Test")
        self.addCleanup(self.call, self.db.pool.execute,
                        "DELETE FROM teams WHERE chat_id=$1", self.team)
        self.client.headers["Authorization"] = "tma " + signed_init_data("dummy", int(time.time()))

    def test_access_and_invite_rotation(self):
        client = self.client
        self.assertEqual(client.get("/ready").status_code, 200)
        self.assertEqual(client.get("/api/me", headers={"Authorization": "tma invalid"}).status_code, 401)
        self.assertEqual(client.get(self.base + "/calendar").status_code, 403)
        self.assertEqual(client.get(self.base + "/common").status_code, 403)
        slot = {"start": "10:00", "end": "11:00"}
        self.assertEqual(client.post(self.base + "/custom-slots", json=slot).status_code, 403)
        old = self.call(self.db.create_invite, self.team)
        current = self.call(self.db.create_invite, self.team)
        self.assertEqual(client.post("/api/join", json={"invite_token": old}).status_code, 404)
        self.assertEqual(client.post("/api/join", json={"invite_token": current}).json(),
                         {"team_id": self.team})
        self.assertEqual(client.get(self.base + "/calendar").status_code, 200)
        self.assertEqual(client.delete(self.base + "/membership").json(), {"left": True})
        self.assertEqual(client.get(self.base + "/calendar").status_code, 403)

    def test_custom_overlap_and_removal(self):
        from database import SLOT_RANGES

        day = date.today()
        self.call(self.db.join_team, self.team, 12345, "Web")
        self.call(self.db.join_team, self.team, 67890, "Bot")
        self.call(self.db.set_availability, self.team, 67890, day, *SLOT_RANGES["morning"], True)
        slots = self.base + "/custom-slots"
        mark = f"{self.base}/calendar/{day}/availability"
        slot = {"start": "10:00", "end": "13:00"}
        self.assertEqual(self.client.post(slots, json=slot).json(), {"created": True})
        self.assertEqual(self.client.put(mark, json={**slot, "available": True}).status_code, 200)
        common = self.client.get(self.base + "/common").json()["common"]
        self.assertEqual(common, {str(day): [{"start": "10:00", "end": "12:00"}]})
        self.assertEqual(self.client.delete(slots, params=slot).json(), {"removed": True})
        self.assertEqual(self.client.get(self.base + "/common").json()["common"], {})

    def test_import_rolls_back_on_invalid_membership(self):
        import asyncpg

        other = self.team - 1
        self.addCleanup(self.call, self.db.pool.execute,
                        "DELETE FROM teams WHERE chat_id=$1", other)
        with self.assertRaises(asyncpg.ForeignKeyViolationError):
            self.call(self.db.import_legacy_calendar,
                      [(other, "Imported")], [(other - 1, 12345, "Missing team")], [])
        self.assertIsNone(self.call(self.db.pool.fetchval,
                                    "SELECT title FROM teams WHERE chat_id=$1", other))

    def test_interval_precision_and_access(self):
        slots = self.base + "/custom-slots"
        for start in ("10:00:01", "10:00+02:00", "12:00"):
            response = self.client.post(slots, json={"start": start, "end": "11:00"})
            self.assertEqual(response.status_code, 422)
        response = self.client.put(
            f"{self.base}/calendar/{date.today()}/availability",
            json={"start": "09:00", "end": "12:00", "available": True},
        )
        self.assertEqual(response.status_code, 403)
