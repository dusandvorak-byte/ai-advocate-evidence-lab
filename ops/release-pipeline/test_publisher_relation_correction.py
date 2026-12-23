"""Public-only unit fixtures: no provider calls, Git writes, or private docs."""
import ast,copy,hashlib,importlib.util,json,unittest
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[2]
def module(path,name):
 s=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
contract=module(ROOT/'ops/release-pipeline/publisher_capsule.py','contract')
rel=contract.relation_correction_module()
class Review(unittest.TestCase):
 def setUp(self):
  raw=(ROOT/'ops/release-pipeline/fixtures/relation-review-420.json').read_bytes()
  self.assertEqual(rel.digest(raw),rel.REVIEW_SHA)
  l=rel.load(raw);p=l['pins']
  self.assertEqual(l['scope']['append'],7);self.assertEqual(l['scope']['replace'],1)
  self.assertTrue(all(e['verbatim_quote'] and e['both_hosts_exact'] for x in l['proposals'] for e in x['evidence']))
  prior={}
  for x in l['proposals']:
   for e in x['evidence']:
    prior[e['id']]={'id':e['id'],'public':{'pdf':e['url'].split('cannainsider.eu/')[1],'sha256':e['sha256']},'user_title':'Synthetic'}
  for x in l['proposals']:
   src,dst=x['source_id'],x['target_id']
   sides=(x.get('source_direction',rel.OUT),x.get('target_direction',rel.IN))
   for key,side in zip((src,dst),sides):
    previous=prior[key].get('submission_side')
    self.assertTrue(previous is None or previous==side)
    prior[key]['submission_side']=side
  for x in l['proposals']:
   if x['operation']=='replace':
    prior[x['source_id']]['relations']=[x['prior_relation']]
  for n in range(rel.BASE_COUNT-len(prior)):
   k=f'doc-synthetic-{n}';prior[k]={'id':k,'user_title':'Synthetic'}
  self.prior={'documents':list(prior.values())}
  self.canon=rel.encode(self.prior);self.registry=b'{"synthetic":true}';self.slalom=b'{"synthetic":"unchanged"}'
  p.update(canonical_sha256=rel.digest(self.canon),api_sha256=rel.digest(self.registry),slalom_sha256=rel.digest(self.slalom))
  receipt={'status':'live_readback_verified','runtime_version':p['worker'],'target_sha':p['revision'],
      'baseline_sha':p['revision'],'changed_documents':0,'downloaded_pdfs':0,
      'hosts':[{'host':h,'registry_count':rel.BASE_COUNT} for h in rel.HOSTS]}
  state={**receipt,'runtime_snapshot_sha256':p['snapshot_sha256'],'registry_sha256':p['api_sha256']}
  self.receipt=rel.encode(receipt);p['receipt_sha256']=rel.digest(self.receipt)
  self.state=rel.encode(state);p['state_receipt_sha256']=rel.digest(self.state)
  self.ledger=rel.encode(l)
  self.pins=patch.multiple(rel,RECEIPT_SHA=rel.digest(self.receipt),REVIEW_SHA=rel.digest(self.ledger),STATE_RECEIPT_SHA=rel.digest(self.state))
  self.pins.start();self.addCleanup(self.pins.stop)
  self.cap=rel.capsule_for_review('1'*40,self.ledger,self.receipt)
 def target(self):
  old=rel.public_anchor(self.cap,self.registry,self.canon,self.ledger,self.receipt)
  return rel.corrected_registry(self.cap,self.prior,old,self.ledger,self.receipt)
 def test_exact_delta(self):
  target=self.target();old,new=rel.by_id(self.prior),rel.by_id(target)
  self.assertEqual(sum(old[k]!=new[k] for k in old),5)
  for k in old:
   a,b=dict(old[k]),dict(new[k]);a.pop('relations',None);b.pop('relations',None);self.assertEqual(a,b)
 def test_stale(self):
  with self.assertRaises(ValueError):rel.public_anchor(self.cap,self.registry,b'{}',self.ledger,self.receipt)
 def test_unsupported(self):
  cap=copy.deepcopy(self.cap);cap['relation_corrections']['corrections'][0]['operations'][0]['relation']['type']='unknown'
  with self.assertRaises(ValueError):rel.validate_preview_capsule(cap,self.ledger,self.receipt)
 def test_mixed(self):
  for key in ('recipient_corrections','date_corrections','web_assets','archive_restoration_v1'):
   with self.assertRaises(ValueError):rel.validate_preview_capsule({**self.cap,key:{}},self.ledger,self.receipt)
 def test_production_denial(self):
  raw=rel.encode(self.cap);auth=rel.encode({'schema_version':1,'authorization_scope':contract.SCOPE,'authorized':True,'authorized_target_sha':self.cap['source_sha'],'capsule_sha256':rel.digest(raw)})
  with self.assertRaises(ValueError):contract.verify_capsule(raw,auth)
  with self.assertRaises(ValueError):contract.verify_append(self.cap,self.prior,self.prior)
  with self.assertRaises(ValueError):contract.metadata_changes(self.cap)
 def test_classification_separates_review_and_publication(self):
  l=rel.load(self.ledger)
  out=rel.validate_classification(l,self.prior)
  self.assertEqual(len(out),8)
  for p in out:
   self.assertEqual(p['evidence_status'],'verified_source_page')
   self.assertEqual(p['owner_authorization_status'],'not_granted')
   self.assertEqual(p['publication_status'],'not_published_by_this_review')
   self.assertFalse(p['event_delivery_case_role_inference'])
  self.assertTrue(any(x['assertion_scope']=='participant_reference_not_court_filing_proof' for x in out))
 def test_classification_same_number_different_organ(self):
  l=rel.load(self.ledger);p=l['proposals'][0]
  prior=copy.deepcopy(self.prior)
  wrong=copy.deepcopy(rel.by_id(prior)[p['target_id']]);wrong['id']='doc-similar-other-organ'
  wrong['institution_id']='CZ-OTHER';wrong['public']['pdf']='documents/other.pdf'
  prior['documents'].append(wrong);p['target_id']=wrong['id'];p['canonical_relation']['target_id']=wrong['id']
  with self.assertRaises(ValueError):rel.validate_classification(l,prior)
 def test_classification_citation_not_response(self):
  l=rel.load(self.ledger);l['proposals'][2]['semantic_v11']='responds_to'
  with self.assertRaises(ValueError):rel.validate_classification(l,self.prior)
 def test_classification_challenge_existing_enum(self):
  l=rel.load(self.ledger);l['proposals'][6]['canonical_relation']['type']='challenges'
  with self.assertRaises(ValueError):rel.validate_classification(l,self.prior)
 def test_classification_direction_drift(self):
  raw=copy.deepcopy(self.prior);l=rel.load(self.ledger)
  rel.by_id(raw)[l['proposals'][4]['source_id']]['submission_side']=rel.OUT
  with self.assertRaises(ValueError):rel.corrected_registry(self.cap,raw,self.prior,self.ledger,self.receipt)
 def test_classification_no_delivery_inference(self):
  l=rel.load(self.ledger);target=self.target()
  rel.by_id(target)[l['proposals'][0]['source_id']]['delivered_date']='2026-11-06'
  with self.assertRaises(ValueError):rel.verify_exact_delta(self.cap,self.prior,target,self.prior,self.ledger,self.receipt)
 def test_classification_no_case_membership_inference(self):
  l=rel.load(self.ledger);target=self.target()
  rel.by_id(target)[l['proposals'][2]['source_id']]['case_ids']=['synthetic-case']
  with self.assertRaises(ValueError):rel.verify_exact_delta(self.cap,self.prior,target,self.prior,self.ledger,self.receipt)
 def test_classification_multiple_references_exact_id_only(self):
  l=rel.load(self.ledger);raw=copy.deepcopy(self.prior);p=l['proposals'][0]
  r=rel.by_id(raw);other=r['doc-synthetic-0']
  r[p['target_id']]['reference']=other['reference']='same-number'
  target=rel.corrected_registry(self.cap,raw,self.prior,self.ledger,self.receipt)
  self.assertNotIn(other['id'],[x['target_id'] for x in rel.by_id(target)[p['source_id']]['relations']])
 def test_classification_inverse_duplication(self):
  l=rel.load(self.ledger);raw=copy.deepcopy(self.prior);p=l['proposals'][0]
  rel.by_id(raw)[p['target_id']]['relations']=[{'type':'reacts_to','target_id':p['source_id']}]
  with self.assertRaises(ValueError):rel.corrected_registry(self.cap,raw,self.prior,self.ledger,self.receipt)
 def test_classification_missing_pdf(self):
  l=rel.load(self.ledger);raw=copy.deepcopy(self.prior);p=l['proposals'][0]
  rel.by_id(raw)[p['source_id']]['public']['pdf']=None
  with self.assertRaises(ValueError):rel.validate_classification(l,self.prior,raw)
 def test_classification_ocr_alone_not_verified(self):
  l=rel.load(self.ledger);p=next(x for x in l['proposals'] if x['proposal_id']=='REL-02')
  p['evidence'][0]['quote_status']='OCR_ONLY'
  with self.assertRaises(ValueError):rel.validate_classification(l,self.prior)
 def test_classification_conflicting_relation(self):
  l=rel.load(self.ledger);raw=copy.deepcopy(self.prior);p=l['proposals'][0]
  rel.by_id(raw)[p['source_id']]['relations']=[{'type':'souvisi','target_id':p['target_id']}]
  with self.assertRaises(ValueError):rel.corrected_registry(self.cap,raw,self.prior,self.ledger,self.receipt)
 def test_classification_review_not_published(self):
  l=rel.load(self.ledger);l['proposals'][0]['authorization']='PUBLISHED'
  with self.assertRaises(ValueError):rel.validate_classification(l,self.prior)
 def test_exact_state_receipt_chain(self):
  self.assertEqual(rel.validate_state_receipt(self.ledger,self.receipt,self.state)['target_sha'],self.cap['prior_release_sha'])
  with self.assertRaises(ValueError):rel.validate_state_receipt(self.ledger,self.receipt,self.state+b' ')
 def test_workflow_readonly(self):
  text=(ROOT/'.github/workflows/cannainsider-publish.yml').read_text()
  block=text.split('\n  relation-review:\n')[1].split('\n  capture-config:\n')[0]
  self.assertIn("inputs.operation == 'relation_review_readonly'",block)
  self.assertIn('contents: read',block);self.assertIn('actions: read',block)
  self.assertNotIn('contents: write',block);self.assertNotIn('actions: write',block)
  self.assertIn('a.run_relation_review_readonly(',block)
  self.assertIn('relation-readonly-proof.json',block)
  self.assertNotIn('recipient_context',block)
  for forbidden in ('--activate','--prepare-version','--create-revision','r2 object '+'put','--execute'):
   self.assertNotIn(forbidden,block)
  for job in ('verify-release','recover-production','capture-config','prove-orphan'):
   begin=text.split('\n  '+job+':\n')[1].split('\n    needs:')[0]
   self.assertNotIn('relation_review_readonly',begin)
  src=(ROOT/'cannainsider3/activate-public-mirror.py').read_text()
  funcs={node.name:ast.get_source_segment(src,node) for node in ast.parse(src).body if isinstance(node,ast.FunctionDef)}
  proof=funcs['capture_relation_review_proof_inputs'];run=funcs['run_relation_review_readonly']
  self.assertIn('query(RECIPIENT_D1_READ)',proof)
  self.assertIn('seal_relation_review_proof',proof)
  self.assertIn('receipt_for(relation.RECEIPT_RUN,evidence=True)',run)
  self.assertIn('receipt_for(relation.STATE_RECEIPT_RUN,evidence=True)',run)
  self.assertIn('validate_state_receipt(ledger,prior,state)',run)
  self.assertIn('production_authority',run)
  for forbidden in ('cf_version_api','cf_d1_query','recipient_compare_and_switch','prepare_recipient_inactive','git push'):
   self.assertNotIn(forbidden,proof+run)
if __name__=='__main__':unittest.main(verbosity=2)
