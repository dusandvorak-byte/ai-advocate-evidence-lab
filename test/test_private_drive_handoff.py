"""Synthetic unit tests only; never use private Drive files or credentials in CI."""
import hashlib
import json
import os
from pathlib import Path
import runpy
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

ROOT=Path(__file__).resolve().parents[1]
a=runpy.run_path(str(ROOT/"scripts/private-drive-intake-adapter.py"))
class HandoffTest(unittest.TestCase):
    def setUp(self):
        pdf=b"%PDF-1.7 synthetic"
        candidate={"filename":"public.pdf","sha256":hashlib.sha256(pdf).hexdigest(),
                   "size_bytes":len(pdf),"page_count":1}
        manifest=json.dumps({"schema":"evidence-lab-document-publication-scope-proposal-v1",
                             "document_id":"doc-test","public_candidate":candidate}).encode()
        self.pdf=pdf
        self.raw={"synthetic_pdf_id":pdf,"synthetic_manifest_id":manifest}
        self.args=SimpleNamespace(folder_id="synthetic_folder_id",pdf_id="synthetic_pdf_id",
            manifest_id="synthetic_manifest_id",pdf_sha256=candidate["sha256"],
            manifest_sha256=hashlib.sha256(manifest).hexdigest())
        self.meta={i:{"id":i,"parents":[self.args.folder_id],"trashed":False,"version":"7",
            "name":name,"mimeType":mime,"size":str(len(self.raw[i])),
            "sha256Checksum":hashlib.sha256(self.raw[i]).hexdigest()}
            for i,name,mime in ((self.args.pdf_id,"public.pdf","application/pdf"),
                               (self.args.manifest_id,"manifest.json","application/json"))}
        self.api=Mock()
        self.api.metadata.side_effect=lambda i:dict(self.meta[i])
        self.api.download.side_effect=lambda i,cap:self.raw[i]
        self.inspect=Mock(return_value={"schema":"private-drive-intake-inspection-v1",
            "manifest_sha256":self.args.manifest_sha256,"candidate_sha256":self.args.pdf_sha256,
            "candidate_size_bytes":len(pdf),"intake_integrity_verified":True,
            "authenticated_policy_inspection_completed":True,
            "authenticated_private_policy_identity":{"policy":"synthetic-only"},
            "machine_inspection_clean":True,"publication_authorized":False,"published":False,
            "status":"inspection_completed"})
        self.approve=Mock(side_effect=lambda req:{**req,"publication_authorized":True,
            "visual_review_completed":True,"release_holds_cleared":True,
            "public_id":"doc-test","public_pdf_path":"documents/test.pdf"})
        self.record=Mock();self.receive=Mock()
    def handoff(self):
        # Simulate the private-runtime condition only in this isolated test.
        with patch.dict(os.environ,{"EVIDENCE_LAB_PRIVATE_RUNTIME_APPROVED":"1"},clear=True):
            return a["prepare_approved_handoff"](self.api,self.args,self.inspect,
                       self.approve,self.record,self.receive)
    def test_exact_public_boundary(self):
        result=self.handoff()
        self.assertFalse(result["published"])
        d,raw=self.receive.call_args.args
        self.assertEqual(raw,self.pdf)
        self.assertEqual(set(d),{"id","pdf","sha256","size"})
        self.assertEqual(self.record.call_args.args[0]["source_version"],"7")
        self.assertNotIn("source_file_id",d)
    def test_unapproved_or_changed_version_never_handed_off(self):
        self.approve.side_effect=lambda req:{**req,"publication_authorized":False}
        with self.assertRaises(ValueError):self.handoff()
        self.receive.assert_not_called()
        def drift(req):
            self.meta[self.args.pdf_id]["version"]="8"
            return {**req,"publication_authorized":True,"visual_review_completed":True,
                    "release_holds_cleared":True,"public_id":"doc-test","public_pdf_path":"documents/test.pdf"}
        self.approve.side_effect=drift
        with self.assertRaises(ValueError):self.handoff()
        self.receive.assert_not_called()
    def test_ci_refused_before_any_private_read(self):
        with patch.dict(os.environ,{"GITHUB_ACTIONS":"true","EVIDENCE_LAB_PRIVATE_RUNTIME_APPROVED":"1"}):
            with self.assertRaises(ValueError):
                a["prepare_approved_handoff"](self.api,self.args,self.inspect,self.approve,self.record,self.receive)
        self.api.metadata.assert_not_called()
if __name__=="__main__":unittest.main()
