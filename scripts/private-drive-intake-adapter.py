#!/usr/bin/env python3
"""Read-only Google Drive adapter for the existing private PDF inspector.

Run ONLY on an authorized private Linux runtime. No public CI, Git writes,
sharing changes, or publication. A receipt is not a release authorization.
Provision the short-lived Drive read-only token and existing authenticated
policy out of band. Never put credentials or private inputs in Git.
"""
import argparse
import hashlib
import base64
import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import urllib.parse
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
BASE = "https://www.googleapis.com/drive/v3/files/"
ID = re.compile(r"[A-Za-z0-9_-]{10,200}\Z")
SHA = re.compile(r"[a-f0-9]{64}\Z")
NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,180}\Z")
TOKEN_ENV = "EVIDENCE_LAB_DRIVE_READONLY_TOKEN"
FIELDS = "id,name,mimeType,parents,size,sha256Checksum,version,trashed"
MAX_MANIFEST = 256 * 1024
MAX_PDF = 64 * 1024 * 1024


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        raise ValueError("unexpected redirect")


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


class Drive:
    def __init__(self, token):
        if not token or any(ch.isspace() for ch in token):
            raise ValueError("missing private read-only token")
        self.token = token
        self.opener = urllib.request.build_opener(
            urllib.request.ProxyHandler({}), NoRedirect())

    def read(self, file_id, query, cap):
        if not ID.fullmatch(file_id):
            raise ValueError("invalid Drive ID")
        url = BASE + file_id + "?" + urllib.parse.urlencode(query)
        req = urllib.request.Request(url, headers={
            "Authorization": "Bearer " + self.token,
            "Accept-Encoding": "identity",
        })
        with self.opener.open(req, timeout=30) as response:
            if response.status != 200:
                raise ValueError("unexpected response")
            raw = response.read(cap + 1)
        if not raw or len(raw) > cap:
            raise ValueError("invalid response size")
        return raw

    def metadata(self, file_id):
        return json.loads(self.read(file_id, {"fields": FIELDS}, 65536))

    def download(self, file_id, cap):
        return self.read(file_id, {"alt": "media"}, cap)


def fetch_pinned(api, file_id, folder, expected_sha, mime, cap, *, snapshot=False):
    if not all(ID.fullmatch(v) for v in (file_id, folder)):
        raise ValueError("invalid identity")
    if not SHA.fullmatch(expected_sha):
        raise ValueError("missing pinned hash")
    before = api.metadata(file_id)
    if (before.get("id") != file_id or before.get("parents") != [folder]
            or before.get("mimeType") != mime or before.get("trashed") is not False
            or before.get("sha256Checksum") != expected_sha
            or not isinstance(before.get("version"), str)
            or not NAME.fullmatch(before.get("name", ""))):
        raise ValueError("unapproved Drive metadata")
    size = int(before["size"])
    if not 0 < size <= cap:
        raise ValueError("invalid declared size")
    raw = api.download(file_id, size)
    if len(raw) != size or digest(raw) != expected_sha:
        raise ValueError("download identity mismatch")
    if api.metadata(file_id) != before:
        raise ValueError("Drive object changed during download")
    return (before["name"], raw, before) if snapshot else (before["name"], raw)


def unique_fields(pairs):
    out = {}
    for key, value in pairs:
        if key in out:
            raise ValueError("duplicate manifest field")
        out[key] = value
    return out


