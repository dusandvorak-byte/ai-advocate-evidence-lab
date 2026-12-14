"""Synthetic tests of read-only coverage; no real evidence or secrets."""
import importlib.util
from pathlib import Path
import tempfile
import unittest
import json
from unittest.mock import patch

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

    def test_offline_context_does_not_invoke_git_and_binds_sources(self):
        context = {"source": "a"*40, "prior": "b"*40, "changed": ["web/index.html", ""]}
        with patch.dict(m.os.environ, {"EVIDENCE_LAB_OFFLINE_FRAGMENT": "1",
                                      "EVIDENCE_LAB_CACHE_GIT_CONTEXT": json.dumps(context)}):
            with patch.object(m, "host_git_context", side_effect=AssertionError("Git unavailable")):
                self.assertEqual(m.git_context(context["source"], context["prior"]), context)
                with self.assertRaises(ValueError):
                    m.git_context("c"*40, context["prior"])
                with self.assertRaises(ValueError):
                    m.git_context(context["source"], "c"*40)
        for invalid in [[], {"source": "a"*40, "prior": "b"*40, "changed": [123]}]:
            with patch.dict(m.os.environ, {"EVIDENCE_LAB_OFFLINE_FRAGMENT": "1",
                                          "EVIDENCE_LAB_CACHE_GIT_CONTEXT": json.dumps(invalid)}):
                with self.assertRaises(ValueError):
                    m.git_context("a"*40, "b"*40)

    def test_host_context_verifies_head_and_ancestry(self):
        source, prior = "a"*40, "b"*40
        with patch.object(m.subprocess, "check_output", side_effect=[source+"\\n", b"web/index.html\\x00"]):
            with patch.object(m.subprocess, "run") as verify:
                self.assertEqual(m.host_git_context(source, prior),
                                 {"source": source, "prior": prior, "changed": ["web/index.html", ""]})
                verify.assert_called_once_with(["git", "merge-base", "--is-ancestor", prior, source],
                                               cwd=m.ROOT, check=True)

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
