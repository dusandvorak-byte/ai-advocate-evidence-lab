"""Synthetic unit tests only; never use private Drive files or credentials in CI."""
import hashlib
import base64
import importlib.util
import json
import os
from pathlib import Path
import runpy
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

ROOT=Path(__file__).resolve().parents[1]
a=runpy.run_path(str(ROOT/"scripts/private-drive-intake-adapter.py"))
class HandoffTest(unittest.TestCase):
    def setUp(self):
        pdf=b"%PDF-1.7 synthetic"
        candidate={"filename":"public.pdf","sha256":hashlib.sha256(pdf).hexdigest(),
                   "size_bytes":len(pdf),"page_count":1}
        manifest=json.dumps({"schema":"evidence-lab-document-publication-scope-proposal-v1",
                             "document_id":"doc-test","public_candidate":candidate}).encode()
        self.pdf=pdf
        self.raw={"synthetic_pdf_id":pdf,"synthetic_manifest_id":manifest}
        self.args=SimpleNamespace(folder_id="synthetic_folder_id",pdf_id="synthetic_pdf_id",
            manifest_id="synthetic_manifest_id",pdf_sha256=candidate["sha256"],
            manifest_sha256=hashlib.sha256(manifest).hexdigest())
        self.meta={i:{"id":i,"parents":[self.args.folder_id],"trashed":False,"version":"7",
            "name":name,"mimeType":mime,"size":str(len(self.raw[i])),
            "sha256Checksum":hashlib.sha256(self.raw[i]).hexdigest()}
            for i,name,mime in ((self.args.pdf_id,"public.pdf","application/pdf"),
                               (self.args.manifest_id,"manifest.json","application/json"))}
        self.api=Mock()
        self.api.metadata.side_effect=lambda i:dict(self.meta[i])
        self.api.download.side_effect=lambda i,cap:self.raw[i]
        self.inspect=Mock(return_value={"schema":"private-drive-intake-inspection-v1",
            "manifest_sha256":self.args.manifest_sha256,"candidate_sha256":self.args.pdf_sha256,
            "candidate_size_bytes":len(pdf),"expected_page_count":1,"intake_integrity_verified":True,
            "authenticated_policy_inspection_completed":True,
            "authenticated_private_policy_identity":{"policy":"synthetic-only"},
            "machine_inspection_clean":True,"publication_authorized":False,"published":False,
            "status":"inspection_completed"})
        self.approve=Mock(side_effect=self.publisher_approval)
        self.record=Mock();self.receive=Mock()
    def publisher_approval(self,req):
        review={**req,"reviewer_type":"publisher_document_specific_contextual_review",
                "independent_human_review_claimed":False,"context_review_completed":True,
                "owner_identity_preserved":True,"third_party_privacy_review_completed":True,
                "legacy_findings_all_owner_or_remediated":True,"necessary_third_party_redactions_verified":True,
                "native_text_pages_reviewed":[1],"image_pages_reviewed":[1]}
        return {**req,"publication_authorized":True,"visual_review_completed":True,
                "release_holds_cleared":True,"public_id":"doc-test","public_pdf_path":"documents/test.pdf",
                "publisher_context_review":review,
                "publisher_context_review_sha256":a["digest"](a["canonical_bytes"](review))}
    def handoff(self):
        # Simulate the private-runtime condition only in this isolated test.
        with patch.dict(os.environ,{"EVIDENCE_LAB_PRIVATE_RUNTIME_APPROVED":"1"},clear=True):
            return a["prepare_approved_handoff"](self.api,self.args,self.inspect,
                       self.approve,self.record,self.receive)
    def test_exact_public_boundary(self):
        result=self.handoff()
        self.assertFalse(result["published"])
        d,raw=self.receive.call_args.args
        self.assertEqual(raw,self.pdf)
        self.assertEqual(set(d),{"id","pdf","sha256","size"})
        self.assertEqual(self.record.call_args.args[0]["source_version"],"7")
        self.assertNotIn("source_file_id",d)
    def test_unapproved_or_changed_version_never_handed_off(self):
        self.approve.side_effect=lambda req:{**req,"publication_authorized":False}
        with self.assertRaises(ValueError):self.handoff()
        self.receive.assert_not_called()
        def drift(req):
            self.meta[self.args.pdf_id]["version"]="8"
            return self.publisher_approval(req)
        self.approve.side_effect=drift
        with self.assertRaises(ValueError):self.handoff()
        self.receive.assert_not_called()
    def test_publisher_review_no_second_account_but_exact_context_required(self):
        for patch_fields in (
            {"independent_human_review_claimed":True},
            {"third_party_privacy_review_completed":False},
            {"native_text_pages_reviewed":[],"image_pages_reviewed":[]},
            {"candidate_sha256":"f"*64},
            {"policy_identity":"not-the-inspected-policy"},
            {"page_count":2}):
            def bad(req):
                approval=self.publisher_approval(req)
                approval["publisher_context_review"].update(patch_fields)
                approval["publisher_context_review_sha256"]=a["digest"](a["canonical_bytes"](approval["publisher_context_review"]))
                return approval
            self.approve.side_effect=bad
            with self.assertRaises(ValueError):self.handoff()
            self.receive.assert_not_called()
        def tamper(req):
            return {**self.publisher_approval(req),"publisher_context_review_sha256":"f"*64}
        self.approve.side_effect=tamper
        with self.assertRaises(ValueError):self.handoff()
        self.receive.assert_not_called()
        self.approve.side_effect=self.publisher_approval
        self.assertEqual(self.handoff()["status"],"public_derivative_prepared")
        self.assertIn("publisher_context_review_sha256",self.record.call_args.args[0])
        self.assertEqual(len(self.receive.call_args.args),2)
    def test_ci_refused_before_any_private_read(self):
        with patch.dict(os.environ,{"GITHUB_ACTIONS":"true","EVIDENCE_LAB_PRIVATE_RUNTIME_APPROVED":"1"}):
            with self.assertRaises(ValueError):
                a["prepare_approved_handoff"](self.api,self.args,self.inspect,self.approve,self.record,self.receive)
        self.api.metadata.assert_not_called()
    def public_row(self):
        return {"id":"doc-test","user_title":"CZ","title_en":"EN","issue_date":"2026-12-10",
                "document_type":"user_submission","submission_side":"outgoing_from_user_or_alliance",
                "public":{"pdf":"documents/test.pdf","sha256":self.args.pdf_sha256,
                          "source_public_size_bytes":len(self.pdf),"verification_status":"published",
                          "approval_receipt":"https://example.test/approval"}}
    def test_exact_record_hash_required_before_outbound_handoff(self):
        row=self.public_row();h=a["digest"](a["canonical_bytes"](row))
        def approve(req):
            return {**self.publisher_approval(req),"public_record":row,"public_record_sha256":h}
        self.approve.side_effect=approve
        with patch.dict(os.environ,{"EVIDENCE_LAB_PRIVATE_RUNTIME_APPROVED":"1"},clear=True):
            a["prepare_approved_handoff"](self.api,self.args,self.inspect,self.approve,self.record,self.receive,include_record=True)
        args=self.receive.call_args.args
        self.assertEqual(args[2:],(row,h))
        self.receive.reset_mock()
        row["private_drive_id"]="forbidden"
        with patch.dict(os.environ,{"EVIDENCE_LAB_PRIVATE_RUNTIME_APPROVED":"1"},clear=True):
            with self.assertRaises(ValueError):
                a["prepare_approved_handoff"](self.api,self.args,self.inspect,self.approve,self.record,self.receive,include_record=True)
        self.receive.assert_not_called()
    def test_atomic_git_handoff_only_one_nonforce_ref_update(self):
        spec=importlib.util.spec_from_file_location("sync",ROOT/"cannainsider3/sync-public-mirrors.py")
        sync=importlib.util.module_from_spec(spec);spec.loader.exec_module(sync)
        row=self.public_row();doc={"id":"doc-test","pdf":"documents/test.pdf","sha256":self.args.pdf_sha256,"size":len(self.pdf)}
        approved=a["digest"](a["canonical_bytes"](row))
        head="1"*40;oldtree="2"*40;version="112255f7-8742-424b-b67d-3c76d8d887a3"
        checkpoints={};fail_phase=[None];ref=[head];trees={oldtree:{"existing.txt":{"mode":"100644","type":"blob","sha":"3"*40}}}
        commits={head:oldtree};parents={};writes=[];blobs={}
        def save(key,state):
            checkpoints[key]=dict(state)
            if state["phase"]==fail_phase[0]:
                raise RuntimeError("simulated process interruption after durable write")
        def load(key):return checkpoints.get(key)
        def sha(n):return format(n,"040x")
        def write(method,path,payload):
            writes.append((method,path,payload))
            if path=="git/blobs":
                raw=base64.b64decode(payload["content"]);h=sync.git_object_sha(raw);blobs[h]=raw;return {"sha":h}
            if path=="git/trees":
                h=sha(100+len(writes));tree=dict(trees[payload["base_tree"]])
                for e in payload["tree"]:
                    if e["sha"] is None:tree.pop(e["path"],None)
                    else:tree[e["path"]]={k:e[k] for k in ("mode","type","sha")}
                trees[h]=tree;return {"sha":h}
            if path=="git/commits":
                h=sha(1000+len(writes));commits[h]=payload["tree"];parents[h]=payload["parents"];return {"sha":h}
            self.assertEqual((method,path),("PATCH","git/refs/heads/main"))
            self.assertIs(payload["force"],False)
            ref[0]=payload["sha"];return {"object":{"sha":ref[0]}}
        prior={"target_sha":"c"*40,"runtime_version":version}
        empty={"documents":[]}
        busy=[True]
        def api(path):
            if path.startswith("actions/variables/"):return {"value":"true"}
            if path.startswith("commits?"):return [{"sha":"a"*40}]
            if path.startswith("actions/workflows/"):
                return {"total_count":int(busy[0]),"workflow_runs":[{}] if busy[0] else []}
            return {"tree":{"sha":commits[path.split("/")[-1]]},"parents":[{"sha":h} for h in parents.get(path.split("/")[-1],[])]}
        with patch.dict(os.environ,{"EVIDENCE_LAB_PRIVATE_RUNTIME_APPROVED":"1"},clear=True),patch.object(sync,"direct_revision",return_value=prior["target_sha"]),patch.object(sync,"latest_receipt",return_value=(7,prior)),patch.object(sync,"live_registry",return_value=(version,empty,empty)),patch.object(sync,"branch",side_effect=lambda n:ref[0]),patch.object(sync,"api",side_effect=api),patch.object(sync,"release_tree",side_effect=lambda c:trees[commits[c]]):
            def submit():
                return a["submit_public_capsule"](doc,self.pdf,row,approved,sync=sync,write=write,
                    checkpoint_load=load,checkpoint_save=save)
            with self.assertRaisesRegex(ValueError,"publisher_run_active"):submit()
            self.assertEqual(writes,[])
            busy[0]=False
            fail_phase[0]="source_ready"
            with self.assertRaises(RuntimeError):submit()
            source=next(iter(checkpoints.values()))["source"]
            self.assertEqual(ref[0],head)
            self.assertEqual(sum(m=="PATCH" for m,_,_ in writes),0)
            fail_phase[0]="authorization_ready"
            with self.assertRaises(RuntimeError):submit()
            state=next(iter(checkpoints.values()))
            self.assertEqual(state["source"],source)
            authorized=state["authorization"]
            self.assertEqual(ref[0],head)
            self.assertEqual(sum(p=="git/commits" for _,p,_ in writes),2)
            fail_phase[0]=None
            # A changed base and a tampered checkpoint must not write main.
            ref[0]="f"*40
            with self.assertRaisesRegex(ValueError,"main changed"):submit()
            ref[0]=head
            original=dict(state)
            state["authorization"]=source
            with self.assertRaisesRegex(ValueError,"parent differs"):submit()
            checkpoints[state["key"]]=original
            # A crash just after the one ref update must be recoverable.
            fail_phase[0]="handoff_submitted"
            with self.assertRaises(RuntimeError):submit()
            self.assertEqual(ref[0],authorized)
            fail_phase[0]=None
            result=submit()
            self.assertEqual(sum(p=="git/commits" for _,p,_ in writes),2)
            self.assertEqual(next(iter(checkpoints.values()))["phase"],"handoff_submitted")
        self.assertEqual(result["status"],"handoff_submitted")
        self.assertFalse(result["published"])
        self.assertEqual(sum(m=="PATCH" for m,_,_ in writes),1)
        source=parents[ref[0]][0]
        self.assertEqual(parents[source],[head])
        cap=json.loads(blobs[trees[commits[ref[0]]][sync.CAPSULE_PATH]["sha"]])
        self.assertEqual(cap["source_sha"],source)
        self.assertEqual(cap["documents"],[doc])
        self.assertEqual(blobs[trees[commits[source]][sync.SOURCE_PREFIX+doc["pdf"]]["sha"]],self.pdf)
        self.assertNotIn(self.args.pdf_id,str(writes))
