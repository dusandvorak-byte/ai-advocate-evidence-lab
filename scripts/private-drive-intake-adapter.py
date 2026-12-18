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

class DriveCheckpointStore:
    """Append-only exact checkpoints in the existing owner-only Drive folder.

    Use a separately provisioned, short-lived, folder-scoped write credential
    in the authenticated private runtime. The intake token remains read-only.
    The runtime must serialize writers; Drive filenames are not unique locks.
    No token, folder identity or checkpoint is written to Git or CI.
    """
    PHASES=("source_ready","authorization_ready","handoff_submitted")
    FIELDS="id,name,mimeType,parents,size,sha256Checksum,version,trashed,permissions(id,type,role)"
    def __init__(self, token, folder, owner_permission_id):
        if (not sys.platform.startswith("linux") or os.getenv("GITHUB_ACTIONS")
                or os.getenv("EVIDENCE_LAB_PRIVATE_RUNTIME_APPROVED")!="1"):
            raise ValueError("private runtime not provisioned")
        if not isinstance(folder,str) or not ID.fullmatch(folder) or not isinstance(owner_permission_id,str) or not ID.fullmatch(owner_permission_id):
            raise ValueError("unverified checkpoint folder or owner")
        self.drive=Drive(token)
        self.folder=folder
        self.owner=owner_permission_id

    def request(self, method, url, *, body=None, content_type=None, cap=65536):
        headers={"Authorization":"Bearer "+self.drive.token,"Accept-Encoding":"identity"}
        if content_type:headers["Content-Type"]=content_type
        req=urllib.request.Request(url,data=body,headers=headers,method=method)
        with self.drive.opener.open(req,timeout=30) as resp:
            if resp.status not in (200,201):
                raise ValueError("Drive checkpoint transport failed")
            raw=resp.read(cap+1)
        if not raw or len(raw)>cap:raise ValueError("invalid checkpoint response size")
        return raw

    def meta(self, identity):
        if not isinstance(identity,str) or not ID.fullmatch(identity):
            raise ValueError("invalid checkpoint file identity")
        return json.loads(self.request("GET",BASE+identity+"?"+urllib.parse.urlencode({"fields":self.FIELDS})),object_pairs_hook=unique_fields)

    def verify_owner(self, meta):
        if meta.get("trashed") is not False or meta.get("permissions")!=[{"id":self.owner,"type":"user","role":"owner"}]:
            raise ValueError("checkpoint file or folder is not verified owner-only")

    def verify_folder(self):
        meta=self.meta(self.folder)
        self.verify_owner(meta)
        if meta.get("id")!=self.folder or meta.get("mimeType")!="application/vnd.google-apps.folder":
            raise ValueError("checkpoint folder identity differs")

    def names(self,key):
        if not isinstance(key,str) or not SHA.fullmatch(key):raise ValueError("invalid checkpoint key")
        return {phase:"publisher-"+key+"-"+phase+".json" for phase in self.PHASES}

    def records(self,key):
        self.verify_folder()
        names=self.names(key)
        query="'"+self.folder+"' in parents and trashed = false and ("+" or ".join("name = '"+name+"'" for name in names.values())+")"
        response=json.loads(self.request("GET",BASE.rstrip("/")+"?"+urllib.parse.urlencode(
            {"q":query,"fields":"nextPageToken,incompleteSearch,files(id,name)","pageSize":100})),object_pairs_hook=unique_fields)
        if response.get("nextPageToken") or response.get("incompleteSearch") is not False:
            raise ValueError("incomplete checkpoint listing")
        records={}
        for item in response["files"]:
            phase=next((p for p,n in names.items() if n==item["name"]),None)
            if phase is None or phase in records:raise ValueError("ambiguous checkpoint phase")
            meta=self.meta(item["id"]);self.verify_owner(meta)
            if (meta.get("id")!=item["id"] or meta.get("name")!=names[phase]
                    or meta.get("parents")!=[self.folder] or meta.get("mimeType")!="application/json"
                    or not isinstance(meta.get("version"),str)):
                raise ValueError("checkpoint metadata differs")
            raw=self.drive.download(item["id"],65536)
            if digest(raw)!=meta.get("sha256Checksum") or len(raw)!=int(meta["size"]) or self.meta(item["id"])!=meta:
                raise ValueError("checkpoint bytes or revision changed")
            row=json.loads(raw,object_pairs_hook=unique_fields)
            if not isinstance(row,dict) or row.get("key")!=key or row.get("phase")!=phase:
                raise ValueError("checkpoint identity differs")
            records[phase]=row
        phases=[p for p in self.PHASES if p in records]
        if phases!=list(self.PHASES[:len(phases)]):
            raise ValueError("checkpoint history has a gap")
        if phases:
            baseline={k:v for k,v in records[phases[0]].items() if k not in ("phase","authorization")}
            for p in phases:
                if {k:v for k,v in records[p].items() if k not in ("phase","authorization")}!=baseline:
                    raise ValueError("checkpoint history identity differs")
            if len(phases)==3 and records[phases[1]].get("authorization")!=records[phases[2]].get("authorization"):
                raise ValueError("checkpoint authorization history differs")
        return records

    def load(self,key):
        records=self.records(key)
        return next((records[p] for p in reversed(self.PHASES) if p in records),None)

    def save(self,key,state):
        records=self.records(key)
        phase=state["phase"]
        names=self.names(key)
        if phase not in names or state.get("key")!=key:
            raise ValueError("invalid checkpoint state")
        if phase in records:
            if records[phase]!=state:raise ValueError("immutable checkpoint differs")
            return
        if len(records)>=len(self.PHASES) or phase!=self.PHASES[len(records)]:
            raise ValueError("checkpoint phase out of order")
        if records:
            previous=records[self.PHASES[len(records)-1]]
            if {k:v for k,v in previous.items() if k not in ("phase","authorization")}!={k:v for k,v in state.items() if k not in ("phase","authorization")}:
                raise ValueError("checkpoint transition identity differs")
            if phase=="handoff_submitted" and state.get("authorization")!=previous.get("authorization"):
                raise ValueError("checkpoint transition authorization differs")
        raw=canonical_bytes(state)
        boundary="cannainsider-checkpoint-"+digest(raw)
        if boundary.encode() in raw:raise ValueError("invalid checkpoint multipart boundary")
        metadata=canonical_bytes({"name":names[phase],"mimeType":"application/json","parents":[self.folder]})
        body=(("--"+boundary+"\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n").encode()+metadata+
              ("\r\n--"+boundary+"\r\nContent-Type: application/json\r\n\r\n").encode()+raw+
              ("\r\n--"+boundary+"--\r\n").encode())
        # The upload may succeed even if its response is lost. No blind retry:
        # reconcile by reading the immutable phase before deciding whether to fail.
        try:
            self.request("POST","https://www.googleapis.com/upload/drive/v3/files?uploadType=multipart&fields=id",
                         body=body,content_type="multipart/related; boundary="+boundary)
        except Exception:
            if self.load(key)!=state:
                raise
        if self.load(key)!=state:raise ValueError("Drive checkpoint readback mismatch")


