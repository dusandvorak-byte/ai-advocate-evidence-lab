import ast
import importlib.util
import unittest
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).parent
spec=importlib.util.spec_from_file_location("a10_policy",ROOT/"a10-policy-readonly.py")
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)

class TestA10(unittest.TestCase):
    def setUp(self):
        self.f=dict(non_whitespace_prefix_before_pdf_header=False,pdf_eof_present=True,pdf_revision_markers_bound=True,
            pdf_single_revision_only=True,qpdf_structurally_valid=True,non_whitespace_suffix_after_pdf_eof=False,
            machine_privacy_status="NO_OBVIOUS_HIGH_RISK_PATTERN",inline_image_stream_count=0,known_private_identifier_hits=[],
            embedded_file_count=0,file_attachment_annotation_count=0,associated_file_reference_count=0,
            embedded_file_object_count=0,suspicious_metadata_keys=[],xmp_known_private_identifier_hits=[],
            xmp_suspicious=False,xmp_present=False,decoded_stream_scan_ok=True)
    def test_exact_good(self): self.assertTrue(all(m.checks(self.f,"other","digest").values()))
    def test_every_gate(self):
        for k,v in self.f.items():
            bad=(not v) if isinstance(v,bool) else (1 if isinstance(v,int) else (["synthetic"] if isinstance(v,list) else "FAIL_PRIVATE_OR_METADATA_CHANNEL"))
            with self.subTest(field=k):
                self.assertFalse(all(m.checks({**self.f,k:bad},"other","digest").values()))
    def test_excluded_id69(self):self.assertFalse(m.checks(self.f,"digest","digest")["excluded_id69_digest_absent"])
    def test_flag_is_not_consent(self):
        self.assertTrue(all(m.checks({**self.f,"machine_privacy_status":"FLAGGED_FOR_HUMAN_CONTENT_REVIEW"},"other","digest").values()))
    def test_missing_field_fail(self):
        del self.f["decoded_stream_scan_ok"]
        with self.assertRaises(KeyError):m.checks(self.f,"other","digest")
    def test_reject_duplicate_keys(self):
        with self.assertRaises(ValueError):m.read_json(b'{"id":"a","id":"b"}')
    def test_redirect_rejected(self):self.assertIsNone(m.NoRedirect().redirect_request(None))
    def test_hard_checks_match_legacy(self):
        legacy=ast.parse((ROOT/"audit-release-evidence-sliced.py").read_text())
        ds=[n for n in ast.walk(legacy) if isinstance(n,ast.Dict) and any(isinstance(k,ast.Constant) and k.value=="excluded_id69_digest_absent" for k in n.keys)]
        self.assertEqual(len(ds),1)
        keys={k.value for k in ds[0].keys}
        self.assertEqual(set(m.checks(self.f,"other","digest")),keys|{"derivative_xmp_removed","decoded_stream_scan_ok"})
    def test_context_disjoint_and_no_mutation(self):
        import yaml
        wf=yaml.safe_load((ROOT.parent/".github/workflows/trusted-pdf-shard-diagnostic.yml").read_text())
        a=wf["jobs"]["a10-policy-readonly"];self.assertIn("!inputs.recovery",a["if"]);self.assertIn("!inputs.retained_editorial",a["if"])
        self.assertIn("inputs.a10_policy_readonly",wf["jobs"]["audit"]["if"])
        self.assertIn("!inputs.a10_policy_readonly",wf["jobs"]["retained-editorial"]["if"])
        self.assertEqual(a["permissions"],{"contents":"read","actions":"read","packages":"read"});self.assertNotIn("environment",a)
        self.assertNotIn("V2_",str(a));self.assertNotIn("CLOUDFLARE",str(a))
        self.assertNotIn("trusted-public-tree-",str(a))
        sh=(ROOT.parent/"ops/pdf-runtime/run-offline-fragment.sh").read_text()
        self.assertIn('--network none --read-only --cap-drop ALL',sh);self.assertIn('"$input:$input:ro"',sh)
if __name__=="__main__":unittest.main()
