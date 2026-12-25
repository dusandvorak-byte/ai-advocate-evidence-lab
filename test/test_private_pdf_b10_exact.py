"""Public-safe regressions; exact private source optionally injected by authorized runner.
Actual native QPDF and trusted signature validation are separate from these tests."""
import io, json, os, copy, unittest, fcntl
from pathlib import Path
from unittest.mock import patch
import test_private_pdf_a06_mailto as helper
m,v,ROOT=helper.m,helper.v,helper.ROOT

class B10Receipt(unittest.TestCase):
    def fixture(self):
        r,i,b=helper.Receipt().fixture()
        r['document_id']=i['document_id']='doc-cz-dec25-b-10-e82a59f64ca1'
        r['candidate_sha256']=i['candidate']['sha256']=m.B10_SHA
        r['candidate_size_bytes']=i['candidate']['size_bytes']=392023
        r['pages']=i['declared_page_count']=6
        b['module_sha256'],b['policy_sha256']=v._B10_SUCCESSOR
        r['revision_profile']=m.B10_PROFILE
        r['navigation']={'exact_b10_five_revision_profile':m.B10_PROFILE,
             'exact_b10_size_warning_profile':'exact_two_b10_immutable_prefix_size_warnings_v1',
            'b10_native_prefix_count':5,'b10_strict_native_prefix_count':3,
            'b10_exact_warning_prefixes':copy.deepcopy(m.B10_WARNING_PREFIX_ROWS),
            'b10_warning_prefix_count':2,'b10_warning_native_command_count':8,
            'b10_final_qpdf_exit_code':0,'b10_final_qpdf_strict_pass':True,'b10_verified_absent_xref_count':3,
            'b10_usage_rights_signature_xref':88,'b10_document_signature_xref':90,
            'https_links':0,'outline_entries':3,'signature_widgets':2,'uri_context_review_required':False,
            'signature_trust_review_required':True,'raw_pdf_action_checks_completed':True,
            'raw_pdf_action_checks':6,'raw_pdf_references':100,'signature_fields':2,'signed_values':1,
            'signature_objects':copy.deepcopy(m.B10_SIGS)}
        return r,i,b
    def test_receipt_context_only(self):
        r=helper.Receipt().verify(*self.fixture())
        self.assertTrue(r['signature_trust_review_required'])
        self.assertFalse(r['publication_authorized']);self.assertFalse(r['production_ready'])
    def test_invalid_claims_rejected(self):
        for mutation in ('missing','wrong_id','wrong_sha','old_module','mixed_pair','wrong_profile','prefix_count','absent_count','ur3_as_signer','signature_count','trust_false','warning','added_marker','range','native_backend','warning_count','warning_prefix_sha','final_warning','warning_code','warning_commands'):
            r,i,b=self.fixture();n=r['navigation']
            if mutation=='missing':del n['exact_b10_five_revision_profile']
            if mutation=='wrong_id':r['document_id']=i['document_id']='SYNTHETIC'
            if mutation=='wrong_sha':r['candidate_sha256']=i['candidate']['sha256']='1'*64
            if mutation=='old_module':b['module_sha256'],b['policy_sha256']=v._A06_SUCCESSOR
            if mutation=='mixed_pair':b['module_sha256']=v._A06_SUCCESSOR[0]
            if mutation=='wrong_profile':r['revision_profile']='single_revision'
            if mutation=='prefix_count':n['b10_strict_native_prefix_count']=4
            if mutation=='absent_count':n['b10_verified_absent_xref_count']=4
            if mutation=='ur3_as_signer':n['b10_document_signature_xref']=88
            if mutation=='signature_count':n['signed_values']=2
            if mutation=='trust_false':n['signature_trust_review_required']=False
            if mutation=='warning':r['checks'].append('qpdf_exact_linearization_warning_reviewed')
            if mutation=='added_marker':n['exact_a06_uri_profile']=m.A06_URI_PROFILE
            if mutation=='range':n['signature_objects'][1]['byte_range'][3]-=1
            if mutation=='native_backend':r['qpdf_backend']='qpdf_job_c_api'
            if mutation=='warning_count':n['b10_warning_prefix_count']=3
            if mutation=='warning_prefix_sha':n['b10_exact_warning_prefixes'][0]['prefix_sha256']='0'*64
            if mutation=='final_warning':n['b10_final_qpdf_exit_code']=3
            if mutation=='warning_code':n['b10_exact_warning_prefixes'][0]['qpdf_exit_code']=0
            if mutation=='warning_commands':n['b10_warning_native_command_count']=7
            with self.subTest(mutation=mutation),self.assertRaises((ValueError,KeyError)):helper.Receipt().verify(r,i,b)
    def test_prior_a06_receipts_still_accepted(self):
        r,i,b=helper.Receipt().fixture()
        self.assertFalse(helper.Receipt().verify(r,i,b)['publication_authorized'])
        r,i,b=helper.Receipt().fixture();b['module_sha256'],b['policy_sha256']=v._B10_SUCCESSOR
        self.assertFalse(helper.Receipt().verify(r,i,b)['publication_authorized'])

