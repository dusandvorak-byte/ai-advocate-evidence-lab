"""Synthetic-only tests. No private candidate is committed."""
import sys
import unittest
from unittest.mock import patch
from pathlib import Path
from contextlib import contextmanager
import tempfile
import hashlib
import json
import importlib.util
import fitz
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import signed_original_revisions as s

def load_audit():
    path=Path(__file__).resolve().parents[1]/"scripts/audit-release-evidence-2026-11-13.py"
    spec=importlib.util.spec_from_file_location("signed_revision_test_audit",path)
    mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
    return mod

def make_pdf():
    with tempfile.TemporaryDirectory() as t:
        p=Path(t)/"test.pdf"
        with fitz.open() as d:
            d.new_page().insert_text((80,80),"Synthetic initial document")
            d.save(p)
        with fitz.open(p) as d:
            d[0].insert_text((80,120),"Synthetic added text")
            d.saveIncr()
        return p.read_bytes()

@contextmanager
def fake_sealed(raw,digest):
    assert hashlib.sha256(raw).hexdigest()==digest
    with tempfile.TemporaryDirectory() as t:
        p=Path(t)/"synthetic.pdf"
        p.write_bytes(raw)
        yield p
        assert p.read_bytes()==raw

def facts(single=False):
    return {"page_count":1,"pdf_revision_markers_bound":True,"pdf_single_revision_only":single,
        "machine_privacy_status":"NO_OBVIOUS_HIGH_RISK_PATTERN","decoded_stream_scan_ok":True,
        "qpdf_structurally_valid":True,"known_private_identifier_hits":[],
        "decoded_object_private_identifier_hits":[],"suspicious_metadata_keys":[],
        "xmp_known_private_identifier_hits":[],"xmp_suspicious":False,
        "non_whitespace_prefix_before_pdf_header":False,"non_whitespace_suffix_after_pdf_eof":False,
        "embedded_file_count":0,"inline_image_stream_count":0,"file_attachment_annotation_count":0,
        "associated_file_reference_count":0,"embedded_file_object_count":0}

