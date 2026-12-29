"""Public-safe exact-profile regression tests; no private input in PR CI.

The synthetic transport fixtures test rejection and binding, never confer a
protected receipt. Explicitly injected local private input is optional.
"""
import copy
import hashlib
import json
import os
from pathlib import Path
import tempfile
import unittest
import test_private_pdf_a06_mailto as helper

m,v,ROOT=helper.m,helper.v,helper.ROOT

class IN71Receipt(unittest.TestCase):
    def fixture(self):
        r,i,b=helper.Receipt().fixture()
        r['document_id']=i['document_id']='doc-cz-msp-2026-12-07-msp-19-2026-odka-roz-34'
        r['candidate_sha256']=i['candidate']['sha256']=m.IN71_SHA
        r['candidate_size_bytes']=i['candidate']['size_bytes']=473210
        r['pages']=i['declared_page_count']=8
        b['module_sha256'],b['policy_sha256']=v._IN71_SUCCESSOR
        r['revision_profile']=m.IN71_PROFILE
        r['checks'].append('qpdf_exact_in71_historical_size_warnings_reviewed')
        r['navigation']={'exact_in71_five_revision_profile':m.IN71_PROFILE,
             'exact_in71_size_warning_profile':'exact_two_in71_immutable_prefix_size_warnings_v1',
             'in71_native_prefix_count':5,'in71_strict_native_prefix_count':3,
             'in71_exact_warning_prefixes':copy.deepcopy(m.IN71_WARNING_PREFIX_ROWS),
             'in71_warning_prefix_count':2,'in71_warning_native_command_count':8,
             'in71_final_qpdf_exit_code':0,'in71_final_qpdf_strict_pass':True,
             'in71_all_prefixes_strict_pass':False,'in71_verified_absent_xref_count':3,
             'in71_usage_rights_signature_xref':112,'in71_document_signature_xref':114,
             'in71_usage_rights_trust_review_required':True,
             'https_links':0,'outline_entries':1,'signature_widgets':2,
             'uri_context_review_required':False,'signature_trust_review_required':True,
             'raw_pdf_action_checks_completed':True,'raw_pdf_action_checks':8,
             'raw_pdf_references':124,'signature_fields':2,'signed_values':1,
             'signature_objects':copy.deepcopy(m.IN71_SIGS)}
        return r,i,b

    def test_receipt_not_authority_and_warnings_preserved(self):
        result=helper.Receipt().verify(*self.fixture())
        for flag in ('publication_authorized','production_ready','published','in71_all_prefixes_strict_pass'):
            self.assertIs(result[flag],False)
        self.assertTrue(result['in71_final_qpdf_strict_pass'])
        self.assertTrue(result['signature_trust_review_required'])
        self.assertTrue(result['in71_usage_rights_trust_review_required'])
        self.assertEqual(len(result['in71_exact_warning_prefixes']),2)

    def test_hostile_receipt_mutations(self):
        mutations={
            'identity':lambda r,i,b:r.update(candidate_sha256='0'*64),
            'size':lambda r,i,b:r.update(candidate_size_bytes=473211),
            'doc':lambda r,i,b:(r.update(document_id='SYNTHETIC'),i.update(document_id='SYNTHETIC')),
            'page':lambda r,i,b:(r.update(pages=7),i.update(declared_page_count=7)),
            'profile':lambda r,i,b:r.update(revision_profile='single_revision'),
            'backend':lambda r,i,b:r.update(qpdf_backend='qpdf_job_c_api'),
            'legacy_policy':lambda r,i,b:b.update(module_sha256=v._A09P1_SUCCESSOR[0],policy_sha256=v._A09P1_SUCCESSOR[1]),
            'mixed_pair':lambda r,i,b:b.update(module_sha256=v._A09P1_SUCCESSOR[0]),
            'missing_marker':lambda r,i,b:r['navigation'].pop('exact_in71_five_revision_profile'),
            'hidden_warning':lambda r,i,b:r['navigation'].update(in71_warning_prefix_count=0),
            'all_strict_falsehood':lambda r,i,b:r['navigation'].update(in71_all_prefixes_strict_pass=True),
            'final_warning':lambda r,i,b:r['navigation'].update(in71_final_qpdf_exit_code=3),
            'unreviewed_warning':lambda r,i,b:r['navigation']['in71_exact_warning_prefixes'][0].update(reported_size=106),
            'wrong_prefix':lambda r,i,b:r['navigation']['in71_exact_warning_prefixes'][1].update(prefix_sha256='1'*64),
            'unexpected_marker':lambda r,i,b:r['navigation'].update(exact_a06_uri_profile=m.A06_URI_PROFILE),
            'signature_gate':lambda r,i,b:r['navigation'].update(signature_trust_review_required=False),
            'rights_gate':lambda r,i,b:r['navigation'].update(in71_usage_rights_trust_review_required=False),
            'rights_as_signer':lambda r,i,b:r['navigation'].update(in71_document_signature_xref=112),
            'signature_coverage':lambda r,i,b:r['navigation']['signature_objects'][1].update(covers_document_end=False),
            'offset':lambda r,i,b:r['navigation']['signature_objects'][1]['byte_range'].__setitem__(3,36628),
            'wrong_warning_marker':lambda r,i,b:r['checks'].append('qpdf_exact_linearization_warning_reviewed'),
            'missing_warning_marker':lambda r,i,b:r['checks'].remove('qpdf_exact_in71_historical_size_warnings_reviewed'),
            'authorization':lambda r,i,b:r.update(publication_authorized=True),
        }
        for name,mutation in mutations.items():
            r,i,b=self.fixture();mutation(r,i,b)
            with self.subTest(name=name),self.assertRaises((ValueError,KeyError)):
                helper.Receipt().verify(r,i,b)

    def test_prior_receipts_and_new_exact_pair(self):
        for pair in (v._A06_SUCCESSOR,v._A09P1_SUCCESSOR,v._IN71_SUCCESSOR):
            r,i,b=helper.Receipt().fixture()
            b['module_sha256'],b['policy_sha256']=pair
            self.assertFalse(helper.Receipt().verify(r,i,b)['publication_authorized'])

