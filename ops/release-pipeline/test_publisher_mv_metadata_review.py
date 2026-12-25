"""Synthetic gate checks, no credentials/network or actual production proof."""
import unittest, copy
import publisher_mv_metadata_review as c
def proof():
    return {'schema':c.PROOF_SCHEMA,'status':'mv_protected_readonly_verified','source_sha':'1'*40,'target_builder_sha':'1'*40,'run_id':1,'run_attempt':1,
      'authorization':False,'publication_capsule_issued':False,'review_ledger_sha256':c.LEDGER_SHA,'prior_receipt_sha256':c.RECEIPT_SHA,'document_id':c.ID,
      'prior_pointer':dict(c.OLD_POINTER),'prior_worker_version':c.OLD_WORKER,'prior_builder_sha':'ce488f5ffdc177327808f8847d992333e54a3a43',
      'prior_runtime_module_sha256':'95966f374c461744e2d0bb37a2a445cb8f03abc3358ce529144913881d0ad9fd',
      'target_snapshot_sha256':'2'*64,'target_runtime_module_sha256':'3'*64,'target_runtime_module_bytes':123,'configuration_sha256':'4'*64,'retained_editorial_overlay_sha256':'5'*64,
      'target_manifest_sha256':c.OLD_POINTER['manifest_sha256'],'target_public_hashes':dict(c.TARGET_PUBLIC),'target_git_blob':c.GIT_TARGET_BLOB,'target_git_sha256':c.GIT_TARGET_SHA,
      'changed_metadata_records':1,'unchanged_pdf_identities':498,'document_count':498,'pdf_writes':0,'r2_writes':0,'d1_writes':0,'worker_writes':0}
def capsule(p):
    raw=c.seal(p)
    return c.capsule_candidate(raw,source='1'*40,run=1,attempt=1,artifact_id=2,artifact_zip_sha='6'*64,authenticated_proof_sha=c.sha(raw))
def owner_auth(raw):
    return c.seal({'schema_version':1,'authorization_scope':'publish-cannainsider-capsule','authorized':True,'authorized_target_sha':'1'*40,'capsule_sha256':c.sha(raw)})
class Gates(unittest.TestCase):
 def test_scope_and_same_run_state(self):
    raw=capsule(proof());auth=owner_auth(raw)
    self.assertEqual(c.load(raw)['scope'],c.SCOPE)
    common=(raw,auth,raw,'7'*40,'8'*40,9,'4'*64)
    intent=c.load(c.intent(*common));prepared=c.load(c.prepared(*common,'11111111-2222-3333-4444-555555555555'))
    self.assertEqual(intent['prior'],c.OLD_POINTER);self.assertEqual(prepared['target']['snapshot_sha256'],'2'*64)
    self.assertNotEqual(c.seal(intent),c.seal(prepared))
    for arg in ('bad',c.OLD_WORKER):
        with self.assertRaises(ValueError):c.prepared(*common,arg)
    with self.assertRaises(ValueError):c.verify_authorization(raw,c.seal({'authorized':False}),raw)
 def test_tampered_proof(self):
    for k,v in [('changed_metadata_records',2),('pdf_writes',1),('worker_writes',1),('authorization',True),('publication_capsule_issued',True),('document_count',499),('target_manifest_sha256','0'*64),('target_runtime_module_sha256','95966f374c461744e2d0bb37a2a445cb8f03abc3358ce529144913881d0ad9fd'),('source_sha','0'*40),('run_attempt',2)]:
        p=proof();p[k]=v
        with self.subTest(k=k),self.assertRaises(ValueError):capsule(p)
 def test_review_cannot_authorize_without_artifact(self):
    raw=capsule(proof());cap=c.load(raw)
    class Sync:
      def run_checked(self,*args):return {'head_sha':'1'*40,'run_attempt':1,'event':'workflow_dispatch'}
      def api(self,*args):return {'total_count':1,'jobs':[{'name':'production','conclusion':'success','steps':[]}]}
    with self.assertRaises(ValueError):c.authenticate_proof(Sync(),cap)
if __name__=='__main__':unittest.main()
