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

if __name__ == "__main__":
    unittest.main()
