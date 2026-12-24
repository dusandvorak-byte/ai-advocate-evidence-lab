"""Portable synthetic tests of the exact A11 protected lane.
No real ledger, public evidence, provider calls, Git writes, secrets or
production data are loaded. Existing SQLite CAS/recovery code is exercised.
"""
import contextlib,copy,importlib.util,json,sqlite3,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import Mock,patch
ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('a11_test',ROOT/'cannainsider3/a11-protected-transaction.py')
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);a=m.a;contract=m.contract
OLD='11111111-2222-3333-4444-555555555555';NEW='aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee';FOREIGN='ffffffff-1111-2222-3333-444444444444'
PREV='a'*40;TARGET='b'*40;AUTH='c'*40;OLD_AUTH='d'*40;OLD_MAN='1'*64;NEW_MAN='2'*64;OLD_MOD='3'*64;NEW_MOD='4'*64
def row(rev,auth,manifest,canonical):
 s='{"rows":[]}'
 return dict(revision=rev,authorization_sha=auth,manifest_sha256=manifest,snapshot_sha256=a.sha(canonical.encode()+b"\0"+s.encode()),canonical_json=canonical,slalom_json=s,document_count=492)
P=row(PREV,OLD_AUTH,OLD_MAN,'{"documents":[]}');T=row(TARGET,AUTH,NEW_MAN,'{"documents":[{}]}')
CTX={'prior_worker_version':OLD,'prior_revision':PREV,'prior_manifest_sha256':OLD_MAN,'target_manifest_sha256':NEW_MAN,
     'prior_snapshot_sha256':P['snapshot_sha256'],'target_snapshot_sha256':T['snapshot_sha256'],'document_count':492,
     'prior_canonical':P['canonical_json'].encode(),'target_canonical':T['canonical_json'].encode(),'prior_raw_slalom':P['slalom_json'].encode()}
