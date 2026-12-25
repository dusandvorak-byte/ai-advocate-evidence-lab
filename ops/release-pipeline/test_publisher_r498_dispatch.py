"""Credential-free CI guards; all fake inputs, no protected artifacts."""
import ast, importlib.util, os, re, sys, types, unittest
from pathlib import Path
import publisher_r498_apply as c
import publisher_r498_review as r
ROOT=Path(__file__).resolve().parents[2]
spec=importlib.util.spec_from_file_location('r498_combined',ROOT/'cannainsider3/r498-protected-combined.py')
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)

class Dispatch(unittest.TestCase):
    def env(self):
        return {'GITHUB_ACTIONS':'true','GITHUB_REPOSITORY':'dusandvorak-byte/ai-advocate-evidence-lab','GITHUB_REF':'refs/heads/main',
            'GITHUB_EVENT_NAME':'workflow_dispatch','GITHUB_JOB':'relation-review','PUBLISH_OPERATION':'r498_combined_review',
            'AUTH_SHA':'a'*40,'GITHUB_SHA':'a'*40,'UI_SOURCE_SHA':'a'*40,'UI_AUDIT_RUN':'123','UI_ARTIFACT_SHA':'b'*64,
            'PRIOR_RECEIPT_RUN':str(r.PRIOR_RUN),'PRIOR_RECEIPT_SHA':r.PRIOR_RECEIPT_SHA,'RELATION_REVIEW_SHA':r.CORE_SHA,
            'GITHUB_RUN_ID':'456','GITHUB_RUN_ATTEMPT':'1'}
    def test_exact_environment(self):self.assertEqual(m.check_environment(self.env()),'a'*40)
    def test_foreign_environment_rejected(self):
        for k,v in [('GITHUB_REF','refs/heads/another'),('GITHUB_EVENT_NAME','push'),('GITHUB_JOB','production'),('PUBLISH_OPERATION','publish'),
            ('AUTH_SHA','c'*40),('UI_SOURCE_SHA','d'*40),('UI_AUDIT_RUN','0'),('PRIOR_RECEIPT_RUN','123'),('UI_ARTIFACT_SHA','abc')]:
            e=self.env();e[k]=v
            with self.subTest(k=k),self.assertRaises(ValueError):m.check_environment(e)
    def test_readonly_dispatch(self):
        y=(ROOT/'.github/workflows/cannainsider-publish.yml').read_text()
        section=y.split('  relation-review:\n',1)[1].split('  a10-readonly-review:',1)[0]
        self.assertIn("inputs.operation == 'r498_combined_review'",section)
        self.assertIn('python3 cannainsider3/r498-protected-combined.py',section)
        self.assertIn('path: ${{ runner.temp }}/r498-combined-readonly-proof.json',section)
        self.assertNotIn('contents: write',section)
        self.assertNotIn('actions: write',section)
        for job in ['verify-release','create-public-revision','production','recover-production']:
            # New review is never routed into production mutation jobs.
            block=y.split('  '+job+':\n',1)[1].split('    needs:',1)[0]
            self.assertNotIn('r498_combined_review',block)
    def test_apply_manual_only(self):
        y=(ROOT/'.github/workflows/cannainsider-publish.yml').read_text()
        self.assertIn("'.scope == \"r498_p1_worker_first_v1\"'", y)
        self.assertIn("status=r498_manual_only",y)
        apply=y.split('  a11-protected-apply:\n',1)[1].split('  verify-release:',1)[0]
        self.assertIn('inputs.recipient_apply && !inputs.recipient_dry_run && github.run_attempt == 1',apply)
        a=apply.index('--phase intent');b=apply.index('name: r498-upload-intent-');d=apply.index('--phase prepare');e=apply.index('name: r498-prepared-');f=apply.index('--phase commit')
        self.assertLess(a,b);self.assertLess(b,d);self.assertLess(d,e);self.assertLess(e,f)
        self.assertNotIn('r498_metadata_apply',y.split('  production:\n',1)[1].split('    needs:',1)[0])
    def test_apply_environment(self):
        path=ROOT/'cannainsider3/r498-protected-apply.py'
        tree=ast.parse(path.read_text())
        node=next(x for x in tree.body if isinstance(x,ast.FunctionDef) and x.name=='env_check')
        ns={'c':c,'r':r,'re':re,'sync':types.SimpleNamespace(REPO='dusandvorak-byte/ai-advocate-evidence-lab'),
            'JOB':{'commit':'a11-protected-apply','git':'create-public-revision'},'OPS':'r498_metadata_apply'}
        exec(compile(ast.Module(body=[node],type_ignores=[]),str(path),'exec'),ns)
        e=self.env();e.update(GITHUB_JOB='a11-protected-apply',PUBLISH_OPERATION='r498_metadata_apply',RECIPIENT_APPLY='true',RECIPIENT_DRY_RUN='false')
        self.assertEqual(ns['env_check'](e,'commit'),'a'*40)
        for k,v in [('RECIPIENT_APPLY','false'),('RECIPIENT_DRY_RUN','true'),('GITHUB_RUN_ATTEMPT','2'),('ORIGINAL_RUN','123'),('RECIPIENT_RESUME_PREPARED','true'),('GITHUB_JOB','production')]:
            with self.subTest(k=k),self.assertRaises(ValueError):ns['env_check']({**e,k:v},'commit')
        e['GITHUB_JOB']='create-public-revision';e['CLOUDFLARE_API_TOKEN']='synthetic'
        with self.assertRaises(ValueError):ns['env_check'](e,'git')
    def test_no_protected_raw_artifact(self):
        with self.assertRaises(ValueError):c.metadata_proof(b'{}')
        prior,target=c.pointers('b'*40,'c'*40)
        self.assertNotEqual(prior['manifest_sha256'],r.PRIOR_MANIFEST_SHA)
        self.assertEqual(set(prior),set(target));self.assertNotEqual(prior,target)
if __name__=='__main__':unittest.main()
