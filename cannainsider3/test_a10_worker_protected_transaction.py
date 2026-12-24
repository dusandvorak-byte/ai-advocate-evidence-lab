"""Portable synthetic tests of the exact A10 Worker protected dispatcher.
No provider credentials, actual CAS, Git writes, private PDF or actual authorization.
Common SQLite CAS/recovery state tests run through test_a11_protected_transaction.
"""
import importlib.util,json,sqlite3,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import Mock,patch
ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('a10_worker_test',ROOT/'cannainsider3/a10-worker-protected-transaction.py')
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);a=m.a
AUTH='a'*40;TARGET='b'*40;NEW='aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee'
def env(phase='git'):
 return {'GITHUB_ACTIONS':'true','GITHUB_REPOSITORY':m.REPO,'GITHUB_REF':'refs/heads/main','GITHUB_EVENT_NAME':'workflow_dispatch','GITHUB_JOB':m.PHASE_JOB[phase],
         'PUBLISH_OPERATION':m.REVIEW_OP if phase=='review' else m.APPLY_OP,'GITHUB_SHA':AUTH,'AUTH_SHA':AUTH,'GITHUB_RUN_ID':'123','GITHUB_RUN_ATTEMPT':'1',
         'PRIOR_RECEIPT_RUN':str(m.transport.PRIOR_RUN),'A10_REVIEW_SHA':m.a10.a10.REVIEW_SHA,'A10_RECEIPT_SHA':m.transport.PRIOR_RECEIPT_SHA,
         'RECIPIENT_DRY_RUN':'true' if phase=='review' else 'false','RECIPIENT_APPLY':'false' if phase=='review' else 'true'}
