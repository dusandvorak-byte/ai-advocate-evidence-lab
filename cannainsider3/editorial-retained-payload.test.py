import hashlib
import importlib.util
import io
from pathlib import Path
import unittest
import zipfile
base=Path(__file__).parent
spec=importlib.util.spec_from_file_location('payload',base/'editorial-retained-payload.py')
p=importlib.util.module_from_spec(spec);spec.loader.exec_module(p)

class Payload(unittest.TestCase):
    def setUp(self):
        self.source='e'*40
        self.files={p.PREFIX+a:(a+' ☕').encode() for a in p.PATHS}
        self.files.update({p.PREFIX+'web/'+a:self.files[p.PREFIX+a] for a in p.PATHS})
        self.files[p.MARKER]=(self.source+'\n').encode()
    def verify(self,files=None,override=None,paths=p.PATHS):
        raw=io.BytesIO()
        with zipfile.ZipFile(raw,'w') as archive:
            for name,b in (self.files if files is None else files).items():archive.writestr(name,b)
        data=raw.getvalue()
        return p.verify_artifact(data,self.source,override or p.digest(data),paths)
    def test_exact_package_roundtrip_and_deterministic_module(self):
        manifest,files=self.verify()
        self.assertEqual(len(manifest),15)
        self.assertEqual(files['index.html'].encode(),self.files[p.PREFIX+'index.html'])
        self.assertEqual(p.payload_module(self.source,manifest,files),p.payload_module(self.source,dict(reversed(list(manifest.items()))),files))
    def test_fails_extra_pdf_registry_source_marker_and_missing_alias(self):
        for name,value in [('release-site/data/documents-2026.json',b'x'),(p.PREFIX+'x.pdf',b'x'),(p.PREFIX+'.source-commit',b'x')]:
            with self.assertRaisesRegex(ValueError,'exact root'):self.verify({**self.files,name:value})
        copy=dict(self.files);del copy[p.PREFIX+'web/index.html']
        with self.assertRaisesRegex(ValueError,'exact root'):self.verify(copy)
    def test_fails_stale_alias_wrong_source_missing_path_wrong_artifact(self):
        with self.assertRaisesRegex(ValueError,'nonidentical'):self.verify({**self.files,p.PREFIX+'web/index.html':b'old'})
        with self.assertRaisesRegex(ValueError,'marker'):self.verify({**self.files,p.MARKER:('f'*40+'\n').encode()})
        with self.assertRaisesRegex(ValueError,'unapproved retained editorial inventory'):self.verify(paths=p.PATHS[:-1])
        with self.assertRaisesRegex(ValueError,'capsule'):self.verify(override='0'*64)

    def test_following_append_and_recovery_reembed_identical_prior_design(self):
        manifest,files=self.verify()
        pin='a'*40
        module='b'*64
        by_path={}
        for path,row in manifest.items():
            raw=files[path].encode('utf-8')
            oid=hashlib.sha1(b'blob '+str(len(raw)).encode()+b"\0"+raw).hexdigest()
            by_path[path]={**row,'git_blob':oid}
        overlay={'design_source_sha':self.source,'payload_source_sha':pin,'audit_run':1,
                 'artifact_sha256':'5'*64,'files':by_path}
        receipt={'status':'live_readback_verified','runtime_version':'anchor',
                 'runtime_module_sha256':module,'editorial_overlay':overlay}
        def read(path,sha,oid):
            self.assertTrue(path.startswith(p.GIT_PREFIX))
            self.assertEqual(sha,pin)
            relative=path.removeprefix(p.GIT_PREFIX)
            self.assertEqual(oid,by_path[relative]['git_blob'])
            return files[relative].encode('utf-8')
        def carry(r=receipt, active='anchor',latest='anchor', old_sha=module, reader=read):
            return p.retain_overlay_from_verified_receipt(r,'anchor',old_sha,active,latest,reader)
        expected=p.payload_module(self.source,manifest,files)
        self.assertEqual(carry(),expected)   # normal append
        self.assertEqual(carry(),expected)   # exact reconstruction for recovery
        with self.assertRaisesRegex(ValueError,'active/latest'):carry(latest='different')
        with self.assertRaisesRegex(ValueError,'module identity'):carry(old_sha='7'*64)
        with self.assertRaisesRegex(ValueError,'Git bytes'):carry(reader=lambda *args:b'wrong')
        self.assertIsNone(carry({k:v for k,v in receipt.items() if k!='editorial_overlay'}))

    def test_design_only_transplant_preserves_all_legacy_content(self):
        homes=('index.html','en.html')
        old={path:(b'<head></head><body><nav class="nav"></nav><main>EXACT OLD BODY</main></body>')
             for path in p.HTML_PATHS}
        for path in homes:
            old[path]=old[path].replace(b'<main>',b'<main id="latest-records" class="justice-slalom-shell state-love-shell" data-nav-current-article="yes">')
        old['zpravy/15122026-014.html']=old['zpravy/15122026-014.html'].replace(b'EXACT OLD BODY',b'<p class="original-pdf"><a href="/original.pdf">ORIGINAL</a></p>EXACT OLD BODY')
        approved={path:path.encode() for path in p.PATHS}
        style=b'<style id="ci-samizdat-review">.dark{color:black}</style>'
        fragment=b'<!-- CI-EDITORIAL-BEGIN --><section>Editorial</section><!-- CI-EDITORIAL-END -->'
        fallback=b'<section id="live-dockets" aria-labelledby="live-dockets-fallback-title">Original</section>'
        note=b'<p class="ci-source-ref"><a href="/explorer/?view=all#doc-cz-pcr-krpt-2026-08-20-rr-ku-54-2021">Evidence</a></p>'
        for path in p.HTML_PATHS:
            approved[path]=style+(fragment if path in homes else b'')+(fallback if path=='en.html' else b'')+(note if path=='zpravy/15122026-014.html' else b'')
        hashes=lambda m:{path:p.digest(data) for path,data in m.items()}
        out=p.design_only_projection(approved,hashes(approved),old,hashes(old))
        self.assertEqual(set(out),set(p.PATHS))
        for path in p.HTML_PATHS:
            undo=out[path].replace(style,b'')
            if path in homes:undo=undo.replace(b'\n'+fragment+(b'\n'+fallback if path=='en.html' else b''),b'')
            if path=='zpravy/15122026-014.html':undo=undo.replace(note,b'')
            self.assertEqual(undo,old[path])
        with self.assertRaisesRegex(ValueError,'digest mismatch'):
            p.design_only_projection(approved,hashes(approved),{**old,'index.html':b'changed'},hashes(old))

if __name__=='__main__':unittest.main()
