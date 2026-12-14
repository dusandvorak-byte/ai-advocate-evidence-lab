"""Exercise exact metadata restoration without rendering or rewriting any PDF."""
import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"scripts"))
import historical_validation_metadata as h

class HistoricalMetadataTests(unittest.TestCase):
    def fixture(self,root):
        files,registry,report,inventory={}, {"documents":[]}, {"documents":[],"hard_failure_count":0,"hard_failures":[]}, {}
        for supplement,key,generated,original,kind,pages in h.PINS:
            rel=h.PREFIX+supplement+".json"
            target="documents/"+key+".pdf"
            public={"pdf":None if kind=="state" else target,"intended_pdf":target,"sha256":None,
                    "source_original_sha256":original,"source_manifest":rel,"verification_status":"pending"}
            files.setdefault(rel,{"documents":[]})["documents"].append({"id":key,"public":public})
            final=copy.deepcopy(public)
            final.update(pdf=target,sha256=generated,source_original_page_count=pages)
            registry["documents"].append({"id":key,"public":final})
            inventory[target]=generated
            if kind!="ekk":
                report["documents"].append({"id":key,"registered":True,"public_path":target,
                    "input_sha256":generated,"output_sha256":generated,"changed":False,
                    "known_private_identifier_hits_after":[],"decoded_private_identifier_hits_after":[]})
        for rel,data in files.items():
            p=root/rel
            p.parent.mkdir(parents=True,exist_ok=True)
            p.write_text(json.dumps(data))
        return registry,report,inventory

    def test_exact_receipts_restore_only_source_metadata(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            registry,report,inventory=self.fixture(root)
            before=copy.deepcopy((registry,report,inventory))
            self.assertEqual(h.restore(root,registry,report,inventory),6)
            self.assertEqual((registry,report,inventory),before)
            for supplement,key,generated,original,kind,pages in h.PINS:
                row=h.one(json.loads((root/(h.PREFIX+supplement+".json")).read_bytes())["documents"],key)["public"]
                self.assertEqual(row["sha256"],generated)
                self.assertEqual(row["source_original_sha256"],original)
                self.assertIn("not_byte_identical_original",row["verification_status"])
            self.assertEqual(h.restore(root,registry,report,inventory),6)

    def test_changed_input_or_output_or_policy_row_fails_without_partial_writes(self):
        for mutation in ("input","output","original","missing_row","private_hit"):
            with self.subTest(mutation=mutation), tempfile.TemporaryDirectory() as d:
                root=Path(d)
                registry,report,inventory=self.fixture(root)
                before={p:p.read_bytes() for p in root.rglob("*.json")}
                if mutation=="input":
                    report["documents"][-1]["input_sha256"]="f"*64
                elif mutation=="output":
                    inventory[registry["documents"][-1]["public"]["pdf"]]="f"*64
                elif mutation=="original":
                    registry["documents"][-1]["public"]["source_original_sha256"]="f"*64
                elif mutation=="missing_row":
                    report["documents"].pop()
                else:
                    report["documents"][-1]["decoded_private_identifier_hits_after"]=["synthetic"]
                with self.assertRaises(ValueError):
                    h.restore(root,registry,report,inventory)
                self.assertTrue(all(p.read_bytes()==data for p,data in before.items()))
