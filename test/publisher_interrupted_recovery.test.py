import ast
import re
import sqlite3
import unittest
from pathlib import Path
from types import SimpleNamespace

source = Path("cannainsider3/activate-public-mirror.py")
tree = ast.parse(source.read_text(encoding="utf-8"))

names = {
    "resume_pointer_sql",
    "restore_interrupted_pointer",
    "reconcile_interrupted"
}

def require(condition, message):
    if not condition:
        raise ValueError(message)

ns = {
    "require": require,
    "sync": SimpleNamespace(COMMIT=re.compile(r"[a-f0-9]{40}"))
}

module = ast.Module(
    body=[n for n in tree.body
          if isinstance(n, ast.FunctionDef) and n.name in names],
    type_ignores=[]
)

if len(module.body) == 2:
    candidates = []
    for folder in ("cannainsider3", "ops"):
        for path in Path(folder).rglob("*.py"):
            if path.name.startswith("test"):
                continue
            try:
                parsed = ast.parse(
                    path.read_text(encoding="utf-8-sig")
                )
            except (SyntaxError, UnicodeError):
                continue
            for node in parsed.body:
                if isinstance(node, ast.FunctionDef):
                    if node.name == "reconcile_interrupted":
                        candidates.append((path, node))

    assert len(candidates) == 1, [
        str(path) for path, node in candidates
    ]

    path, node = candidates[0]
    print("Recovery implementation:", path)
    module.body.append(node)

import uuid
ns["uuid"] = uuid

assert len(module.body) == 3
exec(compile(module, str(source), "exec"), ns)

import importlib.util
import sys

capsule_path = Path(
    "ops/release-pipeline/publisher_capsule.py"
).resolve()

spec = importlib.util.spec_from_file_location(
    "publisher_capsule", capsule_path
)

capsule = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = capsule
spec.loader.exec_module(capsule)

ns["reconcile_interrupted"] = capsule.reconcile_interrupted

restore = ns["restore_interrupted_pointer"]

OLD = "a" * 40
NEW = "b" * 40
FOREIGN = "c" * 40

class InterruptedRecoveryTest(unittest.TestCase):

    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.row_factory = sqlite3.Row
        self.db.execute(
            "CREATE TABLE runtime_pointer "
            "(singleton INTEGER PRIMARY KEY, revision TEXT)"
        )
        self.worker = "old-worker"

    def query(self, sql):
        return [dict(r) for r in self.db.execute(sql).fetchall()]

    def seed(self, revision):
        if revision is not None:
            self.db.execute(
                "INSERT INTO runtime_pointer VALUES(1,?)",
                (revision,)
            )

    def pointer(self):
        rows = self.query("SELECT revision FROM runtime_pointer")
        return rows[0]["revision"] if rows else None

    def recover(self, prior=OLD):
        return restore(
            self.query, lambda: self.worker,
            prior, NEW, "old-worker"
        )

    def test_interrupted_switch(self):
        self.seed(NEW)
        self.assertTrue(self.recover())
        self.assertEqual(self.pointer(), OLD)

    def test_already_restored(self):
        self.seed(OLD)
        self.assertTrue(self.recover())
        self.assertEqual(self.pointer(), OLD)

    def test_foreign_pointer(self):
        self.seed(FOREIGN)
        with self.assertRaises(ValueError):
            self.recover()
        self.assertEqual(self.pointer(), FOREIGN)

    def test_foreign_worker(self):
        self.seed(NEW)
        self.worker = "foreign-worker"
        with self.assertRaises(ValueError):
            self.recover()
        self.assertEqual(self.pointer(), NEW)

    def test_initial_release_rollback(self):
        self.seed(NEW)
        self.assertTrue(self.recover(None))
        self.assertIsNone(self.pointer())

    def test_repeated_recovery(self):
        self.seed(NEW)
        self.assertTrue(self.recover())
        self.assertTrue(self.recover())
        self.assertEqual(self.pointer(), OLD)


class WorkerD1RecoveryTest(InterruptedRecoveryTest):

    OLD_WORKER = "11111111-1111-4111-8111-111111111111"
    NEW_WORKER = "22222222-2222-4222-8222-222222222222"

    def reconcile(self):
        def active():
            return self.worker

        def deploy(version):
            self.worker = version

        def readback(version):
            return self.worker == version and self.pointer() == NEW

        def rollback_readback(version):
            restore(
                self.query, active,
                OLD, NEW, self.OLD_WORKER
            )
            return self.worker == version and self.pointer() == OLD

        return ns["reconcile_interrupted"](
            self.OLD_WORKER,
            self.NEW_WORKER,
            active,
            readback,
            deploy,
            rollback_readback
        )

    def test_old_worker_new_d1(self):
        self.worker = self.OLD_WORKER
        self.seed(NEW)
        self.assertEqual(
            self.reconcile(),
            "previous_version_verified"
        )
        self.assertEqual(self.pointer(), OLD)

    def test_new_worker_new_d1(self):
        self.worker = self.NEW_WORKER
        self.seed(NEW)
        self.assertEqual(self.reconcile(), "published")
        self.assertEqual(self.pointer(), NEW)

    def test_new_worker_old_d1(self):
        self.worker = self.NEW_WORKER
        self.seed(OLD)
        self.assertEqual(
            self.reconcile(),
            "deployment_failed_rolled_back"
        )
        self.assertEqual(self.worker, self.OLD_WORKER)
        self.assertEqual(self.pointer(), OLD)

    def test_old_worker_old_d1(self):
        self.worker = self.OLD_WORKER
        self.seed(OLD)
        self.assertEqual(
            self.reconcile(),
            "previous_version_verified"
        )
        self.assertEqual(self.pointer(), OLD)



