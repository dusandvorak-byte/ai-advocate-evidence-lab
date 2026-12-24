"""Contract tests for the Publisher's read-only digest-bound launch path."""
import hashlib
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch


path = Path(__file__).resolve().parents[1] / "ops/release-pipeline/run_isolated_pdf_preflight.py"
spec = importlib.util.spec_from_file_location("preflight_runtime_test_target", path)
runtime = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = runtime
spec.loader.exec_module(runtime)


def sha(value):
    return hashlib.sha256(value).hexdigest()


class PublisherBindingTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.image = "ghcr.io/dusandvorak-byte/ai-advocate-evidence-lab/pdf-runtime@sha256:" + "1" * 64
        self.local_image = "sha256:" + "2" * 64
        self.module = self.write("inspector", b"synthetic module fixture")
        self.policy = self.write("policy", b"synthetic policy fixture")
        self.pdf = self.write("pdf", b"synthetic PDF fixture")
        self.data = {"schema": "cannainsider-private-cloud-intake-v1",
                     "status": "intake_bytes_verified", "materialized_bytes_verified": True,
                     "connector_snapshot_match": True, "document_id": "SYNTHETIC",
                     "declared_page_count": 1,
                     "candidate": {"sha256": sha(self.pdf.read_bytes()),
                                   "size_bytes": self.pdf.stat().st_size,
                                   "revision_id": "SYNTHETIC-REVISION"}}
        self.intake = self.write("intake", json.dumps(self.data).encode())
        self.value = {"schema": "cannainsider-publisher-runtime-binding-v1",
                      "backend": runtime.PUBLISHER_BACKEND, "image": self.image,
                      "module_sha256": sha(self.module.read_bytes()),
                      "policy_sha256": sha(self.policy.read_bytes())}
        self.record = self.write("binding", json.dumps(self.value).encode())
        self.binding = self.load(self.record)
        self.args = (self.image, self.module, self.pdf, self.intake, self.policy,
                     self.value["module_sha256"], self.data["candidate"]["sha256"],
                     self.value["policy_sha256"], 10)
        self.receipt = {"schema": "cannainsider-cloud-simple-pdf-preflight-v1",
                        "status": "development_preflight_completed",
                        "candidate_sha256": self.data["candidate"]["sha256"],
                        "candidate_size_bytes": self.pdf.stat().st_size,
                        "policy_sha256": self.value["policy_sha256"],
                        "publication_authorized": False, "published": False,
                        "contextual_review_required": True, "policy_authenticated": False,
                        "development_candidate": True,
                        "checks": ["qpdf_pypdf_text_and_structure_bound"],
                        "document_id": self.data["document_id"],
                        "source_revision_id": self.data["candidate"]["revision_id"]}

    def write(self, name, data):
        p = self.root / name
        p.write_bytes(data)
        return p

    def load(self, path):
        return runtime.read_publisher_binding(path, sha(path.read_bytes()))

    def checked(self, command, timeout=12):
        if command[0] == "info":
            return b"linux 2 true true true true"
        if command[:2] == ["image", "inspect"]:
            return json.dumps([{"Id": self.local_image, "RepoDigests": [self.image]}]).encode()
        if command[:2] == ["container", "create"]:
            self.assertTrue(any(" --publisher-poppler-free " in a for a in command))
            self.assertFalse(any("--development-without-poppler" in a for a in command))
            self.assertIn("--pull=never", command)
            self.assertIn("--read-only", command)
            self.assertIn("none", command)
            return b"container"
        if command[:2] == ["container", "inspect"]:
            if "--format" in command:
                return b'{"Status":"exited","ExitCode":0,"OOMKilled":false}'
            return b"[{}]"
        if command[:2] == ["container", "start"]:
            return json.dumps(self.receipt).encode()
        self.fail(f"unexpected synthetic Docker call: {command[0]}")

    def run_bound(self, *, candidate=None, intake_sha=None, args=None, **options):
        with patch.object(runtime, "checked", side_effect=self.checked), \
             patch.object(runtime, "attest") as attest, \
             patch.object(runtime, "remove_container") as cleanup:
            try:
                return json.loads(runtime.run_isolated(
                    *(args or self.args), publisher_binding=candidate or self.binding,
                    expected_intake_sha256=intake_sha or sha(self.intake.read_bytes()), **options))
            finally:
                self.assertEqual(attest.call_count, cleanup.call_count)

    def test_exact_publisher_launch_preserves_no_authorization_flags(self):
        result = self.run_bound()
        self.assertIs(result["publication_authorized"], False)
        self.assertIs(result["policy_authenticated"], False)
        self.assertIs(result["publisher_runtime_binding"]["production_ready"], False)
        self.assertEqual(result["publisher_runtime_binding"]["image"], self.image)
        self.assertEqual(result["publisher_runtime_binding"]["intake_sha256"], sha(self.intake.read_bytes()))

    def test_tampered_binding_hash(self):
        with self.assertRaisesRegex(RuntimeError, "binding byte hash"):
            runtime.read_publisher_binding(self.record, "3" * 64)

    def test_mutable_tag_or_foreign_registry_rejected(self):
        for image in (self.image.split("@")[0] + ":latest", self.image.replace("ghcr.io", "example.org")):
            candidate = {**self.value, "image": image}
            with self.subTest(image=image), self.assertRaisesRegex(RuntimeError, "invalid Publisher runtime binding"):
                self.load(self.write("altered", json.dumps(candidate).encode()))

    def test_module_policy_or_image_pin_mismatch(self):
        for index, value in ((0, self.image[:-1] + "3"), (5, "3" * 64), (7, "3" * 64)):
            args = list(self.args)
            args[index] = value
            with self.subTest(index=index), self.assertRaisesRegex(RuntimeError, "runtime binding mismatch"):
                self.run_bound(args=args)

    def test_development_flags_rejected(self):
        with self.assertRaisesRegex(RuntimeError, "development"):
            self.run_bound(development_without_poppler=True)

    def test_intake_pin_mismatch(self):
        with self.assertRaisesRegex(RuntimeError, "intake receipt pin differs"):
            self.run_bound(intake_sha="5" * 64)

    def test_no_intake_provenance(self):
        self.data["connector_snapshot_match"] = False
        self.write("intake", json.dumps(self.data).encode())
        with self.assertRaisesRegex(RuntimeError, "missing verified private intake"):
            self.run_bound()

    def test_old_check_or_other_document_cannot_masquerade_as_bound(self):
        mutations = {"checks": ["qpdf_pypdf_text_and_structure_development"],
                     "document_id": "OTHER", "source_revision_id": "OTHER"}
        for k, v in mutations.items():
            previous = self.receipt[k]
            try:
                self.receipt[k] = v
                with self.subTest(key=k), self.assertRaisesRegex(RuntimeError, "receipt source does not match"):
                    self.run_bound()
            finally:
                self.receipt[k] = previous


