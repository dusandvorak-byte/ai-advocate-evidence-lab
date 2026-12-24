"""Synthetic fixture regression for review-only A10 pure contract; no real release."""
import copy
import hashlib
import json
import pathlib
import unittest
from unittest.mock import patch
import publisher_public_copy_sha_reconciliation as a

def enc(x):return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(",",":")).encode()
def fixture():
    records=[];rows=[];api=[];slalom=[];git=[];old_git={};new_git={};observations={}
    version="12345678-1234-1234-1234-123456789abc"
    for i in range(22):
        key="doc-synthetic-"+str(i);path="documents/synthetic/"+str(i)+".pdf"
        old=b"%PDF-1.7 old "+str(i).encode();new=b"%PDF-1.7 new "+str(i).encode()
        digest_old=a.sha(old);digest_new=a.sha(new)
        pub={"pdf":path,"sha256":digest_old,"verification_status":"public_copy","source_original_sha256":"a"*64,"copy_note":"keep"}
        rows.append({"id":key,"public":pub,"author":"keep","relations":[]});api.append({"id":key,"pdf":"/"+path,"sha256":digest_old,"registry_sha256":digest_old})
        git.append({"id":key,"public":{**pub,"sha256":digest_new if i<21 else digest_old}})
        if i>=21:continue
        sids=[key+"--"+j for j in ("A","B","C")] if i==0 else []
        for sid in sids:slalom.append({"id":sid,"document_id":key,"pdf":path,"pdf_sha256":digest_old,"role":"keep"})
        records.append({"id":key,"path":path,"old_sha256":digest_old,"new_sha256":digest_new,
                        "historical_frozen_commit":a.FROZEN,"audited_baseline_commit":a.BASELINE,
                        "historical_frozen_git_blob_sha1":a.git_blob(old),"audited_git_blob_sha1":a.git_blob(new),
                        "public_copy_status":"public_copy","source_original_sha256":"a"*64,
                        "affected_slalom_rows":sids,"publish":False,"status":"PROPOSED_METADATA_RECONCILIATION_OWNER_GATE_REQUIRED"})
        old_git[key]=(a.FROZEN,path,old);new_git[key]=(a.BASELINE,path,new)
        for h in a.HOSTS:observations[(h,key)]=(200,h+"/"+path,version,new)
    C={"documents":rows}; A={"documents":api,"counts":{"total":len(rows)}}; S={"rows":slalom}
    g=enc({"documents":git}); cr=enc(C);sr=enc(S); ar=enc(A)
    ledger=enc({"schema":"a10-public-copy-metadata-reconciliation-review-v1","production_authorized":False,
                "records":records,"bindings":{"current_git_registry_sha256":a.sha(g)}})
    revision="b"*40; snap=a.sha(cr+b"\0"+sr)
    context={"revision":revision,"worker_version":version,"snapshot_sha256":snap}
    release={"version":version,"runtime_revision":revision,"runtime_snapshot_sha256":snap,"scope":"d1-authoritative"}
    public={h:(version,release,cr,ar,sr) for h in a.HOSTS}; auth="c"*40; evidence=b"synthetic authenticated evidence fixture"
    receipt=enc({"schema":a.KIND,"authorization_commit":auth,"review_ledger_sha256":a.sha(ledger),
               "prior_revision":revision,"prior_worker_version":version,"prior_snapshot_sha256":snap,
               "historical_audit_run":a.HISTORICAL_AUDIT,"historical_transport_run":a.HISTORICAL_TRANSPORT,
               "historical_authorization_commit":a.OLD_AUTHORIZATION,"historical_audit_source":a.AUDIT_SOURCE,
               "historical_transport_commit":a.BASELINE,"historical_authorization_excludes_this_repair":True,
               "pairs":a.expected_pairs({r["id"]:r for r in records}), "protected_provenance_evidence_sha256":a.sha(evidence)})
    args={"receipt_raw":receipt,"authenticated_receipt_sha":a.sha(receipt),"authenticated_new_authorization":auth,
          "protected_evidence_raw":evidence,"context":context,"canonical_raw":cr,"slalom_raw":sr,"git_registry_raw":g,
          "public":public,"old_git":old_git,"new_git":new_git,"pdf_observations":observations}
    return ledger,args,records,C,A,S

