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
    def test_home_date_note_only_exact_old_or_new_localized_pair(self):
        revised={
            "index.html":'<p class="latest-records-date-note"><strong>Datum listiny:</strong> datum dokumentu. Ověřené datum zveřejnění uvádíme pouze tam, kde je doloženo.</p>',
            "en.html":'<p class="latest-records-date-note"><strong>Document date:</strong> date of the document. We show a verified publication date only where it is documented.</p>',
        }
        for path in s.HOMES:
            target,pairs=s.home_ux_pairs(path)
            raw=target+b"\n"+b"\n".join(old for old,_ in pairs)
            old=s.home_ux_variant(path,raw)
            prior=pairs[0][1].removesuffix(pairs[0][0]);next_note=revised[path].encode()
            fresh=old.replace(prior,next_note,1)
            s.verify_live_home_successor(old,old,path)
            s.verify_live_home_successor(fresh,fresh+b"hydrated",path)
            for original,live in ((old,fresh),(fresh,old),(fresh,fresh+prior),
                                  (fresh,fresh+next_note),(fresh,fresh.replace(next_note,b"")),
                                  (fresh.replace(next_note,b"unknown"),fresh.replace(next_note,b"unknown"))):
                with self.assertRaisesRegex(ValueError,"publication date note differs"):
                    s.verify_live_home_successor(original,live,path)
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