import copy,json,runpy,unittest
from pathlib import Path
M=runpy.run_path(str(Path(__file__).resolve().parents[1] / 'ops/release-pipeline/verify_bound_preflight.py'))
def raw(obj):return json.dumps(obj,sort_keys=True).encode()
class BoundReceiptMarkerTests(unittest.TestCase):
 def fixture(self,kind):
  b={'schema':'cannainsider-publisher-runtime-binding-v1','backend':'qpdf-pypdf-pymupdf-poppler-free-v1','image':'example@sha256:'+'1'*64,'module_sha256':'2'*64,'policy_sha256':'3'*64}
  ids={'29':('b548fcf2b04c17b6c5fbb4d20c4e6024511c75ca0792cf89394eec47e8ee1719',142007,9),'30':('5368d92c09eadd130afa566e54ab7c0b4bffd7cc2608514eadfe818bc7ca8a35',126348,6),'20':('021babfa9d2b5b8a625ded418b646c1522e120466ba134ce851ded2fbe436368',222306,0)}
  digest,size,count=ids[kind]; i={'schema':'cannainsider-private-cloud-intake-v1','status':'intake_bytes_verified','connector_snapshot_match':True,'materialized_bytes_verified':True,'publication_authorized':False,'published':False,'document_id':'synthetic','candidate':{'sha256':digest,'size_bytes':size,'revision_id':'synthetic-rev'},'declared_page_count':2}
  nav={'raw_pdf_action_checks_completed':True,'signature_trust_review_required':True,'uri_context_review_required':False,'https_links':0,'signature_fields':1,'signed_values':1,'signature_widgets':1,'signature_objects':[{'xref':30}]}
  if kind=='20': nav.update(reviewed_legacy_uri_links=2,reviewed_horizontal_rule_overlap_pixels=110,uri_context_review_required=True); profile='signed_visible_in20_xref_candidate'
  else: nav.update(verified_classic_internal_destination=True,verified_classic_absent_xref_count=count); profile='exact_itext_visible_classic_signature_v1'
  r={'schema':'cannainsider-cloud-simple-pdf-preflight-v1','status':'development_preflight_completed','development_candidate':True,'contextual_review_required':True,'policy_authenticated':False,'document_id':i['document_id'],'candidate_sha256':digest,'candidate_size_bytes':size,'source_revision_id':i['candidate']['revision_id'],'pages':i['declared_page_count'],'policy_sha256':b['policy_sha256'],'publication_authorized':False,'published':False,'checks':['qpdf_check','pypdf_strict','pymupdf_no_repair','qpdf_pypdf_text_and_structure_bound','sealed_exact_bytes'],'publisher_runtime_binding':{'schema':'cannainsider-publisher-bound-structural-evidence-v1','binding_sha256':sha(raw(b)),'image':b['image'],'local_image_id':'4'*64,'module_sha256':b['module_sha256'],'intake_sha256':sha(raw(i)),'backend':b['backend'],'production_ready':False,'publication_authorized':False},'revision_profile':profile,'navigation':nav}
  return r,i,b
 def verify(self,r,i,b):return M['check_receipt'](raw(r),raw(i),receipt_sha256=sha(raw(r)),intake_sha256=sha(raw(i)),binding_raw=raw(b),binding_sha256=sha(raw(b)),config_sha256='4'*64)
 def test_valid_markers_never_authorize(self):
  for kind in ('29','30','20'):
   x=self.verify(*self.fixture(kind)); self.assertFalse(x['publication_authorized']); self.assertFalse(x['production_ready']); self.assertTrue(x['signature_trust_review_required']);self.assertEqual(x['uri_context_review_required'],kind=='20')
 def test_classic_markers_fail_closed(self):
  for kind in ('29','30'):
   r,i,b=self.fixture(kind)
   for field,val in [('verified_classic_internal_destination',False),('verified_classic_absent_xref_count',0),('signature_trust_review_required',False),('signature_fields',0),('signature_widgets',0),('uri_context_review_required',True),('https_links',1),('reviewed_legacy_uri_links',2)]:
    with self.subTest(kind=kind,field=field):
     q=copy.deepcopy(r);q['navigation'][field]=val
     with self.assertRaises((ValueError,KeyError)):self.verify(q,i,b)
   for field in ('verified_classic_internal_destination','verified_classic_absent_xref_count'):
    q=copy.deepcopy(r);del q['navigation'][field]
    with self.assertRaises((ValueError,KeyError)):self.verify(q,i,b)
   q=copy.deepcopy(r);q['revision_profile']='signed_visible_xref_candidate'
   with self.assertRaises(ValueError):self.verify(q,i,b)
 def test_in20_markers_preserve_uri_and_overlap_gate(self):
  r,i,b=self.fixture('20')
  for field,val in [('reviewed_horizontal_rule_overlap_pixels',0),('reviewed_legacy_uri_links',1),('uri_context_review_required',False),('signature_trust_review_required',False),('https_links',1),('verified_classic_internal_destination',True)]:
   q=copy.deepcopy(r);q['navigation'][field]=val
   with self.assertRaises((ValueError,KeyError)):self.verify(q,i,b)


 def linearized_fixture(self,n):
  r,i,b=self.fixture('29')
  allowed={
   21:("fc73ed0c958ef3c5c296e5d22a0da406da9153ab2809264f97e4e4480c97a4ce",169236,74,24,"4a25e9f053bd46a93a5a17f9c6922b8905fe88ca7f9f62e60be1920db56e8d56",4,14),
   22:("0f76707a63f4c8db8f7dfda02d5f5cc5c33c2543b079a7cfb82faf402a2ccd0d",182992,80,25,"55b59c1d747c96fc00a784052f5512cf12d8f629802f497c1b40c8c3afde313d",6,20)}
  digest,size,count,wcount,wsha,pages,sigx=allowed[n]
  i['candidate'].update(sha256=digest,size_bytes=size);i['declared_page_count']=pages
  r.update(candidate_sha256=digest,candidate_size_bytes=size,pages=pages,revision_profile='exact_adobe_linearized_signed_hint_warning_v1',qpdf_backend='qpdf_cli_exact_linearization_warning')
  r['publisher_runtime_binding']['intake_sha256']=sha(raw(i));r['checks'].append('qpdf_exact_linearization_warning_reviewed');nav=r['navigation']
  del nav['verified_classic_internal_destination'];del nav['verified_classic_absent_xref_count']
  nav.update(exact_linearized_xref_rows=count,exact_linearized_full_signed_range=True,qpdf_final_exit_code=3,qpdf_strict_final_pass=False,
     qpdf_linearization_warning_count=wcount,qpdf_linearization_warning_sha256=wsha,
     raw_pdf_action_checks=0,raw_pdf_references=count-1,signature_objects=[{'xref':sigx,'covers_document_end':True}])
  return r,i,b

 def test_linearized_warning_markers_preserve_strict_hold_fact(self):
  for n in (21,22):
   r,i,b=self.linearized_fixture(n);result=self.verify(r,i,b)
   self.assertFalse(result['production_ready']);self.assertFalse(result['publication_authorized'])
   self.assertEqual(result['qpdf_final_exit_code'],3);self.assertIs(result['qpdf_strict_final_pass'],False)
   for f,val in [('exact_linearized_xref_rows',0),('exact_linearized_full_signed_range',False),('qpdf_final_exit_code',0),
      ('qpdf_strict_final_pass',True),('qpdf_linearization_warning_count',0),('qpdf_linearization_warning_sha256','0'*64),
      ('signature_trust_review_required',False),('https_links',1),('raw_pdf_action_checks',1),
      ('verified_classic_absent_xref_count',0),('reviewed_legacy_uri_links',1)]:
    q=copy.deepcopy(r);q['navigation'][f]=val
    with self.assertRaises((ValueError,KeyError)):self.verify(q,i,b)
   q=copy.deepcopy(r);q['revision_profile']='single_revision';q['qpdf_backend']='qpdf_cli'
   q['checks'].remove('qpdf_exact_linearization_warning_reviewed')
   for f in ('exact_linearized_xref_rows','exact_linearized_full_signed_range','qpdf_final_exit_code','qpdf_strict_final_pass','qpdf_linearization_warning_count','qpdf_linearization_warning_sha256'): del q['navigation'][f]
   with self.assertRaises((ValueError,KeyError)):self.verify(q,i,b)
   q=copy.deepcopy(r);q['candidate_sha256']='0'*64;ii=copy.deepcopy(i);ii['candidate']['sha256']='0'*64
   q['publisher_runtime_binding']['intake_sha256']=sha(raw(ii))
   with self.assertRaises((ValueError,KeyError)):self.verify(q,ii,b)

