"""Self-check for guest accounts + usage accounting (no network, temp DB).

Run from api/:  python -m unittest tests.test_accounts -v
"""

import os
import tempfile
import unittest

_DB = os.path.join(tempfile.mkdtemp(), "test-weather.db")
os.environ["SQLITE_PATH"] = _DB

from app import accounts  # noqa: E402
from app.db import get_db, init_db  # noqa: E402


class GuestAccountTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        init_db()

    def test_guest_lifecycle_and_accounting(self):
        with get_db() as conn:
            guest, token = accounts.create_guest(conn)
        self.assertEqual(guest["kind"], "guest")
        self.assertIsNone(guest["email"])

        with get_db() as conn:
            resolved = accounts.resolve_token(conn, token)
            self.assertEqual(resolved["id"], guest["id"])
            self.assertIsNone(accounts.resolve_token(conn, "not-a-token"))
            self.assertIsNone(accounts.resolve_token(conn, None))

        # Metering weights: sync > location > city detail > listing.
        self.assertEqual(accounts.cost_for("POST", "/api/sync"), 10)
        self.assertEqual(accounts.cost_for("GET", "/api/location"), 5)
        self.assertEqual(accounts.cost_for("GET", "/api/cities/tehran"), 3)
        self.assertEqual(accounts.cost_for("GET", "/api/cities"), 1)
        self.assertEqual(accounts.endpoint_label("/api/cities/tehran"), "/api/cities/{slug}")

        accounts.record_usage(guest["id"], "GET", "/api/cities/tehran", 200, "127.0.0.1")
        accounts.record_usage(guest["id"], "GET", "/api/cities", 200, "127.0.0.1")

        summary = accounts.usage_summary(guest["id"])
        self.assertEqual(summary["total_requests"], 2)
        self.assertEqual(summary["total_units"], 4)
        self.assertEqual(summary["today_requests"], 2)
        self.assertEqual(summary["by_endpoint"][0]["endpoint"], "/api/cities/{slug}")
        self.assertEqual(len(summary["recent"]), 2)

        # Registering upgrades the same row (history preserved), then login works.
        updated = accounts.register_account(guest["id"], "User@Example.com", "correct-horse-9", "Armin")
        self.assertEqual(updated["kind"], "user")
        self.assertEqual(updated["email"], "user@example.com")
        self.assertEqual(updated["id"], guest["id"])
        self.assertEqual(accounts.usage_summary(guest["id"])["total_requests"], 2)

        with self.assertRaises(ValueError):
            accounts.register_account(guest["id"], "other@example.com", "correct-horse-9", None)

        logged_in = accounts.login_account("user@example.com", "correct-horse-9")
        self.assertIsNotNone(logged_in)
        self.assertEqual(logged_in[0]["id"], guest["id"])
        self.assertIsNone(accounts.login_account("user@example.com", "wrong-password"))
        self.assertTrue(accounts._verify_password("correct-horse-9", updated["password_hash"]))
        self.assertFalse(accounts._verify_password("nope-nope", updated["password_hash"]))


if __name__ == "__main__":
    unittest.main()
