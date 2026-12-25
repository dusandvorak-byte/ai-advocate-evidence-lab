"""Synthetic no-credential CI: exact scope and Worker-first seam rejection guards."""
import ast,importlib.util,re,types,unittest
from pathlib import Path
import publisher_r498_review as r
import publisher_r498_citations_review as p
import publisher_r498_p2_combined as c
ROOT=Path(__file__).resolve().parents[2]
spec=importlib.util.spec_from_file_location('r498_p2_combined_runner',ROOT/'cannainsider3/r498-protected-p2-combined.py')
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)

class Combined(unittest.TestCase):
    def env(self):
        h='a'*40
        return {'GITHUB_ACTIONS':'true','GITHUB_REPOSITORY':'dusandvorak-byte/ai-advocate-evidence-lab','GITHUB_REF':'refs/heads/main',
            'GITHUB_EVENT_NAME':'workflow_dispatch','GITHUB_JOB':'relation-review','PUBLISH_OPERATION':'r498_p2_combined_review',
            'GITHUB_SHA':h,'AUTH_SHA':h,'PRIOR_RECEIPT_RUN':str(p.PRIOR_RUN),'PRIOR_RECEIPT_SHA':p.PRIOR_RECEIPT_SHA,
            'RELATION_REVIEW_SHA':p.LEDGER_SHA,'UI_SOURCE_SHA':h,'UI_AUDIT_RUN':'123','UI_ARTIFACT_SHA':'b'*64,'GITHUB_RUN_ID':'456','GITHUB_RUN_ATTEMPT':'1'}
    def test_exact_env(self):self.assertEqual(m.check_env(self.env()),'a'*40)
    def test_other_env_rejected(self):
        for k,v in [('GITHUB_REF','refs/heads/another'),('GITHUB_EVENT_NAME','push'),('PUBLISH_OPERATION','r498_metadata_apply'),
                    ('GITHUB_JOB','production'),('AUTH_SHA','b'*40),('PRIOR_RECEIPT_RUN',str(r.PRIOR_RUN)),
                    ('RELATION_REVIEW_SHA',r.CORE_SHA),('UI_SOURCE_SHA','b'*40),('UI_AUDIT_RUN','0')]:
            e=self.env();e[k]=v
            with self.subTest(k=k),self.assertRaises(ValueError):m.check_env(e)
    def test_wrong_public_restore_d1(self):
        for call in (lambda:c.restore_evidence(b'{}',{}),lambda:c.rederive(b'{}',{},b'{}',b'{}',{}),
          lambda:c.git_projection(b'{}',b'{}',b'{}',b'{}',{}),lambda:c.validate_overlay(b'{}',{},{})):
            with self.assertRaises(ValueError):call()
    def test_pointer_requires_actual_protected_hash(self):
        before,after=c.pointer_proof('b'*40,'c'*40,'d'*64)
        self.assertEqual(before['authorization_sha'],p.PRIOR_AUTH);self.assertEqual(before['manifest_sha256'],p.PRIOR_MANIFEST)
        self.assertEqual(after['manifest_sha256'],p.TARGET_MANIFEST)
        with self.assertRaises(ValueError):c.pointer_proof('b'*40,'c'*40,p.PRIOR_SNAPSHOT)
    def test_previous_owner_scope_does_not_authorize_p2(self):
        cap=c.seal({'scope':'r498_p1_worker_first_v1','documents':[],'source_sha':'a'*40})
        auth=c.seal({'schema_version':1,'authorization_scope':'publish-cannainsider-capsule','authorized':True,'authorized_target_sha':'a'*40,'capsule_sha256':c.sha(cap)})
        with self.assertRaises(ValueError):c.verify_authorization(cap,auth,cap)
    def test_review_only_workflow(self):
        w=(ROOT/'.github/workflows/cannainsider-publish.yml').read_text()
        section=w.split('  relation-review:\n',1)[1].split('  a10-readonly-review:',1)[0]
        self.assertIn("inputs.operation == 'r498_p2_combined_review'",section)
        self.assertIn('python3 cannainsider3/r498-protected-p2-combined.py',section)
        self.assertIn('path: ${{ runner.temp }}/r498-p2-combined-readonly-proof.json',section)
        self.assertNotIn('contents: write',section)
        for job in ['verify-release','create-public-revision','production','a11-protected-apply','recover-production']:
            self.assertNotIn('r498_p2_combined_review',w.split('  '+job+':\n',1)[1].split('    needs:',1)[0])
    def test_apply_manual_only_order(self):
        y=(ROOT/'.github/workflows/cannainsider-publish.yml').read_text()
        self.assertIn("'.scope == \"r498_p2_citations_worker_first_v1\"'",y)
        self.assertIn('status=r498_p2_manual_only',y)
        apply=y.split('  a11-protected-apply:\n',1)[1].split('  verify-release:',1)[0]
        self.assertIn('inputs.recipient_apply && !inputs.recipient_dry_run && github.run_attempt == 1',apply)
        a=apply.index('r498-protected-p2-apply.py --phase intent')
        b=apply.index('name: r498-p2-upload-intent-')
        d=apply.index('r498-protected-p2-apply.py --phase prepare')
        e=apply.index('name: r498-p2-prepared-')
        f=apply.index('r498-protected-p2-apply.py --phase commit')
        self.assertLess(a,b);self.assertLess(b,d);self.assertLess(d,e);self.assertLess(e,f)
        self.assertNotIn('r498_p2_metadata_apply',y.split('  production:\n',1)[1].split('    needs:',1)[0])
    def test_apply_environment_and_no_recovery_guess(self):
        path=ROOT/'cannainsider3/r498-protected-p2-apply.py'
        node=next(x for x in ast.parse(path.read_text()).body if isinstance(x,ast.FunctionDef) and x.name=='env_check')
        ns={'c':c,'p':p,'re':re,'sync':types.SimpleNamespace(REPO='dusandvorak-byte/ai-advocate-evidence-lab'),
            'JOB':{'commit':'a11-protected-apply','git':'create-public-revision'},'OPS':'r498_p2_metadata_apply'}
        exec(compile(ast.Module(body=[node],type_ignores=[]),str(path),'exec'),ns)
        e=self.env();e.update(GITHUB_JOB='a11-protected-apply',PUBLISH_OPERATION='r498_p2_metadata_apply',RECIPIENT_APPLY='true',RECIPIENT_DRY_RUN='false')
        self.assertEqual(ns['env_check'](e,'commit'),'a'*40)
        for k,v in [('RECIPIENT_APPLY','false'),('RECIPIENT_DRY_RUN','true'),('GITHUB_RUN_ATTEMPT','2'),('ORIGINAL_RUN','123'),('RECIPIENT_RESUME_PREPARED','true'),('GITHUB_JOB','production')]:
            with self.subTest(k=k),self.assertRaises(ValueError):ns['env_check']({**e,k:v},'commit')
        e['GITHUB_JOB']='create-public-revision';e['CLOUDFLARE_D1_API_TOKEN']='synthetic'
        with self.assertRaises(ValueError):ns['env_check'](e,'git')
    def test_wrong_prepared_scope_no_stage(self):
        with self.assertRaises(ValueError):c.stage_sql(None,b'{}',b'{}',b'{}',b'{}',b'{}',b'{}','b'*40,'c'*40,lambda:None,lambda:None)

if __name__=='__main__':unittest.main()
