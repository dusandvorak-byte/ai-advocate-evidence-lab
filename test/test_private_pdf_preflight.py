"""Private structural preflight regressions using only synthetic PDFs.

Run explicitly in a provisioned Linux environment with QPDF, Poppler,
PyMuPDF and pypdf. Set CANNAINSIDER_TEST_QPDF_LIBRARY to test the native
QPDFJob backend instead of the CLI. This suite does not grant authorization.
"""
import hashlib
import importlib.util
import os
import json
from pathlib import Path
import tempfile
import unittest

import pymupdf

SOURCE = Path(__file__).resolve().parents[1] / 'ops/release-pipeline/private_pdf_preflight.py'
SPEC = importlib.util.spec_from_file_location('private_pdf_preflight', SOURCE)
PRE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(PRE)


class StructuralPreflightTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / 'candidate.pdf'
        with pymupdf.open() as doc:
            doc.new_page().insert_text((72,72), 'Synthetic test content')
            doc.save(self.path)
        self.library = os.getenv('CANNAINSIDER_TEST_QPDF_LIBRARY')

    def check(self, **overrides):
        raw = self.path.read_bytes()
        args = dict(expected_sha=hashlib.sha256(raw).hexdigest(),
                    expected_size=len(raw), declared_pages=1,
                    policy_sha=PRE.sha(PRE.POLICY.read_bytes()),
                    qpdf_library=self.library)
        args.update(overrides)
        try:
            return PRE.inspect_structure(self.path, **args)
        finally:
            self.assertEqual(raw, self.path.read_bytes())

    def test_exact_simple_pdf(self):
        receipt = self.check()
        self.assertEqual(receipt['status'], 'development_preflight_completed')
        self.assertFalse(receipt['publication_authorized'])
        self.assertFalse(receipt['policy_authenticated'])

    def test_incorrect_hash(self):
        with self.assertRaisesRegex(ValueError,'candidate bytes differ'):
            self.check(expected_sha='0'*64)

    def test_incorrect_size(self):
        with self.assertRaisesRegex(ValueError,'candidate bytes differ'):
            self.check(expected_size=1)

    def test_incorrect_policy(self):
        with self.assertRaisesRegex(ValueError,'policy identity mismatch'):
            self.check(policy_sha='0'*64)

    def test_incorrect_page_count(self):
        with self.assertRaisesRegex(ValueError,'page count or parser disagreement'):
            self.check(declared_pages=2)

    def test_invalid_intake(self):
        with self.assertRaisesRegex(ValueError,'missing verified intake'):
            PRE.inspect(self.path,{},policy_sha=PRE.sha(PRE.POLICY.read_bytes()))

    def test_qpdf_actual_rejection(self):
        self.path.write_bytes(b'Not a PDF')
        with self.assertRaisesRegex(ValueError,'external parser rejected or warned'):
            PRE.qpdf_check(str(self.path), library=self.library)

    def test_native_missing_library(self):
        with self.assertRaisesRegex(ValueError,'explicit absolute runtime path'):
            PRE.qpdf_check(str(self.path),library=self.path.parent/'missing.so')

    def test_embedded_file(self):
        out=self.path.with_name('temp.pdf')
        with pymupdf.open(self.path) as doc:
            doc.embfile_add('example.txt', b'not public')
            doc.save(out)
        out.replace(self.path)
        with self.assertRaises(ValueError):
            self.check()

    def test_disallowed_http_uri(self):
        out=self.path.with_name('temp.pdf')
        with pymupdf.open(self.path) as doc:
            doc[0].insert_link({'kind':pymupdf.LINK_URI,'from':pymupdf.Rect(10,10,30,30),'uri':'http://example.test'})
            doc.save(out)
        out.replace(self.path)
        with self.assertRaisesRegex(ValueError,'unsupported .*URI destination'):
            self.check()

    def test_https_requires_context(self):
        out=self.path.with_name('temp.pdf')
        with pymupdf.open(self.path) as doc:
            doc[0].insert_link({'kind':pymupdf.LINK_URI,'from':pymupdf.Rect(10,10,30,30),'uri':'https://example.test'})
            doc.save(out)
        out.replace(self.path)
        self.assertTrue(self.check()['navigation']['uri_context_review_required'])

    def test_trailing_content(self):
        with self.path.open('ab') as stream:
            stream.write(b'not an EOF envelope')
        with self.assertRaisesRegex(ValueError,'invalid final EOF'):
            self.check()



