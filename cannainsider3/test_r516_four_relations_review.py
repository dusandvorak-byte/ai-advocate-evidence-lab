"""Synthetic unit tests only; protected runner is the only D1 proof.
Optional --actual uses exact saved public #604 inputs to test review projection.
"""
import copy, importlib.util, json, os, sys, unittest
from pathlib import Path
HERE=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('r516',HERE/'r516-four-relations-review.py');r=importlib.util.module_from_spec(spec);spec.loader.exec_module(r)
LEDGER=(HERE.parent/r.LEDGER).read_bytes();L=r.load(LEDGER)

def fixture():
    docs=[]
    for p in L['proposals']:
        for k,w,c in zip((p['source_id'],p['target_id']),p['evidence'],p['changes']):
            source=k==p['source_id'];docs.append({'id':k,'submission_side':r.OUT if source else r.INC,'document_type':'user_submission' if source else 'state_record','public':{'pdf':w['url'][len(r.HOSTS[0])+1:],'sha256':w['sha256']},c['field']:copy.deepcopy(c['before'])})
    docs.extend({'id':f'doc-fixture-{i}','public':{'pdf':None,'sha256':None},'unrelated':i} for i in range(508))
    return {'documents':docs,'unrelated_root':42}

class ReviewTests(unittest.TestCase):
    def setUp(self):self.old=fixture();self.pub=copy.deepcopy(self.old)
    def run_projection(self,raw=LEDGER):return r.reviewed_projection(self.old,self.pub,raw)
    def test_exact_delta(self):
        before=copy.deepcopy(self.old);new,ids=self.run_projection();self.assertEqual(self.old,before);self.assertEqual(len(ids),8);self.assertEqual(sum(a!=b for a,b in zip(before['documents'],new['documents'])),8);self.assertEqual([x['public'] for x in new['documents']],[x['public'] for x in before['documents']]);self.assertEqual(new['unrelated_root'],42)
    def test_changed_ledger(self):
        with self.assertRaises(ValueError):self.run_projection(LEDGER+b' ')
    def test_missing_row(self):
        self.old['documents'].pop()
        with self.assertRaises(ValueError):self.run_projection()
    def test_repeated_id(self):
        self.old['documents'][-1]['id']=self.old['documents'][0]['id']
        with self.assertRaises(ValueError):self.run_projection()
    def test_wrong_hash(self):
        self.old['documents'][0]['public']['sha256']='f'*64
        with self.assertRaises(ValueError):self.run_projection()
    def test_wrong_path(self):
        self.old['documents'][0]['public']['pdf']='documents/other.pdf'
        with self.assertRaises(ValueError):self.run_projection()
    def test_direction(self):
        self.old['documents'][0]['submission_side']=r.INC
        with self.assertRaises(ValueError):self.run_projection()
    def test_document_type(self):
        self.old['documents'][1]['document_type']='user_submission'
        with self.assertRaises(ValueError):self.run_projection()
    def test_duplicate_inverse(self):
        self.old['documents'][1]['relations']=[{'type':'reakce_na','target_id':self.old['documents'][0]['id']}];self.pub=copy.deepcopy(self.old)
        with self.assertRaises(ValueError):self.run_projection()
    def test_stale_existing(self):
        self.old['documents'][1]['godot_relation_evidence_v1']=[]
        with self.assertRaises(ValueError):self.run_projection()
    def test_raw_public_order(self):
        self.pub['documents'].reverse()
        with self.assertRaises(ValueError):self.run_projection()
    def test_nonfinite_json(self):
        with self.assertRaises(ValueError):r.load(b'{"x":NaN}')
    def test_duplicate_json(self):
        with self.assertRaises(ValueError):r.load(b'{"x":1,"x":2}')
    def test_protected_env_negative(self):
        with self.assertRaises(ValueError):r.check_env({})
    def test_protected_env_exact(self):
        head='f'*40;env={'AUTH_SHA':head,'GITHUB_SHA':head,'GITHUB_ACTIONS':'true','GITHUB_REPOSITORY':r.REPO,'GITHUB_REF':'refs/heads/main','GITHUB_EVENT_NAME':'workflow_dispatch','GITHUB_JOB':'relation-review','PUBLISH_OPERATION':'relation_review_readonly','PRIOR_RECEIPT_RUN':str(r.PRIOR_RUN),'PRIOR_RECEIPT_SHA':r.PRIOR_RECEIPT_SHA,'RELATION_REVIEW_SHA':r.LEDGER_SHA,'RELATION_CAPSULE_SHA':r.sha(r.enc(r.descriptor(head))),'GITHUB_RUN_ID':'1','GITHUB_RUN_ATTEMPT':'1'}
        self.assertEqual(r.check_env(env),head)
        for k in env:
            bad={**env,k:'wrong'}
            with self.subTest(field=k),self.assertRaises(ValueError):r.check_env(bad)
    def test_manifest_wrong(self):
        new,ids=self.run_projection()
        with self.assertRaises(ValueError):r.manifest_projection(self.old,new,b'{}',ids)
    def test_public_mismatch(self):
        with self.assertRaises(ValueError):r.validate_public({})
    def test_receipt_malformed(self):
        with self.assertRaises(ValueError):r.protected_review(receipt_raw=b'{}',manifest_raw=b'{}',prior_row={},public={},ledger_raw=LEDGER)

if __name__=='__main__':
    if len(sys.argv)==2 and sys.argv[1]=='--actual':
        p=HERE.parents[2]/'batch-final/B10-V2/final'; ev=HERE.parents[1]
        mapping={'release':'api_release','registry':'api_registry','canonical':'data_documents-2026.json','slalom':'data_justice-slalom.json'}
        # Actual public #604 both-host saved bytes: institutions independently rechecked both hosts.
        public={h:{k:(p/(h[8:]+'-'+name)).read_bytes() for k,name in mapping.items()} for h in r.HOSTS}
        for v in public.values():v['institutions']=(ev/'institutions.json').read_bytes()
        old=r.validate_public(public);new,changed=r.reviewed_projection(old,old,LEDGER)
        assert new==json.loads((ev/'candidate-four-local.json').read_bytes())
        manifest,retained=r.manifest_projection(old,new,(p/'legacy-public-mirror.json').read_bytes(),changed)
        print(json.dumps({'actual_public_readback_projection':'PASS','canonical_rows':len(old['documents']),'changed_rows':len(changed),'unchanged_rows':508,'all_pdf_fields_preserved':True,'candidate_public_canonical_sha256':r.sha(r.enc(new)),'candidate_retained_manifest_sha256':r.sha(manifest),'candidate_retained_manifest_bytes':len(manifest),'retained_changed_rows':len(retained),'protected_d1_check':'NOT_RUN','production_authority':False},indent=2))
    else:unittest.main(verbosity=2)
