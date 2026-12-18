
import sqlite3
import unittest
from pathlib import Path
from asset_session import reserve_recovery_attempt


class AssetRecoveryTest(unittest.TestCase):

    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA foreign_keys=ON")

        root = Path(__file__).resolve().parent
        for name in ("reservation", "recovery"):
            self.db.executescript(
                (root / f"publisher-asset-{name}.sql").read_text()
            )

        self.anchor = "11111111-1111-4111-8111-111111111111"
        self.tag = "mirror-" + "c"*40
        self.checkpoint = {
            "authorization_sha": "a"*40,
            "capsule_sha256": "b"*64,
            "manifest_sha256": "b"*64,
            "archive_sha256": "b"*64,
            "bundle_sha256": "b"*64,
            "config_sha256": "b"*64,
            "run_id": "123",
            "run_attempt": "1",
        }

    def query(self, sql):
        rows = [dict(r) for r in self.db.execute(sql)]
        self.db.commit()
        return rows

    def reserve(self, query=None):
        return reserve_recovery_attempt(
            query or self.query,
            self.anchor,
            self.tag,
            self.checkpoint,
        )

    def test_atomic_checkpoint(self):
        self.assertTrue(self.reserve())
        self.assertEqual(self.query(
            "SELECT anchor,tag FROM publisher_asset_attempts"
        ), [{"anchor": self.anchor, "tag": self.tag}])

    def test_duplicate_refused(self):
        self.assertTrue(self.reserve())
        with self.assertRaises(sqlite3.IntegrityError):
            self.reserve()
        self.assertEqual(self.query(
            "SELECT COUNT(*) AS n FROM publisher_asset_recovery"
        ), [{"n": 1}])

    def test_lost_acknowledgement(self):
        def interrupted(sql):
            self.query(sql)
            raise TimeoutError("Simulated lost acknowledgement")

        with self.assertRaises(TimeoutError):
            self.reserve(interrupted)

        with self.assertRaises(sqlite3.IntegrityError):
            self.reserve()

        self.assertEqual(self.query(
            "SELECT * FROM publisher_asset_recovery"
        ), [dict(self.checkpoint, anchor=self.anchor, tag=self.tag)])

    def test_invalid_identity(self):
        self.checkpoint["bundle_sha256"] = "invalid"
        with self.assertRaises(ValueError):
            self.reserve()
        self.assertEqual(self.query(
            "SELECT COUNT(*) AS n FROM publisher_asset_attempts"
        ), [{"n": 0}])

    def test_existing_legacy_reservation(self):
        self.db.execute(
            "INSERT INTO publisher_asset_attempts VALUES (?,?)",
            (self.anchor, self.tag)
        )
        self.db.commit()

        with self.assertRaises(sqlite3.IntegrityError):
            self.reserve()

        self.assertEqual(self.query(
            "SELECT COUNT(*) AS n FROM publisher_asset_recovery"
        ), [{"n": 0}])


if __name__ == "__main__":
    unittest.main()