import re,zlib
def base_pdf():
 b=bytearray(b'%PDF-1.7\n');objs={1:b'<< /Producer (Synthetic) >>',2:b'<< /Type /Catalog /Pages 3 0 R >>',3:b'<< /Type /Pages /Kids [4 0 R] /Count 1 >>',4:b'<< /Type /Page /Parent 3 0 R /MediaBox [0 0 612 792] /Resources << >> /Contents 5 0 R >>',5:b'<< /Length 0 >>\nstream\n\nendstream'};offsets={}
 for n,o in objs.items():offsets[n]=len(b);b.extend(f'{n} 0 obj\n'.encode()+o+b'\nendobj\n')
 off=len(b);b.extend(b'xref\n0 6\n0000000000 65535 f \n');
 for n in range(1,6):b.extend(f'{offsets[n]:010} 00000 n \n'.encode())
 b.extend(f'trailer\n<< /Size 6 /Root 2 0 R /Info 1 0 R /ID [<0123456789ABCDEF><0123456789ABCDEF>] >>\nstartxref\n{off}\n%%EOF\n'.encode());return bytes(b),off

def fixture(*,visible=False,nonempty_ap=False,wrong_prev=False,bad_range=False,extra_key=False,change_page=False,extra_entry=False,wrong_filter=False,bad_offset=False,hidden_object=False):
 prior,prev=base_pdf();b=bytearray(prior);br=b'[0000000000 1111111111 2222222222 3333333333]';objs={2:b'<< /Type /Catalog /Pages 3 0 R /AcroForm << /Fields [6 0 R] /SigFlags 3 >> /Extensions << /ADBE << /BaseVersion /1.7 /ExtensionLevel 8 >> >> >>',4:b'<< /Type /Page /Parent 3 0 R /MediaBox [0 0 '+(b'600 792' if change_page else b'612 792')+b'] /Resources << >> /Contents 5 0 R /Annots [6 0 R] >>',6:b'<< /Type /Annot /Subtype /Widget /FT /Sig /T (S) /V 7 0 R /Rect '+(b'[0 0 1 1]' if visible else b'[0 0 0 0]')+b' /P 4 0 R /F 132 /AP 8 0 R >>',7:b'<< /Type /Sig /Filter /Adobe.PPKLite /SubFilter /ETSI.CAdES.detached /M (D:20260101000000Z) /ByteRange '+br+b' /Contents <'+b'9f'*64+b'> >>',8:b'<< /N 9 0 R '+(b'/AA << >>' if extra_key else b'')+b' >>',9:b'<< /Type /XObject /Subtype /Form /BBox [0 0 0 0] /Length '+(b'1' if nonempty_ap else b'0')+b' >>\nstream\n'+(b'q' if nonempty_ap else b'')+b'\nendstream'};offsets={}
 for n,o in objs.items():offsets[n]=len(b);b.extend(f'{n} 0 obj\n'.encode()+o+b'\nendobj\n')
 if hidden_object:b.extend(b'18 0 obj\n<< /Type /Example >>\nendobj\n')
 offset=len(b);decoded=bytearray(b'\x00'*4)
 for n in [2,4,6,7,8,9]:decoded.extend(b'\x01'+int(offsets[n]+int(bad_offset and n==6)).to_bytes(3,'big'))
 if extra_entry:decoded.extend(b'\x01'+offset.to_bytes(3,'big'))
 packed=zlib.compress(decoded);idx='[0 1 2 1 4 1 6 '+('5' if extra_entry else '4')+']';fil='ASCIIHexDecode' if wrong_filter else 'FlateDecode';b.extend(f'10 0 obj\n<< /Type /XRef /Size 11 /W [1 3 0] /Index {idx} /Root 2 0 R /Info 1 0 R /ID [<0123456789ABCDEF><0123456789ABCDEF>] /Prev {prev+int(wrong_prev)} /Length {len(packed)} /Filter /{fil} >>\nstream\n'.encode()+packed+b'\nendstream\nendobj\n'+f'startxref\n{offset}\n%%EOF\n'.encode());a=b.index(b'/Contents <',offsets[7])+len(b'/Contents ');c=a+130;d=len(b)-c;rep=f'[0000000000 {a+int(bad_range):010} {c:010} {d:010}]'.encode();assert len(rep)==len(br);i=b.index(br);b[i:i+len(br)]=rep;return bytes(b)