class A10Worker(unittest.TestCase):
 def test_git_and_final_have_no_provider_credentials(self):
  for phase in ('git-plan','git','final'):
   self.assertEqual(m.check_env(env(phase),phase),AUTH)
   for key in ('CLOUDFLARE_API_TOKEN','CLOUDFLARE_D1_API_TOKEN','CLOUDFLARE_ACCOUNT_ID'):
    with self.assertRaises(ValueError):m.check_env({**env(phase),key:'synthetic'},phase)
 def test_legacy_same_worker_cli_apply_fails_before_backend(self):
  with patch.object(sys,'argv',['a10-same-worker-transaction.py','--phase','apply']),patch.object(m.a10,'load_module',side_effect=AssertionError('legacy apply reached backend')):
   with self.assertRaises(ValueError):m.a10.main()
 def test_worker_readback_exact_new_version_and_unchanged_slalom(self):
  p={'revision':TARGET,'snapshot_sha256':'5'*64};prior={'revision':m.transport.PRIOR_REV,'snapshot_sha256':m.transport.PRIOR_SNAPSHOT}
  raw={'canonical':b'new-c','api':b'new-a','slalom':b'same-slalom'}
  seal={'target_pointer':p,'prior_pointer':prior,'target_public_hashes':{k:m.sha(b) for k,b in raw.items()},
      'prior_public_hashes':{'canonical':m.sha(b'old-c'),'api':m.sha(b'old-a'),'slalom':m.sha(raw['slalom'])}}
  live={**raw,'release':m.enc({'version':NEW,'runtime_revision':TARGET,'runtime_snapshot_sha256':p['snapshot_sha256'],'scope':'d1-authoritative'})}
  public={h:live.copy() for h in m.sync.HOSTS};self.assertTrue(m.verify_readback(seal,public,NEW))
  for key in live:
   invalid={h:live.copy() for h in m.sync.HOSTS};invalid[m.sync.HOSTS[-1]][key]=b'tampered'
   with self.assertRaises(ValueError):m.verify_readback(seal,invalid,NEW)
  with self.assertRaises(ValueError):m.verify_readback(seal,public,m.transport.WORKER)
  padded={h:{**live,'release':b' '+live['release']} for h in m.sync.HOSTS}
  with self.assertRaises(ValueError):m.verify_readback(seal,padded,NEW)
 def test_common_inactive_build_allows_exact_same_editorial_A10_and_denies_module_drift(self):
  old,marked=b'old-manifest',b'marked-manifest';ov=b'same-retained-editorial';oldmod,newmod=b'original-module',b'corrected-module'
  for fail in (False,True):
   latest=[m.transport.WORKER];builds=Mock(side_effect=[oldmod,newmod]);upload=Mock()
   def authorized_upload(*args,**kwargs):latest[0]=NEW;return NEW
   info={'assets':{},'compatibility_date':'test','compatibility_flags':[]}
   with patch.object(a,'build_original_worker',builds),patch.object(a,'verify_provider_worker_module'),patch.object(a,'upload_strict_version',side_effect=authorized_upload) as u:
    kw=dict(anchor=m.transport.WORKER,base_code_commit=m.sync.SLALOM_CODE,prior_builder_sha='1'*40,target_builder_sha='2'*40,
      prior_manifest=old,target_manifest=marked,prior_manifest_sha256=m.sha(old),target_manifest_sha256=m.sha(marked),
      prior_module_sha256=m.sha(oldmod),target_module_sha256='0'*64 if fail else m.sha(newmod),prior_overlay=ov,target_overlay=ov,
      repo='test',wrangler='test',cfg={},bindings=[],active=lambda:m.transport.WORKER,latest=lambda:latest[0],details=lambda v:info,
      metadata=Mock(),configuration=Mock(),upload=upload,guard=lambda:None)
    if fail:
     with self.assertRaises(ValueError):a.prepare_exact_reviewed_metadata_version(**kw)
     u.assert_not_called()
    else:
     self.assertEqual(a.prepare_exact_reviewed_metadata_version(**kw),(NEW,m.sha(newmod)));u.assert_called_once()
     self.assertEqual([x.kwargs['editorial_module'] for x in builds.call_args_list],[ov,ov])
 def test_504_anchor_is_separate_from_historical_483(self):
  self.assertEqual(m.transport.COUNT,498);self.assertEqual(m.a10.COUNT,492)
  self.assertEqual(m.transport.PRIOR_RUN,51601265313);self.assertNotEqual(m.transport.PRIOR_RUN,m.a10.PRIOR_RUN)
  self.assertEqual(m.transport.fixed_prior_pointer()['revision'],m.tx.A11_504_PRIOR_REV)
  self.assertEqual(m.transport.TARGET_SNAPSHOT,m.tx.A11_504_A10_SNAPSHOT)
  self.assertEqual(m.transport.TARGET_PUBLIC_SHA['canonical'],m.tx.A11_504_A10_HASHES['canonical'])
  for key,old in [('PRIOR_RECEIPT_RUN',str(m.a10.PRIOR_RUN)),('A10_RECEIPT_SHA',m.a10.PRIOR_RECEIPT_SHA)]:
   with self.assertRaises(ValueError):m.check_env({**env('git'),key:old},'git')
 def test_A11_504_marker_target_not_interchangeable_with_492(self):
  base={'documents':[{'synthetic_id':'a'}]};raw=m.enc(base)+b'\n';marked=m.enc({**base,m.transport.MARKER:m.transport.marker()})+b'\n'
  state={'target_manifest':marked,'target_manifest_sha256':m.sha(marked),'a10_marker_sha256':m.sha(m.enc(m.transport.marker())),
         'original_worker_receipt_sha256':'a'*64,'a10_504_prior_receipt_sha256':m.tx.A11_504_RECEIPT_SHA}
  with patch.object(m.tx,'A11_504_UNMARKED_TARGET_MANIFEST',m.sha(raw)):
   m.tx.verify_a11_target_manifest_context(state)
   with self.assertRaises(ValueError):m.tx.verify_a11_target_manifest_context({**state,'a10_504_prior_receipt_sha256':'0'*64})
 def test_A11_marker_can_retain_only_exact_unmarked_delta(self):
  base={'documents':[{'synthetic_id':'a'}]};raw=m.enc(base)+b'\n'
  marked=m.enc({**base,m.transport.MARKER:m.transport.marker()})+b'\n'
  state={'target_manifest':marked,'target_manifest_sha256':m.sha(marked),'a10_marker_sha256':m.sha(m.enc(m.transport.marker())),
         'original_worker_receipt_sha256':'a'*64}
  with patch.object(m.tx,'A11_EXPECTED_MANIFEST_SHA',m.sha(raw)):
   m.tx.verify_a11_target_manifest_context(state)
   for altered in ({**base,'documents':[{'synthetic_id':'b'}],m.transport.MARKER:m.transport.marker()},
                   {**base,m.transport.MARKER:{**m.transport.marker(),'correction_count':21}}):
    b=m.enc(altered)+b'\n'
    with self.assertRaises(ValueError):m.tx.verify_a11_target_manifest_context({**state,'target_manifest':b,'target_manifest_sha256':m.sha(b)})
 def test_shared_workflow_and_legacy_fence(self):
  text=(ROOT/'.github/workflows/cannainsider-publish.yml').read_text()
  self.assertEqual(text.count('  a11-protected-review:'),1);self.assertEqual(text.count('  a11-protected-apply:'),1)
  provider=text.split('  a11-protected-apply:',1)[1].split('  verify-release:',1)[0]
  git=text.split('  create-public-revision:',1)[1].split('  production:',1)[0]
  final=text.split('  final-readback:',1)[1].split('  recover-production:',1)[0]
  self.assertIn('contents: read',provider);self.assertNotIn('contents: write',provider)
  self.assertIn('contents: write',git);self.assertNotIn('CLOUDFLARE_API_TOKEN',git)
  self.assertIn('a10-worker-protected-transaction.py --phase final',final);self.assertNotIn('CLOUDFLARE_API_TOKEN',final)
  self.assertIn('Legacy same-Worker A10 apply held',text)
  self.assertIn('test_a10_worker_protected_transaction.py',text)
  self.assertNotIn('private-context.json',provider)
 def test_historical_git_receipt_main_ahead_exact_immutable_tag_and_tree(self):
  head='c'*40;tree={'doc':{'mode':'100644','type':'blob','sha':'d'*40}}
  def exercise(*,ancestry='ahead',tag=TARGET,tree_sha='e'*40,parent=m.transport.PRIOR_REV,message='CannaInsider exact public capsule '+AUTH,drift=False,actual_tree=tree):
   def api(path):
    if path.startswith('compare/'):return {'status':ancestry}
    if path=='git/commits/'+TARGET:return {'tree':{'sha':tree_sha},'parents':[{'sha':parent}],'message':message}
    if path=='git/commits/'+m.transport.PRIOR_REV:return {'tree':{'sha':'e'*40}}
    raise AssertionError(path)
   with patch.object(m.sync,'branch',return_value=head),patch.object(m.sync,'api',side_effect=api),patch.object(m.sync,'direct_revision',side_effect=[tag,TARGET,TARGET,'f'*40 if drift else TARGET]),patch.object(m.sync,'release_tree',side_effect=lambda revision:tree if revision==m.transport.PRIOR_REV else actual_tree):
    return m.verify_historical_git_revision(AUTH,TARGET)
  self.assertTrue(exercise())
  for bad in ({'ancestry':'diverged'},{'tag':'f'*40},{'tree_sha':'f'*40},{'parent':'f'*40},{'message':'other'},{'drift':True},{'actual_tree':{}}):
   with self.subTest(bad=bad),self.assertRaises(ValueError):exercise(**bad)
 def test_same_run_retry_keeps_old_attempt_no_automatic_rolledback_resume(self):
  e=m.normalize({**env('recover'),'GITHUB_RUN_ATTEMPT':'2'},'recover')
  self.assertEqual((e['ORIGINAL_RUN'],e['ORIGINAL_ATTEMPT'],e['RECIPIENT_RESUME_PREPARED']),('123','1','false'))
