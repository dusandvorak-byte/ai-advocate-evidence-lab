"""Synthetic ordinary mailto profile regressions; no private documents needed."""
import io, unittest, tempfile, subprocess, sys, shutil, json
from pathlib import Path
import pymupdf as fitz
from pypdf import PdfReader, PdfWriter
from pypdf.generic import ArrayObject,DictionaryObject,NameObject,NumberObject,TextStringObject
import test_private_pdf_a06_mailto as helper
m,v,sha,ROOT=helper.m,helper.v,helper.sha,helper.ROOT

def sample(uri='mailto:synthetic@example.test',mutation=None):
    w=PdfWriter();page=w.add_blank_page(200,200)
    a=DictionaryObject({NameObject('/S'):NameObject('/URI'),NameObject('/URI'):TextStringObject(uri)})
    link=DictionaryObject({NameObject('/Type'):NameObject('/Annot'),NameObject('/Subtype'):NameObject('/Link'),NameObject('/A'):a,NameObject('/Rect'):ArrayObject([NumberObject(x) for x in (10,10,40,40)])})
    ref=w._add_object(link);page[NameObject('/Annots')]=ArrayObject([ref]);
    if mutation=='chain':a[NameObject('/Next')]=DictionaryObject()
    if mutation=='show_map':a[NameObject('/IsMap')]=NumberObject(1)
    if mutation=='hidden':link[NameObject('/F')]=NumberObject(2)
    if mutation=='duplicate':page['/Annots'].append(ref)
    if mutation=='foreign_ref':w._root_object[NameObject('/Other')]=ref
    if mutation=='invisible':link[NameObject('/Rect')]=ArrayObject([NumberObject(x) for x in (201,201,240,240)])
    if mutation=='hidden_action':w._add_object(DictionaryObject({NameObject('/S'):NameObject('/URI'),NameObject('/URI'):TextStringObject(uri)}))
    if mutation=='automatic':w._root_object[NameObject('/OpenAction')]=DictionaryObject({NameObject('/S'):NameObject('/URI'),NameObject('/URI'):TextStringObject(uri)})
    if mutation=='indirect_action':link[NameObject('/A')]=w._add_object(a)
    if mutation=='structparent':link[NameObject('/StructParent')]=NumberObject(1)
    b=io.BytesIO();w.write(b);return b.getvalue()

def check(raw,other=None):
    reader=PdfReader(io.BytesIO(raw),strict=True)
    r=m.check_raw_pdf_actions(reader,1000,allow_ordinary_mailto=True)
    with fitz.open(stream=other or raw,filetype='pdf') as d:n=m.check_navigation(d,allow_ordinary_mailto=True)
    if r.get('ordinary_mailto_raw_links')!=n.get('ordinary_mailto_links') or r.get('ordinary_mailto_raw_link_set_sha256')!=n.get('ordinary_mailto_link_set_sha256'):
        raise ValueError('raw/native mismatch')
    return {**r,**n}