def inspect_pair(api, args, inspector, *, approved_receiver=None):
    manifest_name, manifest = fetch_pinned(
        api, args.manifest_id, args.folder_id, args.manifest_sha256,
        "application/json", MAX_MANIFEST)
    m = json.loads(manifest, object_pairs_hook=unique_fields)
    if (not isinstance(m, dict)
            or m.get("schema") != "evidence-lab-document-publication-scope-proposal-v1"):
        raise ValueError("invalid manifest schema")
    pdf_name, pdf, pdf_snapshot = fetch_pinned(
        api, args.pdf_id, args.folder_id, args.pdf_sha256,
        "application/pdf", MAX_PDF, snapshot=True)
    candidate = m.get("public_candidate")
    if (not isinstance(candidate, dict) or candidate.get("filename") != pdf_name
            or candidate.get("sha256") != args.pdf_sha256
            or candidate.get("size_bytes") != len(pdf) or not pdf.startswith(b"%PDF-")
            or manifest_name == pdf_name):
        raise ValueError("manifest and candidate differ")
    with tempfile.TemporaryDirectory(prefix="evidence-intake-") as directory:
        path = Path(directory).resolve()
        if path.is_relative_to(ROOT) or path.stat().st_mode & 0o077:
            raise ValueError("unsafe private temporary directory")
        files = [path / manifest_name, path / pdf_name]
        for target, raw in zip(files, (manifest, pdf)):
            fd = os.open(target, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            with os.fdopen(fd, "wb") as f:
                f.write(raw)
        result = inspector(*files)
        if (result.get("schema") != "private-drive-intake-inspection-v1"
                or result.get("manifest_sha256") != args.manifest_sha256
                or result.get("candidate_sha256") != args.pdf_sha256
                or result.get("publication_authorized") is not False
                or result.get("published") is not False):
            raise ValueError("invalid inspector receipt")
        if approved_receiver is not None:
            # Receiver runs only in an authorized private runtime; it gets
            # immutable inspected bytes, not a mutable path or original manifest.
            return approved_receiver(result,m,pdf,pdf_snapshot)
        return result


PUBLIC_ID = re.compile(r"doc-[a-z0-9-]+")
PUBLIC_PATH = re.compile(r"documents/(?:[A-Za-z0-9_-]+/)*[A-Za-z0-9_.-]+[.]pdf")


def prepare_approved_handoff(api,args,inspector,approval_lookup,record_private,receive_public,*,include_record=False):
    """Private runtime integration seam, not an authorization mechanism.

    approval_lookup must be supplied by the existing authenticated exact-copy
    owner/publisher approval authority (never the Drive manifest or a caller-supplied boolean).
    It may return actual publisher contextual review evidence; no separate human
    reviewer account is required. Review claims must bind the inspected PDF.
    record_private stores provenance in the private zone; receive_public
    receives only already-approved derivative bytes and a capsule document entry.
    This adapter never uploads, dispatches workflows or claims published.
    """
    if (not sys.platform.startswith("linux") or os.getenv("GITHUB_ACTIONS")
            or os.getenv("EVIDENCE_LAB_PRIVATE_RUNTIME_APPROVED")!="1"):
        raise ValueError("private runtime not provisioned")
    def handoff(inspection,manifest,pdf,snapshot):
        if not (inspection.get("status")=="inspection_completed"
                and inspection.get("intake_integrity_verified") is True
                and inspection.get("authenticated_policy_inspection_completed") is True
                and inspection.get("machine_inspection_clean") is True
                and inspection.get("candidate_size_bytes")==len(pdf)
                and inspection.get("authenticated_private_policy_identity")):
            raise ValueError("authenticated private inspection not clean")
        pages=inspection.get("expected_page_count")
        if (type(pages) is not int or not 0 < pages <= 10000
                or manifest["public_candidate"].get("page_count")!=pages):
            raise ValueError("inspected page identity differs")
        h=digest(pdf)
        request={"document_id":manifest["document_id"],
                 "page_count":pages,
                 "manifest_sha256":args.manifest_sha256,
                 "candidate_sha256":h,"candidate_size_bytes":len(pdf),
                 "source_version":snapshot["version"],
                 "policy_identity":inspection["authenticated_private_policy_identity"]}
        approval=approval_lookup(request)
        if not isinstance(approval,dict) or any(approval.get(k)!=v for k,v in request.items()) or not (
                approval.get("publication_authorized") is True and approval.get("visual_review_completed") is True
                and approval.get("release_holds_cleared") is True):
            raise ValueError("exact authenticated release approval absent")
        # Same trusted owner/publisher authority, with truthful all-page
        # review evidence. Neither a manifest nor the machine scan alone
        # can supply this receipt. Keep review evidence private.
        spec=importlib.util.spec_from_file_location("publisher_context_review",ROOT/"scripts/scoped_owner_v2.py")
        reviewer=importlib.util.module_from_spec(spec);spec.loader.exec_module(reviewer)
        review=approval.get("publisher_context_review")
        reviewer.require_publisher_context_review(review,pages)
        if any(review.get(k)!=v for k,v in request.items()):
            raise ValueError("publisher review identity differs")
        review_sha=approval.get("publisher_context_review_sha256")
        if not isinstance(review_sha,str) or not SHA.fullmatch(review_sha) or digest(canonical_bytes(review))!=review_sha:
            raise ValueError("publisher review evidence digest differs")
        doc_id=approval.get("public_id");path=approval.get("public_pdf_path")
        if not isinstance(doc_id,str) or not PUBLIC_ID.fullmatch(doc_id) or not isinstance(path,str) or not PUBLIC_PATH.fullmatch(path):
            raise ValueError("approved public identity invalid")
        # Confirm Drive version and exact hash again before the only outbound handoff.
        if api.metadata(args.pdf_id)!=snapshot or snapshot.get("sha256Checksum")!=h:
            raise ValueError("approved Drive version changed before handoff")
        public={"id":doc_id,"pdf":path,"sha256":h,"size":len(pdf)}
        private={**request,"source_file_id":snapshot["id"],"source_sha256":h,
                 "public_id":doc_id,"public_pdf_path":path,
                 "publisher_context_review_sha256":review_sha}
        if include_record:
            row=approval.get("public_record")
            validate_approved_record(row,public,approval.get("public_record_sha256"))
            private["public_record_sha256"]=approval["public_record_sha256"]
            record_private(private)
            return receive_public(public,pdf,row,approval["public_record_sha256"])
        record_private(private)
        receive_public(public,pdf)
        return {"status":"public_derivative_prepared","document":public,"published":False}
    return inspect_pair(api,args,inspector,approved_receiver=handoff)


# Only exact public metadata approved alongside the public PDF can leave
# the private runtime. The approval authority, not the source manifest,
# determines the row and its hash. The existing public registry fields below
# intentionally exclude source Drive identifiers and original-byte checksums.
PUBLIC_RECORD_FIELDS={"id","user_title","title_en","issue_date","received_date",
    "timeline_date","timeline_date_basis","institution_id","reference","case_ids",
    "document_type","submission_side","submission_side_basis","topics","relations",
    "author_cs","author_en","recipients","public"}
PUBLIC_PDF_FIELDS={"html","pdf","sha256","source_public_size_bytes","source_public_page_count",
    "verification_status","approval_receipt","public_copy_note"}

def canonical_bytes(value):
    return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(",",":")).encode()

