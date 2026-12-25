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


class SemanticIdentity(unittest.TestCase):
    def fixtures(self):
        src={'id':'source','pdf':'source.pdf','sha256':'a'*64,'page':2}
        tgt={'id':'target','pdf':'target.pdf','sha256':'b'*64,'page':1}
        record={'id':'target','institution_id':'CZ-MV','issue_date':'2026-07-14',
                'reference':'MV-123/2026','document_type':'state_record',
                'submission_side':r.INC}
        identity={'issuer_id':'CZ-MV','issue_date':'2026-07-14','own_reference':'MV-123/2026',
                  'document_type':'state_record','submission_side':r.INC,'document_role':'authority_decision',
                  'issuer_text':'Ministerstvo vnitra','date_text':'14. 7. 2026','role_text':'rozhodnutí','own_heading_text':'rozhodnutí o žádosti'}
        edge={'source':'source','target':'target','type':'odkazuje_na','godot':None,'evidence':[src,tgt],
              'semantic_identity_v2':{'review_result':'EXACT_DOCUMENT_IDENTITY_CONFIRMED',
                  'source_citation':{**src,**identity,'identity_role':'cited_document','quote':'Odkazuji na rozhodnutí o žádosti Ministerstvo vnitra MV-123/2026 dne 14. 7. 2026.'},
                  'target_header':{**tgt,**identity,'identity_role':'own_document_header','quote':'Ministerstvo vnitra, 14. 7. 2026, MV-123/2026, rozhodnutí o žádosti'}}}
        self.seal_review(edge)
        return edge,{'source':{**src,'pages':3},'target':{**tgt,'pages':2}},{'target':record}

    def seal_review(self,edge):
        v=edge['semantic_identity_v2']
        v['review_attestation']={'reviewer_id':'synthetic-reviewer','method':'INDEPENDENT_PUBLIC_PDF_SOURCE_AND_OWN_HEADER_REVIEW',
            'decision':'EXACT_DOCUMENT_IDENTITY_CONFIRMED','witness_pair_sha256':r.sha(r.enc([v['source_citation'],v['target_header']]))}

    def test_exact_independently_reviewed_role_pair(self):
        edge,ep,rows=self.fixtures()
        self.assertTrue(r.verify_p2_semantic_identity(edge,ep,rows))

    def test_hash_alone_duplicate_ambiguous_mismatch_all_fail(self):
        import copy
        edge,ep,rows=self.fixtures()
        for side,key,val in (
                ('source_citation','document_role','judicial_challenge'),
                ('target_header','document_role','authority_response'),
                ('target_header','document_type','user_submission'),
                ('target_header','submission_side',r.OUT),
                ('target_header','identity_role','cited_document'),
                ('target_header','own_reference','MV-OTHER'),
                ('target_header','issuer_id','CZ-UOOU'),
                ('target_header','issue_date','2026-07-13'),
                ('target_header','sha256','c'*64),
                ('target_header','page',2),
                ('target_header','role_text','žaloba'),
                ('target_header','quote','Ministerstvo vnitra, 14. 7. 2026, MV-OTHER, rozhodnutí'),
                ('target_header','date_text','2026-07-13'),
                ('target_header','quote',edge['semantic_identity_v2']['source_citation']['quote'])):
            wrong=copy.deepcopy(edge);wrong['semantic_identity_v2'][side][key]=val;self.seal_review(wrong)
            with self.subTest(side=side,key=key),self.assertRaises(ValueError):
                r.verify_p2_semantic_identity(wrong,ep,rows)
        for wrong in ({**edge,'semantic_identity_v2':None},{**edge,'evidence':[edge['evidence'][0]]*2},
                      {**edge,'type':'reakce_na'},{**edge,'godot':{}},
                      {**edge,'semantic_identity_v2':{**edge['semantic_identity_v2'],'review_result':'AMBIGUOUS'}}):
            with self.assertRaises(ValueError):r.verify_p2_semantic_identity(wrong,ep,rows)
        with self.assertRaises(ValueError):r.verify_p2_semantic_identity(edge,ep,{'target':{**rows['target'],'reference':'sine'}})

    def test_canonical_petition_quoting_decision_not_target(self):
        edge,ep,rows=self.fixtures()
        rows['target'].update(document_type='user_submission',submission_side=r.OUT)
        # Exact digest and page still match, but the target is a challenge.
        with self.assertRaises(ValueError):r.verify_p2_semantic_identity(edge,ep,rows)

    def test_known_composite_actual_heading_with_forged_decision_role_denied(self):
        edge,ep,rows=self.fixtures()
        t=r.P2_P0_TARGET_ID
        pdf='documents/report-04082026-010/podnet-uoou-prezkum-mv-ku-2026-07-15.pdf'
        tgt={'id':t,'pdf':pdf,'sha256':r.P2_P0_PDF_SHA,'page':1}
        ep.pop('target');ep[t]={**tgt,'pages':23}
        rows={t:{'id':t,'institution_id':'CZ-MV','issue_date':'2026-07-15','reference':r.P2_P0_CITED_REFERENCE,
                 'document_type':'state_record','submission_side':r.INC}}
        edge['target']=t;edge['evidence'][1]=tgt
        v=edge['semantic_identity_v2']
        v['source_citation'].update(quote='MV, č. j. MV-108890-3/TP-2026 ze dne 15. 7. 2026.',
            own_reference=r.P2_P0_CITED_REFERENCE,issue_date='2026-07-15',date_text='15. 7. 2026',
            issuer_text='MV',role_text='MV',own_heading_text='MV, č. j. MV-108890-3/TP-2026')
        v['target_header'].update(**tgt,quote='PODNĚT K ZAHÁJENÍ PŘEZKUMNÉHO ŘÍZENÍ proti rozhodnutí Ministerstva vnitra ze dne 15. července 2026, č. j. MV-108890-3/TP-2026',
            own_reference=r.P2_P0_CITED_REFERENCE,issue_date='2026-07-15',date_text='15. července 2026',
            issuer_text='Ministerstva vnitra',role_text='rozhodnutí',own_heading_text='PODNĚT K ZAHÁJENÍ PŘEZKUMNÉHO ŘÍZENÍ')
        self.seal_review(edge)
        # Exact publicly observed target PDF hash and its authentic first-page
        # heading are not authority to relabel petition as cited decision.
        with self.assertRaisesRegex(ValueError,'known misclassified composite petition'):
            r.verify_p2_semantic_identity(edge,ep,rows)

    def test_review_attestation_is_bound_to_both_exact_quotes(self):
        edge,ep,rows=self.fixtures()
        edge['semantic_identity_v2']['source_citation']['quote']+=' další'
        with self.assertRaisesRegex(ValueError,'attestation'):
            r.verify_p2_semantic_identity(edge,ep,rows)

    def test_old_cryptographic_pass_proof_is_revoked(self):
        from unittest.mock import patch
        q={'semantic_identity_schema':r.P2_SEMANTIC_IDENTITY_SCHEMA,'citation_ledger_sha256':'e'*64}
        for proof,run,ledger in (
                (c.REVOKED_PROOF_SHA,42,'e'*64),('f'*64,c.REVOKED_PROOF_RUN,'e'*64),
                ('f'*64,42,r.REVOKED_CITATION_SHA)):
            with self.assertRaises(ValueError):
                c.require_semantic_proof({**q,'citation_ledger_sha256':ledger},proof,run)
        c.require_semantic_proof(q,'f'*64,42)
        with self.assertRaises(ValueError):c.require_semantic_proof({'citation_ledger_sha256':'e'*64},'f'*64,42)
        with patch.object(r,'sha',return_value=r.REVOKED_CITATION_SHA):
            with self.assertRaisesRegex(ValueError,'owner-revoked'):
                r.relation_projection({},b'pinned revoked',stage='citation')
            # P1 is unaffected by P2 withdrawal (its own pin fails instead).
            with self.assertRaisesRegex(ValueError,'ledger exact digest differs'):
                r.relation_projection({},b'pinned revoked',stage='core')
        with patch.object(c,'sha',return_value=c.REVOKED_CAPSULE_SHA):
            with self.assertRaisesRegex(ValueError,'owner-revoked'):
                c.verify_authorization(b'old exact capsule',b'{}',b'old exact capsule')


if __name__=='__main__':unittest.main()