class MK69581ReceiptTests(unittest.TestCase):
 fixture=BoundReceiptMarkerTests.fixture
 verify=BoundReceiptMarkerTests.verify
 def mk_fixture(self):
  r,i,b=self.fixture("29")
  digest="63647036cc8323f5d4213a06dd887180031490604027b61c81008e2723ad2331"
  doc="doc-cz-mk-2024-09-05-mk-69581-2024-socns"
  i.update(document_id=doc,declared_page_count=3)
  i["candidate"].update(sha256=digest,size_bytes=272778)
  b.update(module_sha256="6b960e07220c298c664f64ba33cc4ae37707240b095004fcf4170b74d2622012",policy_sha256="447ef08ce5d06e54280b749a97364cfc566d7965b2003e3bec5ba0ea05027960")
  r.update(document_id=doc,candidate_sha256=digest,candidate_size_bytes=272778,pages=3,revision_profile="single_revision",qpdf_backend="qpdf_cli",policy_sha256=b["policy_sha256"])
  r["publisher_runtime_binding"].update(binding_sha256=sha(raw(b)),module_sha256=b["module_sha256"],intake_sha256=sha(raw(i)))
  r["navigation"]={"raw_pdf_action_checks_completed":True,"exact_mk69581_uri_profile":"exact_mk69581_single_revision_one_official_historical_mailto_v1","reviewed_legacy_uri_links":1,"https_links":0,"outline_entries":0,"signature_widgets":0,"signature_fields":0,"signed_values":0,"signature_objects":[],"signature_trust_review_required":False,"uri_context_review_required":True,"raw_pdf_action_checks":2,"raw_pdf_references":115}
  return r,i,b
 def test_mk69581_exact_receipt_compatible_but_not_authorized(self):
  r,i,b=self.mk_fixture(); result=self.verify(r,i,b)
  for k in ("production_ready","publication_authorized","published","signature_trust_review_required"): self.assertIs(result[k],False)
  self.assertIs(result["contextual_review_required"],True);self.assertIs(result["uri_context_review_required"],True)
 def test_mk69581_navigation_fails_closed(self):
  r,i,b=self.mk_fixture()
  for f,val in (("reviewed_legacy_uri_links",2),("https_links",1),("signature_objects",[{}]),("uri_context_review_required",False),("raw_pdf_references",114),("raw_pdf_action_checks",1),("signature_fields",1),("signed_values",1),("signature_widgets",1),("signature_trust_review_required",True),("exact_mk69581_uri_profile","other"),("reviewed_horizontal_rule_overlap_pixels",110),("verified_classic_internal_destination",True),("qpdf_final_exit_code",3)):
   with self.subTest(field=f):
    q=copy.deepcopy(r);q["navigation"][f]=val
    with self.assertRaises((ValueError,KeyError)):self.verify(q,i,b)
  q=copy.deepcopy(r);del q["navigation"]["exact_mk69581_uri_profile"];del q["navigation"]["reviewed_legacy_uri_links"]
  with self.assertRaises((ValueError,KeyError)):self.verify(q,i,b)
 def test_mk69581_exact_source_and_runtime_forgery(self):
  r,i,b=self.mk_fixture()
  for field,val in (("revision_profile","hybrid_xref_candidate"),("qpdf_backend","qpdf_cli_exact_linearization_warning"),("candidate_size_bytes",272779),("pages",2),("candidate_sha256","0"*64),("document_id","synthetic-other")):
   q=copy.deepcopy(r);ii=copy.deepcopy(i);q[field]=val
   if field in ("candidate_size_bytes","candidate_sha256"):ii["candidate"][{"candidate_size_bytes":"size_bytes","candidate_sha256":"sha256"}[field]]=val
   if field=="pages":ii["declared_page_count"]=val
   if field=="document_id":ii[field]=val
   q["publisher_runtime_binding"]["intake_sha256"]=sha(raw(ii))
   with self.subTest(field=field),self.assertRaises((ValueError,KeyError)):self.verify(q,ii,b)
  for field in ("module_sha256","policy_sha256"):
   q=copy.deepcopy(r);bb=copy.deepcopy(b);bb[field]="9"*64;q["publisher_runtime_binding"]["binding_sha256"]=sha(raw(bb))
   if field=="module_sha256":q["publisher_runtime_binding"][field]=bb[field]
   else:q[field]=bb[field]
   with self.subTest(field=field),self.assertRaises((ValueError,KeyError)):self.verify(q,i,bb)
 def test_mk69581_marker_on_other_profile_rejected(self):
  r,i,b=self.fixture("20");r["navigation"]["exact_mk69581_uri_profile"]="exact_mk69581_single_revision_one_official_historical_mailto_v1"
  with self.assertRaises((ValueError,KeyError)):self.verify(r,i,b)

