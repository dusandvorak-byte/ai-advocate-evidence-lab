import copy, json, pathlib, unittest
from unittest.mock import patch
import publisher_r498_review as r
from test_sp03_protected_review import TestProtectedReview
def record(i):
    return {'id':f'doc-{i}','document_type':'state_record','submission_side':r.INC,'issue_date':'2026-07-01',
      'relations':[],'public':{'pdf':f'documents/{i}.pdf','sha256':'a'*64,'source_public_page_count':2}}
def fixture():
    return {'schema_version':1,'documents':[record(i) for i in range(498)]}
class ReviewTests(unittest.TestCase):
    def test_exact_pins_required(self):
        for stage in ('core','citation','bad'):
            with self.assertRaises(ValueError):r.relation_projection(fixture(),b'{}',stage)
        with self.assertRaises(ValueError):r.purpose_projection(fixture(),b'{}')
    def test_reject_duplicate_json(self):
        with self.assertRaises(ValueError):r.load(b'{"x":1,"x":2}')
    def test_root_order_and_unrelated_immutable(self):
        x=fixture();y=copy.deepcopy(x);y['documents'][0]['relations'].append({'type':'navazuje_na','target_id':'doc-1'})
        r.require_delta(x,y,{'doc-0'},{'relations'})
        for kind in ('root','reorder','pdf','unrelated','wrong-field'):
            z=copy.deepcopy(y)
            if kind=='root':z['another']=1
            if kind=='reorder':z['documents'].reverse()
            if kind=='pdf':z['documents'][0]['public']['sha256']='b'*64
            if kind=='unrelated':z['documents'][1]['relations']=[{'type':'navazuje_na','target_id':'doc-2'}]
            if kind=='wrong-field':z['documents'][0]['issue_date']='2026-07-02'
            with self.assertRaises(ValueError):r.require_delta(x,z,{'doc-0'},{'relations'})
    def test_manifest_has_only_canonical_allowed_change(self):
        x=fixture();y=copy.deepcopy(x);y['documents'][0]['relations'].append({'type':'navazuje_na','target_id':'doc-1'})
        m={'schema_version':1,'documents':[{'object_key':f'object-{i}','size':i+1,'canonical':copy.deepcopy(x['documents'][i])} for i in range(105)]}
        raw=(json.dumps(m,ensure_ascii=False,indent=2)+'\n').encode()
        with patch.object(r,'PRIOR_MANIFEST_SHA',r.sha(raw)):
            b,n=r.manifest_projection(x,y,raw,{'doc-0'});out=r.load(b);self.assertEqual(n,1)
            self.assertEqual(out['documents'][0]['canonical']['relations'],y['documents'][0]['relations']);self.assertEqual(out['documents'][1:],m['documents'][1:])
            z=copy.deepcopy(y);z['documents'][0]['public']['sha256']='b'*64
            with self.assertRaises(ValueError):r.manifest_projection(x,z,raw,{'doc-0'})
            z=copy.deepcopy(x);z['documents'][0]['issue_date']='2026-08-01'
            with self.assertRaises(ValueError):r.manifest_projection(z,y,raw,{'doc-0'})
    def test_endpoint_fails_stale_pdf_and_pages(self):
        d=record(0);p={'id':d['id'],'pdf':d['public']['pdf'],'sha256':d['public']['sha256'],'pages':2,'submission_side':d['submission_side'],'document_type':d['document_type'],'issue_date':d['issue_date']}
        r.check_endpoint(d,p)
        for k,v in [('sha256','b'*64),('pdf','documents/other.pdf'),('pages',1),('submission_side',r.OUT),('issue_date','2026-08-01')]:
            q={**p,k:v}
            with self.assertRaises(ValueError):r.check_endpoint(d,q)
    def test_sp03_identity_hold_denies_relation_endpoint_even_with_exact_pdf(self):
        d=record(0);p={'id':d['id'],'pdf':d['public']['pdf'],'sha256':d['public']['sha256'],'pages':2,'submission_side':d['submission_side'],'document_type':d['document_type'],'issue_date':d['issue_date']}
        r.check_endpoint(d,p)
        for value in (None,{}, {'status':'HOLD_SOURCE_IDENTITY_MISMATCH'}):
            held=copy.deepcopy(d);held['source_identity_review_v1']=value
            with self.assertRaisesRegex(ValueError,'identity HOLD'):r.check_endpoint(held,p)
    def test_protected_rejects_unpinned_receipt(self):
        with self.assertRaises(ValueError):r.protected_review(receipt_raw=b'{}',manifest_raw=b'{}',prior_row={},public={},core=b'{}',purpose=b'{}')
if __name__=='__main__':unittest.main()
