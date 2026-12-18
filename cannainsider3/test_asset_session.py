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


class IsolatedHTTPTest(unittest.TestCase):

    def test_foreign_account_refused(self):
        from asset_session import IsolatedAssetsAPI
        with self.assertRaisesRegex(ValueError, "Invalid account"):
            IsolatedAssetsAPI(
                "a"*32, "synthetic-token",
                "cannainsider-assets-test-"+"a"*12
            )

    def test_production_worker_refused(self):
        from asset_session import IsolatedAssetsAPI
        with self.assertRaises(ValueError):
            IsolatedAssetsAPI(
                "0f0e5d2092a89be0ef3bf82c1f2b62bb", "synthetic-token",
                "cannainsider-3-production"
            )

    def test_exact_http_endpoints(self):
        from asset_session import IsolatedAssetsAPI
        from unittest.mock import patch

        worker = "cannainsider-assets-test-" + "a"*12
        api = IsolatedAssetsAPI(
            "0f0e5d2092a89be0ef3bf82c1f2b62bb", "synthetic-token", worker
        )

        with patch.object(
            api, "_post",
            return_value=(200, {"jwt":"synthetic"})
        ) as post:
            api.register({"manifest":{}})
            self.assertEqual(
                post.call_args.args[0],
                "/scripts/"+worker+"/assets-upload-session"
            )

            api.send("synthetic-jwt", b"asset", "multipart/form-data")
            self.assertEqual(
                post.call_args.args[0],
                "/assets/upload?base64=true"
            )
            self.assertEqual(
                post.call_args.args[1], "synthetic-jwt"
            )

            api.upload(b"bundle", "multipart/form-data")
            self.assertEqual(
                post.call_args.args[0],
                "/scripts/"+worker+"/versions?bindings_inherit=strict"
            )

    def test_failed_request_not_repeated(self):
        from asset_session import IsolatedAssetsAPI
        from unittest.mock import patch

        api = IsolatedAssetsAPI(
            "0f0e5d2092a89be0ef3bf82c1f2b62bb", "synthetic-token",
            "cannainsider-assets-test-"+"a"*12
        )

        with patch.object(
            api, "_post", side_effect=TimeoutError
        ) as post:
            with self.assertRaises(TimeoutError):
                api.upload(b"bundle", "multipart/form-data")
            self.assertEqual(post.call_count, 1)
