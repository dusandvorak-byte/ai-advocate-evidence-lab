"""Fixed V9 cover generation preserves old data modules and rejects extra paths."""
import hashlib
import importlib.util
import io
from pathlib import Path
import tempfile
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

if __name__=="__main__":unittest.main()
