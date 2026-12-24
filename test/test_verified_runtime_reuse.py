"""No Docker, network, private PDFs or package-write permission needed."""
import copy
import hashlib
import importlib.util
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch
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


class ProducerAttestationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.cwd = Path.cwd()
        os.chdir(self.root)
        subprocess.check_call(["git", "init", "-q"])
        self.env = patch.dict(os.environ, {"RUNNER_ARCH":"X64", "DOCKER_DEFAULT_PLATFORM":""})
        self.env.start()
        self.put(reuse.WORKFLOW, (ROOT / reuse.WORKFLOW).read_bytes())
        for name in reuse.BUILD_INPUTS | reuse.VERIFY_ONLY:
            self.put(reuse.CONTEXT + "/" + name, ("synthetic " + name).encode())
        self.base = self.commit()
        self.recipe = self.git("rev-parse", self.base + ":" + reuse.CONTEXT + "/Dockerfile.candidate")
        self.recipe_pin = patch.object(reuse, "REVIEWED_RECIPE_BLOB", self.recipe)
        self.recipe_pin.start()
        self.env_main = patch.dict(os.environ, {"GITHUB_REPOSITORY":reuse.REPO,
            "GITHUB_REF":"refs/heads/main", "GITHUB_EVENT_NAME":"push",
            "GITHUB_WORKFLOW_REF":reuse.REPO + "/" + reuse.WORKFLOW + "@refs/heads/main",
            "GITHUB_JOB":"verify", "GITHUB_RUN_ATTEMPT":"1", "GITHUB_RUN_ID":"42",
            "GITHUB_SHA":self.base})
        self.env_main.start()
    def tearDown(self):
        self.env_main.stop()
        self.recipe_pin.stop()
        self.env.stop()
        os.chdir(self.cwd)
        self.temp.cleanup()
    def git(self, *args):
        return subprocess.check_output(["git",*args],stderr=subprocess.DEVNULL).decode().strip()
    def put(self,path,body):
        p=self.root/path
        p.parent.mkdir(parents=True,exist_ok=True)
        p.write_bytes(body)
    def commit(self):
        self.git("add","-A")
        self.git("-c","user.name=Test","-c","user.email=test@example.invalid",
                 "commit","-qm","synthetic")
        return self.git("rev-parse","HEAD")
    def fingerprint(self,target=None):
        return reuse.dependency_fingerprint(target or self.base)
    def test_exact_fingerprint_deterministic_and_nine_inputs(self):
        value=self.fingerprint()
        self.assertTrue(value["eligible"])
        self.assertEqual(value,self.fingerprint())
        self.assertEqual(len(value["inputs"]),9)
        self.assertNotIn("run-offline-fragment",str(value))
        identity=dict(value);identity.pop("eligible");digest=identity.pop("fingerprint_sha256")
        self.assertEqual(digest,hashlib.sha256(reuse.canonical_bytes(identity)).hexdigest())
    def test_wrapper_modes_and_bytes_are_verify_only(self):
        value=self.fingerprint()
        p=self.root/reuse.CONTEXT/"run-offline-fragment.sh"
        p.chmod(0o755)
        self.assertEqual(value,self.fingerprint(self.commit()))
        p.write_bytes(b"changed wrapper")
        self.assertEqual(value,self.fingerprint(self.commit()))
    def test_dependency_pin_changes_and_dependency_mode_change_fingerprint(self):
        value=self.fingerprint()
        for name in ("requirements.candidate.sha256.txt","os-archives.pinned.sha256.txt",
                     "fetch_pinned_qpdf_source.py","build_patched_pymupdf.py",
                     "pymupdf-source-pins.json","verify_qpdf_linkage.py"):
            with self.subTest(name=name):
                self.put(reuse.CONTEXT+"/"+name,b"changed dependency")
                observed=self.fingerprint(self.commit())
                self.assertTrue(observed["eligible"]);self.assertNotEqual(value,observed)
                value=observed
        p=self.root/reuse.CONTEXT/"requirements.candidate.sha256.txt";p.chmod(0o755)
        observed=self.fingerprint(self.commit())
        self.assertTrue(observed["eligible"]);self.assertNotEqual(value,observed)
    def test_recipe_change_and_invocation_change_ineligible(self):
        recipe=self.root/reuse.CONTEXT/"Dockerfile.candidate"
        recipe.write_bytes(b"FROM other")
        self.assertFalse(self.fingerprint(self.commit())["eligible"])
        recipe.write_bytes(b"synthetic Dockerfile.candidate")
        self.assertTrue(self.fingerprint(self.commit())["eligible"])
        wf=self.root/reuse.WORKFLOW
        wf.write_text(wf.read_text().replace("docker build --no-cache","docker build --pull"))
        self.assertFalse(self.fingerprint(self.commit())["eligible"])
    def test_unknown_context_including_dockerignore_ineligible(self):
        p=self.root/reuse.CONTEXT/".dockerignore"
        p.write_text("*.py")
        self.assertFalse(self.fingerprint()["eligible"])  # untracked actual context
        self.assertFalse(self.fingerprint(self.commit())["eligible"]) # tracked
    def test_dirty_workspace_symlink_and_wrong_arch_ineligible(self):
        p=self.root/reuse.CONTEXT/"pymupdf-source-pins.json"
        original=p.read_bytes()
        p.write_bytes(b"tamper")
        self.assertFalse(self.fingerprint()["eligible"])
        p.write_bytes(original);p.unlink()
        p.symlink_to(self.root/reuse.CONTEXT/"Dockerfile.candidate")
        self.assertFalse(self.fingerprint()["eligible"])
        p.unlink();p.write_bytes(original)
        with patch.dict(os.environ,{"RUNNER_ARCH":"ARM64"}):
            self.assertFalse(self.fingerprint()["eligible"])
        with patch.dict(os.environ,{"DOCKER_DEFAULT_PLATFORM":"linux/arm64"}):
            self.assertFalse(self.fingerprint()["eligible"])
    def test_wrong_checkout_fails(self):
        with self.assertRaisesRegex(ValueError,"Target checkout mismatch"):
            self.fingerprint("0"*40)
    def export(self):
        export=self.root/"export";export.mkdir()
        image="sha256:"+"a"*64;payload=b"synthetic immutable archive"
        archive_sha=hashlib.sha256(payload).hexdigest()
        (export/"runtime.tar.gz").write_bytes(payload)
        (export/"runtime.tar.gz.sha256").write_text(archive_sha+"  runtime.tar.gz\n")
        (export/"image-id.txt").write_text(image+"\n")
        reuse.write_exact_json(export/"dependency-inputs.json",self.fingerprint())
        return export,image,archive_sha
    def produce(self,export,image,archive_sha,**kwargs):
        return reuse.producer_evidence(self.base,export,image,archive_sha,
                 kwargs.get("platform","linux/amd64"),kwargs.get("artifact_id","77"),
                 kwargs.get("artifact_digest","b"*64))
    def test_verified_base_evidence_not_authority(self):
        export,image,archive_sha=self.export()
        value=self.produce(export,image,archive_sha)
        self.assertEqual(value["source_run"],42)
        self.assertEqual(value["archive_sha256"],archive_sha)
        self.assertEqual(value["artifact_id"],77)
        self.assertEqual(value["artifact_zip_digest"],"sha256:"+"b"*64)
        self.assertEqual(value["producer_mode"],"full-build")
        self.assertFalse(value["runtime_release_authorized"])
        self.assertFalse(value["publication_authorized"])
    def test_reject_pr_rerun_wrong_job_main_workflow_and_identity(self):
        export,image,archive_sha=self.export()
        for key,val in (("GITHUB_EVENT_NAME","pull_request"),("GITHUB_RUN_ATTEMPT","2"),
                        ("GITHUB_JOB","build"),("GITHUB_REF","refs/heads/feature"),
                        ("GITHUB_WORKFLOW_REF","another/workflow"),("GITHUB_REPOSITORY","fork/repo"),
                        ("GITHUB_SHA","f"*40)):
            with self.subTest(key=key),patch.dict(os.environ,{key:val}),self.assertRaises(ValueError):
                self.produce(export,image,archive_sha)
        for kwargs in ({"platform":"linux/arm64"},{"artifact_id":"0"},{"artifact_digest":"bogus"}):
            with self.subTest(kwargs=kwargs),self.assertRaises(ValueError):
                self.produce(export,image,archive_sha,**kwargs)
    def test_reject_tampered_archive_image_and_fingerprint(self):
        export,image,archive_sha=self.export()
        p=export/"runtime.tar.gz";old=p.read_bytes();p.write_bytes(b"tampered")
        with self.assertRaisesRegex(ValueError,"archive bytes changed"):self.produce(export,image,archive_sha)
        p.write_bytes(old)
        p=export/"image-id.txt";old=p.read_bytes();p.write_text("sha256:"+"c"*64+"\n")
        with self.assertRaisesRegex(ValueError,"image ID sidecar differs"):self.produce(export,image,archive_sha)
        p.write_bytes(old)
        p=export/"dependency-inputs.json";old=p.read_bytes();value=self.fingerprint()
        value["fingerprint_sha256"]="0"*64;p.write_bytes(reuse.canonical_bytes(value))
        with self.assertRaisesRegex(ValueError,"fingerprint changed"):self.produce(export,image,archive_sha)
        p.write_bytes(b'{"eligible":true,"eligible":false}\n')
        with self.assertRaisesRegex(ValueError,"Duplicate"):self.produce(export,image,archive_sha)
    def test_no_producer_if_dependency_context_ineligible(self):
        export,image,archive_sha=self.export()
        with patch.dict(os.environ,{"RUNNER_ARCH":"ARM64"}):
            (export/"dependency-inputs.json").write_bytes(reuse.canonical_bytes(self.fingerprint()))
            self.assertIsNone(self.produce(export,image,archive_sha))
    def test_workflow_stage1_keeps_full_build_and_publish_gate(self):
        workflow=(ROOT/reuse.WORKFLOW).read_text()
        self.assertIn("if: needs.scope.outputs.mode == 'build'",workflow)
        self.assertIn("docker build --no-cache",workflow)
        self.assertIn("name: verified-dependency-runtime-producer",workflow)
        self.assertIn("github.event_name == 'push' && github.ref == 'refs/heads/main' && github.run_attempt == 1",workflow)
        self.assertGreater(workflow.index("Bind exact dependency-only producer"),workflow.index("Store the candidate archive"))
        self.assertNotIn("REUSE_BASE_AND_VERIFY",workflow)
        self.assertIn("github.actor == github.repository_owner",workflow)
        self.assertIn("vars.CANNAINSIDER_RUNTIME_RELEASE_APPROVED_SHA == github.sha",workflow)


if __name__ == "__main__":
    unittest.main()