CAP={m.tx.A11_SCOPE:{'prior_module_sha256':OLD_MOD}}
class Recovery(unittest.TestCase):
 def run_case(self,active_v,latest_v,pointer_rev,*,resume=False,fails=False,stale=False,foreign_row=False,expected=None,error=False):
  db=sqlite3.connect(':memory:');db.row_factory=sqlite3.Row
  db.executescript('CREATE TABLE runtime_release (revision TEXT PRIMARY KEY, authorization_sha TEXT, manifest_sha256 TEXT, snapshot_sha256 TEXT, canonical_json TEXT, slalom_json TEXT, document_count INTEGER); CREATE TABLE runtime_pointer(singleton INTEGER PRIMARY KEY,revision TEXT);')
  for r in (P,T):db.execute('INSERT INTO runtime_release VALUES(?,?,?,?,?,?,?)',tuple(r.values()))
  db.execute('INSERT INTO runtime_pointer VALUES(1,?)',(pointer_rev,))
  cols='revision,authorization_sha,manifest_sha256,snapshot_sha256,document_count'
  def pointer():return dict(db.execute('SELECT '+cols+' FROM runtime_release WHERE revision=(SELECT revision FROM runtime_pointer WHERE singleton=1)').fetchone())
  state=[active_v];writes=[];deploys=[];reads=[]
  def query(sql):writes.append(sql);db.execute(sql);return []
  def deploy(v):deploys.append(v);state[0]=v
  def readback(v):
   reads.append(v)
   if v==NEW and fails:raise ValueError('synthetic readback failure')
   return v
  def verify(context,observed,*,target_version,target_revision,rollback=False):
   self.assertEqual(observed,OLD if rollback else NEW)
   return {'status':'exact-rollback' if rollback else 'a11_exact_live_readback_verified'}
  patched=Mock(wraps=a.recipient_local_module)
  tx=a.recipient_local_module('recipient-metadata-transaction')
  with patch.object(a,'recipient_local_module',side_effect=lambda name:tx if name=='recipient-metadata-transaction' else patched(name)),patch.object(tx,'a11_approved_activation_scope',return_value=CAP),patch.object(tx,'verify_a11_durable_state',side_effect=ValueError('bad durable proof') if stale else None),patch.object(tx,'verify_a11_public_readback',side_effect=verify),patch.object(a,'verify_provider_worker_module'),patch.object(a,'upload_strict_version',side_effect=AssertionError('recovery cannot upload')) as upload:
   kw=dict(capsule_raw=b'synthetic',authorization_raw=b'auth',proof_raw=b'proof',context=CTX,prior_overlay=b'old',target_overlay=b'new',target_overlay_descriptor={},
      target_version=NEW,verified_target_module=NEW_MOD,prior_record={**P,'authorization_sha':'e'*40} if foreign_row else P,target_record=T,prior_identity={'authorization_sha':OLD_AUTH,'manifest_sha256':OLD_MAN},target_revision=TARGET,authorization=AUTH,
      config_raw=b'config',run_id=1,run_attempt=1,read_durable=lambda:(b'attempt',b'state'),active=lambda:state[0],latest=lambda:latest_v,pointer=pointer,
      query=query,deploy=deploy,details=Mock(),guard=lambda:None,readback=readback,recovering=True,resume_prepared=resume)
   if error:
    with self.assertRaises(ValueError):a.commit_a11_reviewed_prepared(**kw)
   else:
    result=a.commit_a11_reviewed_prepared(**kw)
    self.assertEqual(result,None if expected is None else {'status':'a11_exact_live_readback_verified'})
   upload.assert_not_called()
  return state[0],pointer()['revision'],len(writes),deploys,reads
 def test_exact_prepared_resume(self):
  self.assertEqual(self.run_case(OLD,NEW,PREV,resume=True,expected='live'),(NEW,TARGET,1,[NEW],[NEW]))
 def test_prepared_without_resume_is_verified_hold(self):
  self.assertEqual(self.run_case(OLD,NEW,PREV),(OLD,PREV,0,[],[OLD]))
 def test_process_died_after_pointer_cas_only_finishes_worker(self):
  self.assertEqual(self.run_case(OLD,NEW,TARGET,expected='live'),(NEW,TARGET,0,[NEW],[NEW]))
 def test_process_died_after_worker_and_pointer_noop(self):
  self.assertEqual(self.run_case(NEW,NEW,TARGET,expected='live'),(NEW,TARGET,0,[],[NEW]))
 def test_process_died_mid_rollback_restores_worker_only(self):
  self.assertEqual(self.run_case(NEW,NEW,PREV),(OLD,PREV,0,[OLD],[OLD]))
 def test_partial_target_readback_failure_rolls_back_both(self):
  self.assertEqual(self.run_case(OLD,NEW,TARGET,fails=True),(OLD,PREV,1,[NEW,OLD],[NEW,OLD]))
 def test_foreign_latest_or_stale_proof_never_mutates(self):
  for kw in ({'latest_v':FOREIGN},{'latest_v':NEW,'stale':True},{'latest_v':NEW,'foreign_row':True}):
   self.assertEqual(self.run_case(OLD,pointer_rev=PREV,error=True,**kw),(OLD,PREV,0,[],[]))
 def test_exact_authenticated_prior_identity(self):
  i={'prior':{k:P[k] for k in ('authorization_sha','manifest_sha256')}}
  self.assertEqual(m.prior_identity(i,P),i['prior'])
  for k in i['prior']:
   with self.assertRaises(ValueError):m.prior_identity(i,{**P,k:'0'*len(P[k])})
 def test_same_approved_run_retry_uses_previous_attempt(self):
  env={'PUBLISH_OPERATION':'a11_metadata_apply','GITHUB_RUN_ID':'123','GITHUB_RUN_ATTEMPT':'2'}
  out=m.normalized_env(env,'recover')
  self.assertEqual((out['ORIGINAL_RUN'],out['ORIGINAL_ATTEMPT'],out['RECIPIENT_RESUME_PREPARED']),('123','1','false'))
 def test_partial_durable_pair_is_never_orphan_adopted(self):
  env={'ORIGINAL_RUN':'9','ORIGINAL_ATTEMPT':'1','GITHUB_RUN_ID':'10','GITHUB_RUN_ATTEMPT':'1'}
  with patch.object(m,'verify_original_attempt',return_value={}),patch.object(m.sync,'api',return_value={'total_count':1,'artifacts':[{'name':'cannainsider-activation-attempt-9-1','expired':False}]}),patch.object(m,'rederive',side_effect=AssertionError('untrusted pair must not reach reconstruction')):
   with self.assertRaises(ValueError):m.recover_prepare({'env':env},{},b'',b'',b'')
 def test_public_invariants_tamper_fails_before_context(self):
  data={'registry':'{"documents":[]}','institutions':'{"institutions":[]}'}
  proof=json.dumps({'run_attempt':1,'prior_public_sha256':{k:a.sha(v.encode()) for k,v in data.items()}}).encode()
  cap={m.tx.A11_SCOPE:{'protected_review_run':9}}
  with patch.object(m.sync,'trusted_artifact',return_value=json.dumps(data).encode()):
   self.assertEqual(m.public_invariants(cap,proof),{k:v.encode() for k,v in data.items()})
  with patch.object(m.sync,'trusted_artifact',return_value=json.dumps({**data,'registry':'tampered'}).encode()):
   with self.assertRaises(ValueError):m.public_invariants(cap,proof)
 def test_independent_final_receipt_status_and_every_durable_context_field(self):
  manifest=b'synthetic public manifest';config=b'config';raw=b'capsule';proof=b'protected review'
  scope={'review_ledger_sha256':'5'*64,'protected_review_sha256':a.sha(proof),'prior_receipt_run':9,'prior_receipt_sha256':'6'*64,
         'prior_snapshot_sha256':P['snapshot_sha256'],'target_snapshot_sha256':T['snapshot_sha256'],'prior_manifest_sha256':OLD_MAN,
         'target_manifest_sha256':a.sha(manifest),'prior_module_sha256':OLD_MOD,'target_runtime_module_sha256':NEW_MOD,
         'prior_builder_sha':'1'*40,'target_builder_sha':'2'*40,'base_code_commit':'3'*40,'prior_overlay_sha256':'a'*64,
         'target_overlay_sha256':'b'*64,'target_overlay_descriptor_sha256':'c'*64,
         'web_assets':{'source_sha':'4'*40,'audit_run':5,'artifact_sha256':'e'*64}}
  cap={'source_sha':'2'*40,'prior_release_sha':PREV,'prior_worker_version':OLD,m.tx.A11_SCOPE:scope}
  context={'target_manifest':manifest,'ledger_sha256':scope['review_ledger_sha256'],'prior_receipt_run':9,'prior_receipt_sha256':scope['prior_receipt_sha256'],
           'prior_snapshot_sha256':scope['prior_snapshot_sha256'],'target_snapshot_sha256':scope['target_snapshot_sha256'],
           'prior_manifest_sha256':OLD_MAN,'target_manifest_sha256':a.sha(manifest),'prior_module_sha256':OLD_MOD}
  attempt,state=m.tx.make_a11_prepared_state(contract,cap,raw,context,proof,authorization=AUTH,revision=TARGET,config_raw=config,
   target_version=NEW,target_module=NEW_MOD,run_id=123,run_attempt=1)
  receipt={'status':'live_readback_verified','mode':m.tx.A11_SCOPE,'baseline_sha':PREV,'runtime_revision':TARGET,'target_sha':TARGET,
           'authorization_sha':AUTH,'runtime_version':NEW,'hosts':[{'host':h,'registry_count':492} for h in m.sync.HOSTS]}
  m.verify_final_attempt_state(cap,raw,receipt,manifest,config,proof,attempt,state,123,1)
  with self.assertRaises(ValueError):m.verify_final_attempt_state(cap,raw,{**receipt,'status':'failed'},manifest,config,proof,attempt,state,123,1)
  for key in json.loads(state):
   changed=json.loads(state);changed[key]='tampered'
   with self.assertRaises(ValueError):m.verify_final_attempt_state(cap,raw,receipt,manifest,config,proof,attempt,m.tx.encode(changed)+b'\n',123,1)
  with self.assertRaises(ValueError):m.verify_final_attempt_state(cap,raw,receipt,manifest,config,proof,attempt+b' ',state,123,1)
 def test_independent_final_hosts_exact_five_hashes_and_worker(self):
  raw={'canonical':b'c','registry':b'r','slalom':b's','institutions':b'i'}
  receipt={'runtime_version':NEW,'target_sha':TARGET,'runtime_snapshot_sha256':T['snapshot_sha256'],'canonical_sha256':a.sha(raw['canonical']),
           'registry_sha256':a.sha(raw['registry']),'slalom_sha256':a.sha(raw['slalom'])}
  proof={'prior_public_sha256':{'institutions':a.sha(raw['institutions'])}}
  raw['release']=m.tx.encode({'version':NEW,'runtime_revision':TARGET,'runtime_snapshot_sha256':T['snapshot_sha256'],'scope':'d1-authoritative'})
  hosts={h:{k:(b,NEW) for k,b in raw.items()} for h in m.sync.HOSTS}
  self.assertTrue(m.verify_final_hosts(receipt,proof,hosts))
  for k in raw:
   wrong=copy.deepcopy(hosts);wrong[m.sync.HOSTS[1]][k]=(b'tampered',NEW)
   with self.assertRaises(ValueError):m.verify_final_hosts(receipt,proof,wrong)
  wrong={h:{k:(b,OLD) for k,b in raw.items()} for h in m.sync.HOSTS}
  with self.assertRaises(ValueError):m.verify_final_hosts(receipt,proof,wrong)
 def test_earlier_exact_gate_only_when_current_rerun_omits_job(self):
  prior={'head_sha':AUTH,'path':m.WORKFLOW,'event':'workflow_dispatch','status':'completed','repository':{'full_name':m.REPO},'head_repository':{'full_name':m.REPO}}
  result={'total_count':1,'jobs':[{'name':'verify-contract','conclusion':'success'}]}
  with patch.object(m.sync,'api',side_effect=[prior,result]) as api:
   self.assertTrue(m.verified_prerequisite_gate(123,2,AUTH,[],'verify-contract'));self.assertEqual(api.call_count,2)
  with patch.object(m.sync,'api',side_effect=AssertionError('current failure cannot use old green')):
   self.assertFalse(m.verified_prerequisite_gate(123,2,AUTH,[{'name':'verify-contract','conclusion':'failure'}],'verify-contract'))
 def test_final_only_retry_resolves_previous_exact_protected_apply(self):
  prior={'head_sha':AUTH,'path':m.WORKFLOW,'event':'workflow_dispatch','status':'completed','repository':{'full_name':m.REPO},'head_repository':{'full_name':m.REPO}}
  job={'name':'a11-protected-apply','conclusion':'success'};result={'total_count':1,'jobs':[job]}
  with patch.object(m.sync,'api',side_effect=[prior,result]):
   self.assertEqual(m.resolve_completed_apply_attempt(123,2,AUTH,[]),(1,job))
  with patch.object(m.sync,'api',side_effect=AssertionError('current failed apply cannot reuse older green')):
   with self.assertRaises(ValueError):m.resolve_completed_apply_attempt(123,2,AUTH,[{**job,'conclusion':'failure'}])
 def test_existing_privilege_split_and_no_raw_context_artifact(self):
  text=(ROOT/'.github/workflows/cannainsider-publish.yml').read_text()
  provider=text.split('  a11-protected-apply:',1)[1].split('  verify-release:',1)[0]
  git=text.split('  create-public-revision:',1)[1].split('  production:',1)[0]
  self.assertIn('contents: read',provider);self.assertNotIn('contents: write',provider)
  self.assertIn('needs: [verify-release, create-public-revision]',provider)
  self.assertIn('contents: write',git);self.assertNotIn('CLOUDFLARE_API_TOKEN',git);self.assertNotIn('CLOUDFLARE_D1_API_TOKEN',git)
  self.assertIn('test_a11_protected_transaction.py',text)
  self.assertIn('a11-upload-intent-',provider);self.assertIn('a11-recovery-origin-',provider)
  final=text.split('  final-readback:',1)[1].split('  recover-production:',1)[0]
  self.assertIn('needs: [create-public-revision, production, a11-protected-apply]',final)
  self.assertIn('needs.a11-protected-apply.result',final)
  self.assertIn('a11-protected-transaction.py --phase final',final)
  self.assertNotIn('CLOUDFLARE_API_TOKEN',final)
  self.assertNotIn('private-context.json',provider)
  self.assertNotIn('private-context.json',(ROOT/'cannainsider3/a11-protected-transaction.py').read_text())
 def test_498_rebind_distinguishes_append_builder_from_original_receipt(self):
  # The #504 append and #483 original have distinct authenticated builder identities.
  # Exercise the actual returned field expression without loading production data.
  import ast
  tree=ast.parse((ROOT/'cannainsider3/recipient-metadata-transaction.py').read_text())
  func=next(n for n in tree.body if getattr(n,'name',None)=='rebind_a11_after_authenticated_a10_504')
  result=next(n.value for n in ast.walk(func) if isinstance(n,ast.Return) and isinstance(n.value,ast.Dict)
              and any(isinstance(k,ast.Constant) and k.value=='a10_original_builder_sha' for k in n.value.keys))
  fields={k.value:v for k,v in zip(result.keys,result.values) if isinstance(k,ast.Constant)}
  def evaluate(field,env):return eval(compile(ast.Expression(fields[field]),'<a11-rebind-field>','eval'),{'__builtins__':{}},env)
  for old_auth,append_auth in (('a'*40,'b'*40),('c'*40,'d'*40)):
   env={'old':{'authorization_sha':old_auth},'append':{'authorization_sha':append_auth}}
   self.assertEqual(evaluate('a10_original_builder_sha',env),append_auth)
   self.assertNotEqual(evaluate('a10_original_builder_sha',env),old_auth)
   self.assertEqual(evaluate('original_worker_receipt_sha256',{'sha':a.sha,'old_receipt_raw':b'original'}),a.sha(b'original'))
  legacy=next(n for n in tree.body if getattr(n,'name',None)=='rebind_a11_after_authenticated_a10')
  extras=next(n.value for n in ast.walk(legacy) if isinstance(n,ast.Assign) and isinstance(n.value,ast.Dict)
              and any(isinstance(k,ast.Constant) and k.value=='a10_original_builder_sha' for k in n.value.keys))
  legacy_field=next(v for k,v in zip(extras.keys,extras.values) if isinstance(k,ast.Constant) and k.value=='a10_original_builder_sha')
  self.assertEqual(ast.unparse(legacy_field),"old['authorization_sha']")
if __name__=='__main__':unittest.main(verbosity=2)
