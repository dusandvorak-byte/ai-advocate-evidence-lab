"""Identity/compatibility adapter only; not a PDF inspector or authorization.
Expected receipt hash must come from the independently authenticated private
runner result, not from an untrusted file that presents itself as a receipt.
"""
import argparse
import hashlib
import json
import re
from pathlib import Path

def sha(raw):
    return hashlib.sha256(raw).hexdigest()

def exact(value, expected, label):
    if value != expected or type(value) is not type(expected):
        raise ValueError(f"{label} mismatch")

# Exact predecessor/successor policy pairs; do not accept mixed pairs.
_A06_PREDECESSOR = ("8aaf3b61c08291a44b6c75e28cf6fc633e3b1324bcf194147031a271383dc937", "668a7d937cac7e874427761bd1bb8d00d698a037cc8b1c0a3ae70b19e171347a")
_A06_SUCCESSOR = ("5e4d873a9e6d381c24f83fb0ac254384c669e63be5bf1f69bd0893d9ea682642", "b75e0739127c504929894fad9be3a6bf25ab457001dda2a8c35f3a9b49c55d20")

_A09P1_SUCCESSOR = ("4ef7bdc0f7fc9c3b549a7291560d2d0570269dcb91f2176383f4f504522c395e", "e2bc640245cc8460465ffd742fdcb6c1a20b161e93d7f8b475640ae43eb68b2f")

_IN71_SUCCESSOR = ('7eff1c126a81f6cb7203daeca529c5dc0d20196daeba42f3bccde0573384fe7d', 'b797ae83044ea97dfcfea1b93c9074d2040cbb63cad286e160b4e067c1b89b33')
_OUT82_SUCCESSOR = ('ab85a35ff901fddb44a1f601f53c3e85f395fc2d0e2660f77b4374975bc0d1c9', 'b6a74727d7ede894310fda8d1a088e81ada585886a8d94a03de46dfa1ab2c342')

