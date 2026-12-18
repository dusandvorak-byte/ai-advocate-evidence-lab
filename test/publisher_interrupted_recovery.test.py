import ast
import re
import sqlite3
import unittest
from pathlib import Path
from types import SimpleNamespace

source = Path("cannainsider3/activate-public-mirror.py")
tree = ast.parse(source.read_text(encoding="utf-8"))

names = {"resume_pointer_sql", "restore_interrupted_pointer"}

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

assert len(module.body) == 2
exec(compile(module, str(source), "exec"), ns)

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

if __name__ == "__main__":
    unittest.main()
