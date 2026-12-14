"""Isolated tests for the exact append-only Worker activation contract."""
import importlib.util
import pathlib
import unittest
from unittest.mock import patch
import json
HERE=pathlib.Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location("activation",HERE/"activate-public-mirror.py")
a=importlib.util.module_from_spec(spec);spec.loader.exec_module(a)
OLD="112255f7-8742-424b-b67d-3c76d8d887a3"
NEW="9b7cf1ac-9945-4260-ab45-85fe68d5246e"
FOREIGN="c3f0737e-1a8b-467a-8a99-282a6b5bc5be"
def doc(n):
    b=("%PDF-1.4 "+n).encode()
    return {"id":"doc-"+n,"issue_date":"2026-12-10","user_title":"CZ "+n,"title_en":"EN "+n,
            "document_type":"user_submission","submission_side":"outgoing_from_user_or_alliance",
            "public":{"pdf":"documents/"+n+".pdf","sha256":a.sha(b),"source_public_size_bytes":len(b),
                      "verification_status":"published","approval_receipt":"https://example.test/receipt"}}
def reg(*docs):return {"documents":list(docs),"counts":{"total":len(docs)}}
def uni(*docs):return reg(*[{"id":d["id"],"pdf":"/"+d["public"]["pdf"],"sha256":d["public"]["sha256"]} for d in docs])
def desc(d):return a.sync.descriptor(d,"a"*40,"b"*40,123)
def manifest(*items):return {"schema_version":1,"documents":list(items)}
def receipt(m):
    return {"status":"staged","added":[m["canonical"]["id"]],"pending_activation":[],
            "source_gh_pages_commit":"a"*40,"source_main_commit":"b"*40,"publication_workflow_run":123,
            "r2_readback":[{"id":m["canonical"]["id"],"sha256":m["canonical"]["public"]["sha256"],"size":m["size"],"action":"retained"}]}
