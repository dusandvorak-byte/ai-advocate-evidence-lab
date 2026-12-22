import base64
import copy
from contextlib import ExitStack
import importlib.util
import json
from pathlib import Path
import unittest
from unittest.mock import patch

HERE=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('sync_recipient_git',HERE/'sync-public-mirrors.py')
sync=importlib.util.module_from_spec(spec);spec.loader.exec_module(sync)
encode=lambda x: json.dumps(x,separators=(',',':'),ensure_ascii=False).encode()
AUTH='a'*40
SRC='b'*40
BEFORE='c'*40
PRIOR='d'*40
OLD='657d7d32-6a0d-40ec-8bfc-9180aa113797'

class RecipientGitPlanTest(unittest.TestCase):
    def setUp(self):
        self.change={'id':'doc-existing','issue_date':'2026-12-13','pdf':'/documents/existing.pdf','sha256':'3'*64,
                     'recipient':{'institution_id':'EU-EUDA','role':'primary'}}
        self.cap={'schema_version':1,'source_sha':SRC,'prior_release_sha':PRIOR,
                  'prior_worker_version':OLD,'documents':[],'recipient_corrections':[self.change]}
        self.cap_bytes=encode(self.cap)
        self.auth_bytes=encode({'schema_version':1,'authorization_scope':sync.capsule_contract.SCOPE,'authorized':True,
                                'authorized_target_sha':SRC,'capsule_sha256':sync.digest(self.cap_bytes)})
        self.source_bytes=encode({'schema_version':1,'recipient_corrections':[self.change]})
        self.doc={'id':'doc-existing','issue_date':'2026-12-13','document_type':'user_submission',
                  'submission_side':'outgoing_from_user_or_alliance','user_title':'preserve',
                  'public':{'pdf':'documents/existing.pdf','sha256':'3'*64,'verification_status':'published'}}
        self.prior={'documents':[self.doc],'legacy_field':'retain'}
        self.public={'documents':[{k:v for k,v in self.change.items() if k!='recipient'}],'counts':{'total':1}}
        self.receipt={'status':'live_readback_verified','runtime_version':OLD,'target_sha':PRIOR,
                      'runtime_module_sha256':'5'*64,'hosts':[{'host':h,'registry_count':1} for h in sync.HOSTS]}
        self.release={'scope':'d1-authoritative','version':OLD,'runtime_revision':PRIOR,'runtime_snapshot_sha256':'6'*64}
        self.by_path={'data/documents-2026.json':encode(self.prior),'web/data/documents-2026.json':encode(self.prior),
                      'data/institutions.json':encode({'institutions':[{'id':'EU-EUDA'}]}),
                      'web/data/institutions.json':encode({'institutions':[{'id':'EU-EUDA'}]})}
        self.tree={p:{'type':'blob','mode':'100644','sha':sync.git_object_sha(x),'size':len(x)}
                   for p,x in self.by_path.items()}
        for p in ('.source-commit','web/.source-commit','documents/existing.pdf','web/documents/existing.pdf'):
            self.tree[p]={'type':'blob','mode':'100644','sha':'9'*40,'size':15}

    def raw(self,path,commit):
        d={(sync.AUTH_PATH,AUTH):self.auth_bytes,(sync.CAPSULE_PATH,AUTH):self.cap_bytes,
           (sync.RECIPIENT_SOURCE_PATH,SRC):self.source_bytes}
        return d[(path,commit)]

    def api(self,path):
        if path=='git/commits/'+AUTH:return {'parents':[{'sha':SRC}]}
        if path=='git/commits/'+SRC:return {'parents':[{'sha':BEFORE}]}
        if path=='compare/'+SRC+'...'+AUTH:
            return {'status':'ahead','total_commits':1,'files':[{'filename':f,'status':'modified'} for f in (sync.AUTH_PATH,sync.CAPSULE_PATH)]}
        if path=='compare/'+BEFORE+'...'+SRC:
            return {'status':'ahead','total_commits':1,'files':[{'filename':sync.RECIPIENT_SOURCE_PATH,'status':'modified'}]}
        raise AssertionError(path)

    def fake_read(self,host,path):
        self.assertIn(host,sync.HOSTS)
        self.assertIn(path,('/api/release','/api/registry'))
        return encode(self.release if path=='/api/release' else self.public),OLD

    def fake_blob(self,path,tree):
        self.assertNotIn(path,('.source-commit','web/.source-commit','documents/existing.pdf','web/documents/existing.pdf'))
        return self.by_path[path]

    def test_exact_git_only_plan_no_pdf_or_marker_reads_or_writes(self):
        with patch.object(sync,'branch',return_value=AUTH),patch.object(sync,'api',side_effect=self.api),\
             patch.object(sync,'raw',side_effect=self.raw),patch.object(sync,'receipt_for',return_value=self.receipt),\
             patch.object(sync,'release_tree',return_value=self.tree),patch.object(sync,'git_blob',side_effect=self.fake_blob) as b,\
             patch.object(sync,'read_host_raw',side_effect=self.fake_read) as reads,patch.object(sync,'write_api') as write:
            plan,tree,entries,blobs=sync.make_recipient_git_revision(AUTH,self.cap_bytes,345)
            self.assertEqual(plan['status'],'recipient_metadata_only')
            self.assertEqual(plan['runtime_snapshot_sha256'],'6'*64)
            self.assertEqual(len(blobs),1)
            self.assertEqual(set(entries),{'data/documents-2026.json','web/data/documents-2026.json'})
            oid,next_bytes=next(iter(blobs.items()))
            self.assertEqual(set(entries.values()),{oid})
            target=json.loads(next_bytes)
            self.assertEqual(target['legacy_field'],'retain')
            self.assertEqual(target['documents'][0]['public'],self.doc['public'])
            self.assertEqual(target['documents'][0]['justice_slalom']['recipients'],[self.change['recipient']])
            self.assertIs(tree,self.tree);self.assertEqual(b.call_count,4);self.assertEqual(reads.call_count,6)
            write.assert_not_called()
            with self.assertRaisesRegex(ValueError,'no writes'):
                sync.make_recipient_git_revision(AUTH,self.cap_bytes,345,create=True)
            with self.assertRaisesRegex(ValueError,'no writes'):
                sync.direct_authorization(AUTH,self.cap_bytes)
            write.assert_not_called()

    def test_fake_provider_create_reuse_and_stale_pre_ref(self):
        new, tree_oid, base_oid='a0'*20,'b0'*20,'c0'*20
        fake_ref=None
        new_tree=copy.deepcopy(self.tree)
        written={}
        calls=[]
        stale=False
        invalid_parent=False
        corrupt_tree=False
        def provider_read(path):
            if path=='git/commits/'+PRIOR:return {'tree':{'sha':base_oid}}
            if path=='git/commits/'+new:
                return {'tree':{'sha':tree_oid},'parents':[{'sha':SRC if invalid_parent else PRIOR}],
                        'message':'CannaInsider exact public capsule '+AUTH}
            return self.api(path)
        def provider_write(path,doc):
            nonlocal fake_ref
            calls.append(path)
            if path=='git/blobs':
                raw=base64.b64decode(doc['content'])
                oid=sync.git_object_sha(raw)
                written[oid]=raw
                return {'sha':oid}
            if path=='git/trees':
                self.assertEqual(doc['base_tree'],base_oid)
                self.assertEqual({e['path'] for e in doc['tree']},set(list(self.by_path)[:2]))
                for e in doc['tree']:
                    new_tree[e['path']]={**e,'size':len(written[e['sha']])}
                if corrupt_tree:new_tree['web/.source-commit']['sha']='7'*40
                return {'sha':tree_oid}
            if path=='git/commits':
                self.assertEqual(doc['parents'],[PRIOR])
                if stale:self.release['runtime_snapshot_sha256']='7'*64
                return {'sha':new}
            if path=='git/refs':
                self.assertIsNone(fake_ref)
                fake_ref=doc['sha']
                return {**doc,'object':{'sha':fake_ref}}
            raise AssertionError(path)
        def blob(path,tree):
            return written[tree[path]['sha']] if tree is new_tree else self.fake_blob(path,tree)
        env={'GITHUB_RUN_ID':'987','GITHUB_ACTIONS':'true','GITHUB_REF':'refs/heads/main',
             'GITHUB_REPOSITORY':sync.REPO,'GITHUB_SHA':AUTH,'GITHUB_EVENT_NAME':'push',
             'CANNAINSIDER_RECIPIENT_GIT_WRITE':'true'}
        with ExitStack() as stack:
            stack.enter_context(patch.dict(sync.os.environ,env,clear=True))
            for name,kwargs in {
                'branch':{'return_value':AUTH}, 'api':{'side_effect':provider_read},
                'raw':{'side_effect':self.raw}, 'receipt_for':{'return_value':self.receipt},
                'release_tree':{'side_effect':lambda ref: self.tree if ref==PRIOR else new_tree},
                'git_blob':{'side_effect':blob}, 'read_host_raw':{'side_effect':self.fake_read},
                'direct_revision':{'side_effect':lambda auth:fake_ref}, 'write_api':{'side_effect':provider_write},
            }.items():
                stack.enter_context(patch.object(sync,name,**kwargs))
            def run():
                return sync.make_recipient_git_revision(AUTH,self.cap_bytes,345,create=True,publication_run=987)
            result=run()
            self.assertEqual((result['status'],result['release_mode'],result['target_sha']),
                             ('revision_ready','recipient_metadata_only',new))
            self.assertEqual(calls,['git/blobs','git/trees','git/commits','git/refs'])
            self.assertEqual(run(),result)
            self.assertEqual(len(calls),4)
            self.assertEqual(new_tree['documents/existing.pdf'],self.tree['documents/existing.pdf'])
            self.assertEqual(new_tree['web/.source-commit'],self.tree['web/.source-commit'])
            fake_ref=None
            calls.clear()
            invalid_parent=True
            with self.assertRaisesRegex(ValueError,'unexpected public commit readback'):run()
            self.assertNotIn('git/refs',calls)
            invalid_parent=False
            corrupt_tree=True
            with self.assertRaisesRegex(ValueError,'unexpected tree'):run()
            self.assertNotIn('git/refs',calls)
            corrupt_tree=False
            new_tree['web/.source-commit']=self.tree['web/.source-commit']
            stale=True
            with self.assertRaisesRegex(ValueError,'serving predecessor moved'):run()
            self.assertNotIn('git/refs',calls)
            with self.assertRaisesRegex(ValueError,'no writes'):
                sync.make_recipient_git_revision(AUTH,self.cap_bytes,345,create=True,publication_run=123)

    def test_recipient_recovery_exact_old_authority_no_live_or_writes(self):
        target,head='e'*40,'f'*40
        old_public=encode({"documents":[self.doc]})
        public_digest=sync.digest(old_public)
        attempt={'id':123,'run_attempt':1,'path':sync.DIRECT_PUBLISH,'event':'workflow_dispatch','head_branch':'main',
                 'head_sha':AUTH,'repository':{'full_name':sync.REPO},'head_repository':{'full_name':sync.REPO},
                 'status':'completed'}
        with patch.object(sync,'git_blob',side_effect=self.fake_blob):
            entries,blobs=sync.recipient_git_entries(self.cap,self.tree,self.public)
        target_tree=copy.deepcopy(self.tree)
        for k,oid in entries.items():
            target_tree[k].update(sha=oid,size=len(blobs[oid]))
        def fake_api(path):
            if path in ('actions/runs/123','actions/runs/123/attempts/1'):return attempt
            if path=='compare/'+AUTH+'...'+head:return {'status':'ahead'}
            if path=='git/commits/'+target:return {'parents':[{'sha':PRIOR}],'message':'CannaInsider exact public capsule '+AUTH}
            return self.api(path)
        def fake_blob(path,tree):
            return blobs[tree[path]['sha']] if tree is target_tree else self.fake_blob(path,tree)
        with ExitStack() as stack:
            mocks={}
            for name,kwargs in {
                'branch':{'return_value':head}, 'api':{'side_effect':fake_api},
                'raw':{'side_effect':self.raw}, 'receipt_for':{'return_value':self.receipt},
                'release_tree':{'side_effect':lambda ref: self.tree if ref==PRIOR else target_tree},
                'git_blob':{'side_effect':fake_blob}, 'read_host_raw':{},
                'direct_revision':{'return_value':target}, 'write_api':{},
            }.items():
                mocks[name]=stack.enter_context(patch.object(sync,name,**kwargs))
            def run(**kwargs):
                args=dict(original_run=123,original_attempt=1,prior_public_canonical=old_public,
                          prior_public_canonical_sha256=public_digest)
                args.update(kwargs)
                return sync.verify_recipient_git_recovery(AUTH,self.cap_bytes,345,target,head,**args)
            cap,receipt,guard=run()
            self.assertEqual((cap,receipt),(self.cap,self.receipt))
            guard()
            with self.assertRaisesRegex(ValueError,'canonical digest'):
                run(prior_public_canonical=b'{}')
            wrong=encode({"documents":[{**self.doc,"public":{"pdf":"documents/other.pdf","sha256":"0"*64}}]})
            with self.assertRaisesRegex(ValueError,'exact live PDF identity'):
                run(prior_public_canonical=wrong,prior_public_canonical_sha256=sync.digest(wrong))
            attempt['run_attempt']=2
            with self.assertRaisesRegex(ValueError,'exact workflow attempt'):run()
            attempt['run_attempt']=1
            attempt['status']='in_progress'
            with self.assertRaisesRegex(ValueError,'producer not trusted'):run()
            attempt['status']='completed'
            with self.assertRaisesRegex(ValueError,'current-head recipient correction Git plan'):
                sync.direct_authorization(AUTH,self.cap_bytes,recovery_head=head,recipient_git_plan=True)
            mocks['direct_revision'].return_value=PRIOR
            with self.assertRaisesRegex(ValueError,'immutable public release moved'):guard()
            mocks['direct_revision'].return_value=target
            target_tree["web/.source-commit"]["sha"]='0'*40
            with self.assertRaisesRegex(ValueError,'unexpected tree'):guard()
            mocks['read_host_raw'].assert_not_called()
            mocks['write_api'].assert_not_called()

    def test_authorized_git_source_rejects_unrelated_or_changed_inventory(self):
        def mixed(path):
            q=self.api(path)
            if path=='compare/'+BEFORE+'...'+SRC:
                q['files'].append({'filename':'web/forbidden.pdf','status':'modified'})
            return q
        with patch.object(sync,'branch',return_value=AUTH),patch.object(sync,'api',side_effect=mixed),patch.object(sync,'raw',side_effect=self.raw):
            with self.assertRaisesRegex(ValueError,'source commit changes'):
                sync.direct_authorization(AUTH,self.cap_bytes,recipient_git_plan=True)
        self.source_bytes=encode({'schema_version':1,'recipient_corrections':[]})
        with patch.object(sync,'branch',return_value=AUTH),patch.object(sync,'api',side_effect=self.api),patch.object(sync,'raw',side_effect=self.raw):
            with self.assertRaisesRegex(ValueError,'source rows differ'):
                sync.direct_authorization(AUTH,self.cap_bytes,recipient_git_plan=True)

    def test_mixed_same_worker_d1_unknown_institution_mismatched_alias_and_duplicate(self):
        def mixed(host,path):
            if host==sync.HOSTS[1] and path=='/api/release':
                return encode({**self.release,'runtime_revision':'0'*40}),OLD
            return self.fake_read(host,path)
        with self.assertRaisesRegex(ValueError,'D1 release anchor differs'):
            sync.recipient_git_live_anchor(self.cap,self.receipt,read=mixed)
        self.by_path['web/data/documents-2026.json']=b'{}'
        with patch.object(sync,'git_blob',side_effect=self.fake_blob):
            with self.assertRaisesRegex(ValueError,'aliases differ'):
                sync.recipient_git_entries(self.cap,self.tree,self.public)
        self.by_path['web/data/documents-2026.json']=self.by_path['data/documents-2026.json']
        with patch.object(sync,'git_blob',side_effect=self.fake_blob):
            with self.assertRaises(ValueError):
                sync.recipient_git_entries(self.cap,self.tree,{'documents':self.public['documents']*2})
        for path in ('data/institutions.json','web/data/institutions.json'):
            self.by_path[path]=encode({'institutions':[{'id':'CZ-MK'}]})
        with patch.object(sync,'git_blob',side_effect=self.fake_blob):
            with self.assertRaisesRegex(ValueError,'eligible existing public filing'):
                sync.recipient_git_entries(self.cap,self.tree,self.public)


if __name__=='__main__':unittest.main()
