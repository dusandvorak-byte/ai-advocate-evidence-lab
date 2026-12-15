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
    def test_exact_append_and_idempotence(self):
        prior=reg({"id":"doc-old"})
        target=reg(*prior["documents"],row(DOC))
        self.assertEqual(p.verify_append(CAP,prior,target),"append")
        self.assertEqual(p.verify_append(CAP,target,target),"nothing_new")
        with self.assertRaises(ValueError):
            p.verify_append(CAP,prior,prior)
        with self.assertRaises(ValueError):
            p.verify_append(CAP,prior,reg(row(DOC)))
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

if __name__=="__main__":
    unittest.main()
