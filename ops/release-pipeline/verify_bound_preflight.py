"""Identity/compatibility adapter only; not a PDF inspector or authorization.
Expected receipt hash must come from the independently authenticated private
runner result, not from an untrusted file that presents itself as a receipt.
"""
import argparse
import hashlib
import json
from pathlib import Path

def sha(raw):
    return hashlib.sha256(raw).hexdigest()

def exact(value, expected, label):
    if value != expected or type(value) is not type(expected):
        raise ValueError(f"{label} mismatch")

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
    nav = r["navigation"]
    exact(nav["raw_pdf_action_checks_completed"], True, "raw action check")
    for f in ("signature_trust_review_required","uri_context_review_required"):
        if type(nav[f]) is not bool:
            raise ValueError(f"{f} not boolean")
    if nav["signature_objects"] or nav["signature_fields"] or nav["signed_values"]:
        exact(nav["signature_trust_review_required"], True, "signature gate")
    if nav["https_links"]:
        exact(nav["uri_context_review_required"], True, "URI gate")
    return {"schema":"cannainsider-publisher-bound-receipt-compatibility-v1",
            "status":"bound_structural_receipt_compatible",
            "document_id":r["document_id"],"candidate_sha256":r["candidate_sha256"],
            "receipt_sha256":receipt_sha256,"intake_sha256":intake_sha256,
            "signature_trust_review_required":nav["signature_trust_review_required"],
            "uri_context_review_required":nav["uri_context_review_required"],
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