class SignedRevisions(unittest.TestCase):
    def test_strict_revision_chain(self):
        raw=make_pdf()
        parts=s.revision_prefixes(raw)
        self.assertEqual(len(parts),2)
        self.assertEqual(parts[-1],raw)
        with self.assertRaises(ValueError):s.revision_prefixes(raw+b"unreviewed trailer")
        with self.assertRaises(ValueError):s.revision_prefixes(raw+b"\n%%EOF")
        with self.assertRaises(ValueError):s.revision_prefixes(parts[0])

    def test_all_revisions_required_and_no_faked_single_fact(self):
        raw=make_pdf();seen=[]
        def inspect(p,checked_revision_prefix=False):
            self.assertTrue(checked_revision_prefix)
            seen.append(p.read_bytes())
            return facts(single=len(seen)==1)
        with patch.object(s,"SHA",s.sha(raw)),patch.object(s,"SIZE",len(raw)),patch.object(s,"sealed_v2_pdf_snapshot",fake_sealed),patch.object(s,"verify_full_signature") as sig:
            result=s.scan(raw,inspect)
            sig.assert_called_once()
            self.assertEqual(seen,s.revision_prefixes(raw))
            self.assertFalse(result["pdf_single_revision_only"])
            self.assertTrue(result["pdf_signed_original_revisions_verified"])
            self.assertFalse(result["pdf_certificate_trust_verified"])

    def test_hidden_historical_failure_blocks_final(self):
        raw=make_pdf()
        for key,value in [("known_private_identifier_hits",["synthetic-match"]),("decoded_object_private_identifier_hits",["synthetic-match"]),("embedded_file_count",1),("file_attachment_annotation_count",1),("decoded_stream_scan_ok",False),("xmp_suspicious",True),("qpdf_structurally_valid",False),("machine_privacy_status","FAIL_PRIVATE_OR_METADATA_CHANNEL")]:
            with self.subTest(key=key),patch.object(s,"SHA",s.sha(raw)),patch.object(s,"SIZE",len(raw)),patch.object(s,"sealed_v2_pdf_snapshot",fake_sealed),patch.object(s,"verify_full_signature"):
                with self.assertRaises(ValueError):s.scan(raw,lambda p,**kw:facts(True)|{key:value})

    def test_pin_and_signature_failure(self):
        raw=make_pdf()
        with self.assertRaises(ValueError):s.scan(raw,lambda *a,**k:facts())
        with patch.object(s,"SHA",s.sha(raw)),patch.object(s,"SIZE",len(raw)),patch.object(s,"sealed_v2_pdf_snapshot",fake_sealed),patch.object(s,"verify_full_signature",side_effect=ValueError("not valid")):
            with self.assertRaises(ValueError):s.scan(raw,lambda *a,**k:facts())

    def test_actual_identity_and_derivative_excluded(self):
        r={"id":s.ID,"public":{"pdf":s.PATH,"sha256":s.SHA,"source_original_sha256":s.SHA,
            "verification_status":"verified_byte_identical_original","source_public_size_bytes":s.SIZE,
            "source_public_page_count":s.PAGES}}
        self.assertTrue(s.exact_candidate(r,s.SHA))
        for key,val in [("pdf","documents/foreign.pdf"),("sha256","a"*64),("source_original_sha256","b"*64),("source_public_size_bytes",1),("verification_status","published")]:
            self.assertFalse(s.exact_candidate(r|{"public":r["public"]|{key:val}},s.SHA))
        self.assertFalse(s.exact_candidate(r|{"release_excluded":True},s.SHA))
        audit=load_audit()
        f=facts()|{"pdf_signed_original_revisions_verified":True,"pdf_full_signature_math_valid":True}
        refs=[{"id":s.ID}]
        self.assertFalse(audit.signed_original_allowed(f,refs,s.PATH,s.SHA,True))
        self.assertFalse(audit.signed_original_allowed(f,refs,"documents/foreign.pdf",s.SHA,False))
        self.assertFalse(audit.signed_original_allowed(f,[],s.PATH,s.SHA,False))
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);(root/"data").mkdir()
            reg=root/"data/documents-2026.json"
            reg.write_text(json.dumps({"documents":[r]}))
            with patch.object(audit,"WEB",root),patch.object(audit,"CANONICAL_REGISTRY",reg):
                self.assertFalse(audit.signed_original_allowed(f,refs,s.PATH,s.SHA,False))
                receipt={"id":s.ID,"path":s.PATH,"old_sha256":"a"*64,"new_sha256":s.SHA,
                    "source_original_sha256":s.SHA,"size":s.SIZE,"pages":s.PAGES,"fidelity":"byte_identical",
                    "owner_approval":"https://github.com/dusandvorak-byte/ai-advocate-evidence-lab/issues/1#issuecomment-1",
                    "independent_review":"https://github.com/dusandvorak-byte/ai-advocate-evidence-lab/issues/1#issuecomment-2"}
                r["public"]["repair_history"]=[receipt]
                reg.write_text(json.dumps({"documents":[r]}))
                self.assertTrue(audit.signed_original_allowed(f,refs,s.PATH,s.SHA,False))

    def test_baseline_accepts_only_exact_exceptional_evidence(self):
        import pdf_transform_snapshot as snap
        from copy import deepcopy
        source="a"*40; policy="b"*64; identity="c"*64
        checks={k:True for k in snap.CHECKS-{"pdf_single_revision_only"}}
        checks["pdf_signed_original_revisions_verified"]=True
        def row(alias):
            return {"published_path":("web/" if alias else "")+s.PATH,
                "source_web_path":s.PATH,"compatibility_copy":alias,"registered":True,
                "registry_ids":[s.ID],"verification_statuses":["verified_byte_identical_original"],
                "sha256":s.SHA,"page_count":s.PAGES,"derivative":False,"xmp_present":False,
                "pdf_single_revision_only":False,"pdf_signed_original_revision_count":5,
                "pdf_full_signature_math_valid":True,"pdf_certificate_trust_verified":False,
                "checks":checks}
        report={"schema_version":"1.1-sliced","checkout_commit":source,"github_event_sha":source,
            "expected_pr_head_commit":source,"base_is_ancestor":True,
            "summary":{"hard_failure_count":0,"hard_failures":[],
                "human_content_privacy_review_still_required":True,"all_final_staged_pdf_count":2},
            "registry_web_stage_reconciliation":{"staged_set_exact_match":True,
                "id69_absent_from_final_release_state":True},
            "privacy_hardening":{"schema_version":"1.2","policy_sha256":policy,
                "authenticated_private_policy_identity":identity,"hard_failure_count":0,
                "hard_failures":[],"documents":[]},
            "all_final_web_pdfs":[row(False),row(True)]}
        final,_=snap.audit_index(report,source,policy,identity)
        self.assertEqual(set(final),{s.PATH,"web/"+s.PATH})
        for key,value in [("sha256","f"*64),("registry_ids",["doc-other"]),
                ("published_path","documents/foreign.pdf"),("source_web_path","documents/foreign.pdf"),
                ("pdf_single_revision_only",True),("pdf_signed_original_revision_count",4),
                ("pdf_full_signature_math_valid",False),("pdf_certificate_trust_verified",True),
                ("derivative",True),("compatibility_copy",True)]:
            bad=deepcopy(report);bad["all_final_web_pdfs"][0][key]=value
            with self.subTest(key=key),self.assertRaises(ValueError):
                snap.audit_index(bad,source,policy,identity)
        bad=deepcopy(report);bad["all_final_web_pdfs"][0]["checks"]["pdf_trailing_payload_absent"]=False
        with self.assertRaises(ValueError):snap.audit_index(bad,source,policy,identity)
        from pdf_audit_ledger import clean_projection
        self.assertIsNone(clean_projection(facts()|{"pdf_signed_original_revisions_verified":True}))

if __name__=="__main__":unittest.main()
