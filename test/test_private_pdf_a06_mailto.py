"""Synthetic, source-safe regression tests; never require private A06 bytes."""
import copy
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import unittest
import pymupdf as fitz
from pypdf import PdfReader, PdfWriter
from pypdf.generic import DictionaryObject, NameObject, TextStringObject

ROOT = Path(__file__).resolve().parents[1] / 'ops' / 'release-pipeline'
def load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / (name + '.py'))
    mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod); return mod
m = load('private_pdf_preflight')
v = load('verify_bound_preflight')
def sha(x): return hashlib.sha256(x).hexdigest()
def canonical(x): return json.dumps(x, sort_keys=True).encode()

def sample(uri):
    with fitz.open() as doc:
        page=doc.new_page(); page.insert_text((40,60),'Synthetic example')
        page.insert_link({'kind':fitz.LINK_URI,'from':fitz.Rect(40,40,150,65),'uri':uri})
        return doc.tobytes()

class Structural(unittest.TestCase):
    def test_exact_value_shape_not_generic(self):
        good='mailto:synthetic@example.test'; spec=(None,'mailto',sha(good.encode()))
        m._a06_uri_value(good,spec)
        for uri in [good+'?subject=hi',good+'?',good+'#x',good+'#','mailto:synthetic%40example.test',
                    'mailto:synthetic@example.test,other@example.test','mailto://synthetic@example.test',
                    'mailto:synthetic@example.test\n','mailto:synthetic@example.test;foo',
                    'mailto:synthetic@example.test?bcc=other@example.test','MAILTO:synthetic@example.test',
                    'mailto:synthetic@example.test%0d%0a']:
            with self.subTest(uri=uri), self.assertRaises(ValueError):
                # Even a hypothetical reviewed digest does not bypass the syntax gate.
                m._a06_uri_value(uri,(None,'mailto',sha(uri.encode())))
        with self.assertRaises(ValueError): m._a06_uri_value('mailto:other@example.test',spec)
    def test_arbitrary_mailto_remains_rejected(self):
        data=sample('mailto:synthetic@example.test')
        for allow in (False,True):
            with self.subTest(allow=allow):
                with self.assertRaises(ValueError): m.check_raw_pdf_actions(PdfReader(io.BytesIO(data),strict=True),1000,allow_a06_uri=allow)
                with fitz.open(stream=data,filetype='pdf') as d, self.assertRaises(ValueError): m.check_navigation(d,allow_a06_uri=allow)
    def test_hidden_and_chained_actions_rejected(self):
        for placement in ('OpenAction','AA','Next','unreferenced'):
            with self.subTest(placement=placement):
                w=PdfWriter();page=w.add_blank_page(200,200)
                action=DictionaryObject({NameObject('/S'):NameObject('/URI'),NameObject('/URI'):TextStringObject('mailto:synthetic@example.test')})
                if placement=='OpenAction':w._root_object[NameObject('/OpenAction')]=action
                elif placement=='AA':page[NameObject('/AA')]=DictionaryObject({NameObject('/O'):action})
                elif placement=='Next':
                    link=DictionaryObject({NameObject('/S'):NameObject('/URI'),NameObject('/URI'):TextStringObject('https://example.test/'),NameObject('/Next'):action})
                    w._add_object(link)
                else:w._add_object(action)
                buf=io.BytesIO();w.write(buf);buf.seek(0)
                with self.assertRaises(ValueError):m.check_raw_pdf_actions(PdfReader(buf,strict=True),1000)
    def test_unrelated_https_unchanged(self):
        data=sample('https://example.test/')
        self.assertTrue(m.check_raw_pdf_actions(PdfReader(io.BytesIO(data),strict=True),1000)['raw_pdf_action_checks_completed'])
        with fitz.open(stream=data,filetype='pdf') as d: self.assertEqual(m.check_navigation(d)['https_links'],1)
    def test_profile_mix_rejected(self):
        data=sample('mailto:synthetic@example.test')
        with self.assertRaisesRegex(ValueError,'cannot be combined'):
            m.check_raw_pdf_actions(PdfReader(io.BytesIO(data),strict=True),1000,allow_a06_uri=True,allow_mk_annex_uri=True)
        with fitz.open(stream=data,filetype='pdf') as d, self.assertRaisesRegex(ValueError,'cannot be combined'):
            m.check_navigation(d,allow_a06_uri=True,allow_mk69581_uri=True)
    def test_candidate_or_prefix_substitution_rejected(self):
        for raw in (b'x'*m.A06_SIZE,b'x'*m.A06_PREFIX_SIZE,sample('https://example.test/')):
            for prefix in (False,True):
                with self.subTest(length=len(raw),prefix=prefix), self.assertRaises(ValueError): m._a06_exact(raw,prefix=prefix)

