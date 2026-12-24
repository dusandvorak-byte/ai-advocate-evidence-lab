"""Public exact transport review, no provider, no real authorization or writes."""
import hashlib
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
def imp(name,p):
    spec=importlib.util.spec_from_file_location(name,p);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
c=imp('transport_contract',ROOT/'cannainsider3/a10-transport-contract.py')
a=c.a10_module()
class TransportContract(unittest.TestCase):
    def setUp(self):
        self.prior=c.stable({'schema_version':1,'documents':[{'synthetic_id':i} for i in range(c.MANIFEST_COUNT)]})[:-1]+b'\n}\n'
        self.patcher=patch.object(c,'PRIOR_MANIFEST_SHA',c.sha(self.prior));self.patcher.start();self.addCleanup(self.patcher.stop)
        self.ledger=(ROOT/a.LEDGER_PATH).read_bytes();self.builder='b'*40
        self.target=c.successor_manifest(self.prior)
        self.proof={'status':'a10_worker_review_verified','run_id':123,'run_attempt':1,
            'runtime_builder_sha':self.builder,'prior_overlay_sha256':'e'*64,'target_runtime_module_sha256':'f'*64,
            'prior_manifest_sha256':c.PRIOR_MANIFEST_SHA,'target_manifest_sha256':c.sha(self.target),
            'prior_worker_version':c.WORKER,'prior_runtime_module_sha256':c.MODULE_SHA,
            'prior_snapshot_sha256':c.PRIOR_SNAPSHOT,'target_snapshot_sha256':c.TARGET_SNAPSHOT,
            'canonical_sha256':c.TARGET_PUBLIC_SHA['canonical'],'registry_sha256':c.TARGET_PUBLIC_SHA['api'],
            'slalom_sha256':c.TARGET_PUBLIC_SHA['slalom'],'verified_existing_public_pdf_gets':40,
            'production_authority':False,'worker_writes':0,'r2_writes':0,'pdf_writes':0}
    def test_pure_new_planner_does_not_change_old_historical_module(self):
        old=c.a10_module();before=(old.COUNT,old.PRIOR_RUN,old.PRIOR_REV,old.WORKER)
        current=c.planner_module()
        self.assertEqual((current.COUNT,current.PRIOR_RUN,current.PRIOR_REV,current.WORKER),(c.COUNT,c.PRIOR_RUN,c.PRIOR_REV,c.WORKER))
        self.assertEqual((old.COUNT,old.PRIOR_RUN,old.PRIOR_REV,old.WORKER),before)
        self.assertEqual(before[0],492)
        self.assertEqual(current.reviewed_inventory(self.ledger),old.reviewed_inventory(self.ledger))
        self.assertEqual(c.fixed_prior_pointer()["document_count"],498)
    def test_exact_manifest_single_marker_and_no_old_build_change(self):
        self.assertTrue(c.verify_successor_manifest(self.prior,self.target))
        self.assertEqual(c.load(self.target),{**c.load(self.prior),c.MARKER:c.marker()})
        self.assertTrue(self.target.startswith(self.prior[:-3]))
        self.assertFalse(c.verify_manifest(c.load(self.prior)))
        with tempfile.TemporaryDirectory() as d:self.assertEqual(c.install_worker(Path(d),c.load(self.prior)),set())
        for wrong in (self.target+b' ',self.prior):
            with self.assertRaises(ValueError):c.verify_successor_manifest(self.prior,wrong)
    def test_generated_fixture_adds_only_exact_reviewed_original_digest(self):
        before=b'sha256:d.pdf?d.sha256:(d.registry_sha256??null)}}'
        old=b'prefix '+before+b' suffix'
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);fixture=root/'cannainsider3/unified-preview-worker.test.mjs'
            fixture.parent.mkdir()
            fixture.write_bytes(old)
            c.patch_generated_unified_fixture(root)
            modified=fixture.read_bytes()
            self.assertEqual(modified,b"prefix sha256:d.pdf?d.sha256:(d.registry_sha256??null),..."
                b"(d.id==='doc-cz-msz-pha-2026-10-01-3-kzn-974-2026-114'?"
                b"{source_original_sha256:'8d24d78a97051ab6ed70c55806277f74880a7e06d6216101976ff6a53b5a5aaf'}:{})}} suffix")
            for bad in (b'missing',before+b' '+before,modified):
                fixture.write_bytes(bad)
                with self.assertRaises(ValueError):c.patch_generated_unified_fixture(root)
                self.assertEqual(fixture.read_bytes(),bad)
    def test_marker_defends_foreign_mixed_or_boolean_schema(self):
        for k,v in [('schema_version',True),('review_ledger_sha256','0'*64),('transport_scope_sha256','0'*64),('correction_count',21),('other',1)]:
            with self.subTest(k=k),self.assertRaises(ValueError):
                c.verify_manifest({c.MARKER:{**c.marker(),k:v}})
    def fixture(self):
        proof=c.stable(self.proof);typed=c.reviewed_scope(self.ledger,self.prior,self.builder,proof)
        cap={'schema_version':1,'source_sha':'c'*40,'prior_release_sha':c.PRIOR_REV,
            'prior_worker_version':c.WORKER,'documents':[],c.KIND:typed}
        raw=c.stable(cap);auth=c.stable({'schema_version':1,'authorization_scope':a.contract.SCOPE,'authorized':True,
            'authorized_target_sha':cap['source_sha'],'capsule_sha256':c.sha(raw)})
        inv=c.stable({'schema_version':1,c.KIND:typed});return cap,raw,auth,inv,proof
    def test_capsule_requires_new_owner_and_exact_reviewed_proof(self):
        cap,raw,auth,inv,proof=self.fixture()
        self.assertEqual(c.verify_capsule(raw,auth,self.ledger,inv,self.prior,self.builder,proof),cap)
        for k,v in [('production_authority',True),('worker_writes',1),('verified_existing_public_pdf_gets',39),
                    ('target_snapshot_sha256','0'*64),('runtime_builder_sha','0'*40),('target_runtime_module_sha256',c.MODULE_SHA)]:
            with self.subTest(k=k),self.assertRaises(ValueError):
                c.verify_capsule(raw,auth,self.ledger,inv,self.prior,self.builder,c.stable({**self.proof,k:v}))
        for field in ('authorized','authorized_target_sha','capsule_sha256'):
            wrong=c.load(auth);wrong[field]=False
            with self.assertRaises(ValueError):c.verify_capsule(raw,c.stable(wrong),self.ledger,inv,self.prior,self.builder,proof)
        with self.assertRaises(ValueError):a.contract.verify_capsule(raw,auth)
    def test_exact_receipt_accepts_new_worker_only_and_no_pdf_changes(self):
        cap,raw,*_=self.fixture()
        receipt={'status':'live_readback_verified','mode':c.MODE,'held_id':a.HELD,'prior_worker_version':c.WORKER,
            'prior_runtime_module_sha256':c.MODULE_SHA,'prior_builder_sha':c.OLD_PRIOR_BUILDER,'runtime_builder_sha':self.builder,
            'code_commit':c.BASE_CODE_COMMIT,'prior_overlay_sha256':self.proof['prior_overlay_sha256'],
            'runtime_overlay_sha256':self.proof['prior_overlay_sha256'],'protected_review_run':123,
            'protected_review_sha256':c.sha(c.stable(self.proof)),'worker_writes':1,
            'runtime_version':'12345678-1234-1234-1234-123456789abc','runtime_module_sha256':self.proof['target_runtime_module_sha256'],
            'prior_manifest_sha256':c.PRIOR_MANIFEST_SHA,'manifest_sha256':c.sha(self.target),
            'baseline_sha':c.PRIOR_REV,'target_sha':'d'*40,'runtime_revision':'d'*40,
            'source_sha':cap['source_sha'],'authorization_sha':'a'*40,'capsule_sha256':c.sha(raw),'changed_metadata_records':20,
            'runtime_snapshot_sha256':c.TARGET_SNAPSHOT,'registry_sha256':c.TARGET_PUBLIC_SHA['api'],
            'canonical_sha256':c.TARGET_PUBLIC_SHA['canonical'],'slalom_sha256':c.TARGET_PUBLIC_SHA['slalom'],
            'verified_existing_public_pdf_gets':40,'changed_documents':0,'downloaded_pdfs':0,'r2_writes':0,'pdf_writes':0,
            'hosts':[{'host':h,'registry_count':c.COUNT} for h in a.HOSTS]}
        self.assertTrue(c.verify_receipt(receipt,cap,raw,self.prior,self.target))
        for k,v in [('runtime_version',c.WORKER),('worker_writes',0),('pdf_writes',1),('runtime_overlay_sha256','a'*64),
                    ('manifest_sha256',c.PRIOR_MANIFEST_SHA),('changed_metadata_records',21),('held_id','other')]:
            with self.subTest(k=k),self.assertRaises(ValueError):
                c.verify_receipt({**receipt,k:v},cap,raw,self.prior,self.target)
if __name__=='__main__':unittest.main(verbosity=2)
