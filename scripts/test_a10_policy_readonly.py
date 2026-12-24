import ast
import copy
import json
from types import SimpleNamespace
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
    def response(self, *, status=200, url="https://cannainsider.eu/api/release", version="v-test", body=b"{}"):
        class Reply:
            def __init__(self):
                self.status=status;self.url=url;self.headers={"X-CannaInsider-Version":version}
            def __enter__(self):return self
            def __exit__(self,*args):return None
            def read(self,count):return body
        return Reply()
    def test_public_uses_established_readback_identity_and_exact_version(self):
        class Opener:
            def open(inner,request,timeout):
                self.assertEqual(request.full_url,"https://cannainsider.eu/api/release")
                self.assertEqual(request.get_method(),"GET")
                self.assertEqual(timeout,30)
                self.assertEqual({k.lower():v for k,v in request.header_items()},
                    {"cache-control":"no-cache","user-agent":"CannaInsider-public-sync-readback/1.0","accept-encoding":"identity"})
                return self.response()
        with patch.object(m,"build_opener",return_value=Opener()) as build:
            self.assertEqual(m.public("https://cannainsider.eu","/api/release","v-test"),b"{}")
            self.assertIsInstance(build.call_args.args[0],m.NoRedirect)
    def test_public_wrong_status_redirect_version_or_length_fail(self):
        for kwargs in ({"status":302},{"url":"https://other.invalid/api/release"},{"version":"bad"},
                       {"body":b""},{"body":b"x"*9}):
            class Opener:
                def open(inner,*args,**kw): return self.response(**kwargs)
            with self.subTest(kwargs=list(kwargs)),patch.object(m,"MAX",8),patch.object(m,"build_opener",return_value=Opener()):
                with self.assertRaises(ValueError):m.public("https://cannainsider.eu","/api/release","v-test")
    def test_out_of_scope_public_get_never_opens(self):
        for host,path in (("https://other.invalid","/api/release"),("https://cannainsider.eu","/admin"),("https://cannainsider.eu","/documents/../x.pdf"),("https://www.cannainsider.eu","/documents/x.pdf?private=y")):
            with self.subTest(host=host,path=path),patch.object(m,"build_opener") as build:
                with self.assertRaises(ValueError):m.public(host,path,"v-test")
                build.assert_not_called()
    def test_diagnostics_fixed_stage_and_no_exception_text(self):
        from urllib.error import HTTPError,URLError
        with patch.object(m,"_STAGE","LIVE_ANCHOR_BEFORE"):
            e=HTTPError("https://private.invalid",403,"private-secret",None,None)
            self.assertEqual(m.safe_failure(e),{"stage":"LIVE_ANCHOR_BEFORE","category":"http","http_status":403})
            self.assertEqual(m.safe_failure(ValueError("private-secret")),{"stage":"LIVE_ANCHOR_BEFORE","category":"validation"})
            self.assertEqual(m.safe_failure(URLError("private-secret")),{"stage":"LIVE_ANCHOR_BEFORE","category":"transport"})
        with self.assertRaises(ValueError):m.mark("private-secret")
    def proof_fixture(self):
        scope={}
        for i in range(21):
            key="doc-"+str(i);scope[key]={"id":key,"path":"documents/"+str(i)+".pdf",
                "old_sha256":"a"*64,"new_sha256":"b"*64,"source_original_sha256":None,
                "public_copy_status":"generated_public_copy", "affected_slalom_rows":["r1","r2","r3"] if i==0 else []}
        pinned=SimpleNamespace(REVIEW_SHA="c"*64,PRIOR_RECEIPT_SHA="d"*64,PRIOR_VERSION="v",
            PRIOR_REV="e"*40,PRIOR_SNAPSHOT="f"*64,HOSTS=("https://cannainsider.eu","https://www.cannainsider.eu"),CURRENT_DOCUMENT_COUNT=491)
        head="1"*40;records=[]
        for r in scope.values():
            records.append({**r,"verification_status":r["public_copy_status"],
                "hosts_verified":list(pinned.HOSTS),"private_policy_provenance_re_attestation":"PENDING"})
        proof=dict(source_sha=head,run_id=123,run_attempt=1,status="a10_readonly_exact_sha_evidence_verified",
            production_authority=False,private_policy_provenance_receipt_issued=False,
            review_ledger_sha256=pinned.REVIEW_SHA,prior_receipt_sha256=pinned.PRIOR_RECEIPT_SHA,
            release=dict(version="v",runtime_revision=pinned.PRIOR_REV,runtime_snapshot_sha256=pinned.PRIOR_SNAPSHOT,scope="d1-authoritative"),
            changed_scope=dict(canonical=21,api=42,slalom=3),document_count=491,pdf_writes=0,r2_writes=0,records=records)
        return scope,pinned,head,proof
    def test_strict_same_head_protected_proof_remains_required(self):
        scope,pinned,head,proof=self.proof_fixture()
        raw=json.dumps(proof).encode()
        self.assertEqual(m.validate(raw,scope,pinned,head,123,1)["source_sha"],head)
        with self.assertRaises(ValueError):m.validate(raw,scope,pinned,"2"*40,123,1)
        with self.assertRaises(ValueError):m.validate(raw,scope,pinned,head,124,1)
        with self.assertRaises(ValueError):m.validate(raw,scope,pinned,head,123,2)
    def test_proof_scope_or_authority_tamper_remains_rejected(self):
        scope,pinned,head,original=self.proof_fixture()
        for change in (lambda p:p.update(production_authority=True),lambda p:p.update(pdf_writes=1),
                       lambda p:p["records"].pop(),lambda p:p["records"][0].update(new_sha256="0"*64),
                       lambda p:p["records"][0].update(hosts_verified=[pinned.HOSTS[0]])):
            proof=copy.deepcopy(original);change(proof)
            with self.assertRaises(ValueError):m.validate(json.dumps(proof).encode(),scope,pinned,head,123,1)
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