class B10Structure(unittest.TestCase):
    def setUp(self):
        self.profile=json.loads((ROOT/'private-pdf-policy-publisher-bound.json').read_text())['simple_pdf_profile']
    def test_unrelated_or_synthetic_input_denied(self):
        for raw in (b'%PDF-1.7\n%%EOF\n',b'x'*392023):
            with self.assertRaises(ValueError):m.b10_exact_revision_proof(raw,self.profile)
    @unittest.skipUnless(os.environ.get('B10_PRIVATE_PDF'),'Exact private input not supplied')
    def test_exact_local_graph_and_render(self):
        raw=Path(os.environ['B10_PRIVATE_PDF']).read_bytes()
        z=m.b10_exact_revision_proof(raw,self.profile)
        self.assertEqual(len(z),5);self.assertEqual(z[-1][2],(4,80,87))
        for bad in (raw[:-1],raw+b'\n%%EOF\n',raw[:100]+bytes([raw[100]^1])+raw[101:]):
            with self.assertRaises(ValueError):m.b10_exact_revision_proof(bad,self.profile)
        # Exact prefix warning adapter: real pinned bytes, synthetic negative
        # command outcomes only. No synthetic preflight success.
        import tempfile
        for end,offsets,absent in z:
            with tempfile.NamedTemporaryFile() as tmp:
                tmp.write(raw[:end]);tmp.flush(); path=tmp.name
                if end in m.B10_WARNING_PREFIXES:
                    size,highest=m.B10_WARNING_PREFIXES[end]
                    msg=(f"WARNING: {path}: reported number of objects ({size}) is not one plus the highest object number ({highest})\n"
                         "qpdf: operation succeeded with warnings\n").encode()
                    self.assertEqual(m.b10_qpdf_result(3,b'fixture',msg,path,end,offsets),b'fixture')
                    for code,err in [(3,msg+b'additional warning'),(3,msg.replace(b'objects',b'object')),(2,msg),(0,b''),(3,b'')]:
                        with self.assertRaises(ValueError):m.b10_qpdf_result(code,b'fixture',err,path,end,offsets)
                    changed=dict(offsets);changed[next(iter(changed))]+=1
                    with self.assertRaises(ValueError):m.b10_qpdf_result(3,b'',msg,path,end,changed)
                else:
                    with self.assertRaises(ValueError):m.b10_qpdf_result(3,b'',b'warning',path,end,offsets)
        seals=getattr(fcntl,"F_SEAL_WRITE",8)|getattr(fcntl,"F_SEAL_GROW",4)|getattr(fcntl,"F_SEAL_SHRINK",2)|getattr(fcntl,"F_SEAL_SEAL",1)
        with patch.object(m,'run_bounded',return_value=(0,b'1/0: uncompressed; offset = 1\n',b'')):
            with self.assertRaisesRegex(ValueError,'xref mismatch'):m.b10_native_proof(raw,z,seals)
    @unittest.skipUnless(os.environ.get('B10_PRIVATE_PDF') and __import__('shutil').which('qpdf'),'Requires private exact PDF and native QPDF')
    def test_local_native_exact_entrypoint(self):
        path=Path(os.environ['B10_PRIVATE_PDF']);pol=ROOT/'private-pdf-policy-publisher-bound.json'
        r=m.inspect_structure(path,expected_sha=m.B10_SHA,expected_size=392023,declared_pages=6,
             policy_sha=helper.sha(pol.read_bytes()),policy_path=pol,publisher_poppler_free=True)
        self.assertEqual(r['revision_profile'],m.B10_PROFILE)
        self.assertEqual(r['navigation']['b10_exact_warning_prefixes'],m.B10_WARNING_PREFIX_ROWS)
        self.assertEqual(r['navigation']['b10_strict_native_prefix_count'],3)
        self.assertTrue(r['navigation']['b10_final_qpdf_strict_pass'])
        self.assertTrue(r['navigation']['signature_trust_review_required'])
        self.assertFalse(r['publication_authorized']);self.assertFalse(r['published'])
    def test_profile_requires_exact_policy(self):
        self.assertIn(m.B10_PROFILE,self.profile['revision_profiles'])
        self.assertEqual(self.profile['exact_b10_five_revision_profile'],m.B10_PROFILE)
        self.assertEqual(v._B10_SUCCESSOR,(helper.sha((ROOT/'private_pdf_preflight.py').read_bytes()),helper.sha((ROOT/'private-pdf-policy-publisher-bound.json').read_bytes())))

if __name__=='__main__':unittest.main()