class TestProfile(unittest.TestCase):
 def test_valid_structural_only(self):
  x=PRE.signed_xref_validate(fixture(),check_actions=PRE.check_raw_pdf_actions,check_navigation=PRE.check_navigation,check_signature_fields=PRE.check_signature_fields,signature_inventory=PRE.signature_inventory);self.assertEqual(x['profile'],'one_inactive_xref_stream_signature_v1');self.assertFalse(x['bound_preflight'])
 def test_rejects_malicious_or_unknown_variants(self):
  for name in ['visible','nonempty_ap','wrong_prev','bad_range','extra_key','change_page','extra_entry','wrong_filter','bad_offset','hidden_object']:
   with self.subTest(name=name):
    with self.assertRaises((ValueError,RuntimeError,__import__("pypdf").errors.PdfReadError)):PRE.signed_xref_validate(fixture(**{name:True}),check_actions=PRE.check_raw_pdf_actions,check_navigation=PRE.check_navigation,check_signature_fields=PRE.check_signature_fields,signature_inventory=PRE.signature_inventory)

 def test_exact_native_warning_only(self):
  path='/proc/123/fd/4';proof={'profile':'one_inactive_xref_stream_signature_v1','reported_object_count':11,'highest_indexed_object':9}
  err=(f"WARNING: {path}: reported number of objects (11) is not one plus the highest object number (9)\nqpdf: operation succeeded with warnings\n").encode()
  missing_self=(f"WARNING: {path}: xref entry for the xref stream itself is missing - a common error handled correctly by qpdf and most other applications\nqpdf: operation succeeded with warnings\n").encode()
  for warning in (err,missing_self):
   self.assertEqual(PRE.signed_xref_qpdf_result(3,b'ok',warning,path,proof),b'ok')
   for code,bad,pr in [
       (1,warning,proof),(2,warning,proof),(0,warning,proof),(4,warning,proof),
       (3,warning+b'WARNING: damaged PDF\n',proof),(3,b'WARNING: damaged PDF\n'+warning,proof),
       (3,warning+b'\n',proof),(3,warning.replace(path.encode(),b'/proc/123/fd/5'),proof),
       (3,warning,{}),(3,warning,{**proof,'highest_indexed_object':8}),
       (3,warning,{**proof,'reported_object_count':12}),
       (3,warning,{**proof,'profile':'unsupported'}),
   ]:
    with self.subTest(code=code,warning=bad,proof=pr):
     with self.assertRaises(ValueError):PRE.signed_xref_qpdf_result(code,b'bad',bad,path,pr)
  self.assertEqual(PRE.signed_xref_qpdf_result(0,b'ok',b'',path,proof),b'ok')
  for bad in (err.replace(b'(11)',b'(12)'),missing_self.replace(b'common error',b'other error'),missing_self.replace(b'missing',b'corrupt'),missing_self+err,b'WARNING: damaged PDF\n'):
   with self.assertRaises(ValueError):PRE.signed_xref_qpdf_result(3,b'bad',bad,path,proof)
 def test_full_bound_candidate_still_not_authorized(self):
  import shutil
  if shutil.which('qpdf') is None:self.skipTest('QPDF CLI required for bound-profile test')
  policy=SOURCE.with_name('private-pdf-policy-publisher-bound.json')
  raw=fixture()
  with tempfile.TemporaryDirectory() as d:
      path=Path(d)/'signed-synthetic.pdf';path.write_bytes(raw)
      result=PRE.inspect_structure(path,expected_sha=PRE.sha(raw),expected_size=len(raw),declared_pages=1,policy_sha=PRE.sha(policy.read_bytes()),policy_path=policy,publisher_poppler_free=True)
      self.assertEqual(result['revision_profile'],'signed_xref_stream_candidate')
      self.assertTrue(result['navigation']['signature_trust_review_required'])
      self.assertFalse(result['publication_authorized'])
      self.assertFalse(result['policy_authenticated'])
      self.assertEqual(path.read_bytes(),raw)

 def test_visible_exact_identity_rejects_synthetic_bytes(self):
  for raw in (b'',b'%PDF-1.7\n%%EOF\n',bytes(157677),b'X'*157677,fixture(),fixture(visible=True)):
   with self.subTest(length=len(raw)):
    with self.assertRaisesRegex(ValueError,'exact identity mismatch'):PRE.signed_visible_xref_validate(raw)

 def test_visible_policy_distinct_and_inactive_retained(self):
  import json
  p=json.loads(SOURCE.with_name('private-pdf-policy-publisher-bound.json').read_bytes())['simple_pdf_profile']
  self.assertEqual(p['signed_incremental_profile'],'one_inactive_xref_stream_signature_v1')
  self.assertEqual(p['signed_visible_incremental_profile'],PRE.VISIBLE_PROFILE)
  self.assertIn('signed_xref_stream_candidate',p['revision_profiles'])
  self.assertIn('signed_visible_xref_candidate',p['revision_profiles'])

 def test_visible_candidate_does_not_admit_other_signed_pdf(self):
  from unittest.mock import patch
  policy=SOURCE.with_name('private-pdf-policy-publisher-bound.json')
  raw=fixture(visible=True)
  with tempfile.TemporaryDirectory() as d:
   path=Path(d)/'signed-synthetic.pdf';path.write_bytes(raw)
   with patch.object(PRE,'signed_visible_xref_validate',side_effect=AssertionError('unexpected visible route')):
    with self.assertRaises(ValueError):
     PRE.inspect_structure(path,expected_sha=PRE.sha(raw),expected_size=len(raw),declared_pages=1,policy_sha=PRE.sha(policy.read_bytes()),policy_path=policy,publisher_poppler_free=True)

 def test_visible_proof_never_authorizes_warning_bypass(self):
  with self.assertRaisesRegex(ValueError,'missing validated signed xref proof'):
   PRE.signed_xref_qpdf_result(3,b'',b'warning','/tmp/synthetic.pdf',{'profile':PRE.VISIBLE_PROFILE,'reported_object_count':12,'highest_indexed_object':10})

 def test_in20_exact_identity_rejects_unrelated_bytes(self):
  for raw in (b'',bytes(222306),b'X'*222306,fixture(),fixture(visible=True)):
   with self.subTest(length=len(raw)):
    with self.assertRaisesRegex(ValueError,'exact identity mismatch'):PRE.signed_visible_in20_validate(raw)

 def test_in20_uri_flag_cannot_enable_arbitrary_actions(self):
  import io
  from pypdf import PdfReader
  for uri in ('http://example.test/','mailto:test@example.test','http://www.konice.cz','mailto:test@konice.cz','https://example.test/'):
   with self.subTest(uri=uri):
    with pymupdf.open() as doc:
     page=doc.new_page()
     page.insert_link({'kind':pymupdf.LINK_URI,'from':pymupdf.Rect(1,1,30,20),'uri':uri})
     raw=doc.tobytes()
    with pymupdf.open(stream=raw,filetype='pdf') as doc:
     r=PdfReader(io.BytesIO(raw),strict=True)
     for fn,args in ((PRE.check_raw_pdf_actions,(r,20000)),(PRE.check_navigation,(doc,))):
      with self.assertRaisesRegex(ValueError,'exact input mismatch'):fn(*args,allow_reviewed_legacy_uris=True)
      if uri.startswith('https://'):fn(*args)
      else:
       with self.assertRaises(ValueError):fn(*args)

 def test_in20_requires_explicit_distinct_profile_and_policies(self):
  import json
  p=json.loads(SOURCE.with_name('private-pdf-policy-publisher-bound.json').read_bytes())['simple_pdf_profile']
  self.assertEqual(p['signed_visible_in20_incremental_profile'],PRE.VISIBLE_IN20_PROFILE)
  self.assertEqual(p['reviewed_legacy_uri_profile'],'exact_in20_two_historical_institution_links_v1')
  self.assertEqual(p['reviewed_signature_overlap_profile'],'exact_in20_horizontal_rule_110_pixels_v1')
  self.assertIn('signed_visible_in20_xref_candidate',p['revision_profiles'])
  self.assertNotEqual(PRE.VISIBLE_IN20_SHA,PRE.VISIBLE_IN13_SHA)

 def test_in20_visible_proof_never_authorizes_warning_bypass(self):
  with self.assertRaisesRegex(ValueError,'missing validated signed xref proof'):
   PRE.signed_xref_qpdf_result(3,b'',b'warning','/tmp/synthetic.pdf',{'profile':PRE.VISIBLE_IN20_PROFILE,'reported_object_count':12,'highest_indexed_object':10})

 def test_classic_exact_identity_rejects_all_unrelated_bytes(self):
  for raw in (b'',bytes(142007),bytes(126348),fixture(),fixture(visible=True)):
   with self.subTest(length=len(raw)):
    with self.assertRaisesRegex(ValueError,'exact pinned classic signature candidate'): PRE.classic_visible_validate(raw)

 def test_classic_warning_is_prior_exact_identity_only(self):
  path='/proc/123/fd/4'; digest=next(iter(PRE.VISIBLE_CLASSIC_INPUTS)); fields=PRE.VISIBLE_CLASSIC_INPUTS[digest]
  proof={'profile':'exact_itext_visible_classic_signature_v1','sha256':digest,'prefix_reported_size':fields[-1],'prefix_highest_indexed':fields[4]-1}
  warning=(f"WARNING: {path}: reported number of objects ({fields[-1]}) is not one plus the highest object number ({fields[4]-1})\nqpdf: operation succeeded with warnings\n").encode()
  self.assertEqual(PRE.classic_prefix_qpdf_result(3,b'ok',warning,path,proof),b'ok')
  for code,err,p in [(0,warning,proof),(2,warning,proof),(3,warning+b'WARNING: repair\n',proof),(3,warning,{**proof,'sha256':'0'*64}),(3,warning,{**proof,'prefix_highest_indexed':1}),(3,warning.replace(path.encode(),b'/tmp/other'),proof)]:
   with self.assertRaises(ValueError): PRE.classic_prefix_qpdf_result(code,b'bad',err,path,p)
  with self.assertRaises(ValueError): PRE.signed_xref_qpdf_result(3,b'',warning,path,proof)

 def test_classic_proof_cannot_enable_unrelated_raw_action_or_combine_uri_scope(self):
  import io
  from pypdf import PdfReader
  from pypdf.generic import ArrayObject,NameObject,NullObject,NumberObject
  r=PdfReader(io.BytesIO(fixture()),strict=True)
  root=r.trailer['/Root']; root[NameObject('/OpenAction')]=ArrayObject([r.pages[0].indirect_reference,NameObject('/XYZ'),NullObject(),NullObject(),NumberObject(0)])
  digest=next(iter(PRE.VISIBLE_CLASSIC_INPUTS)); fields=PRE.VISIBLE_CLASSIC_INPUTS[digest]
  proof={'profile':'exact_itext_visible_classic_signature_v1','sha256':digest,'root':fields[6],'prefix_sha256':PRE.CLASSIC_PREFIX_SHA[digest]}
  with self.assertRaisesRegex(ValueError,'automatic PDF action prohibited'): PRE.check_raw_pdf_actions(r,20000)
  with self.assertRaisesRegex(ValueError,'reader identity mismatch'): PRE.check_raw_pdf_actions(r,20000,verified_classic_proof=proof)
  with self.assertRaisesRegex(ValueError,'exceptions cannot be combined'): PRE.check_raw_pdf_actions(r,20000,allow_reviewed_legacy_uris=True,verified_classic_proof=proof)

 def test_classic_policy_opt_in_keeps_all_earlier_routes(self):
  import json
  policy=SOURCE.with_name('private-pdf-policy-publisher-bound.json'); p=json.loads(policy.read_bytes())['simple_pdf_profile']; self.assertEqual(p['exact_classic_signed_profile'],'exact_itext_visible_classic_signature_v1'); self.assertIn('exact_itext_visible_classic_signature_v1',p['revision_profiles']); self.assertIn('signed_visible_in20_xref_candidate',p['revision_profiles']); self.assertIn('signed_visible_xref_candidate',p['revision_profiles']); self.assertIn('signed_xref_stream_candidate',p['revision_profiles'])
  from unittest.mock import patch
  raw=fixture(visible=True)
  with tempfile.TemporaryDirectory() as d:
   path=Path(d)/'signed-synthetic.pdf'; path.write_bytes(raw)
   with patch.object(PRE,'classic_visible_validate',side_effect=AssertionError('unexpected classic route')):
    with self.assertRaises(ValueError): PRE.inspect_structure(path,expected_sha=PRE.sha(raw),expected_size=len(raw),declared_pages=1,policy_sha=PRE.sha(policy.read_bytes()),policy_path=policy,publisher_poppler_free=True)


 def test_exact_linearized_policy_is_digest_and_lane_scoped(self):
  p=json.loads(SOURCE.with_name('private-pdf-policy-publisher-bound.json').read_bytes())['simple_pdf_profile']
  for digest in PRE.LINEARIZED_SIGNED_INPUTS:
   self.assertTrue(PRE.exact_linearized_profile_enabled(p,True,digest))
   self.assertFalse(PRE.exact_linearized_profile_enabled(p,False,digest))
   self.assertFalse(PRE.exact_linearized_profile_enabled(p,True,'0'*64))
   q=dict(p);q.pop('exact_linearized_signed_profile')
   self.assertFalse(PRE.exact_linearized_profile_enabled(q,True,digest))
   q=dict(p);q['revision_profiles']=[x for x in p['revision_profiles'] if x!=PRE.LINEARIZED_SIGNED_PROFILE]
   self.assertFalse(PRE.exact_linearized_profile_enabled(q,True,digest))

 def test_exact_linearized_warnings_are_never_generic(self):
  fixtures={21: b'WARNING: <PDF>: linearized file contains an uncompressed object after a compressed one in a cross-reference stream\nWARNING: <PDF>: part 8 is empty but nshared_total > nshared_first_page\nWARNING: <PDF>: first shared object offset mismatch: hint table = 75153; computed = 74870\nWARNING: <PDF>: object count mismatch for page 0: hint table = 16; computed = 15\nWARNING: <PDF>: page 0 has shared identifier entries\nWARNING: <PDF>: page 0: shared object 48: in hint table but not computed list\nWARNING: <PDF>: page 1: shared object 19: in hint table but not computed list\nWARNING: <PDF>: page 1: shared object 49: in hint table but not computed list\nWARNING: <PDF>: object count mismatch for page 2: hint table = 2; computed = 4\nWARNING: <PDF>: page 2: shared object 8: in hint table but not computed list\nWARNING: <PDF>: page 2: shared object 9: in hint table but not computed list\nWARNING: <PDF>: page 2: shared object 19: in hint table but not computed list\nWARNING: <PDF>: page 2: shared object 49: in hint table but not computed list\nWARNING: <PDF>: page 3: shared object 10: in hint table but not computed list\nWARNING: <PDF>: page 3: shared object 11: in hint table but not computed list\nWARNING: <PDF>: page 3: shared object 12: in hint table but not computed list\nWARNING: <PDF>: page 3: shared object 13: in hint table but not computed list\nWARNING: <PDF>: page 3: shared object 14: in hint table but not computed list\nWARNING: <PDF>: page 3: shared object 15: in hint table but not computed list\nWARNING: <PDF>: page 3: shared object 16: in hint table but not computed list\nWARNING: <PDF>: page 3: shared object 17: in hint table but not computed list\nWARNING: <PDF>: page 3: shared object 18: in hint table but not computed list\nWARNING: <PDF>: page 3: shared object 19: in hint table but not computed list\nWARNING: <PDF>: page 3: shared object 49: in hint table but not computed list\nqpdf: operation succeeded with warnings\n', 22: b'WARNING: <PDF>: linearized file contains an uncompressed object after a compressed one in a cross-reference stream\nWARNING: <PDF>: part 8 is empty but nshared_total > nshared_first_page\nWARNING: <PDF>: first shared object offset mismatch: hint table = 95908; computed = 95609\nWARNING: <PDF>: object count mismatch for page 0: hint table = 18; computed = 17\nWARNING: <PDF>: page 0 has shared identifier entries\nWARNING: <PDF>: page 0: shared object 50: in hint table but not computed list\nWARNING: <PDF>: page 1: shared object 21: in hint table but not computed list\nWARNING: <PDF>: page 1: shared object 51: in hint table but not computed list\nWARNING: <PDF>: page 2: shared object 21: in hint table but not computed list\nWARNING: <PDF>: page 2: shared object 51: in hint table but not computed list\nWARNING: <PDF>: page 3: shared object 21: in hint table but not computed list\nWARNING: <PDF>: page 3: shared object 51: in hint table but not computed list\nWARNING: <PDF>: page 4: shared object 21: in hint table but not computed list\nWARNING: <PDF>: page 4: shared object 51: in hint table but not computed list\nWARNING: <PDF>: page 5: shared object 12: in hint table but not computed list\nWARNING: <PDF>: page 5: shared object 13: in hint table but not computed list\nWARNING: <PDF>: page 5: shared object 14: in hint table but not computed list\nWARNING: <PDF>: page 5: shared object 15: in hint table but not computed list\nWARNING: <PDF>: page 5: shared object 16: in hint table but not computed list\nWARNING: <PDF>: page 5: shared object 17: in hint table but not computed list\nWARNING: <PDF>: page 5: shared object 18: in hint table but not computed list\nWARNING: <PDF>: page 5: shared object 19: in hint table but not computed list\nWARNING: <PDF>: page 5: shared object 20: in hint table but not computed list\nWARNING: <PDF>: page 5: shared object 21: in hint table but not computed list\nWARNING: <PDF>: page 5: shared object 51: in hint table but not computed list\nqpdf: operation succeeded with warnings\n'}
  path='/proc/123/fd/7'; out=b'checking '+path.encode()+b'\nPDF Version: 1.7\nFile is not encrypted\nFile is linearized\n'
  for (digest,bounds),n in zip(PRE.LINEARIZED_SIGNED_INPUTS.items(),(21,22)):
   proof={'profile':PRE.LINEARIZED_SIGNED_PROFILE,'sha256':digest,'xref_rows':bounds[2],
          'full_signed_range':True,'warning_count':bounds[-2],'warning_sha256':bounds[-1]}
   err=fixtures[n].replace(b'WARNING: <PDF>: ',b'WARNING: '+path.encode()+b': ')
   self.assertEqual(PRE.linearized_qpdf_check_result(3,out,err,path,proof),'qpdf_cli_exact_linearization_warning')
   for code,stdout,stderr in [(0,out,err),(2,out,err),(3,out+b'other\n',err),
              (3,out,err.replace(b'hint table',b'other table',1)),
              (3,out,err+b'WARNING: unexpected\n'),(3,out,err.replace(b'WARNING: '+path.encode(),b'WARNING: /wrong/path',1))]:
    with self.assertRaises(ValueError):PRE.linearized_qpdf_check_result(code,stdout,stderr,path,proof)
   for field,val in [('sha256','0'*64),('full_signed_range',False),('xref_rows',0),('warning_count',0),('warning_sha256','0'*64),('profile','single_revision')]:
    with self.assertRaises(ValueError):PRE.linearized_qpdf_check_result(3,out,err,path,{**proof,field:val})
   with tempfile.TemporaryDirectory() as td:
    fake=Path(td)/'not-reviewed.pdf';fake.write_bytes(b'%PDF-1.7\n%%EOF\n')
    with self.assertRaises(ValueError):PRE.exact_linearized_qpdf(fake,proof)

