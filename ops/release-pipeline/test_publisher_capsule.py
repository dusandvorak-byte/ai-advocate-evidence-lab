import json
import unittest
import publisher_capsule as p

OLD = "112255f7-8742-424b-b67d-3c76d8d887a3"
NEW = "222255f7-8742-424b-b67d-3c76d8d887a3"
OTHER = "332255f7-8742-424b-b67d-3c76d8d887a3"
PDF = b"%PDF-1.4 example"
DOC = {"id":"doc-new","pdf":"documents/new.pdf","sha256":p.digest(PDF),"size":len(PDF)}
CAP = {"schema_version":1,"source_sha":"a"*40,"prior_release_sha":"b"*40,
       "prior_worker_version":OLD,"documents":[DOC]}
def encoded(x):
    return json.dumps(x).encode()
def auth(raw):
    return encoded({"schema_version":1,"authorization_scope":p.SCOPE,"authorized":True,
                    "authorized_target_sha":CAP["source_sha"],"capsule_sha256":p.digest(raw)})
def row(d):
    return {"id":d["id"],"user_title":"CZ","title_en":"EN",
            "public":{"pdf":d["pdf"],"sha256":d["sha256"],
                      "source_public_size_bytes":d["size"],
                      "verification_status":"published","approval_receipt":"exact"}}
def reg(*rows):
    return {"documents":list(rows)}

