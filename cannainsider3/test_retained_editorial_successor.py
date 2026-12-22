"""Successor gate exact Git/non-PDF boundary and independently rendered bytes."""
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

HERE=Path(__file__).parent
def load(name,path):
    spec=importlib.util.spec_from_file_location(name,HERE/path)
    m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
s=load("successor","editorial-retained-successor.py")
p=load("payload","editorial-retained-payload.py")

class SuccessorTests(unittest.TestCase):
    def setUp(self):
        self.home={p:b"<body>editorial legacy navigation"+s.CSS_OLD+b"</body>" for p in s.HOMES}
        self.receipt_bytes=b"trusted receipt fixture"
        self.intent={"schema":"explorer-housekeeping-v1","base_sha":"a"*40,"prior_receipt_run":340,
                     "prior_receipt_sha256":s.digest(self.receipt_bytes),"prior_worker_version":"e8c22e5c-a79f-4b8a-bd10-69aee49e06b5",
                     "prior_release_sha":"b"*40,"changes":{},"explorer_test_change":None}
    def git(self,root,*args):return subprocess.check_output(["git","-C",str(root),*args],stderr=subprocess.DEVNULL)
    def test_exact_git_only_permits_matching_non_pdf_source_and_payload(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);self.git(root,"init");self.git(root,"config","user.name","Synthetic");self.git(root,"config","user.email","synthetic@example.test")
            def write(path,data,executable=False):
                f=root/path;f.parent.mkdir(parents=True,exist_ok=True);f.write_bytes(data);f.chmod(0o755 if executable else 0o644)
            def commit():
                self.git(root,"add","-A");self.git(root,"commit","-m","fixture");return self.git(root,"rev-parse","HEAD").decode().strip()
            for path in s.PATHS:
                for prefix in ("web/",s.PIN):write(prefix+path,b"old")
            write(s.EXPLORER_TEST,b"prior test")
            before=commit();self.intent["base_sha"]=before
            for path in s.PATHS:
                for prefix in ("web/",s.PIN):write(prefix+path,b"new")
                self.intent["changes"][path]={name:s.digest(data) for name,data in
                    (("prior_payload_sha256",b"old"),("next_payload_sha256",b"new"),
                     ("prior_source_sha256",b"old"),("next_source_sha256",b"new"))}
            self.intent["explorer_test_change"]={"before_sha256":s.digest(b"prior test"),"after_sha256":s.digest(b"next test")}
            write(s.EXPLORER_TEST,b"next test")
            write(s.INTENT,json.dumps(self.intent).encode())
            after=commit()
            self.assertTrue(s.approved_push(root,before,after))
            self.assertFalse(s.approved_push(root,"c"*40,after))
            # Raw parent metadata is authoritative even in a depth-one clone
            # before the one missing object has been fetched.
            shallow=root/"shallow"
            self.git(root,"clone","--depth=1",root.as_uri(),str(shallow))
            s.verify_first_parent(shallow,before,after)
            self.assertFalse(s.approved_push(shallow,before,after))
            depth_two=root/"depth-two"
            self.git(root,"clone","--depth=2",root.as_uri(),str(depth_two))
            self.assertTrue(s.approved_push(depth_two,before,after))
            def amend():
                self.git(root,"add","-A","--",":(exclude)shallow",":(exclude)depth-two")
                self.git(root,"commit","--amend","--no-edit")
                return self.git(root,"rev-parse","HEAD").decode().strip()
            for path in ("web/documents/unknown.pdf","web/data/documents-2026.json","project-memory/registry-source.json","test/other.test.mjs"):
                write(path,b"tamper");self.assertFalse(s.approved_push(root,before,amend()))
                (root/path).unlink();amend()
            write(s.EXPLORER_TEST,b"wrong test");self.assertFalse(s.approved_push(root,before,amend()))
            write(s.EXPLORER_TEST,b"next test");amend()
            write(s.PIN+"index.html",b"tamper");self.assertFalse(s.approved_push(root,before,amend()))
            write(s.PIN+"index.html",b"new",True);self.assertFalse(s.approved_push(root,before,amend()))
    def test_projection_pins_exact_predecessor_and_unchanged_files(self):
        from unittest.mock import patch
        old={x:("old "+x).encode() for x in p.PATHS}
        next_bytes=old.copy()
        for x in s.PATHS:next_bytes[x]=("new "+x).encode()
        files={x:{"size":len(old[x]),"sha256":s.digest(old[x]),"git_blob":"d"*40} for x in p.PATHS}
        receipt={"status":"live_readback_verified","target_sha":self.intent["prior_release_sha"],
                 "runtime_version":self.intent["prior_worker_version"],
                 "editorial_overlay":{"files":files,"payload_source_sha":"a"*40}}
        for x in s.PATHS:self.intent["changes"][x]={
            "prior_payload_sha256":s.digest(old[x]),"next_payload_sha256":s.digest(next_bytes[x]),
            "prior_source_sha256":"a"*64,"next_source_sha256":"b"*64}
        def verify(receipt_bytes=None,live=None,pinned=None):
            return s.projection(p.PATHS,self.intent,receipt,receipt_bytes or self.receipt_bytes,
                (live or old).__getitem__,(pinned or next_bytes).__getitem__,next_bytes.__getitem__,
                lambda path,commit,expected:old[path.removeprefix(s.PIN)],read_base_source=old.__getitem__)
        with (patch.object(s,"exact_home_variant",side_effect=lambda x,_:next_bytes[x]),
              patch.object(s,"home_ux_variant",side_effect=lambda x,_:next_bytes[x])):
            self.assertEqual(verify(),next_bytes)
            with self.assertRaisesRegex(ValueError,"prior protected receipt"):verify(receipt_bytes=b"wrong")
            with self.assertRaisesRegex(ValueError,"prior sealed payload"):verify(live={**old,"news/index.html":b"rogue"})
            with self.assertRaisesRegex(ValueError,"independent live|independent projection"):
                verify(pinned={**next_bytes,"news/index.html":b"rogue"})

    def test_paired_charter_style_only_exact_source_and_original_payload(self):
        old=b"<html><head><title>history</title></head><body><pre>authored notes 42</pre></body></html>"
        pinned=old.replace(b"<pre>",b'<p>approved separately preserved link</p><pre>')
        style=b'<style id="ci-charter-journal">\n.document-transcript pre{font-size:1.05rem}\n</style>\n'
        src=old.replace(b"</head>",style+b"</head>")
        projected,block=s.exact_charta_variant(pinned,old,src)
        self.assertEqual(block,style)
        self.assertEqual(projected.replace(style,b"",1),pinned)
        for tamper in (src.replace(b"notes 42",b"notes 43"),src.replace(b"font-size:1.05rem",b"content:fake"),
                       src.replace(b"font-size:1.05rem",b"background:url(test)"),src+style):
            with self.assertRaises(ValueError):s.exact_charta_variant(pinned,old,tamper)
        for x in s.PATHS:
            self.intent["changes"][x]={name:s.digest(data) for name,data in
                    (("prior_payload_sha256",b"old"),("next_payload_sha256",b"new"),
                     ("prior_source_sha256",b"old"),("next_source_sha256",b"new"))}
        one=next(iter(s.CHARTA));self.intent["changes"][one]=next(iter(self.intent["changes"].values()))
        with self.assertRaisesRegex(ValueError,"wrong successor change set"):s.check_intent(self.intent)
        for x in s.CHARTA:self.intent["changes"][x]=self.intent["changes"][one]
        self.assertEqual(s.check_intent(self.intent),self.intent)

