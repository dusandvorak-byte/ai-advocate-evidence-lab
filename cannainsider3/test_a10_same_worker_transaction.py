"""Synthetic protected entry-point, exact scope and real SQLite stage/CAS.
No external service, provider secret, private report, production artifact or PDF.
The already-public reviewed ledger is used only for the exact typed scope.
"""
import copy
import io
import json
import os
import sqlite3
import sys
import unittest
import zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import importlib.util
ROOT=Path(__file__).resolve().parents[1]

def mod(name,path):
    s=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m

a=mod('a10',ROOT/'cannainsider3/a10-same-worker-transaction.py')
d1=mod('d1',ROOT/'cannainsider3/d1-runtime-state.py')
c=a.contract
AUTH='2'*40;TARGET='3'*40;SOURCE='1'*40

class ExactScope(unittest.TestCase):
    def setUp(self):
        self.ledger=(ROOT/a.LEDGER_PATH).read_bytes(); self.inv=a.reviewed_inventory(self.ledger)
        self.cap={'schema_version':1,'source_sha':SOURCE,'prior_release_sha':a.PRIOR_REV,'prior_worker_version':a.WORKER,
                  'documents':[],a.KIND:self.inv}
        self.inventory=a.enc({'schema_version':1,a.KIND:self.inv})
    def auth(self,raw=None):
        return a.enc({'schema_version':1,'authorization_scope':c.SCOPE,'authorized':True,'authorized_target_sha':SOURCE,
                      'capsule_sha256':a.sha(raw or a.enc(self.cap))})
    def test_exact_capsule_only(self):
        self.assertEqual(a.verify_capsule(a.enc(self.cap),self.auth(),self.ledger,self.inventory),self.cap)
        self.assertEqual(len(self.inv['corrections']),20);self.assertNotIn(a.HELD,{r['id'] for r in self.inv['corrections']})
    def test_generic_dispatch_remains_fail_closed(self):
        for fn in (lambda:c.verify_capsule(a.enc(self.cap),self.auth()),lambda:c.metadata_changes(self.cap),
                   lambda:c.metadata_corrected_registry(self.cap,{},set()),lambda:c.verify_metadata_correction(self.cap,{}, {},set()),
                   lambda:c.verify_append(self.cap,{},{})):
            with self.assertRaises(ValueError):fn()
    def test_new_owner_authorization_required(self):
        for k,v in [('authorized',False),('authorized_target_sha','9'*40),('capsule_sha256','8'*64),('authorization_scope','review')]:
            auth=a.load(self.auth());auth[k]=v
            with self.subTest(k=k),self.assertRaises(ValueError):a.verify_capsule(a.enc(self.cap),a.enc(auth),self.ledger,self.inventory)
    def test_mixed_or_modified_scope_never_admitted(self):
        mutations=[lambda r:r.update(web_assets={}),lambda r:r.update(documents=[{}]),lambda r:r.update(recipient_corrections=[]),
                   lambda r:r.update(prior_worker_version='0'*36),lambda r:r.update(prior_release_sha='0'*40),
                   lambda r:r[a.KIND]['corrections'].pop(),lambda r:r[a.KIND]['corrections'].append(r[a.KIND]['corrections'][0]),
                   lambda r:r[a.KIND]['corrections'][0].update(successor_sha256='0'*64),
                   lambda r:r[a.KIND].update(excluded_id='doc-other'),lambda r:r[a.KIND].update(individual_screen_sha256='0'*64)]
        for fn in mutations:
            raw=copy.deepcopy(self.cap);fn(raw);raw=a.enc(raw)
            with self.subTest(raw_len=len(raw)),self.assertRaises(ValueError):a.verify_capsule(raw,self.auth(raw),self.ledger,self.inventory)
        for ledger,inventory in ((self.ledger+b' ',self.inventory),(self.ledger,b'{"schema_version":1}')):
            with self.assertRaises(ValueError):a.verify_capsule(a.enc(self.cap),self.auth(),ledger,inventory)
    def test_held_scope_verified_in_historical_evidence(self):
        _,R=a.a10.exact_review(self.ledger)
        proof={'status':'a10_readonly_exact_sha_evidence_verified','source_sha':a.OLD_PROOF_SOURCE,'run_id':a.OLD_PROOF_RUN,
            'run_attempt':1,'review_ledger_sha256':a.a10.REVIEW_SHA,'production_authority':False,'private_policy_provenance_receipt_issued':False,
            'document_count':491,'changed_scope':{'canonical':21,'api':42,'slalom':3},'pdf_writes':0,'r2_writes':0,
            'history':{'historical_exclusion_verified':True,'historical_authorization_covers_this_repair':False},'release':{'synthetic':True},
            'records':[{**{k:r[k] for k in ('id','path','old_sha256','new_sha256','source_original_sha256','affected_slalom_rows')},
                         'hosts_verified':list(a.HOSTS)} for r in R.values()]}
        machine={'status':'a10_private_machine_review_completed','source_sha':a.OLD_PROOF_SOURCE,'proof_run':a.OLD_PROOF_RUN,
            'proof_attempt':1,'pinned_proof_sha256':a.sha(a.enc(proof)),'review_ledger_sha256':a.a10.REVIEW_SHA,'release':proof['release'],
            'scope':21,'production_authority':False,'human_privacy_review_required':True,'private_policy_provenance_receipt_issued':False,
            'pdf_writes':0,'r2_writes':0,'records':[{'id':k,'new_sha256':r['new_sha256'],'machine_gate_pass':True,
                'human_contextual_review':'PENDING','production_authority':False,'checks':{str(i):True for i in range(18)}} for k,r in R.items()]}
        pr,ma=map(a.enc,(proof,machine))
        with patch.multiple(a,OLD_PROOF_SHA=a.sha(pr),MACHINE_SHA=a.sha(ma)):
            self.assertEqual(a.verify_historical_evidence(self.ledger,pr,ma)['corrections'],self.inv['corrections'])
            for i in (0,1):
                args=[pr,ma];args[i]+=b' ';self.assertRaises(ValueError,a.verify_historical_evidence,self.ledger,*args)