class CapsuleTests(unittest.TestCase):
    def test_exact_authorization(self):
        raw=encoded(CAP)
        self.assertEqual(p.verify_capsule(raw,auth(raw)),CAP)
        with self.assertRaises(ValueError):
            p.verify_capsule(raw+b" ",auth(raw))
    def test_no_private_fields_or_duplicates(self):
        for c in ({**CAP,"drive_id":"private"},{**CAP,"documents":[DOC,DOC]}):
            raw=encoded(c)
            with self.assertRaises(ValueError):
                p.verify_capsule(raw,auth(raw))
    def test_web_only_capsule_is_valid_but_empty_plain_capsule_is_not(self):
        web={"source_sha":"c"*40,"audit_run":123,"artifact_sha256":"d"*64,
             "paths":["index.html","zpravy/15122026-014.html","news/15122026-014.html"]}
        cap={**CAP,"documents":[],"web_assets":web}
        raw=encoded(cap)
        a=encoded({"schema_version":1,"authorization_scope":p.SCOPE,"authorized":True,
                   "authorized_target_sha":cap["source_sha"],"capsule_sha256":p.digest(raw)})
        self.assertEqual(p.verify_capsule(raw,a),cap)
        empty={**CAP,"documents":[]}
        raw=encoded(empty)
        with self.assertRaises(ValueError):
            p.verify_capsule(raw,auth(raw))
    def test_exact_append_and_idempotence(self):
        prior=reg({"id":"doc-old"})
        target=reg(*prior["documents"],row(DOC))
        self.assertEqual(p.verify_append(CAP,prior,target),"append")
        self.assertEqual(p.verify_append(CAP,target,target),"nothing_new")
        with self.assertRaises(ValueError):
            p.verify_append(CAP,prior,prior)
        with self.assertRaises(ValueError):
            p.verify_append(CAP,prior,reg(row(DOC)))
    def test_sequential_batches_preserve_history_and_idempotence(self):
        old=row({**DOC,"id":"doc-old","pdf":"documents/old.pdf","sha256":"1"*64})
        first=row(DOC);doc2={**DOC,"id":"doc-next","pdf":"documents/next.pdf","sha256":"2"*64}
        second=row(doc2)
        prior=reg(old);after_first=reg(old,first);after_second=reg(old,first,second)
        self.assertEqual(p.verify_append(CAP,prior,after_first),"append")
        cap2={**CAP,"documents":[doc2]}
        self.assertEqual(p.verify_append(cap2,after_first,after_second),"append")
        self.assertEqual(p.verify_append(cap2,after_second,after_second),"nothing_new")
        changed=reg({**old,"title_en":"tampered"},first,second)
        with self.assertRaises(ValueError): p.verify_append(cap2,after_first,changed)

    def test_historical_pdf_change_and_removal_rejected(self):
        old=row({**DOC,"id":"doc-old","pdf":"documents/old.pdf","sha256":"1"*64})
        prior=reg(old)
        changed={**old,"public":{**old["public"],"sha256":"9"*64}}
        with self.assertRaisesRegex(ValueError,"historical registry changed"):
            p.verify_append(CAP,prior,reg(changed,row(DOC)))
        with self.assertRaisesRegex(ValueError,"historical registry changed"):
            p.verify_append(CAP,prior,reg(row(DOC)))

    def test_forged_authorization_bad_sha_and_unexpected_document_fail(self):
        raw=encoded(CAP)
        forged=json.loads(auth(raw));forged["authorized_target_sha"]="f"*40
        with self.assertRaises(ValueError): p.verify_capsule(raw,encoded(forged))
        bad={**DOC,"sha256":"0"*64};badcap={**CAP,"documents":[bad]}
        with self.assertRaises(ValueError): p.verify_pdf(bad,PDF,PDF)
        with self.assertRaises(ValueError): p.verify_append(CAP,reg({"id":"doc-old"}),reg({"id":"doc-old"},row(DOC),row({**DOC,"id":"doc-extra","pdf":"documents/extra.pdf","sha256":"3"*64})))

    def test_alias_bytes(self):
        p.verify_pdf(DOC,PDF,PDF)
        with self.assertRaises(ValueError):
            p.verify_pdf(DOC,PDF,PDF+b"bad")
    def test_cold_start(self):
        receipt={"status":"live_readback_verified","target_sha":"b"*40,"runtime_version":OLD}
        self.assertEqual(p.cold_start_anchor(CAP,OLD,OLD,receipt),OLD)
        with self.assertRaises(ValueError):
            p.cold_start_anchor(CAP,NEW,OLD,receipt)
    def test_binding_drift(self):
        a=[{"name":"PUBLIC_PDF","type":"r2_bucket"}]
        p.verify_bindings(a,[{**a[0],"bucket_name":"ignored here"}])
        with self.assertRaises(ValueError):
            p.verify_bindings(a,[{"name":"PUBLIC_PDF","type":"kv_namespace"}])
    def test_reconcile_new_version(self):
        self.assertEqual(p.reconcile_interrupted(OLD,NEW,lambda:NEW,lambda v:True,
                        lambda v:self.fail("unexpected rollback"),lambda v:False),"published")
    def test_reconcile_and_rollback(self):
        state=[NEW]; calls=[]
        def roll(v):
            calls.append(v);state[0]=v
        self.assertEqual(p.reconcile_interrupted(OLD,NEW,lambda:state[0],
                         lambda v:False,roll,lambda v:v==OLD),"deployment_failed_rolled_back")
        self.assertEqual(calls,[OLD])
    def test_no_rollback_over_foreign_version(self):
        with self.assertRaises(ValueError):
            p.reconcile_interrupted(OLD,NEW,lambda:OTHER,lambda v:False,
                                    lambda v:self.fail("foreign rollback"),lambda v:False)
    def test_old_version_requires_readback(self):
        self.assertEqual(p.reconcile_interrupted(OLD,NEW,lambda:OLD,lambda v:False,
                         lambda v:self.fail("redeployment"),lambda v:True),"previous_version_verified")
        with self.assertRaises(ValueError):
            p.reconcile_interrupted(OLD,NEW,lambda:OLD,lambda v:False,
                                    lambda v:self.fail("redeployment"),lambda v:False)

    def test_durable_attempt_exact_readback_before_write(self):
        raw=encoded(CAP)
        attempt=p.make_attempt(CAP,"c"*40,"d"*40,raw,b"manifest",b"config",NEW)
        persisted=p.attempt_bytes(attempt)
        calls=[]
        def transaction(active,deploy,readback,rollback_readback,guard,old,new):
            calls.append("transaction")
            deploy(new)
            return "worker_live_readback_verified"
        def run(read):
            return p.run_durable_activation(attempt,read,lambda:OLD,calls.append,
                                            lambda v:True,lambda v:True,lambda:None,transaction)
        with self.assertRaises(ValueError):
            run(lambda:persisted+b" ")
        self.assertEqual(calls,[])
        self.assertEqual(run(lambda:persisted),"worker_live_readback_verified")
        self.assertEqual(calls,["transaction",NEW])
    def test_durable_recovery_never_deploys_again(self):
        attempt=p.make_attempt(CAP,"c"*40,"d"*40,encoded(CAP),b"manifest",b"config",NEW)
        for version,want in ((OLD,"previous_version_verified"),(NEW,"published")):
            self.assertEqual(p.run_durable_activation(attempt,lambda:p.attempt_bytes(attempt),
                lambda:version,lambda v:self.fail("duplicate deployment"),lambda v:True,
                lambda v:True,lambda:None,lambda *a:self.fail("new transaction"),recovery=True),want)
    def test_durable_attempt_contains_no_private_fields(self):
        attempt=p.make_attempt(CAP,"c"*40,"d"*40,encoded(CAP),b"manifest",b"config",NEW)
        with self.assertRaises(ValueError):
            p.attempt_bytes({**attempt,"secret":"no"})
        with self.assertRaises(ValueError):
            p.attempt_bytes({**attempt,"new_version":OLD})

