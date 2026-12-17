import tempfile
import unittest
from pathlib import Path
from asset_session import upload_session

class AssetSessionTest(unittest.TestCase):
    def test_complete(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "index.html").write_bytes(b"hello")
            def register(payload):
                return {"jwt":"session","buckets":[[payload["manifest"]["/index.html"]["hash"]]]}
            def send(jwt, body, ctype):
                self.assertEqual(jwt,"session")
                self.assertIn(b"aGVsbG8=",body)
                return 201, {"jwt":"complete"}
            self.assertEqual(upload_session(root,register,send,lambda:None),"complete")
    def test_unknown_hash(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "index.html").write_bytes(b"hello")
            with self.assertRaises(ValueError):
                upload_session(root,lambda p:{"jwt":"session","buckets":[["unknown"]]},lambda *a:self.fail("unexpected upload"),lambda:None)
    def test_no_missing_assets(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "index.html").write_bytes(b"hello")
            self.assertEqual(upload_session(root,lambda p:{"jwt":"complete","buckets":[]},lambda *a:self.fail("unexpected upload"),lambda:None),"complete")

class DurableReservationTest(unittest.TestCase):
    def test_reservation_survives_reopen(self):
        import tempfile
        from pathlib import Path
        from asset_session import reserve_attempt
        with tempfile.TemporaryDirectory() as d:
            db=Path(d)/"attempts.sqlite"
            self.assertTrue(reserve_attempt(db,"anchor","tag"))
            self.assertFalse(reserve_attempt(db,"anchor","tag"))
            self.assertFalse(reserve_attempt(db,"anchor","different-tag"))
            self.assertTrue(reserve_attempt(db,"new-anchor","tag"))