class MKAnnexURIReceiptTests(unittest.TestCase):
 fixture=BoundReceiptMarkerTests.fixture
 verify=BoundReceiptMarkerTests.verify
 rows={
  '73197':('062eb8434c118d36af466cc66f6a80e30f42de248b19fda8cef19c96458c7fff',122193,3,'doc-cz-mk-2015-12-02-mk-73197-2015-oc',124),
  '34460':('185800c980cb925e811245eb8f8cf81a0ebf2502571d2d609935defae5d72fb3',124868,2,'doc-cz-mk-2013-07-23-mk-34460-2013-oc',117),
 }
 def exact_fixture(self,n):
  digest,size,pages,doc,refs=self.rows[n];r,i,b=self.fixture('29')
  module=Path(__file__).resolve().parents[1]/'ops/release-pipeline/private_pdf_preflight.py'
  policy=module.with_name('private-pdf-policy-publisher-bound.json')
  b.update(module_sha256=sha(module.read_bytes()),policy_sha256=sha(policy.read_bytes()))
  i.update(document_id=doc,declared_page_count=pages);i['candidate'].update(sha256=digest,size_bytes=size)
  r.update(document_id=doc,candidate_sha256=digest,candidate_size_bytes=size,pages=pages,revision_profile='single_revision',qpdf_backend='qpdf_cli',policy_sha256=b['policy_sha256'])
  r['publisher_runtime_binding'].update(binding_sha256=sha(raw(b)),module_sha256=b['module_sha256'],intake_sha256=sha(raw(i)))
  r['navigation']={'exact_mk_annex_uri_profile':'exact_mk73197_mk34460_single_revision_official_mailto_v1','raw_pdf_action_checks_completed':True,'reviewed_legacy_uri_links':1,'https_links':0,'outline_entries':0,'signature_widgets':0,'signature_fields':0,'signed_values':0,'signature_objects':[],'signature_trust_review_required':False,'uri_context_review_required':True,'raw_pdf_action_checks':2,'raw_pdf_references':refs}
  return r,i,b
 def test_pair_receipts_compatible_not_authorization(self):
  for n in self.rows:
   result=self.verify(*self.exact_fixture(n))
   for k in ('production_ready','publication_authorized','published','signature_trust_review_required'):self.assertIs(result[k],False)
   self.assertIs(result['uri_context_review_required'],True);self.assertIs(result['contextual_review_required'],True)
 def test_exact_pair_navigation_rejects_missing_extra_and_mixed_fields(self):
  for n in self.rows:
   r,i,b=self.exact_fixture(n)
   for field,val in (('reviewed_legacy_uri_links',2),('https_links',1),('uri_context_review_required',False),('raw_pdf_references',self.rows['34460' if n=='73197' else '73197'][-1]),('raw_pdf_action_checks',1),('signature_objects',[{}]),('signature_trust_review_required',True),('exact_mk_annex_uri_profile','other'),('exact_mk69581_uri_profile','exact_mk69581_single_revision_one_official_historical_mailto_v1'),('reviewed_horizontal_rule_overlap_pixels',110),('qpdf_final_exit_code',3),('raw_pdf_action_checks_completed',1)):
    q=copy.deepcopy(r);q['navigation'][field]=val
    with self.subTest(n=n,field=field),self.assertRaises((ValueError,KeyError)):self.verify(q,i,b)
   for field in ('exact_mk_annex_uri_profile','reviewed_legacy_uri_links','raw_pdf_references'):
    q=copy.deepcopy(r);del q['navigation'][field]
    with self.assertRaises((ValueError,KeyError)):self.verify(q,i,b)
 def test_pair_exact_cross_identity_and_binding_forgery(self):
  for n in self.rows:
   r,i,b=self.exact_fixture(n);other=self.rows['34460' if n=='73197' else '73197']
   for field,val in (('candidate_sha256','0'*64),('candidate_size_bytes',other[1]),('pages',other[2]),('document_id',other[3]),('qpdf_backend','qpdf_cli_exact_linearization_warning'),('revision_profile','hybrid_xref_candidate')):
    q=copy.deepcopy(r);ii=copy.deepcopy(i);q[field]=val
    if field in ('candidate_sha256','candidate_size_bytes'):ii['candidate'][{'candidate_sha256':'sha256','candidate_size_bytes':'size_bytes'}[field]]=val
    if field=='pages':ii['declared_page_count']=val
    if field=='document_id':ii[field]=val
    q['publisher_runtime_binding']['intake_sha256']=sha(raw(ii))
    with self.subTest(n=n,field=field),self.assertRaises((ValueError,KeyError)):self.verify(q,ii,b)
   for field in ('module_sha256','policy_sha256'):
    q=copy.deepcopy(r);bb=copy.deepcopy(b);bb[field]='9'*64;q['publisher_runtime_binding']['binding_sha256']=sha(raw(bb))
    if field=='module_sha256':q['publisher_runtime_binding'][field]=bb[field]
    else:q[field]=bb[field]
    with self.subTest(n=n,field=field),self.assertRaises((ValueError,KeyError)):self.verify(q,i,bb)
 def test_unrelated_profile_cannot_use_annex_marker(self):
  r,i,b=self.fixture('20');r['navigation']['exact_mk_annex_uri_profile']='exact_mk73197_mk34460_single_revision_official_mailto_v1'
  with self.assertRaises((ValueError,KeyError)):self.verify(r,i,b)
 def test_preceding_mk69581_profile_retains_exact_pair_binding(self):
  r,i,b=MK69581ReceiptTests().mk_fixture();self.assertFalse(self.verify(r,i,b)['publication_authorized'])
  _,_,next_b=self.exact_fixture('73197')
  r['policy_sha256']=next_b['policy_sha256'];r['publisher_runtime_binding'].update(binding_sha256=sha(raw(next_b)),module_sha256=next_b['module_sha256']);self.assertFalse(self.verify(r,i,next_b)['publication_authorized'])
  bad_b=dict(next_b,policy_sha256=b['policy_sha256']);r['policy_sha256']=bad_b['policy_sha256'];r['publisher_runtime_binding']['binding_sha256']=sha(raw(bad_b))
  with self.assertRaises((ValueError,KeyError)):self.verify(r,i,bad_b)

