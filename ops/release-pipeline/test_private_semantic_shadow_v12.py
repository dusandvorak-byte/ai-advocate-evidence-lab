"""Synthetic trust mocks only. Never a real protected reviewer/authorization."""
import copy,importlib.util,pathlib,unittest
import private_semantic_shadow_v12 as v12
ROOT=pathlib.Path(__file__).resolve().parents[2]
spec=importlib.util.spec_from_file_location('adapter',ROOT/'scripts/private-drive-intake-adapter.py');adapter=importlib.util.module_from_spec(spec);spec.loader.exec_module(adapter)
class ShadowTests(unittest.TestCase):
 def setUp(self):
  # Nine synthetic negative controls, NOT the unavailable 47-claim author fixture.
  self.entries=[{'id':f'NEG-FIXTURE-{i:02}','claim_kind':'relation','code':'context_related_document','source':{'kind':'document','id':'a'},'target':{'kind':'document','id':'b'},'review_state':'HOLD','reviewer':'draft-not-independent','evidence':[{'page':i,'sha256':'a'*64,'locator':'synthetic'}],'production_authorized':False,'owner_approval':None} for i in range(1,10)]
  self.entries.append({'id':'POS-FIXTURE','claim_kind':'purpose','code':'synthetic-purpose','review_state':'SOURCE_REVIEWED','reviewer':'draft-not-independent','evidence':[],'production_authorized':False,'owner_approval':None});self.raw={'canonical_raw':b'{"documents":[]}','validator_raw':b'# pinned synthetic structural fixture','vocabulary_raw':b'{}','schema_raw':b'{}'}
  self.anchor={k:v12.sha(self.raw[f]) for f,k in [('canonical_raw','canonical_sha256'),('validator_raw','validator_sha256'),('vocabulary_raw','vocabulary_sha256'),('schema_raw','schema_sha256')]};self.anchor.update(worker_version='aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa',runtime_revision='b'*40,snapshot_sha256='c'*64)
  for x in self.entries:x.update(canonical_sha256=self.anchor['canonical_sha256'],runtime_revision=self.anchor['runtime_revision'])
  self.bundle={'schema':'spisovna-review-claims/v1.1','production_authorized':False,'owner_approval':None,'entries':self.entries};self.bundle_raw=v12.seal(self.bundle);self.authority_raw=v12.seal({'schema':'spisovna-independent-reviewer-authority/v1.2','reviewer_id':'synthetic-independent','anchor':self.anchor,'role':'independent_source_review','independent_from_claim_author':True,'mode':'fixture_only','production_authorized':False});self.authority={'reviewer_id':'synthetic-independent','authority_sha256':v12.sha(self.authority_raw),'role':'independent_source_review','independent_from_claim_author':True,'mode':'fixture_only'};self.receipts={};led=[]
  for e in self.entries:
   h=v12.sha(v12.seal(e));d='SOURCE_REVIEWED' if e['id']=='POS-FIXTURE' else 'HOLD';r={'schema':'spisovna-independent-claim-decision/v1.2','id':e['id'],'claim_sha256':h,'anchor':self.anchor,'disposition':d,'reviewer_id':'synthetic-independent','authority_sha256':self.authority['authority_sha256'],'decision_scope':'private_evidence_meaning_review_only','production_authorized':False};raw=v12.seal(r);self.receipts[e['id']]=raw;led.append({'id':e['id'],'claim_sha256':h,'disposition':d,'reviewer_id':'synthetic-independent','receipt_sha256':v12.sha(raw)})
  self.ledger={'schema':'spisovna-independent-claims-ledger/v1.2','stage':'shadow_only','anchor':self.anchor,'bundle_sha256':v12.sha(self.bundle_raw),'entries':led,'production_authorized':False,'publication_capsule_issued':False};self.reseal()
 def reseal(self):
  self.ledger_raw=v12.seal(self.ledger);self.loc={'schema':'spisovna-v12-review-locator/v1','run_id':1,'run_attempt':1,'source_commit':'e'*40,'artifact_id':2,'artifact_zip_sha256':'f'*64,'ledger_sha256':v12.sha(self.ledger_raw)}
 def src(self):return {**self.raw,'anchor':self.anchor,'mode':'fixture_only'}
 def rev(self,loc):return {'locator':loc,'mode':'fixture_only','ledger_raw':self.ledger_raw,'decision_receipts':self.receipts,'reviewer_authorities':{'synthetic-independent':self.authority},'authority_receipts':{'synthetic-independent':self.authority_raw}}
 def structural(self,b,src):return {**{k:self.anchor[k] for k in ('validator_sha256','vocabulary_sha256','schema_sha256')},'results':{e['id']:'STRUCTURALLY_ADMISSIBLE_REVIEW_ONLY' if e['review_state']=='SOURCE_REVIEWED' else 'NOT_PROMOTABLE_REVIEW_STATE' for e in v12.load(b,v12.MAX_BUNDLE)['entries']}}
 def run_shadow(self,raw=None,stage='shadow_only',loc=None,src=None,rev=None,struct=None,fixture=True):
  r=v12.shadow(self.bundle_raw if raw is None else raw,stage=stage,locator=self.loc if loc is None else loc,source_lookup=self.src if src is None else src,review_lookup=self.rev if rev is None else rev,structural_lookup=self.structural if struct is None else struct,fixture_only=fixture);self.assertFalse(r['production_authorized']);self.assertFalse(r['publication_capsule_issued']);self.assertFalse(r['canonical_mutation']);return r
 def assertblocked(self,r,reason=None):
  self.assertIn(r['status'],('SHADOW_BLOCKED','HOLD_SOURCE_CHANGED','HOLD_REVIEW_GATE'));self.assertNotIn('counts',r)
  if reason:self.assertEqual(r.get('reason'),reason)
 def test_valid_fixture_not_authority(self):self.assertEqual(self.run_shadow()['counts'],{'SOURCE_REVIEWED':1,'HOLD':9,'REJECTED':0})
 def test_nine_state_only_mutations(self):
  for i in range(9):
   with self.subTest(i=i):
    b=copy.deepcopy(self.bundle);b['entries'][i]['review_state']='SOURCE_REVIEWED';self.assertblocked(self.run_shadow(v12.seal(b)),'BUNDLE_WHOLE_HASH')
 def test_nine_state_reviewer_evidence_forgery(self):
  for i in range(9):
   with self.subTest(i=i):
    b=copy.deepcopy(self.bundle);x=b['entries'][i];x.update(review_state='SOURCE_REVIEWED',reviewer='forged');x['evidence'][0].update(locator='fake',sha256='9'*64);self.assertblocked(self.run_shadow(v12.seal(b)),'BUNDLE_WHOLE_HASH')
 def test_new_claim(self):
  b=copy.deepcopy(self.bundle);b['entries'].append({**b['entries'][0],'id':'extra'});self.assertblocked(self.run_shadow(v12.seal(b)))
 def test_missing_claim(self):
  b=copy.deepcopy(self.bundle);b['entries'].pop();self.assertblocked(self.run_shadow(v12.seal(b)))
 def test_duplicate_claim_id(self):
  b=copy.deepcopy(self.bundle);b['entries'].append(b['entries'][0]);self.assertblocked(self.run_shadow(v12.seal(b)),'CLAIM_ID_SET')
 def test_mutated_bundle_claim_and_ledger_bundle_hash_still_block(self):
  b=copy.deepcopy(self.bundle);b['entries'][0]['evidence'][0]['page']=99;raw=v12.seal(b);self.ledger['bundle_sha256']=v12.sha(raw);self.reseal();self.assertblocked(self.run_shadow(raw,struct=lambda *args:(_ for _ in ()).throw(AssertionError('checker on altered claim'))),'WHOLE_CLAIM_HASH')
 def test_mutated_ledger_wrong_receipt_binding(self):
  self.ledger['entries'][0]['disposition']='SOURCE_REVIEWED';self.reseal();self.assertblocked(self.run_shadow(),'DECISION_RECEIPT_BINDING')
 def test_reviewer_not_independent(self):self.authority['independent_from_claim_author']=False;self.assertblocked(self.run_shadow(),'REVIEWER_NOT_INDEPENDENT')
 def test_receipt_missing(self):self.receipts.pop('POS-FIXTURE');self.assertblocked(self.run_shadow(),'INDEPENDENT_RECEIPT_SET')
 def test_forged_receipt_digest(self):self.receipts['POS-FIXTURE']=b'{}';self.assertblocked(self.run_shadow(),'DECISION_RECEIPT_DIGEST')
 def test_spoofed_ledger_bytes(self):
  def fake(loc):r=self.rev(loc);r['ledger_raw']+=b' ';return r
  self.assertblocked(self.run_shadow(rev=fake),'REVIEW_LEDGER_DIGEST')
 def test_changed_artifact_locator(self):
  def fake(loc):r=self.rev(loc);r['locator']={**loc,'artifact_id':99};return r
  self.assertblocked(self.run_shadow(rev=fake),'REVIEW_ARTIFACT_AUTHENTICATION')
 def test_stale_worker(self):
  def src():r=self.src();r['anchor']={**r['anchor'],'worker_version':'bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb'};return r
  self.assertblocked(self.run_shadow(src=src),'LEDGER_SOURCE_CHANGED')
 def test_bad_source_pin(self):
  def src():r=self.src();r['vocabulary_raw']+=b' ';return r
  self.assertblocked(self.run_shadow(src=src),'TRUSTED_SOURCE_PIN_MISMATCH')
 def test_stale_canonical(self):
  def src():r=self.src();r['canonical_raw']=b'{"documents":[1]}';r['anchor']={**r['anchor'],'canonical_sha256':v12.sha(r['canonical_raw'])};return r
  self.assertblocked(self.run_shadow(src=src),'CLAIM_SOURCE_CHANGED')
 def test_wrong_structural_code_pin(self):
  def s(b,src):r=self.structural(b,src);r['validator_sha256']='0'*64;return r
  self.assertblocked(self.run_shadow(struct=s),'STRUCTURAL_CHECKER_BINDING')
 def test_structural_conflict(self):
  def s(b,src):r=self.structural(b,src);r['results']['POS-FIXTURE']='INVALID';return r
  self.assertblocked(self.run_shadow(struct=s),'DISPOSITION_OR_STRUCTURAL_CONFLICT')
 def test_production_stage(self):self.assertblocked(self.run_shadow(stage='production'),'PRODUCTION_STAGE_DENIED')
 def test_fixture_cannot_protected(self):self.assertblocked(self.run_shadow(fixture=False),'SOURCE_MODE_MISMATCH')
 def test_dependency_failed(self):self.assertblocked(self.run_shadow(rev=lambda x:1/0),'TRUSTED_DEPENDENCY_FAILED')
 def test_duplicate_json(self):self.assertblocked(self.run_shadow(b'{"schema":1,"schema":2}'),'DUPLICATE_JSON_FIELD')
 def test_oversized(self):self.assertblocked(self.run_shadow(b' '*1048577),'INPUT_SIZE')
 def test_adapter_entrypoint_denies_fixture(self):
  r=adapter.review_shadow_semantic_v12(self.bundle_raw,stage='shadow_only',review_locator=self.loc,authenticated_source_lookup=self.src,authenticated_review_lookup=self.rev,pinned_structural_lookup=self.structural);self.assertblocked(r,'SOURCE_MODE_MISMATCH')
 def test_rejected_claim_stays_in_exact_set(self):
  b=copy.deepcopy(self.bundle);x=b['entries'][0];x['review_state']='REJECTED';raw=v12.seal(b);l=self.ledger['entries'][0];r=v12.load(self.receipts[l['id']],16384);r.update(claim_sha256=v12.sha(v12.seal(x)),disposition='REJECTED');rr=v12.seal(r);self.receipts[l['id']]=rr;l.update(claim_sha256=r['claim_sha256'],disposition='REJECTED',receipt_sha256=v12.sha(rr));self.ledger['bundle_sha256']=v12.sha(raw);self.reseal();out=self.run_shadow(raw);self.assertEqual(out['counts'],{'SOURCE_REVIEWED':1,'HOLD':8,'REJECTED':1});self.assertFalse(out['production_authorized'])
 def test_exact_ledger_claim_set_even_if_resealed(self):
  self.ledger['entries'].pop();self.reseal();self.assertblocked(self.run_shadow(),'EXACT_CLAIM_SET')
 def test_missing_trusted_callback(self):
  r=v12.shadow(self.bundle_raw,stage='shadow_only',locator=self.loc,source_lookup=self.src,review_lookup=None,structural_lookup=self.structural,fixture_only=True);self.assertblocked(r,'TRUSTED_TRANSPORT_MISSING')
 def test_revoked_proof_locator_or_capsule_digest(self):
  for loc in ({**self.loc,'run_id':v12.REVOKED_PROOF_RUN},{**self.loc,'ledger_sha256':v12.REVOKED_P2},{**self.loc,'ledger_sha256':v12.REVOKED_PROOF_SHA},{**self.loc,'artifact_zip_sha256':v12.REVOKED_CAPSULE_SHA}):self.assertblocked(self.run_shadow(loc=loc),'OWNER_REVOKED_P2')
 def test_float_raw_all_forms(self):
  for raw in (b'{"a":1.0}',b'{"a":1e309}',b'{"a":NaN}',b'{"a":Infinity}'):
   self.assertblocked(self.run_shadow(raw),'FLOAT_FORBIDDEN')
 def test_float_trusted_callback_structure(self):
  def src():r=self.src();r['anchor']={**r['anchor'],'extra':1.0};return r
  self.assertblocked(self.run_shadow(src=src),'FLOAT_FORBIDDEN')
 def test_float_seal_nested(self):
  for row in ([{'x':1.0}],{'x':[float('nan')]}):self.assertRaisesRegex(v12.ShadowHold,'FLOAT_FORBIDDEN',v12.seal,row)
 def test_authority_receipt_forged(self):
  def rev(loc):r=self.rev(loc);r['authority_receipts']={'synthetic-independent':b'{}'};return r
  self.assertblocked(self.run_shadow(rev=rev),'REVIEWER_AUTHORITY_RECEIPT_DIGEST')
 def test_adapter_entrypoint_mock_protected_never_authorizes(self):
  self.authority_raw=v12.seal({**v12.load(self.authority_raw,16384),'mode':'protected_private_review'});self.authority={**self.authority,'mode':'protected_private_review','authority_sha256':v12.sha(self.authority_raw)}
  for l in self.ledger['entries']:
   r=v12.load(self.receipts[l['id']],16384);r['authority_sha256']=self.authority['authority_sha256'];self.receipts[l['id']]=v12.seal(r);l['receipt_sha256']=v12.sha(self.receipts[l['id']])
  self.reseal()
  def src():r=self.src();r['mode']='protected_private_review';return r
  def rev(loc):r=self.rev(loc);r['mode']='protected_private_review';return r
  r=adapter.review_shadow_semantic_v12(self.bundle_raw,stage='shadow_only',review_locator=self.loc,authenticated_source_lookup=src,authenticated_review_lookup=rev,pinned_structural_lookup=self.structural);self.assertEqual(r['status'],'SHADOW_PASS_PROTECTED_REVIEW_ONLY');self.assertFalse(r['production_authorized']);self.assertFalse(r['publication_capsule_issued'])
if __name__=='__main__':unittest.main(verbosity=2)
