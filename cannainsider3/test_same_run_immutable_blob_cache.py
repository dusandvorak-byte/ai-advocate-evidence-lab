"""Targeted runner-local immutable blob reuse; no external calls or writes."""
import base64
import concurrent.futures
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

HERE=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location("public_sync",HERE/"sync-public-mirrors.py")
sync=importlib.util.module_from_spec(spec);spec.loader.exec_module(sync)

def key(b):return hashlib.sha1(b"blob "+str(len(b)).encode()+b"\x00"+b).hexdigest(),len(b)

class ImmutableCache(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.runner=Path(self.temp.name)
        self.env={"GITHUB_ACTIONS":"true","GITHUB_REPOSITORY":sync.REPO,"GITHUB_JOB":"production",
            "GITHUB_EVENT_NAME":"push","GITHUB_REF":"refs/heads/main",
            "GITHUB_WORKFLOW_REF":sync.REPO+"/.github/workflows/cannainsider-publish.yml@refs/heads/main",
            "RELEASE_STATUS":"prepared","PUBLISH_OPERATION":"","RECIPIENT_APPLY":"false",
            "AUTH_SHA":"a"*40,"GITHUB_SHA":"a"*40,"PUBLIC_SHA":"b"*40,"PRIOR_MANIFEST_SHA":"c"*40,
            "GITHUB_RUN_ID":"12","GITHUB_RUN_ATTEMPT":"1","PRIOR_RECEIPT_RUN":"11","RUNNER_TEMP":str(self.runner)}
        self.context=patch.dict(os.environ,self.env,clear=True); self.context.start()
        self.cap={"source_sha":"d"*40,"documents":[{"id":"doc-synthetic"}]}
        self.write_cap()
        self.rel="documents/2026-12-01/synthetic.pdf"; self.payload=b"synthetic immutable public bytes"
        self.key=key(self.payload)
        self.directory=sync.same_run_blob_directory(self.rel)
        self.assertIsNotNone(self.directory)
        self.reset_memory()
    def tearDown(self):
        self.reset_memory();self.context.stop();self.temp.cleanup()
    def write_cap(self):
        (self.runner/"capsule.json").write_text(json.dumps(self.cap))
    def reset_memory(self):
        sync._BLOB_CACHE.clear();sync._blob_cache_bytes=0
    def tree(self,b=None):
        oid,size=key(b if b is not None else self.payload)
        return {self.rel:{"type":"blob","mode":"100644","sha":oid,"size":size}}
    def api(self,path,raw=False):
        self.assertEqual(path,"git/blobs/"+self.key[0])
        return {"sha":self.key[0],"size":self.key[1],"encoding":"base64",
                "content":base64.b64encode(self.payload).decode()}
    def test_five_fresh_process_simulations_reuse_exact_bytes(self):
        with patch.object(sync,"api",side_effect=self.api) as remote:
            for _ in range(5):
                self.reset_memory()
                self.assertEqual(sync.git_blob(self.rel,self.tree()),self.payload)
            self.assertEqual(remote.call_count,1)
    def test_tampered_bytes_rejected_even_same_size(self):
        sync.same_run_blob(self.directory,self.key,self.payload)
        (self.directory/("%s-%s"%self.key)).write_bytes(b"x"*self.key[1])
        self.reset_memory()
        with patch.object(sync,"api") as remote:
            with self.assertRaisesRegex(Exception,"cache bytes differ"):
                sync.git_blob(self.rel,self.tree())
            remote.assert_not_called()
    def test_bad_fresh_descriptor_not_reused(self):
        sync.same_run_blob(self.directory,self.key,self.payload)
        tree=self.tree();tree[self.rel]["mode"]="120000"
        with patch.object(sync,"api") as remote:
            with self.assertRaisesRegex(Exception,"public Git blob"):
                sync.git_blob(self.rel,tree)
            remote.assert_not_called()
    def test_remote_wrong_bytes_never_cached(self):
        with patch.object(sync,"api",return_value={"sha":self.key[0],"size":self.key[1],"encoding":"base64",
                 "content":base64.b64encode(b"x"*self.key[1]).decode()}):
            with self.assertRaisesRegex(Exception,"Git blob differs"):sync.git_blob(self.rel,self.tree())
        self.assertIsNone(sync.same_run_blob(self.directory,self.key))
    def test_descriptor_new_sha_miss_not_stale(self):
        sync.same_run_blob(self.directory,self.key,self.payload)
        b=b"replacement payload different exact digest"; k=key(b)
        with patch.object(sync,"api",return_value={"sha":k[0],"size":k[1],"encoding":"base64","content":base64.b64encode(b).decode()}) as remote:
            self.assertEqual(sync.git_blob(self.rel,self.tree(b)),b)
            remote.assert_called_once_with("git/blobs/"+k[0])
    def test_attempt_source_target_receipt_capsule_scopes_separate(self):
        sync.same_run_blob(self.directory,self.key,self.payload)
        for k,v in [("GITHUB_RUN_ID","13"),("GITHUB_RUN_ATTEMPT","2"),("PUBLIC_SHA","e"*40),
                    ("PRIOR_MANIFEST_SHA","f"*40),("PRIOR_RECEIPT_RUN","10")]:
            with self.subTest(k=k),patch.dict(os.environ,{k:v}):
                other=sync.same_run_blob_directory(self.rel)
                self.assertNotEqual(other,self.directory); self.assertIsNone(sync.same_run_blob(other,self.key))
        for change in ({"source_sha":"1"*40},{"documents":[{"id":"doc-other"}]}):
            old=self.cap.copy();self.cap.update(change);self.write_cap()
            other=sync.same_run_blob_directory(self.rel)
            self.assertNotEqual(other,self.directory);self.assertIsNone(sync.same_run_blob(other,self.key))
            self.cap=old;self.write_cap()
        with patch.dict(os.environ,{"AUTH_SHA":"1"*40,"GITHUB_SHA":"1"*40}):
            other=sync.same_run_blob_directory(self.rel)
            self.assertNotEqual(other,self.directory)
    def test_ineligible_job_recovery_authorization_and_paths(self):
        for k,v in [("GITHUB_ACTIONS","false"),("GITHUB_JOB","verify-release"),
                    ("GITHUB_EVENT_NAME","workflow_dispatch"),("GITHUB_REF","refs/heads/test"),
                    ("GITHUB_WORKFLOW_REF","other"),("RELEASE_STATUS","recipient_metadata_only"),
                    ("PUBLISH_OPERATION","orphan"),("ORPHAN_RUN","1"),("ORPHAN_ATTEMPT","1"),
                    ("RECIPIENT_APPLY","true"),("AUTH_SHA","e"*40),("PUBLIC_SHA","bad")]:
            with self.subTest(k=k),patch.dict(os.environ,{k:v}):
                self.assertIsNone(sync.same_run_blob_directory(self.rel))
        for rel in (".release/cannainsider-capsule-authorization.json","receipt.json","provider.json","private/secret.pdf"):
            self.assertIsNone(sync.same_run_blob_directory(rel))
        for typ in ("recipient_corrections","date_corrections","archive_restoration_v1",
                    "public_copy_sha_reconciliation_v1","web_assets"):
            self.cap[typ]={};self.write_cap()
            self.assertIsNone(sync.same_run_blob_directory(self.rel))
            del self.cap[typ]
    def test_parallel_same_blob_admission_and_idempotence(self):
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
            result=list(pool.map(lambda _:sync.same_run_blob(self.directory,self.key,self.payload),range(16)))
        self.assertEqual(result,[self.payload]*16)
        self.assertEqual(len([p for p in self.directory.iterdir() if p.name!=".lock"]),1)
    def test_size_cap_admission_keeps_old_exact_bytes(self):
        sync.same_run_blob(self.directory,self.key,self.payload)
        b=b"other";k=key(b)
        with patch.object(sync,"_BLOB_CACHE_LIMIT",self.key[1]+len(b)-1):
            self.assertEqual(sync.same_run_blob(self.directory,k,b),b)
            self.assertIsNone(sync.same_run_blob(self.directory,k))
            self.assertEqual(sync.same_run_blob(self.directory,self.key),self.payload)
    def test_cache_bad_mode_and_symlink_fail_closed(self):
        path=self.directory/("%s-%s"%self.key)
        path.symlink_to(self.runner/"capsule.json")
        with self.assertRaises(OSError):sync.same_run_blob(self.directory,self.key)
        path.unlink();sync.same_run_blob(self.directory,self.key,self.payload);path.chmod(0o644)
        with self.assertRaisesRegex(Exception,"cache descriptor differs"):sync.same_run_blob(self.directory,self.key)
    def test_fresh_guard_rejects_moved_main_or_foreign_active_revision(self):
        sync.same_run_blob(self.directory,self.key,self.payload)
        a,b=os.environ["AUTH_SHA"],os.environ["PUBLIC_SHA"]
        with patch.object(sync,"dispatch_recovery_head",return_value=None),patch.object(sync,"branch",return_value="f"*40),patch.object(sync,"direct_revision",return_value=b):
            with self.assertRaisesRegex(Exception,"main or immutable public release moved"):sync.direct_guard(a,b)
        with patch.object(sync,"dispatch_recovery_head",return_value=None),patch.object(sync,"branch",return_value=a),patch.object(sync,"direct_revision",return_value="f"*40):
            with self.assertRaisesRegex(Exception,"main or immutable public release moved"):sync.direct_guard(a,b)
    def test_tree_verification_still_exact(self):
        sync.same_run_blob(self.directory,self.key,self.payload)
        base=self.tree();actual=self.tree();actual[self.rel]["sha"]="c"*40
        with self.assertRaisesRegex(Exception,"unexpected tree paths"):sync.verify_revision_tree(base,actual,{})
    def test_optional_cache_ineligible_uses_original_api(self):
        with patch.dict(os.environ,{"GITHUB_JOB":"verify-release"}),patch.object(sync,"api",side_effect=self.api) as remote:
            self.assertEqual(sync.git_blob(self.rel,self.tree()),self.payload)
            remote.assert_called_once()
        self.assertIsNone(sync.same_run_blob(self.directory,self.key))


    def test_synthetic_batch_1_6_13_30_same_bytes_and_pdf_guard(self):
        for count in (1,6,13,30):
            with self.subTest(count=count),patch.dict(os.environ,{"GITHUB_RUN_ID":str(100+count)}):
                payloads=[b"%PDF-1.7 synthetic-"+str(i).encode()+b"\n" for i in range(count)]
                objects={key(b)[0]:b for b in payloads}
                def fake_api(path,raw=False):
                    oid=path.rsplit("/",1)[1];b=objects[oid]
                    return {"sha":oid,"size":len(b),"encoding":"base64",
                            "content":base64.b64encode(b).decode()}
                def phase():
                    self.reset_memory()
                    actual=[]
                    for i,b in enumerate(payloads):
                        r="documents/2026-12-01/synthetic-%d.pdf"%i;oid,size=key(b)
                        tree={r:{"sha":oid,"size":size,"mode":"100644","type":"blob"}}
                        result=sync.git_blob(r,tree)
                        d={"size":size,"sha256":hashlib.sha256(b).hexdigest()}
                        sync.capsule_contract.verify_pdf(d,result,result)
                        actual.append(result)
                    return actual
                with patch.dict(os.environ,{"GITHUB_JOB":"verify-release"}),patch.object(sync,"api",side_effect=fake_api) as baseline:
                    self.assertEqual([phase() for _ in range(5)],[payloads]*5)
                    self.assertEqual(baseline.call_count,5*count)
                with patch.object(sync,"api",side_effect=fake_api) as optimized:
                    self.assertEqual([phase() for _ in range(5)],[payloads]*5)
                    self.assertEqual(optimized.call_count,count)
                    print("SYNTHETIC GETs",count,5*count,"->",count)
                with self.assertRaisesRegex(Exception,"public PDF aliases differ"):
                    sync.capsule_contract.verify_pdf({"size":len(payloads[0]),"sha256":"0"*64},payloads[0],payloads[0])

if __name__=="__main__":unittest.main()