class QueueGuardTest(unittest.TestCase):
    def setUp(self):
        import re
        self.sync=Mock()
        self.sync.AUTH_PATH=".release/authorization.json"
        self.sync.COMMIT=re.compile(r"[0-9a-f]{40}")
        self.auth="a"*40
        self.prior={"target_sha":"b"*40}
        self.sync.direct_revision.return_value=self.prior["target_sha"]
        self.active=None
        self.sync.api.side_effect=self.api
    def api(self,path):
        if path.startswith("commits?"):
            return [{"sha":self.auth}]
        active=self.active and ("status="+self.active+"&") in path
        return {"total_count":1 if active else 0,"workflow_runs":[{}] if active else []}
    def test_idle_only_when_exact_latest_authorization_has_live_receipt(self):
        a["require_idle_publisher"](self.sync,"c"*40,self.prior)
        self.sync.direct_revision.return_value="d"*40
        with self.assertRaisesRegex(ValueError,"previous_authorization_unresolved"):
            a["require_idle_publisher"](self.sync,"c"*40,self.prior)
    def test_all_nonterminal_states_block(self):
        for state in ("queued","in_progress","requested","waiting","pending"):
            self.active=state
            with self.subTest(state=state),self.assertRaisesRegex(ValueError,"publisher_run_active"):
                a["require_idle_publisher"](self.sync,"c"*40,self.prior)
    def test_unverified_run_data_is_not_idle(self):
        self.sync.api.side_effect=lambda p:[{"sha":self.auth}] if p.startswith("commits?") else {"total_count":1,"workflow_runs":[]}
        with self.assertRaisesRegex(ValueError,"publisher_run_state_unverified"):
            a["require_idle_publisher"](self.sync,"c"*40,self.prior)

