"""Isolated tests for the exact append-only Worker activation contract."""
import importlib.util
import pathlib
import tempfile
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
class WebSchemaTests(unittest.TestCase):
    def setUp(self):
        import sqlite3
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
        CREATE TABLE runtime_pointer(singleton INTEGER PRIMARY KEY,revision TEXT);
        CREATE TABLE runtime_release(revision TEXT PRIMARY KEY,manifest_sha256 TEXT,
           snapshot_sha256 TEXT,document_count INTEGER);
        """)
        self.rev, self.digest, self.snapshot = "c"*40, "a"*64, "b"*64
        self.db.execute("INSERT INTO runtime_pointer VALUES(1,?)", (self.rev,))
        self.db.execute("INSERT INTO runtime_release VALUES(?,?,?,?)",
                        (self.rev,self.digest,self.snapshot,420))
        self.writes = []
        self.env = patch.dict(a.os.environ, {
            "GITHUB_WORKFLOW_REF":a.REPO+"/.github/workflows/cannainsider-publish.yml@refs/heads/main",
            "GITHUB_JOB":"production", "RELEASE_STATUS":"web_only"})
        self.env.start()
        self.addCleanup(self.env.stop)

    def query(self, sql):
        if not sql.startswith(("SELECT","PRAGMA")):
            self.writes.append(sql)
        return [dict(row) for row in self.db.execute(sql)]

    def test_preflight_has_no_side_effects_and_prepare_is_idempotent(self):
        a.ensure_web_schema(self.query, OLD, self.fail)
        self.assertEqual(self.writes, [])
        for _ in range(2):
            a.ensure_web_schema(self.query, OLD, lambda:None, prepare=True)
        self.assertEqual(len(self.writes), 3)
        self.assertTrue(all(s.startswith("CREATE ") for s in self.writes))
        self.assertEqual(self.query("SELECT revision FROM runtime_pointer"),[{"revision":self.rev}])
        self.assertEqual(self.query("SELECT document_count FROM runtime_release"),[{"document_count":420}])

    def test_missing_workflow_authority_never_writes(self):
        for key in ("GITHUB_WORKFLOW_REF","GITHUB_JOB","RELEASE_STATUS"):
            with patch.dict(a.os.environ,{key:"other"}), self.assertRaises(ValueError):
                a.ensure_web_schema(self.query, OLD, lambda:None, prepare=True)
        self.assertEqual(self.writes, [])

    def test_lost_ddl_acknowledgement_resumes_exact_prefix(self):
        def interrupted(sql):
            result = self.query(sql)
            if sql.startswith("CREATE "):
                raise TimeoutError
            return result
        for n in range(1,4):
            with self.assertRaises(TimeoutError):
                a.ensure_web_schema(interrupted,OLD,lambda:None,prepare=True)
            self.assertEqual(len(self.writes), n)
        a.ensure_web_schema(self.query,OLD,self.fail,prepare=True)
        self.assertEqual(len(set(self.writes)),3)

    def test_guard_drift_stops_before_ddl(self):
        def drift():
            raise ValueError("provider moved")
        with self.assertRaisesRegex(ValueError,"provider moved"):
            a.ensure_web_schema(self.query,OLD,drift,prepare=True)
        self.assertEqual(self.writes, [])

    def test_foreign_schema_never_repaired(self):
        self.db.execute("CREATE TABLE publisher_asset_attempts(anchor TEXT PRIMARY KEY,tag TEXT NOT NULL)")
        with self.assertRaises(ValueError):
            a.ensure_web_schema(self.query,OLD,self.fail,prepare=True)
        self.assertEqual(self.writes, [])

    def test_no_overwrite_of_reservations_or_unknown_trigger(self):
        a.ensure_web_schema(self.query,OLD,lambda:None,prepare=True)
        self.db.execute("INSERT INTO publisher_asset_attempts VALUES(?,?)",(OLD,"old"))
        with self.assertRaisesRegex(ValueError,"already reserved"):
            a.ensure_web_schema(self.query,OLD,self.fail,prepare=True)
        self.db.execute("CREATE TRIGGER foreign_trigger AFTER INSERT ON publisher_asset_attempts BEGIN SELECT 1; END")
        with self.assertRaises(ValueError):
            a.ensure_web_schema(self.query,NEW,self.fail,prepare=True)
        self.assertEqual(self.query("SELECT tag FROM publisher_asset_attempts"),[{"tag":"old"}])
        self.assertEqual(len(self.writes),3)

    def test_web_d1_requires_agreement_with_both_hosts(self):
        payload = dict(version=OLD,scope="d1-authoritative",runtime_revision=self.rev,
                       runtime_snapshot_sha256=self.snapshot)
        def identity():
            return a.web_runtime_identity(self.query,OLD,self.rev,self.digest,420)
        good = (json.dumps(payload),{})
        with patch.object(a,"read_public",return_value=good) as read:
            self.assertEqual(identity(),self.snapshot)
            self.assertEqual([x.args[0] for x in read.call_args_list],list(a.sync.HOSTS))
        for key in payload:
            with patch.object(a,"read_public",side_effect=[good,(json.dumps({**payload,key:"bad"}),{})]):
                with self.assertRaises(ValueError):
                    identity()
        self.db.execute("UPDATE runtime_release SET document_count=421")
        with patch.object(a,"read_public",side_effect=self.fail),self.assertRaises(ValueError):
            identity()
        self.assertEqual(self.writes, [])

    def test_exact_web_recovery_skips_document_handoff_only(self):
        cap = dict(documents=[],web_assets={"source_sha": "a"*40})
        with patch.object(a.sync,"direct_authorization",return_value=(cap,b"auth")), \
             patch.object(a.sync,"api",return_value=[{"sha":"b"*40}]), \
             patch.object(a.sync,"json_raw",side_effect=self.fail), \
             patch.object(a.sync,"raw",side_effect=[b"cap",b"auth",b"different",b"auth"]):
            self.assertEqual(a.sync.verify_recovery_approval("a"*40,b"cap","b"*40),cap)
            with self.assertRaises(ValueError):
                a.sync.verify_recovery_approval("a"*40,b"cap","b"*40)


class WebResumeTests(unittest.TestCase):
    def try_upload(self, scenario):
        self.calls = []
        meta = {"annotations":{"workers/tag":"mirror-"+"a"*40},
                "assets":{"config":{},"jwt":"test.asset.token"}}
        def upload(body,ctype):
            self.calls.append(body)
            if scenario=="denied":
                raise ValueError("provider refused")
            raise TimeoutError("lost")
        def latest():
            return NEW if self.calls and scenario!="absent" else OLD
        def metadata(v):
            self.assertEqual(v,NEW)
            annotations = dict(meta["annotations"])
            self.assertIn(annotations["workers/message"].encode(),self.calls[0])
            if scenario=="foreign":
                annotations["workers/message"]="not this upload"
            if scenario=="tag":
                annotations["workers/tag"]="mirror-"+"b"*40
            return {"id":v, "number":3 if scenario=="gap" else 2, "annotations":annotations}
        return a.create_web_version_once(meta,b"bundle",{"id":OLD,"number":1},
            upload,lambda:None,lambda:FOREIGN if self.calls and scenario=="moved" else OLD,
            latest,metadata,wait=lambda _:None)

    def test_exact_successor_after_lost_ack_is_read_without_second_upload(self):
        self.assertEqual(self.try_upload("timeout"),NEW)
        self.assertEqual(len(self.calls),1)

    def test_ambiguous_successor_never_retried(self):
        for case in ("foreign","tag","gap","absent","moved","denied"):
            with self.subTest(case=case):
                with self.assertRaises(ValueError):
                    self.try_upload(case)
                self.assertEqual(len(self.calls),1)

    def test_d1_reservation_pins_original_run_and_content(self):
        import sqlite3
        from asset_session import prepare_asset_schema, reserve_recovery_attempt
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.row_factory = sqlite3.Row
        query = lambda sql:[dict(r) for r in db.execute(sql)]
        prepare_asset_schema(query,lambda:None)
        attempt = dict(prior_version=OLD,authorization_sha="a"*40,manifest_sha256="b"*64,
                       config_sha256="c"*64,capsule_sha256="d"*64)
        checkpoint = dict(attempt,archive_sha256="e"*64,bundle_sha256="f"*64,run_id="10",run_attempt="2")
        del checkpoint["prior_version"]
        reserve_recovery_attempt(query,OLD,"mirror-"+"b"*40,checkpoint)
        web = dict(artifact_sha256="e"*64)
        count = db.total_changes
        a.check_web_reservation(query,attempt,web,10,2,"f"*64)
        for args in ((web,11,2,"f"*64),(web,10,1,"f"*64),(web,10,2,"a"*64),
                     (dict(artifact_sha256="0"*64),10,2,"f"*64)):
            with self.assertRaises(ValueError):
                a.check_web_reservation(query,attempt,*args)
        self.assertEqual(db.total_changes,count)

    def test_disabled_or_foreign_preview_never_uses_live_host(self):
        for subdomain,enabled in (("elsewhere",True),("openroyalacademy",False)):
            with patch.object(a,"cf_read",side_effect=[{"subdomain":subdomain},{"previews_enabled":enabled}]), \
                 patch.object(a,"read_preview",side_effect=self.fail), \
                 patch.object(a,"read_public",side_effect=self.fail),self.assertRaises(ValueError):
                a.check_web_resume_preview("acct","token",NEW,{},"a"*40,"b"*64)

    def test_only_exact_candidate_renders_before_resume(self):
        expected = "https://"+NEW[:8]+"-"+a.WORKER+".openroyalacademy.workers.dev"
        raw = b"reviewed feed"
        probes = {(h,"/snapshot/news-feed.js"):a.sha(raw) for h in a.sync.HOSTS}
        for drift in ("", "release", "snapshot", "public"):
            seen = []
            def read(host,path,v):
                self.assertEqual((host,v),(expected,NEW))
                seen.append(path)
                if path=="/api/release":
                    return json.dumps(dict(scope="d1-authoritative",version=v,runtime_revision="a"*40,
                                   runtime_snapshot_sha256=("c" if drift=="release" else "b")*64)),{}
                which = "snapshot" if path.startswith("/snapshot/") else "public"
                return (b"wrong" if which==drift else raw),{}
            with patch.object(a,"cf_read",side_effect=[{"subdomain":"openroyalacademy"},{"previews_enabled":True}]), \
                 patch.object(a,"read_public",side_effect=self.fail),patch.object(a,"read_preview",side_effect=read):
                args = ("acct","token",NEW,probes,"a"*40,"b"*64)
                if drift:
                    with self.assertRaises(ValueError):
                        a.check_web_resume_preview(*args)
                else:
                    a.check_web_resume_preview(*args)
                    self.assertCountEqual(seen,["/snapshot/news-feed.js","/api/release","/news-feed.js"])

    def test_preview_identity_and_redirect_rejected(self):
        from unittest.mock import MagicMock
        host = "https://"+NEW[:8]+"-worker.test.workers.dev"
        probes = {(h,"/snapshot/file.js"):a.sha(b"ok") for h in a.sync.HOSTS}
        for status,url,version in [(307,host+"/",NEW),(200,host+"/",NEW),
                                   (200,host+"/snapshot/file.js",FOREIGN)]:
            response=MagicMock()
            response.status=status
            response.headers={"X-CannaInsider-Version":version}
            response.geturl.return_value=url
            response.read.return_value=b"ok"
            with patch.object(a.urllib.request,"build_opener") as opener:
                opener.return_value.open.return_value.__enter__.return_value=response
                with self.assertRaises(ValueError):
                    a.verify_candidate_preview(host,NEW,probes)
                self.assertIsInstance(opener.call_args.args[0],a.NoRedirect)
                response.read.assert_not_called()


class ActivationTests(unittest.TestCase):

    def test_recovery_schema_guard(self):
        import sqlite3
        from pathlib import Path
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.row_factory = sqlite3.Row

        def query(sql):
            return [dict(r) for r in db.execute(sql)]

        root = Path(__file__).resolve().parent

        with self.assertRaises(ValueError):
            a.probe_asset_recovery(query)

        for name in ("reservation", "recovery"):
            db.executescript(
                (root / f"publisher-asset-{name}.sql").read_text()
            )

        a.probe_asset_recovery(query)

        db.execute("DROP TRIGGER reserve_recovery_attempt")
        with self.assertRaises(ValueError):
            a.probe_asset_recovery(query)

        db.executescript("""
        CREATE TRIGGER reserve_recovery_attempt
        BEFORE INSERT ON publisher_asset_recovery
        BEGIN
            SELECT 1;
        END;
        """)

        with self.assertRaises(ValueError):
            a.probe_asset_recovery(query)



    def test_asset_reservation_preflight(self):
        import sqlite3
        from contextlib import closing
        from pathlib import Path

        anchor = "817b9032-dcd9-451f-a183-eeed753a8429"
        with closing(sqlite3.connect(":memory:")) as db:
            db.row_factory = sqlite3.Row

            def query(sql):
                return [dict(row) for row in db.execute(sql)]

            with self.assertRaises(ValueError):
                a.probe_asset_reservation(query, anchor)

            db.executescript(Path(__file__).with_name(
                "publisher-asset-reservation.sql"
            ).read_text())

            a.probe_asset_reservation(query, anchor)

            db.execute(
                "INSERT INTO publisher_asset_attempts VALUES (?,?)",
                (anchor, "mirror-" + "a"*40)
            )
            with self.assertRaises(ValueError):
                a.probe_asset_reservation(query, anchor)

            self.assertEqual(
                db.execute(
                    "SELECT COUNT(*) FROM publisher_asset_attempts"
                ).fetchone()[0], 1
            )


    def setUp(self):
        self.x,self.y=doc("x"),doc("y")
        self.mx,self.my=desc(self.x),desc(self.y)
        self.r=receipt(self.my)
    def select(self,old=None,new=None,r=None,target=None,c=None,u=None):
        return a.select_append(old or manifest(self.mx),new or manifest(self.mx,self.my),r or self.r,target or reg(self.x,self.y),c or reg(self.x),u or uni(self.x))
    def test_exact_zero_document_web_only_activation_preserves_append_guard(self):
        old=manifest(self.mx)
        r={"status":"no_append_delta","added":[],"pending_activation":[],"deferred":[],"r2_readback":[]}
        self.assertEqual(a.select_append(old,old,r,reg(self.x),reg(self.x),uni(self.x),web_only=True),[])
        with self.assertRaises(ValueError):
            a.select_append(old,old,r,reg(self.x),reg(self.x),uni(self.x))
        for k in ("added","pending_activation","deferred","r2_readback"):
            with self.subTest(k=k),self.assertRaises(ValueError):
                a.select_append(old,old,{**r,k:["unexpected"]},reg(self.x),reg(self.x),uni(self.x),web_only=True)
        with self.assertRaises(ValueError):
            a.select_append(old,manifest(self.mx,self.my),self.r,reg(self.x,self.y),reg(self.x),uni(self.x),web_only=True)
        with self.assertRaises(ValueError):
            a.select_append(old,old,r,reg(self.x),reg({**self.x,"user_title":"changed"}),uni(self.x),web_only=True)

    def test_historical_registry_integrity_diagnostics(self):
        for registry in ("canonical", "api"):
            for field in ("title", "extra"):
                c=reg(self.x)
                u=uni(self.x)
                target=c if registry=="canonical" else u
                target["documents"][0]={**target["documents"][0],field:"changed"}
                def get(host,path,version):
                    return json.dumps(c if path=="/data/documents-2026.json" else u).encode(),{}
                with patch.object(a,"read_public",side_effect=get):
                    with self.assertRaisesRegex(ValueError,"registry="+registry+" id=doc-x fields="+field):
                        a.verify_live(reg(self.x),uni(self.x),[],NEW)
    def test_historical_registry_key_order_is_not_drift(self):
        c=reg(dict(reversed(list(self.x.items()))))
        u=uni(self.x)
        u["documents"][0]=dict(reversed(list(u["documents"][0].items())))
        def get(host,path,version):
            return json.dumps(c if path=="/data/documents-2026.json" else u).encode(),{}
        with patch.object(a,"read_public",side_effect=get):
            self.assertEqual(a.verify_live(reg(self.x),uni(self.x),[],NEW),1)
    def test_slalom_history_preserves_prior_rows_and_metadata(self):
        baseline={"filings":1,"rows":[{"id":"one","document_id":"doc-x","number":1,"pdf_sha256":"a"*64}]}
        a.verify_slalom_history(baseline,baseline,[])
        for field in ("pdf_sha256","number"):
            altered={"filings":1,"rows":[{**baseline["rows"][0],field:"changed"}]}
            with self.assertRaisesRegex(ValueError,"historical Slalom row changed"):
                a.verify_slalom_history(baseline,altered,[])
        added={"filings":2,"rows":[{"id":"two","document_id":"doc-y","number":2},*baseline["rows"]]}
        with self.assertRaisesRegex(ValueError,"unexpected new Slalom relation"):
            a.verify_slalom_history(baseline,added,[])
        a.verify_slalom_history(baseline,added,[self.my])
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
        calls.clear()
        with patch.object(a,"read_public",side_effect=get):
            self.assertEqual(a.verify_live(reg(self.x),uni(self.x),[self.my],NEW,verify_pdf_bytes=False),2)
        self.assertEqual(len(calls),4)
        self.assertTrue(all(not p.endswith(".pdf") for _,p in calls))
        # The metadata-only first phase does not waive historical drift checks.
        original={**self.x,"user_title":"changed"}
        with patch.object(a,"read_public",side_effect=get):
            with self.assertRaisesRegex(ValueError,"prior registry row changed"):
                a.verify_live(reg(original),uni(self.x),[self.my],NEW,verify_pdf_bytes=False)
    def test_resume_approval_only_renews_receipt(self):
        import copy
        original={"source_sha":"a"*40,"prior_release_sha":"b"*40,"prior_worker_version":OLD,
                  "documents":[a.sync.capsule_contract.public_identity(self.y)]}
        renewed={**original,"source_sha":"c"*40}
        newer=copy.deepcopy(self.y);newer["public"]["approval_receipt"]="renewed approval"
        a.sync.recovery_approval_matches(original,renewed,reg(self.y),reg(newer))
        for bad in ({**renewed,"prior_worker_version":FOREIGN},{**renewed,"documents":[]}):
            with self.assertRaises(ValueError):a.sync.recovery_approval_matches(original,bad,reg(self.y),reg(newer))
        newer["user_title"]="changed"
        with self.assertRaises(ValueError):a.sync.recovery_approval_matches(original,renewed,reg(self.y),reg(newer))
    def test_resume_pointer_guard_and_rollback(self):
        import sqlite3
        target="a"*40;prior="b"*40;foreign="c"*40
        db=sqlite3.connect(":memory:");db.row_factory=sqlite3.Row
        self.addCleanup(db.close)
        query=lambda sql:[dict(r) for r in db.execute(sql).fetchall()]
        self.assertIsNone(a.resume_prior_pointer(query,prior,[None,None]))
        db.executescript("CREATE TABLE runtime_release (revision TEXT); CREATE TABLE runtime_pointer (singleton INTEGER PRIMARY KEY,revision TEXT);")
        self.assertIsNone(a.resume_prior_pointer(query,prior,[None,None]))
        query(a.resume_pointer_sql(None,target))
        self.assertEqual(query("SELECT revision FROM runtime_pointer"),[{"revision":target}])
        query(a.resume_pointer_sql(None,target,restore=True))
        self.assertEqual(query("SELECT revision FROM runtime_pointer"),[])
        db.execute("INSERT INTO runtime_pointer VALUES(1,?)",(prior,))
        self.assertEqual(a.resume_prior_pointer(query,prior,[prior,prior]),prior)
        query(a.resume_pointer_sql(prior,target))
        db.execute("UPDATE runtime_pointer SET revision=?",(foreign,))
        query(a.resume_pointer_sql(prior,target,restore=True))
        self.assertEqual(query("SELECT revision FROM runtime_pointer"),[{"revision":foreign}])
        with self.assertRaises(ValueError):a.resume_prior_pointer(query,prior,[prior,prior])
        with self.assertRaises(ValueError):a.resume_prior_pointer(query,prior,[prior,None])
    def test_resume_r2_reads_exact_bytes_and_never_uploads(self):
        pdf=b"%PDF-1.4 y"
        with patch.object(a.sync,"git_blob",return_value=pdf),patch.object(a.sync,"r2_read",return_value=False) as read:
            a.verify_resume_r2([self.my],{})
            read.assert_called_once_with(self.my["object_key"],pdf)
        with patch.object(a.sync,"git_blob",return_value=pdf),patch.object(a.sync,"r2_read",return_value=True):
            with self.assertRaises(ValueError):a.verify_resume_r2([self.my],{})
        with patch.object(a.sync,"git_blob",return_value=b"changed"):
            with self.assertRaises(ValueError):a.verify_resume_r2([self.my],{})
    def test_dedicated_d1_query_uses_exact_database_and_no_redirects(self):
        class Response(io.BytesIO):
            def __enter__(self):return self
            def __exit__(self,*args):self.close()
        response=Response(json.dumps({"success":True,"errors":[],"result":[{"success":True,"results":[{"authorized":1}]}]}).encode())
        class Opener:
            def open(self,req,timeout):
                self.req=req
                return response
        opener=Opener()
        with patch.object(a.urllib.request,"build_opener",return_value=opener) as factory:
            self.assertEqual(a.cf_d1_query("a"*32,"dedicated-test-token",OLD,"SELECT 1 AS authorized"),[{"authorized":1}])
            self.assertIsInstance(factory.call_args.args[0],a.NoRedirect)
        self.assertEqual(opener.req.full_url,"https://api.cloudflare.com/client/v4/accounts/"+"a"*32+"/d1/database/"+OLD+"/query")
        self.assertEqual(opener.req.get_header("Authorization"),"Bearer dedicated-test-token")
        with self.assertRaises(ValueError):a.cf_d1_query("a"*32,"",OLD,"SELECT 1")
        with self.assertRaises(ValueError):a.cf_d1_query("a"*32,"dedicated-test-token","invalid","SELECT 1")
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
    def test_asset_release_classifier_keeps_document_fast_path(self):
        self.assertEqual(a.classify_asset_release({
            "documents/x.pdf","web/documents/x.pdf","data/documents-2026.json",
            "web/data/documents-2026.json",".source-commit","web/.source-commit"}),"document-only")

    def test_asset_release_classifier_allows_only_article_navigation_surface(self):
        self.assertEqual(a.classify_asset_release({
            "zpravy/15122026-014.html","news/15122026-014.html","news-feed.js","index.html"}),
            "approved-web-change")
        with self.assertRaisesRegex(ValueError,"unreviewed asset release scope"):
            a.classify_asset_release({"scripts/routine_publication.py","index.html"})

    def test_audited_web_asset_delta_is_narrow_and_exact(self):
        old={"index.html":{"type":"blob","mode":"100644","sha":"1"*40},
             "documents/x.pdf":{"type":"blob","mode":"100644","sha":"2"*40}}
        new={**old,"index.html":{"type":"blob","mode":"100644","sha":"3"*40},
             "zpravy/15122026-014.html":{"type":"blob","mode":"100644","sha":"4"*40}}
        with patch.object(a.sync,"release_tree",side_effect=[old,new]):
            mode,entries=a.audited_web_asset_delta("a"*40,"b"*40)
        self.assertEqual(mode,"approved-web-change")
        self.assertEqual(set(entries),{"index.html","zpravy/15122026-014.html"})
        bad={**new,"scripts/unrelated.py":{"type":"blob","mode":"100644","sha":"5"*40}}
        with patch.object(a.sync,"release_tree",side_effect=[old,bad]):
            with self.assertRaisesRegex(ValueError,"unreviewed asset release scope"):
                a.audited_web_asset_delta("a"*40,"b"*40)

    def test_audited_web_anchor_pins_trusted_audit_artifact(self):
        capsule={"web_assets":{"source_sha":"b"*40,"audit_run":77,"artifact_sha256":"a"*64,
                 "paths":["index.html","zpravy/15122026-014.html"]}}
        run={"head_sha":"b"*40}
        artifacts={"artifacts":[{"id":9,"name":"trusted-public-tree-"+"b"*40,
                    "digest":"sha256:"+"a"*64,"expired":False}]}
        auth={"authorized":True,"authorization_scope":"publish-evidence-lab-gh-pages","authorized_target_sha":"b"*40}
        with patch.object(a.sync,"run_checked",return_value=run), \
             patch.object(a.sync,"api",return_value=artifacts), \
             patch.object(a.sync,"json_raw",return_value=auth), \
             patch.object(a.sync,"branch",return_value="c"*40):
            web,artifact=a.audited_web_anchor(capsule)
        self.assertEqual(web["audit_run"],77)
        self.assertEqual(artifact["id"],9)

    def test_direct_web_anchor_requires_exact_protected_capsule(self):
        capsule={"source_sha":"b"*40,"documents":[],"web_assets":{"source_sha":"b"*40,
                 "audit_run":77,"artifact_sha256":"a"*64,"paths":["index.html"]}}
        run={"head_sha":"b"*40}
        artifacts={"artifacts":[{"id":9,"name":"trusted-public-tree-"+"b"*40,
                    "digest":"sha256:"+"a"*64,"expired":False}]}
        with patch.object(a.sync,"run_checked",return_value=run), \
             patch.object(a.sync,"api",return_value=artifacts), \
             patch.object(a.sync,"direct_authorization",return_value=(capsule,b"exact")) as verify, \
             patch.object(a.sync,"json_raw",side_effect=AssertionError("legacy writer must not be used")):
            web,item=a.audited_web_anchor(capsule,"c"*40,b"capsule")
            verify.assert_called_once_with("c"*40,b"capsule")
            self.assertEqual(item["id"],9)
        with patch.object(a.sync,"run_checked",return_value=run), \
             patch.object(a.sync,"api",return_value=artifacts), \
             patch.object(a.sync,"direct_authorization",return_value=({},b"wrong")):
            with self.assertRaises(ValueError):
                a.audited_web_anchor(capsule,"c"*40,b"capsule")

    def test_audited_web_projection_selects_release_site_and_rejects_tampering(self):
        source="b"*40
        home=b'<div class="justice-slalom-shell state-love-shell home-rollup justice-slalom state-love-panel"></div><a data-nav-current-article href="zpravy/15122026-014.html">Latest</a>'
        en=b'<a data-nav-current-article href="news/15122026-014.html">Latest</a>'
        paths=["index.html","en.html","zpravy/15122026-014.html","news/15122026-014.html"]
        files={"release-site/index.html":home,"release-site/en.html":en,
               "release-site/zpravy/15122026-014.html":b"CZ",
               "release-site/news/15122026-014.html":b"EN",
               "release-site/.source-commit":source.encode(),
               "release-site/web/.source-commit":source.encode(),
               "project-memory/private.json":b"not a public asset",
               "web/index.html":b"wrong tree"}
        def archive(entries):
            stream=io.BytesIO()
            with zipfile.ZipFile(stream,"w") as z:
                for p,data in entries.items():z.writestr(p,data)
            return stream.getvalue()
        with tempfile.TemporaryDirectory() as tmp:
            dest=pathlib.Path(tmp)/"public"
            raw=archive(files)
            web={"source_sha":source,"artifact_sha256":a.sha(raw),"paths":paths}
            probes=a.audited_web_projection(raw,web,dest)
            self.assertEqual((dest/"index.html").read_bytes(),home)
            self.assertFalse((dest/"project-memory").exists())
            self.assertEqual(len(probes),len(a.sync.HOSTS)*len(paths))
            self.assertEqual(probes[(a.sync.HOSTS[0],"/snapshot/news/15122026-014.html")],a.sha(b"EN"))
            for entries in ({**files,"../escape":b"x"},{**files,"release-site/web/.source-commit":b"wrong"},
                            {k:v for k,v in files.items() if k!="release-site/news/15122026-014.html"}):
                bad=archive(entries)
                with self.assertRaises(ValueError):
                    a.audited_web_projection(bad,{**web,"artifact_sha256":a.sha(bad)},pathlib.Path(tmp)/"bad")
            with self.assertRaises(ValueError):
                a.audited_web_projection(raw,{**web,"artifact_sha256":"0"*64},pathlib.Path(tmp)/"bad")

    def test_web_upload_uses_valid_routes_dry_run_and_ndjson_identity(self):
        from types import SimpleNamespace
        cfg={"main":"versioned-preview-worker.mjs","assets":{"binding":"ASSETS"},
             "routes":[{"pattern":"cannainsider.eu/*"},{"pattern":"www.cannainsider.eu/*"}]}
        before=json.loads(json.dumps(cfg))
        args=SimpleNamespace(checkout=HERE,wrangler=HERE/"wrangler.js")
        web={"source_sha":"b"*40}
        calls=[]
        def run(command,**kw):
            upload_cfg=json.loads(pathlib.Path(command[command.index("--config")+1]).read_text())
            self.assertEqual(upload_cfg["routes"],["cannainsider.eu/*","www.cannainsider.eu/*"])
            self.assertIn("--strict",command)
            self.assertIn("--keep-vars",command)
            calls.append(command)
            if "--dry-run" in command:
                self.assertNotIn("WRANGLER_OUTPUT_FILE_PATH",kw["env"])
            else:
                pathlib.Path(kw["env"]["WRANGLER_OUTPUT_FILE_PATH"]).write_text(
                    json.dumps({"type":"metadata"})+"\n"+
                    json.dumps({"type":"version-upload","worker_name":a.WORKER,"version_id":NEW})+"\n")
        with patch.object(a.sync,"api",return_value=b"archive"),patch.object(a,"audited_web_projection",return_value={"probe":"digest"}), \
             patch.object(a,"build_keep_assets_bundle",return_value=b"worker"),patch.object(a,"cli",side_effect=run):
            self.assertEqual(a.upload_audited_web_assets(args,cfg,web,{"id":7},"tag",lambda:None,b"manifest","c"*40),
                             (NEW,{"probe":"digest"}))
            self.assertEqual(cfg,before)
            self.assertEqual(len(calls),2)
            self.assertIn("--dry-run",calls[0])
            self.assertNotIn("--dry-run",calls[1])
            with self.assertRaises(ValueError):
                a.upload_audited_web_assets(args,{**cfg,"routes":[{"pattern":"other.example/*"}]},web,{"id":7},
                                            "tag",lambda:None,b"manifest","c"*40)
            self.assertEqual(len(calls),2)
        with patch.object(a.sync,"api",return_value=b"archive"),patch.object(a,"audited_web_projection",return_value={}), \
             patch.object(a,"build_keep_assets_bundle",return_value=b"worker"),patch.object(a,"cli",side_effect=RuntimeError("dry-run failed")) as runner:
            with self.assertRaisesRegex(RuntimeError,"dry-run failed"):
                a.upload_audited_web_assets(args,cfg,web,{"id":7},"tag",lambda:None,b"manifest","c"*40)
            self.assertEqual(runner.call_count,1)

    def direct_assets_fixture(self):
        from types import SimpleNamespace
        cfg={"main":"versioned-preview-worker.mjs",
             "assets":{"binding":"ASSETS"},
             "routes":[{"pattern":"cannainsider.eu/*"},
                       {"pattern":"www.cannainsider.eu/*"}]}
        args=SimpleNamespace(checkout=HERE,wrangler=HERE/"wrangler.js")
        return [args,cfg,{"source_sha":"b"*40},{"id":7},
                "tag",lambda:None,b"manifest","c"*40,
                OLD,lambda:OLD,lambda:OLD,lambda v:{},
                lambda *x:{},[],lambda *x:{},
                lambda *x:{},lambda *x:True]

    def test_direct_audited_assets_success(self):
        args=self.direct_assets_fixture()
        before=json.loads(json.dumps(args[1]))
        def projection(raw,web,root):
            self.assertEqual(raw,b"archive")
            root.mkdir()
            (root/"index.html").write_bytes(b"exact audited HTML")
            return {"probe":"digest"}
        def direct(*values):
            self.assertEqual(values[7],b"worker")
            self.assertEqual((values[10]/"index.html").read_bytes(),
                             b"exact audited HTML")
            return NEW
        with patch.object(a.sync,"api",return_value=b"archive") as fetch, patch.object(a,"audited_web_projection",side_effect=projection), patch.object(a,"build_keep_assets_bundle",return_value=b"worker"), patch.object(a,"draft_upload_web_version",side_effect=direct) as upload, patch.object(a,"cli") as cli:
            self.assertEqual(a.upload_audited_web_assets_direct(*args),
                             (NEW,{"probe":"digest"}))
            fetch.assert_called_once_with("actions/artifacts/7/zip",raw=True)
            upload.assert_called_once()
            cli.assert_not_called()
            self.assertEqual(args[1],before)

    def test_direct_audited_assets_reject_foreign_routes(self):
        args=self.direct_assets_fixture()
        args[1]["routes"]=[{"pattern":"foreign.example/*"}]
        with patch.object(a.sync,"api") as fetch, patch.object(a,"draft_upload_web_version") as upload:
            with self.assertRaises(ValueError):
                a.upload_audited_web_assets_direct(*args)
            fetch.assert_not_called()
            upload.assert_not_called()

    def test_direct_audited_assets_reject_invalid_archive(self):
        args=self.direct_assets_fixture()
        with patch.object(a.sync,"api",return_value=b"invalid"), patch.object(a,"audited_web_projection",side_effect=ValueError("invalid archive")), patch.object(a,"build_keep_assets_bundle") as bundle, patch.object(a,"draft_upload_web_version") as upload:
            with self.assertRaisesRegex(ValueError,"invalid archive"):
                a.upload_audited_web_assets_direct(*args)
            bundle.assert_not_called()
            upload.assert_not_called()

    def test_web_readback_checks_raw_snapshot_and_dynamic_public_projection(self):
        host=a.sync.HOSTS[0]
        article=b'<style>p{color:black}</style><article><pre>exact text</pre><a href="x">link</a></article>'
        home=b'<a data-nav-current-article href="zpravy/15122026-014.html">Latest</a>'
        raw={"/snapshot/index.html":home,"/snapshot/zpravy/15122026-014.html":article}
        live={"/index.html":home+b"<p>dynamic registry</p>","/zpravy/15122026-014.html":article}
        probes={(host,p):a.sha(v) for p,v in raw.items()}
        def get(h,p,v):return (raw[p] if p in raw else live[p],{})
        with patch.object(a,"read_public",side_effect=get):
            a.verify_web_readback(probes,OLD)
            live["/zpravy/15122026-014.html"]=article.replace(b"exact text",b"changed")
            with self.assertRaises(ValueError):a.verify_web_readback(probes,OLD)
            live["/zpravy/15122026-014.html"]=article
            live["/index.html"]=home.replace(b"15122026",b"11092026")
            with self.assertRaises(ValueError):a.verify_web_readback(probes,OLD)

    def test_web_readback_explicit_reader_never_uses_live_hosts(self):
        raw=b"audited javascript"
        probes={(h,"/snapshot/news-feed.js"):a.sha(raw) for h in a.sync.HOSTS}
        calls=[]
        def candidate_reader(host,path,version):
            calls.append((host,path,version))
            return raw,{}
        with patch.object(a,"read_public",side_effect=AssertionError("live read forbidden")):
            a.verify_web_readback(probes,NEW,reader=candidate_reader)
            self.assertEqual(set(calls),{(h,p,NEW) for h in a.sync.HOSTS
                             for p in ("/snapshot/news-feed.js","/news-feed.js")})
            def wrong_bytes(host,path,version):return b"foreign",{}
            with self.assertRaises(ValueError):
                a.verify_web_readback(probes,NEW,reader=wrong_bytes)

    def test_web_only_source_keeps_document_revision_and_exact_audit_source(self):
        cap={"source_sha":"a"*40,"documents":[],"web_assets":{"source_sha":"a"*40}}
        self.assertEqual(a.sync.authorized_release_source(cap,"b"*40,"b"*40,"c"*40),"a"*40)
        with self.assertRaises(ValueError):
            a.sync.authorized_release_source(cap,"b"*40,"d"*40,"c"*40)
        with self.assertRaises(ValueError):
            a.sync.authorized_release_source({**cap,"web_assets":{"source_sha":"e"*40}},"b"*40,"b"*40,"c"*40)
        with self.assertRaises(ValueError):
            a.sync.authorized_release_source({"source_sha":"a"*40,"documents":[{}]},"b"*40,"d"*40,"c"*40)

    def test_sandbox_configuration_isolation(self):
        import copy
        cfg = {
            "name": "cannainsider-assets-test-e1b6ae01afe8",
            "main": "versioned-preview-worker.mjs",
            "compatibility_date": "2026-12-17",
            "compatibility_flags": [],
            "routes": [],
            "assets": {
                "binding": "ASSETS",
                "run_worker_first": True,
                "html_handling": "none",
                "not_found_handling": "none",
                "base_path": "/",
            },
            "version_metadata": {"binding": "CF_VERSION_METADATA"},
            "r2_buckets": [{"binding": "PUBLIC_PDF",
                            "bucket_name": "cannainsider-sandbox-pdf"}],
            "d1_databases": [{"binding": "DB",
                              "database_id": "bbc6c667-7a03-4c22-a0e9-95b18cab9f7d"}],
        }
        a.check_sandbox_config(cfg)

        for key, value in (
            ("html_handling", "auto-trailing-slash"),
            ("not_found_handling", "single-page-application"),
            ("base_path", "/unexpected"),
        ):
            bad = {**cfg, "assets": {**cfg["assets"], key: value}}
            with self.assertRaises(ValueError):
                a.check_sandbox_config(bad)

        with self.assertRaises(Exception):
            a.check_config(cfg, keep_assets=True)
        with self.assertRaises(Exception):
            a.check_sandbox_config(self.code_only_config())
        for key in cfg:
            bad = copy.deepcopy(cfg)
            bad[key] = None
            with self.assertRaises(Exception):
                a.check_sandbox_config(bad)
        bad = dict(cfg, routes=[{"pattern": "cannainsider.eu/*"}])
        with self.assertRaises(Exception):
            a.check_sandbox_config(bad)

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
    def test_draft_web_assets_metadata_and_multipart(self):
        bindings=[{"name":"ASSETS","type":"assets"},{"name":"TOKEN","type":"secret_text","text":"private-value"}]
        expected=[{"name":"ASSETS","type":"assets"},{"name":"TOKEN","type":"secret_text"}]
        jwt="synthetic.payload.signature"
        meta=a.web_assets_metadata(self.code_only_config(),bindings,expected,"mirror-"+"a"*40,jwt)
        self.assertNotIn("keep_assets",meta)
        self.assertEqual(meta["assets"]["jwt"],jwt)
        self.assertEqual(meta["assets"]["config"],{"run_worker_first":True})
        self.assertIn({"name":"TOKEN","type":"inherit"},meta["bindings"])
        self.assertNotIn("private-value",json.dumps(meta))
        with self.assertRaises(ValueError):
            a.version_multipart(meta,b"worker")
        body,ctype=a.version_multipart(meta,b"worker",web_assets=True)
        self.assertIn(jwt.encode(),body)
        self.assertNotIn(b"private-value",body)
        with self.assertRaises(ValueError):
            a.version_multipart({**meta,"keep_assets":True},b"worker",web_assets=True)
        with self.assertRaises(ValueError):
            a.web_assets_metadata(self.code_only_config(),bindings,expected,"mirror-"+"a"*40,"invalid")

    def test_draft_web_version_reservation_and_binding_drift(self):
        import tempfile
        from pathlib import Path
        old="11111111-1111-4111-8111-111111111111"
        new="22222222-2222-4222-8222-222222222222"
        tag="mirror-"+"a"*40
        bindings=[{"name":"ASSETS","type":"assets"},{"name":"TOKEN","type":"secret_text"}]
        for drift in (False,True):
            latest=[old]
            claims=set()
            calls=[]
            def claim(anchor,tag):
                key=(anchor,tag)
                if key in claims:return False
                claims.add(key)
                return True
            cfg=self.code_only_config()
            cfg["assets"].update({
                "html_handling":"none",
                "not_found_handling":"none",
                "base_path":"/"
            })
            def metadata(v):
                assets={
                    "serve_directly":False,
                    "raw_run_worker_first":True,
                    "base_path":"/"
                }
                if v==new:
                    assets.update({
                        "html_handling":"none",
                        "not_found_handling":"none"
                    })
                return {
                    "id":v,
                    "annotations":{"workers/tag":tag},
                    "resources":{
                        "bindings":([] if drift and v==new else bindings),
                        "script_runtime":{
                            "compatibility_date":"2026-01-01",
                            "assets":assets
                        }
                    }
                }
            def upload(body,ctype):
                calls.append(body)
                latest[0]=new
                return {"id":new}
            with tempfile.TemporaryDirectory() as d:
                root=Path(d)
                (root/"index.html").write_text("synthetic")
                def run():
                    return a.draft_upload_web_version(old,lambda:old,lambda:latest[0],metadata,upload,cfg,bindings,b"worker",tag,lambda:None,root,lambda manifest:{"jwt":"synthetic.payload.signature","buckets":[]},lambda *args:self.fail("unexpected asset send"),claim)
                if drift:
                    with self.assertRaises(ValueError):run()
                else:
                    self.assertEqual(run(),new)
                latest[0]=old
                with self.assertRaises(ValueError):run()
                self.assertEqual(len(calls),1)
                self.assertIn(b"synthetic.payload.signature",calls[0])

    def test_web_runtime_transition_strict(self):
        import copy
        before={
            "compatibility_date":"2026-12-17",
            "usage_model":"standard",
            "assets":{
                "serve_directly":False,
                "raw_run_worker_first":True,
                "base_path":"/"
            }
        }
        cfg={"assets":{
            "html_handling":"none",
            "not_found_handling":"none"
        }}
        after=copy.deepcopy(before)
        after["assets"].update(cfg["assets"])

        a.verify_web_runtime_transition(before,after,cfg)
        a.verify_web_runtime_transition(after,after,cfg)

        for key,value in (
            ("serve_directly",True),
            ("raw_run_worker_first",False),
            ("base_path","/unexpected"),
            ("html_handling","auto-trailing-slash"),
            ("not_found_handling","single-page-application")
        ):
            with self.subTest(key=key):
                bad=copy.deepcopy(after)
                bad["assets"][key]=value
                with self.assertRaises(ValueError):
                    a.verify_web_runtime_transition(before,bad,cfg)

        for key in ("compatibility_date","usage_model","unexpected"):
            with self.subTest(key=key):
                bad=copy.deepcopy(after)
                bad[key]="changed"
                with self.assertRaises(ValueError):
                    a.verify_web_runtime_transition(before,bad,cfg)

        for key in cfg["assets"]:
            bad=copy.deepcopy(after)
            del bad["assets"][key]
            with self.assertRaises(ValueError):
                a.verify_web_runtime_transition(before,bad,cfg)

            bad_cfg=copy.deepcopy(cfg)
            del bad_cfg["assets"][key]
            with self.assertRaises(ValueError):
                a.verify_web_runtime_transition(before,after,bad_cfg)

            bad_before=copy.deepcopy(before)
            bad_before["assets"][key]="unexpected"
            with self.assertRaises(ValueError):
                a.verify_web_runtime_transition(bad_before,after,cfg)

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
        omitted={k:value for k,value in v.items() if k!="compatibility_flags"}
        self.assertEqual(a.sanitize_live_config(worker,omitted,routes,OLD),(cfg,bindings))
        explicit={**v,"compatibility_flags":["nodejs_compat"]}
        self.assertEqual(a.sanitize_live_config(worker,explicit,routes,OLD)[0]["compatibility_flags"],["nodejs_compat"])
        for malformed in (None,"nodejs_compat",[1],["BAD FLAG"]):
            with self.assertRaises(ValueError):
                a.sanitize_live_config(worker,{**v,"compatibility_flags":malformed},routes,OLD)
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
    def direct_cap(self):
        return {"schema_version":1,"source_sha":"b"*40,"prior_release_sha":"c"*40,
                "prior_worker_version":OLD,"documents":[a.sync.capsule_contract.public_identity(self.y)]}
    def test_direct_plan_exact_append_and_noop(self):
        cap=self.direct_cap()
        status,target=a.sync.direct_plan(cap,reg(self.x),reg(self.y),reg(self.x),uni(self.x))
        self.assertEqual(status,"prepared")
        self.assertEqual(target,reg(self.x,self.y))
        self.assertEqual(a.sync.direct_plan(cap,target,reg(self.y),target,uni(self.x,self.y)),
                         ("nothing_new",target))
        for source in (reg(self.y,doc("z")),reg({**self.y,"public":{**self.y["public"],"sha256":"0"*64}})):
            with self.assertRaises(ValueError):
                a.sync.direct_plan(cap,reg(self.x),source,reg(self.x),uni(self.x))
        with self.assertRaises(ValueError):
            a.sync.direct_plan(cap,target,reg(self.y),reg(self.x),uni(self.x))
    def test_direct_source_reads_only_new_pdf_and_reuses_alias_blob(self):
        s=a.sync;cap=self.direct_cap();auth="a"*40;prior="c"*40
        pdf=b"%PDF-1.4 y";blob=s.git_object_sha(pdf)
        old=json.dumps(reg(self.x)).encode()
        base={"documents/x.pdf":{"type":"blob","mode":"100644","sha":"d"*40}}
        source={s.SOURCE_PREFIX+"data/documents-2026.json":{"type":"blob","mode":"100644","sha":"e"*40},
                s.SOURCE_PREFIX+"documents/y.pdf":{"type":"blob","mode":"100644","sha":blob}}
        receipt={"status":"live_readback_verified","target_sha":prior,"runtime_version":OLD}
        reads=[]
        def get(rel,tree):
            reads.append(rel)
            if tree is base:
                self.assertIn(rel,("data/documents-2026.json","web/data/documents-2026.json"))
                return old
            if rel.endswith("documents-2026.json"):return json.dumps(reg(self.y)).encode()
            self.assertEqual(rel,s.SOURCE_PREFIX+"documents/y.pdf")
            return pdf
        with patch.object(s,"direct_authorization",return_value=(cap,b"auth")),patch.object(s,"receipt_for",return_value=receipt),patch.object(s,"live_registry",return_value=(OLD,reg(self.x),uni(self.x))),patch.object(s,"release_tree",side_effect=lambda ref:base if ref==prior else source),patch.object(s,"git_blob",side_effect=get):
            _,_,_,status,target,_,entries,new_blobs=s.direct_inputs(auth,b"capsule",7)
        self.assertEqual(status,"prepared")
        self.assertEqual(entries["documents/y.pdf"],blob)
        self.assertEqual(entries["web/documents/y.pdf"],blob)
        self.assertEqual(len(entries),6)
        self.assertEqual(len(new_blobs),2)
        self.assertNotIn("documents/x.pdf",reads)
        self.assertEqual(target,reg(self.x,self.y))
    def test_direct_revision_preserves_every_other_tree_entry(self):
        s=a.sync
        old={"documents/x.pdf":{"mode":"100644","type":"blob","sha":"a"*40}}
        entries={"documents/y.pdf":"b"*40,"web/documents/y.pdf":"b"*40}
        actual={**old,**{p:{"mode":"100644","type":"blob","sha":h} for p,h in entries.items()}}
        s.verify_revision_tree(old,actual,entries)
        with self.assertRaises(ValueError):
            s.verify_revision_tree(old,{**actual,"unrelated":{"mode":"100644","type":"blob","sha":"c"*40}},entries)
        with self.assertRaises(ValueError):
            s.verify_revision_tree(old,{**actual,"documents/x.pdf":{"mode":"100644","type":"blob","sha":"c"*40}},entries)
    def test_web_only_authorization_needs_no_document_source_handoff(self):
        s=a.sync;auth="a"*40;source="b"*40;parent="f"*40
        cap={"schema_version":1,"source_sha":source,"prior_release_sha":"c"*40,
             "prior_worker_version":OLD,"documents":[],
             "web_assets":{"source_sha":source,"audit_run":77,"artifact_sha256":"d"*64,
                           "paths":["index.html","zpravy/15122026-014.html"]}}
        raw=json.dumps(cap).encode()
        authorization=json.dumps({"schema_version":1,"authorization_scope":s.capsule_contract.SCOPE,
              "authorized":True,"authorized_target_sha":source,"capsule_sha256":s.digest(raw)}).encode()
        routes={"git/commits/"+auth:{"parents":[{"sha":parent}]},
                "compare/"+parent+"..."+auth:{"status":"ahead","total_commits":1,"files":[
                    {"filename":s.AUTH_PATH,"status":"modified"},{"filename":s.CAPSULE_PATH,"status":"modified"}]}}
        with patch.object(s,"branch",return_value=auth), \
             patch.object(s,"raw",side_effect=lambda p,ref:authorization if p==s.AUTH_PATH else raw), \
             patch.object(s,"api",side_effect=lambda p:routes[p]):
            self.assertEqual(s.direct_authorization(auth,raw)[0],cap)
        cap["web_assets"]["source_sha"]="e"*40
        bad=json.dumps(cap).encode()
        bad_auth=json.dumps({"schema_version":1,"authorization_scope":s.capsule_contract.SCOPE,
              "authorized":True,"authorized_target_sha":source,"capsule_sha256":s.digest(bad)}).encode()
        with patch.object(s,"branch",return_value=auth), \
             patch.object(s,"raw",side_effect=lambda p,ref:bad_auth if p==s.AUTH_PATH else bad), \
             patch.object(s,"api",side_effect=lambda p:routes[p]), \
             self.assertRaisesRegex(ValueError,"web-only source differs"):
            s.direct_authorization(auth,bad)

    def test_direct_authorization_isolated_source_and_authorization_commits(self):
        s=a.sync;cap=self.direct_cap();auth="a"*40;source="b"*40;parent="f"*40
        raw=json.dumps(cap).encode()
        authorization=json.dumps({"schema_version":1,"authorization_scope":s.capsule_contract.SCOPE,
              "authorized":True,"authorized_target_sha":source,"capsule_sha256":s.digest(raw)}).encode()
        routes={"git/commits/"+auth:{"parents":[{"sha":source}]},
                "compare/"+source+"..."+auth:{"status":"ahead","total_commits":1,"files":[
                    {"filename":s.AUTH_PATH,"status":"modified"},{"filename":s.CAPSULE_PATH,"status":"modified"}]},
                "git/commits/"+source:{"parents":[{"sha":parent}]},
                "compare/"+parent+"..."+source:{"status":"ahead","total_commits":1,"files":[
                    {"filename":s.SOURCE_PREFIX+"documents/y.pdf","status":"added"}]}}
        with patch.object(s,"branch",return_value=auth),patch.object(s,"raw",side_effect=lambda p,ref:authorization if p==s.AUTH_PATH else raw),patch.object(s,"api",side_effect=lambda p:routes[p]):
            self.assertEqual(s.direct_authorization(auth,raw)[0],cap)
            routes["compare/"+parent+"..."+source]["files"].append({"filename":"unrelated.py","status":"modified"})
            with self.assertRaisesRegex(ValueError,"source handoff changes unrelated"):
                s.direct_authorization(auth,raw)
    def test_direct_noop_creates_no_git_objects(self):
        s=a.sync;cap=self.direct_cap()
        with patch.object(s,"direct_inputs",return_value=(cap,7,{"target_sha":"c"*40},"nothing_new",reg(self.x,self.y),{}, {},{})),patch.object(s,"write_api") as write:
            result=s.make_direct_revision("a"*40,b"capsule",7,True)
            self.assertEqual(result["status"],"nothing_new")
            write.assert_not_called()
    def test_prior_manifest_is_bound_to_successful_receipt(self):
        s=a.sync;raw=b"exact manifest"
        with patch.object(s,"trusted_artifact",return_value=raw):
            self.assertEqual(s.prior_manifest_bytes(7,{"manifest_sha256":s.digest(raw)},None),raw)
            with self.assertRaises(ValueError):s.prior_manifest_bytes(7,{"manifest_sha256":"0"*64},None)
    def test_recovery_context_exact_artifact_and_terminal_run(self):
        cap=self.direct_cap()
        candidate=b'{"documents":[]}'
        attempt=a.sync.capsule_contract.make_attempt(cap,"a"*40,"d"*40,b"capsule",candidate,b"config",NEW)
        probes={(h,p):"e"*64 for h in a.sync.HOSTS for p in a.PROBE_PATHS}
        ctx=a.make_recovery_context(attempt,{"status":"staged"},candidate,reg(self.x),uni(self.x),probes)
        raw=a.sync.capsule_contract.attempt_bytes(attempt)
        with patch.object(a.sync,"api",return_value={"status":"completed"}),patch.object(a,"trusted_attempt",return_value=raw),patch.object(a.sync,"trusted_artifact",return_value=json.dumps(ctx).encode()):
            rec,loaded,b,hashes,target_hashes=a.read_recovery_context(7,2,"d"*40)
            self.assertEqual((rec,loaded,b,hashes),(attempt,ctx,candidate,probes))
        with patch.object(a.sync,"api",return_value={"status":"in_progress"}),patch.object(a,"trusted_attempt",return_value=raw),patch.object(a.sync,"trusted_artifact",return_value=json.dumps(ctx).encode()):
            with self.assertRaisesRegex(ValueError,"not terminal"):
                a.read_recovery_context(7,2,"d"*40)
            self.assertEqual(a.read_recovery_context(7,2,"d"*40,require_terminal=False)[0],attempt)
        for tampered in ({**ctx,"manifest_base64":"eA=="},{**ctx,"assets":ctx["assets"][:-1]},{**ctx,"attempt":{**attempt,"new_version":FOREIGN}}):
            with patch.object(a.sync,"api",return_value={"status":"completed"}),patch.object(a,"trusted_attempt",return_value=raw),patch.object(a.sync,"trusted_artifact",return_value=json.dumps(tampered).encode()):
                with self.assertRaises(ValueError):a.read_recovery_context(7,2,"d"*40)
    def test_exact_cloud_slalom_transition_and_foreign_version_refusal(self):
        s=a.sync
        c,u=reg(self.x),uni(self.x)
        old={"status":"live_readback_verified","target_sha":s.DIRECT_BOOT_RELEASE,
             "runtime_version":s.DIRECT_BOOT_VERSION,"hosts":[{"registry_count":409},{"registry_count":409}]}
        pr={"merged":True,"merge_commit_sha":s.SLALOM_MERGE,"head":{"sha":s.SLALOM_REVIEWED_HEAD}}
        with patch.object(s,"SLALOM_CANONICAL_SHA",s.snapshot_digest(c)),patch.object(s,"SLALOM_UNIFIED_SHA",s.snapshot_digest(u)),patch.object(s,"api",return_value=pr):
            self.assertIs(s.resolve_direct_anchor(old,s.DIRECT_BOOT_VERSION,c,u),old)
            derived=s.resolve_direct_anchor(old,s.SLALOM_VERSION,c,u)
            self.assertEqual(derived["code_commit"],s.SLALOM_CODE)
            self.assertEqual(derived["runtime_transition_from"],s.DIRECT_BOOT_VERSION)
            self.assertEqual(derived["runtime_version"],s.SLALOM_VERSION)
            self.assertEqual(old["runtime_version"],s.DIRECT_BOOT_VERSION)
            for v,canonical,unified in ((FOREIGN,c,u),(s.SLALOM_VERSION,reg(self.y),u),(s.SLALOM_VERSION,c,uni(self.y))):
                with self.assertRaises(ValueError):s.resolve_direct_anchor(old,v,canonical,unified)
            pr["merged"]=False
            with self.assertRaises(ValueError):s.resolve_direct_anchor(old,s.SLALOM_VERSION,c,u)
    def test_wrangler_generated_readme_and_map_not_modules(self):
        with tempfile.TemporaryDirectory() as tmp:
            dest=pathlib.Path(tmp)
            module=dest/"versioned-preview-worker.js"
            module.write_bytes(b"export default {}")
            (dest/"README.md").write_text("Wrangler generated build instructions")
            (dest/"versioned-preview-worker.js.map").write_text("{}")
            self.assertEqual(a.read_single_worker_bundle(dest),b"export default {}")
            for name in ("worker.mjs","extra.mjs","extra.wasm","unknown.txt","extra.js.map","nested/README.md"):
                unexpected=dest/name
                unexpected.parent.mkdir(exist_ok=True)
                unexpected.write_bytes(b"unexpected")
                with self.assertRaisesRegex(ValueError,"not a single ES module"):
                    a.read_single_worker_bundle(dest)
                unexpected.unlink()
            module.unlink()
            with self.assertRaisesRegex(ValueError,"not a single ES module"):
                a.read_single_worker_bundle(dest)
            module.write_bytes(b"")
            with self.assertRaisesRegex(ValueError,"empty Worker"):
                a.read_single_worker_bundle(dest)
class ResourceInventoryTests(unittest.TestCase):
    def test_inventory_pagination(self):
        from urllib.parse import urlparse, parse_qs
        from unittest.mock import MagicMock
        db = "12345678-1234-1234-1234-123456789abc"
        calls = []
        def response(req, timeout):
            url = urlparse(req.full_url)
            q = parse_qs(url.query)
            scope = req.get_header("Cf-r2-jurisdiction")
            calls.append((url.path, q, scope))
            self.assertEqual(req.get_method(), "GET")
            if url.path.endswith("/r2/buckets"):
                if scope == "eu":
                    second = "cursor" in q
                    result = {"buckets":[{"name":"private-b" if second else "private-a","jurisdiction":"eu"}]}
                    info = {"total_count":2, **({} if second else {"cursor":"next"})}
                else:
                    result, info = {"buckets":[]}, {"total_count":0}
            elif url.path.endswith("/d1/database"):
                page = int(q["page"][0])
                result = [{"uuid":db if page==1 else "other-id","jurisdiction":"eu"}]
                info = {"page":page,"total_count":2,"per_page":100}
            else:
                result, info = {"uuid":db,"jurisdiction":"eu"}, {}
            cm = MagicMock()
            cm.__enter__.return_value.read.return_value = json.dumps(
                {"success":True,"result":result,"result_info":info}).encode()
            return cm
        with patch.object(a.urllib.request, "build_opener") as opener:
            opener.return_value.open.side_effect = response
            report = a.capture_resource_inventory("a"*32,"fake-token",{"d1_databases":[{"database_id":db}]})
        self.assertTrue(report["complete"])
        self.assertEqual(report["r2"]["eu"]["jurisdiction_counts"], {"eu":2})
        self.assertEqual(report["d1"]["jurisdiction_counts"], {"eu":2})
        self.assertEqual(len(calls), 9)
        self.assertNotIn("private-", json.dumps(report))


    def test_public_inventory_redacts_private_metadata(self):
        report = {"captured_at":"2026-12-16", "complete":True,
                  "r2":{"eu":{"status":"ok","buckets":[{"name":"PRIVATE_BUCKET","jurisdiction":"eu"}]}},
                  "d1":{"status":"ok","databases":[{"uuid":"PRIVATE_UUID","name":"PRIVATE_DB"}]},
                  "production_d1":{"status":"ok","uuid":"PRIVATE_UUID","name":"PRIVATE_DB"}}
        result = a.sanitize_resource_inventory(report, {})
        self.assertNotIn("PRIVATE", json.dumps(result))
        self.assertEqual(result["r2"]["eu"]["jurisdiction_counts"], {"eu":1})
        self.assertEqual(result["d1"]["jurisdiction_counts"], {"unverified":1})
        self.assertEqual(result["production_d1"]["jurisdiction"], "unverified")

    def test_permission_failure_does_not_confirm_eu(self):
        report = {"captured_at":"2026-12-16", "complete":False,
                  "r2":{"eu":{"status":"unverified"}},
                  "d1":{"status":"unverified"},
                  "production_d1":{"status":"unverified"}}
        result = a.sanitize_resource_inventory(report, {})
        self.assertFalse(result["complete"])
        self.assertEqual(result["r2"]["eu"]["jurisdiction_counts"], {})
        self.assertEqual(result["production_d1"]["jurisdiction"], "unverified")

class R2AbsenceTests(unittest.TestCase):
    def test_only_explicit_absence(self):
        for status,code,allowed in [(404,"NoSuchKey",True),(404,10007,True),(404,10006,False),(404,10000,False),(401,10007,False),(403,10007,False),(429,10007,False),(500,10007,False),(403,"NoSuchKey",False),(429,"NoSuchKey",False),(500,"NoSuchKey",False)]:
            with self.subTest(status=status,code=code):
                err=a.sync.urllib.error.HTTPError("https://example.test",status,"error",{},io.BytesIO(json.dumps({"errors":[{"code":code}]}).encode()))
                with patch.dict(a.sync.os.environ,{"CLOUDFLARE_ACCOUNT_ID":"a"*32,"CLOUDFLARE_API_TOKEN":"test"}), patch.object(a.sync.urllib.request,"build_opener") as opener:
                    opener.return_value.open.side_effect=err
                    if allowed:self.assertTrue(a.sync.r2_object_absent("legacy-public-mirror/"+"b"*64+".pdf"))
                    else:
                        with self.assertRaises(ValueError):a.sync.r2_object_absent("legacy-public-mirror/"+"b"*64+".pdf")

if __name__=="__main__":unittest.main()