def validate_approved_record(row,doc,expected):
    if (not isinstance(row,dict) or not set(row)<=PUBLIC_RECORD_FIELDS
            or not isinstance(row.get("public"),dict) or not set(row["public"])<=PUBLIC_PDF_FIELDS
            or not isinstance(expected,str) or not SHA.fullmatch(expected)
            or digest(canonical_bytes(row))!=expected):
        raise ValueError("public metadata not exactly approved")
    p=row["public"]
    if (row.get("id")!=doc["id"] or p.get("pdf")!=doc["pdf"] or p.get("sha256")!=doc["sha256"]
            or p.get("source_public_size_bytes")!=doc["size"] or p.get("verification_status")!="published"
            or not isinstance(p.get("approval_receipt"),str) or not p["approval_receipt"].strip()
            or not all(isinstance(row.get(k),str) and row[k].strip() for k in ("user_title","title_en"))):
        raise ValueError("public record and approved PDF differ")

def review_semantic_intake(pdf, row, expected_pages, *, extraction, reviewed,
                           trusted_extraction_sha256, trusted_review_sha256, existing=()):
    """New isolated review candidate, no transport, authorization or write.

    Use this stage between exact private preflight/context and authenticated
    exact-copy owner approval in the existing Publisher. It consumes verified
    private extraction/review artifacts and the actual PDF bytes; the trusted
    digest pins must come from the existing authenticated authority (not
    the manifest, candidate JSON, or this helper). Existing legacy callers are
    unchanged until the active 0.1.20 plugin and contract are jointly adopted.
    A valid output is a private review checkpoint only; it is NOT READY.
    """
    if not isinstance(pdf, bytes) or not pdf.startswith(b"%PDF-") or len(pdf)>MAX_PDF:
        raise ValueError("invalid private candidate")
    public=row.get("public") if isinstance(row,dict) else None
    h=digest(pdf)
    if not isinstance(public,dict) or public.get("sha256")!=h or public.get("source_public_size_bytes")!=len(pdf) or public.get("source_public_page_count")!=expected_pages:
        raise ValueError("exact PDF and reviewed record differ")
    spec=importlib.util.spec_from_file_location("private_semantic_review",ROOT/"ops/release-pipeline/private_semantic_review.py")
    reviewer=importlib.util.module_from_spec(spec);spec.loader.exec_module(reviewer)
    return reviewer.review_semantics(row,h,expected_pages,extraction,reviewed,
       trusted_extraction_sha=trusted_extraction_sha256, trusted_review_sha=trusted_review_sha256,existing=existing)


