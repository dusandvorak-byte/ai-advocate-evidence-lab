"""Synthetic tests: exact append scope, not private-intake or release authority."""
from pathlib import Path
import sys
import tempfile
import unittest
import copy
import subprocess
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"scripts"))
import routine_publication as r

class RoutineTests(unittest.TestCase):
    def setUp(self):
        self.s="project-memory/documents-2026-supplement-2026-12-15.json"
        self.p="web/documents/2026-12-15/approved-copy.pdf"
        self.delta=[("A",self.s),("A",self.p),("M",r.MANIFEST),("M",r.TRANSLATIONS)]
    def test_append_and_no_change(self):
        self.assertEqual(r.classify_delta(self.delta)[:2],({self.s},{self.p}))
        self.assertEqual(r.classify_delta([]),(set(),set(),set()))
    def test_no_overwrites_or_unbound_changes(self):
        for delta in [[("M",self.p)],[("D",self.p)],[("A",self.p)],[("M",r.DECEMBER)],
                      self.delta+[("M","scripts/publication_redaction.py")],
                      self.delta+[("A","web/unapproved.pdf")]]:
            with self.subTest(delta=delta),self.assertRaises(ValueError):
                r.classify_delta(delta)
    def test_reviewed_audit_only_updates_preserve_append_scope(self):
        delta=[("M",".release/evidence-lab-publication-authorization.json"),
               ("M",".github/workflows/pdf-audit-ledger-shadow.yml"),
               ("M","scripts/pdf_audit_engine_fingerprint.py"),
               ("M","scripts/pdf_audit_incremental.py"),
               ("A","scripts/pdf_final_audit_identity.py"),
               ("A","test/pdf-final-audit-identity.test.py"),
               ("M","scripts/audit-release-evidence-2026-11-13.py"),
               ("M","test/publication_redaction.test.py"),
               ("M","scripts/routine_publication.py"),
               ("M","ops/whole-tree-reuse/test_routine_publication.py")]
        self.assertEqual(r.classify_delta(delta)[:2],(set(),set()))
        self.assertEqual(r.classify_delta(delta+self.delta)[:2],({self.s},{self.p}))
        for invalid in [("M","scripts/publication_redaction.py"),
                        ("M","project-memory/private-redaction-policy-contract.json"),
                        ("M","scripts/other.py"),("A","scripts/unreviewed.py"),
                        ("D","scripts/pdf_audit_incremental.py"),("M",self.p)]:
            with self.subTest(invalid=invalid),self.assertRaises(ValueError):
                r.classify_delta(delta+[invalid])

    def test_exact_reviewed_presentation_only(self):
        delta=list(r.PRESENTATION_DELTA)
        with self.assertRaises(ValueError):
            r.classify_delta(delta)
        def blobs(*args):
            _,commit,_,path=args
            before,after=next(v for k,v in r.PRESENTATION_DELTA.items() if k[1]==path)
            digest=before if commit=="base" else after
            return f"100644 blob {digest}\t{path}\n".encode() if digest else b""
        with patch.object(r,"git",side_effect=blobs):
            self.assertTrue(r.is_reviewed_presentation("base","head",delta))
            self.assertFalse(r.is_reviewed_presentation("base","head",delta[:-1]))
        with patch.object(r,"git",return_value=b"unexpected"):
            self.assertFalse(r.is_reviewed_presentation("base","head",delta))
        self.assertEqual(r.classify_delta(delta,reviewed_presentation=True)[:2],(set(),set()))
        for invalid in [("M",self.p),("M","scripts/unreviewed.mjs"),("M","scripts/publication_redaction.py")]:
            with self.assertRaises(ValueError):
                r.classify_delta(delta+[invalid],reviewed_presentation=True)

    def test_exact_experimental_workflow_cleanup_only(self):
        before=b"prefix\n"+r.EXPERIMENTAL_BASELINE_BLOCK+b"suffix\n"
        after=b"prefix\nsuffix\n"
        self.assertTrue(r.is_experimental_cleanup(before,after))
        for bad in (b"prefix\n",after+b"extra",before,b"prefix\nchanged\n"+after):
            self.assertFalse(r.is_experimental_cleanup(before,bad))
        self.assertFalse(r.is_experimental_cleanup(before+r.EXPERIMENTAL_BASELINE_BLOCK,after))
        delta=[("M",r.TRUSTED_WORKFLOW)]
        with self.assertRaises(ValueError):
            r.classify_delta(delta)
        self.assertEqual(r.classify_delta(delta,experimental_cleanup=True)[:2],(set(),set()))
        self.assertEqual(r.classify_delta(delta+self.delta,experimental_cleanup=True)[:2],({self.s},{self.p}))

    def test_manifest_and_translation_append(self):
        old={"status":"binding","sources":[{"path":r.REGISTRY,"role":"base"}]}
        new={"status":"binding","sources":old["sources"]+[{"path":self.s,"role":"batch"}]}
        self.assertEqual(r.appended_sources(old,new,{self.s}),new["sources"][1:])
        with self.assertRaises(ValueError):
            r.appended_sources(old,new,set())
        with self.assertRaises(ValueError):
            r.appended_sources(old,{"status":"binding","sources":list(reversed(new["sources"]))},{self.s})
        a={"documents":{"old":{"title":"old"}}}
        r.verify_translations(a,{"documents":a["documents"]|{"new":{"title":"new"}}},{"new"})
        with self.assertRaises(ValueError):
            r.verify_translations(a,{"documents":{"old":"changed","new":"new"}},{"new"})
    def test_historical_registry_exact(self):
        old={"documents":[{"id":"old","public":{"sha256":"a"*64}}]}
        r.verify_history(old,{"documents":old["documents"]+[{"id":"new"}]},{"new"})
        with self.assertRaises(ValueError):
            r.verify_history(old,{"documents":[{"id":"old","public":{"sha256":"b"*64}},{"id":"new"}]},{"new"})
    def test_disguised_pdf_and_changed_digest(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            (root/"a.pdf").write_bytes(b"%PDF-1.4 synthetic")
            (root/"hidden.bin").write_bytes(b"%PDF-1.4 synthetic")
            (root/"page.html").write_bytes(b"<html>")
            rows=r.pdf_inventory(root)
            self.assertEqual(set(rows),{"a.pdf","hidden.bin"})
            (root/"a.pdf").write_bytes(b"%PDF-1.4 modified")
            self.assertNotEqual(r.pdf_inventory(root),rows)
    def test_exact_candidate_metadata(self):
        doc={"id":"new","public":{"pdf":self.p[4:],"sha256":"a"*64,"source_original_sha256":"b"*64,
                                   "source_public_size_bytes":100,"source_original_page_count":1,
                                   "approval_receipt":"https://github.com/example/repo/issues/1"}}
        self.assertEqual(r.candidate_identity(doc),(self.p,"a"*64,100,1))
        doc["public"]["approval_receipt"]=""
        with self.assertRaises(ValueError):
            r.candidate_identity(doc)


    def test_migration_with_second_parent_baseline_and_later_changes(self):
        # Reproduce #403's actual topology: branch starts on older main,
        # corrected main enters via second parent, then routine commits.
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            def git(*args):
                return subprocess.check_output(["git","-C",d,*args],stderr=subprocess.STDOUT).decode().strip()
            def put(rel,value):
                p=root/rel
                p.parent.mkdir(parents=True,exist_ok=True)
                p.write_text(value)
            def commit(label):
                git("add",".")
                git("commit","-m",label)
                return git("rev-parse","HEAD")
            git("init","-b","main")
            git("config","user.email","synthetic@example.invalid")
            git("config","user.name","Synthetic test")
            put("baseline.txt","old")
            old=commit("old main")
            git("checkout","-b","routine")
            put("scripts/routine_publication.py","migration")
            preintegration=commit("initial migration")
            git("checkout","main")
            put("baseline.txt","corrected")
            corrected=commit("main correction")
            git("checkout","routine")
            git("merge","--no-ff","--no-edit","main")
            boundary=git("rev-parse","HEAD")
            with patch.object(r,"ROOT",root),patch.object(r,"MIGRATION_BASE",corrected),patch.object(r,"LEGACY_BASELINES",{old,corrected}),patch.object(r,"MIGRATION_DELTA",frozenset({("A","scripts/routine_publication.py")})):
                for source in (old,corrected):
                    self.assertEqual(r.comparison_base(source,boundary),boundary)
                    with self.assertRaises(ValueError):
                        r.comparison_base(source,preintegration)
                put("later.txt","not part of migration")
                later=commit("later source change")
                self.assertEqual(r.comparison_base(old,later),boundary)
                with self.assertRaises(ValueError):
                    r.classify_delta(r.changes_between(boundary,later))
                git("checkout","main")
                git("merge","--no-ff","--no-edit",boundary)
                main_boundary=git("rev-parse","HEAD")
                self.assertEqual(r.comparison_base(old,main_boundary),main_boundary)


    def test_receipt_migration_modifies_existing_routine(self):
        # The second migration changes an existing routine, not adds it.
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            def git(*args):
                return subprocess.check_output(["git","-C",d,*args],stderr=subprocess.STDOUT).decode().strip()
            def put(rel,value):
                p=root/rel
                p.parent.mkdir(parents=True,exist_ok=True)
                p.write_text(value)
            def commit(label):
                git("add",".")
                git("commit","-m",label)
                return git("rev-parse","HEAD")
            git("init","-b","main")
            git("config","user.email","synthetic@example.invalid")
            git("config","user.name","Synthetic test")
            for status,rel in r.MIGRATION_DELTA:
                if status=="M":
                    put(rel,"before")
            baseline=commit("existing routine")
            paths=sorted(r.MIGRATION_DELTA)
            for status,rel in paths[:-1]:
                put(rel,"restored receipt")
            partial=commit("partial receipt migration")
            status,rel=paths[-1]
            put(rel,"restored receipt")
            migrated=commit("complete receipt migration")
            with patch.object(r,"ROOT",root),patch.object(r,"MIGRATION_BASE",baseline),patch.object(r,"LEGACY_BASELINES",{baseline}):
                with self.assertRaises(ValueError):
                    r.comparison_base(baseline,partial)
                self.assertEqual(r.comparison_base(baseline,migrated),migrated)
                git("checkout","-b","bad",partial)
                put("unapproved.txt","unexpected during migration")
                commit("unsupported migration prefix")
                put(rel,"restored receipt")
                invalid=commit("complete with unsupported change")
                with self.assertRaises(ValueError):
                    r.comparison_base(baseline,invalid)
                git("checkout","main")
                put("unapproved.txt","later")
                later=commit("unexpected later change")
                self.assertEqual(r.comparison_base(baseline,later),migrated)
                with self.assertRaises(ValueError):
                    r.classify_delta(r.changes_between(migrated,later))

    def test_explicit_repair_lane_and_guard(self):
        receipt=".release/pending/archive-repair-2026-12-14-1.json"
        pdf="web/documents/report-04082026-010/90-os-prostejov.pdf"
        for status in ("A","M"):
            plan=r.classify_delta([("A",receipt),(status,pdf)])
            self.assertEqual(plan,(set(),set(),{receipt,pdf}))
        for invalid in [[("M",pdf)],[("A",receipt)],[("A",receipt),("D",pdf)],
                        [("M",receipt),("M",pdf)],[("A",receipt),("M",pdf)]+self.delta,
                        [("A",receipt),("M","web/documents/../secret.pdf")],
                        [("A",receipt),("M",pdf),("A",".release/pending/archive-repair-other.json")]]:
            with self.subTest(invalid=invalid),self.assertRaises(ValueError):
                r.classify_delta(invalid)
        before=b"prefix\nconst shadowBefore = shadow ? rest"
        after=before.replace(b"const shadowBefore",r.REPAIR_RECOVERY_GUARD+b"const shadowBefore")
        self.assertTrue(r.is_repair_recovery_guard(before,after))
        self.assertFalse(r.is_repair_recovery_guard(before,after+b"extra"))
        with self.assertRaises(ValueError):
            r.classify_delta([("M",r.BUILD_SITE)])
        self.assertEqual(r.classify_delta([("M",r.BUILD_SITE)],repair_recovery_guard=True)[2],{r.BUILD_SITE})

    def repair_fixture(self):
        data=b"%PDF-1.4 synthetic reviewed original"
        rel="documents/report-04082026-010/90-os-prostejov.pdf"
        prior="a"*64; digest=r.sha(data)
        before={"documents":[{"id":"historical","user_title":"Unchanged title","issue_date":"2026-09-14",
            "case_ids":["15 Nt 3104/2026"],"public":{"pdf":rel,"sha256":prior,
            "source_original_sha256":digest,"source_original_page_count":1,
            "public_copy_note":"old copy"},"justice_slalom":{"public_sha256":prior,"archive_number":17}},
            {"id":"other","public":{"pdf":"documents/other.pdf","sha256":"b"*64}}],
            "canonical_sources":[r.REGISTRY]}
        hist={rel:prior,"documents/other.pdf":"b"*64}
        receipt={"schema":"archive-repair-v1","rows":[{"id":"historical","path":rel,"prior_sha256":prior,
            "sha256":digest,"source_original_sha256":digest,"size":len(data),"pages":1,
            "fidelity":"original","approval_receipt":"https://github.com/dusandvorak-byte/ai-advocate-evidence-lab/issues/293#issuecomment-123"}]}
        return before,hist,receipt,{"web/"+rel},data

    def test_repair_exact_identity_and_no_other_mutations(self):
        before,hist,receipt,paths,data=self.repair_fixture()
        original=copy.deepcopy(before)
        inspected=[]
        repairs,payloads=r.exact_repair_rows(before,hist,receipt,paths,lambda p:data,
              lambda b,d,n:inspected.append((b,d,n)))
        self.assertEqual(inspected,[(data,r.sha(data),1)])
        self.assertEqual(before,original)
        manifest={"status":"binding","sources":[{"path":r.REGISTRY,"role":"base"}]}
        merged=r.merge_registry(before,[],manifest,repairs)
        self.assertEqual(len(merged["documents"]),2)
        self.assertEqual(merged["documents"][1],before["documents"][1])
        new=merged["documents"][0]
        self.assertEqual(new["public"]["pdf"],before["documents"][0]["public"]["pdf"])
        self.assertEqual(new["public"]["sha256"],r.sha(data))
        self.assertEqual(new["public"]["approved_prior_public_sha256"],"a"*64)
        self.assertEqual(new["issue_date"],"2026-09-14")
        self.assertEqual(new["user_title"],"Unchanged title")
        self.assertEqual(new["justice_slalom"],{"archive_number":17,"public_sha256":r.sha(data)})
        self.assertEqual(list(payloads.values()),[data])
        r.verify_history(before,merged,set(),repairs)
        merged["documents"][1]["user_title"]="unexpected"
        with self.assertRaises(ValueError):r.verify_history(before,merged,set(),repairs)

    def test_repair_rejects_stale_unbound_unsafe_and_unapproved_inputs(self):
        before,hist,receipt,paths,data=self.repair_fixture()
        def execute(b=before,h=hist,q=receipt,p=paths,blob=data,inspect=lambda *a:None):
            return r.exact_repair_rows(b,h,q,p,lambda _:blob,inspect)
        for field,value in [("prior_sha256","c"*64),("sha256","c"*64),("id","new"),
                            ("path","documents/other.pdf"),("approval_receipt",""),("size",1),
                            ("source_original_sha256","c"*64),("fidelity","necessary_redacted_copy"),
                            ("pages",2)]:
            q=copy.deepcopy(receipt);q["rows"][0][field]=value
            with self.subTest(field=field),self.assertRaises(ValueError):execute(q=q)
        with self.assertRaises(ValueError):execute(p=paths|{"web/documents/unbound.pdf"})
        with self.assertRaises(ValueError):execute(blob=data+b"altered")
        with self.assertRaises(ValueError):execute(h=hist|{"documents/alias.pdf":"a"*64})
        b=copy.deepcopy(before);b["documents"][0]["release_excluded"]=True
        with self.assertRaises(ValueError):execute(b=b)
        b=copy.deepcopy(before);b["documents"][0]["public"]["approval_receipt"]="prior pinned"
        with self.assertRaises(ValueError):execute(b=b)
        def reject(*a):raise ValueError("scanner rejected")
        with self.assertRaises(ValueError):execute(inspect=reject)
        q=copy.deepcopy(receipt);q["rows"].append(copy.deepcopy(q["rows"][0]))
        with self.assertRaises(ValueError):execute(q=q)

    def test_repair_hardening_replaces_only_exact_obsolete_receipt(self):
        before,hist,receipt,paths,data=self.repair_fixture()
        repairs,_=r.exact_repair_rows(before,hist,receipt,paths,lambda p:data,lambda *a:None)
        old={"id":"historical","public_path":receipt["rows"][0]["path"],"output_sha256":"a"*64,
             "changed":True,"registered":True,"text_fallback":{"used":True}}
        other={"id":"other","public_path":"documents/other.pdf","output_sha256":"b"*64,
             "changed":True,"registered":True}
        hard={"documents":[old,other]}
        result=r.repair_hardening(hard,before,repairs)
        self.assertEqual(result["documents"],[other])
        self.assertEqual(result["changed_derivative_count"],1)
        self.assertEqual(result["text_fallback_count"],0)
        with self.assertRaises(ValueError):
            r.repair_hardening({"documents":[old|{"output_sha256":"c"*64}]},before,repairs)
