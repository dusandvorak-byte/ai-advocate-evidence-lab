"""Regression of review-only entry points inside the existing Publisher.
Synthetic protected inputs exercise gate shape; never a live authorization.
"""
import copy
import importlib.util
import pathlib
import unittest
from unittest.mock import patch
import publisher_capsule as c
import publisher_public_copy_sha_reconciliation as a
from test_publisher_public_copy_sha_reconciliation import fixture, enc

def module():
    f=pathlib.Path(__file__).resolve().parents[2]/"cannainsider3"/"recipient-metadata-transaction.py"
    spec=importlib.util.spec_from_file_location("recipient_metadata_transaction",f)
    m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
t=module()

class ReviewIntegration(unittest.TestCase):
    def setUp(self):
        ledger,args,records,C,A,S=fixture();context=args["context"]
        self.pin=patch.object(a,"REVIEW_SHA",a.sha(ledger));self.pin.start();self.addCleanup(self.pin.stop)
        self.mod=patch.object(c,"public_copy_sha_reconciliation_module",return_value=a);self.mod.start();self.addCleanup(self.mod.stop)
        cap={"schema_version":1,"source_sha":"d"*40,"prior_release_sha":context["revision"],"prior_worker_version":context["worker_version"],
             "documents":[],c.PUBLIC_COPY_SHA_RECONCILIATION:{"review_ledger_sha256":a.sha(ledger),"protected_provenance_receipt_sha256":args["authenticated_receipt_sha"]}}
        auth={"schema_version":1,"authorization_scope":c.SCOPE,"authorized":True,"authorized_target_sha":cap["source_sha"],"capsule_sha256":a.sha(enc(cap))}
        self.cap=cap;self.auth=auth
        self.kw={"capsule_bytes":enc(cap),"authorization_bytes":enc(auth),"authorization_commit":args["authenticated_new_authorization"],
                 "reviewed_ledger_raw":ledger,"protected_receipt_raw":args["receipt_raw"],"protected_evidence_raw":args["protected_evidence_raw"],
                 "prior_receipt":{"status":"live_readback_verified","target_sha":context["revision"],"runtime_version":context["worker_version"],
                                  "runtime_module_sha256":"a"*64,"hosts":[{"host":h,"registry_count":len(C["documents"])} for h in a.HOSTS]},
                 "provider_active":context["worker_version"],"provider_latest":context["worker_version"],"provider_module_sha256":"a"*64,
                 "d1_row":{"revision":context["revision"],"snapshot_sha256":context["snapshot_sha256"],
                           "canonical_json":args["canonical_raw"].decode(),"slalom_json":args["slalom_raw"].decode(),"document_count":len(C["documents"])},
                 "public":args["public"],"git_registry_raw":args["git_registry_raw"],"old_git":args["old_git"],"new_git":args["new_git"],"pdf_observations":args["pdf_observations"]}
        self.C=C
    def plan(self):return t.prepare_public_copy_sha_review(c,**self.kw)
    def reauth(self):
        self.kw["capsule_bytes"]=enc(self.cap);self.auth["capsule_sha256"]=a.sha(self.kw["capsule_bytes"]);self.kw["authorization_bytes"]=enc(self.auth)
    def test_exact_review_adapter(self):
        r=self.plan();self.assertEqual(r["schema"],a.KIND);self.assertEqual(r["r2_write_count"],0);self.assertFalse(r["production_activated"])
    def test_active_capsule_parser_still_rejects_A10(self):
        with self.assertRaisesRegex(ValueError,"unexpected contract fields"):c.verify_capsule(self.kw["capsule_bytes"],self.kw["authorization_bytes"])
    def test_active_append_rejects_A10(self):
        with self.assertRaisesRegex(ValueError,"cannot enter the append lane"):c.verify_append(self.cap,self.C,self.C)
    def test_existing_metadata_mutation_entry_points_reject_A10(self):
        for call in (lambda:c.metadata_changes(self.cap),lambda:c.metadata_corrected_registry(self.cap,self.C,set()),lambda:c.verify_metadata_correction(self.cap,self.C,self.C,set())):
            with self.assertRaisesRegex(ValueError,"no production authority"):call()
    def test_exact_auth_hash(self):
        self.auth["capsule_sha256"]="f"*64;self.kw["authorization_bytes"]=enc(self.auth)
        with self.assertRaisesRegex(ValueError,"not exactly authorized"):self.plan()
    def test_no_mixed_document_append(self):
        self.cap["documents"]=[{"id":"doc-unrelated"}];self.reauth()
        with self.assertRaisesRegex(ValueError,"exclusive lane"):self.plan()
    def test_no_mixed_recipient_lane(self):
        self.cap["recipient_corrections"]=[];self.reauth()
        with self.assertRaisesRegex(ValueError,"unexpected contract fields"):self.plan()
    def test_provider_latest_guard(self):
        self.kw["provider_latest"]="bad"
        with self.assertRaisesRegex(ValueError,"prior receipt/provider"):self.plan()
    def test_prior_receipt_status_guard(self):
        self.kw["prior_receipt"]["status"]="unknown"
        with self.assertRaisesRegex(ValueError,"prior receipt/provider"):self.plan()
    def test_raw_D1_snapshot_guard(self):
        self.kw["d1_row"]["canonical_json"]+=" "
        with self.assertRaisesRegex(ValueError,"raw D1 snapshot"):self.plan()
    def test_protected_receipt_digest_guard(self):
        self.cap[c.PUBLIC_COPY_SHA_RECONCILIATION]["protected_provenance_receipt_sha256"]="f"*64;self.reauth()
        with self.assertRaisesRegex(ValueError,"missing exact protected"):self.plan()
    def test_current_prior_release_anchor(self):
        self.cap["prior_release_sha"]="f"*40;self.reauth()
        with self.assertRaisesRegex(ValueError,"A10 anchor"):self.plan()

if __name__=="__main__":unittest.main(verbosity=2)