class HandoffBlocked(ValueError):
    """Stable non-sensitive diagnostic code for the private queue."""
    def __init__(self, code):
        self.code=code
        super().__init__(code)


def require_idle_publisher(sync, head, prior):
    """No new release may supersede an unresolved exact main authorization.

    A successful live receipt is necessary, but it may belong to a *previous*
    authorization. In particular a failed upload can leave the old live
    receipt intact. Check the latest retained authorization, not just live state.
    """
    commits=sync.api("commits?sha="+head+"&path="+sync.AUTH_PATH+"&per_page=1")
    if not isinstance(commits,list) or len(commits)!=1:
        raise HandoffBlocked("authorization_history_unverified")
    auth=commits[0].get("sha","")
    if not isinstance(auth,str) or not sync.COMMIT.fullmatch(auth):
        raise HandoffBlocked("authorization_history_unverified")
    if sync.direct_revision(auth)!=prior.get("target_sha"):
        raise HandoffBlocked("previous_authorization_unresolved")
    # Filter by every currently nonterminal Actions state. An incomplete or
    # surprising response is not evidence that the publisher is idle.
    for status in ("queued","in_progress","requested","waiting","pending"):
        response=sync.api("actions/workflows/cannainsider-publish.yml/runs?branch=main&status="+status+"&per_page=1")
        count=response.get("total_count")
        runs=response.get("workflow_runs")
        if type(count) is not int or count<0 or not isinstance(runs,list) or bool(count)!=bool(runs):
            raise HandoffBlocked("publisher_run_state_unverified")
        if count:
            raise HandoffBlocked("publisher_run_active")


