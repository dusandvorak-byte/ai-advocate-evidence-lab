"""Isolated tests for the exact append-only Worker activation contract."""
import importlib.util
import pathlib
import unittest
from unittest.mock import patch
import json
import io
import zipfile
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
    def test_capsule_adapter_reuses_incremental_plan(self):
        contract=a.sync.capsule_contract
        capsule={"schema_version":1,"source_sha":"b"*40,"prior_release_sha":"c"*40,
                 "prior_worker_version":OLD,"documents":[contract.public_identity(self.y)]}
        raw=json.dumps(capsule).encode()
        authorization=json.dumps({"schema_version":1,"authorization_scope":contract.SCOPE,
                                  "authorized":True,"authorized_target_sha":"b"*40,
                                  "capsule_sha256":contract.digest(raw)}).encode()
        frozen={"archive_pdf_paths":[]}
        result=a.sync.capsule_plan(raw,authorization,reg(self.x),reg(self.x,self.y),
                                  manifest(self.mx),frozen,reg(self.x),uni(self.x),
                                  "a"*40,"b"*40,123)
        self.assertEqual(result[1],[self.my])
        self.assertEqual(result[2:],[[],[],[]] if isinstance(result[2:],list) else ([],[],[]))
        target=reg(self.x,self.y)
        result=a.sync.capsule_plan(raw,authorization,target,target,manifest(self.mx,self.my),
                                  frozen,target,uni(self.x,self.y),"a"*40,"b"*40,123)
        self.assertEqual(result[1:],([],[],[],["doc-y"]))
        with self.assertRaises(ValueError):
            a.sync.capsule_plan(raw,authorization,reg(self.x),reg(self.x,self.y,doc("z")),
                                manifest(self.mx),frozen,reg(self.x),uni(self.x),
                                "a"*40,"b"*40,123)
    def test_trusted_attempt_artifact_identity_and_no_foreign_workflow(self):
        head="a"*40
        raw=b"exact receipt"
        buf=io.BytesIO()
        with zipfile.ZipFile(buf,"w") as archive:
            archive.writestr("activation-attempt.json",raw)
        blob=buf.getvalue()
        run={"path":a.ATTEMPT_WORKFLOW,"head_branch":"main","head_sha":head,
             "event":"workflow_dispatch","run_attempt":1,
             "repository":{"full_name":a.REPO},"head_repository":{"full_name":a.REPO}}
        item={"id":12,"name":"cannainsider-activation-attempt-7-1","expired":False,
              "size_in_bytes":len(blob),"digest":"sha256:"+a.sha(blob)}
        routes={"actions/runs/7":run,"compare/"+head+"..."+head:{"status":"identical"},
                "actions/runs/7/artifacts?per_page=100":{"total_count":1,"artifacts":[item]},
                "actions/artifacts/12/zip":blob}
        with patch.object(a.sync,"api",side_effect=lambda path,**kw:routes[path]),patch.object(a.sync,"branch",return_value=head):
            self.assertEqual(a.trusted_attempt(7,1,head),raw)
            item["digest"]="sha256:"+"0"*64
            with self.assertRaisesRegex(ValueError,"digest mismatch"):
                a.trusted_attempt(7,1,head)
            run["head_branch"]="untrusted"
            with self.assertRaisesRegex(ValueError,"trusted main publisher"):
                a.trusted_attempt(7,1,head)
    def test_durable_adapter_reuses_existing_transaction(self):
        cap={"source_sha":"b"*40,"prior_release_sha":"c"*40,"prior_worker_version":OLD}
        p=a.sync.capsule_contract
        attempt=p.make_attempt(cap,"d"*40,"e"*40,b"capsule",b"manifest",b"config",NEW)
        state=[OLD];calls=[]
        def deploy(v):
            calls.append(v);state[0]=v
        with patch.object(a,"trusted_attempt",return_value=p.attempt_bytes(attempt)):
            self.assertEqual(a.activate_durable_attempt(attempt,7,1,"f"*40,
                lambda:state[0],deploy,lambda v:v==NEW,lambda v:v==OLD,lambda:None),True)
        self.assertEqual(calls,[NEW])
        with patch.object(a,"trusted_attempt",return_value=b"bad"):
            with self.assertRaises(ValueError):
                a.activate_durable_attempt(attempt,7,1,"f"*40,lambda:state[0],
                    deploy,lambda v:True,lambda v:True,lambda:None)
        self.assertEqual(calls,[NEW])
    def code_only_config(self):
        return {"name":a.WORKER,"main":"versioned-preview-worker.mjs",
                "r2_buckets":[{"binding":"PUBLIC_PDF","bucket_name":a.sync.BUCKET,"jurisdiction":"eu"}],
                "routes":[{"pattern":"cannainsider.eu/*"},{"pattern":"www.cannainsider.eu/*"}],
                "assets":{"binding":"ASSETS","run_worker_first":True},
                "version_metadata":{"binding":"CF_VERSION_METADATA"},
                "d1_databases":[{"binding":"DB","database_id":"example"}],
                "compatibility_date":"2026-01-01","compatibility_flags":[]}
    def test_keep_assets_payload_no_local_archive_or_secrets(self):
        cfg=self.code_only_config()
        bindings=[{"name":"ASSETS","type":"assets"},{"name":"TOKEN","type":"secret_text","text":"private-value"}]
        expected=[{"name":"ASSETS","type":"assets"},{"name":"TOKEN","type":"secret_text"}]
        meta=a.keep_assets_metadata(cfg,bindings,expected,"mirror-"+"a"*40)
        self.assertIs(meta["keep_assets"],True)
        self.assertEqual(meta["assets"],{"config":{"run_worker_first":True}})
        self.assertNotIn("jwt",meta["assets"])
        self.assertNotIn("private-value",json.dumps(meta))
        self.assertIn({"name":"TOKEN","type":"inherit"},meta["bindings"])
        body,ctype=a.version_multipart(meta,b"export default {}")
        self.assertIn(b'"keep_assets":true',body)
        self.assertIn(b'export default {}',body)
        self.assertNotIn(b"private-value",body)
        self.assertTrue(ctype.startswith("multipart/form-data; boundary="))
        cfg["assets"]["directory"]="/old/archive"
        with self.assertRaises(ValueError):
            a.keep_assets_metadata(cfg,bindings,expected,"mirror-"+"a"*40)
    def test_keep_assets_upload_guards_and_no_traffic_switch(self):
        bindings=[{"name":"ASSETS","type":"assets"}]
        resources={"bindings":bindings,"script_runtime":{"compatibility_date":"2026-01-01"}}
        tag="mirror-"+"a"*40
        latest=[OLD]; calls=[]
        def metadata(v):
            return {"id":v,"resources":resources,"annotations":{"workers/tag":tag}}
        def upload(body,ctype):
            calls.append(body);latest[0]=NEW
            return {"id":NEW}
        def go():
            return a.upload_keep_assets(OLD,lambda:OLD,lambda:latest[0],metadata,upload,
                self.code_only_config(),bindings,b"export default {}",tag,lambda:None)
        latest[0]=FOREIGN
        with self.assertRaisesRegex(ValueError,"not latest"):
            go()
        self.assertEqual(calls,[])
        latest[0]=OLD
        self.assertEqual(go(),NEW)
        self.assertEqual(len(calls),1)
        with self.assertRaises(ValueError):
            go()
        self.assertEqual(len(calls),1)
    def test_keep_assets_reject_provider_runtime_drift(self):
        bindings=[{"name":"ASSETS","type":"assets"}]; latest=[OLD]
        tag="mirror-"+"a"*40
        def meta(v):
            return {"id":v,"annotations":{"workers/tag":tag},
                    "resources":{"bindings":bindings,"script_runtime":{"compatibility_date":v}}}
        def upload(body,ctype):
            latest[0]=NEW
            return {"id":NEW}
        with self.assertRaisesRegex(ValueError,"script_runtime"):
            a.upload_keep_assets(OLD,lambda:OLD,lambda:latest[0],meta,upload,
                self.code_only_config(),bindings,b"export default {}",tag,lambda:None)
    def test_sanitize_exact_live_config(self):
        rows=[{"name":"ASSETS","type":"assets"},{"name":"DB","type":"d1","database_id":OLD},
              {"name":"PUBLIC_PDF","type":"r2_bucket","bucket_name":a.sync.BUCKET,"jurisdiction":"eu"},
              {"name":"CF_VERSION_METADATA","type":"version_metadata"},
              {"name":"PRIVATE_VALUE","type":"plain_text","text":"do-not-export"},
              {"name":"SECRET","type":"secret_text","text":"private-secret"}]
        worker={"name":a.WORKER}
        v={"id":OLD,"bindings":rows,"compatibility_date":"2026-01-01T00:00:00Z",
           "compatibility_flags":[],"assets":{"config":{"run_worker_first":True,
           "html_handling":"auto-trailing-slash"},"jwt":"never-export"},"author_email":"private@example.test"}
        routes=[{"pattern":p,"script":a.WORKER} for p in ("cannainsider.eu/*","www.cannainsider.eu/*")]
        cfg,bindings=a.sanitize_live_config(worker,v,routes,OLD)
        self.assertEqual(cfg["compatibility_date"],"2026-01-01")
        self.assertEqual(cfg["d1_databases"][0]["database_id"],OLD)
        self.assertEqual(cfg["assets"]["html_handling"],"auto-trailing-slash")
        serial=json.dumps([cfg,bindings])
        for private in ("do-not-export","private-secret","never-export","private@example.test"):
            self.assertNotIn(private,serial)
        self.assertIn({"name":"SECRET","type":"secret_text"},bindings)
        with self.assertRaises(ValueError):
            a.sanitize_live_config(worker,{**v,"id":NEW},routes,OLD)
        with self.assertRaises(ValueError):
            a.sanitize_live_config(worker,v,routes[:1],OLD)
        with self.assertRaises(ValueError):
            a.sanitize_live_config(worker,{**v,"assets":{"config":{}}},routes,OLD)
if __name__=="__main__":unittest.main()
