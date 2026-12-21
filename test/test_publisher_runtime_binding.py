"""Contract tests for the Publisher's read-only digest-bound launch path."""
import hashlib
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch


path = Path(__file__).resolve().parents[1] / "ops/release-pipeline/run_isolated_pdf_preflight.py"
spec = importlib.util.spec_from_file_location("preflight_runtime_test_target", path)
runtime = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = runtime
spec.loader.exec_module(runtime)


def sha(value):
    return hashlib.sha256(value).hexdigest()


class PublisherBindingTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.image = "ghcr.io/dusandvorak-byte/ai-advocate-evidence-lab/pdf-runtime@sha256:" + "1" * 64
        self.local_image = "sha256:" + "2" * 64
        self.module = self.write("inspector", b"synthetic module fixture")
        self.policy = self.write("policy", b"synthetic policy fixture")
        self.pdf = self.write("pdf", b"synthetic PDF fixture")
        self.data = {"schema": "cannainsider-private-cloud-intake-v1",
                     "status": "intake_bytes_verified", "materialized_bytes_verified": True,
                     "connector_snapshot_match": True, "document_id": "SYNTHETIC",
                     "declared_page_count": 1,
                     "candidate": {"sha256": sha(self.pdf.read_bytes()),
                                   "size_bytes": self.pdf.stat().st_size,
                                   "revision_id": "SYNTHETIC-REVISION"}}
        self.intake = self.write("intake", json.dumps(self.data).encode())
        self.value = {"schema": "cannainsider-publisher-runtime-binding-v1",
                      "backend": runtime.PUBLISHER_BACKEND, "image": self.image,
                      "module_sha256": sha(self.module.read_bytes()),
                      "policy_sha256": sha(self.policy.read_bytes())}
        self.record = self.write("binding", json.dumps(self.value).encode())
        self.binding = self.load(self.record)
        self.args = (self.image, self.module, self.pdf, self.intake, self.policy,
                     self.value["module_sha256"], self.data["candidate"]["sha256"],
                     self.value["policy_sha256"], 10)
        self.receipt = {"schema": "cannainsider-cloud-simple-pdf-preflight-v1",
                        "status": "development_preflight_completed",
                        "candidate_sha256": self.data["candidate"]["sha256"],
                        "candidate_size_bytes": self.pdf.stat().st_size,
                        "policy_sha256": self.value["policy_sha256"],
                        "publication_authorized": False, "published": False,
                        "contextual_review_required": True, "policy_authenticated": False,
                        "development_candidate": True,
                        "checks": ["qpdf_pypdf_text_and_structure_bound"],
                        "document_id": self.data["document_id"],
                        "source_revision_id": self.data["candidate"]["revision_id"]}

    def write(self, name, data):
        p = self.root / name
        p.write_bytes(data)
        return p

    def load(self, path):
        return runtime.read_publisher_binding(path, sha(path.read_bytes()))

    def checked(self, command, timeout=12):
        if command[0] == "info":
            return b"linux 2 true true true true"
        if command[:2] == ["image", "inspect"]:
            return json.dumps([{"Id": self.local_image, "RepoDigests": [self.image]}]).encode()
        if command[:2] == ["container", "create"]:
            self.assertTrue(any(" --publisher-poppler-free " in a for a in command))
            self.assertFalse(any("--development-without-poppler" in a for a in command))
            self.assertIn("--pull=never", command)
            self.assertIn("--read-only", command)
            self.assertIn("none", command)
            return b"container"
        if command[:2] == ["container", "inspect"]:
            if "--format" in command:
                return b'{"Status":"exited","ExitCode":0,"OOMKilled":false}'
            return b"[{}]"
        if command[:2] == ["container", "start"]:
            return json.dumps(self.receipt).encode()
        self.fail(f"unexpected synthetic Docker call: {command[0]}")

    def run_bound(self, *, candidate=None, intake_sha=None, args=None, **options):
        with patch.object(runtime, "checked", side_effect=self.checked), \
             patch.object(runtime, "attest") as attest, \
             patch.object(runtime, "remove_container") as cleanup:
            try:
                return json.loads(runtime.run_isolated(
                    *(args or self.args), publisher_binding=candidate or self.binding,
                    expected_intake_sha256=intake_sha or sha(self.intake.read_bytes()), **options))
            finally:
                self.assertEqual(attest.call_count, cleanup.call_count)

    def test_exact_publisher_launch_preserves_no_authorization_flags(self):
        result = self.run_bound()
        self.assertIs(result["publication_authorized"], False)
        self.assertIs(result["policy_authenticated"], False)
        self.assertIs(result["publisher_runtime_binding"]["production_ready"], False)
        self.assertEqual(result["publisher_runtime_binding"]["image"], self.image)
        self.assertEqual(result["publisher_runtime_binding"]["intake_sha256"], sha(self.intake.read_bytes()))

    def test_tampered_binding_hash(self):
        with self.assertRaisesRegex(RuntimeError, "binding byte hash"):
            runtime.read_publisher_binding(self.record, "3" * 64)

    def test_mutable_tag_or_foreign_registry_rejected(self):
        for image in (self.image.split("@")[0] + ":latest", self.image.replace("ghcr.io", "example.org")):
            candidate = {**self.value, "image": image}
            with self.subTest(image=image), self.assertRaisesRegex(RuntimeError, "invalid Publisher runtime binding"):
                self.load(self.write("altered", json.dumps(candidate).encode()))

    def test_module_policy_or_image_pin_mismatch(self):
        for index, value in ((0, self.image[:-1] + "3"), (5, "3" * 64), (7, "3" * 64)):
            args = list(self.args)
            args[index] = value
            with self.subTest(index=index), self.assertRaisesRegex(RuntimeError, "runtime binding mismatch"):
                self.run_bound(args=args)

    def test_development_flags_rejected(self):
        with self.assertRaisesRegex(RuntimeError, "development"):
            self.run_bound(development_without_poppler=True)

    def test_intake_pin_mismatch(self):
        with self.assertRaisesRegex(RuntimeError, "intake receipt pin differs"):
            self.run_bound(intake_sha="5" * 64)

    def test_no_intake_provenance(self):
        self.data["connector_snapshot_match"] = False
        self.write("intake", json.dumps(self.data).encode())
        with self.assertRaisesRegex(RuntimeError, "missing verified private intake"):
            self.run_bound()

    def test_old_check_or_other_document_cannot_masquerade_as_bound(self):
        mutations = {"checks": ["qpdf_pypdf_text_and_structure_development"],
                     "document_id": "OTHER", "source_revision_id": "OTHER"}
        for k, v in mutations.items():
            previous = self.receipt[k]
            try:
                self.receipt[k] = v
                with self.subTest(key=k), self.assertRaisesRegex(RuntimeError, "receipt source does not match"):
                    self.run_bound()
            finally:
                self.receipt[k] = previous


if __name__ == "__main__":
    unittest.main()
