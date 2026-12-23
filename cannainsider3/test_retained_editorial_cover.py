"""Fixed V9 cover generation preserves old data modules and rejects extra paths."""
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import tempfile
import subprocess
import unittest
from unittest.mock import patch
import zipfile

HERE=Path(__file__).resolve().parent
def mod(name,filename):
    spec=importlib.util.spec_from_file_location(name,HERE/filename)
    out=importlib.util.module_from_spec(spec);spec.loader.exec_module(out);return out
payload=mod("editorial_payload_v9_cover","editorial-retained-payload.py")
activation=mod("activation_v9_cover","activate-public-mirror.py")

def bundle(files,alias_override=None):
    raw=io.BytesIO()
    with zipfile.ZipFile(raw,"w",zipfile.ZIP_DEFLATED) as z:
        z.writestr(payload.MARKER,"a"*40+"\n")
        for path,body in files.items():
            z.writestr(payload.PREFIX+path,body)
            z.writestr(payload.PREFIX+"web/"+path,alias_override if alias_override and path==payload.COVER_PATH else body)
    return raw.getvalue()

class EditorialCoverTest(unittest.TestCase):
    def setUp(self):self.old={p:p.encode() for p in payload.PATHS}

    def test_existing_generation_does_not_load_cover_adapter(self):
        raw=bundle(self.old)
        manifest,files=payload.verify_artifact(raw,"a"*40,payload.digest(raw),payload.PATHS)
        body=payload.payload_module("a"*40,manifest,files)
        self.assertNotIn(payload.COVER_MODULE_MARKER,body)
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); entry=activation.install_editorial_entry(root,body)
            self.assertNotIn(b"cover.mjs",(root/entry).read_bytes())
            self.assertEqual((root/"editorial-retained-assets.mjs").read_bytes(),
                             (HERE/"editorial-retained-assets.mjs").read_bytes())

    def test_chronology_generation_is_conditional_and_rejects_foreign_code(self):
        import ast
        tree=ast.parse((HERE/"activate-public-mirror.py").read_text())
        fn=next(x for x in tree.body if isinstance(x,ast.FunctionDef) and x.name=="install_cover_chronology")
        snippets={node.targets[0].id:node.value.value for node in fn.body if isinstance(node,ast.Assign)
                  and isinstance(node.targets[0],ast.Name) and isinstance(node.value,ast.Constant)}
        old,new=snippets["old"],snippets["new"]
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); worker=root/"cannainsider3/unified-preview-worker.mjs";worker.parent.mkdir()
            worker.write_text("before\n"+old+"\nafter")
            prior=worker.read_bytes()
            activation.install_cover_chronology(root,activation.sync.SLALOM_CODE,b"old editorial")
            self.assertEqual(worker.read_bytes(),prior)
            activation.install_cover_chronology(root,activation.sync.SLALOM_CODE,payload.COVER_MODULE_MARKER)
            self.assertEqual(worker.read_text(),"before\n"+new+"\nafter")
            with self.assertRaises(ValueError):
                activation.install_cover_chronology(root,activation.sync.SLALOM_CODE,payload.COVER_MODULE_MARKER)

    def test_fixed_binary_extended_generation_and_alias_proof(self):
        raw=b"RIFF"+(8).to_bytes(4,"little")+b"WEBPtest"
        # This is only a unit-test object; the protected contract production
        # default always pins the real 527204B review hash.
        self.assertEqual(payload.COVER_SIZE,527204)
        self.assertEqual(payload.COVER_SHA256,"5a58ce8ed5ef306bce8dd45fa54d40b69f2f06e42d2eb7cfd89e8c266d7c39fa")
        with patch.object(payload,"COVER_SIZE",len(raw)),patch.object(payload,"COVER_SHA256",hashlib.sha256(raw).hexdigest()):
            files={**self.old,payload.COVER_PATH:raw}
            b=bundle(files)
            manifest,text=payload.verify_artifact(b,"a"*40,payload.digest(b),payload.COVER_PATHS)
            self.assertEqual(payload.source_bytes(payload.COVER_PATH,text[payload.COVER_PATH]),raw)
            self.assertTrue(payload.payload_module("a"*40,manifest,text).endswith(payload.COVER_MODULE_MARKER))
            for invalid in (bundle(files,b"corrupt"),bundle({**files,"assets/arbitrary.webp":raw}),
                            bundle({**files,payload.COVER_PATH:b"wrong"})):
                with self.assertRaises(ValueError):
                    payload.verify_artifact(invalid,"a"*40,payload.digest(invalid),payload.COVER_PATHS)

    def test_context_chronology_exact_sealed_home_pair(self):
        marker=activation.CONTEXT_CHRONOLOGY_MARKER
        cover=b"RIFF"+(8).to_bytes(4,"little")+b"WEBPtest"
        base={**self.old,payload.COVER_PATH:cover}
        def module(files):
            b=bundle(files)
            manifest,text=payload.verify_artifact(b,"a"*40,payload.digest(b),payload.COVER_PATHS)
            return payload.payload_module("a"*40,manifest,text)
        def seal_pins(root,files):
            manifest={"files":{}}
            for name in ("index.html","en.html"):
                raw=files[name];p=root/payload.GIT_PREFIX/name
                p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(raw)
                manifest["files"][name]={"size":len(raw),"sha256":hashlib.sha256(raw).hexdigest()}
            manifest["files"][payload.COVER_PATH]={}
            return manifest
        with patch.object(payload,"COVER_SIZE",len(cover)),patch.object(payload,"COVER_SHA256",hashlib.sha256(cover).hexdigest()):
            old=module(base)
            self.assertFalse(activation.context_chronology_enabled(old))
            with tempfile.TemporaryDirectory() as d:
                root=Path(d);worker=root/"cannainsider3/unified-preview-worker.mjs";worker.parent.mkdir()
                worker.write_bytes(b"unchanged prior chronology")
                activation.install_context_chronology(root,old)
                self.assertEqual(worker.read_bytes(),b"unchanged prior chronology")
                self.assertFalse(activation.context_chronology_expected(root,seal_pins(root,base)))
                pair={**base,"index.html":marker,"en.html":marker}
                body=module(pair)
                self.assertTrue(activation.context_chronology_enabled(body))
                self.assertFalse(activation.actor_chronology_enabled(body))
                actor=activation.ACTOR_CHRONOLOGY_MARKER
                both={**pair,"index.html":marker+actor,"en.html":marker+actor}
                self.assertTrue(activation.actor_chronology_enabled(module(both)))
                for invalid in ({**both,"en.html":marker},{**both,"index.html":marker+actor*2}, {**both,"news/index.html":actor}):
                    with self.assertRaises(ValueError):activation.actor_chronology_enabled(module(invalid))
                desc=seal_pins(root,pair)
                self.assertTrue(activation.context_chronology_expected(root,desc))
                (root/payload.GIT_PREFIX/"en.html").write_bytes(b"wrong")
                with self.assertRaises(ValueError):
                    activation.context_chronology_expected(root,desc)
                for bad in ({**pair,"en.html":base["en.html"]},{**pair,"en.html":marker*2}):
                    with self.assertRaises(ValueError):activation.context_chronology_enabled(module(bad))
                    with self.assertRaises(ValueError):activation.context_chronology_expected(root,seal_pins(root,bad))
                with self.assertRaises(ValueError):
                    activation.context_chronology_enabled(module({**pair,"news/index.html":marker}))

    def test_context_chronology_readback_rejects_wrong_direction_and_count(self):
        # Synthetic registry and transport; exercise existing real JS readback, not a second verifier.
        script=r"""
import assert from 'node:assert/strict';
import {verifyProduction,verifyChronologyContext} from './scripts/verify-cannainsider-production.mjs';
const canon={documents:[
 {id:'doc-state',submission_side:'incoming_from_state_or_public_institution'},
 {id:'doc-out',submission_side:'outgoing_from_user_or_alliance'},
 {id:'doc-private',submission_side:'incoming_from_private_institution'},
 {id:'doc-unknown',submission_side:null}
]};
const reg={counts:{total:4},documents:canon.documents.map(d=>({id:d.id}))};
const version='12345678-1234-1234-1234-123456789abc',revision='a'.repeat(40);
const release={version,runtime_revision:revision,runtime_snapshot_sha256:'b'.repeat(64)};
const html=(lang,n=4)=>'<html lang="'+lang+'"><main><h1>Chronology</h1><p>'+
 (lang==='en'? `Showing ${n} records of ${n} total. Sorted by the documented chronology date (issue date when it is the chronology date). `:
 `Zobrazeno ${n} položek z ${n} listin. Řazení podle doloženého data chronologie (datum vydání, pokud je datem chronologie). `)+'</p><nav aria-label="'+
 (lang==='en'?'Record direction':'Směr listin')+'" class="ci-chron-nav">'+
 ['all','state','out','private','unknown'].map((side,i)=>'<a '+(i===0?'aria-current="page" ':'')+
 'href="/chronology/?lang='+lang+'&amp;side='+side+'">'+side+' ('+(i===0?n:Number(n>0))+')</a>').join('')+
 '</nav><ol>'+
 (n?['state','out','private','unknown'].map(x=>'<li id="doc-'+x+'" data-document-id="doc-'+x+'" data-direction="'+x+'">'+x+'</li>').join(''):'')+
 '</ol></main></html>';
const verify=async (change,context=true)=>{
 let reads=0;
 const receipt=await verifyProduction(canon,canon,{webOnly:true,expectedRevision:revision,chronologyContext:context,
  fetchImpl:async url=>{
   reads++;const u=new URL(url);let body;
   if(u.pathname==='/api/registry')body=JSON.stringify(reg);
   else if(u.pathname==='/data/documents-2026.json')body=JSON.stringify(canon);
   else if(u.pathname==='/api/release')body=JSON.stringify(release);
   else if(u.pathname==='/chronology/')body=change(html(u.searchParams.get('lang')),u.searchParams.get('lang'));
   else assert.fail('Unexpected GET '+u.pathname);
   return new Response(body,{status:200,headers:{'x-cannainsider-version':version}});
 }});
 assert.equal(receipt.status,'live_readback_verified');assert.equal(reads,10);
};
await verify(x=>x);
for(const lang of ['cs','en']){
 const empty={counts:{total:0},documents:[]};
 assert.deepEqual(verifyChronologyContext(html(lang,0),empty,empty,lang),{all:0,state:0,out:0,private:0,unknown:0});
 const old=lang==='en'?'Showing 4 of 4':'Zobrazeno 4 z 4';
 assert.throws(()=>verifyChronologyContext(html(lang).replace(/(<h1>[^<]+<\/h1><p>)[^<]+/,'$1'+old),reg,canon,lang),/Chronology visible count differs/);
 const incorrect=lang==='en'?'records of 4 total':'položek z 4 listin';
 assert.throws(()=>verifyChronologyContext(html(lang).replace(incorrect,incorrect.replace('4','5')),reg,canon,lang),/Chronology visible count differs/);
}
await verify((_,lang)=>'<html lang="'+lang+'">legacy</html>',false);
await assert.rejects(verify(x=>x.replace('data-direction="state"','data-direction="out"')), /Chronology direction differs/);
await assert.rejects(verify(x=>x.replace('state (1)','state (2)')), /Chronology filter count differs/);
await assert.rejects(verify((_,lang)=>'<html lang="'+lang+'">legacy</html>'), /Chronology row count/);
"""
        subprocess.run(["node","--input-type=module","-e",script],cwd=HERE.parent,check=True)

    def test_retained_web_resume_only_renewed_approval_for_exact_final_lf(self):
        old,current,head,source,release=("a"*40,"b"*40,"c"*40,"d"*40,"e"*40)
        contract=activation.sync.capsule_contract
        cap={"schema_version":1,"source_sha":source,"prior_release_sha":release,
             "prior_worker_version":"12345678-1234-1234-1234-123456789abc","documents":[],
             "web_assets":{"source_sha":source,"audit_run":55,"artifact_sha256":"f"*64,
                           "paths":sorted(payload.COVER_PATHS)}}
        # The real original capsule already ends in LF; renewal adds one more.
        original=json.dumps(cap,separators=(",",":")).encode()+b"\n"
        digest=lambda raw:hashlib.sha256(raw).hexdigest()
        def approval(raw,authorized=True):
            return json.dumps({"schema_version":1,"authorization_scope":contract.SCOPE,"authorized":authorized,
                "authorized_target_sha":source,"capsule_sha256":digest(raw)},separators=(",",":")).encode()
        env={"GITHUB_ACTIONS":"true","GITHUB_EVENT_NAME":"workflow_dispatch","GITHUB_REF":"refs/heads/main",
             "GITHUB_REPOSITORY":activation.REPO,"GITHUB_JOB":"recover-production",
             "RECOVERY_OPERATION":"resume","GITHUB_SHA":head}
        def verify(new_bytes,*,latest=current,head_approval=None,current_approval=None,ancestor=True,resume=True,env_update=None):
            new_auth=current_approval if current_approval is not None else approval(new_bytes)
            def raw(path,ref):
                if ref==old:return approval(original) if path==activation.sync.AUTH_PATH else original
                if ref==current:return new_auth if path==activation.sync.AUTH_PATH else new_bytes
                assert ref==head
                return (head_approval if head_approval is not None else (approval(original) if latest==old else new_auth)) if path==activation.sync.AUTH_PATH else new_bytes
            def api(path):
                if path.startswith("commits?"):return [{"sha":latest}]
                if path=="compare/"+old+"..."+current:return {"status":"ahead" if ancestor else "diverged"}
                raise AssertionError(path)
            calls=[]
            def exact(ref,raw_capsule,*,recovery_head):
                self.assertEqual(recovery_head,head);calls.append(ref)
                self.assertEqual(raw_capsule,raw(activation.sync.CAPSULE_PATH,ref))
                auth=raw(activation.sync.AUTH_PATH,ref)
                return contract.verify_capsule(raw_capsule,auth),auth
            with patch.dict(os.environ,{**env,**(env_update or {})},clear=True), \
                 patch.object(activation.sync,"raw",side_effect=raw),patch.object(activation.sync,"api",side_effect=api), \
                 patch.object(activation.sync,"direct_authorization",side_effect=exact):
                result=activation.authenticate_web_recovery_approval(old,original,head,resume=resume)
            self.assertEqual(calls,[old] if latest==old else [old,current]);return result
        self.assertEqual(verify(original,latest=old,resume=False),(cap,None))
        self.assertEqual(verify(original+b"\n"),(cap,{"authorization_sha":current,"capsule_sha256":digest(original+b"\n")}))
        for raw,kwargs in [
            (original+b"\n\n",{}),(original+b" ",{}),(original.replace(b'55',b'56')+b"\n",{}),
            (original.replace(release.encode(),b'1'*40)+b"\n",{}),
            (original+b"\n",{"head_approval":approval(original)}),
            (original+b"\n",{"current_approval":approval(original+b"\n",authorized=False)}),
            (original+b"\n",{"ancestor":False}),(original+b"\n",{"resume":False}),
            (original+b"\n",{"env_update":{"GITHUB_JOB":"production"}}),
            (original+b"\n",{"env_update":{"RECOVERY_OPERATION":"reconcile_active"}}),
            (original+b"\n",{"env_update":{"GITHUB_SHA":"1"*40}}),
            (original+b"\n",{"latest":old}),
        ]:
            with self.subTest(kwargs=kwargs,raw=raw):
                with self.assertRaises(ValueError):verify(raw,**kwargs)

