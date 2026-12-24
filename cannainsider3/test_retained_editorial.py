import base64, hashlib, importlib.util, io, json, pathlib, tempfile, unittest, zipfile
from unittest.mock import patch
ROOT=pathlib.Path(__file__).parent
def mod(name,p):
    spec=importlib.util.spec_from_file_location(name,ROOT/p)
    x=importlib.util.module_from_spec(spec);spec.loader.exec_module(x);return x
a=mod('a','activate-public-mirror.py')
audit=mod('audit','prepare-retained-editorial-audit.py')
e=a.editorial_payload
digest=e.digest
def fnv(b):
    return hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()

class RetainedLifecycle(unittest.TestCase):
    def setUp(self):
        self.source='a'*40
        self.prior_code=b'prior real activated compiler module'
        self.payload={p:('source '+p+' · ž').encode() for p in e.PATHS}
        inner=io.BytesIO()
        with zipfile.ZipFile(inner,'w') as z:
            z.writestr(e.MARKER,self.source+'\n')
            for path,b in self.payload.items():
                z.writestr(e.PREFIX+path,b);z.writestr(e.PREFIX+'web/'+path,b)
        outer=io.BytesIO()
        with zipfile.ZipFile(outer,'w') as z:
            z.writestr('editorial-payload.zip',inner.getvalue())
            z.writestr('editorial-proof.json',json.dumps({'source_sha':self.source,'prior_worker_version':'old',
                       'prior_release_sha':'prior','prior_receipt_run':8,'payload_sha256':digest(inner.getvalue())}))
        self.archive=outer.getvalue()
        self.web={'source_sha':self.source,'artifact_sha256':digest(self.archive),'audit_run':1,'paths':list(e.PATHS)}
        self.checkout={'old':self.prior_code}
        self.anchor=self.latest='old'
        self.built=[]
        self.document_payload=b'canonical registry fixtures: 451'
    def git(self,path,commit,expected=None):
        self.assertEqual(commit,self.source)
        raw=self.payload[path.removeprefix(e.GIT_PREFIX)]
        if expected:self.assertEqual(fnv(raw),expected)
        return raw
    def initial(self):
        with patch.object(a.sync,'api',return_value=self.archive):
            return a.read_editorial_overlay(self.web,{'id':11},'old','prior',8,self.git)
    def details(self,v):
        return {'id':v,'main_module':'worker.mjs','modules':[{'name':'worker.mjs','content_type':'application/javascript+module',
                 'content_base64':base64.b64encode(self.checkout[v]).decode()}]}
    def build(self,data):
        self.built.append(data)
        return b'compiled canonical runtime with '+self.document_payload+b'\n'+data
    def upload(self,code):
        name='version-'+str(len(self.checkout));self.checkout[name]=code;self.latest=name;return name
    def prepare(self,receipt,first=None):
        return a.prepare_retained_editorial_version(receipt,self.anchor,lambda:self.anchor,lambda:self.latest,
                  self.details,self.build,self.upload,self.git,first=first)
    def test_first_receipt_without_digest_rebuilds_only_its_protected_producer(self):
        calls=[]
        with patch.object(a.sync,'run_checked',return_value={'head_sha':'a'*40}),patch.object(a.sync,'api',return_value={'status':'ahead'}):
            h=a.predecessor_editorial_digest({},123,'b'*40,lambda p:(calls.append(p),self.prior_code)[1])
        self.assertEqual(h,digest(self.prior_code)); self.assertEqual(calls,['a'*40])
        with patch.object(a.sync,'run_checked',return_value={'head_sha':'a'*40}),patch.object(a.sync,'api',return_value={'status':'diverged'}):
            with self.assertRaisesRegex(ValueError,'not retained'):
                a.predecessor_editorial_digest({},123,'b'*40,lambda p:self.prior_code)

    def test_protected_design_builder_reads_only_six_frozen_pages_and_checks_pinned_outputs(self):
        old={p:b'<head></head><body><nav class="nav"></nav><main>EXACT OLD BODY</main></body>' for p in e.HTML_PATHS}
        for path in ('index.html','en.html'):
            old[path]=old[path].replace(b'<main>',b'<main id="latest-records" class="justice-slalom-shell state-love-shell" data-nav-current-article="yes">')
        old['zpravy/15122026-014.html']=old['zpravy/15122026-014.html'].replace(b'EXACT OLD BODY',b'<p class="original-pdf"><a href="/original.pdf">ORIGINAL</a></p>EXACT OLD BODY')
        approved={p:p.encode() for p in e.PATHS}
        approved['explorer/index.html']=b'<link rel="stylesheet" href="../brand.css"><link rel="stylesheet" href="/language-menu.css"><script src="/auto-translate.js"></script>Spisovna'
        for path in e.HTML_PATHS:
            approved[path]=b'<style id="ci-samizdat-review">.dark{color:black}</style>'
        for path in ('index.html','en.html'):
            approved[path]+=b'<!-- CI-EDITORIAL-BEGIN --><section>Editorial</section><!-- CI-EDITORIAL-END -->'
        approved['en.html']+=b'<section id="live-dockets" aria-labelledby="live-dockets-fallback-title">Original</section>'
        approved['zpravy/15122026-014.html']+=b'<p class="ci-source-ref"><a href="/explorer/?view=all#doc-cz-pcr-krpt-2026-08-20-rr-ku-54-2021">Evidence</a></p>'
        hashes=lambda src:{path:digest(b) for path,b in src.items()}
        expected=e.design_only_projection(approved,hashes(approved),old,hashes(old))
        with tempfile.TemporaryDirectory() as loc:
            repo=pathlib.Path(loc)
            for root,files in [('web/',approved),(e.GIT_PREFIX,expected)]:
                for path,b in files.items():
                    f=repo/(root+path);f.parent.mkdir(parents=True,exist_ok=True);f.write_bytes(b)
            seen=[]
            def snap(path):seen.append(path);return old[path]
            raw=audit.build_verified_package(repo,self.source,snap)
            self.assertEqual(set(seen),e.HTML_PATHS)
            self.assertEqual(raw,audit.build_verified_package(repo,self.source,old.__getitem__))
            e.verify_artifact(raw,self.source,digest(raw),e.PATHS)
            changed=repo/(e.GIT_PREFIX+'index.html');changed.write_bytes(b'tampered')
            with self.assertRaisesRegex(ValueError,'pinned editorial Git payload differs'):
                audit.build_verified_package(repo,self.source,old.__getitem__)
            extra=repo/(e.GIT_PREFIX+'bad.pdf');extra.write_bytes(b'outside scope')
            with self.assertRaisesRegex(ValueError,'exactly the 15'):
                audit.build_verified_package(repo,self.source,old.__getitem__)

    def test_exact_editorial_then_normal_document_append_reuses_unchanged_payload(self):
        first={'runtime_version':'old','status':'live_readback_verified','runtime_module_sha256':digest(self.prior_code)}
        v,overlay,bundle,probes=self.prepare(first,self.initial)
        self.assertEqual(set(probes),{(host,'/snapshot/'+p) for host in a.sync.HOSTS for p in e.PATHS})
        self.anchor=self.latest=v
        receipt={'runtime_version':v,'status':'live_readback_verified','runtime_module_sha256':digest(bundle),
                 'editorial_overlay':overlay}
        self.document_payload=b'canonical registry fixtures: 452'
        n,o,new_bundle,new_probes=self.prepare(receipt)
        self.assertNotEqual(v,n)
        self.assertNotEqual(digest(bundle),digest(new_bundle))
        self.assertTrue(b'451' in bundle and b'452' in new_bundle)
        self.assertEqual((o,new_probes),(overlay,probes))
        self.assertEqual(self.built[0],self.built[1])
    def test_orphan_predecessor_module_and_two_proof_owners_bind_identical_payload(self):
        descriptor,data=self.initial()
        prior={"editorial_overlay":descriptor,"runtime_version":self.anchor,"status":"live_readback_verified",
               "runtime_module_sha256":digest(self.prior_code)}
        self.latest="inactive-existing-document-version"
        actual=a.verified_orphan_editorial(prior,self.anchor,lambda:self.anchor,self.details,self.git)
        self.assertEqual(actual,(descriptor,data))
        self.assertEqual(a.verified_orphan_editorial({},self.anchor,lambda:self.anchor,self.details,self.git),(None,None))
        with self.assertRaisesRegex(ValueError,"active version changed"):
            a.verified_orphan_editorial(prior,self.anchor,lambda:self.latest,self.details,self.git)
        with self.assertRaisesRegex(ValueError,"actual module bytes differ"):
            a.verified_orphan_editorial({**prior,"runtime_module_sha256":"f"*64},self.anchor,lambda:self.anchor,self.details,self.git)
        proof={"editorial_overlay_sha256":a.sync.snapshot_digest(descriptor)}
        a.editorial_proof_digest(proof,descriptor)
        a.editorial_proof_digest({},None)
        for record in ({},{"editorial_overlay_sha256":"a"*64}):
            with self.assertRaisesRegex(ValueError,"durable orphan editorial identity differs"):
                a.editorial_proof_digest(record,descriptor)

    def test_drift_or_wrong_provider_module_fails_before_upload(self):
        r={'runtime_version':'old','status':'live_readback_verified','runtime_module_sha256':'5'*64}
        with self.assertRaisesRegex(ValueError,'actual module bytes differ'):self.prepare(r,self.initial)
        self.assertEqual(len(self.checkout),1)
        self.latest='unexpected'
        with self.assertRaisesRegex(ValueError,'active/latest'):self.prepare(r,self.initial)
    def test_optional_provider_inventory_identity_canary(self):
        r={'runtime_version':'old','status':'live_readback_verified','runtime_module_sha256':digest(self.prior_code)}
        def changed(v):
            d=self.details(v)
            return {**d,'assets':{'asset_manifest_sha256':('1' if v=='old' else '2')*64}}
        with self.assertRaisesRegex(ValueError,'retained asset manifest identity changed'):
            a.prepare_retained_editorial_version(r,self.anchor,lambda:self.anchor,lambda:self.latest,
                changed,self.build,self.upload,self.git,first=self.initial)
        # Detached inactive candidate may exist, but this helper never deploys.
        self.assertEqual(self.anchor,'old')

    def test_scope_and_generated_worker_seam(self):
        self.assertTrue(a.retained_editorial_scope({'documents':[],'web_assets':self.web}))
        self.assertFalse(a.retained_editorial_scope({'documents':[{}],'web_assets':self.web}))
        self.assertFalse(a.retained_editorial_scope({'documents':[],'web_assets':{'paths':['index.html']}}))
        a.require_retained_editorial_scope({'documents':[],'web_assets':{'paths':['index.html']}})
        with self.assertRaisesRegex(ValueError,'broad/full'):
            a.require_retained_editorial_scope({'documents':[{}],'web_assets':self.web})
        with self.assertRaisesRegex(ValueError,'broad/full'):
            a.require_retained_editorial_scope({'documents':[],'web_assets':{'paths':['index.html','explorer/index.html']}})
        with tempfile.TemporaryDirectory() as d:
            root=pathlib.Path(d)
            name=a.install_editorial_entry(root,b'export const data=1;')
            self.assertEqual(name,'versioned-editorial-worker.mjs')
            self.assertIn(b'exact??=makeEditorialProjection',(root/name).read_bytes())
            with self.assertRaises(FileExistsError):a.install_editorial_entry(root,b'export const data=1;')
    def test_outer_zip_must_contain_only_verified_editorial_payload(self):
        original=self.archive
        bad=io.BytesIO()
        with zipfile.ZipFile(bad,'w') as z:z.writestr('release-site/unsafe.pdf',b'public?')
        with patch.object(a.sync,'api',return_value=bad.getvalue()):
            with self.assertRaisesRegex(ValueError,'digest differs'):a.read_editorial_overlay(self.web,{'id':11},'old','prior',8,self.git)
            with self.assertRaisesRegex(ValueError,'unexpected contents'):
                a.read_editorial_overlay({**self.web,'artifact_sha256':digest(bad.getvalue())},{'id':11},'old','prior',8,self.git)
        with patch.object(a.sync,'api',return_value=original):
            with self.assertRaisesRegex(ValueError,'exact production anchor'):
                a.read_editorial_overlay(self.web,{'id':11},'newer','prior',8,self.git)
            with self.assertRaisesRegex(ValueError,'immutable Git payload'):
                a.read_editorial_overlay(self.web,{'id':11},'old','prior',8,lambda *_:b'invalid')
    def test_retained_readback_requires_all_probe_pairs_and_root_web_aliases(self):
        descriptor,_=self.initial()
        probes=a.editorial_target_probes(descriptor)
        seen=[]
        def read(h,path,version):
            seen.append((h,path))
            p=path.removeprefix('/snapshot/web/')
            if path=='/web/explorer/':p='explorer/index.html'
            return self.payload[p],{'Content-Type':'text/html'}
        with patch.object(a,'verify_web_readback') as prior_read,patch.object(a,'read_public',side_effect=read):
            a.editorial_readback(probes,'new',descriptor)
            self.assertEqual(len(seen),32)
            prior_read.assert_called_once()
            with self.assertRaisesRegex(ValueError,'probe inventory'):a.editorial_readback({},'new',descriptor)

if __name__=='__main__':unittest.main()