class RecoveryProvenanceTest(unittest.TestCase):

    def setUp(self):
        import ast
        import hashlib
        from types import SimpleNamespace
        from pathlib import Path

        source = Path("cannainsider3/activate-public-mirror.py")
        tree = ast.parse(source.read_text(encoding="utf-8"))

        nodes = [
            n for n in ast.walk(tree)
            if isinstance(n, ast.FunctionDef)
            and n.name == "verify_recovery_provenance"
        ]

        self.assertEqual(len(nodes), 1)

        self.auth = "a" * 40
        self.target = "b" * 40
        self.candidate = b"authorized manifest"
        self.digest = hashlib.sha256(self.candidate).hexdigest()

        self.rows = [{
            "authorization_sha": self.auth,
            "manifest_sha256": self.digest
        }]

        def require(condition, message):
            if not condition:
                raise ValueError(message)

        def query(sql):
            self.assertIn(self.target, sql)
            self.assertIn("runtime_release", sql)
            return self.rows

        scope = {
            "require": require,
            "recovery_query": query,
            "target": self.target,
            "args": SimpleNamespace(
                authorization_ref=self.auth
            ),
            "candidate": self.candidate,
            "sha": lambda b: hashlib.sha256(b).hexdigest()
        }

        module = ast.Module(
            body=nodes,
            type_ignores=[]
        )

        exec(compile(module, str(source), "exec"), scope)

        self.verify = scope["verify_recovery_provenance"]

    def test_exact_authorization_and_manifest(self):
        self.verify()

    def test_foreign_authorization_rejected(self):
        self.rows[0]["authorization_sha"] = "c" * 40
        with self.assertRaises(ValueError):
            self.verify()

    def test_foreign_manifest_rejected(self):
        self.rows[0]["manifest_sha256"] = "d" * 64
        with self.assertRaises(ValueError):
            self.verify()

    def test_missing_release_rejected(self):
        self.rows = []
        with self.assertRaises(ValueError):
            self.verify()

    def test_duplicate_release_rejected(self):
        self.rows.append(dict(self.rows[0]))
        with self.assertRaises(ValueError):
            self.verify()

    def test_changed_provenance_after_initial_check(self):
        self.verify()
        self.rows[0]["authorization_sha"] = "e" * 40
        with self.assertRaises(ValueError):
            self.verify()




class WebActivationPointerTest(unittest.TestCase):

    def setUp(self):
        import ast
        from pathlib import Path

        source = Path("cannainsider3/activate-public-mirror.py")
        tree = ast.parse(source.read_text(encoding="utf-8-sig"))

        nodes = [
            n for n in ast.walk(tree)
            if isinstance(n, ast.FunctionDef)
            and n.name == "verify_web_activation_pointer"
        ]

        self.assertEqual(len(nodes), 1)
        self.target = "a" * 40
        self.rows = [{"revision": self.target}]

        def require(condition, message):
            if not condition:
                raise ValueError(message)

        def query(account, token, dbid, sql):
            self.assertEqual(account, "test-account")
            self.assertEqual(token, "dedicated-test-token")
            self.assertEqual(dbid, "test-db")
            self.assertEqual(
                sql,
                "SELECT revision FROM runtime_pointer WHERE singleton=1"
            )
            return self.rows

        scope = {
            "require": require,
            "cf_d1_query": query,
            "account": "test-account",
            "web_d1_token": "dedicated-test-token",
            "web_dbid": "test-db",
            "target": self.target
        }

        exec(
            compile(
                ast.Module(body=nodes, type_ignores=[]),
                str(source),
                "exec"
            ),
            scope
        )

        self.verify = scope["verify_web_activation_pointer"]

    def test_exact_document_revision(self):
        self.verify()

    def test_foreign_revision_rejected(self):
        self.rows = [{"revision": "b" * 40}]
        with self.assertRaises(ValueError):
            self.verify()

    def test_missing_pointer_rejected(self):
        self.rows = []
        with self.assertRaises(ValueError):
            self.verify()

    def test_duplicate_pointer_rejected(self):
        self.rows.append(dict(self.rows[0]))
        with self.assertRaises(ValueError):
            self.verify()

    def test_revision_changed_after_verification(self):
        self.verify()
        self.rows = [{"revision": "c" * 40}]
        with self.assertRaises(ValueError):
            self.verify()


if __name__ == "__main__":
    unittest.main()
