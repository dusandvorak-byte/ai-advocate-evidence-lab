"""Synthetic archive-repair guards; no real records, private bytes or authority."""
from pathlib import Path
import copy
import hashlib
import json
import sys
import tempfile
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"scripts"))
import publication_repair as r
import routine_publication as routine

class RepairTests(unittest.TestCase):
    def setUp(self):
        self.payload=b"%PDF-1.4 synthetic candidate"
        self.new=hashlib.sha256(self.payload).hexdigest()
        self.old="a"*64
        self.path="documents/2026-01-01/sample.pdf"
        self.key="doc-test-repair"
        self.owner="https://github.com/dusandvorak-byte/ai-advocate-evidence-lab/issues/1#issuecomment-1"
        self.review="https://github.com/dusandvorak-byte/ai-advocate-evidence-lab/issues/1#issuecomment-2"
        self.r={"id":self.key,"path":self.path,"old_sha256":self.old,
                "new_sha256":self.new,"source_original_sha256":self.new,
                "size":len(self.payload),"pages":1,"fidelity":"byte_identical",
                "owner_approval":self.owner,"independent_review":self.review}
        self.record={"id":self.key,"issue_date":"2026-01-01","title":"unchanged title",
                    "public":{"pdf":self.path,"sha256":self.old,
                              "source_original_sha256":self.new,"source_original_page_count":1,
                              "source_original_size_bytes":len(self.payload)},
                    "justice_slalom":{"public_sha256":self.old,"archive_number":12}}
        self.other={"id":"doc-unrelated","public":{"pdf":"documents/other.pdf","sha256":"b"*64}}
        self.before={"documents":[self.record,self.other]}
        self.inventory={self.path:self.old,"documents/other.pdf":"b"*64}
        self.batchpath="project-memory/documents-2026-supplement-repair-synthetic.json"
    def batch(self, receipt=None):
        receipt=receipt or self.r
        return {"schema_version":1,"publication_lane":"archive_repair",
                "documents":[r.patch_for(self.record,receipt)],"repairs":[receipt]}
    def test_authenticated_receipt_requires_exact_statement_and_independent_author(self):
        def record(n,url,login,marker,association):
            return {"id":n,"html_url":url,
                    "issue_url":"https://api.github.com/repos/dusandvorak-byte/ai-advocate-evidence-lab/issues/1",
                    "user":{"login":login},"author_association":association,
                    "body":marker+" "+r.review_identity(self.r)}
        rows={"issues/comments/1":record(1,self.owner,"dusandvorak-byte","APPROVED_ARCHIVE_REPAIR_V1","OWNER"),
              "issues/comments/2":record(2,self.review,"reviewer","REVIEWED_ARCHIVE_REPAIR_V1","COLLABORATOR")}
        r.verify_reviews(self.r,rows.__getitem__)
        for change in ({"body":"general approval"},{"user":{"login":"dusandvorak-byte"}},
                       {"html_url":self.owner},{"author_association":"NONE"}):
            bad=copy.deepcopy(rows);bad["issues/comments/2"].update(change)
            with self.assertRaises(ValueError):r.verify_reviews(self.r,bad.__getitem__)
    def test_build_migration_cannot_hide_other_changes(self):
        before=b"prepared.scope !== 'trusted-append-only-web-v1'\nawait run('scripts/verify-approved-december-batch.mjs');"
        after=b"!['trusted-append-only-web-v1','trusted-archive-repair-web-v1'].includes(prepared.scope)\nawait run('scripts/verify-approved-december-batch.mjs');\nawait timedChild('python3', 'scripts/publication_repair.py', ['--verify-active']);"
        before+=b"\nif (!shadow && !incremental) {\nawait run('scripts/materialize-binary-sources.mjs');"
        after+=b"\nif (!shadow && !incremental) {\nawait timedChild('python3', 'scripts/publication_repair.py', ['--verify-recovery-safe']);\nawait run('scripts/materialize-binary-sources.mjs');"
        self.assertTrue(routine.is_repair_build_migration(before,after))
        self.assertFalse(routine.is_repair_build_migration(before,after+b"\nunsafe"))
        with self.assertRaises(ValueError):routine.route_delta([("M","scripts/build-site.mjs")])
        self.assertEqual(routine.route_delta([("M","scripts/build-site.mjs")],repair_build_migration=True)[0],"new")
    def test_recovery_rejects_new_deleted_or_published_repairs(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);(root/"project-memory").mkdir()
            (root/"project-memory/document-sources.json").write_text(json.dumps({"sources":[]}))
            def fake(*args):
                if args[0]=="rev-parse":return b"false"
                if args[0]=="log":return b""
                if args[0]=="fetch":return b""
                if args[0]=="show":return json.dumps({"documents":[self.other]}).encode()
                raise AssertionError(args)
            r.verify_recovery_safe(root,fake)
            for command,bad in (("rev-parse",b"true"),("log",b"deleted-repair-commit"),
                                ("show",json.dumps({"documents":[{"public":{"repair_history":[self.r]}}]}).encode()),
                                ("show",b'{"documents":[]}')):
                with self.subTest(command=command),self.assertRaises(ValueError):
                    r.verify_recovery_safe(root,lambda *a:bad if a[0]==command else fake(*a))
            (root/"project-memory/documents-2026-supplement-repair-bad.json").write_text("{}")
            with self.assertRaises(ValueError):r.verify_recovery_safe(root,fake)
    def test_exact_reconciliation_migration(self):
        before=b"  return status.includes('publication_policy_hardened')"
        after=b"  return (status.includes('verified_byte_identical_original') &&\n      doc.public.sha256 === doc.public.source_original_sha256 &&\n      /^[a-f0-9]{64}$/.test(doc.public.sha256 || ''))\n    || status.includes('publication_policy_hardened')"
        self.assertTrue(routine.is_repair_reconciliation_migration(before,after))
        self.assertFalse(routine.is_repair_reconciliation_migration(before,after+b"unsafe"))
    def test_exact_repair_and_no_mutation(self):
        b=copy.deepcopy(self.before)
        out=r.validate_batch(self.batch(),self.before,self.inventory,set())
        self.assertEqual(self.before,b)
        self.assertEqual(set(out),{self.key})
        self.assertEqual(out[self.key]["public"]["sha256"],self.new)
        self.assertEqual(out[self.key]["public"]["pdf"],self.path)
        self.assertEqual(out[self.key]["issue_date"],"2026-01-01")
        self.assertEqual(out[self.key]["title"],"unchanged title")
        self.assertEqual(out[self.key]["justice_slalom"]["archive_number"],12)
        self.assertEqual(out[self.key]["justice_slalom"]["public_sha256"],self.new)
    def test_reject_stale_identity_and_wrong_fidelity(self):
        for k,v in (("old_sha256","c"*64),("path","documents/2026-01-01/foreign.pdf"),
                    ("source_original_sha256","d"*64),("owner_approval",self.review),
                    ("pages",2),("size",99),("fidelity","targeted_redaction")):
            with self.subTest(field=k),self.assertRaises(ValueError):
                self.batch(self.r|{k:v})
    def test_reject_malicious_metadata_collision_or_protected(self):
        for mutate in (lambda b:b["documents"][0].update(issue_date="2026-02-01"),
                       lambda b:b["documents"][0]["public"].update(html="foreign.html"),
                       lambda b:b["documents"].append(b["documents"][0]),
                       lambda b:b["repairs"].append(b["repairs"][0])):
            b=self.batch();mutate(b)
            with self.assertRaises(ValueError):r.validate_batch(b,self.before,self.inventory,set())
        for inv in (self.inventory|{"documents/duplicate.pdf":self.old},
                    self.inventory|{"documents/new-already.pdf":self.new},
                    self.inventory|{self.path:"e"*64}):
            with self.assertRaises(ValueError):r.validate_batch(self.batch(),self.before,inv,set())
        for protected in ({self.key},{self.path}):
            with self.assertRaises(ValueError):r.validate_batch(self.batch(),self.before,self.inventory,protected)
    def test_reject_held_special_and_unmodelled_digest(self):
        for change in ({"release_excluded":True},{"unmodelled":self.old}):
            with self.assertRaises(ValueError):r.patch_for(self.record|change,self.r)
        old=copy.deepcopy(self.record);old["public"]["public_copy_manifest"]={}
        with self.assertRaises(ValueError):r.patch_for(old,self.r)
    def test_routes_are_independent_and_existing_receipts_immutable(self):
        delta=[("A",self.batchpath),("M","web/"+self.path),("M",routine.MANIFEST)]
        lane,plan=routine.route_delta(delta)
        self.assertEqual(lane,"repair")
        self.assertEqual(plan[:2],({self.batchpath},{"web/"+self.path}))
        self.assertEqual(routine.route_delta([]),("new",(set(),set(),set())))
        for bad in ([("M",self.batchpath)],[("D",self.batchpath)],
                    delta+[("A","web/documents/2026-01-02/new.pdf")],
                    delta+[("M",routine.TRANSLATIONS)],delta+[("D","web/documents/other.pdf")],
                    delta+[("M","project-memory/private-redaction-policy-contract.json")],
                    delta+[("A","project-memory/documents-2026-supplement-repair-second.json")]):
            with self.subTest(bad=bad),self.assertRaises(ValueError):routine.route_delta(bad)
    def test_hardening_history_not_misattributed(self):
        row={"id":self.key,"public_path":self.path,"output_sha256":self.old,"registered":True,
             "changed":True,"text_fallback":None}
        other={"id":"doc-unrelated","public_path":"documents/other.pdf","output_sha256":"b"*64,
               "registered":True,"changed":True,"text_fallback":True}
        hard={"documents":[row,other],"hard_failure_count":0,"hard_failures":[]}
        out=r.update_hardening(hard,[self.r])
        self.assertEqual(out["documents"],[other])
        self.assertEqual(hard["documents"],[row,other])
        self.assertEqual(out["changed_derivative_count"],1)
        with self.assertRaises(ValueError):r.update_hardening({"documents":[row|{"output_sha256":"c"*64}]},[self.r])
    def test_terminal_guard_rejects_reconstruction_or_metadata_regression(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            def put(rel,data):
                p=root/rel;p.parent.mkdir(parents=True,exist_ok=True)
                p.write_bytes(data if isinstance(data,bytes) else json.dumps(data).encode())
            put("project-memory/document-sources.json",{"sources":[{"path":self.batchpath,"role":"batch"}]})
            batch=self.batch()
            put(self.batchpath,batch)
            record=r.validate_batch(batch,self.before,self.inventory,set())[self.key]
            put("project-memory/documents-2026.json",{"documents":[record,self.other]})
            put("web/"+self.path,self.payload)
            self.assertEqual(r.verify_active(root),1)
            put("web/"+self.path,b"stale old public copy")
            with self.assertRaises(ValueError):r.verify_active(root)
            put("web/"+self.path,self.payload)
            record["public"]["sha256"]=self.old
            put("project-memory/documents-2026.json",{"documents":[record,self.other]})
            with self.assertRaises(ValueError):r.verify_active(root)
    def test_targeted_copy_different_from_original_is_allowed_only_with_exact_review(self):
        rr=self.r|{"new_sha256":"e"*64,"fidelity":"targeted_redaction"}
        out=r.validate_batch(self.batch(rr),self.before,self.inventory,set())
        self.assertEqual(out[self.key]["public"]["sha256"],"e"*64)
        self.assertIn("not byte-identical",out[self.key]["public"]["public_copy_note"])

if __name__=="__main__":unittest.main()

