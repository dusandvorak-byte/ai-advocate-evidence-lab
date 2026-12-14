"""Synthetic tests: exact append scope, not private-intake or release authority."""
from pathlib import Path
import sys
import tempfile
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"scripts"))
import routine_publication as r

class RoutineTests(unittest.TestCase):
    def setUp(self):
        self.s="project-memory/documents-2026-supplement-2026-12-15.json"
        self.p="web/documents/2026-12-15/approved-copy.pdf"
        self.delta=[("A",self.s),("A",self.p),("M",r.MANIFEST),("M",r.TRANSLATIONS)]
    def test_append_and_no_change(self):
        self.assertEqual(r.classify_delta(self.delta)[:2],({self.s},{self.p}))
        self.assertEqual(r.classify_delta([]),(set(),set(),set()))
    def test_no_overwrites_or_unbound_changes(self):
        for delta in [[("M",self.p)],[("D",self.p)],[("A",self.p)],[("M",r.DECEMBER)],
                      self.delta+[("M","scripts/publication_redaction.py")],
                      self.delta+[("A","web/unapproved.pdf")]]:
            with self.subTest(delta=delta),self.assertRaises(ValueError):
                r.classify_delta(delta)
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
    def test_exact_candidate_metadata(self):
        doc={"id":"new","public":{"pdf":self.p[4:],"sha256":"a"*64,"source_original_sha256":"b"*64,
                                   "source_public_size_bytes":100,"source_original_page_count":1,
                                   "approval_receipt":"https://github.com/example/repo/issues/1"}}
        self.assertEqual(r.candidate_identity(doc),(self.p,"a"*64,100,1))
        doc["public"]["approval_receipt"]=""
        with self.assertRaises(ValueError):
            r.candidate_identity(doc)