class Ordinary(unittest.TestCase):
    def test_strict_positive_no_address_in_result(self):
        x=check(sample());self.assertEqual(x['ordinary_mailto_links'],1);self.assertTrue(x['uri_context_review_required']);self.assertNotIn('synthetic@example.test',str(x))
    def test_uri_shape_rejected(self):
        for uri in ['mailto:a@example.test?subject=foo','mailto:a@example.test?','mailto:a@example.test#','mailto:a%40example.test','mailto:a@example.test,b@example.test','mailto:a@example.test;foo','mailto://a@example.test','mailto:a@example.test%0d%0a','mailto:a..b@example.test','mailto:a@-example.test','mailto:a@example..test','mailto:a@localhost','MAILTO:a@example.test']:
            with self.subTest(uri=uri),self.assertRaises(ValueError):m._ordinary_bare_mailto(uri)
    def test_hidden_and_copy_negatives(self):
        for mut in ['chain','show_map','hidden','duplicate','foreign_ref','invisible','hidden_action','automatic','indirect_action','structparent']:
            with self.subTest(mutation=mut),self.assertRaises(ValueError):check(sample(mutation=mut))
    def test_raw_native_digest_difference(self):
        with self.assertRaisesRegex(ValueError,'raw/native'):check(sample(),sample('mailto:other@example.test'))
    def test_plain_https_not_mailto(self):
        x=check(sample('https://example.test/'));self.assertNotIn('ordinary_mailto_links',x);self.assertEqual(x['https_links'],1)
    def test_mixed_and_non_single_revisions_rejected(self):
        raw=sample();r=PdfReader(io.BytesIO(raw),strict=True)
        with self.assertRaisesRegex(ValueError,'cannot be combined'):m.check_raw_pdf_actions(r,1000,allow_ordinary_mailto=True,allow_a06_uri=True)
        with fitz.open(stream=raw,filetype='pdf') as d, self.assertRaisesRegex(ValueError,'cannot be combined'):m.check_navigation(d,allow_ordinary_mailto=True,allow_a06_uri=True)
        r.trailer[NameObject('/Prev')]=NumberObject(100)
        with self.assertRaisesRegex(ValueError,'single revision'):m.check_raw_pdf_actions(r,1000,allow_ordinary_mailto=True)
    @unittest.skipUnless(shutil.which('qpdf'),'Requires QPDF CLI')
    def test_actual_entrypoint_synthetic(self):
        policy=ROOT/'private-pdf-policy-publisher-bound.json';policy_sha=sha(policy.read_bytes())
        with tempfile.TemporaryDirectory() as tmp:
            tmp=Path(tmp)
            for i,(uri,mutation,expected) in enumerate([('mailto:synthetic@example.test',None,0),('https://example.test/',None,0),('http://example.test/',None,2),('mailto:synthetic@example.test?subject=x',None,2),('mailto:synthetic@example.test','structparent',2),('mailto:synthetic@example.test','chain',2),('mailto:synthetic@example.test','hidden_action',2)]):
                with self.subTest(uri=uri,mutation=mutation):
                    raw=sample(uri,mutation);pdf=tmp/f'{i}.pdf';pdf.write_bytes(raw)
                    intake=tmp/f'{i}.json';intake.write_text(json.dumps({'schema':'cannainsider-private-cloud-intake-v1','status':'intake_bytes_verified','materialized_bytes_verified':True,'connector_snapshot_match':True,'candidate':{'sha256':sha(raw),'size_bytes':len(raw),'revision_id':'SYNTHETIC'},'declared_page_count':1,'document_id':'SYNTHETIC'}))
                    out=tmp/f'{i}-out.json';p=subprocess.run([sys.executable,str(ROOT/'private_pdf_preflight.py'),'--pdf',str(pdf),'--intake',str(intake),'--policy',str(policy),'--policy-sha256',policy_sha,'--publisher-poppler-free','--output',str(out)],capture_output=True,timeout=45)
                    self.assertEqual(p.returncode,expected,p.stderr.decode(errors='replace'));self.assertEqual(out.exists(),expected==0)
                    if expected==0:
                        evidence=json.loads(out.read_bytes());self.assertFalse(evidence['published']);self.assertFalse(evidence['publication_authorized'])
                        self.assertEqual(evidence['navigation'].get('ordinary_mailto_links',0),int(uri.startswith('mailto:')))

class OrdinaryReceipt(unittest.TestCase):
    def fixture(self):
        r,i,b=helper.Receipt().fixture();r['document_id']=i['document_id']='SYNTHETIC';r['candidate_sha256']=i['candidate']['sha256']='1'*64;r['revision_profile']=m.ORDINARY_MAILTO_PROFILE;n=r['navigation'];n.pop('exact_a06_uri_profile');n.pop('reviewed_legacy_uri_links');n.update({'ordinary_mailto_profile':m.ORDINARY_MAILTO_PROFILE,'ordinary_mailto_links':1,'ordinary_mailto_raw_links':1,'ordinary_mailto_link_set_sha256':'2'*64,'ordinary_mailto_raw_link_set_sha256':'2'*64,'raw_pdf_action_checks':2,'raw_pdf_references':5});return r,i,b
    def test_ordinary_receipt_compatible_but_not_authorized(self):
        o=helper.Receipt().verify(*self.fixture());self.assertTrue(o['uri_context_review_required']);self.assertFalse(o['publication_authorized'])
    def test_ordinary_receipt_fail_closed(self):
        for mutation in ('mixed','hybrid','count','digest','malformed_digest','old_runtime','signature','not_context','missing_marker','missing_all_markers'):
            r,i,b=self.fixture();n=r['navigation']
            if mutation=='mixed':n['exact_a06_uri_profile']=m.A06_URI_PROFILE
            if mutation=='hybrid':r['revision_profile']='hybrid_xref_candidate'
            if mutation=='count':n['ordinary_mailto_raw_links']=2
            if mutation=='digest':n['ordinary_mailto_raw_link_set_sha256']='3'*64
            if mutation=='malformed_digest':n['ordinary_mailto_raw_link_set_sha256']=n['ordinary_mailto_link_set_sha256']='not-sha'
            if mutation=='old_runtime':b['module_sha256'],b['policy_sha256']=v._A06_PREDECESSOR
            if mutation=='signature':n['signature_fields']=1;n['signature_trust_review_required']=True
            if mutation=='not_context':n['uri_context_review_required']=False
            if mutation=='missing_marker':n.pop('ordinary_mailto_profile')
            if mutation=='missing_all_markers':
                for key in list(n):
                    if key.startswith('ordinary_mailto_'):n.pop(key)
            with self.subTest(mutation=mutation),self.assertRaises((ValueError,KeyError)):helper.Receipt().verify(r,i,b)
if __name__=='__main__':unittest.main()