class Receipt(unittest.TestCase):
    def fixture(self):
        b={'schema':'cannainsider-publisher-runtime-binding-v1','backend':'qpdf-pypdf-pymupdf-poppler-free-v1',
           'image':'local-synthetic-only','module_sha256':v._A06_SUCCESSOR[0],'policy_sha256':v._A06_SUCCESSOR[1]}
        i={'schema':'cannainsider-private-cloud-intake-v1','status':'intake_bytes_verified','connector_snapshot_match':True,
           'materialized_bytes_verified':True,'publication_authorized':False,'published':False,
           'document_id':'doc-cz-dec25-a-06-90f2fa574bb8','declared_page_count':2,
           'candidate':{'sha256':m.A06_SHA,'size_bytes':m.A06_SIZE,'revision_id':'SYNTHETIC'}}
        r={'schema':'cannainsider-cloud-simple-pdf-preflight-v1','status':'development_preflight_completed','development_candidate':True,
           'contextual_review_required':True,'policy_authenticated':False,'publication_authorized':False,'published':False,
           'document_id':i['document_id'],'candidate_sha256':m.A06_SHA,'candidate_size_bytes':m.A06_SIZE,'source_revision_id':'SYNTHETIC',
           'pages':2,'policy_sha256':b['policy_sha256'],'revision_profile':'hybrid_xref_candidate','qpdf_backend':'qpdf_cli',
           'checks':['qpdf_check','pypdf_strict','pymupdf_no_repair','qpdf_pypdf_text_and_structure_bound','sealed_exact_bytes'],
           'navigation':{'exact_a06_uri_profile':m.A06_URI_PROFILE,'reviewed_legacy_uri_links':3,'https_links':0,'outline_entries':0,
                         'signature_widgets':0,'signature_fields':0,'signed_values':0,'signature_objects':[],
                         'signature_trust_review_required':False,'uri_context_review_required':True,'raw_pdf_action_checks':6,
                         'raw_pdf_references':139,'raw_pdf_action_checks_completed':True}}
        return r,i,b
    def verify(self,r,i,b):
        # Recompute synthetic transport digests intentionally; reject semantic mismatches even with hashes internally consistent.
        i_raw,b_raw=canonical(i),canonical(b);r['policy_sha256']=b['policy_sha256']
        r['publisher_runtime_binding']={'schema':'cannainsider-publisher-bound-structural-evidence-v1','binding_sha256':sha(b_raw),
          'image':b['image'],'local_image_id':'synthetic-config','module_sha256':b['module_sha256'],'intake_sha256':sha(i_raw),
          'backend':b['backend'],'production_ready':False,'publication_authorized':False}
        r_raw=canonical(r)
        return v.check_receipt(r_raw,i_raw,receipt_sha256=sha(r_raw),intake_sha256=sha(i_raw),binding_raw=b_raw,
                               binding_sha256=sha(b_raw),config_sha256='synthetic-config')
    def test_exact_receipt_compatible_but_not_authorized(self):
        out=self.verify(*self.fixture()); self.assertTrue(out['uri_context_review_required']);self.assertFalse(out['publication_authorized']);self.assertFalse(out['production_ready'])
    def test_missing_marker_or_mixed_marker(self):
        for extra in ('missing','mixed','count','graph','no_uri_review','signature','wrong_revision','warning'):
            r,i,b=self.fixture(); n=r['navigation']
            if extra=='missing':del n['exact_a06_uri_profile']
            if extra=='mixed':n['exact_mk_annex_uri_profile']='wrong'
            if extra=='count':n['reviewed_legacy_uri_links']=4
            if extra=='graph':n['raw_pdf_references']=140
            if extra=='no_uri_review':n['uri_context_review_required']=False
            if extra=='signature':n['signature_fields']=1
            if extra=='wrong_revision':r['revision_profile']='single_revision'
            if extra=='warning':r['checks'].append('qpdf_exact_linearization_warning_reviewed')
            with self.subTest(extra=extra),self.assertRaises((ValueError, KeyError)):self.verify(r,i,b)
    def test_wrong_document_size_hash_or_runtime_pair(self):
        for extra in ('document','sha','size','page','old_pair','mixed_pair','wrong_backend'):
            r,i,b=self.fixture()
            if extra=='document':r['document_id']=i['document_id']='wrong'
            if extra=='sha':r['candidate_sha256']=i['candidate']['sha256']='0'*64
            if extra=='size':r['candidate_size_bytes']=i['candidate']['size_bytes']=1
            if extra=='page':r['pages']=i['declared_page_count']=1
            if extra=='old_pair':b['module_sha256'],b['policy_sha256']=v._A06_PREDECESSOR
            if extra=='mixed_pair':b['policy_sha256']=v._A06_PREDECESSOR[1]
            if extra=='wrong_backend':r['qpdf_backend']='qpdf_job_c_api'
            with self.subTest(extra=extra),self.assertRaises((ValueError, KeyError)):self.verify(r,i,b)
if __name__=='__main__':unittest.main()