class MV144ExactReceiptTests(unittest.TestCase):
 fixture=BoundReceiptMarkerTests.fixture
 verify=BoundReceiptMarkerTests.verify
 def mv_fixture(self):
  r,i,b=self.fixture("29")
  digest="913bcdf7ae3cc5f6c822ac083688bda3030cbe738d915172f5b7afaebd1a44a1"
  doc="doc-cz-mv-2026-10-12-mv-127234-6-obp-2026"
  i.update(document_id=doc,declared_page_count=1)
  i["candidate"].update(sha256=digest,size_bytes=189582)
  b.update(module_sha256="8aaf3b61c08291a44b6c75e28cf6fc633e3b1324bcf194147031a271383dc937",policy_sha256="668a7d937cac7e874427761bd1bb8d00d698a037cc8b1c0a3ae70b19e171347a")
  r.update(document_id=doc,candidate_sha256=digest,candidate_size_bytes=189582,pages=1,revision_profile="exact_mv144_visible_xref_stream_signature_v1",qpdf_backend="qpdf_cli",policy_sha256=b["policy_sha256"])
  r["publisher_runtime_binding"].update(binding_sha256=sha(raw(b)),module_sha256=b["module_sha256"],intake_sha256=sha(raw(i)))
  r["navigation"]={"exact_mv144_visible_signature_profile":"exact_mv144_visible_xref_stream_signature_v1","raw_pdf_action_checks_completed":True,"raw_pdf_action_checks":2,"raw_pdf_references":177,"https_links":1,"outline_entries":0,"signature_fields":1,"signed_values":1,"signature_widgets":1,"signature_objects":[{"xref":176,"byte_range":[0,159062,188974,608],"covers_document_end":True}],"signature_trust_review_required":True,"uri_context_review_required":True}
  return r,i,b
 def test_exact_receipt_still_not_authorized(self):
  result=self.verify(*self.mv_fixture())
  for k in ("production_ready","publication_authorized","published"):self.assertIs(result[k],False)
  for k in ("contextual_review_required","signature_trust_review_required","uri_context_review_required"):self.assertIs(result[k],True)
 def test_navigation_mutations_fail(self):
  r,i,b=self.mv_fixture()
  fields={"signature_objects":[],"signature_fields":0,"signed_values":0,"signature_widgets":0,
    "signature_trust_review_required":False,"https_links":0,"uri_context_review_required":False,
    "raw_pdf_action_checks":1,"raw_pdf_references":176,"outline_entries":1,
    "exact_mv144_visible_signature_profile":"other","reviewed_legacy_uri_links":1,
    "reviewed_horizontal_rule_overlap_pixels":110,"qpdf_final_exit_code":3,
    "verified_classic_internal_destination":True}
  for k,v in fields.items():
   q=copy.deepcopy(r);q["navigation"][k]=v
   with self.subTest(k=k),self.assertRaises((ValueError,KeyError)):self.verify(q,i,b)
  for k in ("exact_mv144_visible_signature_profile","signature_trust_review_required","uri_context_review_required"):
   q=copy.deepcopy(r);del q["navigation"][k]
   with self.subTest(k=k),self.assertRaises((ValueError,KeyError)):self.verify(q,i,b)
  q=copy.deepcopy(r);q["checks"].append("qpdf_exact_linearization_warning_reviewed")
  with self.assertRaises((ValueError,KeyError)):self.verify(q,i,b)
 def test_source_and_runtime_rebinding_cannot_admit_other_document(self):
  r,i,b=self.mv_fixture()
  for k,v in (("candidate_sha256","0"*64),("candidate_size_bytes",189581),("document_id","synthetic-other"),("pages",2),("revision_profile","signed_visible_xref_candidate"),("qpdf_backend","qpdf_cli_exact_linearization_warning")):
   q=copy.deepcopy(r);ii=copy.deepcopy(i);q[k]=v
   if k in ("candidate_sha256","candidate_size_bytes"):ii["candidate"][{"candidate_sha256":"sha256","candidate_size_bytes":"size_bytes"}[k]]=v
   if k=="document_id":ii[k]=v
   if k=="pages":ii["declared_page_count"]=v
   q["publisher_runtime_binding"]["intake_sha256"]=sha(raw(ii))
   with self.subTest(k=k),self.assertRaises((ValueError,KeyError)):self.verify(q,ii,b)
  for k in ("module_sha256","policy_sha256"):
   q=copy.deepcopy(r);bb=copy.deepcopy(b);bb[k]="9"*64
   q["publisher_runtime_binding"]["binding_sha256"]=sha(raw(bb))
   if k=="module_sha256":q["publisher_runtime_binding"][k]=bb[k]
   else:q[k]=bb[k]
   with self.subTest(k=k),self.assertRaises((ValueError,KeyError)):self.verify(q,i,bb)
 def test_foreign_profile_cannot_imitate_marker(self):
  r,i,b=self.fixture("20")
  r["navigation"]["exact_mv144_visible_signature_profile"]="exact_mv144_visible_xref_stream_signature_v1"
  with self.assertRaises((ValueError,KeyError)):self.verify(r,i,b)

if __name__ == "__main__":
    unittest.main()

