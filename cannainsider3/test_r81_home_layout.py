"""Offline R8.1 successor tests, using only existing pinned public assets."""
import copy
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
import zipfile

HERE = Path(__file__).parent
ROOT = HERE.parent
def load(name, file):
    spec = importlib.util.spec_from_file_location(name, HERE/file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

q = load("r81_home_layout_packer", "prepare-retained-editorial-audit.py")
s,p,a = q.successor,q.payload,q.activation
def oid(raw): return hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\x00"+raw).hexdigest()

class SharedHomeLayoutTests(unittest.TestCase):
    def setUp(self):
        enrolled = ROOT / "web" / s.HOME_LAYOUT_PATH
        if enrolled.is_file():
            self.css = s.exact_home_layout(enrolled.read_bytes())
        else:
            self.css = s.extract_home_layout((ROOT/"web/index.html").read_bytes())[1]
        self.old = {k: ("frozen "+k).encode() for k in p.A35_CATALOG_PATHS}
        for key in (p.COVER_PATH,p.CATALOG_PATH,p.A35_PATH):
            self.old[key] = (ROOT/s.PIN/key).read_bytes()
            p.text_or_cover(key,self.old[key])
        self.old_source = self.old.copy()
        for name in s.HOMES:
            block = b'<style id="ci-v7-home-layout">'+self.css+b"</style>"
            self.old[name] = b"<html><head>"+block+b"</head><body>frozen fallback</body></html>"
            self.old_source[name] = b"<html><head>"+block+b"</head><body>readable source</body></html>"
        for name in s.CHARTA:
            self.old[name] = self.old_source[name] = b'<img src="/'+p.COVER_PATH.encode()+b'">'
        self.new = self.old.copy()
        self.new_source = self.old_source.copy()
        for name in s.HOME_LAYOUT_CHANGES:
            if name in s.HOMES:
                self.new[name] = s.extract_home_layout(self.old[name])[0]
                self.new_source[name] = s.extract_home_layout(self.old_source[name])[0]
            else:
                value = self.css if name==p.HOME_LAYOUT_PATH else ("new "+name).encode()
                self.new[name] = self.new_source[name] = value
        self.snapshot = self.receipt(self.old)
        self.snapshot_raw = json.dumps(self.snapshot,sort_keys=True).encode()
        self.intent = self.intent_for(self.old_source,self.old,self.new_source,self.new,s.HOME_LAYOUT_SCHEMA,self.snapshot_raw)

    def receipt(self, assets):
        return {"status":"live_readback_verified","target_sha":"b"*40,
         "runtime_version":"31c08c63-65cd-4352-9f0d-20f0ff8baa12","runtime_module_sha256":"d"*64,
         "editorial_overlay":{"design_source_sha":"a"*40,"payload_source_sha":"a"*40,"audit_run":1,
          "artifact_sha256":"c"*64,"files":{k:{"sha256":p.digest(v),"git_blob":oid(v),"size":len(v)} for k,v in assets.items()}}}

    def intent_for(self, before_src,before_pin,after_src,after_pin,schema,raw):
        h=p.digest; changes={}
        for k,b in after_pin.items():
            if before_pin.get(k)==b:continue
            changes[k]={"prior_source_sha256":h(before_src.get(k,b"")),"prior_payload_sha256":h(before_pin.get(k,b"")),
                        "next_source_sha256":h(after_src[k]),"next_payload_sha256":h(b),"splices":[]}
        return {"schema":schema,"base_sha":"a"*40,"prior_receipt_run":1,"prior_receipt_sha256":h(raw),
                "prior_worker_version":"31c08c63-65cd-4352-9f0d-20f0ff8baa12",
                "prior_release_sha":"b"*40,"explorer_test_change":None,"changes":changes}

    def project(self,written=None,pinned=None,intent=None,prior=None,base=None,paths=None,receipt=None):
        prior=self.old if prior is None else prior
        base=self.old_source if base is None else base
        receipt=self.snapshot if receipt is None else receipt
        def exact_git(path,revision,expected):
            k=path.removeprefix(s.PIN);b=prior[k]
            self.assertEqual(revision,"a"*40);self.assertEqual(oid(b),expected)
            return b
        return s.projection(paths or p.HOME_LAYOUT_PATHS,intent or self.intent,receipt,json.dumps(receipt,sort_keys=True).encode(),
            prior.__getitem__,(pinned or self.new).__getitem__,(written or self.new_source).__getitem__,exact_git,
            read_base_source=base.__getitem__)

    def test_exact_slot_18_19_and_hostile_variants(self):
        self.assertEqual(self.project(),self.new)
        css=p.HOME_LAYOUT_PATH
        for to_pin,to_source,meta,paths in [
            ({**self.new,"en.html":self.new["en.html"]+b"x"},None,None,None),
            (None,{**self.new_source,css:self.css+b"x"},None,None),
            (None,{**self.new_source,"index.html":self.new_source["index.html"]+b"x"},None,None),
            (None,None,{k:v for k,v in self.intent.items() if k!="prior_receipt_sha256"},None),
            (None,None,{**self.intent,"changes":{**self.intent["changes"],"unrelated.css":self.intent["changes"][css]}},None),
            (None,None,None,p.A35_CATALOG_PATHS),
        ]:
            with self.assertRaises((ValueError,TypeError,KeyError)):self.project(written=to_source,pinned=to_pin,intent=meta,paths=paths)
        for dirty in (self.old_source["index.html"].replace(self.css,b"x"),self.old_source["index.html"]+s.HOME_LAYOUT_LINK):
            with self.assertRaises(ValueError):s.extract_home_layout(dirty)

    def test_future_ordinary_successor_requires_exact_css_and_keeps_link(self):
        p0,s0=self.new,self.new_source
        old=self.receipt(p0);raw=json.dumps(old,sort_keys=True).encode()
        key="explorer/spisovna.css";value=b"ordinary V2 newer CSS"
        p1,s1={**p0,key:value},{**s0,key:value}
        intent=self.intent_for(s0,p0,s1,p1,s.V2_SCHEMA,raw)
        self.assertEqual(self.project(written=s1,pinned=p1,intent=intent,prior=p0,base=s0,receipt=old),p1)
        with self.assertRaises(ValueError):
            self.project(written=s1,pinned=p1,intent=intent,prior=p0,base=s0,receipt=old,paths=p.A35_CATALOG_PATHS)
        newhome=s0["index.html"].replace(s.HOME_LAYOUT_LINK,b"")
        newpin=p0["index.html"].replace(s.HOME_LAYOUT_LINK,b"")
        s2,p2={**s0,"index.html":newhome},{**p0,"index.html":newpin}
        lost=self.intent_for(s0,p0,s2,p2,s.V2_SCHEMA,raw)
        lost["changes"]["index.html"]["splices"]=[{"old":s.HOME_LAYOUT_LINK.decode(),"new":""}]
        with self.assertRaisesRegex(ValueError,"stylesheet absent"):
            self.project(written=s2,pinned=p2,intent=lost,prior=p0,base=s0,receipt=old)

    def bundle(self, files):
        by=io.BytesIO()
        with zipfile.ZipFile(by,"w",compression=zipfile.ZIP_DEFLATED) as z:
            z.writestr(p.MARKER,"a"*40+"\n")
            for k,v in sorted(files.items()):
                for pre in ("","web/"):z.writestr(p.PREFIX+pre+k,v)
        inner=by.getvalue()
        m,f=p.verify_artifact(inner,"a"*40,p.digest(inner),tuple(files))
        return p.payload_module("a"*40,m,f)

    def test_future_append_exact_runtime_overlay_and_worker_adapter(self):
        prior=self.bundle(self.old); expected=self.bundle(self.new)
        self.assertNotIn(p.HOME_LAYOUT_MODULE_MARKER,prior)
        self.assertEqual(expected.splitlines(keepends=True).count(p.HOME_LAYOUT_MODULE_MARKER),1)
        future=self.receipt(self.new); anchor=future["runtime_version"]
        def get(rel,src,git_blob):
            b=self.new[rel.removeprefix(s.PIN)];self.assertEqual(src,"a"*40); self.assertEqual(git_blob,oid(b));return b
        self.assertEqual(p.retain_overlay_from_verified_receipt(future,anchor,"d"*64,anchor,anchor,get),expected)
        with self.assertRaises(ValueError):
            p.retain_overlay_from_verified_receipt(future,anchor,"d"*64,anchor,"foreign",get)
        with self.assertRaises(ValueError):
            self.bundle({**self.new,p.HOME_LAYOUT_PATH:self.css[:-1]+b"x"})
        with self.assertRaises(ValueError):
            self.bundle({**self.new,"private-extra.css":b"x"})
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            name=a.install_editorial_entry(root,expected)
            self.assertIn(b"makeHomeLayoutProjection",(root/name).read_bytes())
            code="""import assert from 'node:assert/strict';
import {makeHomeLayoutProjection as make} from './home-layout-assets.mjs';
import {editorialManifest as m,editorialFiles as f} from './editorial-projection-data.mjs';
const a=await make(m,f);assert.equal(a('/home-layout.css').bytes.length,30206);
assert.equal(a('/home-layout.css').media,'text/css; charset=utf-8');
assert.equal(a('/auto-translate.js').bytes.length,2812);
const expectedCatalog=m['data/institutions.json'];
assert.equal(a('/data/institutions.json').bytes.length,expectedCatalog.size);
assert.equal(a('/data/institutions.json').media,'application/json; charset=utf-8');
assert.deepEqual(a('/data/institutions.json').bytes,new TextEncoder().encode(f['data/institutions.json']));
await assert.rejects(make(m,{...f,'data/institutions.json':f['data/institutions.json']+' '}));
await assert.rejects(make({...m,'data/institutions.json':{...expectedCatalog,size:expectedCatalog.size+1}},f));
await assert.rejects(make({...m,'data/institutions.json':{...expectedCatalog,sha256:'f'.repeat(64)}},f));
assert.equal(a('/forged.css'),undefined);
await assert.rejects(make(m,{...f,'home-layout.css':f['home-layout.css']+' '}));"""
            subprocess.run(["node","--input-type=module","-e",code],cwd=root,check=True)
        # Exercise both exact catalog versions through real parent adapters.
        original=json.loads(self.new[p.CATALOG_PATH]);
        if original["institutions"][-1]["id"]=="CZ-DIA":
            original["institutions"].pop();original["updated_on"]="2026-10-06"
        old_catalog=(json.dumps(original,ensure_ascii=False,indent=2)+"\n").encode()
        self.assertEqual(p.digest(old_catalog),p.CATALOG_SHA256)
        original["institutions"].append({"id":"CZ-DIA","country":"CZ","type":"public_institution","name":"Digitální a informační agentura","short_name":"DIA","name_en":"Digital and Information Agency"});original["updated_on"]="2026-12-25"
        new_catalog=(json.dumps(original,ensure_ascii=False,indent=2)+"\n").encode()
        self.assertEqual(p.digest(new_catalog),p.CATALOG_DIA_SHA256)
        for variant in (old_catalog,new_catalog):
            with tempfile.TemporaryDirectory() as td:
                root=Path(td);a.install_editorial_entry(root,self.bundle({**self.new,p.CATALOG_PATH:variant}))
                subprocess.run(["node","--input-type=module","-e",code],cwd=root,check=True)