class ReusableV2Tests(unittest.TestCase):
    def row(self,before_source,before_payload,after_source,after_payload,splices):
        return {key+"_sha256":s.digest(value) for key,value in (
            ("prior_source",before_source),("prior_payload",before_payload),
            ("next_source",after_source),("next_payload",after_payload))}|{"splices":splices}
    def intent(self,changes):
        return {"schema":s.V2_SCHEMA,"base_sha":"a"*40,"prior_receipt_run":345,
                "prior_receipt_sha256":s.digest(b"receipt"),"prior_worker_version":"657d7d32-6a0d-40ec-8bfc-9180aa113797",
                "prior_release_sha":"b"*40,"changes":changes,"explorer_test_change":None}
    def test_exact_v2_complete_inventory_and_repeated_successors(self):
        self.assertEqual(s.V2_PATHS,set(p.PATHS))
        old=b"<head></head><body>original</body>"
        frozen=old.replace(b"original",b"retained live material")
        for add in ("<style>one</style>","<style>two</style>"):
            replace={"old":"</head>","new":add+"</head>"}
            source=old.replace(b"</head>",replace["new"].encode())
            payload=frozen.replace(b"</head>",replace["new"].encode())
            row=self.row(old,frozen,source,payload,[replace]);intent=self.intent({"index.html":row})
            self.assertEqual(s.check_intent(intent),intent)
            self.assertEqual(s.v2_projection("index.html",row,old,frozen,source),payload)
            old,frozen=source,payload
        for bad in ("documents/secret.pdf","data/documents-2026.json","explorer/../../evil","unknown.js"):
            with self.assertRaisesRegex(ValueError,"change set"):s.check_intent(self.intent({bad:row}))
        with self.assertRaisesRegex(ValueError,"change set"):s.check_intent(self.intent({}))
    def test_anchor_mismatch_ambiguous_or_different_pin_never_admitted(self):
        a,b=b"head|anchor|source",b"head|anchor|payload"
        src,pin=a.replace(b"anchor",b"new"),b.replace(b"anchor",b"new")
        row=self.row(a,b,src,pin,[{"old":"anchor","new":"new"}])
        self.assertEqual(s.v2_projection("index.html",row,a,b,src),pin)
        for aa,bb,ss,pp,edits in (
            (a,b,src,pin,[]),
            (a,b,src,pin,[{"old":"missing","new":"new"}]),
            (a+a,b,src,pin,[{"old":"anchor","new":"new"}]),
            (a,b,src+b"rogue",pin,[{"old":"anchor","new":"new"}]),
            (a,b,src,pin+b"rogue",[{"old":"anchor","new":"new"}])):
            with self.assertRaises(ValueError):
                s.v2_projection("index.html",self.row(aa,bb,ss,pp,edits),aa,bb,ss)
        with self.assertRaises(ValueError):s.check_intent(self.intent({"explorer/app.mjs":row}))
        old=b"<article>authored</article>"
        new=old.replace(b"authored",b"altered")
        with self.assertRaisesRegex(ValueError,"authored text"):
            s.v2_projection("news/15122026-014.html",self.row(old,old,new,new,[]),old,old,new)
    def test_charter_support_exact_once_only(self):
        for path in s.CHARTA:
            old=b'<head></head><article><header class="article-header">title</header><pre>authored</pre></article>'
            anchor=b'<header class="article-header">'
            support=s.charter_support(path)
            new=old.replace(anchor,anchor+support)
            row=self.row(old,old,new,new,[])
            self.assertEqual(s.v2_projection(path,row,old,old,new),new)
            for bad in (new.replace(b'authored',b'changed'),new.replace(support,support+support),
                        new.replace(b' href="/',b' href="/evil/'),
                        old.replace(b'<pre>',support+b'<pre>')):
                with self.assertRaisesRegex(ValueError,"authored text"):
                    s.v2_projection(path,self.row(old,old,bad,bad,[]),old,old,bad)
    def test_charter_live_controls(self):
        for path in s.CHARTA:
            raw=(b'<style id="ci-charter-journal">\nbody{}\n</style>\n'
                +b'<header class="article-header">'+s.charter_support(path)
                +b'<script id="ci-charter-reading-enhancement">x</script>')
            s.verify_live_charta_successor(raw,raw,path)
            for bad in (raw.replace(b'>x</script>',b'>y</script>'),raw.replace(b'class="ci-charter-support"',b'class="wrong"'),raw+raw):
                with self.assertRaises(ValueError):s.verify_live_charta_successor(raw,bad,path)

    def test_v2_projection_seals_all_prior_and_preserves_four_unchanged_files(self):
        old={x:("old "+x).encode() for x in p.PATHS}
        nxt={**old,"explorer/app.mjs":b"new app"}
        receipt={"status":"live_readback_verified","target_sha":"b"*40,
                 "runtime_version":"657d7d32-6a0d-40ec-8bfc-9180aa113797",
                 "editorial_overlay":{"payload_source_sha":"a"*40,"files":{
                     x:{"size":len(data),"sha256":s.digest(data),"git_blob":"d"*40} for x,data in old.items()}}}
        changed="explorer/app.mjs"
        row=self.row(old[changed],old[changed],nxt[changed],nxt[changed],[])
        intent=self.intent({changed:row})
        def verify(prior=old,pinned=nxt,raw=b"receipt"):
            return s.projection(p.PATHS,intent,receipt,raw,prior.__getitem__,pinned.__getitem__,
                                nxt.__getitem__,lambda path,*_:old[path.removeprefix(s.PIN)],old.__getitem__)
        self.assertEqual(verify(),nxt)
        for prior,pinned,raw in ((old,nxt,b"foreign receipt"),({**old,"index.html":b"tamper"},nxt,b"receipt"),
                                 (old,{**nxt,"index.html":b"tamper"},b"receipt")):
            with self.assertRaises(ValueError):verify(prior,pinned,raw)
    def test_actual_live_search_gateway_both_markers_are_exact(self):
        raw=b'<head><style id="ci-global-search-style">a{color:red}</style></head><nav></nav><form id="search" class="ci-global-search" action="/explorer/"></form>'
        for path in s.V2_DYNAMIC:
            s.verify_live_search(raw,raw+b"hydrated content",path)
            for x in (raw.replace(b"/explorer/",b"/evil/"),raw.replace(b"red",b"blue"),raw+raw,
                      raw.replace(b'id="ci-global-search-style"',b'id="other"')):
                with self.assertRaisesRegex(ValueError,"live search gateway differs"):s.verify_live_search(raw,x,path)

    def test_v2_trusted_parent_router_exact_commit_deltas_only(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            def git(*args):return subprocess.check_output(["git","-C",d,*args],stderr=subprocess.DEVNULL)
            def wr(rel,data):
                f=root/rel;f.parent.mkdir(parents=True,exist_ok=True);f.write_bytes(data)
            def commit():
                git("add","-A");git("commit","-m","fixture");return git("rev-parse","HEAD").decode().strip()
            git("init");git("config","user.name","Synthetic");git("config","user.email","synthetic@example.test")
            path="index.html"
            a,b=b"<head></head>source",b"<head></head>retained"
            aa,bb=a.replace(b"</head>",b"search</head>"),b.replace(b"</head>",b"search</head>")
            wr("web/"+path,a);wr(s.PIN+path,b);base=commit()
            row=self.row(a,b,aa,bb,[{"old":"</head>","new":"search</head>"}])
            intent=self.intent({path:row});intent["base_sha"]=base
            wr("web/"+path,aa);wr(s.PIN+path,bb);wr(s.INTENT,json.dumps(intent).encode());head=commit()
            self.assertTrue(s.approved_push(root,base,head))
            def amend():
                git("add","-A");git("commit","--amend","--no-edit");return git("rev-parse","HEAD").decode().strip()
            # Even exact intentional digest tamper cannot replace independent projection.
            wrong=bb+b"foreign";wr(s.PIN+path,wrong)
            intent["changes"][path]["next_payload_sha256"]=s.digest(wrong)
            wr(s.INTENT,json.dumps(intent).encode());self.assertFalse(s.approved_push(root,base,amend()))
            wr(s.PIN+path,bb);row["next_payload_sha256"]=s.digest(bb);intent["changes"][path]=row;wr(s.INTENT,json.dumps(intent).encode())
            wr("web/documents/2026-01-01/secret.pdf",b"never accepted")
            self.assertFalse(s.approved_push(root,base,amend()))
            (root/"web/documents/2026-01-01/secret.pdf").unlink()
            # Restore correct row digest (row dictionary previously mutated through intent).
            row["next_payload_sha256"]=s.digest(bb);wr(s.INTENT,json.dumps(intent).encode())
            self.assertTrue(s.approved_push(root,base,amend()))

if __name__=="__main__":unittest.main()

# Exact 76->77 catalogue correction for the approved DIA filing; no PDF or
# other retained asset may enter this route. The historical enrollment remains.
class DiaCatalogTests(unittest.TestCase):
    def test_exact_dia_catalog_source_and_tamper(self):
        from unittest.mock import patch
        source=HERE.parent/'web/data/institutions.json'
        raw=source.read_bytes();data=json.loads(raw)
        if data['institutions'][-1]['id']=='CZ-DIA':
            data['institutions'].pop();data['updated_on']='2026-10-06'
        old=(json.dumps(data,ensure_ascii=False,indent=2)+'\n').encode()
        self.assertEqual(s.digest(old),s.CATALOG_SHA)
        data['institutions'].append({'id':'CZ-DIA','country':'CZ','type':'public_institution','name':'Digitální a informační agentura','short_name':'DIA','name_en':'Digital and Information Agency'});data['updated_on']='2026-12-25'
        new=(json.dumps(data,ensure_ascii=False,indent=2)+'\n').encode()
        self.assertEqual(s.digest(new),s.CATALOG_DIA_SHA)
        self.assertEqual(s.exact_catalog(old),old);self.assertEqual(s.exact_catalog(new),new)
        for invalid in (old+b' ',new+b' ',new.replace(b'CZ-DIA',b'CZ-XYZ')):
            with self.assertRaises(ValueError):s.exact_catalog(invalid)
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            git=lambda *args:subprocess.check_output(['git','-C',str(root),*args],stderr=subprocess.DEVNULL)
            git('init');git('config','user.name','Synthetic');git('config','user.email','synthetic@example.test')
            def write(path,body):
                f=root/path;f.parent.mkdir(parents=True,exist_ok=True);f.write_bytes(body)
            def commit():
                git('add','-A');git('commit','-m','fixture');return git('rev-parse','HEAD').decode().strip()
            for prefix in ('web/',s.PIN):
                write(prefix+s.CATALOG_PATH,old);write(prefix+s.COVER_PATH,b'cover fixture')
            base=commit(); intent={'schema':s.CATALOG_DIA_SCHEMA,'base_sha':base,'prior_receipt_run':s.CATALOG_DIA_PRIOR_RUN}
            write(s.INTENT,json.dumps(intent).encode());write('web/'+s.CATALOG_PATH,new);write(s.PIN+s.CATALOG_PATH,new);after=commit()
            with patch.object(s,'exact_cover',lambda raw:raw):
                self.assertEqual(s.verify_source_delta(root,base,after),intent)
                with self.assertRaises(ValueError):s.verify_catalog_source(root,base,after,{**intent,'prior_receipt_run':s.CATALOG_DIA_PRIOR_RUN+1})
                with self.assertRaises(ValueError):s.verify_catalog_source(root,base,after,{**intent,'schema':s.CATALOG_SCHEMA})
                git('reset','--hard',base);write(s.INTENT,json.dumps(intent).encode());write('web/'+s.CATALOG_PATH,new);write(s.PIN+s.CATALOG_PATH,new+b' ');bad=commit()
                with self.assertRaises(ValueError):s.verify_source_delta(root,base,bad)
                git('reset','--hard',base);write(s.INTENT,json.dumps(intent).encode());write('web/'+s.CATALOG_PATH,new);write(s.PIN+s.CATALOG_PATH,new);write('web/documents/forbidden.pdf',b'forbidden');bad=commit()
                with self.assertRaises(ValueError):s.verify_source_delta(root,base,bad)
    def test_exact_transition_does_not_change_any_other_path(self):
        import copy
        previous={path:{'sha256':p.digest(path.encode()),'size':len(path)} for path in p.SITE_SEARCH_PATHS}
        previous[p.CATALOG_PATH]={'sha256':p.CATALOG_SHA256,'size':13899}
        manifest=copy.deepcopy(previous);manifest[p.CATALOG_PATH]={'sha256':p.CATALOG_DIA_SHA256,'size':14123}
        intent={'schema':s.CATALOG_DIA_SCHEMA,'base_sha':'a'*40,'prior_receipt_run':s.CATALOG_DIA_PRIOR_RUN}
        p.verify_dia_catalog_transition(previous,manifest,intent=intent,prior_run=s.CATALOG_DIA_PRIOR_RUN)
        for wrong_intent,wrong_run in (({**intent,'schema':s.CATALOG_SCHEMA},s.CATALOG_DIA_PRIOR_RUN),(intent,s.CATALOG_DIA_PRIOR_RUN+1),({**intent,'extra':'no'},s.CATALOG_DIA_PRIOR_RUN)):
            with self.assertRaises(ValueError):p.verify_dia_catalog_transition(previous,manifest,intent=wrong_intent,prior_run=wrong_run)
        for change in ({'index.html':{'sha256':'f'*64,'size':1}},{p.CATALOG_PATH:{'sha256':'f'*64,'size':14123}},{p.CATALOG_PATH:{'sha256':p.CATALOG_DIA_SHA256,'size':14122}}):
            with self.assertRaises(ValueError):p.verify_dia_catalog_transition(previous,{**manifest,**change},intent=intent,prior_run=s.CATALOG_DIA_PRIOR_RUN)
    def test_prepare_exact_catalog_preserves_all_19_other_assets(self):
        import ast,copy
        raw=(HERE.parent/'web/data/institutions.json').read_bytes(); data=json.loads(raw)
        if data['institutions'][-1]['id']=='CZ-DIA':
            data['institutions'].pop();data['updated_on']='2026-10-06'
        old=(json.dumps(data,ensure_ascii=False,indent=2)+'\n').encode()
        data['institutions'].append({'id':'CZ-DIA','country':'CZ','type':'public_institution','name':'Digitální a informační agentura','short_name':'DIA','name_en':'Digital and Information Agency'});data['updated_on']='2026-12-25'
        new=(json.dumps(data,ensure_ascii=False,indent=2)+'\n').encode()
        # Execute the actual pure preparation function, without importing
        # Cloudflare/provider operations or granting any credentials.
        tree=ast.parse((HERE/'prepare-retained-editorial-audit.py').read_text());func=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='make_catalog_successor');ns={'payload':p};exec(compile(ast.Module(body=[func],type_ignores=[]),'prepare-retained-editorial-audit.py','exec'),ns);make=ns['make_catalog_successor']
        before={k:k.encode() for k in p.SITE_SEARCH_PATHS};before[p.CATALOG_PATH]=old;after={**before,p.CATALOG_PATH:new}
        hashes={k:{'sha256':p.digest(v),'size':len(v),'git_blob':'0'*40} for k,v in before.items()};receipt={'editorial_overlay':{'files':hashes,'payload_source_sha':'a'*40}}
        def run(*,prior=before,pin=after,source=after,proof=receipt,live=old):
            return make(proof,lambda k:prior[k],lambda:live,lambda k:source[k],lambda k:pin[k],lambda path,commit,blob:before[path.removeprefix(p.GIT_PREFIX)],extension=p.CATALOG_PATH,replacement=True)
        self.assertEqual(run(),after)
        for options in ({'live':new},{'pin':{**after,'index.html':b'altered'}},{'prior':{**before,'index.html':b'altered'}},{'source':{**after,p.CATALOG_PATH:new+b' '}},{'pin':{**after,p.CATALOG_PATH:old}},{'proof':{'editorial_overlay':{'files':{k:v for k,v in hashes.items() if k!='index.html'},'payload_source_sha':'a'*40}}}):
            with self.assertRaises((ValueError,KeyError)):run(**options)
