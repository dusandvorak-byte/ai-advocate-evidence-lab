"""Synthetic tests: exact append scope, not private-intake or release authority."""
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
import subprocess
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"scripts"))
import routine_publication as r

class RoutineTests(unittest.TestCase):
    def setUp(self):
        self.s="project-memory/documents-2026-supplement-2026-12-15.json"
        self.p="web/documents/2026-12-15/approved-copy.pdf"
        self.delta=[("A",self.s),("A",self.p),("M",r.MANIFEST),("M",r.TRANSLATIONS)]
    def test_p2_426_exact_restore_keeps_review_history_and_old_tree(self):
        base,src,stop,merged=r.R498_P2_426_BASE,r.R498_P2_426_REVIEW_SOURCE,r.R498_P2_426_STOP_BRANCH,r.R498_P2_426_STOP_MERGE
        reviewed,head="e"*40,"f"*40
        ui,guard=r.R498_P2_426_UI_DELTA,r.R498_P2_426_STOP_DELTA
        audit=[("M",r.R498_P2_426_ROUTINE),("M",r.R498_P2_426_TEST)]
        recovery=list(ui)+audit;net=list(guard)+audit
        self.assertEqual(len(ui),17);self.assertEqual(len(guard),3)
        parents={src:[base],stop:[src],merged:[src,stop],reviewed:[merged],head:[merged,reviewed]}
        diffs={(base,src):list(ui),(src,stop):list(guard),(src,merged):list(guard),(stop,merged):[],
               (merged,reviewed):recovery,(merged,head):recovery,(reviewed,head):[],(base,head):net}
        endpoint={base:{p:v[0] for (_,p),v in (ui|guard).items()}}
        endpoint[base].update({r.R498_P2_426_ROUTINE:r.R498_P2_426_OLD_ROUTINE,
                               r.R498_P2_426_TEST:r.R498_P2_426_OLD_TEST})
        endpoint[src]=endpoint[base]|{p:v[1] for (_,p),v in ui.items()}
        endpoint[stop]=endpoint[src]|{p:v[1] for (_,p),v in guard.items()}
        endpoint[merged]=endpoint[stop].copy()
        endpoint[reviewed]=endpoint[merged]|{p:v[0] for (_,p),v in ui.items()}
        endpoint[reviewed].update({r.R498_P2_426_ROUTINE:"1"*40,r.R498_P2_426_TEST:r.R498_P2_426_NEW_TEST})
        endpoint[head]=endpoint[reviewed].copy()
        zero=b'R498_P2_426_ROUTINE_NORMALIZED_SHA256 = "'+b'0'*64+b'"\n'
        norm_digest=hashlib.sha256(zero).hexdigest();candidate=zero.replace(b'0'*64,norm_digest.encode())
        old_intent={"production_authority":False,"schema":"retained-editorial-r498-p2-ui-v1",
                    "r498_target_canonical_sha256":"abcd603180b639ca01a66005e09d937fd9c57342ffaa30c59bf205954357e7c6"}
        def verify(rows=net,prior=base,target=head,rid=r.R498_P2_426_BASE_RUN,
                   artifacts=r.R498_P2_426_BASE_ARTIFACTS,bad_mode=None,bad_blob=None,bad_parent=None,
                   bad_delta=None,payload=candidate,intent=old_intent):
            def fake_git(*args):
                if args[:4]==("rev-list","--parents","-n","1"):
                    rev=args[-1];p=list(parents[rev]);p[0]="0"*40 if rev==bad_parent else p[0]
                    return (" ".join([rev,*p])+"\n").encode()
                if args[0]=="diff":
                    pair=args[-2:];d=list(diffs[pair])
                    if pair==bad_delta:d.append(("A","web/unreviewed.pdf"))
                    return b"\0".join(v.encode() for row in d for v in row)+b"\0" if d else b""
                if args[0]=="ls-tree":
                    rev,path=args[1],args[-1];blob=endpoint[rev].get(path)
                    if (rev,path)==bad_blob:blob="0"*40
                    mode="120000" if (rev,path)==bad_mode else "100644"
                    return f"{mode} blob {blob}\t{path}\n".encode() if blob else b""
                if args[0]=="show":
                    rev,path=args[-1].split(":",1)
                    if (rev,path)==(src,".release/cannainsider-web-successor.json"):
                        return json.dumps(intent).encode()
                    self.assertIn(rev,(reviewed,head));self.assertEqual(path,r.R498_P2_426_ROUTINE)
                    return payload
                raise AssertionError(args)
            with patch.object(r,"git",side_effect=fake_git),patch.object(r,"R498_P2_426_ROUTINE_NORMALIZED_SHA256",norm_digest):
                return r.reviewed_r498_p2_426_restore_paths(prior,target,rows,rid,artifacts)
        verified=verify()
        self.assertEqual(verified,r.R498_P2_426_SCOPE)
        plan=r.route_delta(net,verified_publisher_paths=verified)
        self.assertEqual(plan,("new",(set(),set(),{p for _,p in net})))
        self.assertEqual(r.projection_assets(plan[1][2]),())
        # No P2 source asset can enter ordinary project_templates. Existing
        # P1 and ordinary append admission remain identical.
        self.assertFalse(any(p.startswith(("web/",".release/")) for p in plan[1][2]))
        self.assertEqual(verify(prior="d"*40),frozenset())
        self.assertEqual(r.route_delta(self.delta),r.route_delta(self.delta,verified_publisher_paths=verified))
        for kw in ({"target":merged,"rows":list(ui)+list(guard)},{"rid":1},{"artifacts":{}},
                   {"payload":candidate+b"x"},{"intent":{**old_intent,"production_authority":True}},
                   {"rows":net+list(ui)},{"rows":net+[("A","web/unreviewed.pdf")]},
                   {"rows":net+[("M",r.PUBLISHER_AUTH)]},{"rows":net+[("M","project-memory/documents-2026.json")]},
                   {"bad_parent":src},{"bad_parent":stop},{"bad_parent":merged},{"bad_parent":reviewed},{"bad_parent":head},
                   {"bad_delta":(base,src)},{"bad_delta":(src,stop)},{"bad_delta":(stop,merged)},
                   {"bad_delta":(merged,reviewed)},{"bad_delta":(merged,head)},{"bad_delta":(reviewed,head)}):
            with self.subTest(kw=kw),self.assertRaises(ValueError):verify(**kw)
        for _,path in ui:
            for rev in (base,src,merged,reviewed,head):
                with self.subTest(rev=rev,path=path),self.assertRaises(ValueError):verify(bad_blob=(rev,path))
                with self.subTest(rev=rev,path=path),self.assertRaises(ValueError):verify(bad_mode=(rev,path))
        for _,path in guard:
            with self.assertRaises(ValueError):verify(bad_blob=(head,path))
            with self.assertRaises(ValueError):verify(bad_blob=(stop,path))
        # Also allow the exact reviewed direct-child restoration; no side-parent.
        parents[head]=[merged]
        self.assertEqual(verify(),verified)

    def test_exact_p2_420_review_only_code_ledger_successor(self):
        base,branch,merge,ledger=r.R498_P2_420_BASE,r.R498_P2_608_BRANCH,r.R498_P2_608_MERGE,r.R498_P2_LEDGER_CHILD
        repair,head="e"*40,"f"*40
        audit=[("M",r.R498_P2_ROUTINE),("M",r.R498_P2_TEST)]
        pins=r.R498_P2_CODE_DELTA|r.R498_P2_LEDGER_DELTA;rows=list(pins)+audit;self.assertEqual(len(rows),7)
        phases=[(base,branch,r.R498_P2_CODE_DELTA),(base,merge,r.R498_P2_CODE_DELTA),(merge,ledger,r.R498_P2_LEDGER_DELTA)]
        parents={branch:[base],merge:[base,branch],ledger:[merge],repair:[ledger],head:[ledger,repair]}
        diffs={(before,after):list(p) for before,after,p in phases};diffs.update({(branch,merge):[],(ledger,repair):audit,(repair,head):[],(base,head):rows})
        endpoint={base:{p:v[0] for (_,p),v in pins.items()}}
        for before,after,p in phases:endpoint[after]=endpoint[before]|{path:v[1] for (_,path),v in p.items()}
        for rev in (base,branch,merge,ledger):endpoint[rev].update({r.R498_P2_ROUTINE:r.R498_P2_OLD_ROUTINE,r.R498_P2_TEST:r.R498_P2_OLD_TEST})
        endpoint[repair]=endpoint[ledger]|{r.R498_P2_ROUTINE:"1"*40,r.R498_P2_TEST:r.R498_P2_NEW_TEST};endpoint[head]=endpoint[repair].copy()
        zero=b'R498_P2_ROUTINE_NORMALIZED_SHA256 = "'+b'0'*64+b'"\n';norm=hashlib.sha256(zero).hexdigest();candidate=zero.replace(b'0'*64,norm.encode())
        review={"schema":"cannainsider_r498_relation_review_v1","authority":"NONE_REVIEW_ONLY","stage":"P2_DOCUMENTARY_CITATION_REVIEW_ONLY","prior_run":51769016622,"document_count":498,"typed_annotations":0,"changed_rows":154,"retained_changed_rows":44,"endpoints":[{}]*229,"edges":[{}]*438}
        def raw_ledger(data):return json.dumps(data).encode().ljust(332114,b" ")
        raw=raw_ledger(review);raw_sha=hashlib.sha256(raw).hexdigest()
        def verify(delta=rows,artifact=r.R498_P2_420_ARTIFACTS,rid=r.R498_P2_420_RUN,bad_blob=None,bad_mode=None,bad_parent=None,bad_delta=None,body=raw,body_sha=raw_sha,payload=candidate):
            def fake_git(*args):
                if args[:4]==("rev-list","--parents","-n","1"):
                    rev=args[-1];ps=list(parents[rev]);ps[0]="0"*40 if rev==bad_parent else ps[0];return (" ".join([rev,*ps])+"\n").encode()
                if args[0]=="diff":
                    pair=args[-2:];d=list(diffs[pair]);d+=([("A","web/unreviewed.pdf")] if pair==bad_delta else []);return b"\0".join(v.encode() for row in d for v in row)+b"\0" if d else b""
                if args[0]=="ls-tree":
                    rev,path=args[1],args[-1];blob=endpoint[rev].get(path);blob="0"*40 if (rev,path)==bad_blob else blob
                    if blob is None:return b""
                    mode="100755" if (rev,path)==bad_mode else "100644";return f"{mode} blob {blob}\t{path}\n".encode()
                if args[0]=="show":
                    rev,path=args[-1].split(":",1)
                    if path==r.R498_P2_ROUTINE:return payload
                    self.assertEqual((rev,path),(ledger,r.R498_P2_LEDGER));return body
                raise AssertionError(args)
            with patch.object(r,"git",side_effect=fake_git),patch.object(r,"R498_P2_ROUTINE_NORMALIZED_SHA256",norm),patch.object(r,"R498_P2_LEDGER_SHA",body_sha):
                return r.reviewed_r498_p2_420_paths(base,head,delta,rid,artifact)
        scope=verify();self.assertEqual(scope,r.R498_P2_ROUTE_SCOPE)
        plan=r.route_delta(rows,verified_publisher_paths=scope);self.assertEqual(plan,("new",(set(),set(),{p for _,p in rows})))
        self.assertEqual(r.projection_assets(plan[1][2]),())
        for kw in ({"artifact":{}},{"rid":1},{"bad_parent":branch},{"bad_parent":merge},{"bad_parent":ledger},{"bad_parent":repair},{"bad_parent":head},{"bad_delta":(base,branch)},{"bad_delta":(base,merge)},{"bad_delta":(branch,merge)},{"bad_delta":(merge,ledger)},{"bad_delta":(ledger,repair)},{"bad_delta":(repair,head)},{"payload":candidate+b"x"},{"body":raw+b"x"},{"delta":rows+[("A","web/new.pdf")]},{"delta":rows+[("M",r.PUBLISHER_AUTH)]},{"delta":rows+[("M","scripts/publication_redaction.py")]}):
            with self.subTest(kw=kw),self.assertRaises(ValueError):verify(**kw)
        for item in rows:
            with self.assertRaises(ValueError):verify(delta=[x for x in rows if x!=item])
        for (_,path),(before,after) in pins.items():
            for rev,blob in ((base,before),(head,after)):
                if blob:
                    with self.assertRaises(ValueError):verify(bad_blob=(rev,path))
                    with self.assertRaises(ValueError):verify(bad_mode=(rev,path))
        for field,bad in (("authority","AUTHORIZED"),("stage","PROCESS"),("typed_annotations",1),("changed_rows",155),("edges",[])):
            body=raw_ledger(review|{field:bad})
            with self.assertRaises(ValueError):verify(body=body,body_sha=hashlib.sha256(body).hexdigest())
        parents[head]=[ledger];diffs[(ledger,head)]=audit
        self.assertEqual(verify(),scope)
        # Even with a hypothetical explicitly reviewed blob, protected paths
        # are rejected before looking at any Git ancestry or content.
        for path in ("web/explorer/app.mjs","project-memory/documents-2026.json",r.PUBLISHER_AUTH,r.PUBLISHER_CAPSULE,"scripts/publication_redaction.py","ops/privacy-policy.json","elsewhere/file.pdf"):
            with self.assertRaises(ValueError):r.exact_readonly_review_transition(base,head,{("A",path):(None,"1"*40)},{path})

    def test_exact_r498_553_ordinary_lineage_and_projection(self):
        base,source,auth=r.R498_553_BASE,r.R498_553_SOURCE,r.R498_553_AUTH
        branch,head="e"*40,"f"*40
        audit=[("M",r.R498_553_ROUTINE),("M",r.R498_553_TEST)]
        rows=list(r.R498_553_FULL_DELTA)+audit
        self.assertEqual(len(rows),15)
        phases=[(base,source,r.R498_553_SOURCE_DELTA),(source,auth,r.R498_553_AUTH_DELTA)]
        parents={source:[base],auth:[source],branch:[auth],head:[auth,branch]}
        diffs={(before,after):list(pins) for before,after,pins in phases}
        diffs.update({(auth,branch):audit,(branch,head):[],(base,head):rows})
        endpoint={base:{p:v[0] for (_,p),v in r.R498_553_FULL_DELTA.items()}}
        for before,after,pins in phases:endpoint[after]=endpoint[before]|{p:v[1] for (_,p),v in pins.items()}
        for rev in (base,source,auth):endpoint[rev].update({r.R498_553_ROUTINE:r.R498_553_OLD_ROUTINE,r.R498_553_TEST:r.R498_553_OLD_TEST})
        endpoint[branch]=endpoint[auth]|{r.R498_553_ROUTINE:"1"*40,r.R498_553_TEST:r.R498_553_NEW_TEST};endpoint[head]=endpoint[branch].copy()
        zero=b'R498_553_ROUTINE_NORMALIZED_SHA256 = "'+b'0'*64+b'"\n';norm=hashlib.sha256(zero).hexdigest();candidate=zero.replace(b'0'*64,norm.encode())
        assets={p:(p+" exact source").encode() for p in r.R498_553_ASSET_SHA};pins={p:hashlib.sha256(b).hexdigest() for p,b in assets.items()}
        overlay={"editorial_overlay":{"files":{p:{"sha256":pins[p],"size":len(b)} for p,b in assets.items()}}}
        def verify(delta=rows,artifact=r.R498_553_BASE_ARTIFACTS,rid=r.R498_553_BASE_RUN,bad_blob=None,bad_mode=None,bad_parent=None,bad_delta=None,bad_raw=None,payload=candidate,final=overlay):
            def fake_git(*args):
                if args[:4]==("rev-list","--parents","-n","1"):
                    rev=args[-1];ps=list(parents[rev]);ps[0]="0"*40 if rev==bad_parent else ps[0];return (" ".join([rev,*ps])+"\n").encode()
                if args[0]=="diff":
                    pair=args[-2:];d=list(diffs[pair]);d+=([("A","web/unreviewed.pdf")] if pair==bad_delta else []);return b"\0".join(v.encode() for row in d for v in row)+b"\0" if d else b""
                if args[0]=="ls-tree":
                    rev,path=args[1],args[-1];blob=endpoint[rev].get(path);blob="0"*40 if (rev,path)==bad_blob else blob
                    if blob is None:return b""
                    mode="100755" if (rev,path)==bad_mode else "100644";return f"{mode} blob {blob}\t{path}\n".encode()
                if args[0]=="show":
                    rev,path=args[-1].split(":",1)
                    if path==r.R498_553_ROUTINE:return payload
                    if path in (r.PUBLISHER_AUTH,r.PUBLISHER_CAPSULE):return path.encode()
                    if path.startswith("web/"):return assets[path[4:]]+(b"x" if path==bad_raw else b"")
                    pre=".release/cannainsider-web-source/";self.assertTrue(path.startswith(pre));return assets[path[len(pre):]]+(b"x" if path==bad_raw else b"")
                raise AssertionError(args)
            with patch.object(r,"git",side_effect=fake_git),patch.object(r,"import_at",return_value=object()),patch.object(r,"verify_r498_553_receipt",return_value=final),patch.object(r,"R498_553_ROUTINE_NORMALIZED_SHA256",norm),patch.object(r,"R498_553_ASSET_SHA",pins):
                return r.reviewed_r498_553_paths(base,head,delta,rid,artifact)
        scope=verify();self.assertEqual(scope,{p for _,p in r.R498_553_FULL_DELTA})
        self.assertEqual(r.route_delta(rows,verified_publisher_paths=scope),("new",(set(),set(),{p for _,p in rows})))
        for kw in ({"artifact":{}},{"rid":1},{"bad_parent":source},{"bad_parent":auth},{"bad_parent":head},{"bad_parent":branch},{"bad_delta":(base,source)},{"bad_delta":(source,auth)},{"bad_delta":(auth,branch)},{"bad_delta":(branch,head)},{"payload":candidate+b"x"},{"delta":rows+[("A","web/new.pdf")]},{"delta":rows+[("M","scripts/publication_redaction.py")]}):
            with self.subTest(kw=kw),self.assertRaises(ValueError):verify(**kw)
        for item in rows:
            with self.assertRaises(ValueError):verify(delta=[x for x in rows if x!=item])
        for _,path in r.R498_553_FULL_DELTA:
            for rev in (base,head):
                with self.assertRaises(ValueError):verify(bad_blob=(rev,path))
                with self.assertRaises(ValueError):verify(bad_mode=(rev,path))
        for path in assets:
            with self.assertRaises(ValueError):verify(bad_raw="web/"+path)
            with self.assertRaises(ValueError):verify(bad_raw=".release/cannainsider-web-source/"+path)
        parents[head]=[auth];diffs[(auth,head)]=audit
        self.assertEqual(verify(),scope)
        with patch.object(r,"R498_553_ASSET_SHA",pins),tempfile.TemporaryDirectory() as d:
            root=Path(d)
            for path,b in assets.items():p=root/path;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b)
            projected=r.projection_assets(scope,verified_r498_paths=r.R498_553_WEB_PATHS)
            self.assertEqual(set(projected),set(assets))
            for built in (False,True):r.verify_projection_assets(root,assets,projected,built=built,verified_r498_paths=r.R498_553_WEB_PATHS)
            with self.assertRaises(ValueError):r.projection_assets(scope,verified_r498_paths={"web/explorer/app.mjs"})
            with self.assertRaises(ValueError):r.projection_assets(scope-{"web/explorer/app.mjs"},verified_r498_paths=r.R498_553_WEB_PATHS)
            with self.assertRaises(ValueError):r.verify_projection_assets(root,assets,projected[:-1],verified_r498_paths=r.R498_553_WEB_PATHS)
            (root/"explorer/app.mjs").write_bytes(b"corrupt")
            with self.assertRaises(ValueError):r.verify_projection_assets(root,assets,projected,built=True,verified_r498_paths=r.R498_553_WEB_PATHS)

    def test_r498_p2_combined_code_only_exact_reviewed_successor(self):
        base=r.R498_P2_COMBINED_BASE
        branch,head="e"*40,"f"*40
        audit_paths=[("M",r.R498_P2_COMBINED_ROUTINE),("M",r.R498_P2_COMBINED_TEST)]
        changes=list(r.R498_P2_COMBINED_CODE_DELTA)+audit_paths
        blobs={p:v for (_,p),v in r.R498_P2_COMBINED_CODE_DELTA.items()}
        blobs[r.R498_P2_COMBINED_ROUTINE]=(r.R498_P2_COMBINED_OLD_ROUTINE,"1"*40)
        blobs[r.R498_P2_COMBINED_TEST]=(r.R498_P2_COMBINED_OLD_TEST,r.R498_P2_COMBINED_NEW_TEST)
        normalized=b'R498_P2_COMBINED_ROUTINE_NORMALIZED_SHA256 = "'+b'0'*64+b'"\n'
        norm_digest=hashlib.sha256(normalized).hexdigest()
        candidate=normalized.replace(b'0'*64,norm_digest.encode())
        old_loader=b'for leaf in ("editorial-final-search-contract.py","editorial-r498-ui-contract.py"):'
        new_loader=b'for leaf in ("editorial-final-search-contract.py","editorial-r498-ui-contract.py","editorial-r498-p2-ui-contract.py"):'
        old_test=b' test_editorial_r498_ui_contract)\n';new_test=b' test_editorial_r498_ui_contract test_editorial_r498_p2_ui_contract)\n'
        trusted_before=old_loader+b"\n"+old_test+old_test+b"\n  audit:\n    existing: true\n"
        trusted_after=trusted_before.replace(old_loader,new_loader).replace(old_test,new_test)
        self.assertTrue(r.verify_p2_trusted_workflow_splice(trusted_before,trusted_after))
        arts={"tree":(1,"a"*64),"report":(2,"b"*64)}
        parents={branch:[base],head:[base,branch]}
        diffs={(base,branch):changes,(branch,head):[],(base,head):changes}
        def verify(rows=changes,prior=base,bad_blob=None,bad_mode=None,bad_parent=None,bad_delta=None,
                   payload=candidate,rid=r.R498_P2_COMBINED_BASE_RUN,artifacts=arts,pins=arts,workflow=trusted_after):
            def git(*args):
                if args[:4]==("rev-list","--parents","-n","1"):
                    ref=args[-1];ps=list(parents[ref]);ps[0]="0"*40 if ref==bad_parent else ps[0]
                    return (" ".join([ref,*ps])+"\n").encode()
                if args[0]=="diff":
                    pair=args[-2:];delta=list(diffs[pair])
                    if pair==bad_delta:delta.append(("A","web/unreviewed.pdf"))
                    return b"\0".join(v.encode() for row in delta for v in row)+b"\0" if delta else b""
                if args[0]=="ls-tree":
                    ref,rel=args[1],args[-1];blob=blobs[rel][0 if ref==base else 1]
                    if bad_blob==(ref,rel):blob="9"*40
                    mode="120000" if bad_mode==(ref,rel) else "100644"
                    return f"{mode} blob {blob}\t{rel}\n".encode() if blob else b""
                if args[0]=="show":
                    ref,path=args[-1].split(":",1)
                    if path==r.TRUSTED_WORKFLOW:return trusted_before if ref==base else workflow
                    self.assertIn(args[-1],(branch+":"+r.R498_P2_COMBINED_ROUTINE,head+":"+r.R498_P2_COMBINED_ROUTINE))
                    return payload
                raise AssertionError(args)
            with patch.object(r,"git",side_effect=git),patch.object(r,"R498_P2_COMBINED_BASE_ARTIFACTS",pins), \
                    patch.object(r,"R498_P2_COMBINED_ROUTINE_NORMALIZED_SHA256",norm_digest):
                return r.reviewed_r498_p2_combined_code_paths(prior,head,rows,rid,artifacts)
        verified=verify()
        self.assertEqual(verified,frozenset(p for _,p in r.R498_P2_COMBINED_CODE_DELTA))
        self.assertEqual(len(verified),11)
        route,(sources,pdfs,modified)=r.route_delta(changes,verified_publisher_paths=verified)
        self.assertEqual(route,"new");self.assertFalse(sources or pdfs)
        self.assertEqual(modified,{p for _,p in changes})
        plan=r.route_delta(changes,verified_publisher_paths=verified)
        self.assertEqual(plan,("new",(set(),set(),{p for _,p in changes})))
        self.assertEqual(r.projection_assets(plan[1][2]),())
        self.assertEqual(verify(prior="d"*40),frozenset())
        self.assertEqual(verify(rows=audit_paths),frozenset())
        # No artifact pair, no source/policy/authorization/PDF or unrelated
        # path, partial delta, missing original, mode change, or extra merge.
        for kwargs in ({"rid":1},{"artifacts":{}},{"pins":{}},{"payload":candidate+b"x"},{"payload":candidate+candidate},
                       {"rows":changes+[( "A",r.PUBLISHER_SOURCE+"unreviewed.json")]},
                       {"rows":changes+[("M",r.PUBLISHER_AUTH)]},{"rows":changes+[("A","web/unreviewed.pdf")]},
                       {"rows":changes+[("M","scripts/publication_redaction.py")]},
                       {"bad_parent":branch},{"bad_parent":head},{"bad_delta":(base,branch)},{"bad_delta":(branch,head)}):
            with self.subTest(kwargs=kwargs),self.assertRaises(ValueError):verify(**kwargs)
        for status,path in changes:
            with self.assertRaises(ValueError):verify(rows=[v for v in changes if v!=(status,path)])
            for ref in (base,branch,head):
                if blobs[path][0 if ref==base else 1] is not None:
                    with self.assertRaises(ValueError):verify(bad_mode=(ref,path))
                if not (path==r.R498_P2_COMBINED_ROUTINE and ref!=base):
                    with self.assertRaises(ValueError):verify(bad_blob=(ref,path))
        for wrong in (trusted_after+b"extra",trusted_after.replace(b"existing: true",b"existing: false"),trusted_before, trusted_after.replace(new_test,old_test,1),trusted_after.replace(new_loader,old_loader,1)):
            with self.assertRaises(ValueError):verify(workflow=wrong)
        parents[head]=[base]
        self.assertEqual(verify(),verified)
        with self.assertRaises(ValueError):verify(bad_delta=(base,head))

    def test_r498_combined_code_only_exact_reviewed_successor(self):
        base=r.R498_COMBINED_AUDIT_BASE
        branch,head="e"*40,"f"*40
        audit_paths=[("M",r.R498_COMBINED_ROUTINE),("M",r.R498_COMBINED_TEST)]
        changes=list(r.R498_COMBINED_CODE_DELTA)+audit_paths
        blobs={p:v for (_,p),v in r.R498_COMBINED_CODE_DELTA.items()}
        blobs[r.R498_COMBINED_ROUTINE]=(r.R498_COMBINED_BASE_ROUTINE_BLOB,"1"*40)
        blobs[r.R498_COMBINED_TEST]=(r.R498_COMBINED_BASE_TEST_BLOB,r.R498_COMBINED_TEST_BLOB)
        normalized=b'R498_COMBINED_ROUTINE_NORMALIZED_SHA256 = "'+b'0'*64+b'"\n'
        norm_digest=hashlib.sha256(normalized).hexdigest()
        candidate=normalized.replace(b'0'*64,norm_digest.encode())
        arts={"tree":(1,"a"*64),"report":(2,"b"*64)}
        parents={branch:[base],head:[base,branch]}
        diffs={(base,branch):changes,(branch,head):[],(base,head):changes}
        def verify(rows=changes,prior=base,bad_blob=None,bad_mode=None,bad_parent=None,bad_delta=None,
                   payload=candidate,rid=r.R498_COMBINED_AUDIT_RUN,artifacts=arts,pins=arts):
            def git(*args):
                if args[:4]==("rev-list","--parents","-n","1"):
                    ref=args[-1];ps=list(parents[ref]);ps[0]="0"*40 if ref==bad_parent else ps[0]
                    return (" ".join([ref,*ps])+"\n").encode()
                if args[0]=="diff":
                    pair=args[-2:];delta=list(diffs[pair])
                    if pair==bad_delta:delta.append(("A","web/unreviewed.pdf"))
                    return b"\0".join(v.encode() for row in delta for v in row)+b"\0" if delta else b""
                if args[0]=="ls-tree":
                    ref,rel=args[1],args[-1];blob=blobs[rel][0 if ref==base else 1]
                    if bad_blob==(ref,rel):blob="9"*40
                    mode="120000" if bad_mode==(ref,rel) else "100644"
                    return f"{mode} blob {blob}\t{rel}\n".encode() if blob else b""
                if args[0]=="show":
                    self.assertIn(args[-1],(branch+":"+r.R498_COMBINED_ROUTINE,head+":"+r.R498_COMBINED_ROUTINE))
                    return payload
                raise AssertionError(args)
            with patch.object(r,"git",side_effect=git),patch.object(r,"R498_COMBINED_BASE_ARTIFACTS",pins), \
                    patch.object(r,"R498_COMBINED_ROUTINE_NORMALIZED_SHA256",norm_digest):
                return r.reviewed_r498_combined_code_paths(prior,head,rows,rid,artifacts)
        verified=verify()
        self.assertEqual(verified,frozenset(p for _,p in r.R498_COMBINED_CODE_DELTA))
        self.assertEqual(len(verified),11)
        route,(sources,pdfs,modified)=r.route_delta(changes,verified_publisher_paths=verified)
        self.assertEqual(route,"new");self.assertFalse(sources or pdfs)
        self.assertEqual(modified,{p for _,p in changes})
        plan=r.route_delta(changes,verified_publisher_paths=verified)
        self.assertEqual(plan,("new",(set(),set(),{p for _,p in changes})))
        self.assertEqual(r.projection_assets(plan[1][2]),())
        self.assertEqual(verify(prior="d"*40),frozenset())
        self.assertEqual(verify(rows=audit_paths),frozenset())
        # No artifact pair, no source/policy/authorization/PDF or unrelated
        # path, partial delta, missing original, mode change, or extra merge.
        for kwargs in ({"rid":1},{"artifacts":{}},{"pins":{}},{"payload":candidate+b"x"},{"payload":candidate+candidate},
                       {"rows":changes+[( "A",r.PUBLISHER_SOURCE+"unreviewed.json")]},
                       {"rows":changes+[("M",r.PUBLISHER_AUTH)]},{"rows":changes+[("A","web/unreviewed.pdf")]},
                       {"rows":changes+[("M","scripts/publication_redaction.py")]},
                       {"bad_parent":branch},{"bad_parent":head},{"bad_delta":(base,branch)},{"bad_delta":(branch,head)}):
            with self.subTest(kwargs=kwargs),self.assertRaises(ValueError):verify(**kwargs)
        for status,path in changes:
            with self.assertRaises(ValueError):verify(rows=[v for v in changes if v!=(status,path)])
            for ref in (base,branch,head):
                if blobs[path][0 if ref==base else 1] is not None:
                    with self.assertRaises(ValueError):verify(bad_mode=(ref,path))
                if not (path==r.R498_COMBINED_ROUTINE and ref!=base):
                    with self.assertRaises(ValueError):verify(bad_blob=(ref,path))
        parents[head]=[base]
        self.assertEqual(verify(),verified)
        with self.assertRaises(ValueError):verify(bad_delta=(base,head))

    def test_exact_544_ordinary_lineage_no_generic_authorization_waiver(self):
        base,source,auth,code,merged,ledgers=(r.FINAL_SEARCH_544_BASE,r.FINAL_SEARCH_544_SOURCE,
            r.FINAL_SEARCH_544_AUTH,r.FINAL_SEARCH_544_CODE,r.FINAL_SEARCH_544_MERGE,r.FINAL_SEARCH_544_LEDGERS)
        amended,head="e"*40,"f"*40
        patch_paths=[("M",r.FINAL_SEARCH_544_ROUTINE),("M",r.FINAL_SEARCH_544_TEST)]
        changes=list(r.FINAL_SEARCH_544_FULL_DELTA)+patch_paths
        self.assertEqual(len(changes),34)
        normalized=b'FINAL_SEARCH_544_ROUTINE_NORMALIZED_SHA256 = "'+b'0'*64+b'"\n'
        norm_digest=hashlib.sha256(normalized).hexdigest()
        candidate=normalized.replace(b'0'*64,norm_digest.encode())
        normalized2=b'FINAL_SEARCH_544_FIX2_ROUTINE_NORMALIZED_SHA256 = "'+b'0'*64+b'"\n'
        norm_digest2=hashlib.sha256(normalized2).hexdigest()
        candidate2=normalized2.replace(b'0'*64,norm_digest2.encode())
        normalized3=b'FINAL_SEARCH_544_FIX3_ROUTINE_NORMALIZED_SHA256 = "'+b'0'*64+b'"\n'
        norm_digest3=hashlib.sha256(normalized3).hexdigest()
        candidate3=normalized3.replace(b'0'*64,norm_digest3.encode())
        fix1_branch,fix1_merge=r.FINAL_SEARCH_544_FIX1_BRANCH,r.FINAL_SEARCH_544_FIX1_MERGE
        fix2_branch,fix2_merge=r.FINAL_SEARCH_544_FIX2_BRANCH,r.FINAL_SEARCH_544_FIX2_MERGE
        phases=[(base,source,r.FINAL_SEARCH_544_SOURCE_DELTA),
                (source,auth,r.FINAL_SEARCH_544_AUTH_DELTA),
                (auth,code,r.FINAL_SEARCH_544_CODE_DELTA),
                (auth,merged,r.FINAL_SEARCH_544_CODE_DELTA),
                (merged,ledgers,r.FINAL_SEARCH_544_LEDGERS_DELTA)]
        parents={source:[base],auth:[source],code:[auth],merged:[auth,code],ledgers:[merged],
                 amended:[ledgers],head:[ledgers,amended]}
        diffs={(before,after):list(pins) for before,after,pins in phases}
        diffs.update({(code,merged):[],(amended,head):[],(ledgers,amended):patch_paths})
        endpoint={base:{p:v[0] for (_,p),v in r.FINAL_SEARCH_544_FULL_DELTA.items()}}
        for before,after,pins in phases:
            endpoint[after]=endpoint[before]|{p:v[1] for (_,p),v in pins.items()}
        for commit in (base,source,auth,code,merged,ledgers):
            endpoint[commit][r.FINAL_SEARCH_544_ROUTINE]=r.FINAL_SEARCH_544_OLD_ROUTINE_BLOB
            endpoint[commit][r.FINAL_SEARCH_544_TEST]=r.FINAL_SEARCH_544_OLD_TEST_BLOB
        endpoint[amended]=endpoint[ledgers]|{r.FINAL_SEARCH_544_ROUTINE:"1"*40,r.FINAL_SEARCH_544_TEST:r.FINAL_SEARCH_544_NEW_TEST_BLOB}
        endpoint[head]=endpoint[amended].copy()
        def verify(rows=changes,bad_blob=None,bad_mode=None,bad_parent=None,bad_delta=None,
                   payload=candidate,prior=base,rid=r.FINAL_SEARCH_544_BASE_RUN,artifacts=r.FINAL_SEARCH_544_BASE_ARTIFACTS,previous_payload=candidate,previous2_payload=candidate2):
            def git(*args):
                if args[:4]==("rev-list","--parents","-n","1"):
                    ref=args[-1];ps=list(parents[ref]);ps[0]="0"*40 if ref==bad_parent else ps[0]
                    return (" ".join([ref,*ps])+"\n").encode()
                if args[0]=="diff":
                    pair=args[-2:];delta=list(diffs[pair])
                    if pair==bad_delta:delta.append(("M","web/unreviewed.pdf"))
                    return b"\0".join(v.encode() for row in delta for v in row)+b"\0" if delta else b""
                if args[0]=="ls-tree":
                    ref,rel=args[1],args[-1];blob=endpoint[ref].get(rel)
                    if bad_blob==(ref,rel):blob="9"*40
                    mode="120000" if bad_mode==(ref,rel) else "100644"
                    return f"{mode} blob {blob}\t{rel}\n".encode() if blob else b""
                if args[0]=="show":
                    if args[-1] in (amended+":"+r.FINAL_SEARCH_544_ROUTINE,head+":"+r.FINAL_SEARCH_544_ROUTINE):return payload
                    if args[-1] in (fix1_branch+":"+r.FINAL_SEARCH_544_ROUTINE,fix1_merge+":"+r.FINAL_SEARCH_544_ROUTINE):return previous_payload
                    if args[-1] in (fix2_branch+":"+r.FINAL_SEARCH_544_ROUTINE,fix2_merge+":"+r.FINAL_SEARCH_544_ROUTINE):return previous2_payload
                    if args[-1] in (auth+":"+r.PUBLISHER_AUTH,auth+":"+r.PUBLISHER_CAPSULE):return b"exact synthetic authorization bytes"
                raise AssertionError(args)
            with patch.object(r,"git",side_effect=git),patch.object(r,"FINAL_SEARCH_544_ROUTINE_NORMALIZED_SHA256",norm_digest), \
                    patch.object(r,"FINAL_SEARCH_544_FIX2_ROUTINE_NORMALIZED_SHA256",norm_digest2), \
                    patch.object(r,"FINAL_SEARCH_544_FIX3_ROUTINE_NORMALIZED_SHA256",norm_digest3), \
                    patch.object(r,"import_at",return_value=object()),patch.object(r,"verify_final_search_544_artifacts") as proof:
                result=r.reviewed_final_search_544_paths(prior,head,rows,rid,artifacts)
                proof.assert_called_once()
                return result
        verified=verify()
        self.assertEqual(verified,r.FINAL_SEARCH_544_SCOPE)
        plan=r.route_delta(changes,verified_publisher_paths=verified)
        self.assertEqual(plan[1][:2],(set(),set()))
        self.assertEqual(set(r.projection_assets(plan[1][2],verified_final_search_paths=r.FINAL_SEARCH_544_WEB_PATHS)),
                         {"explorer/app.mjs","explorer/index.html","explorer/registry.mjs","explorer/thematic.mjs","site-search.js"})
        with self.assertRaises(ValueError):r.projection_assets(plan[1][2])
        with self.assertRaises(ValueError):r.projection_assets(plan[1][2],verified_final_search_paths={"web/index.html"})
        with self.assertRaises(ValueError):r.projection_assets(plan[1][2]-{"web/index.html"},verified_final_search_paths=r.FINAL_SEARCH_544_WEB_PATHS)
        for kwargs in ({"prior":"d"*40},{"rid":1},{"artifacts":{}},{"payload":candidate+b"x"},
                       {"payload":candidate+candidate},{"rows":changes+[("A","web/unreviewed.pdf")]}):
            with self.subTest(kwargs=kwargs),self.assertRaises(ValueError):verify(**kwargs)
        for phase in diffs:
            with self.assertRaises(ValueError):verify(bad_delta=phase)
        for ref in parents:
            with self.assertRaises(ValueError):verify(bad_parent=ref)
        for status,path in changes:
            with self.subTest(path=path):
                with self.assertRaises(ValueError):verify(rows=[v for v in changes if v!=(status,path)])
                with self.assertRaises(ValueError):verify(bad_mode=(head,path))
                if path!=r.FINAL_SEARCH_544_ROUTINE:
                    with self.assertRaises(ValueError):verify(bad_blob=(head,path))
        for before,after,pins in phases:
            for _,path in pins:
                with self.assertRaises(ValueError):verify(bad_blob=(after,path))
                with self.assertRaises(ValueError):verify(bad_mode=(after,path))

        # Fix #414 can only be an exact two-file successor of immutable
        # #603. Both the original branch and merge retain exact code blobs
        # and the original self-normalized routine digest.
        parents.update({fix1_branch:[ledgers],fix1_merge:[ledgers,fix1_branch],
                        amended:[fix1_merge],head:[fix1_merge,amended]})
        diffs.update({(ledgers,fix1_branch):patch_paths,(ledgers,fix1_merge):patch_paths,
                      (fix1_branch,fix1_merge):[],(fix1_merge,amended):patch_paths})
        endpoint[fix1_branch]=endpoint[ledgers]|{r.FINAL_SEARCH_544_ROUTINE:r.FINAL_SEARCH_544_FIX1_ROUTINE_BLOB,
            r.FINAL_SEARCH_544_TEST:r.FINAL_SEARCH_544_NEW_TEST_BLOB}
        endpoint[fix1_merge]=endpoint[fix1_branch].copy()
        endpoint[amended]=endpoint[fix1_merge]|{r.FINAL_SEARCH_544_ROUTINE:"2"*40,r.FINAL_SEARCH_544_TEST:r.FINAL_SEARCH_544_FIX2_TEST_BLOB}
        endpoint[head]=endpoint[amended].copy()
        self.assertEqual(verify(payload=candidate2),r.FINAL_SEARCH_544_SCOPE)
        for kwargs in ({"previous_payload":candidate+b"x"},{"payload":candidate},{"payload":candidate2+b"x"},
                       {"bad_parent":fix1_branch},{"bad_parent":fix1_merge},{"bad_parent":amended},
                       {"bad_delta":(ledgers,fix1_branch)},{"bad_delta":(ledgers,fix1_merge)},
                       {"bad_delta":(fix1_branch,fix1_merge)},{"bad_delta":(fix1_merge,amended)},
                       {"bad_delta":(amended,head)}):
            with self.subTest(kwargs=kwargs),self.assertRaises(ValueError):
                verify(**({"payload":candidate2}|kwargs))
        for rev in (fix1_branch,fix1_merge):
            for _,path in patch_paths:
                with self.assertRaises(ValueError):verify(payload=candidate2,bad_blob=(rev,path))
                with self.assertRaises(ValueError):verify(payload=candidate2,bad_mode=(rev,path))
        for rev in (amended,head):
            with self.assertRaises(ValueError):verify(payload=candidate2,bad_blob=(rev,r.FINAL_SEARCH_544_TEST))
            with self.assertRaises(ValueError):verify(payload=candidate2,bad_mode=(rev,r.FINAL_SEARCH_544_ROUTINE))
        parents[head]=[fix1_merge]
        diffs[(fix1_merge,head)]=patch_paths
        self.assertEqual(verify(payload=candidate2),r.FINAL_SEARCH_544_SCOPE)
        with self.assertRaises(ValueError):verify(payload=candidate2,bad_delta=(fix1_merge,head))

        # Third successor is exact #604 lineage plus precisely the named
        # validator/helper/test and the same two audit code files.
        parents.update({fix2_branch:[fix1_merge],fix2_merge:[fix1_merge,fix2_branch],
                        amended:[fix2_merge],head:[fix2_merge,amended]})
        validator_delta=list(r.FINAL_SEARCH_544_FIX3_CODE_DELTA)
        fix3_expected=patch_paths+validator_delta
        changes3=changes+validator_delta
        diffs.update({(fix1_merge,fix2_branch):patch_paths,(fix1_merge,fix2_merge):patch_paths,
                      (fix2_branch,fix2_merge):[],(fix2_merge,amended):fix3_expected,(amended,head):[]})
        for ref in (base,source,auth,code,merged,ledgers,fix1_branch,fix1_merge):
            endpoint[ref].update({p:v[0] for (_,p),v in r.FINAL_SEARCH_544_FIX3_CODE_DELTA.items()})
        endpoint[fix2_branch]=endpoint[fix1_merge]|{r.FINAL_SEARCH_544_ROUTINE:r.FINAL_SEARCH_544_FIX2_ROUTINE_BLOB,
            r.FINAL_SEARCH_544_TEST:r.FINAL_SEARCH_544_FIX2_TEST_BLOB}
        endpoint[fix2_merge]=endpoint[fix2_branch].copy()
        endpoint[amended]=endpoint[fix2_merge]|{r.FINAL_SEARCH_544_ROUTINE:"3"*40,r.FINAL_SEARCH_544_TEST:r.FINAL_SEARCH_544_FIX3_TEST_BLOB}
        endpoint[amended].update({p:v[1] for (_,p),v in r.FINAL_SEARCH_544_FIX3_CODE_DELTA.items()})
        endpoint[head]=endpoint[amended].copy()
        scope3=r.FINAL_SEARCH_544_SCOPE|frozenset(p for _,p in validator_delta)
        self.assertEqual(verify(rows=changes3,payload=candidate3),scope3)
        plan=r.route_delta(changes3,verified_publisher_paths=scope3)
        self.assertEqual(plan[1][:2],(set(),set()))
        self.assertEqual(set(r.projection_assets(plan[1][2],verified_final_search_paths=r.FINAL_SEARCH_544_WEB_PATHS)),r.FINAL_SEARCH_544_ASSETS)
        for kwargs in ({"previous2_payload":candidate2+b"x"},{"payload":candidate2},
                       {"payload":candidate3+b"x"},{"bad_parent":fix2_branch},{"bad_parent":fix2_merge},
                       {"bad_delta":(fix1_merge,fix2_branch)},{"bad_delta":(fix1_merge,fix2_merge)},
                       {"bad_delta":(fix2_branch,fix2_merge)},{"bad_delta":(fix2_merge,amended)},
                       {"rows":changes3+[("A","web/unreviewed.pdf")]}):
            with self.subTest(kwargs=kwargs),self.assertRaises(ValueError):
                verify(**({"rows":changes3,"payload":candidate3}|kwargs))
        for ref in (fix2_branch,fix2_merge):
            for _,path in patch_paths:
                with self.assertRaises(ValueError):verify(rows=changes3,payload=candidate3,bad_blob=(ref,path))
        for status,path in validator_delta:
            with self.assertRaises(ValueError):verify(rows=[v for v in changes3 if v!=(status,path)],payload=candidate3)
            for ref in (head,amended):
                with self.assertRaises(ValueError):verify(rows=changes3,payload=candidate3,bad_blob=(ref,path))
                with self.assertRaises(ValueError):verify(rows=changes3,payload=candidate3,bad_mode=(ref,path))
        parents[head]=[fix2_merge]
        diffs[(fix2_merge,head)]=fix3_expected
        self.assertEqual(verify(rows=changes3,payload=candidate3),scope3)

    def test_544_only_exact_built_explorer_translation_version_may_differ(self):
        rel="explorer/index.html"
        source=b'<html><head></head><body>'+r.FINAL_SEARCH_544_EXPLORER_TRANSLATION_BEFORE+b'</body></html>'
        expected=source.replace(r.FINAL_SEARCH_544_EXPLORER_TRANSLATION_BEFORE,
                                r.FINAL_SEARCH_544_EXPLORER_TRANSLATION_AFTER,1)
        scope=r.FINAL_SEARCH_544_WEB_PATHS
        assets=r.FINAL_SEARCH_544_ASSETS
        templates={path:source if path==rel else path.encode() for path in assets}
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            for path,raw in templates.items():
                target=root/path;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(raw)
            with patch.multiple(r,FINAL_SEARCH_544_EXPLORER_SOURCE_SHA=r.sha(source),
                                FINAL_SEARCH_544_EXPLORER_BUILT_SHA=r.sha(expected)):
                verify=lambda **kw:r.verify_projection_assets(root,templates,assets,verified_final_search_paths=scope,**kw)
                verify(built=False)
                with self.assertRaises(ValueError):verify(built=True)
                (root/rel).write_bytes(expected)
                verify(built=True)
                with self.assertRaises(ValueError):verify(built=False)
                with self.assertRaises(ValueError):r.verify_projection_assets(root,templates,assets,built=True)
                with self.assertRaises(ValueError):r.verify_projection_assets(root,templates,assets,built=True,
                        verified_final_search_paths={"web/explorer/index.html"})
                with self.assertRaises(ValueError):r.verify_projection_assets(root,templates,assets-{rel},built=True,
                        verified_final_search_paths=scope)
                for bad in (expected+b"x",expected+expected,source+b" ",source.replace(b"defer",b"async"),
                            expected.replace(b"<body>",b"<body hidden>")):
                    (root/rel).write_bytes(bad)
                    with self.assertRaises(ValueError):verify(built=True)
                (root/rel).write_bytes(expected)
                for path in assets-{rel}:
                    (root/path).write_bytes(templates[path]+b"x")
                    with self.assertRaises(ValueError):verify(built=True)
                    (root/path).write_bytes(templates[path])
                templates[rel]+=b"x"
                with self.assertRaises(ValueError):verify(built=True)

    def test_544_exact_producer_receipts_are_required_not_green_route_only(self):
        from types import SimpleNamespace
        import io,zipfile
        payload=b"synthetic reviewed web payload"
        proof=dict(source_sha=r.FINAL_SEARCH_544_SOURCE,payload_sha256=r.sha(payload),
                   prior_receipt_run=r.FINAL_SEARCH_544_PRIOR_RECEIPT_RUN,
                   prior_receipt_sha256=r.FINAL_SEARCH_544_PRIOR_RECEIPT_SHA,prior_receipt_mode="html_metadata_apply",
                   prior_release_sha=r.FINAL_SEARCH_544_REVISION,prior_snapshot_sha256=r.FINAL_SEARCH_544_SNAPSHOT,
                   prior_worker_version=r.FINAL_SEARCH_544_PRIOR_WORKER)
        proof_raw=json.dumps(proof).encode()
        with io.BytesIO() as data:
            with zipfile.ZipFile(data,"w") as z:
                z.writestr("editorial-payload.zip",payload)
                z.writestr("editorial-proof.json",proof_raw)
            archive=data.getvalue()
        paths=[str(i) for i in range(20)]
        capsule={"source_sha":r.FINAL_SEARCH_544_SOURCE,"documents":[],"prior_release_sha":r.FINAL_SEARCH_544_REVISION,
                 "prior_worker_version":r.FINAL_SEARCH_544_PRIOR_WORKER,
                 "web_assets":{"source_sha":r.FINAL_SEARCH_544_SOURCE,"audit_run":r.FINAL_SEARCH_544_AUDIT_RUN,
                               "artifact_sha256":r.sha(archive),"paths":paths}}
        cap_raw=json.dumps(capsule).encode()
        publish=".github/workflows/cannainsider-publish.yml"
        hosts=["https://cannainsider.eu","https://www.cannainsider.eu"]
        receipt=dict(status="live_readback_verified",authorization_sha=r.FINAL_SEARCH_544_AUTH,
                     source_sha=r.FINAL_SEARCH_544_SOURCE,capsule_sha256=r.sha(cap_raw),
                     baseline_sha=r.FINAL_SEARCH_544_REVISION,target_sha=r.FINAL_SEARCH_544_REVISION,
                     runtime_version=r.FINAL_SEARCH_544_WORKER,runtime_module_sha256=r.FINAL_SEARCH_544_MODULE_SHA,
                     manifest_sha256=r.FINAL_SEARCH_544_MANIFEST_SHA,changed_documents=0,downloaded_pdfs=0,
                     hosts=[{"host":h,"registry_count":498,"verified_documents":0} for h in hosts],
                     editorial_overlay=dict(design_source_sha=r.FINAL_SEARCH_544_SOURCE,payload_source_sha=r.FINAL_SEARCH_544_SOURCE,
                                            audit_run=r.FINAL_SEARCH_544_AUDIT_RUN,artifact_sha256=r.sha(archive),
                                            files={k:{} for k in paths}))
        raw_receipt=json.dumps(receipt).encode()
        aids=(r.FINAL_SEARCH_544_AUDIT_ARTIFACT,r.FINAL_SEARCH_544_RECEIPT_ARTIFACT)
        audit_rows=[dict(name="route",conclusion="success"),dict(name="retained-editorial",conclusion="success",
                   steps=[{"name":"Verify the exact retained projection against both anchored snapshots","conclusion":"success"}])]
        pub_rows=[dict(name=n,conclusion="success",steps=[{"name":"Confirm exact receipt still matches both production hosts","conclusion":"success"}])
                  for n in ("verify-contract","verify-release","create-public-revision","production","final-readback")]
        def check(bad_run=False,skip=None,expired=False,bad_id=False,bad_digest=False,bad_payload=False,bad_receipt=False,bad_identity=False):
            def run_checked(rid,workflow):
                audit=rid==r.FINAL_SEARCH_544_AUDIT_RUN
                return dict(id=rid,head_sha=(r.FINAL_SEARCH_544_SOURCE if audit else r.FINAL_SEARCH_544_AUTH),
                            event="push" if (bad_run or not audit) else "workflow_dispatch",run_attempt=1)
            def api(path,raw=False):
                if raw:
                    return archive+b"x" if bad_payload else archive
                audit=str(r.FINAL_SEARCH_544_AUDIT_RUN) in path
                if "/jobs?" in path:
                    listed=[dict(x) for x in (audit_rows if audit else pub_rows)]
                    for row in listed:
                        if row["name"]==skip:row["conclusion"]="skipped"
                    return dict(total_count=len(listed),jobs=listed)
                item=dict(id=(1 if bad_id else aids[0] if audit else aids[1]),
                          name=("trusted-public-tree-"+r.FINAL_SEARCH_544_SOURCE if audit else "cannainsider-production-receipt"),
                          expired=expired,digest=("sha256:"+("0"*64 if bad_digest else r.sha(archive) if audit else r.FINAL_SEARCH_544_RECEIPT_ZIP)),
                          size_in_bytes=len(archive))
                return dict(total_count=1,artifacts=[item])
            sync=SimpleNamespace(run_checked=run_checked,api=api,HOSTS=tuple(hosts),
                 receipt_for=lambda *a,**kw: SimpleNamespace(run_id=r.FINAL_SEARCH_544_RUN,
                    identity=(publish,r.FINAL_SEARCH_544_AUTH,1,"workflow_dispatch" if bad_identity else "push"),
                    raw=raw_receipt+b"x" if bad_receipt else raw_receipt))
            contract=SimpleNamespace(verify_capsule=lambda *a:capsule,parse=json.loads)
            with patch.multiple(r,FINAL_SEARCH_544_CAPSULE_SHA=r.sha(cap_raw),FINAL_SEARCH_544_AUDIT_ZIP=r.sha(archive),
                FINAL_SEARCH_544_AUDIT_BYTES=len(archive),FINAL_SEARCH_544_PAYLOAD_BYTES=len(payload),FINAL_SEARCH_544_PROOF_BYTES=len(proof_raw),
                FINAL_SEARCH_544_PROOF_SHA=r.sha(proof_raw),FINAL_SEARCH_544_PAYLOAD_SHA=r.sha(payload),
                FINAL_SEARCH_544_RECEIPT_SHA=r.sha(raw_receipt)):
                r.verify_final_search_544_artifacts(sync,cap_raw,b"exact auth",contract)
        check()
        for kwargs in ({"bad_run":True},{"skip":"retained-editorial"},{"skip":"production"},{"skip":"final-readback"},
                       {"expired":True},{"bad_id":True},{"bad_digest":True},{"bad_payload":True},{"bad_identity":True}):
            with self.subTest(kwargs=kwargs),self.assertRaises(ValueError):check(**kwargs)
        # Invalid JSON is also fail closed; auth parser does not accept a
        # corrupted production receipt as a substitute for its exact digest.
        with self.assertRaises(ValueError):check(bad_receipt=True)

    def test_exact_html19_540_verified_successor_only(self):
        base,reset,source,auth=(r.HTML19_540_AUDIT_BASE,r.HTML19_540_RESET,
                               r.HTML19_540_SOURCE,r.HTML19_540_AUTH)
        head="f"*40
        raw=b'{"synthetic_capsule":true}\n'
        digest=r.sha(raw)
        approval={"schema_version":1,"authorization_scope":"publish-cannainsider-capsule",
                  "authorized":True,"authorized_target_sha":source,"capsule_sha256":digest}
        parents={reset:base,source:reset,auth:source}
        diffs={(base,reset):list(r.HTML19_REMOVE),(reset,source):list(r.HTML19_JSON),
               (source,auth):list(r.HTML19_540_AUTH_DELTA),(base,source):[]}
        delta=list(r.HTML19_540_AUTH_DELTA)+list(r.FINAL_SEARCH_540_ROUTE_DELTA)
        def run(changes=delta,bad_blob=None,bad_mode=None,bad_parent=None,bad_diff=None,
                proof=raw,appr=approval,extra=False,prior=base):
            def git(*args):
                if args[:4]==("rev-list","--parents","-n","1"):
                    ref=args[-1];return (ref+" "+("0"*40 if ref==bad_parent else parents[ref])+"\n").encode()
                if args[:3]==("rev-list","--reverse","--topo-order"):
                    return ("\n".join([reset,source,auth]+(["e"*40] if extra else []))+"\n").encode()
                if args[0]=="diff":
                    pair=args[-2:];rows=list(diffs[pair])
                    if pair==bad_diff:rows.append(("M","web/unreviewed.pdf"))
                    return b"\0".join(v.encode() for row in rows for v in row)+b"\0" if rows else b""
                if args[0]=="show":
                    return proof if args[-1]==auth+":"+r.PUBLISHER_CAPSULE else json.dumps(appr).encode()
                if args[0]=="ls-tree":
                    ref,rel=args[1],args[-1]
                    if ("A",rel) in r.HTML19_JSON:h=None if ref==reset else r.HTML19_JSON[("A",rel)][1]
                    elif ("M",rel) in r.HTML19_540_AUTH_DELTA:h=r.HTML19_540_AUTH_DELTA[("M",rel)][0 if ref in (base,source,reset) else 1]
                    else:h=r.FINAL_SEARCH_540_ROUTE_DELTA[("M",rel)][0 if ref in (base,source,reset,auth) else 1]
                    if (ref,rel)==bad_blob:h="0"*40
                    mode="120000" if (ref,rel)==bad_mode else "100644"
                    return f"{mode} blob {h}\t{rel}\n".encode() if h else b""
                raise AssertionError(args)
            with patch.object(r,"git",side_effect=git),patch.object(r,"HTML19_540_CAPSULE_SHA",digest):
                actual=r.reviewed_html19_540_handoff(prior,head,changes)
                if actual:
                    self.assertEqual(r.verified_publisher_handoff(prior,head,changes),actual)
                route=r.reviewed_publisher_technical_paths(prior,head,changes)
                return actual,route
        auth_paths=frozenset(p for _,p in r.HTML19_540_AUTH_DELTA)
        route_paths=frozenset(p for _,p in r.FINAL_SEARCH_540_ROUTE_DELTA)
        self.assertEqual(run(),(auth_paths,route_paths))
        self.assertEqual(r.route_delta(delta,verified_publisher_paths=auth_paths|route_paths)[1][:2],(set(),set()))
        # Exact paths must not be enough without authenticated identities.
        for pair in diffs:self.assertFalse(run(bad_diff=pair)[0])
        for ref in parents:self.assertFalse(run(bad_parent=ref)[0])
        self.assertFalse(run(extra=True)[0])
        self.assertFalse(run(prior="d"*40)[0])
        self.assertFalse(run(proof=raw+b"x")[0])
        self.assertFalse(run(appr={**approval,"authorized":False})[0])
        self.assertFalse(run(appr={**approval,"schema_version":True})[0])
        self.assertFalse(run(changes=delta+[("A",r.PUBLISHER_SOURCE+"unreviewed.pdf")])[0])
        for status,path in r.HTML19_540_AUTH_DELTA:
            self.assertFalse(run(changes=[v for v in delta if v!=(status,path)])[0])
            for ref in (base,source,auth,head):
                self.assertFalse(run(bad_blob=(ref,path))[0])
                self.assertFalse(run(bad_mode=(ref,path))[0])
        for status,path in r.FINAL_SEARCH_540_ROUTE_DELTA:
            self.assertFalse(run(changes=[v for v in delta if v!=(status,path)])[1])
            self.assertFalse(run(bad_blob=(head,path))[1])
            self.assertFalse(run(bad_mode=(head,path))[1])
        with self.assertRaisesRegex(ValueError,"non-append source change"):
            r.route_delta(delta+[("M","web/unreviewed.pdf")],verified_publisher_paths=auth_paths|route_paths)

    def test_exact_owner_manual_cache_seed_transport_only(self):
        base=r.OWNER_MANUAL_CACHE_SEED_BASE; head="f"*40
        path="scripts/routine_publication.py"
        delta=list(r.OWNER_MANUAL_CACHE_SEED_DELTA)+[("M",path)]
        normalized=b'OWNER_MANUAL_SEED_ROUTINE_NORMALIZED_SHA256 = "'+b'0'*64+b'"\n'
        norm_digest=hashlib.sha256(normalized).hexdigest()
        candidate=normalized.replace(b'0'*64,norm_digest.encode())
        def check(changes=delta, bad_blob=None, bad_mode=None, payload=candidate, source=base):
            def git(*args):
                if args[0]=="show":
                    self.assertEqual(args[-1],head+":"+path)
                    return payload
                if args[0]=="ls-tree":
                    rev,rel=args[1],args[-1]
                    if rel==path:
                        digest=r.OWNER_MANUAL_SEED_ROUTINE_BASE_BLOB if rev==base else "e"*40
                    else:
                        old,new=r.OWNER_MANUAL_CACHE_SEED_DELTA[("M",rel)]
                        digest=old if rev==base else new
                    if bad_blob==(rev,rel):digest="0"*40
                    mode="120000" if bad_mode==(rev,rel) else "100644"
                    return f"{mode} blob {digest}\t{rel}\n".encode()
                raise AssertionError(args)
            with patch.object(r,"git",side_effect=git),patch.object(r,"OWNER_MANUAL_SEED_ROUTINE_NORMALIZED_SHA256",norm_digest):
                return r.exact_owner_manual_cache_seed(source,head,changes)
        self.assertTrue(check())
        self.assertEqual(r.route_delta(delta,reviewed_owner_manual_cache_seed=True)[1],(set(),set(),{p for _,p in delta}))
        with self.assertRaises(ValueError):r.route_delta(delta)
        with self.assertRaises(ValueError):r.route_delta(delta+[("M","web/unreviewed.pdf")],reviewed_owner_manual_cache_seed=True)
        for row in delta:
            self.assertFalse(check(changes=[v for v in delta if v!=row]))
            self.assertFalse(check(changes=[("D",row[1]) if v==row else v for v in delta]))
            for rev in (base,head):
                self.assertFalse(check(bad_mode=(rev,row[1])))
                if row[1]!=path or rev==base:
                    self.assertFalse(check(bad_blob=(rev,row[1])))
        self.assertFalse(check(source="d"*40))
        self.assertFalse(check(payload=candidate+b"unreviewed=true"))
        self.assertFalse(check(payload=candidate+candidate))

    def test_exact_596_reviewed_code_lineage_preserves_ordinary_audit(self):
        base=r.CODE596_BASE; old_base=r.CODE596_PRE_REBIND_BASE
        original=r.CODE596_ORIGINAL; reviewed=r.CODE596_REVIEWED_HEAD
        amended="e"*40; head="f"*40
        self_path="scripts/routine_publication.py"; test_path="ops/whole-tree-reuse/test_routine_publication.py"
        additions=[("M",self_path),("M",test_path)]
        approved=list(r.CODE596_DELTA); delta=approved+additions
        self.assertEqual(len(delta),22)
        normalized=b'CODE596_ROUTINE_NORMALIZED_SHA256 = "'+b'0'*64+b'"\n'
        norm_digest=hashlib.sha256(normalized).hexdigest()
        candidate=normalized.replace(b'0'*64,norm_digest.encode())
        def check(changes=delta, bad_blob=None, bad_mode=None, bad_parent=None, bad_diff=None,
                  payload=candidate, source=base, target=head, use_route=False):
            parents={original:[old_base],reviewed:[original,base],amended:[reviewed],head:[base,amended]}
            def git(*args):
                if args[:4]==("rev-list","--parents","-n","1"):
                    ref=args[-1];ps=list(parents[ref]);ps[0]="0"*40 if ref==bad_parent else ps[0]
                    return (" ".join([ref,*ps])+"\n").encode()
                if args[0]=="diff":
                    pair=args[-2:]
                    rows=list({(old_base,original):approved,(base,reviewed):approved,
                               (reviewed,amended):additions,(amended,head):[],(base,head):delta,(base,amended):delta}[pair])
                    if pair==bad_diff:rows.append(("M","web/unreviewed.pdf"))
                    return b"\0".join(v.encode() for row in rows for v in row)+b"\0" if rows else b""
                if args[0]=="show":
                    self.assertIn(args[-1],(head+":"+self_path,amended+":"+self_path))
                    return payload
                if args[0]=="ls-tree":
                    ref,rel=args[1],args[-1]
                    if rel==self_path:
                        h=r.CODE596_ROUTINE_BASE_BLOB if ref in (base,reviewed) else "e"*40
                    elif rel==test_path:
                        h=r.CODE596_TEST_PINS[0 if ref in (base,reviewed) else 1]
                    else:
                        key=next(k for k in r.CODE596_DELTA if k[1]==rel)
                        h=r.CODE596_DELTA[key][0 if ref in (old_base,base) else 1]
                    if (ref,rel)==bad_blob:h="0"*40
                    mode="120000" if (ref,rel)==bad_mode else "100644"
                    return f"{mode} blob {h}\t{rel}\n".encode() if h else b""
                if args[:2]==("rev-parse","HEAD"):return (target+"\n").encode()
                if args[:2]==("merge-base","--is-ancestor"):return b""
                raise AssertionError(args)
            with patch.object(r,"git",side_effect=git),patch.object(r,"CODE596_ROUTINE_NORMALIZED_SHA256",norm_digest):
                result=r.reviewed_596_code_paths(source,target,changes)
                if use_route:
                    self.assertFalse(r.cloud_only_push(base,target))
                    residue=r.legacy_source_delta(base,target,changes)
                    self.assertEqual(len(residue),18)
                    self.assertEqual(r.route_delta(residue,reviewed_596_code_paths=result)[1][:2],(set(),set()))
                return result
        expected=frozenset(p for _,p in approved)
        self.assertEqual(check(use_route=True),expected)
        self.assertEqual(check(target=amended),expected)
        residue=[row for row in delta if row[1] not in r.CLOUD_ONLY_CODE]
        with self.assertRaisesRegex(ValueError,"non-append source change"):
            r.route_delta(residue)
        self.assertEqual(r.route_delta(residue,reviewed_596_code_paths=expected)[1][2],{p for _,p in residue})
        with self.assertRaises(ValueError):
            r.route_delta(residue+[("M","web/unreviewed.pdf")],reviewed_596_code_paths=expected)
        self.assertFalse(check(source="d"*40))
        self.assertFalse(check(changes=delta+[("M","scripts/unrelated.py")]))
        self.assertFalse(check(changes=delta+[delta[0]]))
        for row in delta:
            self.assertFalse(check(changes=[v for v in delta if v!=row]))
            self.assertFalse(check(changes=[("D",row[1]) if v==row else v for v in delta]))
        for _,path in approved:
            for ref in (old_base,original,base,reviewed,head):
                with self.subTest(path=path,ref=ref):
                    self.assertFalse(check(bad_blob=(ref,path)))
                    # Absence is exact for added files at both source bases.
                    if ref not in (old_base,base) or ("M",path) in approved:
                        self.assertFalse(check(bad_mode=(ref,path)))
        for ref,path in ((base,self_path),(reviewed,self_path),(amended,self_path),(head,self_path),
                         (base,test_path),(reviewed,test_path),(amended,test_path),(head,test_path)):
            self.assertFalse(check(bad_mode=(ref,path)))
            if path==test_path or ref in (base,reviewed):
                self.assertFalse(check(bad_blob=(ref,path)))
        for ref in (original,reviewed,amended,head):
            self.assertFalse(check(bad_parent=ref))
        for pair in ((old_base,original),(base,reviewed),(reviewed,amended),(amended,head)):
            self.assertFalse(check(bad_diff=pair))
        self.assertFalse(check(payload=candidate+b"unreviewed=true"))
        self.assertFalse(check(payload=candidate+candidate))

    def test_exact_html19_source_only_lineage_preserves_guard(self):
        base=r.HTML19_BASE; current=r.HTML19_SOURCE
        amended="e"*40; head="f"*40
        routine="scripts/routine_publication.py"; test="ops/whole-tree-reuse/test_routine_publication.py"
        extra=[("M",routine),("M",test)]+list(r.HTML19_DIAGNOSTIC_CODE)
        approved=list(r.HTML19_DELTA); delta=approved+[("M",routine),("M",test)]
        normalized=b'HTML19_ROUTINE_NORMALIZED_SHA256 = "'+b'0'*64+b'"\n'
        norm_digest=hashlib.sha256(normalized).hexdigest()
        candidate=normalized.replace(b'0'*64,norm_digest.encode())
        def check(changes=delta,bad_blob=None,bad_mode=None,bad_parent=None,bad_diff=None,payload=candidate,source=base,target=head):
            parents={after:ps for _,after,ps,_ in r.HTML19_TRANSITIONS};parents.update({amended:[current],head:[current,amended]})
            diffs={(before,after):list(pins) for before,after,_,pins in r.HTML19_TRANSITIONS}
            diffs.update({(current,amended):extra,(amended,head):[]})
            values={path:old for (_,path),(old,new) in r.HTML19_DELTA.items()}
            trees={(base,path):val for path,val in values.items()}
            for before,after,_,pins in r.HTML19_TRANSITIONS:
                for (_,path),(old,new) in pins.items():
                    self.assertEqual(values[path],old);values[path]=new
                trees.update({(after,path):v for path,v in values.items()})
            for (_,path),(old,new) in r.HTML19_DIAGNOSTIC_CODE.items():
                self.assertEqual(values[path],old);values[path]=new
            for ref in (amended,head):trees.update({(ref,path):v for path,v in values.items()})
            def git(*args):
                if args[:3]==("rev-list","--reverse","--topo-order"):
                    return ("\n".join((r.HTML19_FIRST,r.HTML19_REVERT,r.HTML19_SOURCE))+"\n").encode()
                if args[:4]==("rev-list","--parents","-n","1"):
                    ref=args[-1];ps=list(parents[ref]);ps[0]="0"*40 if ref==bad_parent else ps[0]
                    return (" ".join([ref,*ps])+"\n").encode()
                if args[0]=="diff":
                    pair=args[-2:];rows=list(diffs[pair])
                    if pair==bad_diff:rows.append(("M","web/unreviewed.pdf"))
                    return b"\0".join(v.encode() for row in rows for v in row)+b"\0" if rows else b""
                if args[0]=="show":return payload
                if args[0]=="ls-tree":
                    ref,rel=args[1],args[-1]
                    if rel==routine:h=r.HTML19_ROUTINE_BASE_BLOB if ref in (base,current) else "e"*40
                    elif rel==test:h=r.HTML19_TEST_PINS[0 if ref in (base,current) else 1]
                    else:h=trees[ref,rel]
                    if (ref,rel)==bad_blob:h="0"*40
                    mode="120000" if (ref,rel)==bad_mode else "100644"
                    return f"{mode} blob {h}\t{rel}\n".encode() if h else b""
                raise AssertionError(args)
            with patch.object(r,"git",side_effect=git),patch.object(r,"HTML19_ROUTINE_NORMALIZED_SHA256",norm_digest):
                result=r.reviewed_html19_paths(source,target,changes)
                if result:
                    self.assertEqual(r.verified_publisher_handoff(source,target,changes),json_paths)
                return result
        expected=frozenset(p for _,p in approved if not p.startswith(r.PUBLISHER_SOURCE))
        # Reproduce current failure without new code proof, even when the
        # two original JSON source paths pass normal Publisher handoff.
        json_paths=frozenset(p for _,p in approved if p.startswith(r.PUBLISHER_SOURCE))
        with self.assertRaisesRegex(ValueError,"non-append source change"):
            r.route_delta(approved,verified_publisher_paths=json_paths)
        self.assertEqual(check(),expected)
        self.assertEqual(check(target=amended),expected)
        self.assertEqual(r.route_delta(delta,verified_publisher_paths=json_paths,reviewed_html19_paths=expected)[1][:2],(set(),set()))
        with self.assertRaises(ValueError):
            r.route_delta(delta+[("M","web/unreviewed.pdf")],verified_publisher_paths=json_paths,reviewed_html19_paths=expected)
        self.assertFalse(check(source="d"*40))
        self.assertFalse(check(changes=delta+[("M","scripts/unrelated.py")]))
        self.assertFalse(check(changes=delta+[("M",r.PUBLISHER_AUTH),("M",r.PUBLISHER_CAPSULE)]))
        self.assertFalse(check(changes=delta+[delta[0]]))
        for row in delta:
            self.assertFalse(check(changes=[v for v in delta if v!=row]))
            self.assertFalse(check(changes=[("D",row[1]) if v==row else v for v in delta]))
        for before,after,_,pins in r.HTML19_TRANSITIONS:
            for (_,path),(old,new) in pins.items():
                for ref,val in ((before,old),(after,new)):
                    self.assertFalse(check(bad_blob=(ref,path)))
                    if val:self.assertFalse(check(bad_mode=(ref,path)))
            self.assertFalse(check(bad_parent=after))
            self.assertFalse(check(bad_diff=(before,after)))
        for _,path in r.HTML19_DIAGNOSTIC_CODE:
            self.assertFalse(check(bad_blob=(amended,path)))
            self.assertFalse(check(bad_mode=(amended,path)))
            self.assertFalse(check(bad_blob=(current,path)))
        for _,path in approved:
            self.assertFalse(check(bad_blob=(head,path)))
            self.assertFalse(check(bad_mode=(head,path)))
        self.assertFalse(check(bad_parent=amended))
        self.assertFalse(check(bad_parent=head))
        self.assertFalse(check(bad_diff=(current,amended)))
        self.assertFalse(check(bad_diff=(amended,head)))
        for ref,path in ((base,routine),(current,routine),(amended,routine),(head,routine),
                         (base,test),(current,test),(amended,test),(head,test)):
            self.assertFalse(check(bad_mode=(ref,path)))
            if path==test or ref in (base,current):self.assertFalse(check(bad_blob=(ref,path)))
        self.assertFalse(check(payload=candidate+b"unreviewed=true"))
        self.assertFalse(check(payload=candidate+candidate))

    def test_exact_html19_rum_code_rebind_preserves_ordinary_audit(self):
        base=r.RUM19_BASE; reset=r.RUM19_RESET; source=r.RUM19_SOURCE
        amended="e"*40; head="f"*40
        routine="scripts/routine_publication.py"; test="ops/whole-tree-reuse/test_routine_publication.py"
        delta=list(r.RUM19_CODE)+[("M",routine),("M",test)]
        normalized=b'RUM19_ROUTINE_NORMALIZED_SHA256 = "'+b'0'*64+b'"\n'
        norm_digest=hashlib.sha256(normalized).hexdigest()
        candidate=normalized.replace(b'0'*64,norm_digest.encode())
        def check(changes=delta,bad_blob=None,bad_mode=None,bad_parent=None,bad_diff=None,payload=candidate,prior=base,target=head):
            parents={reset:[base],source:[reset],amended:[source],head:[source,amended]}
            diffs={(base,reset):list(r.HTML19_REMOVE),(reset,source):list(r.HTML19_JSON),
                   (base,source):[],(source,amended):delta,(amended,head):[]}
            def git(*args):
                if args[:4]==("rev-list","--parents","-n","1"):
                    ref=args[-1];ps=list(parents[ref]);ps[0]="0"*40 if ref==bad_parent else ps[0]
                    return (" ".join([ref,*ps])+"\n").encode()
                if args[0]=="diff":
                    pair=args[-2:];rows=list(diffs[pair])
                    if pair==bad_diff:rows.append(("M","web/unreviewed.pdf"))
                    return b"\0".join(v.encode() for row in rows for v in row)+b"\0" if rows else b""
                if args[0]=="show":return payload
                if args[0]=="ls-tree":
                    ref,rel=args[1],args[-1]
                    if rel==routine:h=r.RUM19_ROUTINE_BASE_BLOB if ref in (base,source) else "e"*40
                    elif rel==test:h=r.RUM19_TEST_PINS[0 if ref in (base,source) else 1]
                    elif ("A",rel) in r.HTML19_JSON:h=None if ref==reset else r.HTML19_JSON[("A",rel)][1]
                    else:h=r.RUM19_CODE[("M",rel)][0 if ref in (base,source) else 1]
                    if (ref,rel)==bad_blob:h="0"*40
                    mode="120000" if (ref,rel)==bad_mode else "100644"
                    return f"{mode} blob {h}\t{rel}\n".encode() if h else b""
                raise AssertionError(args)
            with patch.object(r,"git",side_effect=git),patch.object(r,"RUM19_ROUTINE_NORMALIZED_SHA256",norm_digest):
                return r.reviewed_rum19_paths(prior,target,changes)
        expected=frozenset(p for _,p in r.RUM19_CODE)
        with self.assertRaisesRegex(ValueError,"non-append source change"):
            r.route_delta(delta)
        self.assertEqual(check(),expected)
        self.assertEqual(check(target=amended),expected)
        self.assertEqual(r.route_delta(delta,reviewed_rum19_paths=expected)[1][:2],(set(),set()))
        self.assertFalse(check(prior="d"*40))
        self.assertFalse(check(changes=delta+[("M",r.PUBLISHER_AUTH)]))
        self.assertFalse(check(changes=delta+[delta[0]]))
        for row in delta:
            self.assertFalse(check(changes=[v for v in delta if v!=row]))
            self.assertFalse(check(changes=[("D",row[1]) if v==row else v for v in delta]))
        for _,path in r.RUM19_CODE:
            for ref in (base,source,amended,head):
                self.assertFalse(check(bad_blob=(ref,path)))
                self.assertFalse(check(bad_mode=(ref,path)))
        for _,path in r.HTML19_JSON:
            for ref in (base,reset,source):
                self.assertFalse(check(bad_blob=(ref,path)))
                if ref!=reset:self.assertFalse(check(bad_mode=(ref,path)))
        for ref,path in ((base,routine),(source,routine),(amended,routine),(head,routine),
                         (base,test),(source,test),(amended,test),(head,test)):
            self.assertFalse(check(bad_mode=(ref,path)))
            if path==test or ref in (base,source):self.assertFalse(check(bad_blob=(ref,path)))
        for ref in (reset,source,amended,head):self.assertFalse(check(bad_parent=ref))
        for pair in ((base,reset),(reset,source),(base,source),(source,amended),(amended,head)):
            self.assertFalse(check(bad_diff=pair))
        self.assertFalse(check(payload=candidate+b"unreviewed=true"))
        self.assertFalse(check(payload=candidate+candidate))

    def test_append_and_no_change(self):
        self.assertEqual(r.classify_delta(self.delta)[:2],({self.s},{self.p}))
        self.assertEqual(r.classify_delta([]),(set(),set(),set()))

    def test_charta_articles_are_retained_templates(self):
        self.assertIn("zpravy/15122026-014.html", r.TEMPLATES)
        self.assertIn("news/15122026-014.html", r.TEMPLATES)
        self.assertIn("index.html", r.TEMPLATES)
    def test_no_overwrites_or_unbound_changes(self):
        for delta in [[("M",self.p)],[("D",self.p)],[("A",self.p)],[("M",r.DECEMBER)],
                      self.delta+[("M","scripts/publication_redaction.py")],
                      self.delta+[("A","web/unapproved.pdf")]]:
            with self.subTest(delta=delta),self.assertRaises(ValueError):
                r.classify_delta(delta)
    def test_reviewed_audit_only_updates_preserve_append_scope(self):
        delta=[("M",".release/evidence-lab-publication-authorization.json"),
               ("M",".github/workflows/pdf-audit-ledger-shadow.yml"),
               ("M","scripts/pdf_audit_engine_fingerprint.py"),
               ("M","scripts/pdf_audit_incremental.py"),
               ("A","scripts/pdf_final_audit_identity.py"),
               ("A","test/pdf-final-audit-identity.test.py"),
               ("M","scripts/audit-release-evidence-2026-11-13.py"),
               ("M","test/publication_redaction.test.py"),
               ("M","scripts/routine_publication.py"),
               ("M","ops/whole-tree-reuse/test_routine_publication.py")]
        self.assertEqual(r.classify_delta(delta)[:2],(set(),set()))
        self.assertEqual(r.classify_delta(delta+self.delta)[:2],({self.s},{self.p}))
        for invalid in [("M","scripts/publication_redaction.py"),
                        ("M","project-memory/private-redaction-policy-contract.json"),
                        ("M","scripts/other.py"),("A","scripts/unreviewed.py"),
                        ("D","scripts/pdf_audit_incremental.py"),("M",self.p)]:
            with self.subTest(invalid=invalid),self.assertRaises(ValueError):
                r.classify_delta(delta+[invalid])

    def test_exact_a10_diagnostic_code_successor_variants(self):
        variants=(r.A10_SAME_WORKER_CODE_DELTA,r.A10_SAME_WORKER_DIAGNOSTIC_DELTA,
                  r.A10_SAME_WORKER_DIAGNOSTIC_SUCCESSOR_DELTA)
        for variant in variants:
            with self.subTest(variant=variant):
                delta=list(variant)
                identities={path:(before,after) for (_,path),(before,after) in variant.items()}
                def fake_git(*args):
                    side,path=args[1],args[-1]
                    before,after=identities.get(path,(None,None))
                    blob=before if side=="base" else after
                    return ("100644 blob "+blob+"\t"+path+"\n").encode() if blob else b""
                with patch.object(r,"git",side_effect=fake_git):
                    self.assertEqual(r.reviewed_a10_same_worker_paths("base","head",delta),set(identities))
                    self.assertFalse(r.reviewed_a10_same_worker_paths("base","head",delta[:-1]))
                    path=next(iter(identities));before,after=identities[path]
                    identities[path]=(before,"0"*40)
                    self.assertFalse(r.reviewed_a10_same_worker_paths("base","head",delta))
        old=r.A10_SAME_WORKER_CODE_DELTA; new=r.A10_SAME_WORKER_DIAGNOSTIC_DELTA
        mixed=dict(old);first=next(iter(mixed));mixed[first]=new[first]
        def mixed_git(*args):
            (_, after)=next(v for k,v in mixed.items() if k[1]==args[-1])
            return ("100644 blob "+after+"\t"+args[-1]+"\n").encode() if args[1]=="head" else b""
        with patch.object(r,"git",side_effect=mixed_git):
            self.assertFalse(r.reviewed_a10_same_worker_paths("base","head",list(mixed)))

    def test_exact_a10_readonly_delta_and_normal_append(self):
        delta=list(r.A10_READONLY_DELTA)
        self.assertTrue(delta)
        def fake_git(*args):
            commit,rel=args[1],args[-1]
            before,after=next(v for k,v in r.A10_READONLY_DELTA.items() if k[1]==rel)
            blob=before if commit=="base" else after
            filemode="100755" if rel==r.A10_EXECUTABLE_WRAPPER else "100644"
            return (filemode+" blob "+blob+"\t"+rel+"\n").encode() if blob else b""
        with patch.object(r,"git",side_effect=fake_git):
            verified=r.reviewed_a10_readonly_paths("base","head",delta)
            self.assertEqual(verified,{rel for _,rel in delta})
            self.assertEqual(r.route_delta(delta,reviewed_a10_readonly_paths=verified)[1][:2],(set(),set()))
            self.assertEqual(r.route_delta(delta+self.delta,reviewed_a10_readonly_paths=verified)[1][:2],({self.s},{self.p}))
            self.assertFalse(r.reviewed_a10_readonly_paths("base","head",delta[:-1]))
        self.assertTrue(all(not p.startswith((".release/","web/","project-memory/")) for _,p in delta))
        for bad in [("M",self.p),("A","web/unapproved.pdf"),("M","project-memory/private-redaction-policy-contract.json"),("A",".release/cannainsider-source/a10-review.json")]:
            with self.subTest(bad=bad),self.assertRaises(ValueError):
                r.route_delta(delta+[bad],reviewed_a10_readonly_paths=verified)

    def test_a10_one_altered_blob_or_mode_never_accepted(self):
        delta=list(r.A10_READONLY_DELTA)
        def git_for_bad(bad,mode):
            def fake_git(*args):
                commit,rel=args[1],args[-1]
                before,after=next(v for k,v in r.A10_READONLY_DELTA.items() if k[1]==rel)
                blob=before if commit=="base" else after
                filemode="100755" if rel==r.A10_EXECUTABLE_WRAPPER else "100644"
                if rel==bad and commit=="head":
                    if mode: filemode="120000"
                    else: blob="0"*40
                return (filemode+" blob "+blob+"\t"+rel+"\n").encode() if blob else b""
            return fake_git
        for _,path in delta:
            for mode in (False,True):
                with self.subTest(path=path,mode=mode),patch.object(r,"git",side_effect=git_for_bad(path,mode)):
                    self.assertFalse(r.reviewed_a10_readonly_paths("base","head",delta))
        with self.assertRaises(ValueError):
            r.route_delta(delta)


    def test_a10_actual_legacy_base_and_combined_source_lineage_mode(self):
        # Authenticated full #368 021ce095… => #579 merge 1fe63b… delta:
        # exact #472 source 3057ebd7… / auth de9b2707…, #473 source
        # da7800c2… / auth 027a970b…, then the 17 A10 code paths.
        # Transaction authentication remains separate in verified_publisher_handoff;
        # this regression tests routing using precisely its covered source paths.
        source=[
            ('M', '.release/cannainsider-capsule-authorization.json'),
            ('M', '.release/cannainsider-public-capsule.json'),
            ('M', '.release/cannainsider-source/data/documents-2026.json'),
            ('D', '.release/cannainsider-source/documents/2026-11-07/2026-11-07-msp-podnet-5to248.pdf'),
            ('D', '.release/cannainsider-source/documents/2026-11-09/2026-11-09-msp-podnet-5to248.pdf'),
            ('D', '.release/cannainsider-source/documents/2026-11-11/2026-11-11-kpr-nsz-msp-pp-ncoz-spolecne-doplneni.pdf'),
            ('D', '.release/cannainsider-source/documents/2026-11-12/2026-11-12-ksz-ostrava-dohled-osz-olomouc.pdf'),
            ('D', '.release/cannainsider-source/documents/2026-11-12/2026-11-12-os-prostejov-st-11-2026-stiznost.pdf'),
            ('D', '.release/cannainsider-source/documents/2026-11-18/2026-11-18-cak-doplneni-sest-odmitnuti.pdf'),
            ('D', '.release/cannainsider-source/documents/2026-11-22/2026-11-22-cak-druhe-doplneni.pdf'),
            ('D', '.release/cannainsider-source/documents/2026-11-23/2026-11-23-us-pruvodni-dopis-9to315.pdf'),
            ('D', '.release/cannainsider-source/documents/2026-11-23/2026-11-23-us-pruvodni-dopis-9to316.pdf'),
            ('D', '.release/cannainsider-source/documents/2026-12-03/2026-12-03-msp-zadost-spisova-znacka.pdf'),
            ('D', '.release/cannainsider-source/documents/2026-12-12/2026-12-12-aliance-pravne-dukazni-inventura.pdf'),
            ('D', '.release/cannainsider-source/documents/2026-12-13/2026-12-13-pcr-doplneni-trestniho-podnetu-a-zadosti.pdf'),
            ('D', '.release/cannainsider-source/documents/2026-12-13/2026-12-13-pcr-gibs-spolecna-stiznost.pdf'),
            ('A', '.release/cannainsider-source/documents/2026-12-15/2026-12-15-ks-brno-29a93-spolecne-doplneni-part-01.pdf'),
            ('A', '.release/cannainsider-source/documents/2026-12-15/2026-12-15-ks-brno-29a93-spolecne-doplneni-part-02.pdf'),
            ('A', '.release/cannainsider-source/documents/2026-12-15/2026-12-15-ks-brno-29a93-spolecne-doplneni-part-03.pdf'),
            ('A', '.release/cannainsider-source/documents/2026-12-15/2026-12-15-ks-brno-29a93-spolecne-doplneni-part-04.pdf'),
            ('A', '.release/cannainsider-source/documents/2026-12-15/2026-12-15-ks-brno-29a93-spolecne-doplneni-part-05.pdf'),
            ('A', '.release/cannainsider-source/documents/2026-12-15/2026-12-15-ks-brno-29a93-spolecne-doplneni-part-06.pdf'),
        ]
        code=list(r.A10_READONLY_DELTA)+[("M","scripts/routine_publication.py")]
        full=source+code
        self.assertEqual(len(full),39)
        verified_source={path for _,path in source}
        def fake_git(*args):
            commit,rel=args[1],args[-1]
            before,after=next(v for k,v in r.A10_READONLY_DELTA.items() if k[1]==rel)
            blob=before if commit=="base" else after
            mode="100755" if rel==r.A10_EXECUTABLE_WRAPPER else "100644"
            return (mode+" blob "+blob+"\t"+rel+"\n").encode() if blob else b""
        with patch.object(r,"git",side_effect=fake_git):
            exact=r.reviewed_a10_readonly_paths("base","head",full)
            filtered=r.legacy_source_delta("base","head",full)
            self.assertEqual(exact,{rel for _,rel in r.A10_READONLY_DELTA})
            self.assertEqual(r.route_delta(filtered,verified_publisher_paths=verified_source,
                            reviewed_a10_readonly_paths=exact)[1][:2],(set(),set()))
            # The A10 route NEVER authenticates the unrelated source transfers.
            self.assertTrue(exact.isdisjoint(verified_source))
            with self.assertRaises(ValueError):
                r.route_delta(filtered,reviewed_a10_readonly_paths=exact)
            with self.assertRaises(ValueError):
                r.route_delta(filtered,verified_publisher_paths=verified_source-{source[0][1]},
                              reviewed_a10_readonly_paths=exact)
        # Reproduce the actual #579 mode drift (755 -> 644) and reject both
        # endpoint substitutions. Existing generic matcher still forbids 755.
        for endpoint in ("base","head"):
            def wrong_wrapper(*args):
                result=fake_git(*args)
                return result.replace(b"100755 blob ",b"100644 blob ",1) if args[1]==endpoint and args[-1]==r.A10_EXECUTABLE_WRAPPER else result
            with self.subTest(endpoint=endpoint),patch.object(r,"git",side_effect=wrong_wrapper):
                self.assertFalse(r.reviewed_a10_readonly_paths("base","head",full))
        ordinary=next(path for _,path in r.A10_READONLY_DELTA if path!=r.A10_EXECUTABLE_WRAPPER)
        def wrong_other(*args):
            result=fake_git(*args)
            return result.replace(b"100644 blob ",b"100755 blob ",1) if args[-1]==ordinary else result
        with patch.object(r,"git",side_effect=wrong_other):
            self.assertFalse(r.reviewed_a10_readonly_paths("base","head",full))

    def test_a10_policy_prepare_exact_successor_does_not_authorize_publication(self):
        # d21140a9 exact successful normal baseline, then narrow preparation
        # transport/diagnostics correction. No new proof-source exception.
        delta=list(r.A10_POLICY_PREPARE_DELTA)
        self.assertEqual(len(delta),3)
        def fake_git(*args):
            commit,rel=args[1],args[-1]
            before,after=next(v for k,v in r.A10_POLICY_PREPARE_DELTA.items() if k[1]==rel)
            return ("100644 blob "+(before if commit=="base" else after)+"\t"+rel+"\n").encode()
        with patch.object(r,"git",side_effect=fake_git):
            exact=r.reviewed_a10_policy_prepare_paths("base","head",delta)
            self.assertEqual(exact,{rel for _,rel in delta})
            full=delta+[("M","scripts/routine_publication.py")]
            self.assertEqual(r.route_delta(full,reviewed_a10_policy_prepare_paths=exact)[1][:2],(set(),set()))
            self.assertFalse(r.reviewed_a10_policy_prepare_paths("base","head",delta[:-1]))
            for invalid in [("M",self.p),("M","project-memory/private-redaction-policy-contract.json"),("A",".release/cannainsider-capsule-authorization.json")]:
                with self.subTest(invalid=invalid),self.assertRaises(ValueError):
                    r.route_delta(full+[invalid],reviewed_a10_policy_prepare_paths=exact)
        for _,target in delta:
            for replacement in ("100755","120000","0000000000000000000000000000000000000000"):
                def altered(*args):
                    value=fake_git(*args)
                    if args[1]=="head" and args[-1]==target:
                        if len(replacement)==6: return value.replace(b"100644",replacement.encode(),1)
                        return b"100644 blob "+replacement.encode()+b"\t"+target.encode()+b"\n"
                    return value
                with self.subTest(target=target,replacement=replacement),patch.object(r,"git",side_effect=altered):
                    self.assertFalse(r.reviewed_a10_policy_prepare_paths("base","head",delta))
        with self.assertRaises(ValueError):r.route_delta(delta)

    def test_mk69581_exact_six_path_successor_preserves_audit_and_rejects_changes(self):
        delta=list(r.MK69581_REVIEW_DELTA)
        self.assertEqual(len(delta),6)
        base=r.MK69581_REVIEW_BASE
        self.assertEqual(base,"97ab2c0195e0d051450a7134d3cb6fc442b33c86")
        def fake_git(*args):
            commit,rel=args[1],args[-1]
            before,after=next(v for k,v in r.MK69581_REVIEW_DELTA.items() if k[1]==rel)
            return ("100644 blob "+(before if commit==base else after)+"\t"+rel+"\n").encode()
        with patch.object(r,"git",side_effect=fake_git):
            exact=r.reviewed_mk69581_paths(base,"head",delta)
            self.assertEqual(exact,{rel for _,rel in delta})
            full=delta+[("M","scripts/routine_publication.py"),("M","ops/whole-tree-reuse/test_routine_publication.py")]
            self.assertEqual(r.route_delta(full,reviewed_mk69581_paths=exact)[1][:2],(set(),set()))
            self.assertFalse(r.reviewed_mk69581_paths(base,"head",delta[:-1]))
            self.assertFalse(r.reviewed_mk69581_paths("wrong-base","head",delta))
            self.assertFalse(r.reviewed_mk69581_paths(base,"head",delta[:-1]+[("A",delta[-1][1])]))
            for invalid in [("M",self.p),("M","project-memory/private-redaction-policy-contract.json"),("A",".release/cannainsider-capsule-authorization.json")]:
                with self.subTest(invalid=invalid),self.assertRaises(ValueError):
                    r.route_delta(full+[invalid],reviewed_mk69581_paths=exact)
        for _,target in delta:
            for endpoint in (base,"head"):
                for replacement in ("100755","120000","0000000000000000000000000000000000000000"):
                    def altered(*args):
                        value=fake_git(*args)
                        if args[1]==endpoint and args[-1]==target:
                            if len(replacement)==6:return value.replace(b"100644",replacement.encode(),1)
                            return b"100644 blob "+replacement.encode()+b"\t"+target.encode()+b"\n"
                        return value
                    with self.subTest(target=target,endpoint=endpoint,replacement=replacement),patch.object(r,"git",side_effect=altered):
                        self.assertFalse(r.reviewed_mk69581_paths(base,"head",delta))
        with self.assertRaises(ValueError):r.route_delta(delta)

    def test_mk_annex_mv144_joint_six_path_successor_preserves_audit_and_fails_closed(self):
        delta=list(r.MK_ANNEX_MV144_REVIEW_DELTA)
        self.assertEqual(len(delta),6)
        self.assertEqual(r.MK_ANNEX_MV144_REVIEW_BASES,{"4d69c18258b87bc95c5d27a961d60ab865e2bb54"})
        for base in r.MK_ANNEX_MV144_REVIEW_BASES:
            def fake_git(*args):
                commit,rel=args[1],args[-1]
                before,after=next(v for k,v in r.MK_ANNEX_MV144_REVIEW_DELTA.items() if k[1]==rel)
                return ("100644 blob "+(before if commit==base else after)+"\t"+rel+"\n").encode()
            with patch.object(r,"git",side_effect=fake_git):
                exact=r.reviewed_mk_annex_mv144_paths(base,"head",delta)
                self.assertEqual(exact,{rel for _,rel in delta})
                full=delta+[("M","scripts/routine_publication.py"),("M","ops/whole-tree-reuse/test_routine_publication.py")]
                self.assertEqual(r.route_delta(full,reviewed_mk_annex_mv144_paths=exact)[1][:2],(set(),set()))
                self.assertEqual(r.route_delta(full+self.delta,reviewed_mk_annex_mv144_paths=exact)[1][:2],({self.s},{self.p}))
                self.assertFalse(r.reviewed_mk_annex_mv144_paths(base,"head",delta[:-1]))
                self.assertFalse(r.reviewed_mk_annex_mv144_paths("wrong-base","head",delta))
                self.assertFalse(r.reviewed_mk_annex_mv144_paths(base,"head",delta[:-1]+[("A",delta[-1][1])]))
                for invalid in [("M",self.p),("M","project-memory/private-redaction-policy-contract.json"),("A",".release/cannainsider-capsule-authorization.json")]:
                    with self.subTest(invalid=invalid),self.assertRaises(ValueError):
                        r.route_delta(full+[invalid],reviewed_mk_annex_mv144_paths=exact)
            for _,target in delta:
                for endpoint in (base,"head"):
                    for replacement in ("100755","120000","0"*40):
                        def altered(*args):
                            value=fake_git(*args)
                            if args[1]==endpoint and args[-1]==target:
                                if len(replacement)==6:return value.replace(b"100644",replacement.encode(),1)
                                return b"100644 blob "+replacement.encode()+b"\t"+target.encode()+b"\n"
                            return value
                        with self.subTest(target=target,endpoint=endpoint,replacement=replacement),patch.object(r,"git",side_effect=altered):
                            self.assertFalse(r.reviewed_mk_annex_mv144_paths(base,"head",delta))
        with self.assertRaises(ValueError):r.route_delta(delta)

    def test_mk_annex_mv144_exact_retained_a10_baseline_only(self):
        base=r.MK_ANNEX_MV144_RETAINED_A10_BASE
        self.assertEqual(base,"8470b0cd07e744d1cf4edde7cad235c85b83e9a2")
        combined=r.MK_ANNEX_MV144_REVIEW_DELTA|r.MK_ANNEX_MV144_RETAINED_A10_AUTH_DELTA
        delta=list(combined)+[("M","scripts/routine_publication.py"),("M","ops/whole-tree-reuse/test_routine_publication.py")]
        inv=r.PUBLISHER_SOURCE+"a10-ready20.json"
        def exact(*args):
            revision,rel=args[1],args[-1]
            h=r.MK_ANNEX_MV144_RETAINED_A10_INVENTORY if rel==inv else next(pair[0 if revision==base else 1] for (_,path),pair in combined.items() if path==rel)
            return f"100644 blob {h}\t{rel}\n".encode()
        approved_paths={rel for _,rel in r.MK_ANNEX_MV144_REVIEW_DELTA}
        with patch.object(r,"git",side_effect=exact):
            paths=r.reviewed_mk_annex_mv144_paths(base,"head",delta)
            self.assertEqual(paths,approved_paths)
            # Classification never itself admits authorization/capsule paths:
            # normal verified_publisher_handoff is still independently needed.
            with self.assertRaises(ValueError):
                r.route_delta(delta,reviewed_mk_annex_mv144_paths=paths)
            self.assertEqual(r.route_delta(delta,reviewed_mk_annex_mv144_paths=paths,
                verified_publisher_paths=frozenset({r.PUBLISHER_AUTH,r.PUBLISHER_CAPSULE}))[1][:2],(set(),set()))
            self.assertFalse(r.reviewed_mk_annex_mv144_paths(base,"head",list(r.MK_ANNEX_MV144_REVIEW_DELTA)))
            self.assertFalse(r.reviewed_mk_annex_mv144_paths(base,"head",delta+[("M",inv)]))
            self.assertFalse(r.reviewed_mk_annex_mv144_paths("0"*40,"head",delta))
            for status,rel in combined:
                self.assertFalse(r.reviewed_mk_annex_mv144_paths(base,"head",[x for x in delta if x!=(status,rel)]))
            for bad in [("M",self.p),("M","project-memory/private-redaction-policy-contract.json"),("A",".release/unreviewed.json")]:
                with self.assertRaises(ValueError):
                    r.route_delta(delta+[bad],reviewed_mk_annex_mv144_paths=paths,verified_publisher_paths=frozenset({r.PUBLISHER_AUTH,r.PUBLISHER_CAPSULE}))
        for rel in {p for _,p in combined}|{inv}:
            for endpoint in (base,"head"):
                for invalid in (b"100755",b"120000",b"0"*40):
                    def changed(*args):
                        entry=exact(*args)
                        if args[1]==endpoint and args[-1]==rel:
                            if len(invalid)==6:return entry.replace(b"100644",invalid,1)
                            return b"100644 blob "+invalid+b"\t"+rel.encode()+b"\n"
                        return entry
                    with self.subTest(path=rel,endpoint=endpoint,invalid=invalid),patch.object(r,"git",side_effect=changed):
                        self.assertFalse(r.reviewed_mk_annex_mv144_paths(base,"head",delta))

    def test_exact_joint_a10_a11_technical_successor_only(self):
        base=r.A10_A11_SHARED_TECHNICAL_BASE; head="f"*40
        pairs=r.A10_A11_SHARED_TECHNICAL_DELTA;source=r.A10_A11_SHARED_504_SOURCE_DELTA;all_pins=pairs|source
        self.assertEqual(len(pairs),16);self.assertEqual(len(source),11)
        covered=frozenset(rel for _,rel in source)
        delta=list(all_pins)+list(r.A10_A11_SHARED_AUDIT_FILES)
        def exact(*args):
            revision,rel=args[1],args[-1]
            h=next(pair[0 if revision==base else 1] for (_,path),pair in all_pins.items() if path==rel)
            return f"100644 blob {h}\t{rel}\n".encode() if h else b""
        with patch.object(r,"git",side_effect=exact):
            pins=r.reviewed_a10_a11_joint_paths(base,head,delta,covered)
            self.assertEqual(pins,{rel for _,rel in pairs})
            self.assertEqual(r.route_delta(delta,verified_publisher_paths=pins|covered)[1][:2],(set(),set()))
            self.assertFalse(r.reviewed_a10_a11_joint_paths(base,head,delta))
            self.assertFalse(r.reviewed_a10_a11_joint_paths(base,head,delta,covered|{"unexpected"}))
            for k in delta:
                self.assertFalse(r.reviewed_a10_a11_joint_paths(base,head,[x for x in delta if x!=k],covered))
            for extra in [("M",self.p),("A",".release/cannainsider-source/unreviewed.json"),("A","web/explorer/extra.js"),delta[0]]:
                self.assertFalse(r.reviewed_a10_a11_joint_paths(base,head,delta+[extra],covered))
            self.assertFalse(r.reviewed_a10_a11_joint_paths("0"*40,head,delta,covered))
        for _,rel in all_pins:
            for endpoint in (base,head):
                def wrong(*args):
                    if args[1]==endpoint and args[-1]==rel:return b"100755 blob "+b"0"*40+b"\t"+rel.encode()+b"\n"
                    return exact(*args)
                with self.subTest(path=rel,endpoint=endpoint),patch.object(r,"git",side_effect=wrong):
                    self.assertFalse(r.reviewed_a10_a11_joint_paths(base,head,delta,covered))

    def test_a10_generated_fixture_only_exact_verified_predecessor_and_blobs(self):
        base=r.A10_GENERATED_FIXTURE_BASE;head="f"*40
        pairs=r.A10_GENERATED_FIXTURE_DELTA
        delta=list(pairs)+list(r.A10_GENERATED_FIXTURE_AUDIT_FILES)
        def exact(*args):
            revision,rel=args[1],args[-1]
            h=next(pair[0 if revision==base else 1] for (_,path),pair in pairs.items() if path==rel)
            return f"100644 blob {h}\t{rel}\n".encode()
        with patch.object(r,"git",side_effect=exact):
            paths=r.reviewed_a10_generated_fixture_paths(base,head,delta)
            self.assertEqual(paths,{rel for _,rel in pairs})
            self.assertEqual(r.route_delta(delta,verified_publisher_paths=paths)[1][:2],(set(),set()))
            self.assertFalse(r.reviewed_a10_generated_fixture_paths("a"*40,head,delta))
            self.assertFalse(r.reviewed_a10_generated_fixture_paths(base,"bad",delta))
            for k in delta:
                self.assertFalse(r.reviewed_a10_generated_fixture_paths(base,head,[x for x in delta if x!=k]))
            for extra in [("M",self.p),("M",".release/cannainsider-public-capsule.json"),delta[0]]:
                self.assertFalse(r.reviewed_a10_generated_fixture_paths(base,head,delta+[extra]))
        for _,rel in pairs:
            for endpoint in (base,head):
                def wrong(*args):
                    if args[1]==endpoint and args[-1]==rel:return b"100755 blob "+b"0"*40+b"\t"+rel.encode()+b"\n"
                    return exact(*args)
                with self.subTest(path=rel,endpoint=endpoint),patch.object(r,"git",side_effect=wrong):
                    self.assertFalse(r.reviewed_a10_generated_fixture_paths(base,head,delta))

    def test_exact_p1_stage2_scope_requires_authenticated_a10_and_all_endpoints(self):
        base=r.P1_STAGE2_BASE;head="f"*40
        pairs=r.P1_STAGE2_CODE_DELTA|r.P1_STAGE2_A10_SOURCE_DELTA
        covered=frozenset(rel for _,rel in r.P1_STAGE2_A10_SOURCE_DELTA)
        delta=list(pairs)+list(r.P1_STAGE2_AUDIT_FILES)
        self.assertEqual(len(delta),8)
        def exact(*args):
            revision,rel=args[1],args[-1]
            h=next(pair[0 if revision==base else 1] for (_,path),pair in pairs.items() if path==rel)
            return f"100644 blob {h}\t{rel}\n".encode() if h else b""
        with patch.object(r,"git",side_effect=exact):
            paths=r.reviewed_p1_stage2_paths(base,head,delta,covered)
            self.assertEqual(paths,{rel for _,rel in r.P1_STAGE2_CODE_DELTA})
            self.assertEqual(r.route_delta(delta,verified_publisher_paths=paths|covered)[1][:2],(set(),set()))
            self.assertFalse(r.reviewed_p1_stage2_paths(base,head,delta))
            self.assertFalse(r.reviewed_p1_stage2_paths(base,head,delta,covered|{"unexpected"}))
            for missing in covered:
                self.assertFalse(r.reviewed_p1_stage2_paths(base,head,delta,covered-{missing}))
            self.assertFalse(r.reviewed_p1_stage2_paths("a"*40,head,delta,covered))
            self.assertFalse(r.reviewed_p1_stage2_paths(base,"bad",delta,covered))
            for k in delta:
                self.assertFalse(r.reviewed_p1_stage2_paths(base,head,[x for x in delta if x!=k],covered))
            for extra in [("M",self.p),("A",".release/cannainsider-source/unreviewed.json"),delta[0]]:
                self.assertFalse(r.reviewed_p1_stage2_paths(base,head,delta+[extra],covered))
        for _,rel in pairs:
            for endpoint in (base,head):
                for invalid in (b"100755",b"0"*40):
                    def wrong(*args):
                        if args[1]==endpoint and args[-1]==rel:
                            if len(invalid)==6:return b"100755 blob "+b"1"*40+b"\t"+rel.encode()+b"\n"
                            return b"100644 blob "+invalid+b"\t"+rel.encode()+b"\n"
                        return exact(*args)
                    with self.subTest(path=rel,endpoint=endpoint,invalid=invalid),patch.object(r,"git",side_effect=wrong):
                        self.assertFalse(r.reviewed_p1_stage2_paths(base,head,delta,covered))

    def test_exact_p1_cumulative_reviewed_six_path_transition(self):
        base=r.MK_ANNEX_MV144_RETAINED_A10_BASE
        self.assertEqual(len(r.P1_EXACT_REVIEW_DELTA),6)
        self.assertEqual(r.P1_EXACT_REVIEW_BASES,{base,"e45d188c49e3f2b6643446a54974c703889c6487"})
        combined=r.MK_ANNEX_MV144_REVIEW_DELTA|r.MK_ANNEX_MV144_RETAINED_A10_AUTH_DELTA|r.P1_EXACT_REVIEW_DELTA
        delta=list(combined)+[("M","scripts/routine_publication.py"),("M","ops/whole-tree-reuse/test_routine_publication.py")]
        inv=r.PUBLISHER_SOURCE+"a10-ready20.json"
        def exact(*args):
            revision,rel=args[1],args[-1]
            h=r.MK_ANNEX_MV144_RETAINED_A10_INVENTORY if rel==inv else next(pair[0 if revision==base else 1] for (_,path),pair in combined.items() if path==rel)
            return f"100644 blob {h}\t{rel}\n".encode() if h else b""
        with patch.object(r,"git",side_effect=exact):
            p1=r.reviewed_p1_exact_paths(base,"head",delta)
            mk=r.reviewed_mk_annex_mv144_paths(base,"head",delta)
            self.assertEqual(p1,{rel for _,rel in r.P1_EXACT_REVIEW_DELTA})
            self.assertEqual(mk,{rel for _,rel in r.MK_ANNEX_MV144_REVIEW_DELTA})
            # Actual classifier computes all six P1 endpoints BEFORE the
            # existing two cloud-only paths are filtered; their presence is
            # mandatory for the new narrowly reviewed classification.
            retained=r.legacy_source_delta(base,"head",delta)
            self.assertEqual(len(retained),len(delta)-2)
            self.assertEqual(r.route_delta(retained,
                reviewed_mk_annex_mv144_paths=mk,reviewed_p1_exact_paths=p1,
                verified_publisher_paths=frozenset({r.PUBLISHER_AUTH,r.PUBLISHER_CAPSULE}))[1][:2],(set(),set()))
            with self.assertRaises(ValueError):
                r.route_delta(retained,reviewed_mk_annex_mv144_paths=mk,
                    verified_publisher_paths=frozenset({r.PUBLISHER_AUTH,r.PUBLISHER_CAPSULE}))
            with self.assertRaises(ValueError):
                r.route_delta(retained,reviewed_p1_exact_paths=p1,reviewed_mk_annex_mv144_paths=mk)
            for k in r.P1_EXACT_REVIEW_DELTA:
                self.assertFalse(r.reviewed_p1_exact_paths(base,"head",[x for x in delta if x!=k]))
            self.assertFalse(r.reviewed_p1_exact_paths("unknown","head",delta))
            for bad in [("M",self.p),("M","project-memory/private-redaction-policy-contract.json"),("A",".release/unreviewed.json")]:
                with self.assertRaises(ValueError):
                    r.route_delta(retained+[bad],reviewed_p1_exact_paths=p1,reviewed_mk_annex_mv144_paths=mk,
                        verified_publisher_paths=frozenset({r.PUBLISHER_AUTH,r.PUBLISHER_CAPSULE}))
        for _,rel in r.P1_EXACT_REVIEW_DELTA:
            for endpoint in (base,"head"):
                for invalid in (b"100755",b"120000",b"0"*40):
                    def changed(*args):
                        entry=exact(*args)
                        if args[1]==endpoint and args[-1]==rel:
                            if not entry:return b"100644 blob "+b"0"*40+b"\t"+rel.encode()+b"\n"
                            if len(invalid)==6:return entry.replace(b"100644",invalid,1)
                            return b"100644 blob "+invalid+b"\t"+rel.encode()+b"\n"
                        return entry
                    with self.subTest(path=rel,endpoint=endpoint,invalid=invalid),patch.object(r,"git",side_effect=changed):
                        self.assertFalse(r.reviewed_p1_exact_paths(base,"head",delta))

    def test_publisher_technical_boundary(self):
        delta=list(r.PUBLISHER_TECHNICAL_DELTA)
        def fake_git(*args):
            commit,rel=args[1],args[-1]
            before,after=next(v for k,v in r.PUBLISHER_TECHNICAL_DELTA.items() if k[1]==rel)
            blob=before if commit=="base" else after
            return ("100644 blob "+blob+"\t"+rel+"\n").encode() if blob else b""
        with patch.object(r,"git",side_effect=fake_git):
            verified=r.reviewed_publisher_technical_paths("base","head",delta)
            self.assertEqual(verified,{rel for _,rel in delta})
            self.assertEqual(r.classify_delta(delta,verified_publisher_paths=verified)[:2],(set(),set()))
            with self.assertRaises(ValueError):
                r.classify_delta(delta+[("M",self.p)],verified_publisher_paths=verified)
        with patch.object(r,"git",return_value=b"unexpected"):
            self.assertFalse(r.reviewed_publisher_technical_paths("base","head",delta))

    def test_charta_exact_merged_navigation_and_authority_regression(self):
        delta=list(r.CHARTA_NAV_DELTA)
        authority=list(r.AUTHORITY_REGRESSION_DELTA)
        mapping=r.CHARTA_NAV_DELTA | r.AUTHORITY_REGRESSION_DELTA
        def fake_git(*args):
            commit,rel=args[1],args[-1]
            before,after=next(v for k,v in mapping.items() if k[1]==rel)
            return ("100644 blob "+(before if commit=="base" else after)+"\t"+rel+"\n").encode()
        with patch.object(r,"git",side_effect=fake_git):
            paths=r.reviewed_charta_paths("base","head",delta)
            self.assertEqual(paths,{rel for _,rel in delta})
            auth=r.reviewed_publisher_technical_paths("base","head",authority)
            self.assertEqual(auth,{rel for _,rel in authority})
            result=r.classify_delta(delta+authority,verified_publisher_paths=paths|auth)
            self.assertEqual(result[:2],(set(),set()))
            self.assertEqual(set(r.projection_assets(result[2])),{rel[4:] for _,rel in delta})
            self.assertFalse(r.reviewed_charta_paths("base","head",delta[:-1]))
            with self.assertRaises(ValueError):r.classify_delta(delta[:-1])
            with self.assertRaises(ValueError):r.classify_delta(delta+authority+[("M",self.p)],verified_publisher_paths=paths|auth)
        with patch.object(r,"git",return_value=b"unexpected"):
            self.assertFalse(r.reviewed_charta_paths("base","head",delta))
            self.assertFalse(r.reviewed_publisher_technical_paths("base","head",authority))
        with self.assertRaises(ValueError):r.projection_assets({delta[0][1]})

    def test_charta_layout_exact_pair_and_cumulative_scope(self):
        for mapping in (r.CHARTA_LAYOUT_DELTA,r.CHARTA_NAV_LAYOUT_DELTA):
            delta=list(mapping)
            def fake_git(*args):
                commit,rel=args[1],args[-1]
                before,after=next(v for k,v in mapping.items() if k[1]==rel)
                return ("100644 blob "+(before if commit=="base" else after)+"\t"+rel+"\n").encode()
            with patch.object(r,"git",side_effect=fake_git):
                paths=r.reviewed_charta_paths("base","head",delta)
                self.assertEqual(paths,{rel for _,rel in delta})
                self.assertFalse(r.reviewed_charta_paths("base","head",delta[:-1]))
                self.assertEqual(set(r.projection_assets(paths)),{p[4:] for p in paths})
            with patch.object(r,"git",return_value=b"unexpected"):
                self.assertFalse(r.reviewed_charta_paths("base","head",delta))

    def test_charta_graphics_preserve_exact_original_source(self):
        # Reviewed #510 layout bytes are stable; HEAD may add approved navigation.
        anchor="4aedd2bd106d08bd3bf49c734077208d407b52b5"
        fixture=os.environ.get("CHARTA_LAYOUT_FIXTURE")
        for rel in r.CHARTA_ARTICLES:
            historical=((Path(fixture)/"web"/rel).read_bytes() if fixture
                        else r.git("show",anchor+":web/"+rel))
            marker=b"\n/* Charter 77: presentation only; the transcript is never rewritten. */"
            self.assertEqual(historical.count(marker),1)
            start=historical.index(marker)
            finish=historical.index(b"</style>",start)
            old=historical[:start]+historical[finish:]
            def blob(data):
                return hashlib.sha1(b"blob "+str(len(data)).encode()+b"\x00"+data).hexdigest()
            before,after=r.CHARTA_LAYOUT_DELTA[("M","web/"+rel)]
            self.assertEqual(blob(old),before)
            self.assertEqual(blob(historical),after)

            def transcript(article):
                opening=b'<div class="article-body document-transcript"><pre>'
                closing=b"</pre>"
                self.assertEqual(article.count(opening),1)
                self.assertEqual(article.count(b"<pre>"),1)
                self.assertEqual(article.count(closing),1)
                lo=article.index(opening)+len(opening)
                hi=article.index(closing,lo)
                self.assertGreater(hi,lo)
                return article[lo:hi]
            current=r.git("show","HEAD:web/"+rel)
            self.assertEqual(transcript(current),transcript(historical),rel+" author transcript changed")

    def test_charta_generated_projection_keeps_author_and_navigation(self):
        with tempfile.TemporaryDirectory() as work:
            root=Path(work)
            templates={rel:(r.ROOT/"web"/rel).read_bytes() for rel in
                       (*r.CHARTA_ARTICLES,*r.CHARTA_GENERATED,"index.html","news-feed.js")}
            assets=tuple(set(r.CHARTA_ARTICLES)|set(r.CHARTA_GENERATED)|{"news-feed.js"})
            for rel,data in templates.items():
                target=root/rel
                target.parent.mkdir(parents=True,exist_ok=True)
                target.write_bytes(data)
            r.verify_projection_assets(root,templates,assets)
            for rel in r.CHARTA_ARTICLES:
                p=root/rel
                if r.CHARTA_TRANSLATE not in p.read_bytes():
                    p.write_bytes(p.read_bytes().replace(b"</body>",r.CHARTA_TRANSLATE+b"</body>"))
            for rel,prefix in (("index.html","zpravy"),("en.html","news")):
                (root/rel).write_bytes(b'<a data-nav-current-article href="'+prefix.encode()+b'/15122026-014.html">Latest</a>')
            # Generated unrelated material may legitimately change, exact
            # Charter archive cards and immutable source assets may not.
            p=root/"news/index.html"
            p.write_bytes(p.read_bytes()+b"<!-- generated -->")
            r.verify_projection_assets(root,templates,assets,built=True)
            for rel,mutation in (
                (r.CHARTA_ARTICLES[0],lambda b:b.replace(b"<pre>",b"<pre>tampered",1)),
                (r.CHARTA_ARTICLES[1],lambda b:b.replace(b"</style>",b"body{} </style>",1)),
                ("en.html",lambda b:b.replace(b"15122026",b"11092026")),
                ("news/index.html",lambda b:b.replace(b"REPORT 15122026-014",b"REPORT 15122026-999")),
                ("news-feed.js",lambda b:b+b"\n// unexpected"),
            ):
                p=root/rel
                original=p.read_bytes()
                p.write_bytes(mutation(original))
                with self.subTest(rel=rel),self.assertRaises(ValueError):
                    r.verify_projection_assets(root,templates,assets,built=True)
                p.write_bytes(original)

    def test_web_only_readback_migration_is_exact_paired(self):
        mapping=r.WEB_ONLY_READBACK_DELTA
        delta=list(mapping)
        def fake_git(*args):
            commit,rel=args[1],args[-1]
            before,after=next(v for key,v in mapping.items() if key[1]==rel)
            return ("100644 blob "+(before if commit=="base" else after)+"\t"+rel+"\n").encode()
        with patch.object(r,"git",side_effect=fake_git):
            self.assertEqual(r.reviewed_publisher_technical_paths("base","head",delta),{rel for _,rel in delta})
            self.assertFalse(r.reviewed_publisher_technical_paths("base","head",delta[:-1]))
        with patch.object(r,"git",return_value=b"unexpected"):
            self.assertFalse(r.reviewed_publisher_technical_paths("base","head",delta))

    def test_exact_reviewed_capsule_contract_blobs(self):
        delta=[("M",rel) for rel in r.CAPSULE_REVIEWED_BLOBS]
        def fake_git(*args):
            commit,rel=args[1],args[-1]
            before,after=r.CAPSULE_REVIEWED_BLOBS[rel]
            blob=sorted(before)[0] if commit=="base" else after
            return ("100644 blob "+blob+"\t"+rel+"\n").encode()
        with patch.object(r,"git",side_effect=fake_git):
            verified=r.reviewed_capsule_paths("base","head",delta)
            self.assertEqual(verified,{rel for _,rel in delta})
            self.assertEqual(r.classify_delta(delta,verified_publisher_paths=verified)[:2],(set(),set()))
        with patch.object(r,"git",return_value=b"unexpected"):
            self.assertFalse(r.reviewed_capsule_paths("base","head",delta))

    def publisher_transaction_fixture(self):
        source="b"*40;auth="f"*40;base="a"*40;head="c"*40
        pdfs=(b"%PDF-1.4 fixture one",b"%PDF-1.4 fixture two",b"%PDF-1.4 fixture three")
        docs=[{"id":f"doc-new-{i}","pdf":f"documents/new-{i}.pdf",
               "sha256":hashlib.sha256(data).hexdigest(),"size":len(data)}
              for i,data in enumerate(pdfs,1)]
        cap={"schema_version":1,"source_sha":source,"prior_release_sha":"d"*40,
             "prior_worker_version":"12345678-1234-1234-1234-123456789abc","documents":docs}
        raw=json.dumps(cap,separators=(",",":")).encode()
        authorization=json.dumps({"schema_version":1,"authorization_scope":"publish-cannainsider-capsule",
            "authorized":True,"authorized_target_sha":source,
            "capsule_sha256":hashlib.sha256(raw).hexdigest()},separators=(",",":")).encode()
        registry={"documents":[{"id":d["id"],"user_title":f"New {i}","title_en":f"New {i}","public":{
            "pdf":d["pdf"],"sha256":d["sha256"],"source_public_size_bytes":d["size"],
            "verification_status":"published","approval_receipt":"approved"}} for i,d in enumerate(docs,1)]}
        source_delta=[("M",r.PUBLISHER_SOURCE+"data/documents-2026.json")]+[
            ("A",r.PUBLISHER_SOURCE+d["pdf"]) for d in docs]
        auth_delta=[("M",r.PUBLISHER_AUTH),("M",r.PUBLISHER_CAPSULE)]
        combined=source_delta+auth_delta+list(r.WEB_ONLY_INFRA_DELTA)+[
            ("M","scripts/routine_publication.py"),
            ("M","ops/whole-tree-reuse/test_routine_publication.py")]
        def fake_git(*args):
            if args[:3]==("rev-list","--reverse","--topo-order"):
                return (source+"\n"+auth+"\n").encode()
            if args[:3]==("rev-list","--parents","-n"):
                commit=args[3]
                return f"{commit} {base if commit==source else source}\n".encode()
            if args[:3]==("diff","--name-status","-z"):
                after=args[-1];delta=source_delta if after==source else auth_delta
                return b"\0".join(x for s,p in delta for x in (s.encode(),p.encode()))+b"\0"
            if args[0]=="show":
                spec=args[1]
                if spec==auth+":"+r.PUBLISHER_CAPSULE:return raw
                if spec==auth+":"+r.PUBLISHER_AUTH:return authorization
                if spec==source+":"+r.PUBLISHER_SOURCE+"data/documents-2026.json":
                    return json.dumps(registry).encode()
                for d,data in zip(docs,pdfs):
                    if spec==source+":"+r.PUBLISHER_SOURCE+d["pdf"]:return data
            if args[:3]==("ls-tree","-r","--name-only"):
                paths=[r.PUBLISHER_SOURCE+"data/documents-2026.json"]+[
                    r.PUBLISHER_SOURCE+d["pdf"] for d in docs]
                return ("\n".join(paths)+"\n").encode()
            raise AssertionError(args)
        sample=fake_git("diff","--name-status","-z","--no-renames",base,source).split(b"\0")
        self.assertEqual(sample[-1],b"")
        self.assertEqual(len(sample)%2,1)
        return base,head,combined,fake_git

    def test_real_twelve_path_parallel_handoff_and_web_migration(self):
        base,head,delta,fake_git=self.publisher_transaction_fixture()
        self.assertEqual(len(delta),12)  # 6 transaction + 4 web + 2 audit paths
        with patch.object(r,"git",side_effect=fake_git):
            verified=r.verified_publisher_handoff(base,head,delta)
        self.assertEqual(len(verified),6)
        self.assertEqual(r.route_delta(delta,verified_publisher_paths=verified,reviewed_web_only_infra=True)[1][:2],(set(),set()))
        with self.assertRaises(ValueError): r.route_delta(delta,reviewed_web_only_infra=True)

    def test_publisher_handoff_rejects_unverified_release_path(self):
        base,head,delta,fake_git=self.publisher_transaction_fixture()
        with patch.object(r,"git",side_effect=fake_git): verified=r.verified_publisher_handoff(base,head,delta)
        for extra in [("A",".release/cannainsider-source/documents/unknown.pdf"),("M",".release/unrelated.json"),("M","web/index.html")]:
            with self.assertRaises(ValueError): r.route_delta(delta+[extra],verified_publisher_paths=verified,reviewed_web_only_infra=True)

    def test_exact_a10_source_auth_is_known_metadata_only_handoff(self):
        a=r.import_at("a10_exact_test",r.ROOT/"cannainsider3/a10-same-worker-transaction.py")
        ledger=(r.ROOT/a.LEDGER_PATH).read_bytes();typed=a.reviewed_inventory(ledger)
        base,source,auth="1"*40,"2"*40,"3"*40
        inventory=a.enc({"schema_version":1,a.KIND:typed})
        cap=a.enc({"schema_version":1,"source_sha":source,"prior_release_sha":a.PRIOR_REV,
                   "prior_worker_version":a.WORKER,"documents":[],a.KIND:typed})
        approval=a.enc({"schema_version":1,"authorization_scope":a.contract.SCOPE,"authorized":True,
                        "authorized_target_sha":source,"capsule_sha256":a.sha(cap)})
        source_delta=[("A",a.INVENTORY_PATH)]
        auth_delta=[("M",r.PUBLISHER_AUTH),("M",r.PUBLISHER_CAPSULE)]
        def fixture(extra=False,tamper=False,symlink=False):
            def fake_git(*args):
                if args[:2]==("rev-list","--reverse"):return (source+"\n"+auth+"\n").encode()
                if args[:4]==("rev-list","--parents","-n","1"):
                    commit=args[-1];return (commit+" "+(base if commit==source else source)+"\n").encode()
                if args[:3]==("diff","--name-status","-z"):
                    changes=(source_delta+([("A",r.PUBLISHER_SOURCE+"extra.pdf")] if extra else [])) if args[-1]==source else auth_delta
                    return b"\0".join(x for tag,path in changes for x in (tag.encode(),path.encode()))+b"\0"
                if args[0]=="show":
                    values={source+":"+a.LEDGER_PATH:ledger,source+":"+a.INVENTORY_PATH:(b"{}" if tamper else inventory),
                            auth+":"+r.PUBLISHER_CAPSULE:cap,auth+":"+r.PUBLISHER_AUTH:approval}
                    return values[args[1]]
                if args[0]=="ls-tree":
                    return (("120000" if symlink else "100644")+" blob "+"a"*40+"\t"+args[-1]+"\n").encode()
                raise AssertionError(args)
            return fake_git
        combined=source_delta+auth_delta
        with patch.object(r,"git",side_effect=fixture()):
            verified=r.verified_publisher_handoff(base,auth,combined)
            self.assertEqual(verified,{p for _,p in combined})
            self.assertEqual(r.route_delta(combined,verified_publisher_paths=verified)[1][:2],(set(),set()))
        for kw in ({"extra":True},{"tamper":True},{"symlink":True}):
            with self.subTest(kw=kw),patch.object(r,"git",side_effect=fixture(**kw)),self.assertRaises(ValueError):
                r.verified_publisher_handoff(base,auth,combined)
        with self.assertRaises(ValueError):r.route_delta(combined)

    def test_exact_a10_worker_source_and_authorization_handoff(self):
        import types
        a=r.import_at("a10_worker_routine_test",r.ROOT/"cannainsider3/a10-same-worker-transaction.py")
        transport=r.import_at("a10_worker_transport_test",r.ROOT/"cannainsider3/a10-transport-contract.py")
        ledger=(r.ROOT/a.LEDGER_PATH).read_bytes()
        manifest=transport.stable({"documents":[{"synthetic_id":i} for i in range(transport.MANIFEST_COUNT)]})[:-1]+b"\n}\n"
        base,source,auth="1"*40,"2"*40,"3"*40
        with patch.object(transport,"PRIOR_MANIFEST_SHA",transport.sha(manifest)):
            proof=transport.stable({"status":"a10_worker_review_verified","run_id":42,"run_attempt":1,"runtime_builder_sha":base,
                "prior_overlay_sha256":"a"*64,"target_runtime_module_sha256":"b"*64,"prior_manifest_sha256":transport.sha(manifest),
                "target_manifest_sha256":transport.sha(transport.successor_manifest(manifest)),"prior_worker_version":transport.WORKER,
                "prior_runtime_module_sha256":transport.MODULE_SHA,"prior_snapshot_sha256":transport.PRIOR_SNAPSHOT,"target_snapshot_sha256":transport.TARGET_SNAPSHOT,
                "canonical_sha256":transport.TARGET_PUBLIC_SHA["canonical"],"registry_sha256":transport.TARGET_PUBLIC_SHA["api"],"slalom_sha256":transport.TARGET_PUBLIC_SHA["slalom"],
                "verified_existing_public_pdf_gets":40,"production_authority":False,"worker_writes":0,"r2_writes":0,"pdf_writes":0})
            scope=transport.reviewed_scope(ledger,manifest,base,proof)
            inventory=transport.stable({"schema_version":1,transport.KIND:scope})
            cap=transport.stable({"schema_version":1,"source_sha":source,"prior_release_sha":transport.PRIOR_REV,"prior_worker_version":transport.WORKER,"documents":[],transport.KIND:scope})
            approval=transport.stable({"schema_version":1,"authorization_scope":a.contract.SCOPE,"authorized":True,"authorized_target_sha":source,"capsule_sha256":a.sha(cap)})
            source_delta=[("A",transport.INVENTORY_PATH)];auth_delta=[("M",r.PUBLISHER_AUTH),("M",r.PUBLISHER_CAPSULE)]
            def fixture(extra=False,symlink=False,badproof=False,badjob=False,auth_only=False,source_only=False):
                def fake_git(*args):
                    if args[:2]==("rev-list","--reverse"):
                        return ((source+"\n" if not auth_only else "")+(auth+"\n" if not source_only else "")).encode()
                    if args[:4]==("rev-list","--parents","-n","1"):
                        c=args[-1];return (c+" "+(base if c==source else source)+"\n").encode()
                    if args[:3]==("diff","--name-status","-z"):
                        changes=(source_delta+([("A",r.PUBLISHER_SOURCE+"extra.pdf")] if extra else [])) if args[-1]==source else auth_delta
                        return b"\0".join(v for tag,path in changes for v in (tag.encode(),path.encode()))+b"\0"
                    if args[0]=="show":
                        values={source+":"+transport.INVENTORY_PATH:inventory,source+":"+a.LEDGER_PATH:ledger,base+":"+a.LEDGER_PATH:ledger,
                                auth+":"+r.PUBLISHER_CAPSULE:cap,auth+":"+r.PUBLISHER_AUTH:approval}
                        return values[args[1]]
                    if args[0]=="ls-tree":
                        return (("120000" if symlink else "100644")+" blob "+"a"*40+"\t"+args[-1]+"\n").encode()
                    raise AssertionError(args)
                sync=types.SimpleNamespace(run_checked=lambda *x:{"head_sha":base,"event":"workflow_dispatch","run_attempt":1},
                    api=lambda _:{"total_count":1,"jobs":[{"name":"a11-protected-review","conclusion":"success","steps":[{"name":"wrong" if badjob else "Exact A10 Worker protected read-only review and bundle build","conclusion":"success"}]}]},
                    trusted_artifact=lambda run,name,file:(b"bad" if badproof else proof) if file=="proof.json" else inventory)
                original=r.import_at
                def imports(name,path):
                    if name=="a10_transport_review":return transport
                    if name=="a10_protected_artifact_reader":return sync
                    return original(name,path)
                comparison=auth_delta if auth_only else source_delta if source_only else source_delta+auth_delta
                with patch.object(r,"git",side_effect=fake_git),patch.object(r,"import_at",side_effect=imports),patch.object(transport,"a10_module",return_value=a),patch.object(transport,"protected_prior",return_value=({},manifest)):
                    return r.verified_publisher_handoff(source if auth_only else base,source if source_only else auth,comparison)
            self.assertEqual(fixture(),{p for _,p in source_delta+auth_delta})
            self.assertEqual(fixture(auth_only=True),{p for _,p in auth_delta})
            self.assertEqual(fixture(source_only=True),{p for _,p in source_delta})
            for kw in ({"extra":True},{"symlink":True},{"badproof":True},{"badjob":True}):
                with self.subTest(kw=kw),self.assertRaises(ValueError):fixture(**kw)

    def test_exact_protected_a11_lineage_admits_only_all_37_regular_paths(self):
        from types import SimpleNamespace
        from unittest.mock import patch
        baseline,retained,builder,auth=(r.A11_LINEAGE_BASE,r.A11_LINEAGE_RETAINED,
            r.A11_LINEAGE_BUILDER,r.A11_LINEAGE_AUTH)
        head="f"*40
        first=r.A11_LINEAGE_INITIAL_AUTH; branch=r.A11_LINEAGE_FIX_BRANCH
        deltas={after:pins for before,after,pins in r.A11_LINEAGE_TRANSITIONS}; deltas[branch]=r.A11_LINEAGE_FIX_DELTA
        parents={after:before for before,after,pins in r.A11_LINEAGE_TRANSITIONS}; parents[branch]=first
        cap={"source_sha":builder,"documents":[],"prior_release_sha":"a"*40,"prior_worker_version":"11111111-2222-3333-4444-555555555555","a11_combined_metadata_v1":{
            "protected_review_run":r.A11_LINEAGE_REVIEW_RUN,"target_builder_sha":builder,
            "prior_receipt_run":r.A11_LINEAGE_PRIOR_RECEIPT_RUN,
            "prior_receipt_sha256":None,"prior_module_sha256":"a"*64,"prior_snapshot_sha256":"b"*64,"prior_manifest_sha256":"c"*64,
            "review_ledger_sha256":r.A11_LINEAGE_LEDGER_SHA,"target_snapshot_sha256":r.A11_LINEAGE_TARGET_SNAPSHOT,
            "target_manifest_sha256":r.A11_LINEAGE_TARGET_MANIFEST,"target_runtime_module_sha256":r.A11_LINEAGE_TARGET_MODULE,
            "web_assets":{"source_sha":retained,"audit_run":r.A11_LINEAGE_AUDIT_RUN,"artifact_sha256":r.A11_LINEAGE_OVERLAY_ARTIFACT_SHA}}}
        proof={"production_authority":False,"document_count":498,"metadata_changed":64,"worker_uploads":0,"r2_writes":0,"d1_writes":0}
        receipt={"status":"live_readback_verified","mode":"a10_metadata_worker_v1","authorization_sha":r.A11_LINEAGE_PRIOR_AUTH,
            "target_sha":cap["prior_release_sha"],"runtime_version":cap["prior_worker_version"],
            "runtime_module_sha256":cap["a11_combined_metadata_v1"]["prior_module_sha256"],
            "runtime_snapshot_sha256":cap["a11_combined_metadata_v1"]["prior_snapshot_sha256"],
            "manifest_sha256":cap["a11_combined_metadata_v1"]["prior_manifest_sha256"],
            "changed_documents":0,"downloaded_pdfs":0,"pdf_writes":0,"r2_writes":0,
            "hosts":[{"host":h,"registry_count":498} for h in ("https://cannainsider.eu","https://www.cannainsider.eu")]}
        receipt_sha=hashlib.sha256(json.dumps(receipt).encode()).hexdigest()
        cap["a11_combined_metadata_v1"]["prior_receipt_sha256"]=receipt_sha
        proof_raw=json.dumps(proof).encode(); proof_sha=hashlib.sha256(proof_raw).hexdigest()
        cap["a11_combined_metadata_v1"]["protected_review_sha256"]=proof_sha
        raw=json.dumps(cap).encode(); cap_sha=hashlib.sha256(raw).hexdigest(); auth_raw=b"synthetic owner authorization"
        delta=list(r.A11_LINEAGE_FULL_DELTA)
        self.assertEqual(len(delta),37)
        final_receipt={"status":"live_readback_verified","mode":"a11_combined_metadata_v1","authorization_sha":auth,"source_sha":builder,
            "capsule_sha256":cap_sha,"target_sha":r.A11_LINEAGE_APPLY_TARGET,"runtime_revision":r.A11_LINEAGE_APPLY_TARGET,
            "runtime_version":r.A11_LINEAGE_APPLY_VERSION,"runtime_module_sha256":r.A11_LINEAGE_TARGET_MODULE,
            "runtime_snapshot_sha256":r.A11_LINEAGE_TARGET_SNAPSHOT,"manifest_sha256":r.A11_LINEAGE_TARGET_MANIFEST,
            "protected_review_run":r.A11_LINEAGE_REVIEW_RUN,"protected_review_sha256":proof_sha,"changed_metadata_records":64,
            "changed_documents":0,"downloaded_pdfs":0,"pdf_writes":0,"r2_writes":0,"hosts":receipt["hosts"]}
        final_raw=json.dumps(final_receipt).encode()
        final_sha=hashlib.sha256(final_raw).hexdigest()
        def fixture(*,extra_commit=None,missing_endpoint=None,wrong_blob=None,bad_mode=None,bad_parent=None,
                    bad_run=None,bad_job=None,bad_step=None,bad_artifact=False,bad_candidate=False,bad_proof=False,bad_receipt=False,bad_final=False,missing_successor=False):
            data={(c,path): (raw if path==r.PUBLISHER_CAPSULE else auth_raw) for c in (first,auth) for path in (r.PUBLISHER_CAPSULE,r.PUBLISHER_AUTH)}
            trees={};current={}
            for (_,p),(old,new) in r.A11_LINEAGE_FULL_DELTA.items():current[p]=old; trees[baseline,p]=old
            for _,rev,_pins in r.A11_LINEAGE_TRANSITIONS:
                for (_,p),(old,new) in deltas[rev].items():
                    self.assertEqual(current[p],old);current[p]=new
                trees.update({(rev,p):v for p,v in current.items()})
            trees.update({(branch,p):trees[builder,p] for p in current})
            trees.update({(head,p):v for p,v in current.items()})
            def fake_git(*args):
                if args[:3]==("rev-list","--reverse","--topo-order"):return (first+"\n"+("" if missing_successor else auth+"\n")).encode()
                if args[:4]==("rev-list","--parents","-n","1"):
                    p=parents[args[-1]] if args[-1]!=bad_parent else "0"*40
                    return (f"{args[-1]} {p}"+(f" {branch}" if args[-1]==builder else "")+"\n").encode()
                if args[:3]==("diff","--name-status","-z"):
                    if args[-2:]==(branch,builder):return b""
                    result=list(deltas[args[-1]])+([("A","web/extras.pdf")] if args[-1]==extra_commit else [])
                    return b"\0".join(v.encode() for row in result for v in row)+b"\0"
                if args[0]=="show":
                    rev,p=args[-1].split(":",1);return data[rev,p]
                if args[0]=="ls-tree":
                    pair=args[1],args[-1]; h=trees[pair]
                    if pair==wrong_blob:h="0"*40
                    mode="120000" if pair==bad_mode else "100644"
                    return f"{mode} blob {h}\t{args[-1]}\n".encode() if h else b""
                raise AssertionError(args)
            def run_checked(rid,path):
                target=retained if rid==r.A11_LINEAGE_AUDIT_RUN else auth if rid==r.A11_LINEAGE_APPLY_RUN else builder
                return {"id":rid,"head_sha":target,"event":"pull_request" if rid==bad_run else "workflow_dispatch","run_attempt":1}
            def api(path):
                if path.endswith("/artifacts?per_page=100"):
                    if str(r.A11_LINEAGE_APPLY_RUN) in path:
                        return {"total_count":1,"artifacts":[{"name":"cannainsider-production-receipt",
                            "id":r.A11_LINEAGE_APPLY_ARTIFACT_ID,"expired":bad_artifact,
                            "digest":"sha256:"+r.A11_LINEAGE_APPLY_ARTIFACT_SHA}]}
                    return {"total_count":1,"artifacts":[{"name":"trusted-public-tree-"+retained,
                        "id":r.A11_LINEAGE_OVERLAY_ARTIFACT_ID,"expired":bad_artifact,
                        "digest":"sha256:"+r.A11_LINEAGE_OVERLAY_ARTIFACT_SHA}]}
                if str(r.A11_LINEAGE_AUDIT_RUN) in path:
                    rid=r.A11_LINEAGE_AUDIT_RUN; job="retained-editorial"; step="Verify the exact retained projection against both anchored snapshots"
                elif str(r.A11_LINEAGE_APPLY_RUN) in path:
                    rid=r.A11_LINEAGE_APPLY_RUN; job="final-readback"; step="Confirm exact receipt still matches both production hosts"
                else:
                    rid=r.A11_LINEAGE_REVIEW_RUN; job="a11-protected-review"; step="Exact A11 post-A10 protected read-only review and bundle build"
                return {"total_count":1,"jobs":[{"name":job,"conclusion":"failure" if rid==bad_job else "success",
                    "steps":[{"name":step,"conclusion":"skipped" if rid==bad_step else "success"}]}]}
            def artifact(_rid,name,_filename):
                if "proof" in name:return b"wrong proof" if bad_proof else proof_raw
                return b"wrong capsule" if bad_candidate else raw
            def receipt_for(rid,*,evidence):
                self.assertTrue(evidence)
                if rid==r.A11_LINEAGE_APPLY_RUN:
                    return SimpleNamespace(run_id=rid,identity=(".github/workflows/cannainsider-publish.yml",auth,1,"workflow_dispatch"),raw=b"wrong" if bad_final else final_raw)
                self.assertEqual(rid,r.A11_LINEAGE_PRIOR_RECEIPT_RUN)
                result=receipt|({"pdf_writes":1} if bad_receipt else {})
                return SimpleNamespace(run_id=rid,identity=(".github/workflows/cannainsider-publish.yml",r.A11_LINEAGE_PRIOR_AUTH,1,"workflow_dispatch"),raw=json.dumps(result).encode())
            sync=SimpleNamespace(run_checked=run_checked,api=api,trusted_artifact=artifact,receipt_for=receipt_for,HOSTS=("https://cannainsider.eu","https://www.cannainsider.eu"))
            contract=SimpleNamespace(parse=json.loads,verify_a11_capsule=lambda c,a: json.loads(c))
            def imports(name,path):return sync if name=="a11_protected_artifact_reader" else contract
            changes=[x for x in delta if x[1]!=missing_endpoint]
            with patch.object(r,"git",side_effect=fake_git),patch.object(r,"import_at",side_effect=imports), \
                    patch.object(r,"A11_LINEAGE_CAPSULE_SHA",cap_sha),patch.object(r,"A11_LINEAGE_PROOF_SHA",proof_sha), \
                    patch.object(r,"A11_LINEAGE_PRIOR_RECEIPT_SHA",receipt_sha),patch.object(r,"A11_LINEAGE_APPLY_RECEIPT_SHA",final_sha):
                return r.verified_publisher_handoff(baseline,head,changes)
        verified=fixture()
        self.assertEqual(verified,r.A11_LINEAGE_PATHS)
        route=r.route_delta(delta,verified_publisher_paths=verified)
        self.assertEqual(route[1][:2],(set(),set()))
        self.assertEqual(set(r.projection_assets(route[1][2],verified_a11_paths=verified)),r.A11_PROJECTION_ASSETS)
        self.assertEqual(len(r.A11_PROJECTION_ASSETS),7)
        self.assertTrue({"index.html","en.html"}<=set(r.TEMPLATES))
        with self.assertRaises(ValueError):r.projection_assets(route[1][2],verified_a11_paths=frozenset({"web/en.html"}))
        with self.assertRaises(ValueError):r.projection_assets(route[1][2]-{"web/index.html"},verified_a11_paths=verified)
        for extra in (("M","web/documents/existing.pdf"),("A","scripts/unreviewed.py"),("M","web/unrelated.html")):
            with self.assertRaises(ValueError):r.route_delta(delta+[extra],verified_publisher_paths=verified)
        with self.assertRaises(ValueError):r.route_delta(delta+[delta[0]],verified_publisher_paths=verified)
        for rev in (*deltas,):
            for key in ("extra_commit","bad_parent"):
                with self.subTest(rev=rev,key=key),self.assertRaises(ValueError):fixture(**{key:rev})
        for path in r.A11_LINEAGE_PATHS:
            for key,val in (("missing_endpoint",path),("wrong_blob",(head,path)),("bad_mode",(head,path))):
                with self.subTest(path=path,key=key),self.assertRaises(ValueError):fixture(**{key:val})
        for rid in (r.A11_LINEAGE_AUDIT_RUN,r.A11_LINEAGE_REVIEW_RUN,r.A11_LINEAGE_APPLY_RUN):
            for key in ("bad_run","bad_job","bad_step"):
                with self.subTest(key=key,rid=rid),self.assertRaises(ValueError):fixture(**{key:rid})
        for key in ("bad_artifact","bad_candidate","bad_proof","bad_receipt","bad_final","missing_successor"):
            with self.subTest(key=key),self.assertRaises(ValueError):fixture(**{key:True})

    def test_exact_retained_snow_lineage_preserves_audit_route(self):
        # Four independently authenticated web-only releases, no source PDF
        # or canonical registry edits. Reconstruct the exact authorized bytes;
        # production receipt capsule digests are immutable pins in SNOW_CHAIN.
        base,head=r.SNOW_BASE,"f"*40
        paths=["assets/editorial/charta-77-redakcni-ilustrace.webp","auto-translate.js",
            "data/institutions.json","en.html","explorer/app.mjs","explorer/case-cards.mjs",
            "explorer/curated-labels.mjs","explorer/document-evidence.mjs","explorer/index.html",
            "explorer/registry.mjs","explorer/spisovna.css","explorer/thematic.mjs","home-layout.css",
            "index.html","live-dockets.js","news/15122026-014.html","news/index.html",
            "zpravy/15122026-014.html","zpravy/index.html"]
        artifacts=["500a7c48a0bf6ee04ea5d70236a0fd4e57addeb29e6d6c509e1523a9e4f94b16",
            "dc0948b481d5d81dd634312e5d91523fe9dc013659e0244826c2808c639704bd",
            "6d7f6c3f185a4d38d2c3f86420ea6d7ae7cc7fdc7a6e9f1d6e6b080089332738",
            "454fef415716522e91e89f5757e21a180c1ffe6e29e0133cdb091b13cd58891c"]
        encode=lambda x:(json.dumps(x,indent=2,sort_keys=True)+"\n").encode()
        def fixture(*,extra=False,tamper=False,missing=False,endpoint=False,symlink=False,wrong_parent=False):
            data={};trees={};parents={};deltas={};commits=[];prev=r.SNOW_PRIOR_AUTH
            prior=r.SNOW_BEFORE_BLOBS
            for i,(source,auth,digest,worker,audit,blobs) in enumerate(r.SNOW_CHAIN):
                cap={"schema_version":1,"source_sha":source,"prior_release_sha":r.SNOW_RELEASE,
                     "prior_worker_version":worker,"documents":[],
                     "web_assets":{"source_sha":source,"audit_run":audit,"artifact_sha256":artifacts[i],"paths":paths}}
                raw=encode(cap)
                self.assertEqual(hashlib.sha256(raw).hexdigest(),digest)
                if i==0 and tamper:
                    cap["web_assets"]["audit_run"]+=1;raw=encode(cap)
                approval=encode({"schema_version":1,"authorization_scope":"publish-cannainsider-capsule",
                    "authorized":True,"authorized_target_sha":source,"capsule_sha256":hashlib.sha256(raw).hexdigest()})
                data[auth+":"+r.PUBLISHER_AUTH]=approval;data[auth+":"+r.PUBLISHER_CAPSULE]=raw
                parents[source]=("e"*40 if i==0 and wrong_parent else prev);parents[auth]=source
                deltas[source]=[("M",p) for p in r.SNOW_PATHS]+([("A","web/unrelated.html")] if i==0 and extra else [])
                deltas[auth]=[("M",r.PUBLISHER_AUTH),("M",r.PUBLISHER_CAPSULE)]
                for path,old,new in zip(r.SNOW_PATHS,prior,blobs):
                    trees[prev,path]=f"100644 blob {old}\t{path}\n".encode()
                    mode="120000" if i==0 and symlink else "100644"
                    trees[source,path]=f"{mode} blob {new}\t{path}\n".encode()
                    trees[auth,path]=f"100644 blob {new}\t{path}\n".encode()
                    trees[head,path]=f"100644 blob {('a'*40 if endpoint else new)}\t{path}\n".encode()
                for path in (r.PUBLISHER_AUTH,r.PUBLISHER_CAPSULE):
                    trees[auth,path]=f"100644 blob {'a'*40}\t{path}\n".encode()
                commits.append(auth);prev=auth;prior=blobs
            for p,b in zip(r.SNOW_PATHS,r.SNOW_BEFORE_BLOBS):
                trees[base,p]=f"100644 blob {b}\t{p}\n".encode()
            def fake_git(*args):
                if args[:3]==("rev-list","--reverse","--topo-order"):
                    return ("\n".join(commits[:-1] if missing else commits)+"\n").encode()
                if args[:4]==("rev-list","--parents","-n","1"):
                    return f"{args[-1]} {parents[args[-1]]}\n".encode()
                if args[:3]==("diff","--name-status","-z"):
                    return b"\0".join(v.encode() for row in deltas[args[-1]] for v in row)+b"\0"
                if args[0]=="show":return data[args[1]]
                if args[0]=="ls-tree":return trees[args[1],args[-1]]
                raise AssertionError(args)
            return fake_git
        delta=[("M",p) for p in (*r.SNOW_PATHS,r.PUBLISHER_AUTH,r.PUBLISHER_CAPSULE)]
        with patch.object(r,"git",side_effect=fixture()):
            verified=r.verified_publisher_handoff(base,head,delta)
            self.assertEqual(verified,{p for _,p in delta})
            route=r.route_delta(delta,verified_publisher_paths=verified)
            self.assertEqual(route[1][:2],(set(),set()))
            scope=frozenset(r.SNOW_PATHS)
            self.assertEqual(r.projection_assets(route[1][2],verified_snow_paths=scope),())
            # Both homes are still saved from exact checkout and restored as
            # templates; no new projection asset means no Charter exemption.
            self.assertTrue({"index.html","en.html"}<=set(r.TEMPLATES))
            with self.assertRaises(ValueError):r.projection_assets(route[1][2])
            for bad in (frozenset({"web/en.html"}),scope|{"web/unrelated.html"}):
                with self.assertRaises(ValueError):
                    r.projection_assets(route[1][2],verified_snow_paths=bad)
            with self.assertRaises(ValueError):
                r.projection_assets(route[1][2]-{"web/index.html"},verified_snow_paths=scope)
            with self.assertRaises(ValueError):
                r.projection_assets(route[1][2]|{"web/zpravy/15122026-014.html"},verified_snow_paths=scope)
            for path in ("web/unrelated.html","web/documents/existing.pdf"):
                with self.assertRaises(ValueError):
                    r.route_delta(delta+[("M",path)],verified_publisher_paths=verified)
        for kw in ({"extra":True},{"tamper":True},{"missing":True},{"endpoint":True},{"symlink":True},{"wrong_parent":True}):
            with self.subTest(kw=kw),patch.object(r,"git",side_effect=fixture(**kw)),self.assertRaises(ValueError):
                r.verified_publisher_handoff(base,head,delta)
        with patch.object(r,"git",side_effect=fixture()),self.assertRaises(ValueError):
            r.verified_publisher_handoff("e"*40,head,delta)

    def test_exact_web_only_infra_migration_is_blob_pinned(self):
        delta=list(r.WEB_ONLY_INFRA_DELTA)
        with self.assertRaises(ValueError):
            r.classify_delta(delta)
        def blobs(*args):
            _,commit,_,path=args
            before,after=next(v for k,v in r.WEB_ONLY_INFRA_DELTA.items() if k[1]==path)
            digest=before if commit=="base" else after
            return f"100644 blob {digest}\t{path}\n".encode()
        with patch.object(r,"git",side_effect=blobs):
            self.assertTrue(r.exact_reviewed_delta("base","head",delta,r.WEB_ONLY_INFRA_DELTA))
        self.assertEqual(r.classify_delta(delta,reviewed_web_only_infra=True)[:2],(set(),set()))
        for invalid in [("M","web/index.html"),("M","project-memory/documents-2026.json"),("M","scripts/unreviewed.py")]:
            with self.assertRaises(ValueError):
                r.classify_delta(delta+[invalid],reviewed_web_only_infra=True)

    def test_cloud_only_code_isolated_without_ignoring_documents_or_policy(self):
        cloud = [("A", "cannainsider3/activate-public-mirror.py"),
                 ("M", "scripts/private-drive-intake-adapter.py")]
        def ls(*args):
            _, commit, _, path = args
            if commit == "base" and path == cloud[0][1]:
                return b""
            return f"100644 blob {'a'*40}\t{path}\n".encode()
        with patch.object(r, "git", side_effect=ls):
            self.assertEqual(r.legacy_source_delta("base","head",cloud), [])
            mixed = r.legacy_source_delta("base","head",cloud+self.delta)
            self.assertEqual(mixed,self.delta)
            self.assertEqual(r.route_delta(mixed)[1][:2],({self.s},{self.p}))
            for invalid in [("M",self.p),("M","project-memory/private-redaction-policy-contract.json"),
                            ("A","cannainsider3/unreviewed.pdf"),("D",cloud[1][1]),
                            ("A",".release/cannainsider-source/documents/example.pdf"),
                            ("M","scripts/publication_redaction.py")]:
                with self.assertRaises(ValueError):
                    r.route_delta(r.legacy_source_delta("base","head",cloud+[invalid]))
        with patch.object(r, "git", return_value=b"120000 blob "+b"a"*40+b"\tscripts/private-drive-intake-adapter.py\n"):
            self.assertEqual(r.legacy_source_delta("base","head",[cloud[1]]),[cloud[1]])
        with self.assertRaises(ValueError):
            r.legacy_source_delta("base","head",cloud+cloud)

    def test_only_exact_routing_workflow_migration_isolated(self):
        delta=[("M",r.TRUSTED_WORKFLOW)]
        for old in r.CLOUD_ROUTING_WORKFLOW_BEFORE:
            def ls(*args):
                _,commit,_,path=args
                h=old if commit=="base" else r.CLOUD_ROUTING_WORKFLOW_AFTER
                return f"100644 blob {h}\t{path}\n".encode()
            with patch.object(r,"git",side_effect=ls):
                self.assertEqual(r.legacy_source_delta("base","head",delta),[])
                self.assertEqual(r.legacy_source_delta("base","head",delta+self.delta),self.delta)
        with patch.object(r,"git",return_value=b"unexpected"):
            self.assertEqual(r.legacy_source_delta("base","head",delta),delta)
            with self.assertRaises(ValueError):r.route_delta(delta)

    def test_cloud_push_gate_is_status_mode_and_ancestry_aware(self):
        base,head="a"*40,"b"*40
        path="scripts/private-drive-intake-adapter.py"
        def ls(*args):
            if args[0]=="rev-parse":return (head+"\n").encode()
            if args[0]=="merge-base":return b""
            return f"100644 blob {'c'*40}\t{path}\n".encode()
        with patch.object(r,"git",side_effect=ls):
            for delta,expected in [([("M",path)],True),([("D",path)],False),
                                  ([("T",path)],False),([],False),
                                  ([("M",path),("M",self.p)],False),
                                  ([("M",path),("M",r.TRUSTED_WORKFLOW)],False)]:
                with patch.object(r,"changes_between",return_value=delta):
                    self.assertEqual(r.cloud_only_push(base,head),expected)
            self.assertFalse(r.cloud_only_push("0"*40,head))
            self.assertFalse(r.cloud_only_push(head,head))
        def symlink(*args):
            if args[0]=="ls-tree":return f"120000 blob {'c'*40}\t{path}\n".encode()
            return ls(*args)
        with patch.object(r,"git",side_effect=symlink),patch.object(r,"changes_between",return_value=[("M",path)]):
            self.assertFalse(r.cloud_only_push(base,head))
        with patch.object(r,"git",side_effect=subprocess.CalledProcessError(1,"git")):
            self.assertFalse(r.cloud_only_push(base,head))

    def test_cloud_trigger_uses_lightweight_routing_not_path_ignore(self):
        root=Path(__file__).resolve().parents[2]
        legacy=(root/r.TRUSTED_WORKFLOW).read_text("utf-8")
        cloud=(root/".github/workflows/cannainsider-publish.yml").read_text("utf-8")
        for path in r.CLOUD_ONLY_CODE:
            self.assertNotIn("      - '"+path+"'",legacy.split("permissions:",1)[0])
        self.assertIn("from routine_publication import cloud_only_push",legacy)
        self.assertIn("needs.route.outputs.audit_required == 'true'",legacy)
        self.assertIn("persist-credentials: false",legacy.split("  audit:",1)[0])
        for path in ("scripts/scoped_owner_v2.py","scripts/private-drive-intake-adapter.py","test/test_private_drive_handoff.py"):
            self.assertIn("      - '"+path+"'",cloud)
        for path in ("cannainsider3/d1-runtime-state.py","cannainsider3/wrangler.d1.json","test/d1_runtime_state.test.py"):
            self.assertIn(path,r.CLOUD_ONLY_CODE)
        for path in ("scripts/publication_redaction.py","scripts/routine_publication.py","project-memory/**","web/**",r.TRUSTED_WORKFLOW):
            self.assertNotIn("      - '"+path+"'",legacy.split("permissions:",1)[0])

    def test_baseline_discovery_paginates_past_route_only_successes(self):
        from types import SimpleNamespace
        source="a"*40
        current={"run_id":999,"source_commit":"b"*40}
        good={"id":101,"head_sha":source,"run_attempt":1,"event":"push"}
        recent=[{"id":i,"head_sha":"c"*40,"run_attempt":1,"event":"push"} for i in range(1,101)]
        calls=[]
        def api(path):
            calls.append(path)
            if "runs?" in path:
                return {"workflow_runs":recent if path.endswith("page=1") else [good]}
            if path=="actions/runs/101/artifacts?per_page=100":
                return {"artifacts":[{"id":i,"name":prefix+source,"expired":False,"digest":"sha256:"+"d"*64}
                    for i,prefix in enumerate(("trusted-public-tree-","evidence-lab-pdf-shard-diagnostic-"),1)]}
            return {"artifacts":[]}
        helper=SimpleNamespace(api=api,fetch=lambda *a,**kw: calls.append("fetch"))
        with patch.object(r,"import_at",return_value=helper),patch.object(r.subprocess,"run",return_value=SimpleNamespace(returncode=0)), \
             patch.object(r,"comparison_base",return_value=source),patch.object(r,"changes_between",return_value=[]):
            prior,actual,base,plan,snow,a11,final_search,r498=r.find_baseline(Path("synthetic"),current)
        self.assertEqual(r498,frozenset())
        self.assertEqual(final_search,frozenset())
        self.assertEqual(a11,frozenset())
        self.assertEqual(snow,frozenset())
        self.assertEqual((actual,base),(source,source))
        self.assertEqual(plan,("new",(set(),set(),set())))
        self.assertTrue(any(x.endswith("page=2") for x in calls))
        self.assertEqual(calls[-1],"fetch")

    def test_exact_reviewed_private_intake_transport_only(self):
        delta=list(r.PRIVATE_INTAKE_DELTA)
        with self.assertRaises(ValueError):
            r.classify_delta(delta)
        def blobs(*args):
            _,commit,_,path=args
            before,after=next(v for k,v in r.PRIVATE_INTAKE_DELTA.items() if k[1]==path)
            digest=before if commit=="base" else after
            return f"100644 blob {digest}\t{path}\n".encode() if digest else b""
        with patch.object(r,"git",side_effect=blobs):
            self.assertTrue(r.exact_reviewed_delta("base","head",delta,r.PRIVATE_INTAKE_DELTA))
        with patch.object(r,"git",return_value=b"unexpected"):
            self.assertFalse(r.exact_reviewed_delta("base","head",delta,r.PRIVATE_INTAKE_DELTA))
        self.assertEqual(r.classify_delta(delta,reviewed_private_intake=True)[:2],(set(),set()))
        self.assertEqual(r.classify_delta(delta+self.delta,reviewed_private_intake=True)[:2],({self.s},{self.p}))
        for invalid in [("M",delta[0][1]),("D",delta[0][1]),("A","scripts/unreviewed.py"),("M","project-memory/private-redaction-policy-contract.json")]:
            with self.subTest(invalid=invalid),self.assertRaises(ValueError):
                r.classify_delta([invalid],reviewed_private_intake=True)

    def test_exact_reviewed_presentation_only(self):
        delta=list(r.PRESENTATION_DELTA)
        with self.assertRaises(ValueError):
            r.classify_delta(delta)
        def blobs(*args):
            _,commit,_,path=args
            before,after=next(v for k,v in r.PRESENTATION_DELTA.items() if k[1]==path)
            digest=before if commit=="base" else after
            return f"100644 blob {digest}\t{path}\n".encode() if digest else b""
        with patch.object(r,"git",side_effect=blobs):
            self.assertTrue(r.is_reviewed_presentation("base","head",delta))
            self.assertFalse(r.is_reviewed_presentation("base","head",delta[:-1]))
        with patch.object(r,"git",return_value=b"unexpected"):
            self.assertFalse(r.is_reviewed_presentation("base","head",delta))
        self.assertEqual(r.classify_delta(delta,reviewed_presentation=True)[:2],(set(),set()))
        for invalid in [("M",self.p),("M","scripts/unreviewed.mjs"),("M","scripts/publication_redaction.py")]:
            with self.assertRaises(ValueError):
                r.classify_delta(delta+[invalid],reviewed_presentation=True)

    def test_complete_signed_original_audit_migration(self):
        delta=list(r.SIGNED_ORIGINAL_AUDIT_DELTA)
        complete=delta+[("M","scripts/routine_publication.py"),
                        ("M","ops/whole-tree-reuse/test_routine_publication.py")]
        with self.assertRaises(ValueError):r.route_delta(complete)
        def blobs(*args):
            _,commit,_,path=args
            before,after=next(v for k,v in r.SIGNED_ORIGINAL_AUDIT_DELTA.items() if k[1]==path)
            digest=before if commit=="base" else after
            return f"100644 blob {digest}\t{path}\n".encode() if digest else b""
        with patch.object(r,"git",side_effect=blobs):
            self.assertTrue(r.exact_reviewed_delta("base","head",complete,r.SIGNED_ORIGINAL_AUDIT_DELTA))
            self.assertFalse(r.exact_reviewed_delta("base","head",delta[:-1],r.SIGNED_ORIGINAL_AUDIT_DELTA))
        with patch.object(r,"git",return_value=b"unexpected"):
            self.assertFalse(r.exact_reviewed_delta("base","head",complete,r.SIGNED_ORIGINAL_AUDIT_DELTA))
        lane,plan=r.route_delta(complete+self.delta,reviewed_signed_original_audit=True)
        self.assertEqual(lane,"new")
        self.assertEqual(plan[:2],({self.s},{self.p}))
        with self.assertRaises(ValueError):
            r.route_delta(complete+[("M","scripts/publication_redaction.py")],reviewed_signed_original_audit=True)

    def test_reviewed_projection_and_summary_exact_delta(self):
        for pins,flag in ((r.PROJECTION_RELEASE_DELTA,"reviewed_projection_release"),
                          (r.PUBLISH_SUMMARY_DELTA,"reviewed_publish_summary")):
            delta=list(pins)
            def blobs(*args):
                _,commit,_,path=args
                before,after=next(v for k,v in pins.items() if k[1]==path)
                digest=before if commit=="base" else after
                return f"100644 blob {digest}\t{path}\n".encode() if digest else b""
            with patch.object(r,"git",side_effect=blobs):
                self.assertTrue(r.exact_reviewed_delta("base","head",delta,pins))
                self.assertFalse(r.exact_reviewed_delta("base","head",delta[:-1],pins))
            with patch.object(r,"git",return_value=b"unexpected"):
                self.assertFalse(r.exact_reviewed_delta("base","head",delta,pins))
            with self.assertRaises(ValueError):
                r.classify_delta(delta)
            self.assertEqual(r.classify_delta(delta+self.delta,**{flag:True})[:2],({self.s},{self.p}))
            with self.assertRaises(ValueError):
                r.classify_delta(delta+[("M","web/unreviewed.js")],**{flag:True})
            with self.assertRaises(ValueError):
                r.classify_delta(delta+[("M",self.p)],**{flag:True})
        both=list(r.PROJECTION_RELEASE_DELTA)+list(r.PUBLISH_SUMMARY_DELTA)+self.delta
        lane,plan=r.route_delta(both,reviewed_projection_release=True,reviewed_publish_summary=True)
        self.assertEqual(lane,"new")
        self.assertEqual(plan[:2],({self.s},{self.p}))
        self.assertEqual(set(r.projection_assets(plan[2])),
                         {"justice-slalom-anchor.js","justice-slalom-live.mjs","justice-slalom-projection.mjs","justice-slalom.css"})
        self.assertEqual(r.projection_assets(set()),())
        with self.assertRaises(ValueError):
            r.projection_assets({"web/justice-slalom.css"})

    def test_multi_context_cache_delta_exact_and_both_lanes(self):
        for pins,flag in ((r.MULTI_CONTEXT_CACHE_DELTA,"reviewed_multi_context_cache"),
                          (r.CUMULATIVE_MULTI_CONTEXT_CACHE_DELTA,"reviewed_cumulative_multi_context_cache")):
            delta=list(pins)
            def blobs(*args):
                _,commit,_,path=args
                before,after=next(v for k,v in pins.items() if k[1]==path)
                digest=before if commit=="base" else after
                return f"100644 blob {digest}\t{path}\n".encode() if digest else b""
            with patch.object(r,"git",side_effect=blobs):
                self.assertTrue(r.exact_reviewed_delta("base","head",delta,pins))
                self.assertFalse(r.exact_reviewed_delta("base","head",delta[:-1],pins))
            with patch.object(r,"git",return_value=b"unexpected"):
                self.assertFalse(r.exact_reviewed_delta("base","head",delta,pins))
            with self.assertRaises(ValueError):
                r.route_delta(delta+self.delta)
            lane,plan=r.route_delta(delta+self.delta,**{flag:True})
            self.assertEqual(lane,"new")
            self.assertEqual(plan[:2],({self.s},{self.p}))
            repair_batch="project-memory/documents-2026-repair-2026-12-15-test.json"
            # Discover actual repair receipt pattern, then test routing with a
            # syntactically valid synthetic path in the existing test suite.
            if not r.repair.BATCH.fullmatch(repair_batch):
                repair_batch="project-memory/documents-2026-supplement-repair-2026-12-15-test.json"
            self.assertTrue(r.repair.BATCH.fullmatch(repair_batch))
            repair_delta=[("A",repair_batch),("M",self.p),("M",r.MANIFEST)]
            self.assertEqual(r.route_delta(delta+repair_delta,**{flag:True})[0],"repair")
            with self.assertRaises(ValueError):
                r.route_delta(delta+[("M","scripts/publication_redaction.py")],**{flag:True})
            with self.assertRaises(ValueError):
                r.route_delta(delta+repair_delta+[("A",self.s),("A","web/documents/2026-12-15/extra.pdf"),("M",r.TRANSLATIONS)],**{flag:True})

    def test_production_readback_migration_exact_and_both_lanes(self):
        for pins,flag in ((r.PRODUCTION_READBACK_DELTA,"reviewed_production_readback"),
                          (r.CUMULATIVE_PRODUCTION_READBACK_DELTA,"reviewed_cumulative_production_readback")):
            delta=list(pins)
            def blobs(*args):
                _,commit,_,path=args
                before,after=next(v for k,v in pins.items() if k[1]==path)
                digest=before if commit=="base" else after
                return f"100644 blob {digest}\t{path}\n".encode() if digest else b""
            with patch.object(r,"git",side_effect=blobs):
                self.assertTrue(r.exact_reviewed_delta("base","head",delta,pins))
                self.assertFalse(r.exact_reviewed_delta("base","head",delta[:-1],pins))
            with patch.object(r,"git",return_value=b"unexpected"):
                self.assertFalse(r.exact_reviewed_delta("base","head",delta,pins))
            with self.assertRaises(ValueError):
                r.route_delta(delta+self.delta)
            lane,plan=r.route_delta(delta+self.delta,**{flag:True})
            self.assertEqual(lane,"new")
            self.assertEqual(plan[:2],({self.s},{self.p}))
            repair_batch="project-memory/documents-2026-supplement-repair-2026-12-15-test.json"
            self.assertTrue(r.repair.BATCH.fullmatch(repair_batch))
            repair_delta=[("A",repair_batch),("M",self.p),("M",r.MANIFEST)]
            self.assertEqual(r.route_delta(delta+repair_delta,**{flag:True})[0],"repair")
            self.assertEqual(r.route_delta(delta,**{flag:True})[1][:2],(set(),set()))
            for extra in [("M","scripts/publication_redaction.py"),("A","scripts/unreviewed.mjs"),("M","web/unreviewed.js")]:
                with self.assertRaises(ValueError):
                    r.route_delta(delta+[extra],**{flag:True})
            with self.assertRaises(ValueError):
                r.route_delta(delta+repair_delta+[("A",self.s),("A","web/documents/2026-12-15/extra.pdf"),("M",r.TRANSLATIONS)],**{flag:True})

    def test_exact_bounded_cache_recovery_with_private_intake(self):
        pins = r.BOUNDED_CACHE_RECOVERY_DELTA
        delta = list(pins) + list(r.PRIVATE_INTAKE_DELTA)
        def blobs(*args):
            _,commit,_,path=args
            before,after=next(v for k,v in pins.items() if k[1]==path)
            digest=before if commit=="base" else after
            return f"100644 blob {digest}\t{path}\n".encode()
        with patch.object(r,"git",side_effect=blobs):
            self.assertTrue(r.exact_reviewed_delta("base","head",delta,pins))
            self.assertFalse(r.exact_reviewed_delta("base","head",delta[1:],pins))
        with patch.object(r,"git",return_value=b"unexpected"):
            self.assertFalse(r.exact_reviewed_delta("base","head",delta,pins))
        with self.assertRaises(ValueError):
            r.route_delta(delta,reviewed_private_intake=True)
        flags=dict(reviewed_private_intake=True,reviewed_bounded_cache_recovery=True)
        self.assertEqual(r.route_delta(delta,**flags)[1][:2],(set(),set()))
        self.assertEqual(r.route_delta(delta+self.delta,**flags)[1][:2],({self.s},{self.p}))
        for invalid in [("M",self.p),("M","scripts/publication_redaction.py"),("A","ops/release-pipeline/unreviewed.py")]:
            with self.assertRaises(ValueError):
                r.route_delta(delta+[invalid],**flags)

    def test_exact_cache_preflight_upgrade(self):
        delta=list(r.CACHE_PREFLIGHT_DELTA)
        with self.assertRaises(ValueError):
            r.classify_delta(delta)
        def blobs(*args):
            _,commit,_,path=args
            before,after=next(v for k,v in r.CACHE_PREFLIGHT_DELTA.items() if k[1]==path)
            digest=before if commit=="base" else after
            return f"100644 blob {digest}\t{path}\n".encode() if digest else b""
        with patch.object(r,"git",side_effect=blobs):
            self.assertTrue(r.exact_reviewed_delta("base","head",delta,r.CACHE_PREFLIGHT_DELTA))
            self.assertFalse(r.exact_reviewed_delta("base","head",delta[:-1],r.CACHE_PREFLIGHT_DELTA))
        with patch.object(r,"git",return_value=b"unexpected"):
            self.assertFalse(r.exact_reviewed_delta("base","head",delta,r.CACHE_PREFLIGHT_DELTA))
        self.assertEqual(r.classify_delta(delta,reviewed_cache_preflight=True)[:2],(set(),set()))
        for invalid in [("M",self.p),("M","scripts/publication_redaction.py"),("A","ops/release-pipeline/unreviewed.py")]:
            with self.assertRaises(ValueError):
                r.classify_delta(delta+[invalid],reviewed_cache_preflight=True)

    def test_exact_attachment_date_delta(self):
        delta=list(r.ATTACHMENT_DATE_DELTA)
        with self.assertRaises(ValueError):
            r.classify_delta(delta)
        def blobs(*args):
            _,commit,_,path=args
            before,after=next(v for k,v in r.ATTACHMENT_DATE_DELTA.items() if k[1]==path)
            digest=before if commit=="base" else after
            return f"100644 blob {digest}\t{path}\n".encode() if digest else b""
        with patch.object(r,"git",side_effect=blobs):
            self.assertTrue(r.exact_reviewed_delta("base","head",delta,r.ATTACHMENT_DATE_DELTA))
            self.assertFalse(r.exact_reviewed_delta("base","head",delta[:-1],r.ATTACHMENT_DATE_DELTA))
        with patch.object(r,"git",return_value=b"unexpected"):
            self.assertFalse(r.exact_reviewed_delta("base","head",delta,r.ATTACHMENT_DATE_DELTA))
        self.assertEqual(r.classify_delta(delta+self.delta,reviewed_attachment_dates=True)[:2],({self.s},{self.p}))
        with self.assertRaises(ValueError):
            r.classify_delta(delta+[("M",self.p)],reviewed_attachment_dates=True)

    def test_exact_experimental_workflow_cleanup_only(self):
        before=b"prefix\n"+r.EXPERIMENTAL_BASELINE_BLOCK+b"suffix\n"
        after=b"prefix\nsuffix\n"
        self.assertTrue(r.is_experimental_cleanup(before,after))
        for bad in (b"prefix\n",after+b"extra",before,b"prefix\nchanged\n"+after):
            self.assertFalse(r.is_experimental_cleanup(before,bad))
        self.assertFalse(r.is_experimental_cleanup(before+r.EXPERIMENTAL_BASELINE_BLOCK,after))
        delta=[("M",r.TRUSTED_WORKFLOW)]
        with self.assertRaises(ValueError):
            r.classify_delta(delta)
        self.assertEqual(r.classify_delta(delta,experimental_cleanup=True)[:2],(set(),set()))
        self.assertEqual(r.classify_delta(delta+self.delta,experimental_cleanup=True)[:2],({self.s},{self.p}))

    def test_manifest_and_translation_append(self):
        old={"status":"binding","sources":[{"path":r.REGISTRY,"role":"base"}]}
        new={"status":"binding","sources":old["sources"]+[{"path":self.s,"role":"batch"}]}
        self.assertEqual(r.appended_sources(old,new,{self.s}),new["sources"][1:])
        with self.assertRaises(ValueError):
            r.appended_sources(old,new,set())
        with self.assertRaises(ValueError):
            r.appended_sources(old,{"status":"binding","sources":list(reversed(new["sources"]))},{self.s})
        a={"documents":{"old":{"title":"old"}}}
        r.verify_translations(a,{"documents":a["documents"]|{"new":{"title":"new"}}},{"new"})
        with self.assertRaises(ValueError):
            r.verify_translations(a,{"documents":{"old":"changed","new":"new"}},{"new"})
    def test_historical_registry_exact(self):
        old={"documents":[{"id":"old","public":{"sha256":"a"*64}}]}
        r.verify_history(old,{"documents":old["documents"]+[{"id":"new"}]},{"new"})
        with self.assertRaises(ValueError):
            r.verify_history(old,{"documents":[{"id":"old","public":{"sha256":"b"*64}},{"id":"new"}]},{"new"})
    def test_disguised_pdf_and_changed_digest(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            (root/"a.pdf").write_bytes(b"%PDF-1.4 synthetic")
            (root/"hidden.bin").write_bytes(b"%PDF-1.4 synthetic")
            (root/"page.html").write_bytes(b"<html>")
            rows=r.pdf_inventory(root)
            self.assertEqual(set(rows),{"a.pdf","hidden.bin"})
            (root/"a.pdf").write_bytes(b"%PDF-1.4 modified")
            self.assertNotEqual(r.pdf_inventory(root),rows)
    def test_only_exact_original_may_retain_inspected_xmp(self):
        digest="a"*64
        public={"sha256":digest,"source_original_sha256":digest,
                "verification_status":"verified_byte_identical_original",
                "pdf":"documents/2026-12-15/official-letter.pdf"}
        item={"public":public}
        facts={"xmp_present":True,"reasons":[],"metadata_private_hits":[],
               "raw_private_hits":[],"decoded_private_hits":[],"visible_private_hits":[],
               "text_scan_ok":True,"decoded_scan_ok":True,"qpdf_structurally_valid":True,
               "pdf_revision_markers_bound":True,"pdf_single_revision_only":True,
               "embedded_file_count":0}
        self.assertTrue(r.candidate_metadata_acceptable(item,facts,digest))
        for key,value in (("source_original_sha256","b"*64),("sha256","b"*64),
                          ("verification_status","redacted"),("pdf","documents/redigovana.pdf"),
                          ("public_copy_note","not_byte_identical")):
            with self.subTest(key=key):
                self.assertFalse(r.candidate_metadata_acceptable({"public":public|{key:value}},facts,digest))
        for key,value in (("metadata_private_hits",["rule"]),("raw_private_hits",["rule"]),
                          ("decoded_private_hits",["rule"]),("visible_private_hits",["rule"]),
                          ("reasons",["suspicious_metadata"]),("qpdf_structurally_valid",False),
                          ("pdf_single_revision_only",False),("pdf_revision_markers_bound",False),
                          ("text_scan_ok",False),("decoded_scan_ok",False),("embedded_file_count",1)):
            with self.subTest(key=key):
                self.assertFalse(r.candidate_metadata_acceptable(item,facts|{key:value},digest))
                missing={k:v for k,v in facts.items() if k!=key}
                self.assertFalse(r.candidate_metadata_acceptable(item,missing,digest))
        self.assertFalse(r.candidate_metadata_acceptable(item,{},digest))
        self.assertTrue(r.candidate_metadata_acceptable({"public":{}},{"xmp_present":False},digest))

    def test_exact_candidate_metadata(self):
        doc={"id":"new","public":{"pdf":self.p[4:],"sha256":"a"*64,"source_original_sha256":"b"*64,
                                   "source_public_size_bytes":100,"source_original_page_count":1,
                                   "approval_receipt":"https://github.com/example/repo/issues/1"}}
        self.assertEqual(r.candidate_identity(doc),(self.p,"a"*64,100,1))
        doc["public"]["approval_receipt"]=""
        with self.assertRaises(ValueError):
            r.candidate_identity(doc)


    def test_migration_with_second_parent_baseline_and_later_changes(self):
        # Reproduce #403's actual topology: branch starts on older main,
        # corrected main enters via second parent, then routine commits.
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            def git(*args):
                return subprocess.check_output(["git","-C",d,*args],stderr=subprocess.STDOUT).decode().strip()
            def put(rel,value):
                p=root/rel
                p.parent.mkdir(parents=True,exist_ok=True)
                p.write_text(value)
            def commit(label):
                git("add",".")
                git("commit","-m",label)
                return git("rev-parse","HEAD")
            git("init","-b","main")
            git("config","user.email","synthetic@example.invalid")
            git("config","user.name","Synthetic test")
            put("baseline.txt","old")
            old=commit("old main")
            git("checkout","-b","routine")
            put("scripts/routine_publication.py","migration")
            preintegration=commit("initial migration")
            git("checkout","main")
            put("baseline.txt","corrected")
            corrected=commit("main correction")
            git("checkout","routine")
            git("merge","--no-ff","--no-edit","main")
            boundary=git("rev-parse","HEAD")
            with patch.object(r,"ROOT",root),patch.object(r,"MIGRATION_BASE",corrected),patch.object(r,"LEGACY_BASELINES",{old,corrected}),patch.object(r,"MIGRATION_DELTA",frozenset({("A","scripts/routine_publication.py")})):
                for source in (old,corrected):
                    self.assertEqual(r.comparison_base(source,boundary),boundary)
                    with self.assertRaises(ValueError):
                        r.comparison_base(source,preintegration)
                put("later.txt","not part of migration")
                later=commit("later source change")
                self.assertEqual(r.comparison_base(old,later),boundary)
                with self.assertRaises(ValueError):
                    r.classify_delta(r.changes_between(boundary,later))
                git("checkout","main")
                git("merge","--no-ff","--no-edit",boundary)
                main_boundary=git("rev-parse","HEAD")
                self.assertEqual(r.comparison_base(old,main_boundary),main_boundary)


    def test_receipt_migration_modifies_existing_routine(self):
        # The second migration changes an existing routine, not adds it.
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            def git(*args):
                return subprocess.check_output(["git","-C",d,*args],stderr=subprocess.STDOUT).decode().strip()
            def put(rel,value):
                p=root/rel
                p.parent.mkdir(parents=True,exist_ok=True)
                p.write_text(value)
            def commit(label):
                git("add",".")
                git("commit","-m",label)
                return git("rev-parse","HEAD")
            git("init","-b","main")
            git("config","user.email","synthetic@example.invalid")
            git("config","user.name","Synthetic test")
            for status,rel in r.MIGRATION_DELTA:
                if status=="M":
                    put(rel,"before")
            baseline=commit("existing routine")
            paths=sorted(r.MIGRATION_DELTA)
            for status,rel in paths[:-1]:
                put(rel,"restored receipt")
            partial=commit("partial receipt migration")
            status,rel=paths[-1]
            put(rel,"restored receipt")
            migrated=commit("complete receipt migration")
            with patch.object(r,"ROOT",root),patch.object(r,"MIGRATION_BASE",baseline),patch.object(r,"LEGACY_BASELINES",{baseline}):
                with self.assertRaises(ValueError):
                    r.comparison_base(baseline,partial)
                self.assertEqual(r.comparison_base(baseline,migrated),migrated)
                git("checkout","-b","bad",partial)
                put("unapproved.txt","unexpected during migration")
                commit("unsupported migration prefix")
                put(rel,"restored receipt")
                invalid=commit("complete with unsupported change")
                with self.assertRaises(ValueError):
                    r.comparison_base(baseline,invalid)
                git("checkout","main")
                put("unapproved.txt","later")
                later=commit("unexpected later change")
                self.assertEqual(r.comparison_base(baseline,later),migrated)
                with self.assertRaises(ValueError):
                    r.classify_delta(r.changes_between(migrated,later))