class MK69581ProfileRegression(unittest.TestCase):
 def make_pdf(self,uri):
  import io
  from pypdf import PdfReader
  with pymupdf.open() as d:
   for _ in range(3): d.new_page().insert_text((72,72),"Synthetic, not the reviewed input")
   d[0].insert_link({"kind":pymupdf.LINK_URI,"from":pymupdf.Rect(72,72,200,90),"uri":uri})
   return d.tobytes()
 def test_matching_uri_cannot_admit_other_pdf(self):
  import io
  from pypdf import PdfReader
  raw=self.make_pdf("mailto:epodatelna@mkcr.cz")
  for kw in ({},{'allow_mk69581_uri':True},{'allow_reviewed_legacy_uris':True}):
   with self.subTest(kw=kw):
    with self.assertRaises(ValueError):PRE.check_raw_pdf_actions(PdfReader(io.BytesIO(raw),strict=True),20000,**kw)
    with pymupdf.open(stream=raw,filetype="pdf") as doc:
     with self.assertRaises(ValueError):PRE.check_navigation(doc,**kw)
 def test_ordinary_https_unchanged(self):
  import io
  from pypdf import PdfReader
  raw=self.make_pdf("https://example.org")
  self.assertTrue(PRE.check_raw_pdf_actions(PdfReader(io.BytesIO(raw),strict=True),20000)["raw_pdf_action_checks_completed"])
  with pymupdf.open(stream=raw,filetype="pdf") as doc:self.assertEqual(PRE.check_navigation(doc)["https_links"],1)
 def test_wrong_uri_and_profile_mix_rejected(self):
  import io
  from pypdf import PdfReader
  for uri in ("mailto:epodatelna@mk.gov.cz","mailto:epodatelna@mkcr.cz?subject=x","mailto:epodatelna@mkcr.cz#fragment"):
   with self.assertRaises(ValueError):PRE._mk69581_value(uri,None)
  raw=self.make_pdf("mailto:epodatelna@mkcr.cz")
  with self.assertRaises(ValueError):PRE.check_raw_pdf_actions(PdfReader(io.BytesIO(raw),strict=True),20000,allow_mk69581_uri=True,allow_reviewed_legacy_uris=True)
  with pymupdf.open(stream=raw,filetype="pdf") as doc:
   with self.assertRaises(ValueError):PRE.check_navigation(doc,allow_mk69581_uri=True,allow_reviewed_legacy_uris=True)