class Regression(unittest.TestCase):
    def setUp(self):
        self.ledger,self.args,self.records,self.C,self.A,self.S=fixture()
        self.pin=patch.object(a,"REVIEW_SHA",a.sha(self.ledger));self.pin.start();self.addCleanup(self.pin.stop)
    def run_plan(self):return a.plan(self.ledger,**self.args)
    def bad(self,change):
        change()
        with self.assertRaises((ValueError,TypeError,KeyError)):self.run_plan()
    def test_exact_canonical_api_slalom_delta_and_no_mutation(self):
        before=copy.deepcopy(self.args); result=self.run_plan(); self.assertEqual(self.args,before)
        C,A,S=map(copy.deepcopy,(self.C,self.A,self.S))
        selected={x["id"]:x for x in self.records}
        for c,r in zip(C["documents"],A["documents"]):
            if c["id"] in selected:
                h=selected[c["id"]]["new_sha256"];c["public"]["sha256"]=r["sha256"]=r["registry_sha256"]=h
        for s in S["rows"]:s["pdf_sha256"]=selected[s["document_id"]]["new_sha256"]
        self.assertEqual(result["canonical"],C);self.assertEqual(result["public_canonical"],C)
        self.assertEqual(result["public_registry"],A);self.assertEqual(result["slalom"],S);self.assertEqual(result["public_slalom"],S)
        self.assertEqual(result["provenance_pairs"],a.expected_pairs(selected));self.assertEqual(result["pdf_write_count"],0)
        self.assertEqual(result["r2_write_count"],0);self.assertFalse(result["production_activated"])
    def test_review_ledger_tamper(self):self.bad(lambda:setattr(self,"ledger",self.ledger+b" "))
    def test_no_protected_receipt(self):self.bad(lambda:self.args.update(receipt_raw=None))
    def test_receipt_digest_wrong(self):self.bad(lambda:self.args.update(authenticated_receipt_sha="0"*64))
    def test_old_authorization_not_new(self):self.bad(lambda:self.args.update(authenticated_new_authorization=a.OLD_AUTHORIZATION))
    def test_provenance_bytes_tampered(self):self.bad(lambda:self.args.update(protected_evidence_raw=b"tampered"))
    def test_new_scope_omits_record(self):
        def change():
            r=json.loads(self.args["receipt_raw"]);r["pairs"].pop();self.args["receipt_raw"]=enc(r)
            self.args["authenticated_receipt_sha"]=a.sha(self.args["receipt_raw"])
        self.bad(change)
    def test_raw_canonical_tamper(self):self.bad(lambda:self.args.update(canonical_raw=self.args["canonical_raw"]+b" "))
    def test_wrong_predecessor(self):self.bad(lambda:self.args["context"].update(revision="d"*40))
    def test_wrong_slalom_raw(self):self.bad(lambda:self.args.update(slalom_raw=self.args["slalom_raw"]+b" "))
    def test_git_registry_not_pinned(self):self.bad(lambda:self.args.update(git_registry_raw=self.args["git_registry_raw"]+b" "))
    def test_old_git_wrong_bytes(self):
        k=next(iter(self.args["old_git"]));c,p,_=self.args["old_git"][k]
        self.bad(lambda:self.args["old_git"].update({k:(c,p,b"%PDF-1.7 wrong")}))
    def test_new_git_wrong_bytes(self):
        k=next(iter(self.args["new_git"]));c,p,_=self.args["new_git"][k]
        self.bad(lambda:self.args["new_git"].update({k:(c,p,b"%PDF-1.7 wrong")}))
    def test_no_second_host(self):self.bad(lambda:self.args["public"].pop(a.HOSTS[1]))
    def test_extra_pdf_readback(self):self.bad(lambda:self.args["pdf_observations"].update({("evil","doc-x"):None}))
    def test_missing_pdf_readback(self):self.bad(lambda:self.args["pdf_observations"].pop(next(iter(self.args["pdf_observations"]))))
    def test_wrong_actual_pdf(self):
        k=next(iter(self.args["pdf_observations"]));s,u,v,_=self.args["pdf_observations"][k]
        self.bad(lambda:self.args["pdf_observations"].update({k:(s,u,v,b"%PDF-1.7 wrong")}))
    def test_pdf_redirect(self):
        k=next(iter(self.args["pdf_observations"]));s,u,v,b=self.args["pdf_observations"][k]
        self.bad(lambda:self.args["pdf_observations"].update({k:(s,u+"/redirect",v,b)}))
    def test_pdf_bad_status(self):
        k=next(iter(self.args["pdf_observations"]));s,u,v,b=self.args["pdf_observations"][k]
        self.bad(lambda:self.args["pdf_observations"].update({k:(302,u,v,b)}))
    def test_pdf_wrong_version(self):
        k=next(iter(self.args["pdf_observations"]));s,u,v,b=self.args["pdf_observations"][k]
        self.bad(lambda:self.args["pdf_observations"].update({k:(s,u,"wrong",b)}))
    def test_mixed_host_state(self):
        v,r,c,ap,s=self.args["public"][a.HOSTS[0]]
        self.bad(lambda:self.args["public"].update({a.HOSTS[0]:(v,r,c,ap+b" ",s)}))
    def test_new_git_wrong_commit(self):
        k=next(iter(self.args["new_git"]));c,p,b=self.args["new_git"][k]
        self.bad(lambda:self.args["new_git"].update({k:("f"*40,p,b)}))

    def rebind_raw_fixture(self, c=None, slalom=None, api=None):
        # Re-seal only synthetic test inputs so content guards, not old digest
        # mismatch alone, are exercised. This is not a real protected receipt.
        C=json.loads(self.args["canonical_raw"]) if c is None else c
        S=json.loads(self.args["slalom_raw"]) if slalom is None else slalom
        A=json.loads(next(iter(self.args["public"].values()))[3]) if api is None else api
        cr,sr,ar=enc(C),enc(S),enc(A);self.args.update(canonical_raw=cr,slalom_raw=sr)
        snap=a.sha(cr+b"\0"+sr);self.args["context"]["snapshot_sha256"]=snap
        r=json.loads(self.args["receipt_raw"]);r["prior_snapshot_sha256"]=snap;self.args["receipt_raw"]=enc(r)
        self.args["authenticated_receipt_sha"]=a.sha(self.args["receipt_raw"])
        version=self.args["context"]["worker_version"];release={"version":version,"runtime_revision":self.args["context"]["revision"],"runtime_snapshot_sha256":snap,"scope":"d1-authoritative"}
        self.args["public"]={h:(version,release,cr,ar,sr) for h in a.HOSTS}
    def test_old_sha_wrong_even_when_current_snapshot_and_api_resealed(self):
        c=copy.deepcopy(self.C);api=copy.deepcopy(self.A);s=copy.deepcopy(self.S)
        h="f"*64;c["documents"][0]["public"]["sha256"]=h;api["documents"][0]["sha256"]=api["documents"][0]["registry_sha256"]=h
        for row in s["rows"]:row["pdf_sha256"]=h
        self.rebind_raw_fixture(c,s,api)
        with self.assertRaisesRegex(ValueError,"wrong old/new"):self.run_plan()
    def test_source_original_sha_wrong_even_when_resealed(self):
        c=copy.deepcopy(self.C);c["documents"][0]["public"]["source_original_sha256"]="f"*64
        self.rebind_raw_fixture(c)
        with self.assertRaisesRegex(ValueError,"wrong old/new"):self.run_plan()
    def test_unrelated_public_field_wrong_even_when_resealed(self):
        c=copy.deepcopy(self.C);c["documents"][0]["public"]["copy_note"]="tampered"
        self.rebind_raw_fixture(c)
        with self.assertRaisesRegex(ValueError,"wrong old/new"):self.run_plan()
    def test_slalom_scope_wrong_even_when_resealed(self):
        s=copy.deepcopy(self.S);s["rows"].pop()
        self.rebind_raw_fixture(slalom=s)
        with self.assertRaisesRegex(ValueError,"Slalom exact scope"):self.run_plan()
    def test_current_api_transport_sha_wrong_even_when_resealed(self):
        api=copy.deepcopy(self.A);api["documents"][0]["registry_sha256"]="f"*64
        self.rebind_raw_fixture(api=api)
        with self.assertRaisesRegex(ValueError,"prior public identity"):self.run_plan()

if __name__=="__main__":unittest.main(verbosity=2)
