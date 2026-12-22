import importlib.util
import json
from pathlib import Path
import unittest
import test_recipient_d1_stage as fixture

HERE=Path(__file__).resolve().parent
def mod(name,p):
    spec=importlib.util.spec_from_file_location(name,p);x=importlib.util.module_from_spec(spec);spec.loader.exec_module(x);return x
contract=mod('publisher_capsule_extended',HERE.parent/'ops/release-pipeline/publisher_capsule.py')
tx=mod('recipient_metadata_transaction',HERE/'recipient-metadata-transaction.py')

class ContextManifestReadbackTest(unittest.TestCase):
    def setUp(self):
        self.f=fixture.RecipientD1StageTest()
        self.f.setUp();self.addCleanup(self.f.doCleanups)
        f=self.f
        self.module='6'*64
        self.prior_receipt={'status':'live_readback_verified','runtime_version':fixture.ANCHOR,
                            'target_sha':fixture.OLD,'runtime_module_sha256':self.module,
                            'hosts':[{'host':h,'registry_count':1} for h in tx.HOSTS]}
        self.cap=json.loads(f.cap.read_bytes())
        self.prior=json.loads(f.canonical)
        self.doc=self.prior['documents'][0]
        self.target=json.loads(f.target)
        self.registry=tx.encode({'documents':[{'id':self.doc['id'],'pdf':'/'+self.doc['public']['pdf'],'sha256':self.doc['public']['sha256']}]})
        self.release={'version':fixture.ANCHOR,'runtime_revision':fixture.OLD,'runtime_snapshot_sha256':f.snapshot,
                     'scope':'d1-authoritative'}
        self.public={h:(fixture.ANCHOR,self.release,self.registry,f.canonical) for h in tx.HOSTS}
        self.ops=dict(capsule_bytes=f.cap.read_bytes(),authorization_bytes=f.auth.read_bytes(),
            authorization_commit=fixture.AUTH,target_revision=fixture.TARGET,manifest_sha256=fixture.MANIFEST,
            prior_receipt=self.prior_receipt,provider_active=fixture.ANCHOR,provider_latest=fixture.ANCHOR,
            provider_module_sha256=self.module,d1_row={'revision':fixture.OLD,
            'snapshot_sha256':f.snapshot,'canonical_json':f.canonical.decode(),'slalom_json':f.slalom.decode(),
            'document_count':1},public=self.public,known_institutions=['CZ-CAK','EU-EUDA'])

    def context(self,**changes):
        return tx.capture_context(contract,**{**self.ops,**changes})

    def test_exact_context_and_legacy_manifest_preserves_every_object_attribute(self):
        x=self.context()
        old_entry={"canonical":{k:v for k,v in self.doc.items() if k!='publication_origin'},"object_key":"legacy-public-mirror/opaque","size":12,"private_extra":None}
        manifest={"schema_version":1,"documents":[old_entry]}
        target=tx.corrected_retained_manifest(contract,self.cap,x,self.target,manifest)
        self.assertEqual(target['documents'],[{**old_entry,"canonical":{k:v for k,v in self.target['documents'][0].items() if k!='publication_origin'}}])
        self.assertEqual(manifest['documents'][0]['canonical'],{k:v for k,v in self.doc.items() if k!='publication_origin'})
        git_tree=dict.fromkeys(tx.ALIASES,{"type":"blob","mode":"100644","sha":"a"*40})
        entries,blobs=tx.git_alias_delta(contract,self.cap,x,self.prior,self.target,git_tree,lambda b:"b"*40)
        self.assertEqual(entries,dict.fromkeys(tx.ALIASES,"b"*40));self.assertEqual(len(blobs),1)
        with self.assertRaisesRegex(ValueError,'regular Git'):
            tx.git_alias_delta(contract,self.cap,x,self.prior,self.target,{},lambda b:"b"*40)

    def test_mixed_same_worker_revision_wrong_provider_or_repairs_fail_closed(self):
        with self.assertRaisesRegex(ValueError,'provider'):
            self.context(provider_module_sha256='0'*64)
        p=dict(self.public)
        p[tx.HOSTS[1]]=(fixture.ANCHOR,{**self.release,"runtime_revision":"0"*40},self.registry,self.f.canonical)
        with self.assertRaisesRegex(ValueError,'mixed'):self.context(public=p)
        with self.assertRaisesRegex(ValueError,'bind'):
            tx.bind_revision_anchor({**self.prior_receipt,"runtime_snapshot_sha256":"0"*64},self.release)

    def test_no_r2_exact_readback_and_reject_off_scope_role(self):
        x=self.context()
        newv='11234567-0123-0123-0123-0123456789ab'
        snap='9'*64
        release={**self.release,'version':newv,'runtime_revision':fixture.TARGET,'runtime_snapshot_sha256':snap}
        prior_slalom={'filings':0,'projection_pending_count':1,'projection_new_rows':0,'rows':[]}
        row={'id':'doc-fixture--CZ-CAK','document_id':'doc-fixture','recipient_id':'CZ-CAK','recipient_order':0,
             'role':'primary','number':1,'date':'2026-12-13','pdf':'documents/fixture.pdf','pdf_sha256':'a'*64}
        slalom={'filings':1,'projection_pending_count':0,'projection_new_rows':1,'rows':[row]}
        o={h:(newv,release,self.registry,self.f.target,slalom) for h in tx.HOSTS}
        result=tx.verify_no_r2_readback(contract,self.cap,x,self.target,snap,prior_slalom,o,newv,self.module)
        self.assertEqual([result['changed_metadata_records'],result['changed_documents'],result['r2_writes']],[1,0,0])
        o[tx.HOSTS[0]]=(newv,release,self.registry,self.f.target,{**slalom,'rows':[{**row,'role':'copy'}]})
        with self.assertRaisesRegex(ValueError,'new Slalom row'):
            tx.verify_no_r2_readback(contract,self.cap,x,self.target,snap,prior_slalom,o,newv,self.module)

if __name__=='__main__':unittest.main()
