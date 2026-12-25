"""Synthetic multi-context cache tests. No real policy or PDFs."""
import hashlib
import hmac
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location("restore_machine_facts", Path(__file__).with_name("restore_machine_facts.py"))
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
import pdf_audit_ledger as l

class FakeLedger:
    def __init__(self, path):
        self.root = path
        self.entries = path / 'entries'
        self.entries.mkdir(parents=True)
    def _mac(self, payload):
        return hmac.new(b"synthetic-key", l.canonical(payload), hashlib.sha256).hexdigest()

def facts():
    v = {k: True for k in l.TRUE_FIELDS}
    v.update({k: False for k in l.FALSE_FIELDS})
    v.update({k: 0 for k in l.ZERO_FIELDS})
    v.update({k: [] for k in l.EMPTY_FIELDS})
    v.update(page_count=1, pdf_header_offset=0, pdf_eof_count=1, pdf_startxref_count=1,
             xmp_present=False, public_copy_notice_present=False, not_byte_identical_notice_present=False,
             text_extraction_engines=["qpdf/qdf", "PyMuPDF", "pdftotext/poppler"],
             metadata_keys_present=["format"],
             content_privacy_signals={"email_like_count":0,"czech_birth_number_like_count":0,"phone_like_count":0},
             machine_privacy_status="NO_OBVIOUS_HIGH_RISK_PATTERN")
    return v

class RestoreTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.source = self.root / "source"
        self.source.mkdir()
        self.ledger = FakeLedger(self.root / "cache")

    def entry(self, engine, pdf="a"*64, mutate=None, sign=True):
        k = l.cache_key(pdf, "b"*64, "c"*64, engine)
        payload = dict(schema=1,key=k,pdf_sha256=pdf,policy_sha256="b"*64,
                       private_policy_identity="c"*64,engine_sha256=engine,
                       origin=dict(repository=m.REPO,workflow=m.trusted_origin.__globals__["WORKFLOW"],
                                   run_id=1,run_attempt=1,source_commit="d"*40),
                       facts=facts(),scope="machine-facts-only")
        mac = self.ledger._mac(payload)
        if mutate:
            mutate(payload)
        if sign:
            mac = self.ledger._mac(payload)
        path = self.source / (k+".json")
        path.write_bytes(l.canonical(dict(payload=payload,hmac_sha256=mac)))
        return path

    def test_two_engine_contexts_for_same_pdf_coexist_and_duplicates_are_not_rewritten(self):
        a = self.entry("e"*64)
        b = self.entry("f"*64)
        self.assertEqual(m.import_entries(self.source,self.ledger),2)
        self.assertEqual(m.import_entries(self.source,self.ledger),0)
        self.assertEqual((self.ledger.entries/a.name).read_bytes(),a.read_bytes())
        self.assertEqual((self.ledger.entries/b.name).read_bytes(),b.read_bytes())

    def test_tampering_failed_facts_and_wrong_identity_rejected(self):
        self.entry("e"*64,mutate=lambda p:p["facts"].update(page_count=2),sign=False)
        self.entry("f"*64,mutate=lambda p:p["facts"].update(inline_image_stream_count=1))
        self.entry("1"*64,mutate=lambda p:p.update(key="0"*64))
        self.assertEqual(m.import_entries(self.source,self.ledger),0)

    def test_bounded_import(self):
        self.entry("e"*64)
        self.entry("f"*64)
        with patch.object(m,"MAX_ENTRIES",1):
            self.assertEqual(m.import_entries(self.source,self.ledger),1)
            self.assertEqual(m.import_entries(self.source,self.ledger),0)
        self.assertEqual(len(list(self.ledger.entries.iterdir())),1)

    def test_retention_survives_actual_finish_and_repeated_context_switches(self):
        from pdf_audit_incremental import IncrementalAudit
        a = self.entry("e"*64)
        b = self.entry("f"*64)
        self.assertEqual(m.import_entries(self.source, self.ledger), 2)
        origin = {"source_commit": "d"*40}
        for i, current in enumerate([a,b,b,b,b,b,a]):
            retained = FakeLedger(self.root / f"retained-{i}")
            self.assertEqual(m.preserve_contexts(self.ledger, retained), 2)
            scan = IncrementalAudit(self.ledger, b"synthetic-key", "b"*64,
                                    "e"*64 if current == a else "f"*64, origin)
            scan.used.add(current.stem)
            scan.finish()
            self.assertEqual({p.name for p in self.ledger.entries.iterdir()}, {current.name})
            self.assertEqual(m.rejoin_contexts(self.ledger, retained), 1)
            self.assertEqual({p.name for p in self.ledger.entries.iterdir()}, {a.name,b.name})
            self.assertEqual((self.ledger.entries/a.name).read_bytes(),a.read_bytes())
            self.assertEqual((self.ledger.entries/b.name).read_bytes(),b.read_bytes())

    def test_retention_rejects_tampering_and_prioritizes_current_facts(self):
        a = self.entry("e"*64)
        b = self.entry("f"*64)
        m.import_entries(self.source, self.ledger)
        retained = FakeLedger(self.root / "retained")
        m.preserve_contexts(self.ledger, retained)
        (self.ledger.entries/a.name).unlink()
        (retained.entries/a.name).write_text("{}")
        self.assertEqual(m.rejoin_contexts(self.ledger, retained), 0)
        self.assertEqual((self.ledger.entries/b.name).read_bytes(), b.read_bytes())

    def test_route_only_successes_do_not_exhaust_retained_cache_search(self):
        origin={"run_id":999,"source_commit":"d"*40}
        good={"id":101,"head_sha":"a"*40}
        summaries=[{"id":i,"head_sha":"b"*40} for i in range(1,101)]
        attempted=[]
        def api(path):
            if "runs?" in path:
                return {"workflow_runs":summaries if "page=1" == path.split("&")[-1] else [good]}
            if path=="actions/runs/101":
                attempted.append(101)
                return {"id":101,"head_sha":"a"*40}
            if path.startswith("actions/runs/") and path.endswith("/artifacts?per_page=100"):
                return {"artifacts":[{"name":m.PREFIX+"a"*40,"expired":False,
                    "id":1,"digest":"sha256:"+"f"*64,"size_in_bytes":1}]} if "/101/" in path else {"artifacts":[]}
            raise AssertionError(path)
        root=self.root/"restore"
        with patch.object(m,"api",side_effect=api),patch.object(m,"trusted_origin",return_value=origin), \
             patch.object(m,"private_store",return_value=root),patch.object(m,"derived_key",return_value=b"s"*32), \
             patch.object(m,"successful_prior",return_value=True),patch.object(m.subprocess,"run",side_effect=OSError), \
             patch.dict(m.os.environ,{"GITHUB_EVENT_NAME":"push","EVIDENCE_LAB_PRIVATE_REDACTION_POLICY_HMAC_KEY":"synthetic"}):
            m.restore(root)
        self.assertEqual(attempted,[101])

    def owner_fixture(self):
        origin={"run_id":999,"source_commit":"d"*40}
        actor={"login":m.OWNER,"id":m.OWNER_ID}
        repo={"full_name":m.REPO,"id":m.REPO_ID,"owner":actor.copy()}
        run={"id":123,"head_sha":"a"*40,"head_branch":"main","path":m.WORKFLOW,"workflow_id":m.WORKFLOW_ID,
             "event":"workflow_dispatch","status":"completed","conclusion":"success","run_attempt":1,
             "actor":actor.copy(),"triggering_actor":actor.copy(),"repository":repo.copy(),"head_repository":repo.copy()}
        provenance={"id":123,"repository_id":m.REPO_ID,"head_repository_id":m.REPO_ID,"head_branch":"main","head_sha":"a"*40}
        names=[m.OWNER_SEED_PREFIX+run["head_sha"],"trusted-public-tree-"+run["head_sha"],
               "evidence-lab-pdf-shard-diagnostic-"+run["head_sha"]]
        listing={"total_count":3,"artifacts":[{"id":i+1,"name":name,"size_in_bytes":256,
            "expired":False,"digest":"sha256:"+"f"*64,"workflow_run":provenance.copy()} for i,name in enumerate(names)]}
        names=["Refresh audited public tree with append-only changes","Reverify canonical PDF provenance on exact staged tree",
               "Reuse verified PDF facts; scan only missing exact identities","Verify all fragments are present and assemble",
               "Upload prepared public tree and hardening report","Upload sanitized release evidence",m.SEAL_STEP,m.UPLOAD_STEP]
        steps=[{"name":n,"conclusion":"success"} for n in names]+[
            {"name":"Emergency full reconstruction (explicit manual recovery only)","conclusion":"skipped"}]
        jobs={"total_count":3,"jobs":[{"name":"audit","conclusion":"success","steps":steps},
            {"name":"retained-editorial","conclusion":"skipped"},{"name":"a10-policy-readonly","conclusion":"skipped"}]}
        return run,origin,listing,jobs

    def test_owner_manual_seed_exact_producer_and_pair(self):
        run,origin,listing,jobs=self.owner_fixture()
        with patch.object(m,"api",return_value=jobs):
            self.assertEqual(m.verify_owner_manual_seed(run,origin,listing),listing["artifacts"][0])
        def reject(mutator):
            run,origin,listing,jobs=self.owner_fixture()
            mutator(run,origin,listing,jobs)
            with patch.object(m,"api",return_value=jobs):
                self.assertIsNone(m.verify_owner_manual_seed(run,origin,listing))
        for key,val in (("actor",{"login":"someone","id":m.OWNER_ID}),("triggering_actor",{"login":m.OWNER,"id":12}),
                        ("event","push"),("run_attempt",2),("status","in_progress"),("conclusion","failure"),
                        ("head_branch","other"),("head_sha",origin["source_commit"]),("path","wrong"),("workflow_id",1),
                        ("repository",{"full_name":m.REPO,"id":1}),("id",origin["run_id"])):
            with self.subTest(key=key):
                reject(lambda r,o,l,j:r.update({key:val}))
        for index in range(3):
            for key,val in (("expired",True),("digest","sha256:bad"),("name","wrong"),("workflow_run",{}),("id",0),("size_in_bytes",0)):
                with self.subTest(index=index,key=key):
                    reject(lambda r,o,l,j:l["artifacts"][index].update({key:val}))
            reject(lambda r,o,l,j:l["artifacts"].pop(index))
        reject(lambda r,o,l,j:l.update(total_count=1000))
        reject(lambda r,o,l,j:l["artifacts"][1].update(id=1))
        reject(lambda r,o,l,j:l["artifacts"].append(l["artifacts"][0].copy()))
        for index in range(9):
            with self.subTest(step=index):
                reject(lambda r,o,l,j:j["jobs"][0]["steps"][index].update(conclusion="failure"))
        reject(lambda r,o,l,j:j["jobs"][0]["steps"].reverse())
        reject(lambda r,o,l,j:j["jobs"][0]["steps"].pop())
        reject(lambda r,o,l,j:j["jobs"][0].update(conclusion="failure"))
        reject(lambda r,o,l,j:j["jobs"][1].update(conclusion="success"))
        reject(lambda r,o,l,j:j["jobs"][2].update(conclusion="success"))
        reject(lambda r,o,l,j:j.update(total_count=1000))

    def test_seed_only_authenticates_own_origin_no_relabelling(self):
        exact={"repository":m.REPO,"workflow":m.WORKFLOW,"run_id":123,"run_attempt":1,"source_commit":"a"*40}
        a=self.entry("e"*64,mutate=lambda p:p.update(origin=exact))
        self.entry("f"*64)  # MAC valid but belongs to different run.
        self.entry("1"*64,mutate=lambda p:p.update(origin={**exact,"run_attempt":2}))
        self.entry("2"*64,mutate=lambda p:p.update(origin={**exact,"source_commit":"b"*40}))
        self.assertEqual(m.import_entries(self.source,self.ledger,expected_origin=exact),1)
        self.assertEqual((self.ledger.entries/a.name).read_bytes(),a.read_bytes())
        self.assertEqual(len(list(self.ledger.entries.iterdir())),1)

    def test_manual_export_requires_fresh_owner_and_private_marker(self):
        from pdf_audit_ledger import Ledger
        root=self.root/"manual"
        key=b"x"*32
        origin={"repository":m.REPO,"workflow":m.WORKFLOW,"run_id":123,"run_attempt":1,"source_commit":"a"*40}
        env={"GITHUB_EVENT_NAME":"workflow_dispatch","GITHUB_ACTOR":m.OWNER,"GITHUB_ACTOR_ID":str(m.OWNER_ID),
             "GITHUB_TRIGGERING_ACTOR":m.OWNER,"GITHUB_REPOSITORY_ID":str(m.REPO_ID),
             "GITHUB_REPOSITORY_OWNER":m.OWNER,"GITHUB_REPOSITORY_OWNER_ID":str(m.OWNER_ID),
             "EVIDENCE_LAB_OWNER_SEED_ORDINARY":"true","EVIDENCE_LAB_PRIVATE_REDACTION_POLICY_HMAC_KEY":"synthetic"}
        ledger=Ledger(root,key,m.ROOT)
        a=self.entry("e"*64,mutate=lambda p:p.update(origin=origin))
        payload=json.loads(a.read_bytes())["payload"]
        envelope={"payload":payload,"hmac_sha256":ledger._mac(payload)}
        (ledger.entries/a.name).write_bytes(l.canonical(envelope))
        (root/"cache-ready").write_text(origin["source_commit"]+"\n")
        with patch.object(m,"trusted_origin",return_value=origin),patch.object(m,"private_store",return_value=root),patch.object(m,"derived_key",return_value=key),patch.dict(m.os.environ,env,clear=True):
            m.verify_owner_seed_export(root)
            for name in env:
                if name=="EVIDENCE_LAB_PRIVATE_REDACTION_POLICY_HMAC_KEY":continue
                with self.subTest(name=name),patch.dict(m.os.environ,{name:"wrong"}),self.assertRaises(ValueError):
                    m.verify_owner_seed_export(root)
            with patch.object(m,"trusted_origin",return_value={**origin,"run_attempt":2}),self.assertRaises(ValueError):
                m.verify_owner_seed_export(root)
            payload["origin"]={**origin,"run_id":456}
            envelope["hmac_sha256"]=ledger._mac(payload)
            (ledger.entries/a.name).write_bytes(l.canonical(envelope))
            with self.assertRaises(ValueError):
                m.verify_owner_seed_export(root)
            (root/"cache-ready").write_text("wrong")
            with self.assertRaises(ValueError):
                m.verify_owner_seed_export(root)

    def test_restore_manual_archive_full_pipeline_and_no_manual_hits(self):
        import zipfile
        from io import BytesIO
        run,origin,listing,jobs=self.owner_fixture()
        key=b"x"*32
        exact={"repository":m.REPO,"workflow":m.WORKFLOW,"run_id":run["id"],"run_attempt":1,"source_commit":run["head_sha"]}
        from pdf_audit_ledger import Ledger
        signing=Ledger(self.root/"signing",key,m.ROOT)
        path=self.entry("e"*64,mutate=lambda p:p.update(origin=exact))
        base=json.loads(path.read_bytes())["payload"]
        def archive(wrong_origin):
            payload=dict(base)
            if wrong_origin:payload["origin"]={**exact,"run_attempt":2}
            raw=l.canonical({"payload":payload,"hmac_sha256":signing._mac(payload)})
            buf=BytesIO()
            with zipfile.ZipFile(buf,"w") as z:z.writestr(path.name,raw)
            return buf.getvalue(),raw
        def replay(label,wrong_origin=False,manual=False):
            data,raw=archive(wrong_origin)
            root=self.root/label
            listing["artifacts"][0].update(digest="sha256:"+hashlib.sha256(data).hexdigest(),size_in_bytes=len(data))
            def api(path):
                if path.endswith("/artifacts?per_page=100"):return listing
                if path.endswith("/attempts/1/jobs?per_page=100"):return jobs
                if path==f"actions/runs/{run['id']}":return run
                raise AssertionError(path)
            def process(args,**kw):
                if args[0]=="git":return type("Result",(),{"returncode":0})()
                self.assertEqual(args[0],"gh")
                kw["stdout"].write(data)
            env={"GITHUB_EVENT_NAME":"workflow_dispatch" if manual else "push","EVIDENCE_LAB_PRIVATE_REDACTION_POLICY_HMAC_KEY":"synthetic"}
            with patch.object(m,"api",side_effect=api),patch.object(m,"trusted_origin",return_value=origin), \
                patch.object(m,"private_store",return_value=root),patch.object(m,"derived_key",return_value=key), \
                patch.object(m,"available_runs",return_value=[run]),patch.object(m.subprocess,"run",side_effect=process),patch.dict(m.os.environ,env):
                m.restore(root)
            if wrong_origin or manual:self.assertEqual(list((root/"entries").iterdir()),[])
            else:self.assertEqual((root/"entries"/path.name).read_bytes(),raw)
        # Separate parent directories because retained sibling is created once.
        # The real workflow only invokes restore once per job.
        replay("good")
        import shutil
        shutil.rmtree(self.root/"incremental-pdf-facts-retained")
        replay("wrong",wrong_origin=True)
        replay("manual",manual=True)

    def test_byte_budget(self):
        self.entry("e"*64)
        with patch.object(m,"MAX_ARCHIVE",1):
            self.assertEqual(m.import_entries(self.source,self.ledger),0)

if __name__ == "__main__":
    unittest.main()