class IN71Structure(unittest.TestCase):
    def setUp(self):
        self.policy=ROOT/'private-pdf-policy-publisher-bound.json'
        self.profile=json.loads(self.policy.read_text())['simple_pdf_profile']

    def test_candidate_exact_and_policy_pins(self):
        self.assertIn(m.IN71_PROFILE,self.profile['revision_profiles'])
        self.assertEqual(self.profile['exact_in71_five_revision_profile'],m.IN71_PROFILE)
        self.assertEqual(v._IN71_SUCCESSOR,(helper.sha((ROOT/'private_pdf_preflight.py').read_bytes()),helper.sha(self.policy.read_bytes())))
        for raw in (b'%PDF-1.7\n%%EOF\n',b'x'*473210):
            with self.subTest(length=len(raw)),self.assertRaises(ValueError):
                m.in71_exact_revision_proof(raw,self.profile)
        with tempfile.NamedTemporaryFile() as f:
            f.write(b'x'*473210);f.flush()
            with self.assertRaises(ValueError):
                m.in71_qpdf_result(3,b'',b'warning',f.name,359818,{})

    @unittest.skipUnless(os.environ.get('IN71_PRIVATE_PDF'),'Exact private input deliberately absent from public CI')
    def test_exact_local_graph_and_warning_rejections(self):
        raw=Path(os.environ['IN71_PRIVATE_PDF']).read_bytes()
        z=m.in71_exact_revision_proof(raw,self.profile)
        self.assertEqual(len(z),5);self.assertEqual(z[-1][2],(4,104,111))
        for bad in (raw[:-1],raw+b'\n%%EOF\n',raw[:100]+bytes([raw[100]^1])+raw[101:]):
            with self.assertRaises(ValueError):m.in71_exact_revision_proof(bad,self.profile)
        for end,offsets,absent in z:
            with tempfile.NamedTemporaryFile() as f:
                f.write(raw[:end]);f.flush()
                if end in m.IN71_WARNING_PREFIXES:
                    size,highest=m.IN71_WARNING_PREFIXES[end]
                    msg=(f"WARNING: {f.name}: reported number of objects ({size}) is not one plus the highest object number ({highest})\n"
                         "qpdf: operation succeeded with warnings\n").encode()
                    self.assertEqual(m.in71_qpdf_result(3,b'fixture',msg,f.name,end,offsets),b'fixture')
                    for code,err in [(3,msg+b'additional warning'),(3,msg.replace(b'objects',b'object')),(2,msg),(0,b''),(3,b'')]:
                        with self.assertRaises(ValueError):m.in71_qpdf_result(code,b'fixture',err,f.name,end,offsets)
                    changed=dict(offsets);changed[next(iter(changed))]+=1
                    with self.assertRaises(ValueError):m.in71_qpdf_result(3,b'',msg,f.name,end,changed)
                else:
                    with self.assertRaises(ValueError):m.in71_qpdf_result(3,b'',b'warning',f.name,end,offsets)

if __name__=='__main__':unittest.main()