class SnapshotFixture(ExactScope):
    def setUp(self):
        super().setUp();_,R=a.a10.exact_review(self.ledger)
        C={'documents':[{"id":k,"public":{"pdf":r['path'],"sha256":r['old_sha256'],"source_original_sha256":r['source_original_sha256']},
                         "metadata":{"synthetic":k}} for k,r in R.items()]}
        for i in range(a.COUNT-len(C['documents'])):
            key='doc-synthetic-'+str(i);C['documents'].append({'id':key,'public':{'pdf':'documents/synthetic/'+str(i)+'.pdf','sha256':a.sha(key.encode())}})
        A={'documents':[{'id':r['id'],'pdf':'/'+r['public']['pdf'],'sha256':r['public']['sha256'],'registry_sha256':r['public']['sha256']} for r in C['documents']],
           'counts':{'total':a.COUNT}}
        held=R[a.HELD];S={'rows':[{'id':i,'document_id':a.HELD,'pdf':held['path'],'pdf_sha256':held['old_sha256']} for i in sorted(a.HELD_SLALOM)]}
        for i,row in enumerate(C['documents'][21:21+a.SLALOM_COUNT-3]):
            S['rows'].append({'id':row['id']+'--CZ-TEST','document_id':row['id'],'pdf':row['public']['pdf'],'pdf_sha256':row['public']['sha256']})
        G=copy.deepcopy(C)
        for row in G['documents']:
            if row['id'] in R:row['public']['sha256']=R[row['id']]['new_sha256']
        manifest=a.enc({'documents':[{'canonical':r} for r in G['documents'][21:21+a.MANIFEST_COUNT]]})
        cr,ar,sr=map(a.enc,(C,A,S));snapshot=a.sha(cr+b'\0'+sr)
        release=a.enc({'version':a.WORKER,'runtime_revision':a.PRIOR_REV,'runtime_snapshot_sha256':snapshot,'scope':'d1-authoritative'})
        bodies={'release':release,'canonical':cr,'api':ar,'slalom':sr}
        expected={'canonical':a.sha(a.enc(a.target_registry(self.inv,C))),'api':a.sha(a.enc(a.target_registry(self.inv,A,api=True))), 'slalom':a.sha(sr)}
        self.pin=patch.multiple(a,PRIOR_SNAPSHOT=snapshot,MANIFEST_SHA=a.sha(manifest),GIT_CANONICAL_SHA=a.sha(a.enc(G)),
            PUBLIC_SHA={k:a.sha(v) for k,v in bodies.items()},TARGET_PUBLIC_SHA=expected)
        self.pin.start();self.addCleanup(self.pin.stop)
        self.args={'cap':self.cap,'ledger_raw':self.ledger,'prior_row':{**a.fixed_prior_pointer(),'canonical_json':cr.decode(),'slalom_json':sr.decode()},
            'public':{h:copy.deepcopy(bodies) for h in a.HOSTS},'manifest_raw':manifest,
            'git_aliases':{'data/documents-2026.json':a.enc(G),'web/data/documents-2026.json':a.enc(G)},'auth':AUTH,'target_revision':TARGET}
        self.seal,self.nc,self.ns=a.derive_plan(**self.args)
        self.expected={'release':a.enc({'version':a.WORKER,'runtime_revision':TARGET,'runtime_snapshot_sha256':self.seal['target_pointer']['snapshot_sha256'],'scope':'d1-authoritative'}),
            'canonical':self.nc,'api':a.enc(a.target_registry(self.inv,A,api=True)),'slalom':sr}
    def test_precise_changes_and_unchanged_held(self):
        old=a.idx(a.load(self.args['public'][a.HOSTS[0]]['canonical'])['documents']);new=a.idx(a.load(self.nc)['documents'])
        self.assertEqual(sum(r!=new[k] for k,r in old.items()),20);self.assertEqual(new[a.HELD],old[a.HELD]);self.assertEqual(self.ns,self.args['public'][a.HOSTS[0]]['slalom'])
        self.assertEqual(self.seal['git_tree_changes'],0);self.assertEqual(self.seal['prior_pointer']['manifest_sha256'],self.seal['target_pointer']['manifest_sha256'])
        self.assertEqual(self.seal['worker_writes'],0);self.assertEqual(self.seal['r2_writes'],0)
        self.assertNotIn('canonical_json',a.enc(self.seal).decode());self.assertNotIn('slalom_json',a.enc(self.seal).decode())
    def test_raw_provider_git_and_public_drift_fails_closed(self):
        mutations=[lambda kw:kw['prior_row'].update(authorization_sha='f'*40),lambda kw:kw['prior_row'].update(canonical_json=kw['prior_row']['canonical_json']+' '),
            lambda kw:kw['prior_row'].update(snapshot_sha256='f'*64),lambda kw:kw['public'][a.HOSTS[0]].update(api=b'{}'),
            lambda kw:kw.update(manifest_raw=kw['manifest_raw']+b' '),lambda kw:kw['git_aliases'].update({'web/data/documents-2026.json':b'{}'}),
            lambda kw:kw.update(target_revision=a.PRIOR_REV),lambda kw:kw.update(auth='not-authorized')]
        for fn in mutations:
            args=copy.deepcopy(self.args);fn(args)
            with self.subTest(fn=fn),self.assertRaises(ValueError):a.derive_plan(**args)
    def test_reconstruct_exact_predecessor_after_interrupted_apply(self):
        args={**self.args,'public':{h:self.expected for h in a.HOSTS},'already_active':True}
        self.assertEqual(a.derive_plan(**args)[0],self.seal)
        args['public'][a.HOSTS[1]]={**self.expected,'slalom':b'{}'}
        with self.assertRaises(ValueError):a.derive_plan(**args)
    def test_final_readback_exact_hosts(self):
        a.verify_readback(self.seal,{h:self.expected for h in a.HOSTS});a.verify_readback(self.seal,self.args['public'],rollback=True)
        for key in ('canonical','api','slalom','release'):
            obs={h:{**self.expected,key:b'{}'} for h in a.HOSTS}
            with self.subTest(key=key),self.assertRaises(ValueError):a.verify_readback(self.seal,obs)
    def db(self):
        db=sqlite3.connect(':memory:');db.row_factory=sqlite3.Row
        db.executescript('''CREATE TABLE runtime_release(revision TEXT PRIMARY KEY,authorization_sha TEXT NOT NULL,manifest_sha256 TEXT NOT NULL,snapshot_sha256 TEXT NOT NULL,canonical_json TEXT NOT NULL,slalom_json TEXT NOT NULL,document_count INTEGER NOT NULL); CREATE TABLE runtime_pointer(singleton INTEGER PRIMARY KEY,revision TEXT NOT NULL REFERENCES runtime_release(revision)); CREATE TABLE runtime_snapshot_chunks(revision TEXT NOT NULL,component TEXT NOT NULL,ordinal INTEGER NOT NULL,payload TEXT NOT NULL,PRIMARY KEY(revision,component,ordinal));''')
        old=self.args['prior_row'];columns=tuple(a.POINTER_FIELDS)+('canonical_json','slalom_json')
        db.execute('INSERT INTO runtime_release('+','.join(columns)+') VALUES(?,?,?,?,?,?,?)',tuple(old[k] for k in columns));db.execute('INSERT INTO runtime_pointer VALUES(1,?)',(old['revision'],))
        def read_row(rev,allow_missing=False):
            row=db.execute('SELECT * FROM runtime_release WHERE revision=?',(rev,)).fetchone()
            if row is None:
                self.assertTrue(allow_missing);return None
            return dict(row)
        def ptr():
            row=db.execute('SELECT r.* FROM runtime_pointer p JOIN runtime_release r ON r.revision=p.revision').fetchone()
            return {k:row[k] for k in a.POINTER_FIELDS}
        calls=[]
        def stage(sql):calls.append('stage');db.executescript(sql)
        def switch(sql):calls.append('switch');db.execute(sql)
        tr={'seal':self.seal,'parts':{'canonical':self.nc,'slalom':self.ns},'guard':lambda:None,'pointer':ptr,
            'read_row':read_row,'stage':stage,'switch':switch,'readback':lambda:a.verify_readback(self.seal,{h:self.expected for h in a.HOSTS}),
            'rollback_readback':lambda:calls.append('rollback-readback'),'d1':d1}
        return db,ptr,calls,tr
    def test_real_sqlite_stage_then_CAS_same_worker_and_NOOP(self):
        db,ptr,calls,tr=self.db();self.assertEqual(a.transition(**tr),'switched');self.assertEqual(ptr(),self.seal['target_pointer']);self.assertEqual(calls,['stage','switch'])
        self.assertEqual(a.transition(**tr),'already_live_noop');self.assertEqual(calls,['stage','switch']);self.assertEqual(db.execute('SELECT COUNT(*) FROM runtime_release').fetchone()[0],2)
    def test_real_failed_readback_rolls_back_and_reuses_staged(self):
        db,ptr,calls,tr=self.db()
        def fail():raise ValueError('readback unavailable')
        with self.assertRaises(ValueError):a.transition(**{**tr,'readback':fail})
        self.assertEqual(ptr(),self.seal['prior_pointer']);self.assertEqual(calls,['stage','switch','switch','rollback-readback'])
        self.assertEqual(a.transition(**tr),'switched');self.assertEqual(calls[-1],'switch');self.assertEqual(calls.count('stage'),1)
    def test_foreign_pointer_never_rolls_back_or_stages(self):
        db,ptr,calls,tr=self.db();tr['pointer']=lambda:{'revision':'foreign'}
        with self.assertRaises(ValueError):a.transition(**tr)
        self.assertEqual(calls,[])
    def test_tampered_inactive_row_rejected_before_switch(self):
        db,ptr,calls,tr=self.db()
        orig=tr['stage']
        def stage(sql):orig(sql);db.execute('UPDATE runtime_release SET canonical_json=? WHERE revision=?',('{}',TARGET))
        with self.assertRaises(ValueError):a.transition(**{**tr,'stage':stage})
        self.assertEqual(ptr(),self.seal['prior_pointer']);self.assertEqual(calls,['stage'])

