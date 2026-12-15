#!/usr/bin/env python3
"""Read-only Google Drive adapter for the existing private PDF inspector.

Run ONLY on an authorized private Linux runtime. No public CI, Git writes,
sharing changes, or publication. A receipt is not a release authorization.
Provision the short-lived Drive read-only token and existing authenticated
policy out of band. Never put credentials or private inputs in Git.
"""
import argparse
import hashlib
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


def prepare_approved_handoff(api,args,inspector,approval_lookup,record_private,receive_public):
    """Private runtime integration seam, not an authorization mechanism.

    approval_lookup must be supplied by the existing authenticated exact-copy
    approval authority (never the Drive manifest or a caller-supplied boolean).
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
        h=digest(pdf)
        request={"document_id":manifest["document_id"],
                 "manifest_sha256":args.manifest_sha256,
                 "candidate_sha256":h,"candidate_size_bytes":len(pdf),
                 "source_version":snapshot["version"],
                 "policy_identity":inspection["authenticated_private_policy_identity"]}
        approval=approval_lookup(request)
        if not isinstance(approval,dict) or any(approval.get(k)!=v for k,v in request.items()) or not (
                approval.get("publication_authorized") is True and approval.get("visual_review_completed") is True
                and approval.get("release_holds_cleared") is True):
            raise ValueError("exact authenticated release approval absent")
        doc_id=approval.get("public_id");path=approval.get("public_pdf_path")
        if not isinstance(doc_id,str) or not PUBLIC_ID.fullmatch(doc_id) or not isinstance(path,str) or not PUBLIC_PATH.fullmatch(path):
            raise ValueError("approved public identity invalid")
        # Confirm Drive version and exact hash again before the only outbound handoff.
        if api.metadata(args.pdf_id)!=snapshot or snapshot.get("sha256Checksum")!=h:
            raise ValueError("approved Drive version changed before handoff")
        record_private({**request,"source_file_id":snapshot["id"],"source_sha256":h,
                        "public_id":doc_id,"public_pdf_path":path})
        public={"id":doc_id,"pdf":path,"sha256":h,"size":len(pdf)}
        receive_public(public,pdf)
        return {"status":"public_derivative_prepared","document":public,
                "published":False}
    return inspect_pair(api,args,inspector,approved_receiver=handoff)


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