class RecipientCorrectionTests(unittest.TestCase):
    def setUp(self):
        self.cap={**CAP,"documents":[],"recipient_corrections":[{
            "id":DOC["id"],"issue_date":"2026-12-13","pdf":"/"+DOC["pdf"],"sha256":DOC["sha256"],
            "recipient":{"institution_id":"CZ-CAK","role":"primary","reference":"10.01-000800/26-0014"}
        }]}
        self.filing={**row(DOC),"document_type":"user_submission",
                     "submission_side":"outgoing_from_user_or_alliance","issue_date":"2026-12-13"}
        self.prior=reg(self.filing)
        self.target=reg({**self.filing,"justice_slalom":{"recipients":[self.cap["recipient_corrections"][0]["recipient"]]}})

    def test_exact_metadata_capsule_and_existing_append_separation(self):
        raw=encoded(self.cap)
        self.assertEqual(p.verify_capsule(raw,auth(raw)),self.cap)
        self.assertEqual(p.verify_recipient_correction(self.cap,self.prior,self.target,{"CZ-CAK"}),"recipient_metadata_only")
        with self.assertRaises(ValueError):
            p.verify_append(self.cap,self.prior,self.target)
        for bad in ({**self.cap,"documents":[DOC]}, {**self.cap,"web_assets":{}},
                    {**self.cap,"recipient_corrections":[]},
                    {**self.cap,"recipient_corrections":self.cap["recipient_corrections"]*2}):
            b=encoded(bad)
            with self.assertRaises(ValueError):
                p.verify_capsule(b,auth(b))

    def test_only_one_known_primary_and_pinned_date_path_hash(self):
        import copy
        for field,value in (("role","through"),("institution_id","CZ-MSP"),("reference","bad\nreference")):
            cap=copy.deepcopy(self.cap);cap["recipient_corrections"][0]["recipient"][field]=value
            with self.assertRaises(ValueError):
                p.verify_recipient_correction(cap,self.prior,self.target,{"CZ-CAK"})
        for field,value in (("issue_date","2026-02-31"),("pdf","/documents/../new.pdf"),("sha256","1"*64)):
            cap=copy.deepcopy(self.cap);cap["recipient_corrections"][0][field]=value
            with self.assertRaises(ValueError):
                p.verify_recipient_correction(cap,self.prior,self.target,{"CZ-CAK"})

    def test_exact_fields_only_and_no_recipient_overwrite(self):
        import copy
        for field,value in (("title_en","changed"),("institution_id","CZ-MSP"),("issue_date","2026-01-03")):
            t=copy.deepcopy(self.target);t["documents"][0][field]=value
            with self.assertRaises(ValueError):
                p.verify_recipient_correction(self.cap,self.prior,t,{"CZ-CAK"})
        bad=copy.deepcopy(self.target);bad["documents"][0]["public"]["sha256"]="c"*64
        with self.assertRaises(ValueError):
            p.verify_recipient_correction(self.cap,self.prior,bad,{"CZ-CAK"})
        with self.assertRaises(ValueError):
            p.verify_recipient_correction(self.cap,self.target,self.target,{"CZ-CAK"})
        with self.assertRaises(ValueError):
            p.verify_recipient_correction(self.cap,self.prior,{"documents":self.target["documents"],"extra":1},{"CZ-CAK"})


