"""Regression tests for the incremental mirror planner and exact R2 staging."""
import importlib.util
import base64
import hashlib
import pathlib
import tempfile
import unittest
from unittest.mock import patch
import subprocess
HERE=pathlib.Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location("sync",HERE/"sync-public-mirrors.py")
s=importlib.util.module_from_spec(spec);spec.loader.exec_module(s)
def doc(n,b=None):
    if b is None:b=("%PDF-1.4 "+n).encode()
    return {"id":"doc-"+n,"issue_date":"2026-12-10","user_title":"CZ "+n,"title_en":"EN "+n,
            "document_type":"user_submission","submission_side":"outgoing_from_user_or_alliance",
            "public":{"pdf":"documents/"+n+".pdf","sha256":s.digest(b),"source_public_size_bytes":len(b),
                      "verification_status":"published","approval_receipt":"https://example.test/receipt"}}
def reg(*docs):return {"documents":list(docs)}
def uni(*docs):return reg(*[{"id":d["id"],"pdf":"/"+d["public"]["pdf"],"sha256":d["public"]["sha256"]} for d in docs])
def manifest(*items):return {"schema_version":1,"documents":list(items)}
def run(old,new,m,c,u,paths=()):
    return s.plan(old,new,m,{"archive_pdf_paths":list(paths)},c,u,"a"*40,"b"*40,123)
class SyncTests(unittest.TestCase):
    def test_append_and_repair_independent(self):
        a,b=doc("a"),doc("b");changed=doc("a",b"%PDF-1.4 repaired")
        new,added,pending,deferred,already=run(reg(a),reg(changed,b),manifest(),reg(a),uni(a))
        self.assertEqual([x["canonical"] for x in added],[b]);self.assertEqual(new["documents"],added)
        self.assertEqual(deferred,[{"id":a["id"],"reason":"existing_id_change_separate_lane"}])
        self.assertFalse(pending or already)
    def test_noop_unchanged(self):
        a=doc("a");m=s.descriptor(a,"a"*40,"b"*40,123)
        out,added,pending,deferred,already=run(reg(a),reg(a),manifest(m),reg(a),uni(a))
        self.assertEqual(out,manifest(m));self.assertFalse(added or pending or deferred or already)
    def test_pending_and_already_live_are_not_duplicate(self):
        a,b=doc("a"),doc("b");m=s.descriptor(b,"a"*40,"b"*40,123)
        out,added,pending,_,already=run(reg(a),reg(a,b),manifest(m),reg(a),uni(a))
        self.assertEqual(pending,[m]);self.assertFalse(added or already)
        _,added,pending,_,already=run(reg(a),reg(a,b),manifest(m),reg(a,b),uni(a,b))
        self.assertEqual(already,[b["id"]]);self.assertFalse(added or pending)
    def test_reject_unapproved_path_collision_and_lost_prior(self):
        a,b=doc("a"),doc("b")
        with self.assertRaises(ValueError):run(reg(a),reg(b),manifest(),reg(a),uni(a))
        with self.assertRaises(ValueError):run(reg(a),reg(a,b),manifest(),reg(a),uni(a),["/web/documents/b.pdf"])
        b["public"]["approval_receipt"]=""
        c=doc("c");_,added,_,deferred,_=run(reg(a),reg(a,b,c),manifest(),reg(a),uni(a))
        self.assertEqual([x["canonical"] for x in added],[c])
        self.assertEqual(deferred,[{"id":b["id"],"reason":"new_document_requires_exact_public_identity"}])
    def test_exact_binary_blob_avoids_raw_cli_transcoding(self):
        b=b"%PDF-1.4\x00\xff\xfe\r\n"
        h=hashlib.sha1(b"blob "+str(len(b)).encode()+b"\x00"+b).hexdigest()
        tree={"documents/a.pdf":{"type":"blob","mode":"100644","sha":h,"size":len(b)}}
        obj={"sha":h,"size":len(b),"encoding":"base64","content":base64.b64encode(b).decode()}
        with patch.object(s,"api",return_value=obj) as api,patch.object(s.transport,"live",return_value=b):
            self.assertEqual(s.public_blob("documents/a.pdf","a"*40,tree),b)
            api.assert_called_once_with("git/blobs/"+h)
        with patch.object(s,"api",return_value={**obj,"content":base64.b64encode(b"wrong").decode()}),patch.object(s.transport,"live",return_value=b):
            with self.assertRaises(ValueError):s.public_blob("documents/a.pdf","a"*40,tree)
    def test_r2_retains_exact_existing_and_rejects_mismatch(self):
        d=doc("a");b=b"%PDF-1.4 a";m=s.descriptor(d,"a"*40,"b"*40,123)
        for actual in [b,b"wrong"]:
            calls=[]
            def cli(args,**kw):
                calls.append(args[4])
                pathlib.Path(args[args.index("--file")+1]).write_bytes(actual)
                return subprocess.CompletedProcess(args,0,"","")
            with tempfile.TemporaryDirectory() as tmp,patch.object(s.subprocess,"run",side_effect=cli):
                if actual==b:self.assertEqual(s.stage_objects([m],{s.digest(b):b},pathlib.Path("wrangler.js"),pathlib.Path(tmp))[0]["action"],"retained")
                else:
                    with self.assertRaises(ValueError):s.stage_objects([m],{s.digest(b):b},pathlib.Path("wrangler.js"),pathlib.Path(tmp))
                self.assertEqual(calls,["get"])
    def test_r2_only_explicit_absence_allows_put_and_readback(self):
        d=doc("a");b=b"%PDF-1.4 a";m=s.descriptor(d,"a"*40,"b"*40,123)
        for error in ["The specified key does not exist","403 permission denied"]:
            calls=[]
            def cli(args,**kw):
                verb=args[4];calls.append(verb)
                if len(calls)==1:return subprocess.CompletedProcess(args,1,"",error)
                if verb=="get":pathlib.Path(args[args.index("--file")+1]).write_bytes(b)
                return subprocess.CompletedProcess(args,0,"","")
            with tempfile.TemporaryDirectory() as tmp,patch.object(s.subprocess,"run",side_effect=cli):
                if error.startswith("403"):
                    with self.assertRaises(ValueError):s.stage_objects([m],{s.digest(b):b},pathlib.Path("wrangler.js"),pathlib.Path(tmp))
                    self.assertEqual(calls,["get"])
                else:
                    self.assertEqual(s.stage_objects([m],{s.digest(b):b},pathlib.Path("wrangler.js"),pathlib.Path(tmp))[0]["action"],"uploaded")
                    self.assertEqual(calls,["get","put","get"])
if __name__=="__main__":unittest.main()