class MKAnnexURIProfileRegression(unittest.TestCase):
 def test_exact_profile_and_only_two_identity_rows(self):
  policy = json.loads(SOURCE.with_name('private-pdf-policy-publisher-bound.json').read_bytes())['simple_pdf_profile']
  self.assertEqual(policy['exact_mk_annex_uri_profile'], PRE.MK_ANNEX_URI_PROFILE)
  self.assertEqual(policy['exact_mk69581_uri_profile'], PRE.MK69581_URI_PROFILE)
  self.assertEqual(PRE.MK_ANNEX_URI_INPUTS, {
   '062eb8434c118d36af466cc66f6a80e30f42de248b19fda8cef19c96458c7fff':(122193,3,125,120,1,2,3,124),
   '185800c980cb925e811245eb8f8cf81a0ebf2502571d2d609935defae5d72fb3':(124868,2,123,2,69,67,68,117),
  })
  self.assertNotIn(PRE.MK69581_SHA, PRE.MK_ANNEX_URI_INPUTS)
 def test_synthetic_same_mailto_cannot_use_exact_profile(self):
  import io
  from pypdf import PdfReader
  raw=MK69581ProfileRegression().make_pdf('mailto:epodatelna@mkcr.cz')
  for kw in ({},{'allow_mk_annex_uri':True},{'allow_mk_annex_uri':True,'allow_mk69581_uri':True},{'allow_mk_annex_uri':True,'allow_reviewed_legacy_uris':True}):
   with self.subTest(kw=kw):
    with self.assertRaises(ValueError):PRE.check_raw_pdf_actions(PdfReader(io.BytesIO(raw),strict=True),20000,**kw)
    with pymupdf.open(stream=raw,filetype='pdf') as doc:
     with self.assertRaises(ValueError):PRE.check_navigation(doc,**kw)
  with self.assertRaises(ValueError):PRE.check_raw_pdf_actions(PdfReader(io.BytesIO(raw),strict=True),20000,allow_mk_annex_uri=True,verified_c2pa_proof={})
  with self.assertRaises(ValueError):PRE.check_raw_pdf_actions(PdfReader(io.BytesIO(raw),strict=True),20000,allow_mk_annex_uri=True,verified_classic_proof={})
 def test_wrong_uri_and_no_broad_https_exception(self):
  import io
  from pypdf import PdfReader
  for uri in ('mailto:other@mkcr.cz','mailto:epodatelna@mkcr.cz?x=y','mailto:epodatelna@mkcr.cz#fragment','https://example.org','mailto:epodatelna@mkcr.cz\n'):
   with self.subTest(uri=uri):
    raw=MK69581ProfileRegression().make_pdf(uri)
    with self.assertRaises(ValueError):PRE.check_raw_pdf_actions(PdfReader(io.BytesIO(raw),strict=True),20000,allow_mk_annex_uri=True)
    with pymupdf.open(stream=raw,filetype='pdf') as doc:
     with self.assertRaises(ValueError):PRE.check_navigation(doc,allow_mk_annex_uri=True)
  raw=MK69581ProfileRegression().make_pdf('https://example.org')
  self.assertTrue(PRE.check_raw_pdf_actions(PdfReader(io.BytesIO(raw),strict=True),20000)['raw_pdf_action_checks_completed'])
  with pymupdf.open(stream=raw,filetype='pdf') as doc:self.assertEqual(PRE.check_navigation(doc)['https_links'],1)