class DateCapsuleTests(unittest.TestCase):
    def test_append_requires_new_readback_but_preserves_historical_proof(self):
        import copy
        historic={**row({**DOC,"id":"doc-old","pdf":"documents/old.pdf","sha256":"a"*64}),
                  "publication_verified_at":"2026-12-20T12:00:00Z",
                  "publication_verified_date":"2026-12-20","publication_verification":{"pdf_sha256":"a"*64}}
        new=row(DOC)
        self.assertEqual(p.verify_append(CAP,reg(historic),reg(historic,new)),"append")
        for field in ("publication_verified_at","publication_verified_date","publication_verification"):
            for nested in (False,True):
                forged=copy.deepcopy(new)
                (forged["public"] if nested else forged)[field]="fabricated"
                with self.assertRaisesRegex(ValueError,"already-verified publication"):
                    p.verify_append(CAP,reg(historic),reg(historic,forged))
        cap={**CAP,"documents":[p.public_identity(historic)]}
        self.assertEqual(p.verify_append(cap,reg(historic),reg(historic)),"nothing_new")


    def test_exact_pinned_source_and_authorization_route(self):
        import subprocess,tempfile
        from pathlib import Path
        from unittest.mock import patch
        module=p.date_correction_module()
        hosts=["https://cannainsider.eu","https://www.cannainsider.eu"]
        stamp="2026-12-20T12:00:00Z";day="2026-12-20"
        batch={"workflow_run":1,"verified_hosts":hosts,"authenticated_successful_push":True,
            "exact_one_commit_diff":True,"exact_current_manifest_group":True,
            "receipt_zip_sha256":"a"*64,"receipt_json_sha256":"b"*64,"manifest_zip_sha256":"c"*64,
            "manifest_sha256":"d"*64,"capsule_sha256":"e"*64,"authorization_commit":"a"*40,
            "source_sha":"b"*40,"baseline_revision":"c"*40,"target_revision":"d"*40,
            "receipt_artifact_id":2,"manifest_artifact_id":3,"verified_at":stamp,
            "verified_in_prague_date":day,"document_count":1}
        record={"id":"doc-test","workflow_run":1,"basis":"successful_protected_production_append_readback_both_hosts",
                "pdf":"/documents/test.pdf","pdf_sha256":"f"*64,"issue_date":day,
                "verified_publication_at":stamp,"verified_publication_date_prague":day,
                "receipt_json_sha256":"b"*64,"target_revision":"d"*40}
        ledger=encoded({"schema":"cannainsider-publication-verification-review-v1","review_only":True,
                        "publication_authorized":False,"anchor":{"target_revision":"e"*40},
                        "verified_batches":[batch],"verified_records":[record]})
        typed=module.reviewed_corrections(ledger)
        with patch.object(p,"DATE_REVIEW_SHA256",p.digest(ledger)),tempfile.TemporaryDirectory() as d:
            root=Path(d)
            def git(*args):return subprocess.check_output(["git","-C",d,*args],stderr=subprocess.DEVNULL).decode().strip()
            def put(path,raw):
                f=root/path;f.parent.mkdir(parents=True,exist_ok=True);f.write_bytes(raw)
            def commit():
                git("add","-A");git("commit","-m","fixture");return git("rev-parse","HEAD")
            git("init");git("config","user.name","Synthetic");git("config","user.email","synthetic@example.test")
            put("README",b"fixture");base=commit()
            inventory=encoded({"schema_version":1,"date_corrections":typed,"publication_review_json":ledger.decode()})
            put(p.DATE_SOURCE_PATH,inventory);source=commit();self.assertTrue(p.approved_date_push(root,base,source))
            cap={"schema_version":1,"source_sha":source,"prior_release_sha":"f"*40,
                 "prior_worker_version":OLD,"documents":[],"date_corrections":typed}
            raw=encoded(cap);authorization=encoded({"schema_version":1,"authorization_scope":p.SCOPE,"authorized":True,
                "authorized_target_sha":source,"capsule_sha256":p.digest(raw)})
            put(".release/cannainsider-public-capsule.json",raw);put(".release/cannainsider-capsule-authorization.json",authorization)
            head=commit();self.assertTrue(p.approved_date_push(root,source,head))
            with self.assertRaises(ValueError):p.verify_capsule(raw,authorization)
            self.assertEqual(p.verify_capsule(raw,authorization,date_ledger_raw=ledger),cap)
            with self.assertRaises(ValueError):p.verify_append(cap,reg(),reg())
            put("web/documents/2026-01-01/foreign.pdf",b"forbidden");bad=commit()
            self.assertFalse(p.approved_date_push(root,source,bad))
            git("reset","--hard",source)
            put(p.DATE_SOURCE_PATH,inventory+b" ");put("README",b"unrelated");bad=commit()
            self.assertFalse(p.approved_date_push(root,source,bad))


if __name__=="__main__":
    unittest.main()
