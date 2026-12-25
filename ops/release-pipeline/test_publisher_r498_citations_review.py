"""No credential or provider operation; exact dispatch and rejection tests."""
import importlib.util, unittest
from pathlib import Path
import publisher_r498_review as r
import publisher_r498_citations_review as p
ROOT=Path(__file__).resolve().parents[2]
spec=importlib.util.spec_from_file_location('r498_citation_review',ROOT/'cannainsider3/r498-protected-citations-review.py')
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)

class P2Review(unittest.TestCase):
    def env(self):
        h='a'*40
        return {'GITHUB_ACTIONS':'true','GITHUB_REPOSITORY':'dusandvorak-byte/ai-advocate-evidence-lab','GITHUB_REF':'refs/heads/main',
            'GITHUB_EVENT_NAME':'workflow_dispatch','GITHUB_JOB':'relation-review','PUBLISH_OPERATION':'r498_citation_review',
            'GITHUB_SHA':h,'AUTH_SHA':h,'PRIOR_RECEIPT_RUN':str(p.PRIOR_RUN),'PRIOR_RECEIPT_SHA':p.PRIOR_RECEIPT_SHA,
            'RELATION_REVIEW_SHA':p.LEDGER_SHA,'RELATION_CAPSULE_SHA':r.sha(r.enc(m.request(h))),'GITHUB_RUN_ID':'123','GITHUB_RUN_ATTEMPT':'1'}
    def test_exact_dispatch(self):
        self.assertEqual(m.check_env(self.env()),'a'*40)
        self.assertIs(m.request('a'*40)['production_authority'],False)
    def test_forbidden_dispatch(self):
        for k,v in [('GITHUB_REF','refs/heads/another'),('GITHUB_EVENT_NAME','push'),('PUBLISH_OPERATION','r498_metadata_apply'),
                    ('GITHUB_JOB','production'),('AUTH_SHA','b'*40),('PRIOR_RECEIPT_RUN',str(r.PRIOR_RUN)),('PRIOR_RECEIPT_SHA',r.PRIOR_RECEIPT_SHA),
                    ('RELATION_REVIEW_SHA',r.CORE_SHA),('RELATION_CAPSULE_SHA','b'*64),('CLOUDFLARE_API_TOKEN','synthetic'),
                    ('CLOUDFLARE_D1_API_TOKEN','synthetic'),('CLOUDFLARE_ACCOUNT_ID','synthetic')]:
            e=self.env();e[k]=v
            with self.subTest(k=k),self.assertRaises(ValueError):m.check_env(e)
    def test_wrong_inputs_hold(self):
        for call in (lambda:p.receipt_check(b'{}'),lambda:p.public_check({}),lambda:p.project(b'{}',b'{}',b'{}'),
          lambda:p.manifest_projection({}, {}, b'{}',set())):
            with self.assertRaises(ValueError):call()
    def test_existing_workflow_no_provider_or_mutation(self):
        w=(ROOT/'.github/workflows/cannainsider-publish.yml').read_text()
        job=w.split('  relation-review:\n',1)[1].split('  a10-readonly-review:',1)[0]
        self.assertIn("inputs.operation == 'r498_citation_review'",job)
        self.assertIn("Capture authoritative D1 relation proof (GET and fixed SELECT only)\n        if: inputs.operation != 'r498_citation_review'",job)
        step=job.split('      - name: Verify exact P2 public documentary citations',1)[1].split('      - name:',1)[0]
        self.assertNotIn('secrets.',step);self.assertNotIn('CLOUDFLARE_',step)
        for name in ('verify-release','create-public-revision','production','a11-protected-apply','recover-production'):
            gate=w.split('  '+name+':\n',1)[1].split('    needs:',1)[0]
            self.assertNotIn('r498_citation_review',gate)
        self.assertNotIn('contents: write',job)

if __name__=='__main__':unittest.main()
