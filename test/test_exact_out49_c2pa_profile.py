"""Code-only regression of the exact profile; no private document is included."""
import copy
import hashlib
import io
import json
from pathlib import Path
import runpy
import tempfile
import unittest
from pypdf import PdfReader, PdfWriter
from pypdf.generic import NameObject, DictionaryObject

ROOT=Path(__file__).resolve().parents[1]
MODULE=runpy.run_path(str(ROOT/'ops/release-pipeline/private_pdf_preflight.py'))
ADAPTER=runpy.run_path(str(ROOT/'ops/release-pipeline/verify_bound_preflight.py'))
POLICY=ROOT/'ops/release-pipeline/private-pdf-policy-publisher-bound.json'
def encode(x):return json.dumps(x,sort_keys=True).encode()
def sha(x):return hashlib.sha256(x).hexdigest()

NAV = {'c2pa_context_review_required': True,
 'c2pa_external_validator_report_sha256_required': '61118352b5d648a6f4ea5de1f0ee08e19649348fb44e14a9db7597e4342520b6',
 'c2pa_signature_and_revocation_review_required': True,
 'c2pa_trusted_signing_time_asserted': False,
 'https_links': 0,
 'outline_entries': 10,
 'raw_pdf_action_checks': 0,
 'raw_pdf_action_checks_completed': True,
 'raw_pdf_references': 220,
 'signature_fields': 0,
 'signature_objects': [],
 'signature_trust_review_required': True,
 'signature_widgets': 0,
 'signed_values': 0,
 'uri_context_review_required': False,
 'verified_c2pa_asset_sha256': 'de3f3d767b3642c67fcfde37e867cee1b53b6453bbda0dcfb3edf4df0d212bd5',
 'verified_c2pa_attachment_count': 1,
 'verified_c2pa_historical_graph_sha256': '1d9bd2920ed83423dbe77f8aa6afd5bc3cac4f1294b840531c9cf4f3f3596fb4',
 'verified_c2pa_internal_destination': True,
 'verified_c2pa_jumbf_boxes': 22,
 'verified_c2pa_manifest_bytes': 24296,
 'verified_c2pa_manifest_sha256': 'bb906625f11c912c3f838da443a0b7cb11952df836d8febf9424f16730a18402',
 'verified_c2pa_native_info_projection_omits': ['author',
                                                'creationDate',
                                                'creator',
                                                'producer',
                                                'title'],
 'verified_c2pa_native_metadata_equal': False,
 'verified_c2pa_old_objects_equal': 217,
 'verified_c2pa_page_content_equal': 5,
 'verified_c2pa_prefix_sha256': 'b299d071e476bc7ea3771eb5c88dff93ad6c78e79149ba78d932d8e9d386c22b',
 'verified_c2pa_raw_info_xmp_equal': True}