class InstitutionCatalogTest(unittest.TestCase):
    def test_exact_generation_alias_and_runtime_seam(self):
        old={p:p.encode() for p in payload.PATHS}
        cover=b"RIFF"+(8).to_bytes(4,"little")+b"WEBPtest"
        catalog=b'{"version":2,"institutions":[]}'
        base={**old,payload.COVER_PATH:cover}
        files={**base,payload.CATALOG_PATH:catalog}
        self.assertEqual(payload.CATALOG_SHA256,
                         "041b6bf4e68ee8126c7aa8dd765dd1aebcd62a5d2e72c7d5ef36ee18d5828d65")
        def verify(rows,paths):
            z=bundle(rows)
            m,f=payload.verify_artifact(z,"a"*40,payload.digest(z),paths)
            return payload.payload_module("a"*40,m,f)
        with patch.object(payload,"COVER_SIZE",len(cover)),patch.object(payload,"COVER_SHA256",payload.digest(cover)),patch.object(payload,"CATALOG_SHA256",payload.digest(catalog)):
            cover_only=verify(base,payload.COVER_PATHS)
            expanded=verify(files,payload.CATALOG_PATHS)
            self.assertNotIn(payload.CATALOG_MODULE_MARKER,cover_only)
            self.assertTrue(expanded.endswith(payload.CATALOG_MODULE_MARKER+payload.COVER_MODULE_MARKER))
            with self.assertRaises(ValueError):
                verify({**files,payload.CATALOG_PATH:catalog+b" "},payload.CATALOG_PATHS)
            with self.assertRaises(ValueError):
                verify({**files,"data/unreviewed.json":b"{}"},(*payload.CATALOG_PATHS,"data/unreviewed.json"))
            for body,uses_catalog in ((cover_only,False),(expanded,True)):
                with tempfile.TemporaryDirectory() as d:
                    here=Path(d); entry=activation.install_editorial_entry(here,body)
                    self.assertEqual((here/"institution-catalog-assets.mjs").exists(),uses_catalog)
                    self.assertEqual(b"institution-catalog-assets.mjs" in (here/entry).read_bytes(),uses_catalog)

class A35ExactScopeTest(unittest.TestCase):
    def test_a35_marker_preserves_both_existing_cover_modes(self):
        for catalog in (False,True):
            suffix=(payload.CATALOG_MODULE_MARKER if catalog else b"")+payload.COVER_MODULE_MARKER
            original=b"prior\n"+suffix
            current=b"next\n"+payload.A35_MODULE_MARKER+suffix
            self.assertFalse(payload.a35_module(original))
            self.assertTrue(payload.a35_module(current))
            for body,enabled in ((original,False),(current,True)):
                with tempfile.TemporaryDirectory() as d:
                    here=Path(d); entry=activation.install_editorial_entry(here,body)
                    self.assertEqual((here/"a35-translation-assets.mjs").exists(),enabled)
                    self.assertEqual(b"a35-translation-assets.mjs" in (here/entry).read_bytes(),enabled)

if __name__=="__main__":unittest.main()