class CheckpointDriveTest(unittest.TestCase):
    def setUp(self):
        self.store=object.__new__(a["DriveCheckpointStore"])
        self.store.folder="synthetic_folder_id"
        self.store.owner="synthetic_owner_id"
        self.store.drive=Mock()
        self.owner=[{"id":self.store.owner,"type":"user","role":"owner"}]
        self.files={}
        self.raw={}
        self.store.meta=Mock(side_effect=self.meta)
        self.store.drive.download.side_effect=lambda identity,cap:self.raw[identity]
        self.store.request=Mock(side_effect=self.request)
        self.key="a"*64
        self.base={"schema":"cannainsider-handoff-checkpoint-v1","key":self.key,"base":"1"*40,
                   "prior_release":"2"*40,"prior_version":"synthetic-version","source":"3"*40}
    def meta(self,identity):
        if identity==self.store.folder:
            return {"id":identity,"trashed":False,"permissions":self.owner,
                    "mimeType":"application/vnd.google-apps.folder"}
        return self.files[identity]
    def request(self,method,url,**kwargs):
        if method=="GET":
            return json.dumps({"incompleteSearch":False,
                "files":[{"id":i,"name":m["name"]} for i,m in self.files.items()]}).encode()
        raw=kwargs["body"].split(b"Content-Type: application/json\r\n\r\n")[1].split(b"\r\n--")[0]
        row=json.loads(raw)
        identity="synthetic_file_"+str(len(self.files))
        self.raw[identity]=raw
        self.files[identity]={"id":identity,"name":self.store.names(self.key)[row["phase"]],
            "permissions":self.owner,"parents":[self.store.folder],"mimeType":"application/json",
            "trashed":False,"size":str(len(raw)),"version":"1","sha256Checksum":hashlib.sha256(raw).hexdigest()}
        return json.dumps({"id":identity}).encode()
    def state(self,phase):
        return {**self.base,"phase":phase,"authorization":None if phase=="source_ready" else "4"*40}
    def test_append_only_readback_idempotence_and_permission_gate(self):
        self.assertIsNone(self.store.load(self.key))
        for phase in self.store.PHASES:
            row=self.state(phase)
            self.store.save(self.key,row)
            self.assertEqual(self.store.load(self.key),row)
            self.store.save(self.key,row)
        self.assertEqual(len(self.files),3)
        latest=list(self.files)[-1]
        self.files[latest]["permissions"]=[*self.owner,{"id":"other","type":"anyone","role":"reader"}]
        with self.assertRaisesRegex(ValueError,"not verified owner-only"):self.store.load(self.key)
    def test_corrupt_bytes_and_phase_gap_rejected(self):
        with self.assertRaisesRegex(ValueError,"phase out of order"):
            self.store.save(self.key,self.state("authorization_ready"))
        self.store.save(self.key,self.state("source_ready"))
        identity=next(iter(self.files))
        self.raw[identity]=b"tampered"
        with self.assertRaisesRegex(ValueError,"bytes or revision changed"):self.store.load(self.key)
    def test_lost_upload_acknowledgement_reconciles_without_duplicate(self):
        original=self.store.request.side_effect
        posted=[0]
        def lost_reply(method,url,**kwargs):
            result=original(method,url,**kwargs)
            if method=="POST":
                posted[0]+=1
                raise RuntimeError("lost upload acknowledgement")
            return result
        self.store.request.side_effect=lost_reply
        self.store.save(self.key,self.state("source_ready"))
        self.assertEqual(posted[0],1)
        self.assertEqual(len(self.files),1)
        self.assertEqual(self.store.load(self.key),self.state("source_ready"))
        self.store.save(self.key,self.state("source_ready"))
        self.assertEqual(posted[0],1)

    def test_unreconciled_upload_does_not_repeat_write(self):
        original=self.store.request.side_effect
        posted=[0]
        def rejected(method,url,**kwargs):
            if method=="POST":
                posted[0]+=1
                raise RuntimeError("upload unavailable")
            return original(method,url,**kwargs)
        self.store.request.side_effect=rejected
        with self.assertRaisesRegex(RuntimeError,"upload unavailable"):
            self.store.save(self.key,self.state("source_ready"))
        self.assertEqual(posted[0],1)
        self.assertEqual(len(self.files),0)

    def test_runtime_gate(self):
        with patch.dict(os.environ,{"GITHUB_ACTIONS":"true","EVIDENCE_LAB_PRIVATE_RUNTIME_APPROVED":"1"},clear=True):
            with self.assertRaisesRegex(ValueError,"private runtime not provisioned"):
                a["DriveCheckpointStore"]("synthetic-token","synthetic_folder_id","synthetic_owner_id")
if __name__=="__main__":unittest.main()
