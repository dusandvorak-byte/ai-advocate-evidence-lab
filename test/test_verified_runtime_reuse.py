"""No Docker, network, private PDFs or package-write permission needed."""
import copy
import hashlib
import importlib.util
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("reuse", ROOT / "ops/release-pipeline/verified_runtime_reuse.py")
reuse = importlib.util.module_from_spec(spec)
spec.loader.exec_module(reuse)


class CandidateTests(unittest.TestCase):
    def setUp(self):
        self.sha = "a" * 40
        self.repo = {"full_name": reuse.REPO, "id": 9}
        self.run = dict(id=42, run_attempt=1, status="completed", conclusion="success",
                        event="push", head_branch="main", path=reuse.WORKFLOW,
                        repository=self.repo, head_repository=self.repo, head_sha=self.sha)
        self.jobs = {"total_count": 2, "jobs": [
            dict(name=n, run_id=42, head_sha=self.sha, status="completed", conclusion="success")
            for n in ("build", "verify")]}
        self.artifact = dict(id=77, name=reuse.ARTIFACT, expired=False, size_in_bytes=999,
                             digest="sha256:" + "b" * 64, workflow_run=dict(id=42,
                             head_sha=self.sha, head_branch="main", repository_id=9,
                             head_repository_id=9))
        self.artifacts = dict(total_count=1, artifacts=[self.artifact])

    def select(self):
        return reuse.select_artifact(42, self.run, self.jobs, self.artifacts)

    def test_exact_authorized_source(self):
        self.assertEqual(self.select()["id"], 77)

    def test_retry_after_transport_failure(self):
        self.run["conclusion"] = "failure"
        self.jobs["jobs"].append(dict(name="publish_image", conclusion="failure"))
        self.jobs["total_count"] = 3
        self.assertEqual(self.select()["id"], 77)

    def test_reject_untrusted_source(self):
        for key, value in [("event", "pull_request"), ("head_branch", "feature"),
                           ("run_attempt", 2), ("path", "other.yml"), ("status", "in_progress"),
                           ("head_repository", {"id": 10, "full_name": "fork/repo"}),
                           ("conclusion", "cancelled")]:
            old = self.run[key]
            self.run[key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.select()
            self.run[key] = old

    def test_failed_or_skipped_verify_rejected(self):
        for value in ("failure", "skipped"):
            self.jobs["jobs"][1]["conclusion"] = value
            with self.assertRaises(ValueError):
                self.select()

    def test_expired_or_wrong_artifact_rejected(self):
        for key, value in [("expired", True), ("digest", ""), ("workflow_run", {"id": 43})]:
            old = self.artifact[key]
            self.artifact[key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.select()
            self.artifact[key] = old
        self.artifacts["artifacts"].append(copy.deepcopy(self.artifact))
        self.artifacts["total_count"] = 2
        with self.assertRaises(ValueError):
            self.select()

    def test_archive_roundtrip_and_tamper(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            archive = root / "archive.zip"
            payload = b"synthetic immutable archive"
            hash_ = hashlib.sha256(payload).hexdigest()
            image = "sha256:" + "c" * 64
            with zipfile.ZipFile(archive, "w") as z:
                z.writestr("runtime.tar.gz", payload)
                z.writestr("runtime.tar.gz.sha256", hash_ + "  runtime.tar.gz\n")
                z.writestr("image-id.txt", image + "\n")
            expected = "sha256:" + reuse.sha256(archive)
            self.assertEqual(reuse.extract_candidate(archive, expected, root / "ok"), (image, hash_))
            with self.assertRaises(ValueError):
                reuse.extract_candidate(archive, "sha256:" + "0" * 64, root / "bad")
            with zipfile.ZipFile(archive, "a") as z:
                z.writestr("../escape", "bad")
            with self.assertRaises(ValueError):
                reuse.extract_candidate(archive, "sha256:" + reuse.sha256(archive), root / "unsafe")

    def test_archive_hash_mismatch(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            archive = root / "bad.zip"
            with zipfile.ZipFile(archive, "w") as z:
                z.writestr("runtime.tar.gz", b"wrong")
                z.writestr("runtime.tar.gz.sha256", "0" * 64 + "  runtime.tar.gz\n")
                z.writestr("image-id.txt", "sha256:" + "c" * 64 + "\n")
            with self.assertRaises(ValueError):
                reuse.extract_candidate(archive, "sha256:" + reuse.sha256(archive), root / "bad")


class CompatibilityTests(unittest.TestCase):
    def test_transport_and_web_only_vs_runtime_and_verification(self):
        # Synthetic repo: compare actual build/verify definitions, not commit title.
        workflow = (ROOT / reuse.WORKFLOW).read_text()
        self.assertIn("needs.scope.outputs.mode == 'reuse'", workflow)
        self.assertIn("vars.CANNAINSIDER_RUNTIME_RELEASE_APPROVED_SHA == github.sha", workflow)
        self.assertIn("github.actor == github.repository_owner", workflow)
        self.assertIn("inputs.expected_main_sha == github.sha", workflow)
        cwd = Path.cwd()
        with tempfile.TemporaryDirectory() as tmp:
            try:
                os.chdir(tmp)
                def git(*args):
                    return subprocess.check_output(["git", *args], stderr=subprocess.DEVNULL).decode().strip()
                def put(name, value):
                    p = Path(name)
                    p.parent.mkdir(parents=True, exist_ok=True)
                    p.write_text(value)
                def commit():
                    git("add", ".")
                    git("-c", "user.name=Test", "-c", "user.email=test@example.invalid", "commit", "-m", "test")
                    return git("rev-parse", "HEAD")
                git("init")
                old = workflow.replace("    needs: scope\n    if: needs.scope.outputs.mode == 'build'\n", "", 1)
                put(reuse.WORKFLOW, old)
                put("ops/pdf-runtime/Dockerfile.candidate", "FROM base")
                base = commit()
                put(reuse.WORKFLOW, workflow.replace("max-concurrent-uploads", "transport-setting"))
                put("web/assets/design.css", "body{}")
                put(reuse.HELPER, "# transport helper")
                put(reuse.TEST, "# reuse tests")
                transport = commit()
                self.assertTrue(reuse.compatible(base, transport))
                put("ops/pdf-runtime/Dockerfile.candidate", "FROM different")
                self.assertFalse(reuse.compatible(base, commit()))
                put("ops/pdf-runtime/Dockerfile.candidate", "FROM base")
                put(reuse.WORKFLOW, workflow.replace("docker build --no-cache", "docker build"))
                self.assertFalse(reuse.compatible(base, commit()))
                with self.assertRaises(ValueError):
                    reuse.compatible("0" * 40, base)
            finally:
                os.chdir(cwd)


if __name__ == "__main__":
    unittest.main()
