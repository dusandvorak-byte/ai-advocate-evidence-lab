"""Synthetic tests of read-only coverage; no real evidence or secrets."""
import importlib.util
from pathlib import Path
import tempfile
import unittest

spec = importlib.util.spec_from_file_location("cache_coverage", Path(__file__).with_name("cache_coverage.py"))
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


class FakeCache:
    def __init__(self):
        self.calls = []
    def inspect(self, path, digest, scope, identity, scan):
        self.calls.append((path.name, digest, scope, identity))
        if path.name.startswith("miss"):
            scan(path)
        return {"authenticated": True}


class CoverageTests(unittest.TestCase):
    def test_strict_only_for_zero_new_pdfs_and_unchanged_dependencies(self):
        receipt = {"scope": "trusted-append-only-web-v1", "source_sha": "head", "new_pdf_count": 0}
        self.assertTrue(m.strict_mode(receipt, "head", ["web/index.html"], ["scanner.py"]))
        self.assertFalse(m.strict_mode(receipt, "head", ["scanner.py"], ["scanner.py"]))
        self.assertFalse(m.strict_mode(receipt | {"new_pdf_count": 1}, "head", [], []))
        self.assertFalse(m.strict_mode(receipt | {"scope": "trusted-archive-repair-web-v1", "repair_pdf_count": 1}, "head", [], []))
        for bad in [{"new_pdf_count": -1}, {"new_pdf_count": True}, {"source_sha": "other"}, {"scope": "other"}]:
            with self.assertRaises(ValueError):
                m.strict_mode(receipt | bad, "head", [], [])

    def test_bounded_cache_recovery(self):
        for missing in (0, 1, 2):
            self.assertTrue(m.bounded_cache_recovery({"hits": 450, "missing": missing, "engine_unavailable": False}))
        for result in (
            {"hits": 449, "missing": 3, "engine_unavailable": False},
            {"hits": 450, "missing": 2, "engine_unavailable": True},
            {"hits": 0, "missing": 2, "engine_unavailable": False},
            {"hits": 450, "missing": True, "engine_unavailable": False},
            {"hits": 450, "missing": -1, "engine_unavailable": False},
        ):
            self.assertFalse(m.bounded_cache_recovery(result))

    def test_exact_cache_only_never_scans_on_miss(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            paths = [root / n for n in ("hit.pdf", "miss.pdf", "scoped.pdf")]
            for p in paths:
                p.write_bytes(p.name.encode())
            cache = FakeCache()
            def scoped(p, digest, length, **kwargs):
                return ("v2-identity",) if p.name == "scoped.pdf" else None
            self.assertEqual(m.coverage(paths, cache, scoped, "v1-identity", (root,), root/"registry"),
                             {"hits": 2, "missing": 1, "engine_unavailable": False})
            self.assertEqual([x[2:] for x in cache.calls],
                             [("v1", "v1-identity"), ("v1", "v1-identity"), ("v2-exact", "v2-identity")])
            self.assertEqual(m.coverage(paths, None, scoped, "", (root,), root/"registry"),
                             {"hits": 0, "missing": 3, "engine_unavailable": True})

    def test_exact_mirror_dedup_and_generator_scope(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            a, b, c = [root / n for n in ("a.pdf", "b.pdf", "c.pdf")]
            a.write_bytes(b"same")
            b.write_bytes(b"same")
            c.write_bytes(b"different")
            self.assertEqual(m.representative_paths([c, b, a], [b]), [b, a, c])

    def test_offline_classification_without_git(self):
        from unittest.mock import patch
        receipt = {"scope": "trusted-append-only-web-v1", "source_sha": "head", "new_pdf_count": 0}
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / ".git").mkdir()
            (root / ".git" / "HEAD").write_text("head\n", encoding="ascii")
            with patch.object(m, "ROOT", root), patch.object(m.subprocess, "check_output", side_effect=AssertionError("no Git")):
                self.assertTrue(m.offline_classification(receipt, "head", "presentation"))
                self.assertFalse(m.offline_classification(receipt, "head", "normal"))
                with self.assertRaises(ValueError):
                    m.offline_classification(receipt | {"new_pdf_count": 5}, "head", "presentation")
                with self.assertRaises(ValueError):
                    m.offline_classification(receipt, "other", "presentation")
                with self.assertRaises(ValueError):
                    m.offline_classification(receipt, "head", "bad")

    def test_bad_scope_is_not_swallowed(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)/"a.pdf"
            p.write_bytes(b"pdf")
            def scoped(*args, **kwargs):
                raise ValueError("policy mismatch")
            with self.assertRaises(ValueError):
                m.coverage([p], FakeCache(), scoped, "", (p.parent,), p)

if __name__ == "__main__":
    unittest.main()
