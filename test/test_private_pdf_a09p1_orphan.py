"""Exact detached-link admission: synthetic graph regressions, optional private exact source."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from pypdf.generic import DictionaryObject, NameObject, NumberObject, FloatObject, ArrayObject, TextStringObject, IndirectObject
BASE=Path(__file__).resolve().parent
MODULE=BASE/'private_pdf_preflight.py'
if not MODULE.exists(): MODULE=BASE.parent/'ops/release-pipeline/private_pdf_preflight.py'
spec=importlib.util.spec_from_file_location('a09p1_native',MODULE)
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)

def dic(**kw):
    d=DictionaryObject()
    for k,v in kw.items():d[NameObject('/'+k)]=v
    return d

class Graph:
    is_encrypted=False
    xref_objStm={}
    def __init__(self):
        self.xref={0:{i:i for i in range(1,86)}}
        self.pages=[None]*13
        self.objects={i:dic() for i in range(1,86)}
        self.trailer=dic(Root=IndirectObject(1,0,self))
        for i,(uri,struct,rect) in m.A09P1_LINKS.items():
            self.objects[i]=dic(A=dic(S=NameObject('/URI'),Type=NameObject('/Action'),URI=TextStringObject(uri)),
                BS=dic(W=NumberObject(0)),F=NumberObject(4),Rect=ArrayObject([FloatObject(x) for x in rect]),
                StructParent=NumberObject(struct),Subtype=NameObject('/Link'))
    def get_object(self,ref):return self.objects[ref.idnum]

class TestOrphanURI(unittest.TestCase):
    def setUp(self):
        self.raw=b'x'*252583
        self.graph=Graph()
        self.pin=patch.object(m,'A09P1_SHA',hashlib.sha256(self.raw).hexdigest())
        self.pin.start();self.addCleanup(self.pin.stop)
    def test_exact_orphan_graph_only(self):
        p=m.check_raw_pdf_actions(self.graph,100,exact_a09p1_raw=self.raw)
        self.assertEqual(p['raw_pdf_action_checks'],4)
        self.assertEqual(p['raw_pdf_references'],85)
    def test_default_http_denied(self):
        with self.assertRaisesRegex(ValueError,'unsupported raw URI'):
            m.check_raw_pdf_actions(self.graph,100)
    def test_mutated_source_denied(self):
        with self.assertRaisesRegex(ValueError,'exact original'):
            m.check_raw_pdf_actions(self.graph,100,exact_a09p1_raw=self.raw[:-1]+b'y')
    def test_reachable_reference_denied(self):
        self.graph.objects[1][NameObject('/Annots')]=ArrayObject([IndirectObject(47,0,self.graph)])
        with self.assertRaisesRegex(ValueError,'referenced'):
            m.check_raw_pdf_actions(self.graph,100,exact_a09p1_raw=self.raw)
    def test_other_unreachable_object_reference_denied(self):
        self.graph.objects[2][NameObject('/Annots')]=ArrayObject([IndirectObject(48,0,self.graph)])
        with self.assertRaisesRegex(ValueError,'referenced'):
            m.check_raw_pdf_actions(self.graph,100,exact_a09p1_raw=self.raw)
    def test_changed_uri_denied(self):
        self.graph.objects[47]['/A'][NameObject('/URI')]=TextStringObject('http://example.test/')
        with self.assertRaisesRegex(ValueError,'detached URI identity'):
            m.check_raw_pdf_actions(self.graph,100,exact_a09p1_raw=self.raw)
    def test_other_http_actions_denied(self):
        self.graph.objects[2]=dic(S=NameObject('/URI'),Type=NameObject('/Action'),URI=TextStringObject('http://example.test/'))
        with self.assertRaisesRegex(ValueError,'unsupported raw URI'):
            m.check_raw_pdf_actions(self.graph,100,exact_a09p1_raw=self.raw)
    def test_chained_action_denied(self):
        self.graph.objects[47]['/A'][NameObject('/Next')]=dic()
        with self.assertRaisesRegex(ValueError,'detached URI identity'):
            m.check_raw_pdf_actions(self.graph,100,exact_a09p1_raw=self.raw)
    def test_unknown_xref_inventory_denied(self):
        self.graph.xref[0][86]=86
        with self.assertRaisesRegex(ValueError,'complete object inventory'):
            m.check_raw_pdf_actions(self.graph,100,exact_a09p1_raw=self.raw)
    def test_mixed_profiles_denied(self):
        with self.assertRaisesRegex(ValueError,'cannot be combined'):
            m.check_raw_pdf_actions(self.graph,100,exact_a09p1_raw=self.raw,allow_ordinary_mailto=True)

class TestBoundOrphanURI(unittest.TestCase):
    def setUp(self):
        adapter=MODULE.with_name("verify_bound_preflight.py")
        sp=importlib.util.spec_from_file_location('adapter',adapter);self.a=importlib.util.module_from_spec(sp);sp.loader.exec_module(self.a)
        self.sha=m.A09P1_SHA
        self.i={"schema":"cannainsider-private-cloud-intake-v1","status":"intake_bytes_verified","connector_snapshot_match":True,
            "materialized_bytes_verified":True,"publication_authorized":False,"published":False,
            "document_id":"doc-cz-dec25-a-09-p1-f80be0b481ef","candidate":{"sha256":self.sha,"size_bytes":252583,"revision_id":"fixture-revision"},"declared_page_count":13}
        self.b={"schema":"cannainsider-publisher-runtime-binding-v1","backend":"qpdf-pypdf-pymupdf-poppler-free-v1",
            "image":"fixture-pinned-image","module_sha256":self.a._A09P1_SUCCESSOR[0],"policy_sha256":self.a._A09P1_SUCCESSOR[1]}
        self.r={"schema":"cannainsider-cloud-simple-pdf-preflight-v1","status":"development_preflight_completed","development_candidate":True,
            "contextual_review_required":True,"policy_authenticated":False,"publication_authorized":False,"published":False,
            "document_id":self.i["document_id"],"candidate_sha256":self.sha,"candidate_size_bytes":252583,"source_revision_id":"fixture-revision",
            "pages":13,"policy_sha256":self.b["policy_sha256"],"qpdf_backend":"qpdf_cli","revision_profile":"single_revision",
            "checks":["qpdf_check","pypdf_strict","pymupdf_no_repair","qpdf_pypdf_text_and_structure_bound","sealed_exact_bytes"],
            "navigation":{"exact_a09p1_orphan_uri_profile":m.A09P1_ORPHAN_PROFILE,"orphan_http_uri_objects":2,"https_links":0,"outline_entries":0,
                "signature_widgets":0,"signature_fields":0,"signed_values":0,"signature_objects":[],"signature_trust_review_required":False,
                "uri_context_review_required":False,"raw_pdf_action_checks":4,"raw_pdf_references":85,"raw_pdf_action_checks_completed":True}}
    def invoke(self):
        serialize=lambda x:json.dumps(x,sort_keys=True).encode()
        i,b=serialize(self.i),serialize(self.b)
        self.r["publisher_runtime_binding"]={"schema":"cannainsider-publisher-bound-structural-evidence-v1",
            "binding_sha256":self.a.sha(b),"image":self.b["image"],"local_image_id":"fixture-config",
            "module_sha256":self.b["module_sha256"],"intake_sha256":self.a.sha(i),"backend":self.b["backend"],
            "production_ready":False,"publication_authorized":False}
        r=serialize(self.r)
        return self.a.check_receipt(r,i,receipt_sha256=self.a.sha(r),intake_sha256=self.a.sha(i),binding_raw=b,binding_sha256=self.a.sha(b),config_sha256="fixture-config")
    def test_exact_profile_receipt_not_authority(self):
        v=self.invoke()
        self.assertEqual(v["status"],"bound_structural_receipt_compatible")
        self.assertFalse(v["publication_authorized"])
        self.assertFalse(v["production_ready"])
    def test_missing_or_changed_marker(self):
        for k,v in (("orphan_http_uri_objects",1),("raw_pdf_references",84),("https_links",1),("uri_context_review_required",True)):
            with self.subTest(field=k):
                saved=self.r["navigation"][k];self.r["navigation"][k]=v
                with self.assertRaises((ValueError,KeyError)):self.invoke()
                self.r["navigation"][k]=saved
    def test_foreign_source_pins(self):
        self.b["module_sha256"]=self.a._A06_SUCCESSOR[0]
        with self.assertRaisesRegex(ValueError,"bound source/policy"):self.invoke()
    def test_extra_marker_denied(self):
        self.r["navigation"]["reviewed_legacy_uri_links"]=2
        with self.assertRaises(ValueError):self.invoke()

if __name__=='__main__':unittest.main()