class MV144ExactVisibleSignatureTests(unittest.TestCase):
 def test_unrelated_bytes_and_synthetic_visible_widget_never_admitted(self):
  for raw in (b'',bytes(189582),b'X'*189582,fixture(),fixture(visible=True)):
   with self.subTest(length=len(raw)),self.assertRaisesRegex(ValueError,'exact identity mismatch'):
    PRE.signed_visible_mv144_validate(raw)
 def test_profile_requires_bound_exact_identity(self):
  policy=SOURCE.with_name('private-pdf-policy-publisher-bound.json')
  p=json.loads(policy.read_bytes())['simple_pdf_profile']
  self.assertEqual(p['exact_mv144_visible_signature_profile'],PRE.MV144_PROFILE)
  self.assertIn(PRE.MV144_PROFILE,p['revision_profiles'])
  for raw in (fixture(visible=True),):
   with tempfile.TemporaryDirectory() as d:
    path=Path(d)/'signed-synthetic.pdf';path.write_bytes(raw)
    from unittest.mock import patch
    with patch.object(PRE,'signed_visible_mv144_validate',side_effect=AssertionError('unexpected exact route')):
     with self.assertRaises((ValueError,RuntimeError)):
      PRE.inspect_structure(path,expected_sha=PRE.sha(raw),expected_size=len(raw),declared_pages=1,policy_sha=PRE.sha(policy.read_bytes()),policy_path=policy,publisher_poppler_free=True)
 def test_profile_never_allows_qpdf_warning(self):
  with self.assertRaisesRegex(ValueError,'missing validated signed xref proof'):
   PRE.signed_xref_qpdf_result(3,b'',b'warning','/tmp/synthetic.pdf',{'profile':PRE.MV144_PROFILE,'reported_object_count':178,'highest_indexed_object':177})

if __name__ == '__main__':
    unittest.main()


