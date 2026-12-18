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
    def test_multiple_buckets(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            for name in ("index.html", "cs.html", "en.html"):
                (root / name).write_bytes(name.encode())
            calls = []
            def register(payload):
                return {
                    "jwt": "session",
                    "buckets": [[v["hash"]] for v in
                                payload["manifest"].values()]
                }
            def send(jwt, body, ctype):
                self.assertEqual(jwt, "session")
                calls.append(body)
                if len(calls) < 3:
                    return 202, {}
                return 201, {"jwt": "complete"}
            self.assertEqual(
                upload_session(root, register, send, lambda: None),
                "complete"
            )
            self.assertEqual(len(calls), 3)

    def test_invalid_intermediate_response(self):
        for response in (
            (200, {}),
            (201, {"jwt": "premature"}),
            (202, {"jwt": "unexpected"})
        ):
            with self.subTest(status=response[0]):
                with tempfile.TemporaryDirectory() as d:
                    root = Path(d)
                    (root / "cs.html").write_bytes(b"CZ")
                    (root / "en.html").write_bytes(b"EN")
                    calls = []
                    def register(payload):
                        return {
                            "jwt": "session",
                            "buckets": [[v["hash"]] for v in
                                        payload["manifest"].values()]
                        }
                    def send(*args):
                        calls.append(1)
                        return response
                    with self.assertRaisesRegex(
                        ValueError, "Invalid intermediate asset response"
                    ):
                        upload_session(
                            root, register, send, lambda: None
                        )
                    self.assertEqual(len(calls), 1)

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


class ProductionIsolationTest(unittest.TestCase):
    def test_exact_production_target(self):
        from asset_session import ProductionAssetsAPI
        account = "7540766bdc2bb6a90073c511ae0643c4"
        worker = "cannainsider-3-production"
        api = ProductionAssetsAPI(account, "test-token", worker)
        self.assertEqual(api.worker, worker)
        self.assertTrue(api.base.endswith(account + "/workers"))

    def test_reject_foreign_targets(self):
        from asset_session import ProductionAssetsAPI
        prod = "7540766bdc2bb6a90073c511ae0643c4"
        sandbox = "0f0e5d2092a89be0ef3bf82c1f2b62bb"
        for account, worker in [
            (sandbox, "cannainsider-3-production"),
            (prod, "foreign-worker"),
            (prod, "cannainsider-assets-test-e1b6ae01afe8"),
        ]:
            with self.assertRaises(ValueError):
                ProductionAssetsAPI(account, "test-token", worker)

    def test_migration_and_duplicate_reservation(self):
        import sqlite3
        from contextlib import closing
        from pathlib import Path
        from asset_session import reserve_cloud_attempt
        sql = Path(__file__).with_name(
            "publisher-asset-reservation.sql"
        ).read_text()
        with closing(sqlite3.connect(":memory:")) as db:
            db.row_factory = sqlite3.Row
            db.executescript(sql)
            db.executescript(sql)

            def query(statement):
                with db:
                    return [dict(row) for row in db.execute(statement)]

            anchor = "817b9032-dcd9-451f-a183-eeed753a8429"
            tag = "mirror-" + "a" * 40
            self.assertTrue(reserve_cloud_attempt(query, anchor, tag))
            self.assertFalse(reserve_cloud_attempt(query, anchor, tag))
            self.assertEqual(
                query("SELECT anchor,tag FROM publisher_asset_attempts"),
                [{"anchor": anchor, "tag": tag}]
            )