class WorkerFirstSQLite(unittest.TestCase):
 def run_case(self,active_v,revision,*,recovering=False,fail_at=None,foreign_latest=False):
  old=m.transport.WORKER;new=NEW;prev='1'*40;next_='2'*40;db=sqlite3.connect(':memory:');db.row_factory=sqlite3.Row
  db.executescript('CREATE TABLE runtime_release (revision TEXT PRIMARY KEY, authorization_sha TEXT, manifest_sha256 TEXT, snapshot_sha256 TEXT, canonical_json TEXT, slalom_json TEXT, document_count INTEGER); CREATE TABLE runtime_pointer(singleton INTEGER PRIMARY KEY,revision TEXT);')
  def row(rev,sha):return dict(revision=rev,authorization_sha='3'*40,manifest_sha256=sha*64,snapshot_sha256=sha*64,canonical_json='{}',slalom_json='{}',document_count=492)
  for r in (row(prev,'4'),row(next_,'5')):db.execute('INSERT INTO runtime_release VALUES(?,?,?,?,?,?,?)',tuple(r.values()))
  db.execute('INSERT INTO runtime_pointer VALUES(1,?)',(prev if revision=='prior' else next_,))
  cols='revision,authorization_sha,manifest_sha256,snapshot_sha256,document_count'
  def pointer():return dict(db.execute('SELECT '+cols+' FROM runtime_release WHERE revision=(SELECT revision FROM runtime_pointer WHERE singleton=1)').fetchone())
  prior={k:v for k,v in row(prev,'4').items() if k in cols.split(',')};target={k:v for k,v in row(next_,'5').items() if k in cols.split(',')}
  serving=[old if active_v=='old' else new];events=[]
  def state():return ('old' if serving[0]==old else 'new','prior' if pointer()==prior else 'target')
  def assert_public():self.assertNotEqual(state(),('old','target'),'old Worker/target D1 gives 503')
  def query(sql):
   events.append('cas-target' if pointer()==prior else 'cas-prior');db.execute(sql);assert_public();return []
  def deploy(v):
   events.append('deploy-new' if v==new else 'deploy-old');serving[0]=v;assert_public()
  def observe(label,expected):
   events.append(label);self.assertEqual(state(),expected);assert_public()
   if label==fail_at:raise ValueError('synthetic readback fault')
   return True
  kw=dict(prior_worker=old,target_worker=new,prior=prior,target=target,active=lambda:serving[0],latest=lambda:'foreign' if foreign_latest else new,
          pointer=pointer,query=query,deploy=deploy,guard=lambda:None,readback=lambda:observe('read-target',('new','target')),
          rollback_readback=lambda:observe('read-old',('old','prior')),worker_first_readback=lambda:observe('read-intermediate',('new','prior')))
  switch=a.recover_recipient_prepared if recovering else a.commit_recipient_prepared
  try:result=switch(**kw)
  except ValueError:result='error'
  return result,state(),events
 def test_worker_first_exact_order_and_intermediate_readback(self):
  self.assertEqual(self.run_case('old','prior'),(True,('new','target'),['deploy-new','read-intermediate','cas-target','read-target']))
 def test_intermediate_failure_never_changes_D1(self):
  self.assertEqual(self.run_case('old','prior',fail_at='read-intermediate'),('error',('old','prior'),['deploy-new','read-intermediate','deploy-old','read-old']))
 def test_target_failure_pointer_first_rollback(self):
  self.assertEqual(self.run_case('old','prior',fail_at='read-target'),('error',('old','prior'),['deploy-new','read-intermediate','cas-target','read-target','cas-prior','deploy-old','read-old']))
 def test_recovery_ambiguous_worker_first_rolls_back_no_CAS(self):
  self.assertEqual(self.run_case('new','prior',recovering=True),(None,('old','prior'),['deploy-old','read-old']))
 def test_recovery_already_switched_no_write_and_readback(self):
  self.assertEqual(self.run_case('new','target',recovering=True),(True,('new','target'),['read-target']))
  self.assertEqual(self.run_case('new','target',recovering=True,fail_at='read-target'),(None,('old','prior'),['read-target','cas-prior','deploy-old','read-old']))
 def test_recovery_legacy_unsafe_pointer_reverted_without_deploy(self):
  self.assertEqual(self.run_case('old','target',recovering=True),(None,('old','prior'),['cas-prior','read-old']))
 def test_foreign_latest_and_prepared_default_hold(self):
  self.assertEqual(self.run_case('old','prior',foreign_latest=True),('error',('old','prior'),[]))
  self.assertEqual(self.run_case('old','prior',recovering=True),(None,('old','prior'),['read-old']))
if __name__=='__main__':unittest.main(verbosity=2)