def review_exact_semantic_v11(claim_raw, canonical_raw, vocabulary_raw, extractions, *, review_locator, authenticated_review_lookup):
    """Explicit private read-only review seam, never a publisher.

    No producer is supplied by this patch. The existing authenticated private
    transport must resolve the exact review artifact and attest repository,
    run/job/attempt/commit/hash provenance out of band. The locator and
    candidate JSON are NOT proof. Its callback is trusted application code,
    never an input or a user-supplied script. No default, no network here.
    """
    fields={"schema","run_id","run_attempt","source_commit","artifact_id","artifact_zip_sha256","receipt_sha256"}
    if (not callable(authenticated_review_lookup) or not isinstance(review_locator,dict)
            or set(review_locator)!=fields or review_locator["schema"]!="spisovna-v11-review-locator/v1"
            or not all(type(review_locator[k]) is int and review_locator[k]>0 for k in ("run_id","run_attempt","artifact_id"))
            or not isinstance(review_locator["source_commit"],str) or not re.fullmatch(r"[0-9a-f]{40}",review_locator["source_commit"])
            or not all(isinstance(review_locator[k],str) and SHA.fullmatch(review_locator[k]) for k in ("artifact_zip_sha256","receipt_sha256"))):
        raise ValueError("authenticated V11 review transport unavailable or locator invalid")
    # The injected producer MUST independently authenticate these exact fields;
    # callers cannot substitute a self-hashed candidate receipt. Mismatch fails.
    resolved=authenticated_review_lookup(dict(review_locator))
    if (not isinstance(resolved,dict) or set(resolved)!={"locator","binding"}
            or resolved["locator"]!=review_locator or not isinstance(resolved["binding"],dict)
            or resolved["binding"].get("receipt_sha256")!=review_locator["receipt_sha256"]):
        raise ValueError("authenticated V11 review transport receipt mismatch")
    def module(name, filename):
        spec=importlib.util.spec_from_file_location(name,ROOT/"ops/release-pipeline"/filename)
        obj=importlib.util.module_from_spec(spec);spec.loader.exec_module(obj);return obj
    v1=module("private_semantic_review","private_semantic_review.py")
    vocabulary=module("private_semantic_vocab_v11","private_semantic_vocab_v11.py")
    return vocabulary.review_exact(claim_raw,canonical_raw,vocabulary_raw,extractions,
        v1=v1,local_review=False,trusted=resolved["binding"])


def review_shadow_semantic_v12(bundle_raw, *, stage, review_locator, authenticated_source_lookup, authenticated_review_lookup, pinned_structural_lookup):
    """Explicit private shadow-only V1.2 review seam. Existing protected
    reviewer transport must independently authenticate all lookup outputs.
    No default producer, fixture path, approval, writer or P2 admission.
    This helper is not called by legacy publication runtime.
    """
    spec=importlib.util.spec_from_file_location("private_semantic_shadow_v12",ROOT/"ops/release-pipeline/private_semantic_shadow_v12.py")
    mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
    return mod.shadow(bundle_raw,stage=stage,locator=review_locator,source_lookup=authenticated_source_lookup,
        review_lookup=authenticated_review_lookup,structural_lookup=pinned_structural_lookup,fixture_only=False)