class TestExactC2PA(unittest.TestCase):
    def make_pdf(self, attachment=False, action=False):
        w=PdfWriter()
        w.add_blank_page(72,72)
        if attachment:w.add_attachment('Content Credentials',b'ordinary attachment')
        if action:w._root_object[NameObject('/OpenAction')]=DictionaryObject({NameObject('/S'):NameObject('/Launch')})
        out=io.BytesIO();w.write(out);return out.getvalue()
    def test_generic_attachment_and_action_are_not_exempt(self):
        for attachment,action in [(True,False),(False,True)]:
            data=self.make_pdf(attachment,action)
            with tempfile.TemporaryDirectory() as d:
                p=Path(d)/'synthetic.pdf';p.write_bytes(data)
                with self.assertRaises(Exception):
                    MODULE['inspect_structure'](p,expected_sha=sha(data),expected_size=len(data),declared_pages=1,policy_sha=sha(POLICY.read_bytes()),policy_path=POLICY,publisher_poppler_free=True)
    def test_exact_identity_cannot_be_forged(self):
        data=self.make_pdf(False,True)
        proof={'profile':MODULE['C2PA_OUT49_PROFILE'],'sha256':MODULE['C2PA_OUT49_SHA'],'prefix_sha256':MODULE['C2PA_OUT49_PREFIX_SHA']}
        r=PdfReader(io.BytesIO(data),strict=True)
        for f in (lambda:MODULE['c2pa_validate_graph'](data,{}),lambda:MODULE['check_raw_pdf_actions'](r,1000,verified_c2pa_proof=proof)):
            with self.assertRaises(Exception):f()
    def test_malformed_jumbf_and_qpdf_inventory_fail(self):
        for v in (b'',b'\x00\x00\x00\x01jumb',b'\x00\x00\x00\x08jumb',b'\x00\x00\x00\x10jumb'):
            with self.assertRaises(Exception):MODULE['c2pa_jumbf_boxes'](v)
        for inv in ({},{'version':2,'attachments':{}},{'version':2,'attachments':{'Content Credentials':{}}}):
            with self.assertRaises(Exception):MODULE['c2pa_check_attachments'](inv)
    def fixture(self):
        b={'schema':'cannainsider-publisher-runtime-binding-v1','backend':'qpdf-pypdf-pymupdf-poppler-free-v1','image':'pinned','module_sha256':'m','policy_sha256':'p'}
        i={'schema':'cannainsider-private-cloud-intake-v1','status':'intake_bytes_verified','connector_snapshot_match':True,'materialized_bytes_verified':True,'publication_authorized':False,'published':False,'document_id':'OUT-49','declared_page_count':5,'candidate':{'sha256':MODULE['C2PA_OUT49_SHA'],'size_bytes':125162,'revision_id':'fixture'}}
        r={'schema':'cannainsider-cloud-simple-pdf-preflight-v1','status':'development_preflight_completed','development_candidate':True,'contextual_review_required':True,'policy_authenticated':False,'publication_authorized':False,'published':False,'document_id':'OUT-49','candidate_sha256':i['candidate']['sha256'],'candidate_size_bytes':125162,'source_revision_id':'fixture','pages':5,'policy_sha256':'p','revision_profile':MODULE['C2PA_OUT49_PROFILE'],'checks':['qpdf_check','pypdf_strict','pymupdf_no_repair','qpdf_pypdf_text_and_structure_bound','sealed_exact_bytes'],'publisher_runtime_binding':{'schema':'cannainsider-publisher-bound-structural-evidence-v1','binding_sha256':sha(encode(b)),'image':'pinned','local_image_id':'c','module_sha256':'m','intake_sha256':sha(encode(i)),'backend':b['backend'],'production_ready':False,'publication_authorized':False},'navigation':copy.deepcopy(NAV)}
        return r,i,b
    def verify(self,r,i,b):
        rr,ii,bb=map(encode,(r,i,b))
        return ADAPTER['check_receipt'](rr,ii,receipt_sha256=sha(rr),intake_sha256=sha(ii),binding_raw=bb,binding_sha256=sha(bb),config_sha256='c')
    def test_adapter_positive_is_not_authorization(self):
        result=self.verify(*self.fixture())
        self.assertTrue(result['signature_trust_review_required'])
        self.assertTrue(result['c2pa_signature_and_revocation_review_required'])
        self.assertTrue(result['c2pa_context_review_required'])
        self.assertFalse(result['c2pa_trusted_signing_time_asserted'])
        self.assertFalse(result['production_ready'])
        self.assertFalse(result['publication_authorized'])
    def test_adapter_rejects_all_profile_marker_changes(self):
        for key,value in NAV.items():
            if not key.startswith(('verified_c2pa_','c2pa_')) and key not in ('signature_trust_review_required','uri_context_review_required','raw_pdf_action_checks','raw_pdf_references','signature_objects','signature_fields','signed_values','signature_widgets','https_links','outline_entries'):continue
            for mutation in ('missing','wrong'):
                r,i,b=self.fixture()
                if mutation=='missing':del r['navigation'][key]
                else:r['navigation'][key]=None
                with self.subTest(key=key,mutation=mutation),self.assertRaises((ValueError,KeyError)):self.verify(r,i,b)
        r,i,b=self.fixture();r['navigation']['c2pa_unknown']=True
        with self.assertRaises(ValueError):self.verify(r,i,b)
    def test_adapter_rejects_generic_downgrade(self):
        r,i,b=self.fixture();r['revision_profile']='ordinary_single_revision'
        r['navigation']={k:v for k,v in NAV.items() if not k.startswith(('verified_c2pa_','c2pa_'))}
        with self.assertRaises(ValueError):self.verify(r,i,b)
if __name__=='__main__':unittest.main()