def check_receipt(receipt_raw, intake_raw, *, receipt_sha256, intake_sha256,
                  binding_raw, binding_sha256, config_sha256):
    exact(sha(receipt_raw), receipt_sha256, "authenticated structural receipt")
    exact(sha(intake_raw), intake_sha256, "authenticated intake receipt")
    exact(sha(binding_raw), binding_sha256, "approved installed binding")
    r, i, b = map(json.loads, (receipt_raw, intake_raw, binding_raw))
    exact(set(b), {"schema", "backend", "image", "module_sha256", "policy_sha256"}, "binding fields")
    exact(b["schema"], "cannainsider-publisher-runtime-binding-v1", "binding schema")
    exact(b["backend"], "qpdf-pypdf-pymupdf-poppler-free-v1", "backend")
    exact(i["schema"], "cannainsider-private-cloud-intake-v1", "intake schema")
    exact(i["status"], "intake_bytes_verified", "intake state")
    for f in ("connector_snapshot_match", "materialized_bytes_verified"):
        exact(i[f], True, f)
    for f in ("publication_authorized", "published"):
        exact(i[f], False, f)
        exact(r[f], False, f)
    exact(r["schema"], "cannainsider-cloud-simple-pdf-preflight-v1", "receipt schema")
    exact(r["status"], "development_preflight_completed", "structural state")
    exact(r["development_candidate"], True, "candidate marker")
    exact(r["contextual_review_required"], True, "contextual gate")
    exact(r["policy_authenticated"], False, "policy marker")
    exact(r["document_id"], i["document_id"], "document")
    for rf, inf in (("candidate_sha256","sha256"), ("candidate_size_bytes","size_bytes"),
                    ("source_revision_id","revision_id")):
        exact(r[rf], i["candidate"][inf], rf)
    exact(r["pages"], i["declared_page_count"], "pages")
    exact(r["policy_sha256"], b["policy_sha256"], "policy")
    required = {"qpdf_check", "pypdf_strict", "pymupdf_no_repair",
                "qpdf_pypdf_text_and_structure_bound", "sealed_exact_bytes"}
    if not required.issubset(r["checks"]):
        raise ValueError("mandatory checks absent")
    runtime = r["publisher_runtime_binding"]
    exact(runtime, {"schema":"cannainsider-publisher-bound-structural-evidence-v1",
                    "binding_sha256":binding_sha256, "image":b["image"],
                    "local_image_id":config_sha256, "module_sha256":b["module_sha256"],
                    "intake_sha256":intake_sha256, "backend":b["backend"],
                    "production_ready":False, "publication_authorized":False}, "runtime binding")
    if r["candidate_sha256"] == "470414f9b4fb7d220d97fa556064d4d192f3c7f5025936b695c27066e64c7922" or r.get("decoded_bytes",0) > 128*1024**2:
        exact((b["module_sha256"], b["policy_sha256"]), _OUT82_SUCCESSOR, "OUT82 bound source/policy")
        exact(r["candidate_sha256"], "470414f9b4fb7d220d97fa556064d4d192f3c7f5025936b695c27066e64c7922", "OUT82 digest")
        exact(r["candidate_size_bytes"], 9090164, "OUT82 size")
        exact(r["pages"], 62, "OUT82 pages")
        exact(r["decoded_bytes"], 135016386, "OUT82 decoded resources")
        exact(r["revision_profile"], "single_revision", "OUT82 revision profile")
        exact(r["qpdf_backend"], "qpdf_cli", "OUT82 native check")
    nav = r["navigation"]
    exact(nav["raw_pdf_action_checks_completed"], True, "raw action check")
    for f in ("signature_trust_review_required","uri_context_review_required"):
        if type(nav[f]) is not bool:
            raise ValueError(f"{f} not boolean")
    if nav["signature_objects"] or nav["signature_fields"] or nav["signed_values"]:
        exact(nav["signature_trust_review_required"], True, "signature gate")
    if nav["https_links"] or nav.get("reviewed_legacy_uri_links", 0):
        exact(nav["uri_context_review_required"], True, "URI gate")
    mk69581_marker = ("exact_mk69581_uri_profile" in nav or
                      r["candidate_sha256"] == "63647036cc8323f5d4213a06dd887180031490604027b61c81008e2723ad2331")
    if mk69581_marker:
        exact(r["candidate_sha256"],"63647036cc8323f5d4213a06dd887180031490604027b61c81008e2723ad2331","MK69581 exact identity")
        exact(r["candidate_size_bytes"],272778,"MK69581 size")
        exact(r["pages"],3,"MK69581 pages")
        exact(r["document_id"],"doc-cz-mk-2024-09-05-mk-69581-2024-socns","MK69581 document identity")
        if (b["module_sha256"], b["policy_sha256"]) not in {
            ("6b960e07220c298c664f64ba33cc4ae37707240b095004fcf4170b74d2622012", "447ef08ce5d06e54280b749a97364cfc566d7965b2003e3bec5ba0ea05027960"),
            _A06_PREDECESSOR, _A06_SUCCESSOR, _A09P1_SUCCESSOR, _IN71_SUCCESSOR, _OUT82_SUCCESSOR,
        }:
            raise ValueError("MK69581 exact module/policy mismatch")
        exact(r["revision_profile"],"single_revision","MK69581 revision")
        exact(r["qpdf_backend"],"qpdf_cli","MK69581 strict QPDF backend")
        exact(nav["exact_mk69581_uri_profile"],"exact_mk69581_single_revision_one_official_historical_mailto_v1","MK69581 URI profile")
        expected={"reviewed_legacy_uri_links":1,"https_links":0,"outline_entries":0,
                  "signature_widgets":0,"signature_fields":0,"signed_values":0,
                  "signature_objects":[],"signature_trust_review_required":False,
                  "uri_context_review_required":True,"raw_pdf_action_checks":2,
                  "raw_pdf_references":115}
        for k,v in expected.items(): exact(nav[k],v,k)
        if (set(nav) != set(expected) | {"raw_pdf_action_checks_completed","exact_mk69581_uri_profile"}
                or "qpdf_exact_linearization_warning_reviewed" in r["checks"]):
            raise ValueError("mixed or unexpected MK69581 exception markers")
    elif ("exact_mk_annex_uri_profile" in nav or r["candidate_sha256"] in {
            "062eb8434c118d36af466cc66f6a80e30f42de248b19fda8cef19c96458c7fff",
            "185800c980cb925e811245eb8f8cf81a0ebf2502571d2d609935defae5d72fb3"}):
        allowed = {
            "062eb8434c118d36af466cc66f6a80e30f42de248b19fda8cef19c96458c7fff": (122193, 3, "doc-cz-mk-2015-12-02-mk-73197-2015-oc", 124),
            "185800c980cb925e811245eb8f8cf81a0ebf2502571d2d609935defae5d72fb3": (124868, 2, "doc-cz-mk-2013-07-23-mk-34460-2013-oc", 117),
        }
        if r["candidate_sha256"] not in allowed:
            raise ValueError("MK annex exact receipt identity mismatch")
        size, pages, document_id, refs = allowed[r["candidate_sha256"]]
        exact(r["candidate_size_bytes"], size, "MK annex size")
        exact(r["pages"], pages, "MK annex pages")
        exact(r["document_id"], document_id, "MK annex document identity")
        if (b["module_sha256"], b["policy_sha256"]) not in {_A06_PREDECESSOR, _A06_SUCCESSOR, _A09P1_SUCCESSOR, _IN71_SUCCESSOR, _OUT82_SUCCESSOR}:
            raise ValueError("MK annex exact module/policy mismatch")
        exact(r["revision_profile"], "single_revision", "MK annex revision")
        exact(r["qpdf_backend"], "qpdf_cli", "MK annex strict QPDF backend")
        expected = {"exact_mk_annex_uri_profile": "exact_mk73197_mk34460_single_revision_official_mailto_v1",
                    "reviewed_legacy_uri_links": 1, "https_links": 0, "outline_entries": 0,
                    "signature_widgets": 0, "signature_fields": 0, "signed_values": 0,
                    "signature_objects": [], "signature_trust_review_required": False,
                    "uri_context_review_required": True, "raw_pdf_action_checks": 2,
                    "raw_pdf_references": refs, "raw_pdf_action_checks_completed": True}
        exact(set(nav), set(expected), "MK annex closed navigation fields")
        for k, v in expected.items(): exact(nav[k], v, k)
        if "qpdf_exact_linearization_warning_reviewed" in r["checks"]:
            raise ValueError("mixed MK annex exception markers")
    elif ("exact_a06_uri_profile" in nav or
          r["candidate_sha256"] == "90f2fa574bb8032e0736d8f49ff096545f69105104ae39fdbae481a431ce16f3"):
        exact(r["candidate_sha256"], "90f2fa574bb8032e0736d8f49ff096545f69105104ae39fdbae481a431ce16f3", "A06 exact identity")
        exact(r["candidate_size_bytes"], 134654, "A06 size")
        exact(r["pages"], 2, "A06 pages")
        exact(r["document_id"], "doc-cz-dec25-a-06-90f2fa574bb8", "A06 document identity")
        if (b["module_sha256"], b["policy_sha256"]) not in {_A06_SUCCESSOR,_A09P1_SUCCESSOR,_IN71_SUCCESSOR, _OUT82_SUCCESSOR}: raise ValueError("A06 exact module/policy mismatch")
        exact(r["revision_profile"], "hybrid_xref_candidate", "A06 exact hybrid revision")
        exact(r["qpdf_backend"], "qpdf_cli", "A06 strict QPDF backend")
        expected = {"exact_a06_uri_profile": "exact_a06_hybrid_three_reviewed_mailto_v1",
                    "reviewed_legacy_uri_links": 3, "https_links": 0, "outline_entries": 0,
                    "signature_widgets": 0, "signature_fields": 0, "signed_values": 0,
                    "signature_objects": [], "signature_trust_review_required": False,
                    "uri_context_review_required": True, "raw_pdf_action_checks": 6,
                    "raw_pdf_references": 139, "raw_pdf_action_checks_completed": True}
        exact(set(nav), set(expected), "A06 closed navigation fields")
        for k, v in expected.items(): exact(nav[k], v, k)
        if "qpdf_exact_linearization_warning_reviewed" in r["checks"]:
            raise ValueError("A06 mixed exception markers")
    elif ("exact_a09p1_orphan_uri_profile" in nav or "orphan_http_uri_objects" in nav or
          r["candidate_sha256"] == "f80be0b481efa31011554d8354331510ba7325b60851273f3b664d3dd28aefea"):
        exact(r["candidate_sha256"], "f80be0b481efa31011554d8354331510ba7325b60851273f3b664d3dd28aefea", "A09P1 exact identity")
        exact(r["candidate_size_bytes"],252583,"A09P1 size")
        exact(r["pages"],13,"A09P1 pages")
        exact(r["document_id"],"doc-cz-dec25-a-09-p1-f80be0b481ef","A09P1 document identity")
        if (b["module_sha256"],b["policy_sha256"]) not in {_A09P1_SUCCESSOR,_IN71_SUCCESSOR, _OUT82_SUCCESSOR}: raise ValueError("A09P1 bound source/policy mismatch")
        exact(r["revision_profile"],"single_revision","A09P1 strict revision")
        exact(r["qpdf_backend"],"qpdf_cli","A09P1 strict QPDF")
        expected={"exact_a09p1_orphan_uri_profile":"exact_a09p1_two_unreferenced_http_actions_v1",
            "orphan_http_uri_objects":2,"https_links":0,"outline_entries":0,
            "signature_widgets":0,"signature_fields":0,"signed_values":0,"signature_objects":[],
            "signature_trust_review_required":False,"uri_context_review_required":False,
            "raw_pdf_action_checks":4,"raw_pdf_references":85,"raw_pdf_action_checks_completed":True}
        exact(set(nav),set(expected),"A09P1 closed navigation fields")
        for k,v in expected.items(): exact(nav[k],v,k)
        if "qpdf_exact_linearization_warning_reviewed" in r["checks"]: raise ValueError("A09P1 mixed exception markers")
    elif (r.get("revision_profile") == "single_revision_visible_bare_mailto_v1" or
          any(k.startswith("ordinary_mailto_") for k in nav)):
        if (b["module_sha256"], b["policy_sha256"]) not in {_A06_SUCCESSOR,_A09P1_SUCCESSOR,_IN71_SUCCESSOR, _OUT82_SUCCESSOR}: raise ValueError("ordinary mailto bound module/policy mismatch")
        exact(r["revision_profile"], "single_revision_visible_bare_mailto_v1", "ordinary mailto strict revision")
        exact(r["qpdf_backend"], "qpdf_cli", "ordinary mailto strict QPDF backend")
        expected = {"ordinary_mailto_profile": "single_revision_visible_bare_mailto_v1",
                    "signature_widgets": 0, "signature_fields": 0, "signed_values": 0,
                    "signature_objects": [], "signature_trust_review_required": False,
                    "uri_context_review_required": True, "raw_pdf_action_checks_completed": True}
        counters = {"https_links", "outline_entries", "raw_pdf_action_checks", "raw_pdf_references",
                    "ordinary_mailto_links", "ordinary_mailto_raw_links"}
        digests = {"ordinary_mailto_link_set_sha256", "ordinary_mailto_raw_link_set_sha256"}
        exact(set(nav), set(expected) | counters | digests, "ordinary mailto closed navigation fields")
        for k, value in expected.items(): exact(nav[k], value, k)
        for k in counters:
            if type(nav[k]) is not int or nav[k] < 0: raise ValueError("ordinary mailto invalid navigation counter")
        for k in digests:
            if type(nav[k]) is not str or re.fullmatch(r"[0-9a-f]{64}", nav[k]) is None: raise ValueError("ordinary mailto invalid comparison digest")
        if not (0 < nav["ordinary_mailto_links"] == nav["ordinary_mailto_raw_links"] <= nav["raw_pdf_references"]
                and nav["raw_pdf_action_checks"] >= 2 * nav["ordinary_mailto_links"]):
            raise ValueError("ordinary mailto raw/native count mismatch")
        exact(nav["ordinary_mailto_link_set_sha256"], nav["ordinary_mailto_raw_link_set_sha256"], "ordinary mailto raw/native identity")
        if "qpdf_exact_linearization_warning_reviewed" in r["checks"]: raise ValueError("ordinary mailto mixed exception markers")
    elif (r.get("revision_profile") == "signed_visible_in20_xref_candidate"
            or "reviewed_legacy_uri_links" in nav or "reviewed_horizontal_rule_overlap_pixels" in nav):
        exact(r["revision_profile"],"signed_visible_in20_xref_candidate","reviewed IN20 profile")
        exact(r["candidate_sha256"],"021babfa9d2b5b8a625ded418b646c1522e120466ba134ce851ded2fbe436368","reviewed IN20 identity")
        exact(r["candidate_size_bytes"],222306,"reviewed IN20 size")
        exact(nav["reviewed_legacy_uri_links"],2,"reviewed IN20 links")
        exact(nav["reviewed_horizontal_rule_overlap_pixels"],110,"reviewed IN20 overlap")
        exact(nav["https_links"],0,"reviewed IN20 HTTPS count")
        exact(nav["uri_context_review_required"],True,"reviewed IN20 URI gate")
        exact(nav["signature_trust_review_required"],True,"reviewed IN20 signature gate")
    if (r.get("revision_profile") == "exact_itext_visible_classic_signature_v1"
            or "verified_classic_internal_destination" in nav or "verified_classic_absent_xref_count" in nav):
        exact(r["revision_profile"],"exact_itext_visible_classic_signature_v1","classic reviewed profile")
        allowed={"b548fcf2b04c17b6c5fbb4d20c4e6024511c75ca0792cf89394eec47e8ee1719":(142007,9),"5368d92c09eadd130afa566e54ab7c0b4bffd7cc2608514eadfe818bc7ca8a35":(126348,6)}
        if r["candidate_sha256"] not in allowed: raise ValueError("classic reviewed identity mismatch")
        size,count=allowed[r["candidate_sha256"]]
        exact(r["candidate_size_bytes"],size,"classic reviewed size")
        exact(nav["verified_classic_internal_destination"],True,"classic internal destination")
        exact(nav["verified_classic_absent_xref_count"],count,"classic sparse xref count")
        exact(nav["signature_trust_review_required"],True,"classic signature gate")
        exact(nav["signature_fields"],1,"classic signature field")
        exact(nav["signed_values"],1,"classic signed value")
        exact(nav["signature_widgets"],1,"classic signature widget")
        exact(nav["https_links"],0,"classic HTTPS count")
        exact(nav["uri_context_review_required"],False,"classic URI gate")
    linearized_markers={"exact_linearized_xref_rows","exact_linearized_full_signed_range","qpdf_final_exit_code","qpdf_linearization_warning_count","qpdf_linearization_warning_sha256","qpdf_strict_final_pass"}
    linearized_allowed={
        "fc73ed0c958ef3c5c296e5d22a0da406da9153ab2809264f97e4e4480c97a4ce":(169236,74,24,"4a25e9f053bd46a93a5a17f9c6922b8905fe88ca7f9f62e60be1920db56e8d56",4,14),
        "0f76707a63f4c8db8f7dfda02d5f5cc5c33c2543b079a7cfb82faf402a2ccd0d":(182992,80,25,"55b59c1d747c96fc00a784052f5512cf12d8f629802f497c1b40c8c3afde313d",6,20)}
    if (r.get("revision_profile")=="exact_adobe_linearized_signed_hint_warning_v1"
            or linearized_markers.intersection(nav)
            or r.get("qpdf_backend")=="qpdf_cli_exact_linearization_warning"
            or "qpdf_exact_linearization_warning_reviewed" in r["checks"]
            or r["candidate_sha256"] in linearized_allowed):
        exact(r["revision_profile"],"exact_adobe_linearized_signed_hint_warning_v1","linearized profile")
        if r["candidate_sha256"] not in linearized_allowed: raise ValueError("linearized reviewed identity mismatch")
        size,count,wcount,wsha,pages,sigx=linearized_allowed[r["candidate_sha256"]]
        exact(r["candidate_size_bytes"],size,"linearized reviewed size")
        exact(r["pages"],pages,"linearized reviewed pages")
        exact(r["qpdf_backend"],"qpdf_cli_exact_linearization_warning","linearized backend")
        if "qpdf_exact_linearization_warning_reviewed" not in r["checks"]: raise ValueError("linearized warning check absent")
        exact(nav["qpdf_final_exit_code"],3,"linearized exact final exit")
        exact(nav["qpdf_strict_final_pass"],False,"linearized strict final disposition")
        exact(nav["exact_linearized_xref_rows"],count,"linearized exact inventory")
        exact(nav["exact_linearized_full_signed_range"],True,"linearized signed range")
        exact(nav["qpdf_linearization_warning_count"],wcount,"linearized warning count")
        exact(nav["qpdf_linearization_warning_sha256"],wsha,"linearized warning digest")
        exact(nav["signature_trust_review_required"],True,"linearized signature review gate")
        exact(nav["signature_fields"],1,"linearized field count")
        exact(nav["signed_values"],1,"linearized signed value count")
        exact(nav["signature_widgets"],1,"linearized signature widget count")
        exact(nav["https_links"],0,"linearized HTTPS count")
        exact(nav["uri_context_review_required"],False,"linearized URI gate")
        exact(nav["raw_pdf_action_checks"],0,"linearized active action count")
        exact(nav["raw_pdf_references"],count-1,"linearized reference count")
        exact(len(nav["signature_objects"]),1,"linearized signature inventory")
        exact(nav["signature_objects"][0]["xref"],sigx,"linearized signature object")
        exact(nav["signature_objects"][0]["covers_document_end"],True,"linearized EOF coverage")
        if any(k in nav for k in ("verified_classic_internal_destination","verified_classic_absent_xref_count","reviewed_legacy_uri_links","reviewed_horizontal_rule_overlap_pixels")):
            raise ValueError("mixed linearized exception markers")
    mv144_marker = (r.get("revision_profile")=="exact_mv144_visible_xref_stream_signature_v1"
                    or r["candidate_sha256"]=="913bcdf7ae3cc5f6c822ac083688bda3030cbe738d915172f5b7afaebd1a44a1"
                    or "exact_mv144_visible_signature_profile" in nav)
    if mv144_marker:
        exact(r["revision_profile"],"exact_mv144_visible_xref_stream_signature_v1","MV144 exact revision profile")
        exact(r["candidate_sha256"],"913bcdf7ae3cc5f6c822ac083688bda3030cbe738d915172f5b7afaebd1a44a1","MV144 exact identity")
        exact(r["document_id"],"doc-cz-mv-2026-10-12-mv-127234-6-obp-2026","MV144 document")
        exact(r["candidate_size_bytes"],189582,"MV144 size")
        exact(r["pages"],1,"MV144 pages")
        if (b["module_sha256"], b["policy_sha256"]) not in {_A06_PREDECESSOR, _A06_SUCCESSOR, _A09P1_SUCCESSOR, _IN71_SUCCESSOR, _OUT82_SUCCESSOR}:
            raise ValueError("MV144 exact module/policy mismatch")
        exact(r["qpdf_backend"],"qpdf_cli","MV144 strict QPDF backend")
        expected={"exact_mv144_visible_signature_profile":"exact_mv144_visible_xref_stream_signature_v1",
                  "raw_pdf_action_checks_completed":True,"raw_pdf_action_checks":2,"raw_pdf_references":177,
                  "https_links":1,"outline_entries":0,"signature_fields":1,"signed_values":1,
                  "signature_widgets":1,"signature_objects":[{"xref":176,"byte_range":[0,159062,188974,608],"covers_document_end":True}],
                  "signature_trust_review_required":True,"uri_context_review_required":True}
        exact(set(nav),set(expected),"MV144 navigation marker set")
        for k,v in expected.items(): exact(nav[k],v,k)
        if "qpdf_exact_linearization_warning_reviewed" in r["checks"]:
            raise ValueError("MV144 warning exception prohibited")
    in71_marker = (r.get("revision_profile") == "exact_in71_five_classic_revisions_v1"
        or r["candidate_sha256"]=="26a94f103343a867e531b8de2466c8e39be21906dd298d966c1412d8ef74286e"
        or any(k.startswith(("in71_","exact_in71_")) for k in nav))
    if in71_marker:
        exact(r["revision_profile"],"exact_in71_five_classic_revisions_v1","IN71 exact profile")
        exact(r["candidate_sha256"],"26a94f103343a867e531b8de2466c8e39be21906dd298d966c1412d8ef74286e","IN71 identity")
        exact(r["document_id"],"doc-cz-msp-2026-12-07-msp-19-2026-odka-roz-34","IN71 document")
        exact(r["candidate_size_bytes"],473210,"IN71 size")
        exact(r["pages"],8,"IN71 pages")
        if (b["module_sha256"], b["policy_sha256"]) not in {_IN71_SUCCESSOR, _OUT82_SUCCESSOR}: raise ValueError("IN71 binding mismatch")
        exact(r["qpdf_backend"],"qpdf_cli","IN71 strict final native check")
        if "qpdf_exact_linearization_warning_reviewed" in r["checks"]: raise ValueError("IN71 mixed profile")
        expected = {'https_links': 0, 'outline_entries': 1, 'signature_widgets': 2, 'uri_context_review_required': False, 'signature_trust_review_required': True, 'exact_in71_revision_profile': 'exact_in71_five_classic_revisions_v1', 'in71_historical_qpdf': [{'revision': 1, 'sha256': '3fbef812fae79a29e7618a9a679606f6b038fb62335544d62886ce1795e0b063', 'size': 349961, 'objects': 102, 'absent': [4], 'signatures': [], 'qpdf_exit': 0, 'strict_pass': True, 'native_xref_match': True, 'native_page_count': 8, 'native_attachments': 0}, {'revision': 2, 'sha256': '0eacdead00df0e68215b5774ab4d55176138bcc637468ea384d859e2e305b65b', 'size': 359818, 'objects': 102, 'absent': [4, 104], 'signatures': [], 'qpdf_exit': 3, 'strict_pass': False, 'warning_sha256': 'ed18d88460a09758960130ec03694d4c0d2e7b3846efc65824d0e4b8e6e6e549', 'native_xref_match': True, 'native_page_count': 8, 'native_attachments': 0}, {'revision': 3, 'sha256': '8f520b0c7bd8f910d347f1afee5fe31166a209868954e1678d83778f75fb087b', 'size': 370444, 'objects': 108, 'absent': [4, 104, 111], 'signatures': [], 'qpdf_exit': 3, 'strict_pass': False, 'warning_sha256': 'b99bdbf5b1c9943b810d4b7333162b825208031cff8217a973143d5316840019', 'native_xref_match': True, 'native_page_count': 8, 'native_attachments': 0}, {'revision': 4, 'sha256': '7df4fa51c95d41bc62e6e72a4c638b798ec0bb49de552ff4d3c377d50ecb7bc4', 'size': 393210, 'objects': 110, 'absent': [4, 104, 111], 'signatures': [{'xref': 112, 'byte_range': [0, 380422, 392654, 556], 'covers_document_end': True}], 'qpdf_exit': 0, 'strict_pass': True, 'native_xref_match': True, 'native_page_count': 8, 'native_attachments': 0}, {'revision': 5, 'sha256': '26a94f103343a867e531b8de2466c8e39be21906dd298d966c1412d8ef74286e', 'size': 473210, 'objects': 124, 'absent': [4, 104, 111], 'signatures': [{'xref': 112, 'byte_range': [0, 380422, 392654, 556], 'covers_document_end': False}, {'xref': 114, 'byte_range': [0, 403811, 436581, 36629], 'covers_document_end': True}], 'qpdf_exit': 0, 'strict_pass': True, 'native_xref_match': True, 'native_page_count': 8, 'native_attachments': 0}], 'in71_strict_final_pass': True, 'in71_absent_xrefs': [4, 104, 111], 'raw_pdf_action_checks_completed': True, 'raw_pdf_action_checks': 8, 'raw_pdf_references': 124, 'signature_fields': 2, 'signed_values': 1, 'signature_objects': [{'xref': 112, 'byte_range': [0, 380422, 392654, 556], 'covers_document_end': False}, {'xref': 114, 'byte_range': [0, 403811, 436581, 36629], 'covers_document_end': True}]}
        exact(set(nav),set(expected),"IN71 closed navigation fields")
        for k,value in expected.items(): exact(nav[k],value,k)
    c2pa_marker = (r.get("revision_profile")=="exact_out49_c2pa_append_v1" or
                   r["candidate_sha256"]=="ff64c35f15aaebf60ab7f2df236ee6ac907bff4ef747f8936d74544168e1055c" or
                   any(k.startswith(("verified_c2pa_","c2pa_")) for k in nav))
    c2pa_required={}
    if c2pa_marker:
        exact(r["revision_profile"],"exact_out49_c2pa_append_v1","exact C2PA profile")
        exact(r["candidate_sha256"],"ff64c35f15aaebf60ab7f2df236ee6ac907bff4ef747f8936d74544168e1055c","exact C2PA identity")
        exact(r["candidate_size_bytes"],125162,"exact C2PA size")
        exact(r["pages"],5,"exact C2PA pages")
        expected={
            "verified_c2pa_attachment_count":1,"verified_c2pa_manifest_bytes":24296,
            "verified_c2pa_jumbf_boxes":22,
            "verified_c2pa_manifest_sha256":"bb906625f11c912c3f838da443a0b7cb11952df836d8febf9424f16730a18402",
            "verified_c2pa_asset_sha256":"de3f3d767b3642c67fcfde37e867cee1b53b6453bbda0dcfb3edf4df0d212bd5",
            "verified_c2pa_prefix_sha256":"b299d071e476bc7ea3771eb5c88dff93ad6c78e79149ba78d932d8e9d386c22b",
            "verified_c2pa_historical_graph_sha256":"1d9bd2920ed83423dbe77f8aa6afd5bc3cac4f1294b840531c9cf4f3f3596fb4",
            "verified_c2pa_old_objects_equal":217,"verified_c2pa_page_content_equal":5,
            "verified_c2pa_raw_info_xmp_equal":True,"verified_c2pa_native_metadata_equal":False,
            "verified_c2pa_native_info_projection_omits":["author","creationDate","creator","producer","title"],
            "verified_c2pa_internal_destination":True,
            "c2pa_external_validator_report_sha256_required":"61118352b5d648a6f4ea5de1f0ee08e19649348fb44e14a9db7597e4342520b6",
            "c2pa_signature_and_revocation_review_required":True,
            "c2pa_context_review_required":True,"c2pa_trusted_signing_time_asserted":False,
            "raw_pdf_action_checks":0,"raw_pdf_references":220,"https_links":0,"outline_entries":10,
            "signature_fields":0,"signed_values":0,"signature_objects":[],"signature_widgets":0,
            "signature_trust_review_required":True,"uri_context_review_required":False
        }
        exact({k for k in nav if k.startswith(("verified_c2pa_","c2pa_"))},
              {k for k in expected if k.startswith(("verified_c2pa_","c2pa_"))},"exact C2PA marker set")
        for k,v in expected.items(): exact(nav[k],v,k)
        c2pa_required={k:nav[k] for k in ("c2pa_signature_and_revocation_review_required","c2pa_context_review_required","c2pa_external_validator_report_sha256_required","c2pa_trusted_signing_time_asserted")}
    return {"schema":"cannainsider-publisher-bound-receipt-compatibility-v1",
            "status":"bound_structural_receipt_compatible",
            "document_id":r["document_id"],"candidate_sha256":r["candidate_sha256"],
            "receipt_sha256":receipt_sha256,"intake_sha256":intake_sha256,
            "signature_trust_review_required":nav["signature_trust_review_required"],
            "uri_context_review_required":nav["uri_context_review_required"],
            **({"qpdf_final_exit_code":3,"qpdf_strict_final_pass":False,
                "qpdf_linearization_warning_count":nav["qpdf_linearization_warning_count"],
                "qpdf_linearization_warning_sha256":nav["qpdf_linearization_warning_sha256"]}
               if r.get("revision_profile")=="exact_adobe_linearized_signed_hint_warning_v1" else {}),
            **c2pa_required,
            "contextual_review_required":True,"production_ready":False,
            "publication_authorized":False,"published":False}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("receipt","intake","binding","receipt-sha256","intake-sha256",
                 "binding-sha256","config-sha256"):
        p.add_argument("--"+name,required=True)
    a=p.parse_args()
    print(json.dumps(check_receipt(Path(a.receipt).read_bytes(),Path(a.intake).read_bytes(),
        receipt_sha256=a.receipt_sha256,intake_sha256=a.intake_sha256,
        binding_raw=Path(a.binding).read_bytes(),binding_sha256=a.binding_sha256,
        config_sha256=a.config_sha256),sort_keys=True))
if __name__=="__main__":
    main()