def github_handoff_transport():
    # Reuse the public-only contract and existing authenticated GitHub CLI.
    # This never receives or exports the Drive access token.
    spec=importlib.util.spec_from_file_location("public_sync",ROOT/"cannainsider3/sync-public-mirrors.py")
    sync=importlib.util.module_from_spec(spec);spec.loader.exec_module(sync)
    def read(path,raw=False):
        env=dict(os.environ);env.pop(TOKEN_ENV,None)
        cmd=["gh","api","--method","GET","repos/"+sync.REPO+"/"+path]
        if raw:cmd.extend(["-H","Accept: application/vnd.github.raw+json"])
        proc=subprocess.run(cmd,capture_output=True,env=env,timeout=120,check=False)
        if proc.returncode:raise ValueError("GitHub read failed")
        return proc.stdout if raw else json.loads(proc.stdout)
    sync.api=read
    def write(method,path,payload):
        if method not in ("POST","PATCH"):raise ValueError("invalid Git transport method")
        env=dict(os.environ);env.pop(TOKEN_ENV,None)
        proc=subprocess.run(["gh","api","--method",method,"repos/"+sync.REPO+"/"+path,"--input","-"],
                    input=json.dumps(payload).encode(),capture_output=True,env=env,timeout=120,check=False)
        if proc.returncode:raise ValueError("GitHub handoff not acknowledged; inspect exact ref before retry")
        return json.loads(proc.stdout)
    return sync,write

def submit_public_capsule(doc,pdf,row,approved_record_sha256,*,sync,write):
    """Atomic public Git handoff after the private authenticated approval.

    Called only by the approved-record receiver. The source and authorization
    commits become reachable through a single non-force main update. The
    protected publisher is triggered by that exact authorization commit.
    This is an internal handoff result, never a production receipt.
    """
    if (not sys.platform.startswith("linux") or os.getenv("GITHUB_ACTIONS")
            or os.getenv("EVIDENCE_LAB_PRIVATE_RUNTIME_APPROVED")!="1"):
        raise ValueError("private runtime not provisioned")
    # Validate again at the actual outbound boundary; only the previously
    # authenticated approved receiver may invoke this function.
    validate_approved_record(row,doc,approved_record_sha256)
    sync.capsule_contract.verify_pdf(doc,pdf,pdf)
    rr,prior=sync.latest_receipt(include_direct=True)
    version,c,u=sync.live_registry()
    if prior.get("runtime_version")!=version:raise ValueError("prior receipt not live")
    existing=sync.by_id(c).get(doc["id"])
    if existing is not None:
        live=sync.by_id(u).get(doc["id"])
        if (sync.canon_equal(row,existing) and live and live.get("pdf")=="/"+doc["pdf"]
                and live.get("sha256")==doc["sha256"]):
            return {"status":"nothing_new","published":False}
        raise ValueError("existing document differs; repair lane required")
    if any((d.get("public") or {}).get("sha256")==doc["sha256"] or
           (d.get("public") or {}).get("pdf")==doc["pdf"] for d in c["documents"]):
        raise ValueError("existing public PDF collision")
    # No public write if the new production publisher is not enabled.
    enabled=sync.api("actions/variables/CANNAINSIDER_CLOUD_PUBLISH_ENABLED")
    if enabled.get("value")!="true":raise ValueError("cloud publisher not enabled")
    head=sync.branch("main")
    prior_tree=sync.release_tree(head)
    def put_blob(data):
        sha=sync.git_object_sha(data)
        result=write("POST","git/blobs",{"encoding":"base64","content":base64.b64encode(data).decode()})
        if result.get("sha")!=sha:raise ValueError("public Git blob identity")
        return sha
    def new_tree(base,entries):
        result=write("POST","git/trees",{"base_tree":base,"tree":entries})
        sha=result.get("sha","")
        if not sync.COMMIT.fullmatch(sha):raise ValueError("public Git tree identity")
        return sha
    def new_commit(tree,parent,message):
        result=write("POST","git/commits",{"tree":tree,"parents":[parent],"message":message})
        sha=result.get("sha","")
        if not sync.COMMIT.fullmatch(sha):raise ValueError("public Git commit identity")
        return sha
    def entry(path,sha):
        return {"path":path,"type":"blob","mode":"100644","sha":sha}
    pdf_path=sync.SOURCE_PREFIX+doc["pdf"]
    registry_path=sync.SOURCE_PREFIX+"data/documents-2026.json"
    intended={pdf_path:put_blob(pdf),registry_path:put_blob(canonical_bytes({"documents":[row]}))}
    deletions=[entry(p,None) for p in prior_tree if p.startswith(sync.SOURCE_PREFIX) and p not in intended]
    base_sha=sync.api("git/commits/"+head)["tree"]["sha"]
    source_tree=new_tree(base_sha,deletions+[entry(p,h) for p,h in sorted(intended.items())])
    if source_tree==base_sha:raise ValueError("identical source already retained; reconcile existing authorization before retry")
    source=new_commit(source_tree,head,"Prepare exact approved CannaInsider public derivative")
    retained={p:e for p,e in prior_tree.items() if not p.startswith(sync.SOURCE_PREFIX)}
    sync.verify_revision_tree(retained,sync.release_tree(source),intended)
    capsule={"schema_version":1,"source_sha":source,"prior_release_sha":prior["target_sha"],
             "prior_worker_version":version,"documents":[doc]}
    cap=canonical_bytes(capsule)
    auth=canonical_bytes({"schema_version":1,"authorization_scope":sync.capsule_contract.SCOPE,
                         "authorized":True,"authorized_target_sha":source,"capsule_sha256":digest(cap)})
    sync.capsule_contract.verify_capsule(cap,auth)
    files={sync.CAPSULE_PATH:put_blob(cap),sync.AUTH_PATH:put_blob(auth)}
    auth_tree=new_tree(source_tree,[entry(p,h) for p,h in sorted(files.items())])
    authorization=new_commit(auth_tree,source,"Authorize exact CannaInsider public capsule")
    sync.verify_revision_tree(sync.release_tree(source),sync.release_tree(authorization),files)
    if sync.branch("main")!=head or sync.live_registry()[0]!=version:
        raise ValueError("main or live production changed before handoff")
    try:
        result=write("PATCH","git/refs/heads/main",{"sha":authorization,"force":False})
        if result.get("object",{}).get("sha")!=authorization:
            raise ValueError("public handoff acknowledgement differs")
    except Exception:
        if sync.branch("main")!=authorization:raise
    if sync.branch("main")!=authorization:raise ValueError("public handoff not confirmed")
    return {"status":"handoff_submitted","authorization_sha":authorization,"published":False}