class LiveSuccessorTests(unittest.TestCase):
    def test_scoped_live_home_controls_allow_hydration_not_changed_href_or_asides(self):
        for path in s.HOMES:
            target,pairs=s.home_ux_pairs(path)
            raw=target+b"\n"+b"\n".join(old for old,_ in pairs)+b"<main>ORIGINAL</main>"
            projected=s.home_ux_variant(path,raw)
            live=projected.replace(b"ORIGINAL",b"live Godot/Slalom")+b"<!-- independent metadata -->"
            s.verify_live_home_successor(projected,live,path)
            for tamper in (live.replace(pairs[3][1],b"<a href='/wrong'>bad</a>"),
                           live+b'<aside id="historical-interpellation-380"></aside>',
                           live.replace(s.CSS_NEW,s.CSS_OLD)):
                with self.assertRaisesRegex(ValueError,"live homepage successor controls differ"):
                    s.verify_live_home_successor(projected,tamper,path)
    def test_exact_live_charter_style_may_not_disappear_or_change(self):
        style=b'<style id="ci-charter-journal">\n.document-transcript pre{font-size:1.05rem}\n</style>\n'
        raw=b"<head>"+style+b"</head><article><pre>authored</pre></article>"
        for path in s.CHARTA:
            s.verify_live_charta_successor(raw,raw+b"<!-- dynamic edge HTML -->",path)
            for tamper in (raw.replace(style,b""),raw.replace(b"1.05rem",b"1.01rem"),raw+style):
                with self.assertRaisesRegex(ValueError,"live Charter typography differs"):
                    s.verify_live_charta_successor(raw,tamper,path)


class HomepageGeneratorTests(unittest.TestCase):
    def test_existing_generators_never_restore_home_panels_but_keep_archival_ones(self):
        repo=HERE.parent
        paths=("web/index.html","web/en.html","web/kc/index.html","web/kc/en.html",
               "web/zpravy/04082026-010.html","web/news/04082026-010.html")
        variants=(("scripts/add-original-pdf-links-2026-11-02.mjs","originals-november-2026"),
                  ("scripts/add-interpelace-380-links.mjs","historical-interpellation-380"))
        if not all((repo/path).is_file() for path,_ in variants):self.skipTest("local module-only checkout")
        for script,id in variants:
            with self.subTest(id=id),tempfile.TemporaryDirectory() as d:
                fixture=Path(d)
                def write(path,data):
                    f=fixture/path;f.parent.mkdir(parents=True,exist_ok=True);f.write_text(data)
                stale='<aside id="'+id+'">stale</aside>'
                for path in paths:write(path,"<main><nav>KEEP Godot / Slalom</nav>"+stale+"</main>")
                data=json.dumps({"documents":[{"id":"doc-test","issue_date":"2026-01-01","reference":"fixture",
                                               "public":{"pdf":"documents/synthetic-test.pdf"}}]})
                for source in ("project-memory/documents-2026-supplement-2026-11-02-late-october.json",
                               "project-memory/documents-2026-supplement-2026-10-30-kasace-msp.json"):write(source,data)
                def run():return subprocess.run(["node",str((repo/script).resolve())],cwd=fixture,capture_output=True,check=True)
                run()
                out=[(fixture/path).read_bytes() for path in paths]
                for i,b in enumerate(out):
                    self.assertEqual((b'id="'+id.encode()+b'"') in b,i>=2)
                    self.assertIn(b"KEEP Godot / Slalom",b)
                run()
                self.assertEqual([(fixture/path).read_bytes() for path in paths],out)
                write(paths[0],"<main>"+stale+stale+"</main>")
                with self.assertRaises(subprocess.CalledProcessError) as e:run()
                self.assertIn(b"Legacy homepage panel remains",e.exception.stderr)


if __name__=="__main__":unittest.main()
