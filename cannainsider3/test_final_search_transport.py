"""Exact final-search enrollment, no production or file mutation.
Full 20-asset replay is exercised by existing protected source-only audit;
this code-only unit suite is deterministic before candidate approval."""
import hashlib,importlib.util,json,unittest
from pathlib import Path
HERE=Path(__file__).parent
def load(name,file):
    s=importlib.util.spec_from_file_location(name,file);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
p=load('payload',HERE/'editorial-retained-payload.py');f=load('final_search',HERE/'editorial-final-search-contract.py');cap=load('publisher_capsule',HERE.parent/'ops/release-pipeline/publisher_capsule.py')
class FinalSearchTransport(unittest.TestCase):
    def test_exact_inventory_and_capacity(self):
        self.assertEqual(set(f.PRIOR),set(p.HOME_LAYOUT_PATHS));self.assertEqual(set(f.TARGET),set(p.SITE_SEARCH_PATHS));self.assertEqual(set(f.TARGET)-set(f.PRIOR),{'site-search.js'});self.assertEqual(len(f.SOURCE_PINS),23);self.assertEqual(len(f.RUNTIME_PINS),4)
        n=sum(x['size'] for k,x in f.TARGET.items() if k not in (p.COVER_PATH,p.CATALOG_PATH));self.assertEqual(n,2092162);self.assertEqual(p.TOTAL-n,4990)
        self.assertEqual(f.TARGET['site-search.js']['sha256'],p.SITE_SEARCH_SHA256);self.assertEqual(f.TARGET['site-search.js']['size'],p.SITE_SEARCH_SIZE)
        for names in (('site-search.js',),p.SITE_SEARCH_PATHS[:-1],(*p.SITE_SEARCH_PATHS,'unapproved.js')):
            with self.assertRaises(ValueError):p.inventory(names)
    def test_new_path_cannot_be_forged_and_legacy_marker_absent(self):
        with self.assertRaises(ValueError):p.text_or_cover('site-search.js',b'wrong')
        with self.assertRaises(ValueError):p.payload_module('a'*40,{'site-search.js':{'sha256':p.SITE_SEARCH_SHA256,'size':p.SITE_SEARCH_SIZE}},{'site-search.js':'bad'})
        self.assertNotIn(p.SITE_SEARCH_MODULE_MARKER,p.payload_module('a'*40,{},{}));self.assertEqual(p.inventory(p.HOME_LAYOUT_PATHS),p.HOME_LAYOUT_PATHS)
    def test_exact_enrollment_and_tamper(self):
        rows={path:{'sha256':row['sha256'],'size':row['size']} for path,row in f.TARGET.items()};f.exact_enrollment(f.PRIOR,rows)
        rows['site-search.js']['size']+=1
        with self.assertRaises(ValueError):f.exact_enrollment(f.PRIOR,rows)
        rows['site-search.js']['size']-=1;del rows['site-search.js']
        with self.assertRaises(ValueError):f.exact_enrollment(f.PRIOR,rows)
    def test_bookended_source_intent(self):
        intent={'schema':f.SCHEMA,'base_sha':'a'*40,'prior_receipt_run':f.RECEIPT_RUN,'prior_receipt_sha256':f.RECEIPT_SHA,'prior_worker_version':f.VERSION,'prior_release_sha':f.REVISION};self.assertEqual(f.intent_check(intent),intent)
        for key in ('prior_receipt_run','prior_receipt_sha256','prior_worker_version','prior_release_sha','base_sha'):
            with self.assertRaises(ValueError):f.intent_check({**intent,key:'bad'})
        with self.assertRaises(ValueError):f.intent_check({**intent,'paths':['site-search.js']})
    def test_strict_typed_html19_predecessor(self):
        # Synthetic typed receipt shape only. Protected producer/owner lineage
        # must independently pass sync.receipt_for before this boundary.
        t={'status':'live_readback_verified','mode':f.HTML19_MODE,'runtime_version':f.VERSION,'runtime_revision':'b'*40,'target_sha':'b'*40,'runtime_module_sha256':f.WORKER_SHA,'manifest_sha256':f.MANIFEST,'code_commit':f.A11_CODE,'registry_sha256':f.REGISTRY,'slalom_sha256':f.SLALOM,'editorial_overlay':{'files':f.PRIOR},'baseline_sha':f.REVISION,'canonical_sha256':f.HTML19_CANONICAL,'runtime_snapshot_sha256':'5'*64,'changed_metadata_records':19,'changed_documents':0,'downloaded_pdfs':0,'verified_existing_html_gets':38,'r2_writes':0,'worker_writes':0,'pdf_writes':0,'hosts':[{'host':h,'registry_count':498,'verified_documents':0} for h in f.HOSTS],'idempotent_noop':False,'authorization_sha':'c'*40,'source_sha':'d'*40,'capsule_sha256':'6'*64,'protected_review_run':7,'protected_review_sha256':'7'*64}
        enc=lambda x:json.dumps(x,sort_keys=True).encode()
        intent={'schema':f.SCHEMA,'base_sha':'a'*40,'prior_receipt_mode':f.HTML19_MODE,'prior_receipt_run':8,'prior_receipt_sha256':f.digest(enc(t)),'prior_worker_version':f.VERSION,'prior_release_sha':'b'*40}
        proof=f.receipt_anchor(intent,t,enc(t),authenticated_run=8);self.assertEqual(proof['prior_receipt_mode'],f.HTML19_MODE);self.assertEqual(proof['prior_public_hashes']['canonical'],f.HTML19_CANONICAL)
        with self.assertRaises(ValueError):f.receipt_anchor(intent,t,enc(t),authenticated_run=9)
        with self.assertRaises(ValueError):f.receipt_anchor(intent,t,enc(t)+b' ',authenticated_run=8)
        with self.assertRaises(ValueError):f.intent_check({**intent,'prior_receipt_mode':'unrelated'})
        for k,bad in {'mode':f.A11_MODE,'baseline_sha':'e'*40,'runtime_version':'bad','runtime_module_sha256':'0'*64,'manifest_sha256':'0'*64,'editorial_overlay':{'files':{}},'changed_metadata_records':18,'verified_existing_html_gets':37,'worker_writes':1,'r2_writes':1,'pdf_writes':1,'downloaded_pdfs':1,'changed_documents':1,'canonical_sha256':f.A11_CANONICAL,'registry_sha256':'0'*64,'slalom_sha256':'0'*64,'runtime_snapshot_sha256':f.A11_SNAPSHOT,'hosts':[]}.items():
            mutant={**t,k:bad};raw=enc(mutant)
            with self.assertRaises(ValueError):f.receipt_anchor({**intent,'prior_receipt_sha256':f.digest(raw)},mutant,raw,authenticated_run=8)
        release={'version':f.VERSION,'runtime_revision':intent['prior_release_sha'],'runtime_snapshot_sha256':proof['prior_snapshot_sha256'],'scope':'d1-authoritative'};f.verify_release(proof,release,intent)
        with self.assertRaises(ValueError):f.verify_release(proof,{**release,'runtime_snapshot_sha256':f.A11_SNAPSHOT},intent)
    def test_runtime_variants_exact(self):
        self.assertEqual(hashlib.sha256((HERE/"site-search-assets.mjs").read_bytes()).hexdigest(),f.WRAPPER_SHA)
        for name,row in f.RUNTIME_PINS.items():
            leaf=name.replace('.test.mjs','.test.source.mjs');f.pinned((HERE/'final-search-variants'/leaf).read_bytes(),'after',row,leaf)
            with self.assertRaises(ValueError):f.pinned(b'tamper','after',row,leaf)
    def test_web_only_capsule(self):
        def make(paths,docs=None):
            c={'schema_version':1,'source_sha':'a'*40,'prior_release_sha':'b'*40,'prior_worker_version':f.VERSION,'documents':[] if docs is None else docs,'web_assets':{'source_sha':'c'*40,'audit_run':1,'artifact_sha256':'d'*64,'paths':list(paths)}};raw=json.dumps(c).encode();auth=json.dumps({'schema_version':1,'authorization_scope':cap.SCOPE,'authorized':True,'authorized_target_sha':'a'*40,'capsule_sha256':cap.digest(raw)}).encode();return raw,auth
        self.assertEqual(len(cap.verify_capsule(*make(p.SITE_SEARCH_PATHS))['web_assets']['paths']),20);self.assertEqual(len(cap.verify_capsule(*make(p.HOME_LAYOUT_PATHS))['web_assets']['paths']),19)
        for paths in (('site-search.js',),(*p.SITE_SEARCH_PATHS,'foreign.js'),p.SITE_SEARCH_PATHS[:-1]):
            with self.assertRaises(ValueError):cap.verify_capsule(*make(paths))
        with self.assertRaises(ValueError):cap.verify_capsule(*make(p.SITE_SEARCH_PATHS,[{}]))
if __name__=='__main__':unittest.main()
