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
             patch.object(m,"private_store",return_value=root),patch.object(m,"derived_key",return_value=b"synthetic-key"), \
             patch.object(m,"successful_prior",return_value=True),patch.object(m.subprocess,"run",side_effect=OSError), \
             patch.dict(m.os.environ,{"GITHUB_EVENT_NAME":"push","EVIDENCE_LAB_PRIVATE_REDACTION_POLICY_HMAC_KEY":"synthetic"}):
            m.restore(root)
        self.assertEqual(attempted,[101])

    def test_byte_budget(self):
        self.entry("e"*64)
        with patch.object(m,"MAX_ARCHIVE",1):
            self.assertEqual(m.import_entries(self.source,self.ledger),0)

if __name__ == "__main__":
    unittest.main()