class Incident494(SnapshotFixture):
    def test_exact_five_column_pointer_sql_real_db_and_shape(self):
        db,ptr,calls,tr=self.db()
        def query(sql):
            self.assertEqual(sql,a.D1_POINTER_READ)
            return [dict(row) for row in db.execute(sql).fetchall()]
        self.assertEqual(a.read_pointer_identity(query),ptr())
        self.assertEqual(calls,[])
        for bad in ([],[{}],[{**ptr(),"raw":"do not log"}],[{**ptr(),"document_count":"492"}]):
            with self.subTest(bad_count=len(bad)),self.assertRaises(ValueError):
                a.read_pointer_identity(lambda _:bad)
    def test_diagnostic_never_logs_sensitive_exception_or_arbitrary_label(self):
        from contextlib import redirect_stderr
        private="sensitive raw data and credential"
        out=io.StringIO()
        with redirect_stderr(out):
            def fail():raise ValueError(private)
            with self.assertRaises(ValueError):a.diagnostic('pointer_read',fail)
            def provider():raise ValueError("D1 query HTTP 503 provider codes 1000,1001")
            with self.assertRaises(ValueError):a.diagnostic('pointer_read',provider)
            with self.assertRaises(ValueError):a.diagnostic(private,lambda:None)
        events=[json.loads(line) for line in out.getvalue().splitlines()]
        self.assertEqual(events,[{"event":"a10_phase","stage":"pointer_read","status":"hold","category":"value"},
           {"event":"a10_phase","stage":"pointer_read","status":"hold","category":"value",
            "http_status":503,"provider_codes":[1000,1001]}])
        self.assertNotIn(private,out.getvalue())
    def test_readonly_incident_observation_absent_or_exact_staged_with_chunks(self):
        db,ptr,calls,tr=self.db();old=ptr();target=self.seal['target_pointer'];tree="a"*40
        def sync_for(valid=True):
            def api(path):
                if path.endswith(TARGET):
                    return {"parents":[{"sha":a.PRIOR_REV}],"message":"CannaInsider exact public capsule "+AUTH,
                            "tree":{"sha":tree if valid else "b"*40}}
                self.assertEqual(path,"git/commits/"+a.PRIOR_REV)
                return {"tree":{"sha":tree}}
            return SimpleNamespace(api=api,direct_revision=lambda auth:TARGET)
        def query(sql):
            self.assertEqual(sql,a.FAILED_494_CHUNKS_READ)
            return [dict(row) for row in db.execute(sql).fetchall()]
        with patch.multiple(a,FAILED_494_AUTH=AUTH,FAILED_494_TARGET=TARGET,
                FAILED_494_SNAPSHOT=target['snapshot_sha256'],FAILED_494_CHUNKS_READ=
                "SELECT COUNT(*) AS chunk_count FROM runtime_snapshot_chunks WHERE revision='"+TARGET+"'"):
            # Stage absence is an observation, not a reconstruction.
            result=a.observe_failed_494(sync_for(),query,tr['read_row'],old)
            self.assertEqual(result['inactive_target'],'absent');self.assertEqual(result['remaining_chunks'],0)
            sql,_=d1.recipient_stage_sql(tr['parts'],TARGET,AUTH,a.MANIFEST_SHA,a.PRIOR_REV,a.PRIOR_SNAPSHOT,a.COUNT)
            db.executescript(sql)
            db.execute("INSERT INTO runtime_snapshot_chunks VALUES(?,?,?,?)",(TARGET,"canonical",0,"private"))
            original=list(db.iterdump())
            result=a.observe_failed_494(sync_for(),query,tr['read_row'],old)
            self.assertEqual(result['inactive_target'],'exact_present');self.assertEqual(result['remaining_chunks'],1)
            self.assertEqual(list(db.iterdump()),original);self.assertEqual(ptr(),old);self.assertEqual(calls,[])
            with self.assertRaises(ValueError):a.observe_failed_494(sync_for(False),query,tr['read_row'],old)
            with self.assertRaises(ValueError):a.observe_failed_494(sync_for(),query,tr['read_row'],target)
            db.execute("UPDATE runtime_release SET canonical_json='{}' WHERE revision=?",(TARGET,))
            with self.assertRaises(ValueError):a.observe_failed_494(sync_for(),query,tr['read_row'],old)
    def test_failed_pointer_prevents_all_mutation(self):
        db,ptr,calls,tr=self.db()
        def fail():raise ValueError("D1 diagnostic failure")
        with self.assertRaises(ValueError):a.transition(**{**tr,'pointer':fail})
        self.assertEqual(calls,[]);self.assertEqual(ptr(),self.seal['prior_pointer'])