class ActivationTests(unittest.TestCase):
    def setUp(self):
        self.x,self.y=doc("x"),doc("y")
        self.mx,self.my=desc(self.x),desc(self.y)
        self.r=receipt(self.my)
    def select(self,old=None,new=None,r=None,target=None,c=None,u=None):
        return a.select_append(old or manifest(self.mx),new or manifest(self.mx,self.my),r or self.r,target or reg(self.x,self.y),c or reg(self.x),u or uni(self.x))
    def test_exact_append_and_pending_activation(self):
        self.assertEqual(self.select(),[self.my])
        r={**self.r,"added":[],"pending_activation":["doc-y"]}
        self.assertEqual(self.select(r=r),[self.my])
    def test_no_unreviewed_or_already_live_record(self):
        with self.assertRaises(ValueError):self.select(new=manifest(self.my,self.mx))
        with self.assertRaises(ValueError):self.select(target=reg(self.x,doc("z")))
        with self.assertRaises(ValueError):self.select(c=reg(self.x,self.y),u=uni(self.x,self.y))
        with self.assertRaises(ValueError):self.select(r={**self.r,"r2_readback":[]})
        with self.assertRaises(ValueError):self.select(r={**self.r,"added":["doc-z"]})
    def test_exact_slalom_runtime_transition_preserves_append_anchor(self):
        old={"version":a.SLALOM_PRIOR_VERSION,"code_commit":a.BOOT_CODE,"manifest_commit":a.SLALOM_CODE,
             "manifest_sha256":a.SLALOM_MANIFEST_SHA,"config_sha256":a.SLALOM_CONFIG_SHA,
             "source_gh_pages_commit":a.SLALOM_SOURCE,"documents":409}
        self.assertEqual(a.resolve_anchor(old,a.SLALOM_PRIOR_VERSION),(old,a.BOOT_CODE,a.BOOT_VERSION,a.BOOT_TAG))
        state,code,version,tag=a.resolve_anchor(old,a.SLALOM_VERSION)
        self.assertEqual((code,version,tag),(a.SLALOM_CODE,a.SLALOM_VERSION,a.SLALOM_TAG))
        self.assertEqual(state["version"],a.SLALOM_VERSION)
        self.assertEqual(old["version"],a.SLALOM_PRIOR_VERSION)
        self.assertEqual(a.resolve_anchor(state,a.SLALOM_VERSION),(state,code,version,tag))
        future={**state,"version":FOREIGN,"manifest_commit":"a"*40,"manifest_sha256":"b"*64,"documents":410}
        self.assertEqual(a.resolve_anchor(future,FOREIGN),(future,code,version,tag))
        for key in ("version","manifest_commit","manifest_sha256","config_sha256","source_gh_pages_commit","documents"):
            with self.assertRaises(ValueError):a.resolve_anchor({**old,key:"wrong"},a.SLALOM_VERSION)
        with self.assertRaises(ValueError):a.resolve_anchor(old,FOREIGN)
        with self.assertRaises(ValueError):a.resolve_anchor({**state,"manifest_sha256":"wrong"},a.SLALOM_VERSION)
    def test_active_provider_shape(self):
        self.assertEqual(a.parse_active({"versions":[{"version_id":OLD,"percentage":100}]}),OLD)
        for obj in ({},{"versions":[{"version_id":OLD,"percentage":50},{"version_id":NEW,"percentage":50}]},{"versions":[{"version_id":"invalid","percentage":100}]}):
            with self.assertRaises(ValueError):a.parse_active(obj)
    def test_activate_success_with_propagation_delay(self):
        state=[OLD];calls=[];reads=[]
        def deploy(v):calls.append(v);state[0]=v
        def readback(v):
            reads.append(v)
            if len(reads)==1:raise ValueError("edge lag")
            return 407
        self.assertEqual(a.activate_transaction(lambda:state[0],deploy,readback,lambda _:self.fail("rollback"),lambda:None,OLD,NEW,lambda _:None),407)
        self.assertEqual(calls,[NEW]);self.assertEqual(reads,[NEW,NEW])
    def test_failed_live_verification_rolls_back_and_checks_hosts(self):
        state=[OLD];calls=[];restored=[]
        def deploy(v):calls.append(v);state[0]=v
        def fail(_):raise ValueError("new PDF differs")
        with self.assertRaisesRegex(ValueError,"restored and verified"):
            a.activate_transaction(lambda:state[0],deploy,fail,restored.append,lambda:None,OLD,NEW,lambda _:None)
        self.assertEqual(calls,[NEW,OLD]);self.assertEqual(restored,[OLD])
    def test_concurrent_writer_never_overwritten(self):
        state=[OLD];calls=[]
        def deploy(v):calls.append(v);state[0]=v
        def fail(_):state[0]=FOREIGN;raise ValueError("other deployment")
        with self.assertRaisesRegex(ValueError,"another version"):
            a.activate_transaction(lambda:state[0],deploy,fail,lambda _:self.fail("rollback"),lambda:None,OLD,NEW,lambda _:None)
        self.assertEqual(calls,[NEW]);self.assertEqual(state[0],FOREIGN)
    def test_lost_deploy_acknowledgement_never_retried(self):
        calls=[]
        def deploy(v):calls.append(v);raise TimeoutError("lost ack")
        with self.assertRaisesRegex(RuntimeError,"acknowledgement lost"):
            a.activate_transaction(lambda:OLD,deploy,lambda _:None,lambda _:None,lambda:None,OLD,NEW,lambda _:None)
        self.assertEqual(calls,[NEW])
    def test_readback_both_hosts_both_pdf_aliases_and_prior_rows(self):
        calls=[]
        def get(host,path,version):
            self.assertEqual(version,NEW);calls.append((host,path))
            if path=="/data/documents-2026.json":return json.dumps(reg(self.x,self.y)).encode(),{}
            if path=="/api/registry":return json.dumps(uni(self.x,self.y)).encode(),{}
            return b"%PDF-1.4 y",{"Content-Type":"application/pdf"}
        with patch.object(a,"read_public",side_effect=get):
            self.assertEqual(a.verify_live(reg(self.x),uni(self.x),[self.my],NEW),2)
        self.assertEqual(len(calls),8)
        self.assertEqual({p for h,p in calls if p.endswith(".pdf")},{"/documents/y.pdf","/web/documents/y.pdf"})
        def wrong(host,path,version):
            b,h=get(host,path,version)
            return (b"wrong",h) if path.endswith(".pdf") else (b,h)
        with patch.object(a,"read_public",side_effect=wrong):
            with self.assertRaisesRegex(ValueError,"PDF readback mismatch"):a.verify_live(reg(self.x),uni(self.x),[self.my],NEW)
    def test_exact_review_requires_manifest_only_and_real_bot(self):
        merge,head,base="a"*40,"b"*40,"c"*40
        manifest_bytes=b"exact";r={**self.r,"staging_commit":base}
        state={"code_review":{"commit_sha":head,"status":"completed","has_unresolved_findings":False}}
        comments=[{"user":{"login":"chatgpt-codex-connector[bot]"},"body":"<!-- codex-review-state:v1 "+json.dumps(state)+" -->"}]
        routes={"pulls/7":{"merged":True,"base":{"ref":a.sync.STAGING},"head":{"repo":{"full_name":a.REPO},"sha":head},"merge_commit_sha":merge},
                "git/commits/"+merge:{"parents":[{"sha":base},{"sha":head}]},
                "pulls/7/files?per_page=100":[{"filename":a.MANIFEST}],"issues/7/comments?per_page=100":comments}
        with patch.object(a.sync,"api",side_effect=lambda path:routes[path]),patch.object(a,"git_file",return_value=manifest_bytes):
            self.assertEqual(a.verify_review(7,merge,r,manifest_bytes),merge)
            routes["pulls/7/files?per_page=100"].append({"filename":"unrelated.mjs"})
            with self.assertRaisesRegex(ValueError,"unrelated"):a.verify_review(7,merge,r,manifest_bytes)
            routes["pulls/7/files?per_page=100"].pop()
            comments[0]["user"]["login"]="ordinary-user"
            with self.assertRaisesRegex(ValueError,"review not confirmed"):a.verify_review(7,merge,r,manifest_bytes)
if __name__=="__main__":unittest.main()