def submit_public_capsule(doc,pdf,row,approved_record_sha256,*,sync,write,checkpoint_load,checkpoint_save):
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
    # The checkpoint is a locator, never an approval. The caller must have
    # freshly passed the authenticated inspection and approval boundary.
    identity={"document":doc,"public_record_sha256":approved_record_sha256}
    key=digest(canonical_bytes(identity))
    saved=checkpoint_load(key)
    current=sync.branch("main")
    if saved is not None:
        if not isinstance(saved,dict) or set(saved)!={"schema","key","base","prior_release","prior_version","source","authorization","phase"}:
            raise ValueError("invalid private handoff checkpoint schema")
        if saved["schema"]!="cannainsider-handoff-checkpoint-v1" or saved["key"]!=key:
            raise ValueError("checkpoint identity differs")
        if saved["phase"] not in ("source_ready","authorization_ready","handoff_submitted"):
            raise ValueError("invalid checkpoint phase")
        if not all(isinstance(saved[k],str) and sync.COMMIT.fullmatch(saved[k]) for k in ("base","source","prior_release")):
            raise ValueError("invalid checkpoint commit identity")
        auth_ref=saved["authorization"]
        if saved["phase"]=="source_ready":
            if auth_ref is not None:raise ValueError("unexpected authorization in source checkpoint")
        elif not isinstance(auth_ref,str) or not sync.COMMIT.fullmatch(auth_ref):
            raise ValueError("missing checkpoint authorization")
        if saved["prior_release"]!=prior["target_sha"] or saved["prior_version"]!=version:
            raise ValueError("checkpoint prior production changed; reconcile before retry")
        if current not in (saved["base"],auth_ref):
            raise ValueError("checkpoint main changed; reconcile before retry")
        if saved["phase"]=="handoff_submitted" and current!=auth_ref:
            raise ValueError("submitted checkpoint no longer matches main; reconcile before retry")
        head=saved["base"]
    else:
        head=current
    if not saved or current!=saved["authorization"]:
        require_idle_publisher(sync,head,prior)
    def persist(phase,source,authorization=None):
        state={"schema":"cannainsider-handoff-checkpoint-v1","key":key,"base":head,
               "prior_release":prior["target_sha"],"prior_version":version,
               "source":source,"authorization":authorization,"phase":phase}
        # Durable owner-only store, synchronously acknowledged and read back.
        checkpoint_save(key,state)
        if checkpoint_load(key)!=state:
            raise ValueError("private checkpoint write/readback mismatch")
    def verify_parent(commit,parent):
        obj=sync.api("git/commits/"+commit)
        if [p["sha"] for p in obj["parents"]]!=[parent]:
            raise ValueError("checkpoint commit parent differs")
        return obj["tree"]["sha"]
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
    payloads={pdf_path:pdf,registry_path:canonical_bytes({"documents":[row]})}
    intended={p:sync.git_object_sha(raw) for p,raw in payloads.items()}
    retained={p:e for p,e in prior_tree.items() if not p.startswith(sync.SOURCE_PREFIX)}
    if saved:
        source=saved["source"]
        source_tree=verify_parent(source,head)
    else:
        for raw in payloads.values():put_blob(raw)
        deletions=[entry(p,None) for p in prior_tree if p.startswith(sync.SOURCE_PREFIX) and p not in intended]
        base_sha=sync.api("git/commits/"+head)["tree"]["sha"]
        source_tree=new_tree(base_sha,deletions+[entry(p,h) for p,h in sorted(intended.items())])
        if source_tree==base_sha:raise ValueError("identical source already retained; reconcile existing authorization before retry")
        source=new_commit(source_tree,head,"Prepare exact approved CannaInsider public derivative")
    sync.verify_revision_tree(retained,sync.release_tree(source),intended)
    if not saved: persist("source_ready",source)
    capsule={"schema_version":1,"source_sha":source,"prior_release_sha":prior["target_sha"],
             "prior_worker_version":version,"documents":[doc]}
    cap=canonical_bytes(capsule)
    auth=canonical_bytes({"schema_version":1,"authorization_scope":sync.capsule_contract.SCOPE,
                         "authorized":True,"authorized_target_sha":source,"capsule_sha256":digest(cap)})
    sync.capsule_contract.verify_capsule(cap,auth)
    files={sync.CAPSULE_PATH:sync.git_object_sha(cap),sync.AUTH_PATH:sync.git_object_sha(auth)}
    if saved and saved["authorization"]:
        authorization=saved["authorization"]
        verify_parent(authorization,source)
    else:
        put_blob(cap);put_blob(auth)
        auth_tree=new_tree(source_tree,[entry(p,h) for p,h in sorted(files.items())])
        authorization=new_commit(auth_tree,source,"Authorize exact CannaInsider public capsule")
    sync.verify_revision_tree(sync.release_tree(source),sync.release_tree(authorization),files)
    if not saved or saved["phase"]!="handoff_submitted":
        persist("authorization_ready",source,authorization)
    if sync.branch("main")==authorization:
        persist("handoff_submitted",source,authorization)
        return {"status":"handoff_submitted","authorization_sha":authorization,"published":False}
    if sync.branch("main")!=head or sync.live_registry()[0]!=version:
        raise ValueError("main or live production changed before handoff")
    require_idle_publisher(sync,head,prior)
    try:
        result=write("PATCH","git/refs/heads/main",{"sha":authorization,"force":False})
        if result.get("object",{}).get("sha")!=authorization:
            raise ValueError("public handoff acknowledgement differs")
    except Exception:
        if sync.branch("main")!=authorization:raise
    if sync.branch("main")!=authorization:raise ValueError("public handoff not confirmed")
    persist("handoff_submitted",source,authorization)
    return {"status":"handoff_submitted","authorization_sha":authorization,"published":False}

def submit_approved_drive_handoff(api,args,inspector,approval_lookup,record_private,*,checkpoint_load,checkpoint_save):
    """Integration entry point for the existing authorized private plugin runtime.

    The caller must supply the actual existing authenticated approval lookup and
    private provenance store. The checkpoint callbacks must use the existing
    owner-only durable Drive store, never a public CI artifact or session memory.
    Missing authority, runtime or durable storage is a hard blocker.
    """
    sync,write=github_handoff_transport()
    return prepare_approved_handoff(api,args,inspector,approval_lookup,record_private,
        lambda doc,pdf,row,approved_sha:submit_public_capsule(doc,pdf,row,approved_sha,sync=sync,write=write,checkpoint_load=checkpoint_load,checkpoint_save=checkpoint_save),include_record=True)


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