class ProtectedEntry(SnapshotFixture):
    def env(self,phase='verify',apply=False):
        return {'GITHUB_ACTIONS':'true','GITHUB_REPOSITORY':a.REPO,'GITHUB_REF':'refs/heads/main','GITHUB_EVENT_NAME':'workflow_dispatch','GITHUB_JOB':{'verify':'verify-release','git':'create-public-revision','dryrun':'production','apply':'production','final':'final-readback'}[phase],
            'PUBLISH_OPERATION':a.OPERATION,'AUTH_SHA':AUTH,'GITHUB_SHA':AUTH,'METADATA_PRIOR_RECEIPT':str(a.PRIOR_RUN),'PRIOR_RECEIPT_RUN':str(a.PRIOR_RUN),
            'RECIPIENT_DRY_RUN':'false' if apply else 'true','RECIPIENT_APPLY':'true' if apply else 'false','GITHUB_RUN_ID':'789','GITHUB_RUN_ATTEMPT':'1'}
    def test_only_exact_protected_manual_phase(self):
        for phase in ('verify','git','dryrun','apply','final'):
            env=self.env(phase,apply=phase in ('apply','final'));self.assertEqual(a.check_env(env,phase),AUTH)
            for k,v in (('GITHUB_ACTIONS','false'),('GITHUB_EVENT_NAME','push'),('GITHUB_JOB','other'),('GITHUB_REF','refs/heads/other'),('PUBLISH_OPERATION','publish'),('AUTH_SHA','f'*40)):
                with self.subTest(phase=phase,k=k),self.assertRaises(ValueError):a.check_env({**env,k:v},phase)
        for flags in ({'RECIPIENT_DRY_RUN':'false','RECIPIENT_APPLY':'false'},{'RECIPIENT_DRY_RUN':'true','RECIPIENT_APPLY':'true'}):
            with self.assertRaises(ValueError):a.check_env({**self.env(),**flags},'verify')
    def proof_fake(self,change=None,run_change=None,job_change=None,artifact_change=None):
        raw=a.enc(self.cap); proof={'status':'a10_dry_run_verified','run_id':123,'run_attempt':1,'capsule_sha256':a.sha(raw),'plan':self.seal,'pdf_gets':40,'production_authority':False}
        if change:proof.update(change)
        inner=a.enc(proof);buf=io.BytesIO()
        with zipfile.ZipFile(buf,'w') as archive:archive.writestr('proof.json',inner)
        zipped=buf.getvalue();env={**self.env(apply=True),'PROOF_RUN':'123','PROOF_ATTEMPT':'1','PROOF_ARTIFACT':'456','PROOF_ZIP_SHA':a.sha(zipped),'PROOF_INNER_SHA':a.sha(inner)}
        prod={'id':123,'run_attempt':1,'path':a.WORKFLOW,'status':'completed','conclusion':'success','event':'workflow_dispatch','head_branch':'main','head_sha':AUTH,
              'head_repository':{'full_name':a.REPO},'repository':{'full_name':a.REPO}}
        if run_change:prod.update(run_change)
        jobs=[{'name':k,'conclusion':'success','steps':[]} for k in ('verify-contract','verify-release','create-public-revision','production')]
        jobs[-1]['steps']=[{'name':'Verify A10 same-Worker dry-run (no D1 writes)','conclusion':'success'}]
        jobs.append({'name':'final-readback','conclusion':'skipped','steps':[]})
        if job_change:jobs[-2]['steps'][0]['conclusion']=job_change
        art={'id':456,'name':'cannainsider-a10-dry-run-123-1','expired':False,'size_in_bytes':len(zipped),'digest':'sha256:'+a.sha(zipped)}
        if artifact_change:art.update(artifact_change)
        fake=SimpleNamespace(api=lambda path,raw=False:{'actions/runs/123/attempts/1':prod,'actions/runs/123/attempts/1/jobs?per_page=100':{'jobs':jobs,'total_count':len(jobs)},
            'actions/runs/123/artifacts?per_page=100':{'artifacts':[art],'total_count':1},'actions/artifacts/456/zip':zipped}[path])
        return a.read_proof(fake,env,self.cap,raw,TARGET)
    def test_exact_separate_dryrun_artifact_and_run(self):
        self.assertEqual(self.proof_fake()['plan'],self.seal)
        for case in ({'change':{'pdf_gets':39}}, {'change':{'production_authority':True}}, {'run_change':{'head_sha':'f'*40}},
            {'run_change':{'conclusion':'failure'}},{'job_change':'skipped'}, {'artifact_change':{'expired':True}}, {'artifact_change':{'digest':'sha256:'+'f'*64}}):
            with self.subTest(case=case),self.assertRaises(ValueError):self.proof_fake(**case)
    def test_existing_workflow_has_only_serialized_manual_typed_route(self):
        text=(ROOT/'.github/workflows/cannainsider-publish.yml').read_text()
        self.assertIn("test \"$PUBLISH_OPERATION\" != a10_metadata_only",text)
        self.assertIn('status=a10_manual_only',text)
        self.assertIn('evidence-lab-production',text)
        self.assertEqual(text.count('a10-same-worker-transaction.py --phase apply'),1);self.assertEqual(text.count('a10-same-worker-transaction.py --phase dryrun'),1)
        self.assertIn("if: env.RELEASE_STATUS != 'recipient_metadata_only' && env.RELEASE_STATUS != 'a10_metadata_only'",text)
        self.assertIn('Retain sealed A10 hashes only (no raw D1 or PDF)',text)
        self.assertIn('needs.verify-release.outputs.proven_revision == needs.create-public-revision.outputs.public_revision',text)
        self.assertNotIn('path: ${{ runner.temp }}/a10-stage.sql',text)

if __name__=='__main__':unittest.main(verbosity=2)
