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
            "GITHUB_JOB":"verify", "DEPENDENCY_BUILD_MODE":"full-build", "GITHUB_RUN_ATTEMPT":"1", "GITHUB_RUN_ID":"42",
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
    def test_exact_producer_git_dependency_closure_matches_current_fingerprint(self):
        original=self.fingerprint();reuse.source_dependency_inputs(self.base,original)
        p=self.root/reuse.CONTEXT/"run-offline-fragment.sh";p.chmod(0o755)
        current=self.commit();reuse.source_dependency_inputs(self.base,self.fingerprint(current))
        self.put(reuse.CONTEXT+"/pymupdf-source-pins.json",b"changed")
        current=self.commit()
        with self.assertRaises(ValueError):reuse.source_dependency_inputs(self.base,self.fingerprint(current))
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
                        ("GITHUB_JOB","build"),("DEPENDENCY_BUILD_MODE","reused-verified-base"),("GITHUB_REF","refs/heads/feature"),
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


class DependencyConsumerTests(unittest.TestCase):
    def setUp(self):
        import datetime
        self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name)
        self.sha="a"*40;self.target="b"*40;self.w="c"*40;self.h="d"*40
        self.now=datetime.datetime.now(datetime.timezone.utc)
        self.repo={"full_name":reuse.REPO,"id":reuse.DEPENDENCY_REPO_ID}
        self.run=dict(id=42,run_attempt=1,status="completed",conclusion="success",event="push",head_branch="main",
            path=reuse.WORKFLOW,workflow_id=reuse.DEPENDENCY_WORKFLOW_ID,repository=self.repo,head_repository=self.repo,
            head_sha=self.sha,actor={"login":"dusandvorak-byte"},triggering_actor={"login":"dusandvorak-byte"})
        names={"scope":[],"build":["Build exact dependency-only runtime","Run actions/upload-artifact@v4"],"verify":[
            "Test fail-closed Publisher binding without private inputs","Verify current offline wrapper modes and syntax",
            "Load identical image without installing packages","Rehearse full Inspector in a bounded container (synthetic only)",
            "Test Poppler-free candidate using the same reviewed CI base","Compare verified public PDFs and inventory the reduced image",
            "Export the exact tested candidate for isolated follow-up","Store the candidate archive without publishing an image",
            "Bind exact dependency-only producer after fresh tests","Retain verified dependency-only producer evidence"],"publish_image":[]}
        self.jobs={"total_count":4,"jobs":[dict(name=n,run_id=42,head_sha=self.sha,status="completed",conclusion="skipped" if n=="publish_image" else "success",steps=[dict(name=s,conclusion="success") for s in steps]) for n,steps in names.items()]}
        self.observed={"schema":reuse.DEPENDENCY_SCHEMA,"eligible":True,"fingerprint_sha256":"9"*64,"recipe":reuse.BUILD_RECIPE,"inputs":[]}
        self.body=b"synthetic immutable dependency archive"
        self.image="sha256:"+"7"*64
        self.sidecars={"runtime.tar.gz":self.body,"runtime.tar.gz.sha256":(hashlib.sha256(self.body).hexdigest()+"  runtime.tar.gz\n").encode(),
            "image-id.txt":(self.image+"\n").encode(),"dependency-inputs.json":reuse.canonical_bytes(self.observed)}
        self.base=self.root/"base.zip";self.proof=self.root/"producer.zip"
        self.make_zip(self.base,self.sidecars)
        self.artifact=self.metadata(77,reuse.DEPENDENCY_ARTIFACT,self.base)
        self.evidence={"schema":reuse.PRODUCER_SCHEMA,"source_run":42,"source_attempt":1,"source_commit":self.sha,
            "producer_mode":"full-build","workflow":reuse.WORKFLOW,"workflow_git_blob":self.w,"verification_job":"verify",
            "dependency_fingerprint_sha256":self.observed["fingerprint_sha256"],"dependency_input_record_sha256":hashlib.sha256(reuse.canonical_bytes(self.observed)).hexdigest(),
            "artifact_id":77,"artifact_zip_digest":self.artifact["digest"],"image_id":self.image,"archive_sha256":hashlib.sha256(self.body).hexdigest(),
            "archive_size":len(self.body),"image_platform":"linux/amd64","current_verification_completed":True,
            "publication_authorized":False,"runtime_release_authorized":False}
        self.make_zip(self.proof,{"dependency-producer.json":reuse.canonical_bytes(self.evidence)})
        self.proof_meta=self.metadata(78,reuse.PRODUCER_ARTIFACT,self.proof)
        self.artifacts={"total_count":2,"artifacts":[self.artifact,self.proof_meta]}
        self.env=patch.dict(os.environ,{"GITHUB_REPOSITORY":reuse.REPO,"GITHUB_REPOSITORY_ID":str(reuse.DEPENDENCY_REPO_ID),
            "GITHUB_REF":"refs/heads/main","GITHUB_EVENT_NAME":"push","GITHUB_WORKFLOW_REF":reuse.REPO+"/"+reuse.WORKFLOW+"@refs/heads/main",
            "GITHUB_JOB":"build","GITHUB_RUN_ATTEMPT":"1","GITHUB_ACTOR":"dusandvorak-byte","GITHUB_TRIGGERING_ACTOR":"dusandvorak-byte",
            "GITHUB_SHA":self.target,"GITHUB_RUN_ID":"43","RUNNER_TEMP":str(self.root)})
        self.env.start()
    def tearDown(self): self.env.stop();self.temp.cleanup()
    def make_zip(self,path,entries):
        with zipfile.ZipFile(path,"w") as z:
            for k,v in entries.items():z.writestr(k,v)
    def metadata(self,id,name,path):
        import datetime
        return dict(id=id,name=name,expired=False,expires_at=(self.now+datetime.timedelta(days=1)).isoformat(),
            size_in_bytes=path.stat().st_size,digest="sha256:"+reuse.sha256(path),workflow_run=dict(id=42,
            repository_id=reuse.DEPENDENCY_REPO_ID,head_repository_id=reuse.DEPENDENCY_REPO_ID,head_branch="main",head_sha=self.sha))
    def select(self): return reuse.verified_producer_artifacts(42,self.run,self.jobs,self.artifacts,now=self.now)
    def binding(self,evidence=None,sw=None,sh=None):
        reuse.verify_producer_binding(evidence or self.evidence,self.run,self.artifact,self.observed,sw or self.w,sh or self.h,self.w,self.h)
    def test_owner_main_attempt_one_scope_only(self):
        self.assertTrue(reuse.dependency_consumer_scope(self.target))
        for k,v in (("GITHUB_EVENT_NAME","pull_request"),("GITHUB_EVENT_NAME","workflow_dispatch"),("GITHUB_REPOSITORY","fork/repo"),
            ("GITHUB_REPOSITORY_ID","9"),("GITHUB_ACTOR","other"),("GITHUB_TRIGGERING_ACTOR","other"),("GITHUB_RUN_ATTEMPT","2"),
            ("GITHUB_REF","refs/heads/feature"),("GITHUB_JOB","verify"),("GITHUB_WORKFLOW_REF","bad"),("GITHUB_SHA","x"*40)):
            with self.subTest(k=k,v=v),patch.dict(os.environ,{k:v}):self.assertFalse(reuse.dependency_consumer_scope(self.target))
    def test_exact_main_producer_and_current_workflow_helper(self):
        a,b=self.select();self.assertEqual((a["id"],b["id"]),(78,77))
        evidence=reuse.read_producer_evidence(self.proof,a);self.assertEqual(evidence,self.evidence);self.binding()
        past=dict(evidence,workflow_git_blob=reuse.STAGE1_WORKFLOW);self.binding(past,reuse.STAGE1_WORKFLOW,reuse.STAGE1_HELPER)
    def test_reject_pr_rerun_fork_wrong_owner_failed_wrong_workflow(self):
        for k,v in (("event","pull_request"),("event","workflow_dispatch"),("run_attempt",2),("conclusion","failure"),("status","in_progress"),
            ("head_repository",{"id":9,"full_name":"fork/repo"}),("actor",{"login":"other"}),("triggering_actor",{"login":"other"}),
            ("head_branch","feature"),("workflow_id",9),("path","other.yml")):
            with self.subTest(k=k,v=v):
                original=self.run[k];self.run[k]=v
                with self.assertRaises(ValueError):self.select()
                self.run[k]=original
    def test_reject_skipped_missing_or_wrong_job_steps_never_reuse_chain(self):
        verify=self.jobs["jobs"][2];steps=verify["steps"]
        for step in ("Bind exact dependency-only producer after fresh tests","Rehearse full Inspector in a bounded container (synthetic only)","Compare verified public PDFs and inventory the reduced image"):
            target=next(s for s in steps if s["name"]==step);target["conclusion"]="skipped"
            with self.subTest(step=step),self.assertRaises(ValueError):self.select()
            target["conclusion"]="success"
        self.jobs["jobs"][3]["conclusion"]="success"
        with self.assertRaises(ValueError):self.select()
    def test_reject_expired_wrong_or_ambiguous_artifacts(self):
        for k,v in (("expired",True),("expires_at",self.now.isoformat()),("digest","bad"),("workflow_run",{"id":43}),
            ("size_in_bytes",reuse.MAX_ARCHIVE+1),("id",True)):
            with self.subTest(k=k,v=v):
                original=self.artifact[k];self.artifact[k]=v
                with self.assertRaises(ValueError):self.select()
                self.artifact[k]=original
        self.artifacts["artifacts"].append(dict(self.artifact));self.artifacts["total_count"]+=1
        with self.assertRaises(ValueError):self.select()
    def test_binding_rejects_modified_unreviewed_or_asserted_evidence(self):
        for change in ({"source_run":43},{"source_attempt":2},{"source_commit":"f"*40},{"producer_mode":"reused-verified-base"},
            {"dependency_fingerprint_sha256":"f"*64},{"dependency_input_record_sha256":"f"*64},{"artifact_id":88},
            {"artifact_zip_digest":"sha256:"+"f"*64},{"image_platform":"linux/arm64"},{"archive_size":0},{"publication_authorized":True},
            {"runtime_release_authorized":True},{"current_verification_completed":False},{"workflow_git_blob":"f"*40},{"surprise":False}):
            with self.subTest(change=change),self.assertRaises(ValueError):self.binding(dict(self.evidence,**change))
        with self.assertRaises(ValueError):self.binding(sh="f"*40)
        with self.assertRaises(ValueError):self.binding(dict(self.evidence,workflow_git_blob="f"*40),sw="f"*40,sh="f"*40)
    def test_verified_dependency_zip_exact_and_tamper(self):
        output=self.root/"valid";reuse.extract_verified_dependency_zip(self.base,self.artifact,self.evidence,self.observed,output)
        self.assertEqual((output/"runtime.tar.gz").read_bytes(),self.body)
        self.assertEqual(set(x.name for x in output.iterdir()),set(self.sidecars))
        for index,change in enumerate(({"runtime.tar.gz":b"x"*len(self.body)}, {"image-id.txt":b"sha256:"+b"f"*64+b"\n"},
            {"dependency-inputs.json":b"{}"}, {"../outside":b"x"}, {"runtime.tar.gz.sha256":b"wrong"})):
            with self.subTest(change=change):
                other=self.root/f"tamper{index}.zip";self.make_zip(other,dict(self.sidecars,**change))
                meta=self.metadata(77,reuse.DEPENDENCY_ARTIFACT,other)
                with self.assertRaises(ValueError):reuse.extract_verified_dependency_zip(other,meta,self.evidence,self.observed,self.root/f"bad{index}")
        self.assertFalse((self.root.parent/"outside").exists())
    def test_producer_zip_duplicate_or_noncanonical_rejected(self):
        for i,raw in enumerate((b'{"schema":"a","schema":"b"}',b'{ "schema": "a" }')):
            path=self.root/f"bad{i}.zip";self.make_zip(path,{"dependency-producer.json":raw})
            with self.assertRaises(ValueError):reuse.read_producer_evidence(path,self.metadata(78,reuse.PRODUCER_ARTIFACT,path))
        self.base.write_bytes(b"not provider bytes")
        with self.assertRaises(ValueError):reuse.extract_verified_dependency_zip(self.base,self.artifact,self.evidence,self.observed,self.root/"failed")
    def api(self,path):
        if "/workflows/" in path: return {"total_count":1,"workflow_runs":[{"id":42}]}
        if "/compare/" in path:return {"status":"ahead","merge_base_commit":{"sha":self.sha}}
        if path.endswith("/artifacts?per_page=100"):return self.artifacts
        if path.endswith("/jobs?per_page=100&filter=latest"):return self.jobs
        if path.endswith("/runs/42"):return self.run
        raise AssertionError(path)
    def materialize(self,**changes):
        import shutil
        def get(a,path):shutil.copyfile(self.proof if a["id"]==78 else self.base,path)
        def git(*args):return ((self.w if args[1].endswith(reuse.WORKFLOW) else self.h)+"\n").encode()
        mocks={"dependency_api":self.api,"dependency_fingerprint":lambda target:self.observed,
               "git":git,"source_dependency_inputs":lambda source,obs:None,"fetch_verified_zip":get}
        mocks.update(changes)
        from contextlib import ExitStack
        with ExitStack() as stack:
            for k,v in mocks.items():stack.enter_context(patch.object(reuse,k,side_effect=v))
            stack.enter_context(patch.object(reuse.subprocess,"run",return_value=None))
            return reuse.materialize_dependency_reuse(self.target,self.root/"runtime-export")
    def test_materialize_success_then_no_second_overwrite(self):
        self.assertTrue(self.materialize());output=self.root/"runtime-export"
        self.assertEqual((output/"runtime.tar.gz").read_bytes(),self.body)
        with self.assertRaises(ValueError):self.materialize()
    def test_fail_closed_fallback_never_materializes_stale_or_corrupt(self):
        self.artifact["expired"]=True;self.assertFalse(self.materialize());self.artifact["expired"]=False
        self.assertFalse(self.materialize(dependency_api=lambda p: {"status":"diverged","merge_base_commit":{"sha":"0"*40}} if "/compare/" in p else self.api(p)))
        self.base.write_bytes(b"tamper");self.assertFalse(self.materialize())
        self.assertFalse((self.root/"runtime-export").exists())
        self.assertFalse(any(p.name.startswith("dependency-reuse-") for p in self.root.iterdir()))
    def test_scope_and_current_fingerprint_fail_without_network(self):
        def deny(*args):raise AssertionError("network must not be used")
        with patch.dict(os.environ,{"GITHUB_EVENT_NAME":"pull_request"}):self.assertFalse(self.materialize(dependency_api=deny))
        self.assertFalse(self.materialize(dependency_api=deny,dependency_fingerprint=lambda t:{"eligible":False}))
    def test_workflow_native_checks_and_package_gate_unchanged(self):
        workflow=(ROOT/reuse.WORKFLOW).read_text()
        publish=workflow[workflow.index("\n  publish_image:\n"):]
        self.assertEqual(hashlib.sha256(publish.encode()).hexdigest(),"e315796212901e36f4305ac0b73652a934b4ac8d5864bec189805ee4464813e7")
        begin=workflow.index("      - name: Rehearse full Inspector");end=workflow.index("      # Only a real full build")
        # Only the three exact reviewed PR-only regression commands may be removed from this digest.
        native=workflow[begin:end]
        reviewed_block="          if [[ \"$GITHUB_EVENT_NAME\" == pull_request ]]; then\n            docker run --rm --pull=never --init --read-only --network none \\\n              --user 65534:65534 --cap-drop ALL --security-opt no-new-privileges \\\n              --memory 768m --memory-swap 768m --cpus 1 --pids-limit 32 \\\n              --tmpfs /tmp:rw,noexec,nosuid,nodev,size=64m,mode=1777 \\\n              --mount \"type=bind,source=$GITHUB_WORKSPACE,target=/repo,readonly\" \\\n              --entrypoint python \"$image_id\" -IB -m unittest discover -s /repo/test -p 'test_private_pdf_*mailto.py'\n            docker run --rm --pull=never --init --read-only --network none \\\n              --user 65534:65534 --cap-drop ALL --security-opt no-new-privileges \\\n              --memory 768m --memory-swap 768m --cpus 1 --pids-limit 32 \\\n              --tmpfs /tmp:rw,noexec,nosuid,nodev,size=64m,mode=1777 \\\n              --mount \"type=bind,source=$GITHUB_WORKSPACE,target=/repo,readonly\" \\\n              --entrypoint python \"$image_id\" -IB /repo/test/test_private_pdf_a09p1_orphan.py\n          fi\n"
        in71_block='            docker run --rm --pull=never --init --read-only --network none \\\n              --user 65534:65534 --cap-drop ALL --security-opt no-new-privileges \\\n              --memory 768m --memory-swap 768m --cpus 1 --pids-limit 32 \\\n              --tmpfs /tmp:rw,noexec,nosuid,nodev,size=64m,mode=1777 \\\n              --mount "type=bind,source=$GITHUB_WORKSPACE,target=/repo,readonly" \\\n              --env IN71_PRIVATE_PDF= \\\n              --entrypoint python "$image_id" -IB /repo/test/test_private_pdf_in71_exact.py\n'
        # The new exact command is inside the existing conditional; require
        # the complete contiguous block before removing it from the pinned digest.
        self.assertTrue(reviewed_block.endswith("          fi\n"))
        combined_block=reviewed_block[:-len("          fi\n")]+in71_block+"          fi\n"
        self.assertEqual(native.count(in71_block),1)
        self.assertEqual(native.count(combined_block),1)
        self.assertEqual(hashlib.sha256(native.replace(combined_block,"",1).encode()).hexdigest(),"dc0aeed8be989a8c801a4e22d7f43d6662ee96f5daf1fc400de7331d7a2ab02a")
        self.assertIn("needs.build.outputs.build_mode == 'full-build'",workflow)
        self.assertIn("DEPENDENCY_BUILD_MODE: ${{ needs.build.outputs.build_mode }}",workflow)
        self.assertIn("Recheck reused dependency inputs in the fresh verification checkout",workflow)
        self.assertIn("build_mode=reused-verified-base",workflow)
        self.assertNotIn("packages: write",workflow[workflow.index("\n  build:\n"):workflow.index("\n  publish_image:\n")])



if __name__ == "__main__":
    unittest.main()