def submit_approved_drive_handoff(api,args,inspector,approval_lookup,record_private):
    """Integration entry point for the existing authorized private plugin runtime.

    The caller must supply the actual existing authenticated approval lookup and
    private provenance store. Missing authority or runtime is a hard blocker.
    """
    sync,write=github_handoff_transport()
    return prepare_approved_handoff(api,args,inspector,approval_lookup,record_private,
        lambda doc,pdf,row,approved_sha:submit_public_capsule(doc,pdf,row,approved_sha,sync=sync,write=write),include_record=True)


def inspect_existing(manifest, pdf):
    env = dict(os.environ)
    env.pop(TOKEN_ENV, None)
    process = subprocess.run(
        [sys.executable, str(ROOT / "scripts/harden-public-pdf-privacy.py"),
         "--private-drive-intake", str(manifest), str(pdf)],
        env=env, capture_output=True, timeout=300, check=False)
    if process.returncode not in (0, 2):
        raise ValueError("inspector failed")
    result = json.loads(process.stdout)
    if not isinstance(result, dict):
        raise ValueError("invalid inspector result")
    # Whitelist only receipt fields, never error text or PDF contents.
    keys = ("schema", "manifest_sha256", "candidate_sha256",
            "candidate_size_bytes", "expected_page_count",
            "intake_integrity_verified", "authenticated_policy_inspection_completed",
            "authenticated_private_policy_identity", "machine_inspection_clean",
            "visual_review_completed", "publication_authorized", "published", "status")
    return {k: result[k] for k in keys if k in result}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("folder-id", "manifest-id", "manifest-sha256", "pdf-id", "pdf-sha256"):
        parser.add_argument("--" + name, required=True)
    args = parser.parse_args()
    try:
        # No public CI or unverified GitHub runner. Private runtime provisioning
        # and network isolation must be established separately before real use.
        if (not sys.platform.startswith("linux") or os.getenv("GITHUB_ACTIONS")
                or os.getenv("EVIDENCE_LAB_PRIVATE_RUNTIME_APPROVED") != "1"):
            raise ValueError("private runtime not provisioned")
        result = inspect_pair(Drive(os.environ.get(TOKEN_ENV)), args, inspect_existing)
    except Exception as exc:
        print(json.dumps({"status": "blocked", "error_type": type(exc).__name__,
                          "publication_authorized": False, "published": False}))
        return 2
    print(json.dumps(result, sort_keys=True))
    return 0 if result.get("status") == "inspection_completed" else 2


if __name__ == "__main__":
    sys.exit(main())
