"""Offline-only synthetic code/SQL fixture, never real owner approval or D1 access."""
import copy,importlib.util,json,sqlite3,sys,unittest
from pathlib import Path
from unittest.mock import patch
HERE=Path(__file__).parent;ROOT=HERE.parent
sys.path.insert(0,str(ROOT/'ops/release-pipeline'))
import publisher_capsule as c
import publisher_html_metadata as h
def module(name,path):
    s=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
shared=module('shared_transition',HERE/'a10-same-worker-transaction.py')
d1=module('d1',HERE/'d1-runtime-state.py')
cli=module('html19_cli',HERE/'html-link-metadata-transaction.py')
SOURCE='a'*40;AUTH='b'*40;TARGET='c'*40
PRIOR=h.PRIOR_REV;WORKER=h.PRIOR_WORKER
class Fixture(unittest.TestCase):
    def setUp(self):
        docs=[];api=[]
        for i in range(498):
            id=f'doc-fixture-{i}';source_sha='a'*64 if i<3 else None
            p={'html':None,'pdf':None,'sha256':source_sha,'verification_status':'catalogued'}
            if i>=19:p.update(pdf='documents/'+id+'.pdf',sha256='b'*64,verification_status='published')
            d={'id':id,'issue_date':'2026-01-01','public':p,'relation_data':{'a':i},'release_excluded':False}
            docs.append(d);api.append({'id':id,'issue_date':d['issue_date'],'pdf':('/'+p['pdf']) if p['pdf'] else None,
              'sha256':p['sha256'] if p['pdf'] else None,'registry_sha256':p['sha256'] if not p['pdf'] else None})
        C={'documents':docs};A={'documents':api};raw_s=enc({'rows':[],'filings':0});public_s=enc({'rows':[],'filings':0,'projection_new_rows':0})
        raw_c=enc(C);snapshot=h.sha(raw_c+b'\0'+raw_s);manifest=enc({'documents':[{'canonical':d} for d in docs[19:124]]})
        manifest_sha=h.sha(manifest)
        receipt={'status':'live_readback_verified','mode':'a11_combined_metadata_v1','runtime_version':WORKER,'target_sha':PRIOR,
          'authorization_sha':h.PRIOR_AUTH,'runtime_module_sha256':h.PRIOR_MODULE,'runtime_snapshot_sha256':snapshot,
          'manifest_sha256':manifest_sha,'changed_documents':0,'pdf_writes':0,'r2_writes':0}
        receipt_raw=enc(receipt)
        release={'version':WORKER,'runtime_revision':PRIOR,'runtime_snapshot_sha256':snapshot,'scope':'d1-authoritative'}
        bodies={'canonical':raw_c,'registry':enc(A),'release':enc(release),'slalom':public_s,'institutions':enc({'institutions':[]})}
        target=copy.deepcopy(C);items=[];old_obs=[];obs=[]
        for d in docs[:19]:
            id=d['id'];p=d['public'];path='listiny/'+id+'.html';digest=h.sha(path.encode())
            items.append({'id':id,'issue_date':d['issue_date'],'source_sha256':p['sha256'],'source_original_sha256':None,
                'verification_status':p['verification_status'],'prior_row_sha256':h.sha(enc(d,True)),'prior_public_html':None,'prior_public_pdf':None,
                'after_public_html':path,'html_body_sha256':digest,'html_h1':id,'previous_dual_host_canonical_legacy_proof_sha256':digest,
                'witness_worker_version':WORKER})
            for host in h.HOSTS:
                old_obs.append({'host':host,'path':'/'+path,'sha':digest,'version':WORKER,'status':'200','mime':'text/html','h1':id})
                obs.append({'host':host,'path':'/'+path,'sha256':digest,'version':WORKER,'status':200,'mime':'text/html'})
            next(x for x in target['documents'] if x['id']==id)['public']['html']=path
        old_obs.extend({'host':host,'path':'/api/release','sha':h.sha(enc(release)),'version':WORKER,'status':'200','mime':'application/json','release':release} for host in h.HOSTS)
        hashes={k:h.sha(v) for k,v in bodies.items()};target_hashes={**{k:v for k,v in hashes.items() if k!='release'},'canonical':h.sha(enc(target))}
        ledger={'schema':'review_only_public_html_metadata_v1','authorization':False,'prior_receipt_sha256':h.sha(receipt_raw),'prior_receipt_run':h.PRIOR_RUN,
           'prior_release_sha':PRIOR,'prior_worker_version':WORKER,'prior_worker_module_sha256':h.PRIOR_MODULE,'prior_snapshot_sha256':snapshot,
           'prior_manifest_sha256':manifest_sha,'prior_public_hashes':hashes,'target_public_hashes':target_hashes,
           'protected_readback_sha256':h.sha(enc(old_obs)),'rows':items}
        ledger_raw=enc(ledger)
        self.pin=patch.multiple(h,PRIOR_SNAPSHOT=snapshot,MANIFEST_SHA=manifest_sha,PRIOR_RECEIPT_SHA=h.sha(receipt_raw),LEDGER_SHA=h.sha(ledger_raw))
        self.pin.start();self.addCleanup(self.pin.stop)
        self.args={'ledger_raw':ledger_raw,'review_evidence_raw':enc(old_obs),'receipt_raw':receipt_raw,'manifest_raw':manifest,
           'prior_row':{**h.fixed_prior_pointer(),'canonical_json':raw_c.decode(),'slalom_json':raw_s.decode()},
           'prior_public':{host:copy.deepcopy(bodies) for host in h.HOSTS},'html_observations':obs,'source_sha':SOURCE,'run_id':999,'run_attempt':1}
        self.proof,self.parts=h.derive_protected(**self.args);self.proof_raw=enc(self.proof)+b'\n'
        self.cap=h.capsule_candidate(self.proof_raw);self.raw=enc(self.cap)
        self.auth_raw=enc({'schema_version':1,'authorization_scope':c.SCOPE,'authorized':True,'authorized_target_sha':SOURCE,'capsule_sha256':h.sha(self.raw)})
        self.seal=h.bind_apply_proof(self.cap,self.proof_raw,self.proof,AUTH,TARGET)
        self.target_bodies={**bodies,'canonical':self.parts['canonical'],'release':enc({**release,'runtime_revision':TARGET,'runtime_snapshot_sha256':self.proof['target_snapshot_sha256']})}
        self.target_public={host:copy.deepcopy(self.target_bodies) for host in h.HOSTS}
    def test_exact_pure_proof_has_no_raw_D1(self):
        self.assertEqual(self.proof['changed_metadata_records'],19);self.assertEqual(self.proof['worker_writes'],0);self.assertFalse(self.proof['production_authority'])
        self.assertNotIn(b'canonical_json',self.proof_raw);self.assertNotIn(b'slalom_json',self.proof_raw)
        old=h.index(load(self.args['prior_public'][h.HOSTS[0]]['canonical'])['documents']);new=h.index(load(self.parts['canonical'])['documents'])
        self.assertEqual(sum(old[k]!=new[k] for k in old),19);self.assertEqual(list(old),list(new))
        for id,d in old.items():
            n=copy.deepcopy(new[id]);n['public']['html']=None;self.assertEqual(n,d)
        self.assertEqual(self.parts['slalom'],self.args['prior_row']['slalom_json'].encode())
    def test_exact_typed_capsule_only(self):
        self.assertEqual(c.verify_html19_capsule(self.raw,self.auth_raw,reviewed_ledger_raw=self.args['ledger_raw'],protected_review_raw=self.proof_raw),self.cap)
        for fn in (lambda:c.verify_capsule(self.raw,self.auth_raw),lambda:c.metadata_changes(self.cap),lambda:c.verify_append(self.cap,{},{})):
            with self.assertRaises(ValueError):fn()
    def test_authorization_and_scope_tampering(self):
        muts=[lambda x:x.update(documents=[{'id':'foreign'}]),lambda x:x.update(recipient_corrections=[]),lambda x:x[h.KIND].update(target_snapshot_sha256='0'*64)]
        for mutate in muts:
            cap=copy.deepcopy(self.cap);mutate(cap);raw=enc(cap);a=load(self.auth_raw);a['capsule_sha256']=h.sha(raw)
            with self.assertRaises(ValueError):c.verify_html19_capsule(raw,enc(a),reviewed_ledger_raw=self.args['ledger_raw'],protected_review_raw=self.proof_raw)
        a=load(self.auth_raw);a['authorized']=False
        with self.assertRaises(ValueError):c.verify_html19_capsule(self.raw,enc(a),reviewed_ledger_raw=self.args['ledger_raw'],protected_review_raw=self.proof_raw)
    def test_stale_protected_proof_tampering(self):
        for key in ('target_snapshot_sha256','html_observations_sha256','prior_pointer'):
            p=copy.deepcopy(self.proof);p[key]=None
            with self.assertRaises(ValueError):h.bind_apply_proof(self.cap,self.proof_raw,p,AUTH,TARGET)
    def test_source_data_and_observation_mutations(self):
        muts=[lambda a:a.update(receipt_raw=a['receipt_raw']+b' '),lambda a:a.update(manifest_raw=a['manifest_raw']+b' '),
          lambda a:a['prior_row'].update(canonical_json=a['prior_row']['canonical_json']+' '),
          lambda a:a['prior_row'].update(slalom_json=a['prior_public'][h.HOSTS[0]]['slalom'].decode()),
          lambda a:a['prior_public'][h.HOSTS[0]].update(canonical=b'{}'),
          lambda a:a['html_observations'][0].update(path='/documents/forbidden.pdf'),
          lambda a:a['html_observations'][0].update(version='foreign'),lambda a:a['html_observations'].pop(),
          lambda a:a.update(ledger_raw=a['ledger_raw']+b' ')]
        for mutate in muts:
            a=copy.deepcopy(self.args);mutate(a)
            with self.assertRaises(ValueError):h.derive_protected(**a)
    def test_readback_and_rollback_exact(self):
        h.verify_readback(self.seal,self.target_public,self.args['html_observations'],self.args['ledger_raw'])
        h.verify_readback(self.seal,self.args['prior_public'],self.args['html_observations'],self.args['ledger_raw'],rollback=True)
        for key in ('release','canonical','registry','slalom','institutions'):
            obs={host:{**v,key:b'{}'} for host,v in self.target_public.items()}
            with self.assertRaises(ValueError):h.verify_readback(self.seal,obs,self.args['html_observations'],self.args['ledger_raw'])
    def test_actual_sqlite_stage_CAS_idempotent_and_rollback(self):
        db,ptr,calls,tr=self.db();self.assertEqual(shared.transition(**tr),'switched')
        self.assertEqual(ptr(),self.seal['target_pointer']);self.assertEqual(calls,['stage','switch'])
        self.assertEqual(shared.transition(**tr),'already_live_noop');self.assertEqual(calls,['stage','switch'])
        db,ptr,calls,tr=self.db()
        def fail():raise ValueError('readback unavailable')
        with self.assertRaises(ValueError):shared.transition(**{**tr,'readback':fail})
        self.assertEqual(ptr(),self.seal['prior_pointer']);self.assertEqual(calls,['stage','switch','switch','rollback'])
        self.assertEqual(shared.transition(**tr),'switched');self.assertEqual(calls.count('stage'),1)
    def test_foreign_pointer_never_written_or_rolled_back(self):
        db,ptr,calls,tr=self.db();tr['pointer']=lambda:{'revision':'foreign'}
        with self.assertRaises(ValueError):shared.transition(**tr)
        self.assertEqual(calls,[])
        db,ptr,calls,tr=self.db()
        def fail():
            db.execute("INSERT INTO runtime_release SELECT 'foreign',authorization_sha,manifest_sha256,snapshot_sha256,canonical_json,slalom_json,document_count FROM runtime_release WHERE revision=?",(TARGET,));db.execute("UPDATE runtime_pointer SET revision='foreign' WHERE singleton=1");raise ValueError('foreign pointer')
        with self.assertRaises(ValueError):shared.transition(**{**tr,'readback':fail})
        self.assertEqual(calls,['stage','switch'])
        self.assertEqual(db.execute('SELECT revision FROM runtime_pointer').fetchone()[0],'foreign')
    def test_tampered_staged_row_no_switch(self):
        db,ptr,calls,tr=self.db();old=tr['stage']
        def tamper(sql):old(sql);db.execute('UPDATE runtime_release SET canonical_json=? WHERE revision=?',('{}',TARGET))
        with self.assertRaises(ValueError):shared.transition(**{**tr,'stage':tamper})
        self.assertEqual(calls,['stage']);self.assertEqual(ptr(),self.seal['prior_pointer'])
    def db(self):
        db=sqlite3.connect(':memory:');db.row_factory=sqlite3.Row
        db.executescript('''CREATE TABLE runtime_release(revision TEXT PRIMARY KEY,authorization_sha TEXT NOT NULL,manifest_sha256 TEXT NOT NULL,snapshot_sha256 TEXT NOT NULL,canonical_json TEXT NOT NULL,slalom_json TEXT NOT NULL,document_count INTEGER NOT NULL); CREATE TABLE runtime_pointer(singleton INTEGER PRIMARY KEY,revision TEXT NOT NULL REFERENCES runtime_release(revision)); CREATE TABLE runtime_snapshot_chunks(revision TEXT NOT NULL,component TEXT NOT NULL,ordinal INTEGER NOT NULL,payload TEXT NOT NULL,PRIMARY KEY(revision,component,ordinal));''')
        old=self.args['prior_row'];columns=h.POINTER_FIELDS+('canonical_json','slalom_json')
        db.execute('INSERT INTO runtime_release('+','.join(columns)+') VALUES(?,?,?,?,?,?,?)',tuple(old[k] for k in columns));db.execute('INSERT INTO runtime_pointer VALUES(1,?)',(old['revision'],))
        def row(rev,allow_missing=False):
            r=db.execute('SELECT * FROM runtime_release WHERE revision=?',(rev,)).fetchone()
            if r is None:self.assertTrue(allow_missing);return None
            return dict(r)
        def ptr():
            r=db.execute('SELECT r.* FROM runtime_pointer p JOIN runtime_release r ON r.revision=p.revision').fetchone()
            return {k:r[k] for k in h.POINTER_FIELDS}
        calls=[]
        def stage(sql):calls.append('stage');db.executescript(sql)
        def switch(sql):calls.append('switch');db.execute(sql)
        def readback():h.verify_readback(self.seal,self.target_public,self.args['html_observations'],self.args['ledger_raw'])
        def rollback():calls.append('rollback');h.verify_readback(self.seal,self.args['prior_public'],self.args['html_observations'],self.args['ledger_raw'],rollback=True)
        return db,ptr,calls,dict(seal=self.seal,parts=self.parts,guard=lambda:None,pointer=ptr,read_row=row,stage=stage,switch=switch,readback=readback,rollback_readback=rollback,
           d1=d1,inspect_row=h.inspect_d1,trace=lambda _,fn,*a,**kw:fn(*a,**kw))
    def test_environment_review_apply_separation(self):
        common={'GITHUB_ACTIONS':'true','GITHUB_REPOSITORY':cli.REPO,'GITHUB_REF':'refs/heads/main','GITHUB_EVENT_NAME':'workflow_dispatch','AUTH_SHA':SOURCE,'GITHUB_SHA':SOURCE,
          'PRIOR_RECEIPT_RUN':str(h.PRIOR_RUN),'A11_RECEIPT_SHA':h.PRIOR_RECEIPT_SHA,'GITHUB_RUN_ID':'1','GITHUB_RUN_ATTEMPT':'1'}
        review={**common,'GITHUB_JOB':'a11-protected-review','PUBLISH_OPERATION':h.REVIEW_MODE,'RECIPIENT_DRY_RUN':'true','RECIPIENT_APPLY':'false'}
        apply={**common,'GITHUB_JOB':'production','PUBLISH_OPERATION':h.MODE,'RECIPIENT_DRY_RUN':'false','RECIPIENT_APPLY':'true'}
        self.assertEqual(cli.check_env(review,'review'),SOURCE);self.assertEqual(cli.check_env(apply,'apply'),SOURCE)
        for a,p in ((review,'apply'),(apply,'review'),({**apply,'GITHUB_EVENT_NAME':'push'},'apply'),({**apply,'RECIPIENT_DRY_RUN':'true'},'apply'),
                   ({**apply,'HTML19_OTHER_INPUTS':'123'},'apply'),({**apply,'HTML19_OTHER_FLAGS':'true'},'apply'),({**apply,'PRIOR_RECEIPT_RUN':'1'},'apply')):
            with self.assertRaises(ValueError):cli.check_env(a,p)
    def test_authenticated_review_producer_and_artifact_gate(self):
        from types import SimpleNamespace
        run={'id':999,'head_sha':SOURCE,'run_attempt':1,'event':'workflow_dispatch'}
        required=['verify-contract','a11-protected-review','verify-release','create-public-revision','production','a11-protected-apply','final-readback']
        steps=[{'name':'Exact HTML19 protected read-only review','conclusion':'success'}]
        jobs=[{'name':k,'conclusion':'success' if i<2 else 'skipped','steps':steps if k=='a11-protected-review' else []} for i,k in enumerate(required)]
        artifacts={'proof.json':self.proof_raw,'capsule-candidate.json':enc(self.cap)}
        def fake(R=run,J=jobs,A=artifacts):
            return SimpleNamespace(run_checked=lambda rid,path:R,api=lambda path:{'total_count':len(J),'jobs':J},
                trusted_artifact=lambda rid,name,filename:A[filename])
        self.assertEqual(cli.retrieve_review(fake(),self.cap),self.proof_raw)
        for k,v in [('id',998),('head_sha','f'*40),('run_attempt',2),('event','push')]:
            with self.assertRaises(ValueError):cli.retrieve_review(fake(R={**run,k:v}),self.cap)
        for k in ('verify-contract','a11-protected-review','production','create-public-revision','final-readback'):
            j=copy.deepcopy(jobs);x=next(x for x in j if x['name']==k);x['conclusion']='skipped' if x['conclusion']=='success' else 'success'
            with self.assertRaises(ValueError):cli.retrieve_review(fake(J=j),self.cap)
        for k in artifacts:
            with self.assertRaises(ValueError):cli.retrieve_review(fake(A={**artifacts,k:b'{}'}),self.cap)
    def test_source_and_authorization_exact_commit_gate(self):
        from types import SimpleNamespace
        from unittest.mock import Mock
        source_tree={cli.LEDGER_PATH:{'mode':'100644','type':'blob'},cli.EVIDENCE_PATH:{'mode':'100644','type':'blob'}}
        raw={cli.LEDGER_PATH:self.args['ledger_raw'],cli.EVIDENCE_PATH:self.args['review_evidence_raw']}
        def get(path,ref):
            if path=='capsule':return self.raw
            if path=='authorization':return self.auth_raw
            return raw[path]
        sync=SimpleNamespace(branch=lambda name:AUTH,api=lambda path:{'parents':[{'sha':'d'*40}]},
            git_blob=lambda path,tree:raw[path],raw=get,CAPSULE_PATH='capsule',AUTH_PATH='authorization')
        shared_mock=Mock();shared_mock.exact_commit_delta.return_value=source_tree
        with patch.object(cli,'retrieve_review',return_value=self.proof_raw):
            self.assertEqual(cli.authorized(sync,shared_mock,AUTH)[0],self.cap)
            calls=shared_mock.exact_commit_delta.call_args_list
            self.assertEqual(calls[0].args[1:],(SOURCE,AUTH,('capsule','authorization')))
            self.assertEqual(calls[1].args[1:],('d'*40,SOURCE,(cli.LEDGER_PATH,cli.EVIDENCE_PATH)))
            sync.branch=lambda name:'f'*40
            with self.assertRaises(ValueError):cli.authorized(sync,shared_mock,AUTH)
            sync.branch=lambda name:AUTH
            raw[cli.EVIDENCE_PATH]=b'{}'
            with self.assertRaises(ValueError):cli.authorized(sync,shared_mock,AUTH)
    def test_git_same_tree_tag_and_parent(self):
        from types import SimpleNamespace
        tree='e'*40
        old={'sha':PRIOR,'tree':{'sha':tree}}
        candidate={'sha':TARGET,'tree':{'sha':tree},'parents':[{'sha':PRIOR}],'message':'CannaInsider exact public capsule '+AUTH}
        def mock(c=candidate,ref=TARGET):
            return SimpleNamespace(direct_revision=lambda auth:ref,api=lambda path:old if path.endswith(PRIOR) else c)
        cli.verify_git_revision(mock(),AUTH,TARGET)
        for bad in ({**candidate,'tree':{'sha':'f'*40}},{**candidate,'parents':[{'sha':'f'*40}]},{**candidate,'message':'other'}):
            with self.assertRaises(ValueError):cli.verify_git_revision(mock(bad),AUTH,TARGET)
        with self.assertRaises(ValueError):cli.verify_git_revision(mock(ref='f'*40),AUTH,TARGET)
    def test_git_only_phase_has_no_provider_credentials(self):
        e={'GITHUB_ACTIONS':'true','GITHUB_REPOSITORY':cli.REPO,'GITHUB_REF':'refs/heads/main','GITHUB_EVENT_NAME':'workflow_dispatch','AUTH_SHA':SOURCE,'GITHUB_SHA':SOURCE,
           'PRIOR_RECEIPT_RUN':str(h.PRIOR_RUN),'A11_RECEIPT_SHA':h.PRIOR_RECEIPT_SHA,'GITHUB_RUN_ID':'1','GITHUB_RUN_ATTEMPT':'1','GITHUB_JOB':'verify-release',
           'PUBLISH_OPERATION':h.MODE,'RECIPIENT_DRY_RUN':'false','RECIPIENT_APPLY':'true'}
        self.assertEqual(cli.check_env(e,'verify'),SOURCE)
        for key in ('CLOUDFLARE_D1_API_TOKEN','CLOUDFLARE_API_TOKEN','CLOUDFLARE_ACCOUNT_ID'):
            with self.assertRaises(ValueError):cli.check_env({**e,key:'synthetic-secret-denied'},'verify')
    def test_review_diagnostic_allowlist_no_secret_leak(self):
        import io,contextlib
        def fail(exc):raise exc
        out=io.StringIO()
        sentinel='private-token-value-do-not-log'
        with contextlib.redirect_stderr(out):
            self.assertEqual(cli.review_check('public_readback',lambda:'ordinary-value'),'ordinary-value')
            for e in (ValueError('HTML19 scoped HTML readback differs'),ValueError(sentinel),KeyError(sentinel),OSError(sentinel)):
                with self.assertRaises(type(e)):cli.review_check('public_readback',fail,e)
            with self.assertRaises(ValueError):cli.review_check(sentinel,lambda:None)
        events=[json.loads(line) for line in out.getvalue().splitlines()]
        self.assertEqual(events[0],{'event':'html19_review_phase','stage':'public_readback','status':'pass'})
        self.assertEqual(events[1]['reason'],'html_observation_identity')
        self.assertEqual([x['reason'] for x in events[2:]],['unclassified']*3)
        self.assertNotIn(sentinel,out.getvalue());self.assertNotIn('ordinary-value',out.getvalue());self.assertNotIn('HTML19 scoped HTML readback differs',out.getvalue())
    def test_review_failure_has_no_artifact_and_no_retry(self):
        from types import SimpleNamespace
        from unittest.mock import Mock
        import io,contextlib
        verify=Mock();pointer=Mock(return_value=h.fixed_prior_pointer());row=Mock(return_value=self.args['prior_row'])
        read=Mock(side_effect=ValueError('HTML19 scoped HTML readback differs'))
        write=Mock();out=io.StringIO()
        with patch.object(cli,'check_env',return_value=SOURCE),patch.object(cli,'exact_source',return_value=(self.args['ledger_raw'],self.args['review_evidence_raw'])),patch.object(cli,'prior_receipt',return_value=(self.args['receipt_raw'],self.args['manifest_raw'])),patch.object(cli,'provider',return_value=(None,None,None,None,None,Mock(),verify,pointer,row)),patch.object(cli,'public_readback',read),patch.object(cli,'artifact',write),contextlib.redirect_stderr(out):
            with self.assertRaises(ValueError):cli.review_phase(None,None,None,{})
        verify.assert_called_once();pointer.assert_called_once();row.assert_called_once();read.assert_called_once();write.assert_not_called()
        self.assertEqual(json.loads(out.getvalue().splitlines()[-1]),{'event':'html19_review_phase','stage':'public_readback','status':'hold','category':'value','reason':'html_observation_identity'})
    def test_public_body_diagnoses_exact_variants_only_no_acceptance_relaxation(self):
        import contextlib,io
        out=io.StringIO(); expected,raw,legacy,scroll=cli.HTML19_PUBLIC_REPRESENTATION_PINS[0]
        with contextlib.redirect_stderr(out):
            for actual in (raw,legacy,scroll,'a'*64,expected):
                cli.diagnose_html_body(1,expected,actual,1234)
            cli.diagnose_html_body(20,expected,raw,1234)
            for vals in ((0,expected,raw,1234),(39,expected,raw,1234),(1,'private-sentinel',raw,1234),
                         (1,expected,'private-sentinel',1234),(1,expected,raw,-1),(1,'b'*64,raw,1)):
                cli.diagnose_html_body(*vals)
        events=[json.loads(line) for line in out.getvalue().splitlines()]
        self.assertEqual([x['variant'] for x in events],['raw_archive','legacy_rewrite_only','scroll_only','unrecognized_body','raw_archive'])
        self.assertEqual([x['ordinal'] for x in events],[1,1,1,1,20])
        self.assertNotIn('private-sentinel',out.getvalue())
        self.assertTrue(all(set(x)=={'event','ordinal','field','variant','actual_sha256','actual_bytes','expected_sha256','raw_archive_sha256'} for x in events))
        # Neither an exactly known alternate representation nor a different
        # digest can pass the actual verifier. All old observation fields
        # remain strict, with no permission or data changes.
        ledger={'rows':[{'after_public_html':'listiny/doc-fixture-'+str(i)+'.html','html_body_sha256':pin[0]} for i,pin in enumerate(cli.HTML19_PUBLIC_REPRESENTATION_PINS)]}
        obs=[{'host':host,'path':'/'+row['after_public_html'],'sha256':row['html_body_sha256'],'version':h.PRIOR_WORKER,'status':200,'mime':'text/html'} for host in h.HOSTS for row in ledger['rows']]
        self.assertTrue(h.HEX.fullmatch(h.verify_html_observations(ledger,obs)))
        for v in (raw,legacy,scroll,'a'*64):
            bad=copy.deepcopy(obs);bad[0]['sha256']=v
            with self.assertRaisesRegex(ValueError,'HTML19 scoped HTML readback differs'):
                h.verify_html_observations(ledger,bad)
    def test_public_readback_body_diagnostic_emitted_but_fails_closed(self):
        import contextlib,io
        from types import SimpleNamespace
        ledger={'rows':[{'after_public_html':'listiny/doc-fixture-'+str(i)+'.html','html_body_sha256':pin[0]} for i,pin in enumerate(cli.HTML19_PUBLIC_REPRESENTATION_PINS)]}
        # Synthetic HTTP response containing arbitrary non-matching body;
        # public_readback must retain the strict fail-closed verifier.
        out=io.StringIO();calls=[]
        def read(host,path,version):
            calls.append((host,path))
            if path in cli.PATHS.values():return b'{}',{'X-CannaInsider-Version':h.PRIOR_WORKER,'Content-Type':'application/json'}
            return b'private-sentinel-not-loggable-body',{'X-CannaInsider-Version':h.PRIOR_WORKER,'Content-Type':'text/html'}
        with patch.object(h,'read_ledger',return_value=ledger),contextlib.redirect_stderr(out):
            with self.assertRaisesRegex(ValueError,'HTML19 scoped HTML readback differs'):
                cli.public_readback(SimpleNamespace(read_public=read),b'fake')
        self.assertEqual(len(calls),48)
        events=[json.loads(line) for line in out.getvalue().splitlines()]
        self.assertEqual([x['ordinal'] for x in events],list(range(1,39)))
        self.assertTrue(all(x['variant']=='unrecognized_body' and x['actual_sha256']==h.sha(b'private-sentinel-not-loggable-body') for x in events))
        self.assertNotIn('private-sentinel',out.getvalue())
    def test_html19_exact_pinned_rum_terminal_core_only(self):
        from types import SimpleNamespace
        end=b'</body></html>'
        scroll=b'<link rel="stylesheet" href="/explorer/back-to-top.css" data-ci-scroll-style="r8.1"><script src="/explorer/back-to-top.js" defer data-ci-scroll-runtime="r8.1"></script>'
        prefix=b'<html><body>sealed content'+scroll
        core=prefix+end
        tag=b'<script>'+b'x'*349+b'</script>'
        digest=h.sha(core);pin=h.sha(tag)
        self.assertEqual(cli.HTML19_EXACT_RUM_SHA256,'8145d92c4eba0d04a147026653b971b44ce2dbec200264c94a232ce7d651a409')
        self.assertEqual(len(tag),cli.HTML19_EXACT_RUM_SIZE)
        api=SimpleNamespace(EXPLORER_EXACT_RUM_SHA256=pin,EXPLORER_EXACT_RUM_SIZE=366)
        with patch.object(cli,'HTML19_EXACT_RUM_SHA256',pin):
            self.assertEqual(cli.exact_html_core_identity(api,core,digest),(digest,digest,0))
            for lf in (b'',b'\n'):
                decorated=prefix+tag+lf+end
                self.assertEqual(cli.exact_html_core_identity(api,decorated,digest),(digest,h.sha(decorated),366+len(lf)))
            malformed=(prefix+tag.replace(b'x',b'y',1)+end,prefix+tag+b'\n\n'+end,prefix+tag+b' '+end,
                       prefix+tag*2+end,tag+core,core+tag,prefix+tag+end+end,
                       prefix+b'modification'+tag+end,prefix.replace(scroll,b'')+tag+end,
                       prefix+tag[:-1]+end,prefix+tag+end[:-1]+b'!',prefix+tag+end[:-1],prefix+tag+end+b'\n')
            for bad in malformed:
                with self.subTest(length=len(bad)):
                    self.assertEqual(cli.exact_html_core_identity(api,bad,digest),(h.sha(bad),h.sha(bad),0))
            decorated=prefix+tag+end
            for other in (SimpleNamespace(),SimpleNamespace(EXPLORER_EXACT_RUM_SHA256='f'*64,EXPLORER_EXACT_RUM_SIZE=366),
                          SimpleNamespace(EXPLORER_EXACT_RUM_SHA256=pin,EXPLORER_EXACT_RUM_SIZE=367)):
                self.assertEqual(cli.exact_html_core_identity(other,decorated,digest),(h.sha(decorated),h.sha(decorated),0))
            self.assertEqual(cli.exact_html_core_identity(api,decorated,'a'*64),(h.sha(decorated),h.sha(decorated),0))
    def test_html19_mixed_region_readback_proof_stable_and_wire_recorded(self):
        from types import SimpleNamespace
        import contextlib,io
        end=b'</body></html>'; tag=b'<script>'+b'x'*349+b'</script>'; pin=h.sha(tag)
        bodies={'/listiny/doc-fixture-'+str(i)+'.html':b'<html><body>test-'+str(i).encode()+b'<script src="/explorer/back-to-top.js"></script>'+end for i in range(19)}
        ledger={'rows':[{'after_public_html':p[1:],'html_body_sha256':h.sha(b)}for p,b in bodies.items()]}
        def api(decorated,invalid=False):
            def read(host,path,version):
                headers={'X-CannaInsider-Version':h.PRIOR_WORKER}
                if path in cli.PATHS.values():return b'{}',{**headers,'Content-Type':'application/json'}
                body=bodies[path]
                if decorated and host.endswith('www.cannainsider.eu'):
                    insert=tag.replace(b'x',b'y',1) if invalid else tag
                    body=body[:-len(end)]+insert+b'\n'+end
                return body,{**headers,'Content-Type':'text/html'}
            return SimpleNamespace(read_public=read,EXPLORER_EXACT_RUM_SHA256=pin,EXPLORER_EXACT_RUM_SIZE=366)
        out=io.StringIO()
        with patch.object(h,'read_ledger',return_value=ledger),patch.object(cli,'HTML19_EXACT_RUM_SHA256',pin),contextlib.redirect_stderr(out):
            pristine=cli.public_readback(api(False),b'fake')
            mixed=cli.public_readback(api(True),b'fake')
            self.assertEqual(mixed,pristine)
            self.assertEqual(h.verify_html_observations(ledger,mixed[1]),h.verify_html_observations(ledger,pristine[1]))
            with self.assertRaisesRegex(ValueError,'HTML19 scoped HTML readback differs'):
                cli.public_readback(api(True,True),b'fake')
        events=[json.loads(line) for line in out.getvalue().splitlines()]
        accepted=[x for x in events if x['event']=='html19_exact_pinned_rum']
        rejected=[x for x in events if x['event']=='html19_unpinned_terminal_candidate']
        self.assertEqual([x['ordinal'] for x in accepted],list(range(20,39)))
        self.assertEqual([x['ordinal'] for x in rejected],list(range(20,39)))
        self.assertTrue(all(x['inserted_bytes']==367 and x['rum_sha256']==pin and x['wire_sha256']!=x['core_sha256'] for x in accepted))
        self.assertTrue(all(set(x)=={'event','ordinal','candidate_sha256','inserted_bytes'} and x['candidate_sha256']==h.sha(tag.replace(b'x',b'y',1)) and x['inserted_bytes']==367 for x in rejected))
        self.assertNotIn(tag.decode(),out.getvalue())
    def test_workflow_no_parallel_writer_or_generic_fallthrough(self):
        s=(ROOT/'.github/workflows/cannainsider-publish.yml').read_text()
        self.assertEqual(s.count("group: ${{ github.ref == 'refs/heads/main' && 'evidence-lab-production'"),1)
        self.assertEqual(s.count("env.RELEASE_STATUS != 'a10_metadata_only' && env.RELEASE_STATUS != 'html_metadata_apply'"),4)
        self.assertEqual(s.count("name: Apply exact HTML19 D1 same-Worker CAS"),1)
        self.assertIn("status=html19_manual_only",s);self.assertIn("html19-protected-proof-${{ github.run_id }}-${{ github.run_attempt }}",s)

enc=h.enc;load=h.load
if __name__=='__main__':unittest.main(verbosity=2)
