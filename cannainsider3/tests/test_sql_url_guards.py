"""Regression test for staging URL guards; no network or production writes.
Run: python3 cannainsider3/tests/test_sql_url_guards.py
"""
import itertools
import pathlib
import sqlite3
import unittest

MIGRATIONS = pathlib.Path(__file__).resolve().parents[1] / "migrations"

class URLGuards(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.execute("CREATE TABLE publications (id INTEGER PRIMARY KEY, url_path TEXT NOT NULL)")
        for prefix in ("0004", "0005", "0006"):
            paths = list(MIGRATIONS.glob(prefix + "_*.sql"))
            self.assertEqual(len(paths), 1)
            self.db.executescript(paths[0].read_text(encoding="utf-8"))
        self.db.execute("INSERT INTO publications VALUES (1, '/baseline.pdf')")

    def rejected(self, path):
        with self.subTest(path=path, operation="insert"):
            with self.assertRaises(sqlite3.IntegrityError):
                self.db.execute("INSERT INTO publications(url_path) VALUES (?)", (path,))
        with self.subTest(path=path, operation="update"):
            with self.assertRaises(sqlite3.IntegrityError):
                self.db.execute("UPDATE publications SET url_path=? WHERE id=1", (path,))
        self.assertEqual(self.db.execute("SELECT url_path FROM publications WHERE id=1").fetchone()[0], "/baseline.pdf")

    def test_nested_hex(self):
        def forms(c):
            return {c, c.upper(), "%" + format(ord(c), "02x"), "%" + format(ord(c.upper()), "02x")}
        for a,b in itertools.product("0123456789abcdef", repeat=2):
            for x,y in itertools.product(forms(a), forms(b)):
                self.rejected("/a%25" + x + y + ".pdf")

    def test_reserved_and_malformed(self):
        for path in ("/%70rivate/a.pdf", "/%69ntake/a.pdf", "/%61dmin/a.pdf", "/%61pi/a.pdf", "/a%zz.pdf", "/a%"):
            self.rejected(path)

    def test_ordinary(self):
        for path in ("/a%20b.pdf", "/%C4%8Desk%C3%BD.pdf", "/a%25.pdf"):
            self.db.execute("INSERT INTO publications(url_path) VALUES (?)", (path,))
            self.db.execute("UPDATE publications SET url_path=? WHERE id=1", (path,))

if __name__ == "__main__":
    unittest.main()
