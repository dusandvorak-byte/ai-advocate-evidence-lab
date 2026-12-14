import hashlib
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import pdf_final_audit_identity as identity


def fake_runtime(root, *, script_paths=None):
    return {"schema": 1, "scripts": {p: hashlib.sha256((Path(root) / p).read_bytes()).hexdigest()
                                      for p in script_paths}, "runtime": "pinned", "policy": "pinned"}


class FinalAuditIdentityTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        for path in identity.dependency_paths(ROOT):
            dest = self.root / path
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / path, dest)
        self.patch = patch.object(identity, "engine_payload", side_effect=fake_runtime)
        self.patch.start()
        self.addCleanup(self.patch.stop)

    def test_real_dependency_scope(self):
        paths = identity.dependency_paths(ROOT)
        for expected in ("scripts/publication_redaction.py", "scripts/pdf_audit_ledger.py",
                         "scripts/pdf_audit_engine_fingerprint.py", "scripts/provenance_hardening_bridge.py",
                         "scripts/materialize-godot-state-text-pdfs.py",
                         "ops/shard-transfer/transfer_plan.py", "ops/pdf-runtime/run-offline-fragment.sh"):
            self.assertIn(expected, paths)
        self.assertNotIn("scripts/routine_publication.py", paths)
        self.assertNotIn("scripts/historical_validation_metadata.py", paths)

    def test_unrelated_source_edits_do_not_invalidate(self):
        before = identity.final_audit_fingerprint(self.root)
        p = self.root / "scripts/routine_publication.py"
        p.write_text("x = 1", encoding="utf-8")
        self.assertEqual(before, identity.final_audit_fingerprint(self.root))
        p.write_text("x = 2", encoding="utf-8")
        self.assertEqual(before, identity.final_audit_fingerprint(self.root))

    def test_actual_dependencies_invalidate(self):
        for rel in ("scripts/publication_redaction.py", "scripts/pdf_audit_ledger.py",
                    "scripts/materialize-godot-state-text-pdfs.py", "ops/pdf-runtime/run-offline-fragment.sh"):
            p = self.root / rel
            before = identity.final_audit_fingerprint(self.root)
            original = p.read_bytes()
            p.write_bytes(original + b"\n# test edit\n")
            self.assertNotEqual(before, identity.final_audit_fingerprint(self.root))
            p.write_bytes(original)

    def test_new_static_import_is_bound_transitively(self):
        p = self.root / "scripts/pdf_audit_ledger.py"
        p.write_bytes(p.read_bytes() + b"\nimport new_audit_helper\n")
        helper = self.root / "scripts/new_audit_helper.py"
        helper.write_text("import nested_audit_helper\n", encoding="utf-8")
        nested = self.root / "scripts/nested_audit_helper.py"
        nested.write_text("x = 1\n", encoding="utf-8")
        before = identity.final_audit_fingerprint(self.root)
        nested.write_text("x = 2\n", encoding="utf-8")
        self.assertNotEqual(before, identity.final_audit_fingerprint(self.root))

    def test_unknown_dynamic_loader_and_missing_source_do_not_narrow(self):
        p = self.root / "scripts/pdf_audit_ledger.py"
        p.write_bytes(p.read_bytes() + b"\n__import__('new_dynamic_helper')\n")
        with self.assertRaises(ValueError):
            identity.dependency_paths(self.root)
        with self.assertRaises(ValueError):
            identity.final_audit_fingerprint(self.root)
        p.unlink()
        with self.assertRaises(ValueError):
            identity.dependency_paths(self.root)

    def test_missing_transitive_import_and_unknown_external_module_fail_closed(self):
        p = self.root / "scripts/pdf_audit_ledger.py"
        original = p.read_bytes()
        p.write_bytes(original + b"\nimport new_audit_helper\n")
        with self.assertRaisesRegex(ValueError, "unresolved audit module"):
            identity.dependency_paths(self.root)
        helper = self.root / "scripts/new_audit_helper.py"
        helper.write_text("import missing_external_helper\n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "unresolved audit module"):
            identity.dependency_paths(self.root)
        helper.write_text("import hashlib\n", encoding="utf-8")
        self.assertIn("scripts/new_audit_helper.py", identity.dependency_paths(self.root))
        helper.unlink()
        with self.assertRaisesRegex(ValueError, "unresolved audit module"):
            identity.dependency_paths(self.root)

    def test_policy_and_runtime_remain_bound(self):
        before = identity.final_audit_fingerprint(self.root)
        for field in ("policy", "runtime"):
            def changed(root, *, script_paths=None):
                out = fake_runtime(root, script_paths=script_paths)
                out[field] = "changed"
                return out
            with patch.object(identity, "engine_payload", side_effect=changed):
                self.assertNotEqual(before, identity.final_audit_fingerprint(self.root))


if __name__ == "__main__":
    unittest.main()
