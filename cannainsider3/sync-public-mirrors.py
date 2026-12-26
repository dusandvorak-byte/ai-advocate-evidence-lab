"""Incremental, already-public append-only mirror preparation and R2 transfer.

Use the existing authorized GitHub transport, production receipt, public
registry, EU R2 bucket and reviewed Worker manifest. No private input, new
audit, DB write or deployment. Default read-only. --stage-r2 stages only
missing content-addressed public bytes and verifies fresh readback.
"""
import argparse
import types
import base64
import datetime
import concurrent.futures
import functools
from collections import OrderedDict, namedtuple
import time
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import re
import subprocess
import stat
import sys
import tempfile
import urllib.request
import urllib.error
import urllib.parse
import zipfile

HERE=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location("public_transport",HERE/"prepare-archive-repairs.py")
transport=importlib.util.module_from_spec(spec);spec.loader.exec_module(transport)
require,digest=transport.require,transport.digest

def timed(label):
    """Emit only operation name, elapsed seconds and success; no payloads or secrets."""
    def decorate(fn):
        @functools.wraps(fn)
        def run(*args, **kwargs):
            started=time.monotonic()
            ok=False
            try:
                result=fn(*args, **kwargs)
                ok=True
                return result
            finally:
                print(f"PERF {label} seconds={time.monotonic()-started:.3f} ok={int(ok)}",file=sys.stderr,flush=True)
        return run
    return decorate

def api(path,raw=False):
    # Fixed allowlisted metric categories, never print the actual path/query.
    categories=(("git/blobs/","blob"),("git/trees/","tree"),("git/commits/","commit"),
                ("git/ref/","ref"),("git/matching-refs/","matching_ref"),
                ("compare/","compare"),("contents/","contents"),("actions/","actions"))
    kind=next((label for prefix,label in categories if path.startswith(prefix)),"other")
    return timed("github."+kind)(transport.api)(path,raw=raw)

def parallel_reads(fn,items,workers=6):
    """Bound independent read-only work; propagate every error before returning."""
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        return list(pool.map(fn,items))

# Process-local, bounded cache of already validated immutable Git blob bytes.
# Never cache refs, receipt state, provider state, live HTTP or R2 reads.
_BLOB_CACHE=OrderedDict()
_BLOB_CACHE_LIMIT=64*1024*1024
_blob_cache_bytes=0

def _remember_blob(key,b):
    global _blob_cache_bytes
    if len(b)>_BLOB_CACHE_LIMIT:return
    while _BLOB_CACHE and _blob_cache_bytes+len(b)>_BLOB_CACHE_LIMIT:
        _,evicted=_BLOB_CACHE.popitem(last=False)
        _blob_cache_bytes-=len(evicted)
    _BLOB_CACHE[key]=b
    _blob_cache_bytes+=len(b)

REPO=transport.REPO
SHA=transport.SHA
COMMIT=transport.COMMIT
PATH=re.compile(r"documents/(?:[A-Za-z0-9_-]+/)*[A-Za-z0-9_.-]+\.pdf")
ID=re.compile(r"doc-[a-z0-9-]+")
HOSTS=("https://cannainsider.eu","https://www.cannainsider.eu")
BUCKET="cannainsider-production-public"
STAGING="cannainsider-3-staging"
MANIFEST="cannainsider3/legacy-public-mirror.json"
READBACK=".github/workflows/cannainsider-production-readback.yml"
PUBLISH=".github/workflows/publish-gh-pages-branch.yml"
DIRECT_PUBLISH=".github/workflows/cannainsider-publish.yml"
SOURCE_PREFIX=".release/cannainsider-source/"
RECIPIENT_SOURCE_PATH=SOURCE_PREFIX+"recipient-corrections.json"
AUTH_PATH=".release/cannainsider-capsule-authorization.json"
CAPSULE_PATH=".release/cannainsider-public-capsule.json"
BOOT_CODE="6beea3b53c3d5a697f1fbe1114af5644a50e2221"
# Observed active Worker and reviewed #447 manifest (409 live records).
DIRECT_BOOT_VERSION="e6255b4d-e421-4892-990c-0ed3f3e38aad"
DIRECT_BOOT_MANIFEST="0cc6a6b56df70d70a0f21c39a02911bedf6917fd"
DIRECT_BOOT_MANIFEST_SHA="96413d0c3f7af36ae1cc7ff8a6dcf2eb06a2cd59ffe8d97d50273a66e79cfa73"
DIRECT_BOOT_RELEASE="b0063618a8d6501308ea4c5f33f48663d5988b98"
# Reviewed #448 runtime-only transition. Read-only run 49588661692
# captured both identical public 409 registries and exact candidate resources.
SLALOM_VERSION="e96784ce-64f0-4681-add0-27442adac4ff"
SLALOM_CODE=DIRECT_BOOT_MANIFEST
SLALOM_TAG="slalom-409-0cc6a6b56df7"
SLALOM_REVIEWED_HEAD="2f40949c681c5af133b4b08ed4b068c3343dee02"
SLALOM_MERGE="2679195b7b001fba67e4edde5d2dace8f7a9a988"
SLALOM_CANONICAL_SHA="5ffc2b9ed93372744ed0cfcdf6fe18c4137e02b5b4788a3903682c08709a6148"
SLALOM_UNIFIED_SHA="74cb987cdc649ec5c1be421dffe92abd14993981f80c0de7866fd5bf18f80254"
AUDIT=".github/workflows/trusted-pdf-shard-diagnostic.yml"
MAX_BATCH=50
sys.path.insert(0,str(HERE.parent/"ops"/"release-pipeline"))
import publisher_capsule as capsule_contract
def branch(name):return api("git/ref/heads/"+name)["object"]["sha"]
def raw(path,commit):return api("contents/"+path+"?ref="+commit,raw=True)
def json_raw(path,commit):return json.loads(raw(path,commit))

# Optional runner-local extension of the existing verified immutable blob cache.
# The ordinary production push job is the only eligible lane; no cross-job,
# cross-attempt, recovery, metadata, or general plan/receipt reuse.
def same_run_blob_directory(rel):
    env=os.environ
    if not (env.get("GITHUB_ACTIONS")=="true" and env.get("GITHUB_REPOSITORY")==REPO
            and env.get("GITHUB_JOB")=="production" and env.get("GITHUB_EVENT_NAME")=="push"
            and env.get("GITHUB_REF")=="refs/heads/main"
            and env.get("GITHUB_WORKFLOW_REF")==REPO+"/.github/workflows/cannainsider-publish.yml@refs/heads/main"
            and env.get("RELEASE_STATUS")=="prepared" and not env.get("PUBLISH_OPERATION")
            and not env.get("ORPHAN_RUN") and not env.get("ORPHAN_ATTEMPT")
            and env.get("RECIPIENT_APPLY","false")=="false"):
        return None
    if rel not in ("data/documents-2026.json","web/data/documents-2026.json",
                   SOURCE_PREFIX+"data/documents-2026.json",".source-commit","web/.source-commit"):
        public_rel=rel.removeprefix(SOURCE_PREFIX).removeprefix("web/")
        if not PATH.fullmatch(public_rel):return None
    auth,target=env.get("AUTH_SHA",""),env.get("PUBLIC_SHA","")
    prior_manifest=env.get("PRIOR_MANIFEST_SHA","")
    run,attempt,receipt=(env.get(k,"") for k in ("GITHUB_RUN_ID","GITHUB_RUN_ATTEMPT","PRIOR_RECEIPT_RUN"))
    if not (COMMIT.fullmatch(auth) and auth==env.get("GITHUB_SHA") and COMMIT.fullmatch(target)
            and COMMIT.fullmatch(prior_manifest) and all(re.fullmatch(r"[1-9][0-9]*",v) for v in (run,attempt,receipt))
            and env.get("RUNNER_TEMP")):
        return None
    runner=Path(env["RUNNER_TEMP"])
    if not runner.is_absolute() or not runner.is_dir():return None
    capsule=runner/"capsule.json"
    if not capsule.is_file() or capsule.stat().st_size>_BLOB_CACHE_LIMIT:return None
    body=capsule.read_bytes()
    # This identity scopes the cache, never authorizes or replaces the actual
    # capsule verifier. That verifier, source tree and fresh guards remain.
    cap=capsule_contract.parse(body)
    if not cap.get("documents") or not COMMIT.fullmatch(cap.get("source_sha","")):
        return None
    if any(k in cap for k in ("recipient_corrections","date_corrections","archive_restoration_v1",
                              "public_copy_sha_reconciliation_v1","web_assets")):
        return None
    scope=digest(json.dumps([REPO,run,attempt,auth,target,prior_manifest,receipt,
                             cap["source_sha"],digest(body)],separators=(",",":")).encode())
    directory=runner/("cannainsider-immutable-blob-v1-"+scope)
    directory.mkdir(mode=0o700,exist_ok=True)
    st=directory.lstat()
    require(stat.S_ISDIR(st.st_mode) and st.st_uid==os.getuid() and stat.S_IMODE(st.st_mode)==0o700,
            "unsafe same-run immutable cache directory")
    return directory

def same_run_blob(directory,key,payload=None):
    """Bounded local cache; verify every disk hit against fresh Git descriptor."""
    if directory is None:return None
    import fcntl
    oid,size=key
    require(COMMIT.fullmatch(oid) and type(size) is int and 0<=size<=_BLOB_CACHE_LIMIT,
            "invalid same-run immutable cache key")
    name=oid+"-"+str(size)
    path=directory/name
    fd=os.open(directory/".lock",os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW,0o600)
    with os.fdopen(fd,"rb+") as lock:
        st=os.fstat(lock.fileno())
        require(stat.S_ISREG(st.st_mode) and st.st_uid==os.getuid() and stat.S_IMODE(st.st_mode)==0o600,
                "unsafe same-run immutable cache lock")
        fcntl.flock(lock.fileno(),fcntl.LOCK_EX)
        def checked(blob):
            require(len(blob)==size and hashlib.sha1(b"blob "+str(size).encode()+b"\x00"+blob).hexdigest()==oid,
                    "same-run immutable cache bytes differ")
            return blob
        try:
            fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
        except FileNotFoundError:
            fd=None
        if fd is not None:
            with os.fdopen(fd,"rb") as cached:
                st=os.fstat(cached.fileno())
                require(stat.S_ISREG(st.st_mode) and st.st_uid==os.getuid()
                        and stat.S_IMODE(st.st_mode)==0o600 and st.st_size==size,
                        "same-run immutable cache descriptor differs")
                value=checked(cached.read(size+1))
            if payload is not None:require(value==checked(payload),"same-run immutable concurrent bytes differ")
            return value
        if payload is None:return None
        checked(payload)
        files=[p for p in directory.iterdir() if p.name!=".lock"]
        entries=[]
        for file in files:
            st=file.lstat()
            require(re.fullmatch(r"[0-9a-f]{40}-[0-9]+",file.name)
                    and stat.S_ISREG(st.st_mode) and st.st_uid==os.getuid()
                    and stat.S_IMODE(st.st_mode)==0o600 and st.st_size<=_BLOB_CACHE_LIMIT,
                    "unexpected same-run immutable cache entry")
            entries.append(st)
        # Admission only, no eviction or deletion. Runner owns cleanup;
        # bounded misses use the unchanged authenticated remote path.
        if len(entries)>=512 or sum(st.st_size for st in entries)+size>_BLOB_CACHE_LIMIT:return payload
        with tempfile.NamedTemporaryFile(dir=directory,prefix=".pending-",delete=False) as fresh:
            tmp=Path(fresh.name);fresh.write(payload);fresh.flush();os.fsync(fresh.fileno())
        os.replace(tmp,path)
        return payload

@timed("github.verified_blob")
def git_blob(rel,tree):
    # gh.exe raw binary stdout can be transformed by the Windows terminal
    # encoding layer. Fetch the exact Git blob as JSON/Base64 instead.
    e=tree.get(rel)
    require(e and e["type"]=="blob" and e["mode"]=="100644" and
            type(e["size"]) is int and 0<=e["size"]<=64*1024*1024,"missing or oversized public Git blob")
    require(COMMIT.fullmatch(e["sha"]),"invalid Git blob identity")
    key=(e["sha"],e["size"])
    if key in _BLOB_CACHE:
        _BLOB_CACHE.move_to_end(key)
        return _BLOB_CACHE[key]
    directory=same_run_blob_directory(rel)
    cached=same_run_blob(directory,key)
    if cached is not None:
        _remember_blob(key,cached)
        return cached
    obj=api("git/blobs/"+e["sha"])
    require(obj["sha"]==e["sha"] and obj["size"]==e["size"] and obj["encoding"]=="base64","Git blob descriptor mismatch")
    b=base64.b64decode("".join(obj["content"].split()),validate=True)
    require(len(b)==e["size"] and hashlib.sha1(b"blob "+str(len(b)).encode()+b"\x00"+b).hexdigest()==e["sha"],"Git blob differs")
    same_run_blob(directory,key,b)
    _remember_blob(key,b)
    return b

def public_blob(rel,commit,tree):
    b=git_blob(rel,tree)
    require(transport.live(rel)==b,"live GitHub Pages differs from pinned branch")
    return b
def by_id(reg):
    docs=reg["documents"];out={d["id"]:d for d in docs}
    require(len(out)==len(docs) and all(ID.fullmatch(k) for k in out),"invalid or duplicate document ID")
    return out
def run_checked(run_id,path):
    r=api("actions/runs/"+str(run_id))
    require(r["path"]==path and r["head_branch"]=="main" and
            r["repository"]["full_name"]==REPO and r["head_repository"]["full_name"]==REPO and
            r["status"]=="completed" and r["conclusion"]=="success","not a successful trusted main workflow")
    return r
def transport_proof(run_id,commit,source):
    run_checked(run_id,PUBLISH)
    j=api("actions/runs/"+str(run_id)+"/jobs?per_page=100")
    jobs=[j for j in j["jobs"] if j["conclusion"]=="success" and
          any(s["name"]=="Publikovat ověřené soubory do jediné větve gh-pages" and s["conclusion"]=="success" for s in j["steps"]) and
          any(s["name"] in ("Ověřit živou produkci po publikaci","Ověřit mezikrok GitHub Pages po přenosu") and s["conclusion"]=="success" for s in j["steps"])]
    require(len(jobs)==1,"no successful actual transport and readback job (green skip is not release)")
    logs=subprocess.check_output(["gh","run","view",str(run_id),"--repo",REPO,"--job",str(jobs[0]["id"]),"--log"],timeout=120).decode("utf-8","replace")
    events=[]
    for line in logs.splitlines():
        if '"event": "release-completion-selection"' not in line:continue
        try:events.append(json.loads(line[line.index('{"event":'):].strip()))
        except (ValueError,TypeError):continue
    ev=[e for e in events if e.get("mode")=="publish" and e.get("audit_target")==source]
    require(len(ev)==1,"exact source not selected by release gate")
    ar=run_checked(ev[0]["audit_run_id"],AUDIT)
    require(ar["head_sha"]==source,"trusted audit source differs")
    msg=api("git/commits/"+commit)["message"]
    require(msg=="Publish verified Evidence Lab 2.0 from "+source and
            re.search(r"\b[0-9a-f]{7,40}\.\.\."+commit[:8]+r"[0-9a-f]* HEAD -> gh-pages",logs),
            "transport did not publish pinned gh-pages commit")
    return ev[0]["audit_run_id"]
def trusted_artifact(run_id,name,filename,limit=1048576):
    result=api("actions/runs/"+str(run_id)+"/artifacts?per_page=100")
    require(result.get("total_count",101)<=100,"artifact enumeration incomplete")
    a=result["artifacts"]
    a=[x for x in a if x["name"]==name and not x["expired"]]
    require(len(a)==1,"missing live production receipt")
    item=a[0]
    require(0<item["size_in_bytes"]<=limit,"receipt archive size")
    # Download through the already authenticated CLI; verify the provider's
    # advertised artifact digest before extracting only receipt.json.
    b=api("actions/artifacts/"+str(item["id"])+"/zip",raw=True)
    require(len(b)==item["size_in_bytes"] and item.get("digest")=="sha256:"+digest(b),"receipt artifact digest")
    with zipfile.ZipFile(io.BytesIO(b)) as z:
        require(z.namelist()==[filename] and z.getinfo(filename).file_size<=limit,"receipt archive shape")
        return z.read(filename)

def trusted_recovery_producer(run_id,attempt_number,authorization,head):
    """The protected workflow producer commit and owner authorization are distinct."""
    require(type(run_id) is int and run_id>0 and type(attempt_number) is int and attempt_number>0
        and COMMIT.fullmatch(authorization) and COMMIT.fullmatch(head),"invalid recovery producer identity")
    run=api("actions/runs/"+str(run_id));producer=run.get("head_sha","")
    require(run.get("path")==DIRECT_PUBLISH and run.get("head_branch")=="main"
        and run.get("repository",{}).get("full_name")==REPO and run.get("head_repository",{}).get("full_name")==REPO
        and run.get("status")=="completed" and run.get("event") in ("push","workflow_dispatch")
        and run.get("run_attempt",0)>=attempt_number and COMMIT.fullmatch(producer)
        and api("compare/"+producer+"..."+head).get("status") in ("identical","ahead"),
        "recovery attempt producer not trusted protected main")
    if producer!=authorization:
        require(run.get("event")=="workflow_dispatch" and run.get("run_attempt")==attempt_number
            and api("compare/"+authorization+"..."+producer).get("status") in ("identical","ahead")
            and raw(AUTH_PATH,producer)==raw(AUTH_PATH,authorization)
            and raw(CAPSULE_PATH,producer)==raw(CAPSULE_PATH,authorization),
            "recovery producer original authorization or capsule differs")
    return run


def verified_optimized_history(run_id,attempt_number,producer,attempt,proof):
    """Immutable optimized upload intent + returned UUID acknowledgment."""
    require(isinstance(proof,dict) and set(proof)=={"run","attempt","head","module_sha256","proof_run",
        "superseded_version","superseded_module_sha256","intent_sha256"},"optimized historical proof shape")
    protected=run_checked(proof["proof_run"],DIRECT_PUBLISH)
    require(protected.get("event")=="workflow_dispatch","optimized independent proof workflow")
    independent=json.loads(trusted_artifact(proof["proof_run"],"cannainsider-orphan-proof","orphan-proof.json"))
    require(independent.get("status")=="orphan_verified_inactive_read_only"
        and independent.get("original_run")==proof["run"] and independent.get("original_attempt")==proof["attempt"]
        and independent.get("original_head")==proof["head"] and independent.get("authorization_sha")==attempt["authorization_sha"]
        and independent.get("target_sha")==attempt["target_sha"] and independent.get("manifest_sha256")==attempt["manifest_sha256"]
        and independent.get("capsule_sha256")==attempt["capsule_sha256"] and independent.get("config_sha256")==attempt["config_sha256"]
        and independent.get("prior_worker_version")==attempt["prior_version"]
        and independent.get("new_version")==proof["superseded_version"]!=attempt["new_version"]
        and independent.get("module_sha256")==proof["superseded_module_sha256"]!=proof["module_sha256"],
        "optimized historical independent proof mismatch")
    intent_raw=trusted_artifact(run_id,"cannainsider-optimized-intent-"+str(attempt_number),"optimized-intent.json",16*1024*1024)
    intent=json.loads(intent_raw)
    require(digest(intent_raw)==proof["intent_sha256"] and intent.get("status")=="optimized_worker_upload_intent"
        and intent.get("run_id")==run_id and intent.get("attempt")==attempt_number and intent.get("head")==producer
        and intent.get("proof_run")==proof["proof_run"] and intent.get("module_sha256")==proof["module_sha256"]
        and intent.get("superseded_version")==proof["superseded_version"] and intent.get("superseded_module_sha256")==proof["superseded_module_sha256"]
        and intent.get("authorization_sha")==attempt["authorization_sha"] and intent.get("target_sha")==attempt["target_sha"]
        and intent.get("prior_worker_version")==attempt["prior_version"] and intent.get("config_sha256")==attempt["config_sha256"]
        and intent.get("capsule_sha256")==attempt["capsule_sha256"] and intent.get("manifest_sha256")==attempt["manifest_sha256"]
        and intent.get("snapshot_sha256")==independent["snapshot_sha256"],"optimized historical intent mismatch")
    ack=json.loads(trusted_artifact(run_id,"cannainsider-optimized-upload-ack-"+str(attempt_number),"optimized-upload-ack.json"))
    require(ack=={"status":"provider_upload_acknowledged_unverified","run_id":run_id,"attempt":attempt_number,
        "head":producer,"authorization_sha":attempt["authorization_sha"],"target_sha":attempt["target_sha"],
        "prior_worker_version":attempt["prior_version"],"superseded_version":proof["superseded_version"],
        "new_version":attempt["new_version"],"intent_sha256":proof["intent_sha256"],"expected_module_sha256":proof["module_sha256"],
        "manifest_sha256":attempt["manifest_sha256"]},"optimized historical upload acknowledgement mismatch")
    return independent,intent


# Only issued inside receipt_for after its complete historical trust chain succeeds.
# Never serialized, never a CLI input, never shared across process/phase boundaries.
_ReceiptEvidence=namedtuple("_ReceiptEvidence","run_id identity raw")

def receipt_run_identity(run):
    return tuple(run.get(k) for k in ("path","head_sha","run_attempt","event"))

@timed("github.receipt_reuse")
def reuse_checked_receipt(run_id,evidence):
    require(type(evidence) is _ReceiptEvidence and evidence.run_id==run_id,
            "verified receipt evidence must belong to this exact run")
    run=run_checked(run_id,evidence.identity[0])
    require(receipt_run_identity(run)==evidence.identity,"receipt run identity changed within phase")
    raw=trusted_artifact(run_id,"cannainsider-production-receipt","receipt.json")
    require(raw==evidence.raw,"receipt bytes changed within phase")
    receipt=json.loads(raw)
    if run["path"]==DIRECT_PUBLISH:
        require(direct_revision(receipt["authorization_sha"])==receipt["target_sha"],"prior public revision moved")
    return receipt

def validate_restoration_final_receipt(receipt,manifest_bytes):
    spec=importlib.util.spec_from_file_location("restoration_contract",HERE/"restoration_contract.py")
    restoration=importlib.util.module_from_spec(spec);spec.loader.exec_module(restoration)
    require(restoration.validate_manifest(json.loads(manifest_bytes,object_pairs_hook=capsule_contract.unique))
            and receipt.get(restoration.KEY)==restoration.VALUE and receipt.get("manifest_sha256")==digest(manifest_bytes)
            and receipt.get("changed_documents")==receipt.get("downloaded_pdfs")==0 and receipt.get("restored_pdf_count")==2 and receipt.get("restored_alias_count")==16
            and receipt.get("runtime_revision")==receipt.get("target_sha") and SHA.fullmatch(receipt.get("runtime_snapshot_sha256") or ""),
            "restoration final receipt identity differs")
    expected=[{"host":h,"path":alias,"sha256":r["sha256"],"size":r["size"]}
              for h in HOSTS for r in restoration.ROWS for alias in restoration.aliases(r["path"])]
    require(receipt.get("restoration_verified")==expected,"restoration final exact alias coverage differs")
    staged=receipt.get("restoration_readback")
    require(isinstance(staged,list) and len(staged)==2 and len({p["id"] for p in staged})==2,"restoration final R2 coverage differs")
    require(receipt.get("restoration_r2_writes")==sum(p.get("action")=="uploaded" for p in staged),"restoration R2 write count differs")
    for row in restoration.ROWS:
        proof=[p for p in staged if p["id"]==row["id"]]
        require(len(proof)==1 and set(proof[0])=={"id","sha256","size","action"} and
                proof[0]["sha256"]==row["sha256"] and proof[0]["size"]==row["size"] and
                proof[0]["action"] in ("uploaded","retained"),"restoration final R2 proof differs")

@timed("github.receipt")
def receipt_for(run_id,*,evidence=False):
    run=api("actions/runs/"+str(run_id))
    require(run.get("path") in (READBACK,DIRECT_PUBLISH),"unknown production receipt authority")
    run_checked(run_id,run["path"])
    receipt_raw=trusted_artifact(run_id,"cannainsider-production-receipt","receipt.json")
    r=json.loads(receipt_raw)
    require(r.get("status")=="live_readback_verified" and COMMIT.fullmatch(r.get("target_sha","")) and
            [x["host"] for x in r["hosts"]]==list(HOSTS),"invalid prior production receipt")
    if run["path"]==DIRECT_PUBLISH:
        require(run.get("event") in ("push","workflow_dispatch") and SHA.fullmatch(r.get("manifest_sha256",""))
                and COMMIT.fullmatch(r.get("authorization_sha",""))
                and r.get("code_commit") in (BOOT_CODE,SLALOM_CODE)
                and direct_revision(r["authorization_sha"])==r["target_sha"],"invalid direct publisher receipt")
        if r["authorization_sha"]!=run.get("head_sha") and "orphan_proof" in r:
            proof=r["orphan_proof"];adoption_attempt=r.get("orphan_adoption_attempt")
            historical="recovered_run" in r
            if historical:
                require(type(r.get("recovered_run")) is int and type(r.get("recovered_attempt")) is int
                        and r["recovered_attempt"]==adoption_attempt and "superseded_version" in proof,
                        "optimized historical recovery receipt identity")
                adoption_run_id=r["recovered_run"]
                adoption_run=trusted_recovery_producer(adoption_run_id,adoption_attempt,r["authorization_sha"],run["head_sha"])
                require(r.get("recovered_head")==adoption_run["head_sha"] and adoption_run.get("conclusion")=="failure",
                        "optimized historical recovery producer mismatch")
            else:adoption_run_id=run_id;adoption_run=run
            require(run.get("event")=="workflow_dispatch" and r.get("recovery_head")==run.get("head_sha")
                    and isinstance(proof,dict) and set(proof) in ({"run","attempt","head","module_sha256"},{"run","attempt","head","module_sha256","proof_run"},{"run","attempt","head","module_sha256","proof_run","superseded_version","superseded_module_sha256","intent_sha256"})
                    and type(proof["run"]) is int and type(proof["attempt"]) is int
                    and COMMIT.fullmatch(proof["head"]) and SHA.fullmatch(proof["module_sha256"])
                    and type(adoption_attempt) is int and adoption_attempt==adoption_run.get("run_attempt"),
                    "invalid orphan recovery receipt")
            original=api("actions/runs/"+str(proof["run"]))
            require(original.get("path")==DIRECT_PUBLISH and original.get("head_branch")=="main"
                    and original.get("repository",{}).get("full_name")==REPO and original.get("head_repository",{}).get("full_name")==REPO
                    and original.get("head_sha")==proof["head"] and original.get("run_attempt")==proof["attempt"]
                    and original.get("status")=="completed" and original.get("conclusion")=="failure"
                    and raw(AUTH_PATH,proof["head"])==raw(AUTH_PATH,r["authorization_sha"])
                    and raw(CAPSULE_PATH,proof["head"])==raw(CAPSULE_PATH,r["authorization_sha"]),
                    "orphan receipt original run identity")
            if "proof_run" in proof:
                protected=run_checked(proof["proof_run"],DIRECT_PUBLISH)
                require(protected.get("event")=="workflow_dispatch","orphan independent proof run not protected")
                independent=json.loads(trusted_artifact(proof["proof_run"],"cannainsider-orphan-proof","orphan-proof.json"))
                require(independent.get("status")=="orphan_verified_inactive_read_only"
                    and independent.get("authorization_sha")==r["authorization_sha"] and independent.get("target_sha")==r["target_sha"]
                    and independent.get("manifest_sha256")==r["manifest_sha256"],"orphan independent proof receipt mismatch")
                expected_overlay=snapshot_digest(r["editorial_overlay"]) if r.get("editorial_overlay") else None
                require(independent.get("editorial_overlay_sha256")==expected_overlay,"orphan receipt editorial descriptor differs")
                if "superseded_version" in proof:
                    require(independent.get("module_sha256")==proof["superseded_module_sha256"]
                        and independent.get("new_version")==proof["superseded_version"]!=r["runtime_version"],
                        "optimized original independent proof mismatch")
                    intent_raw=trusted_artifact(adoption_run_id,"cannainsider-optimized-intent-"+str(adoption_attempt),"optimized-intent.json",16*1024*1024)
                    intent=json.loads(intent_raw)
                    require(intent.get("editorial_overlay_sha256")==expected_overlay,"optimized receipt editorial descriptor differs")
                    require(digest(intent_raw)==proof["intent_sha256"] and intent.get("status")=="optimized_worker_upload_intent"
                        and intent.get("run_id")==adoption_run_id and intent.get("attempt")==adoption_attempt and intent.get("head")==adoption_run["head_sha"]
                        and intent.get("proof_run")==proof["proof_run"] and intent.get("module_sha256")==proof["module_sha256"]
                        and intent.get("superseded_version")==proof["superseded_version"] and intent.get("superseded_module_sha256")==proof["superseded_module_sha256"]
                        and intent.get("authorization_sha")==r["authorization_sha"] and intent.get("target_sha")==r["target_sha"]
                        and intent.get("capsule_sha256")==r["capsule_sha256"] and intent.get("manifest_sha256")==r["manifest_sha256"],
                        "optimized durable intent receipt mismatch")
                else:
                    require(independent.get("module_sha256")==proof["module_sha256"] and independent.get("new_version")==r["runtime_version"],
                        "orphan independent proof receipt mismatch")
            suffix=str(adoption_run_id)+"-"+str(adoption_attempt)
            b=trusted_artifact(adoption_run_id,"cannainsider-activation-attempt-"+suffix,"activation-attempt.json")
            attempt=capsule_contract.validate_attempt(json.loads(b))
            capsule_contract.verify_durable_attempt(b,attempt)
            context=json.loads(trusted_artifact(adoption_run_id,"cannainsider-activation-context-"+suffix,"activation-context.json",16*1024*1024))
            require(context.get("editorial_overlay")==r.get("editorial_overlay")
                    and context.get("runtime_module_sha256")==r.get("runtime_module_sha256"),"orphan receipt retained editorial context differs")
            require(context.get("attempt")==attempt and context.get("orphan_proof")==proof and
                    all(attempt[k]==r[k] for k in ("authorization_sha","target_sha","manifest_sha256","capsule_sha256","source_sha"))
                    and attempt["new_version"]==r["runtime_version"],"orphan receipt differs from durable adopted attempt")
            if historical:
                verified_optimized_history(adoption_run_id,adoption_attempt,adoption_run["head_sha"],attempt,proof)
        elif r["authorization_sha"]!=run.get("head_sha"):
            require(run.get("event")=="workflow_dispatch" and r.get("recovery_head")==run.get("head_sha")
                    and type(r.get("recovered_run")) is int and type(r.get("recovered_attempt")) is int,
                    "invalid historical recovery receipt")
            original=trusted_recovery_producer(r["recovered_run"],r["recovered_attempt"],r["authorization_sha"],run["head_sha"])
            require(original.get("head_sha")==r.get("recovered_head",r["authorization_sha"]),
                    "recovered receipt original run identity")
            name="cannainsider-activation-attempt-"+str(r["recovered_run"])+"-"+str(r["recovered_attempt"])
            b=trusted_artifact(r["recovered_run"],name,"activation-attempt.json")
            attempt=capsule_contract.validate_attempt(json.loads(b))
            capsule_contract.verify_durable_attempt(b,attempt)
            require(all(attempt[k]==r[k] for k in ("authorization_sha","target_sha","manifest_sha256","capsule_sha256","source_sha"))
                    and attempt["new_version"]==r["runtime_version"],"recovered receipt differs from original attempt")
    if r.get("mode")=="a10_metadata_only":
        require(run["path"]==DIRECT_PUBLISH and run.get("event")=="workflow_dispatch",
                "A10 receipt is not the protected manual Publisher")
        spec=importlib.util.spec_from_file_location("a10_same_worker",HERE/"a10-same-worker-transaction.py")
        module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        module.verify_persisted_receipt(types.SimpleNamespace(raw=raw,api=api,run_checked=run_checked,direct_revision=direct_revision,
                AUTH_PATH=AUTH_PATH,CAPSULE_PATH=CAPSULE_PATH),run_id,r,
            trusted_artifact(run_id,"cannainsider-public-mirror-manifest","legacy-public-mirror.json",8*1024*1024))
    if r.get("mode")=="a10_metadata_worker_v1":
        require(run["path"]==DIRECT_PUBLISH and run.get("event")=="workflow_dispatch",
                "A10 Worker receipt is not the protected manual Publisher")
        spec=importlib.util.spec_from_file_location("a10_successor_worker",HERE/"a10-worker-protected-transaction.py")
        module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        module.verify_persisted_receipt(run_id,r,
            trusted_artifact(run_id,"cannainsider-public-mirror-manifest","legacy-public-mirror.json",8*1024*1024))
    if r.get("mode")=="html_metadata_apply":
        require(run["path"]==DIRECT_PUBLISH and run.get("event")=="workflow_dispatch","HTML19 receipt not protected manual Publisher")
        spec=importlib.util.spec_from_file_location("html19_protected",HERE/"html-link-metadata-transaction.py")
        module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        module.verify_persisted_receipt(types.SimpleNamespace(raw=raw,api=api,run_checked=run_checked,direct_revision=direct_revision,release_tree=release_tree,git_blob=git_blob,receipt_for=receipt_for,trusted_artifact=trusted_artifact,AUTH_PATH=AUTH_PATH,CAPSULE_PATH=CAPSULE_PATH),run_id,r,
            trusted_artifact(run_id,"cannainsider-public-mirror-manifest","legacy-public-mirror.json",8*1024*1024))
    if r.get("mode")=="a11_combined_metadata_v1":
        require(run["path"]==DIRECT_PUBLISH and run.get("event")=="workflow_dispatch","A11 receipt not protected manual Publisher")
        spec=importlib.util.spec_from_file_location("a11_protected",HERE/"a11-protected-transaction.py")
        module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        module.verify_persisted_receipt(run_id,r,trusted_artifact(run_id,"cannainsider-public-mirror-manifest","legacy-public-mirror.json",8*1024*1024))
    if r.get("mode")=="r498_p1_worker_first_v1":
        require(run["path"]==DIRECT_PUBLISH and run.get("event")=="workflow_dispatch","R498 receipt not protected manual Publisher")
        spec=importlib.util.spec_from_file_location("r498_protected_receipt",HERE/"r498-protected-apply.py")
        module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        module.verify_persisted_receipt(run_id,r,trusted_artifact(run_id,"cannainsider-public-mirror-manifest","legacy-public-mirror.json",8*1024*1024))
    if r.get("mode")=="r498_p2_citations_worker_first_v1":
        require(run["path"]==DIRECT_PUBLISH and run.get("event")=="workflow_dispatch","R498 P2 receipt not protected manual Publisher")
        spec=importlib.util.spec_from_file_location("r498_p2_protected_receipt",HERE/"r498-protected-p2-apply.py")
        module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        module.verify_persisted_receipt(run_id,r,trusted_artifact(run_id,"cannainsider-public-mirror-manifest","legacy-public-mirror.json",8*1024*1024))
    if "archive_restoration_v1" in r:
        require(run["path"]==DIRECT_PUBLISH and run.get("event")=="workflow_dispatch","restoration receipt is not the protected manual publisher")
        cap=capsule_contract.verify_capsule(raw(CAPSULE_PATH,r["authorization_sha"]),raw(AUTH_PATH,r["authorization_sha"]))
        require(cap.get("archive_restoration_v1")==r["archive_restoration_v1"],"restoration receipt lacks exact authorization")
        validate_restoration_final_receipt(r,trusted_artifact(run_id,"cannainsider-public-mirror-manifest","legacy-public-mirror.json",8*1024*1024))
    return _ReceiptEvidence(run_id,receipt_run_identity(run),receipt_raw) if evidence else r
def snapshot_digest(reg):
    return digest(json.dumps(reg,ensure_ascii=False,sort_keys=True,separators=(",",":")).encode())

def resolve_direct_anchor(receipt,version,canonical,unified):
    """Derive a runtime anchor; never mint a replacement document receipt.

    The only permitted runtime-only transition is the exact independently
    reviewed and merged #448 candidate. Its live registries must still be
    byte-equivalent as canonical JSON to the separately captured 409 state.
    The activator additionally checks the actual provider version/tag/resources.
    """
    if receipt.get("runtime_version")==version:return receipt
    require(version==SLALOM_VERSION and receipt.get("runtime_version")==DIRECT_BOOT_VERSION
            and receipt.get("target_sha")==DIRECT_BOOT_RELEASE and receipt.get("status")=="live_readback_verified"
            and [h.get("registry_count") for h in receipt.get("hosts",[])]==[409,409],
            "prior receipt is not the active version or exact reviewed runtime transition")
    require(snapshot_digest(canonical)==SLALOM_CANONICAL_SHA and snapshot_digest(unified)==SLALOM_UNIFIED_SHA,
            "Slalom runtime transition changed the exact 409 public baseline")
    pr=api("pulls/448")
    require(pr.get("merged") is True and pr.get("merge_commit_sha")==SLALOM_MERGE
            and pr.get("head",{}).get("sha")==SLALOM_REVIEWED_HEAD,"reviewed Slalom transition merge differs")
    # Keep the original receipt evidence intact; this copy is an internal
    # derived runtime anchor, never a new receipt artifact.
    return {**receipt,"runtime_version":version,"runtime_transition_from":DIRECT_BOOT_VERSION,
            "code_commit":SLALOM_CODE}

def latest_receipt(include_direct=False, expected_target=None):
    version,canonical,unified=live_registry()
    runs=[]
    workflows=("cannainsider-production-readback.yml","cannainsider-publish.yml") if include_direct else ("cannainsider-production-readback.yml",)
    for workflow in workflows:
        runs.extend(api("actions/workflows/"+workflow+"/runs?branch=main&status=success&per_page=30")["workflow_runs"])
    for r in sorted(runs,key=lambda v:v.get("updated_at",""),reverse=True):
        arts=api("actions/runs/"+str(r["id"])+"/artifacts?per_page=100")["artifacts"]
        if any(a["name"]=="cannainsider-production-receipt" and not a["expired"] for a in arts):
            receipt=receipt_for(r["id"])
            if receipt.get("runtime_version")==version and (expected_target is None or receipt.get("target_sha")==expected_target):return r["id"],receipt
            if include_direct and version==SLALOM_VERSION and receipt.get("runtime_version")==DIRECT_BOOT_VERSION and receipt.get("target_sha")==DIRECT_BOOT_RELEASE:
                return r["id"],resolve_direct_anchor(receipt,version,canonical,unified)
    raise ValueError("no exact successful receipt for current live Worker")
def open_public_get(req, *, timeout):
    """Retry only transient HTTP responses for exact allowlisted read-only GETs.

    Content, status, URL, version and SHA checks remain with the callers.
    No retry of a mutation, redirect, authentication error or integrity failure.
    """
    require(req.get_method()=="GET","public retry requires GET")
    require(any(req.full_url.startswith(host+"/") for host in HOSTS),
            "public retry host outside existing allowlist")
    for attempt in range(3):
        try:
            return urllib.request.urlopen(req,timeout=timeout)
        except urllib.error.HTTPError as error:
            if error.code not in (502,503,504) or attempt==2:
                raise
            error.close()
            print(f"Public read transient HTTP {error.code}; retry {attempt+1}/2",
                  file=sys.stderr,flush=True)
            time.sleep(attempt+1)

PUBLIC_PREFLIGHT_PATHS=("/api/release","/data/documents-2026.json","/api/registry")

@timed("http.registry_endpoint")
def read_host_raw(host,path):
    require(host in HOSTS and path in PUBLIC_PREFLIGHT_PATHS,"public registry route outside exact allowlist")
    url=host+path
    req=urllib.request.Request(url,headers={"Cache-Control":"no-cache","User-Agent":"CannaInsider-public-sync-readback/1.0"})
    with open_public_get(req,timeout=45) as r:
        require(r.status==200 and r.geturl()==url,"live registry URL/status mismatch")
        b=r.read(8*1024*1024+1)
        require(0<len(b)<=8*1024*1024,"registry too large or empty")
        return b,r.headers.get("X-CannaInsider-Version")

def read_host(host,path):
    b,v=read_host_raw(host,path)
    return json.loads(b),v
def verify_public_preflight_identity(record):
    require(os.environ.get("GITHUB_ACTIONS")=="true" and os.environ.get("GITHUB_EVENT_NAME")=="workflow_dispatch"
        and os.environ.get("GITHUB_REPOSITORY")==REPO and os.environ.get("GITHUB_REF")=="refs/heads/main"
        and os.environ.get("GITHUB_JOB") in ("verify-release","create-public-revision","production")
        and os.environ.get("CANNAINSIDER_ORPHAN_PUBLIC_READ")=="true","public preflight outside exact orphan transaction")
    require(set(record)=={"status","run_id","attempt","head","authorization_sha","proof_run","version","revision","snapshot_sha256","canonical","unified"}
        and record["status"]=="full_public_preflight_verified" and record["run_id"]==int(os.environ["GITHUB_RUN_ID"])
        and record["attempt"]==int(os.environ["GITHUB_RUN_ATTEMPT"]) and record["head"]==os.environ["GITHUB_SHA"]
        and record["authorization_sha"]==os.environ["AUTH_SHA"] and record["proof_run"]==int(os.environ["ORPHAN_PROOF_RUN"])
        and COMMIT.fullmatch(record["revision"]) and COMMIT.fullmatch(record["head"])
        and SHA.fullmatch(record["snapshot_sha256"]) and isinstance(record["version"],str),"public preflight run identity")
    c,u=by_id(record["canonical"]),by_id(record["unified"])
    require(set(c)==set(u) and record["unified"]["counts"]["total"]==len(u),"public preflight registry identity")
    for id,d in c.items():
        p=d.get("public") or {};pdf=p.get("pdf");h=p.get("sha256");row=u[id]
        require(row.get("pdf")==("/"+pdf if pdf else None)
                and (row.get("sha256")==h if pdf else row.get("sha256") is None and row.get("registry_sha256")==h)
                and (d.get("issue_date") or None)==(row.get("issue_date") or None),"public preflight exact PDF/date identity")
    return record


def verify_public_preflight_anchor(record):
    for host in HOSTS:
        release,version=read_host(host,"/api/release")
        require(version==release.get("version")==record["version"] and release.get("runtime_revision")==record["revision"]
            and release.get("runtime_snapshot_sha256")==record["snapshot_sha256"]
            and release.get("scope")=="d1-authoritative","public preflight current anchor changed")
    return record["version"],record["canonical"],record["unified"]


def checkpoint_identity(proof):
    require(os.environ.get("GITHUB_ACTIONS")=="true" and os.environ.get("GITHUB_EVENT_NAME")=="workflow_dispatch"
        and os.environ.get("GITHUB_REPOSITORY")==REPO and os.environ.get("GITHUB_REF")=="refs/heads/main"
        and os.environ.get("GITHUB_JOB")=="verify-release"
        and os.environ.get("CANNAINSIDER_ORPHAN_PUBLIC_READ")=="true"
        and not os.environ.get("CANNAINSIDER_PUBLIC_PREFLIGHT"),"public checkpoint outside protected preflight")
    auth=os.environ["AUTH_SHA"];head=os.environ["GITHUB_SHA"];proof_run=int(os.environ["ORPHAN_PROOF_RUN"])
    require(COMMIT.fullmatch(auth) and COMMIT.fullmatch(head) and proof_run>0
        and proof["authorization_sha"]==auth and COMMIT.fullmatch(proof["prior_release_sha"])
        and SHA.fullmatch(proof["snapshot_sha256"]) and isinstance(proof["prior_worker_version"],str),
        "public checkpoint orphan proof identity")
    return {"authorization_sha":auth,"proof_run":proof_run,"version":proof["prior_worker_version"],
        "revision":proof["prior_release_sha"],"snapshot_sha256":proof["snapshot_sha256"]}


def checkpoint_route_identity(row,identity):
    require(isinstance(row,dict) and set(row)=={"host","path","version","body_sha256","body_base64","size","source_run","source_attempt","source_head"}
        and row["host"] in HOSTS and row["path"] in PUBLIC_PREFLIGHT_PATHS and row["version"]==identity["version"]
        and type(row["source_run"]) is int and row["source_run"]>0
        and type(row["source_attempt"]) is int and row["source_attempt"]>0
        and COMMIT.fullmatch(row["source_head"]) and isinstance(row["body_base64"],str)
        and type(row["size"]) is int and 0<row["size"]<=8*1024*1024 and SHA.fullmatch(row["body_sha256"]),
        "public checkpoint endpoint identity")
    raw=base64.b64decode(row["body_base64"],validate=True)
    require(len(raw)==row["size"] and digest(raw)==row["body_sha256"],"public checkpoint endpoint byte digest mismatch")
    value=json.loads(raw)
    require(isinstance(value,dict),"public checkpoint endpoint JSON shape")
    if row["path"]=="/api/release":
        require(value.get("version")==identity["version"] and value.get("runtime_revision")==identity["revision"]
            and value.get("runtime_snapshot_sha256")==identity["snapshot_sha256"]
            and value.get("scope")=="d1-authoritative","public checkpoint release anchor changed")
    else:
        ids=by_id(value)
        if row["path"]=="/api/registry":
            require(value["counts"]["total"]==len(ids),"public checkpoint unified count mismatch")
    return value


def validate_checkpoint(record,identity):
    require(isinstance(record,dict) and set(record)==set(identity)|{"schema","status","run_id","attempt","head","routes","failures"}
        and record["schema"]==1 and record["status"] in ("partial","complete")
        and all(record[k]==v for k,v in identity.items()) and type(record["run_id"]) is int and record["run_id"]>0
        and type(record["attempt"]) is int and record["attempt"]>0 and COMMIT.fullmatch(record["head"])
        and isinstance(record["routes"],list) and isinstance(record["failures"],list),
        "public checkpoint prior identity differs or invalid")
    rows={}
    for row in record["routes"]:
        checkpoint_route_identity(row,identity)
        key=(row["host"],row["path"])
        require(key not in rows,"duplicate checkpoint endpoint")
        rows[key]=row
    if record["status"]=="complete":
        require(set(rows)=={(h,p) for h in HOSTS for p in PUBLIC_PREFLIGHT_PATHS},"incomplete purported full checkpoint")
    return rows


def trusted_preflight_checkpoint(run_id,identity,head):
    """Only non-writing, completed trusted main preflight workflow artifacts."""
    require(type(run_id) is int and run_id>0 and run_id!=int(os.environ["GITHUB_RUN_ID"]),"invalid prior public checkpoint workflow")
    def source_run(number):
        run=api("actions/runs/"+str(number))
        require(run.get("path")==DIRECT_PUBLISH and run.get("head_branch")=="main"
            and run.get("event")=="workflow_dispatch" and run.get("status")=="completed" and run.get("conclusion")=="failure"
            and run.get("repository",{}).get("full_name")==REPO and run.get("head_repository",{}).get("full_name")==REPO
            and COMMIT.fullmatch(run.get("head_sha","")) and type(run.get("run_attempt")) is int
            and api("compare/"+run["head_sha"]+"..."+head).get("status") in ("identical","ahead"),
            "prior public checkpoint not failed trusted main workflow")
        require(raw(AUTH_PATH,run["head_sha"])==raw(AUTH_PATH,identity["authorization_sha"])
            and raw(CAPSULE_PATH,run["head_sha"])==raw(CAPSULE_PATH,identity["authorization_sha"]),
            "prior public checkpoint original authorization changed")
        jobs=api("actions/runs/"+str(number)+"/attempts/"+str(run["run_attempt"])+"/jobs?per_page=100")
        require(jobs.get("total_count",101)<=100 and len(jobs.get("jobs",[]))==jobs.get("total_count"),
                "prior public checkpoint jobs enumeration incomplete")
        pre=[j for j in jobs["jobs"] if j.get("name")=="verify-release"]
        downstream=[j for j in jobs["jobs"] if j.get("name") in ("create-public-revision","production","final-readback")]
        require(len(pre)==1 and pre[0].get("conclusion")=="failure"
            and {j.get("name") for j in downstream}=={"create-public-revision","production","final-readback"}
            and all(j.get("conclusion")=="skipped" for j in downstream)
            and not any(j.get("name") in ("recover-production","capture-config","prove-orphan") and j.get("conclusion")!="skipped" for j in jobs["jobs"]),
            "prior checkpoint workflow could have crossed write boundary")
        steps={step.get("name"):step.get("conclusion") for step in pre[0].get("steps",[])}
        require(steps.get("Verify exact authorized append without write credentials")=="failure"
            and steps.get("Retain public endpoint checkpoint even on partial failure")=="success",
            "prior public checkpoint not retained by failing read-only step")
        return run
    cache={}
    def checkpoint_for(number):
        if number not in cache:
            run=source_run(number);attempt=run["run_attempt"]
            data=trusted_artifact(number,"cannainsider-public-preflight-checkpoint-"+str(attempt),
                                  "public-preflight-checkpoint.json",64*1024*1024)
            record=json.loads(data)
            require(record.get("run_id")==number and record.get("attempt")==attempt and record.get("head")==run["head_sha"],
                    "prior public checkpoint producer identity")
            cache[number]=(record,validate_checkpoint(record,identity))
        return cache[number]
    record,rows=checkpoint_for(run_id)
    # Verify each inherited byte record against its original authenticated
    # producer artifact, rather than trusting a transitive copy by itself.
    for key,row in rows.items():
        producer,source=checkpoint_for(row["source_run"])
        require(producer["head"]==row["source_head"] and producer["attempt"]==row["source_attempt"]
            and source.get(key)==row,"checkpoint inherited endpoint differs from original artifact")
    return rows


def capture_public_preflight(proof,resume_run=None):
    identity=checkpoint_identity(proof)
    run_id=int(os.environ["GITHUB_RUN_ID"]);attempt=int(os.environ["GITHUB_RUN_ATTEMPT"]);head=os.environ["GITHUB_SHA"]
    rows=trusted_preflight_checkpoint(resume_run,identity,head) if resume_run else {}
    record={**identity,"schema":1,"status":"partial","run_id":run_id,"attempt":attempt,"head":head,"routes":[],"failures":[]}
    checkpoint=Path(os.environ["RUNNER_TEMP"])/"public-preflight-checkpoint.json"
    require(not checkpoint.exists(),"public checkpoint already exists for this run")
    def save():
        record["routes"]=[rows[k] for k in sorted(rows)]
        tmp=checkpoint.with_suffix(".tmp")
        with tmp.open("w",encoding="utf-8") as f:json.dump(record,f,separators=(",",":"))
        os.replace(tmp,checkpoint)
    def failed(host,path,error):
        record["failures"].append({"host":host,"path":path,"http_status":error.code})
        error.close();save()
    def read_route(host,path):
        raw,version=read_host_raw(host,path)
        row={"host":host,"path":path,"version":version,"body_sha256":digest(raw),
            "body_base64":base64.b64encode(raw).decode(),"size":len(raw),"source_run":run_id,
            "source_attempt":attempt,"source_head":head}
        checkpoint_route_identity(row,identity)
        return row
    def guard_both():
        for host in HOSTS:
            read_route(host,"/api/release")
    def transient(error):
        return isinstance(error,urllib.error.HTTPError) and error.code in (502,503,504)
    # Persist inherited exact evidence before attempting any fresh release read.
    save()
    try:
        anchored=True
        for host in HOSTS:
            try:rows[(host,"/api/release")]=read_route(host,"/api/release");save()
            except urllib.error.HTTPError as error:
                if not transient(error):raise
                anchored=False;failed(host,"/api/release",error)
        if anchored:
            for host in HOSTS:
                for path in PUBLIC_PREFLIGHT_PATHS[1:]:
                    if (host,path) in rows:continue
                    try:
                        guard_both()
                        row=read_route(host,path)
                        guard_both()
                        rows[(host,path)]=row;save()
                    except urllib.error.HTTPError as error:
                        if not transient(error):raise
                        failed(host,path,error)
        if not anchored or set(rows)!={(h,p) for h in HOSTS for p in PUBLIC_PREFLIGHT_PATHS}:
            print("Public preflight partial: "+str(len(rows))+"/6 exact routes retained",flush=True)
            return None
        try:guard_both()
        except urllib.error.HTTPError as error:
            if not transient(error):raise
            failed("both-hosts","/api/release",error);return None
        # The six real provider responses must agree as in the original full
        # preflight. There is no D1-generated or synthetic public fallback.
        values={key:checkpoint_route_identity(row,identity) for key,row in rows.items()}
        for path in PUBLIC_PREFLIGHT_PATHS:
            require(values[HOSTS[0],path]==values[HOSTS[1],path],"public checkpoint apex/www disagree: "+path)
        complete={"status":"full_public_preflight_verified","run_id":run_id,"attempt":attempt,"head":head,**identity,
            "canonical":values[HOSTS[0],"/data/documents-2026.json"],"unified":values[HOSTS[0],"/api/registry"]}
        verify_public_preflight_identity(complete)
        path=Path(os.environ["RUNNER_TEMP"])/"public-preflight.json"
        with path.open("x",encoding="utf-8") as f:json.dump(complete,f,separators=(",",":"))
        record["status"]="complete";save()
        return complete
    except Exception:
        # Integrity/version/auth failures are not transient; invalidate the
        # checkpoint so no subsequent run can use it as a recovery source.
        record["status"]="invalid";save();raise


def materialize_public_preflight():
    raw=trusted_artifact(int(os.environ["GITHUB_RUN_ID"]),
        "cannainsider-public-preflight-"+os.environ["GITHUB_RUN_ATTEMPT"],"public-preflight.json",16*1024*1024)
    record=verify_public_preflight_identity(json.loads(raw))
    verify_public_preflight_anchor(record)
    path=Path(os.environ["RUNNER_TEMP"])/"public-preflight.json"
    with path.open("xb") as f:f.write(raw)


@timed("http.live_registry")
def live_registry():
    if os.environ.get("CANNAINSIDER_PUBLIC_PREFLIGHT")=="true":
        raw=(Path(os.environ["RUNNER_TEMP"])/"public-preflight.json").read_bytes()
        require(digest(raw)==os.environ.get("CANNAINSIDER_PUBLIC_PREFLIGHT_SHA256"),"durable full public preflight bytes changed")
        record=verify_public_preflight_identity(json.loads(raw))
        return verify_public_preflight_anchor(record)
    snapshots=[]
    paths=("/api/release","/data/documents-2026.json","/api/registry")
    pairs=[(host,path) for host in HOSTS for path in paths]
    # The current pre-fix Worker reads every historical mirror PDF per registry
    # request. During exact orphan adoption only, avoid parallel amplification.
    # All six response and cross-host integrity gates remain mandatory.
    reads=[read_host(*pair) for pair in pairs] if os.environ.get("CANNAINSIDER_ORPHAN_PUBLIC_READ")=="true" else parallel_reads(lambda pair:read_host(*pair),pairs)
    for i,host in enumerate(HOSTS):
        (version,v),(canonical,cv),(unified,uv)=reads[i*3:i*3+3]
        require(version.get("version") and v==cv==uv==version["version"],"runtime version changed")
        c,u=by_id(canonical),by_id(unified)
        missing=sorted(set(c)-set(u))
        extra=sorted(set(u)-set(c))
        declared=unified["counts"]["total"]
        require(
            not missing and not extra and declared==len(u),
            "live registry identity mismatch: "
            f"host={host}; version={version['version']}; "
            f"canonical={len(c)}; unified={len(u)}; "
            f"declared={declared}; "
            f"missing={missing}; extra={extra}"
        )
        snapshots.append((version["version"],canonical,unified))
    require(snapshots[0]==snapshots[1],"apex/www disagree")
    return snapshots[0]
def valid_date(x):
    try:return isinstance(x,str) and datetime.date.fromisoformat(x).isoformat()==x
    except ValueError:return False
def descriptor(d,commit,source,run_id):
    p=d.get("public") or {};rel=p.get("pdf","");h=p.get("sha256","");size=p.get("source_public_size_bytes")
    attachment=(d.get("document_type")=="state_record_attachment" and
                d.get("submission_side")=="incoming_from_state_or_public_institution" and valid_date(d.get("timeline_date")) and
                isinstance(d.get("timeline_date_basis"),str) and d["timeline_date_basis"].strip())
    require(ID.fullmatch(d["id"]) and isinstance(rel,str) and PATH.fullmatch(rel) and
            isinstance(h,str) and SHA.fullmatch(h) and type(size) is int and 0<size<=64*1024*1024 and
            p.get("verification_status")=="published" and isinstance(p.get("approval_receipt"),str) and p["approval_receipt"].strip() and
            isinstance(d.get("user_title"),str) and d["user_title"].strip() and isinstance(d.get("title_en"),str) and d["title_en"].strip() and
            (valid_date(d.get("issue_date")) or (d.get("issue_date") is None and attachment)) and
            not d.get("release_excluded") and not p.get("repair_history"),"new document lacks exact public approval/identity: "+d["id"])
    return {"object_key":"legacy-public-mirror/"+h+".pdf","size":size,"source_gh_pages_commit":commit,
            "source_main_commit":source,"publication_workflow_run":run_id,"canonical":d}
def canon_equal(d,c):
    return d=={k:v for k,v in c.items() if k!="publication_origin"}
def plan(previous,target,manifest,frozen,canonical,unified,commit,source,run_id):
    # Retain exactly authenticated typed restorations through future appends;
    # reject malformed fields before any R2 or release mutation.
    if "archive_restoration_v1" in manifest:
        restoration_spec=importlib.util.spec_from_file_location("restoration_contract",HERE/"restoration_contract.py")
        restoration_contract=importlib.util.module_from_spec(restoration_spec);restoration_spec.loader.exec_module(restoration_contract)
        restoration_contract.validate_manifest(manifest)
        restoration_contract.verify_live_registry(canonical,unified)
    if "pr367_public_copy_correction_v1" in manifest:
        alias_spec=importlib.util.spec_from_file_location("public_copy_contract",HERE/"public_copy_contract.py")
        alias=importlib.util.module_from_spec(alias_spec);alias_spec.loader.exec_module(alias)
        alias.validate_manifest(manifest)
        alias.verify_registry(canonical)
        alias.verify_registry(target)
    old,new,c,u=map(by_id,(previous,target,canonical,unified))
    require(set(c)==set(u),"live registry mismatch")
    prior=manifest["documents"]
    retained={m["canonical"]["id"]:m for m in prior}
    require(len(retained)==len(prior),"duplicate retained manifest")
    paths={m["canonical"]["public"]["pdf"] for m in prior}
    keys={m["object_key"] for m in prior}
    require(len(paths)==len(keys)==len(prior),"duplicate retained path or key")
    livepaths={r["pdf"]:r["id"] for r in u.values() if r.get("pdf")}
    archivepaths=set(frozen["archive_pdf_paths"])
    # Previous receipt is the delta boundary, not a new whole-archive audit.
    # Preserve all previously accepted IDs. Historical differing SHA/metadata
    # not changed since that receipt belong to the separate repair lane.
    require(set(old)<=set(new) and set(old)<=set(c),"previously accepted ID removed")
    for id,m in retained.items():
        d=m["canonical"];p=d["public"];r=u.get(id)
        require(id in new and (r is None or (r.get("pdf")=="/"+p["pdf"] and r.get("sha256")==p["sha256"] and canon_equal(d,c[id]))),
                "existing mirror lost or changed: "+id)
    pending=[];deferred=[];added=[];already=[]
    for id,d in new.items():
        p=d.get("public") or {};o=old.get(id)
        if o is not None:
            if o!=d:deferred.append({"id":id,"reason":"existing_id_change_separate_lane"})
            continue
        if id in c:
            if canon_equal(d,c[id]) and u[id].get("pdf")==("/"+p["pdf"] if p.get("pdf") else None) and u[id].get("sha256")==p.get("sha256"):already.append(id)
            else:deferred.append({"id":id,"reason":"existing_live_identity_requires_review"})
            continue
        if id in retained:
            require(canon_equal(d,retained[id]["canonical"]),"staged descriptor differs from source")
            pending.append(retained[id]);continue
        if not p.get("pdf"):
            deferred.append({"id":id,"reason":"no_public_pdf"});continue
        try:m=descriptor(d,commit,source,run_id)
        except (ValueError,TypeError):
            deferred.append({"id":id,"reason":"new_document_requires_exact_public_identity"});continue
        rel=p["pdf"]
        require(rel not in paths and m["object_key"] not in keys and "/"+rel not in livepaths and
                "/"+rel not in archivepaths and "/web/"+rel not in archivepaths,"new public path or key collision")
        paths.add(rel);keys.add(m["object_key"]);added.append(m)
    require(len(added)+len(pending)<=MAX_BATCH,"batch limit; split release intentionally")
    return {**manifest,"documents":[*prior,*added]},added,pending,deferred,already
class R2NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

@timed("r2.read")
def r2_read(object_key, expected=None, *, expected_identity=None):
    """Only an explicit provider object-not-found code permits a new upload."""
    account=os.environ.get("CLOUDFLARE_ACCOUNT_ID","")
    token=os.environ.get("CLOUDFLARE_API_TOKEN","")
    require(re.fullmatch(r"[0-9a-f]{32}",account) and token,"missing R2 provider credentials")
    require(re.fullmatch(r"legacy-public-mirror/[0-9a-f]{64}\.pdf",object_key),"invalid R2 object key")
    if expected_identity is not None:
        checksum,size=expected_identity
        require(expected is None and object_key=="legacy-public-mirror/"+checksum+".pdf"
                and type(size) is int and 0<size<=8*1024*1024,"invalid exact R2 object probe identity")
    url="https://api.cloudflare.com/client/v4/accounts/"+account+"/r2/buckets/"+BUCKET+"/objects/"+urllib.parse.quote(object_key,safe="")
    req=urllib.request.Request(url,headers={"Authorization":"Bearer "+token,"cf-r2-jurisdiction":"eu"},method="GET")
    try:
        with urllib.request.build_opener(R2NoRedirect()).open(req,timeout=60) as response:
            require(response.status==200,"unexpected R2 object response")
            if expected is not None:
                require(response.read(len(expected)+1)==expected,"R2 exact readback mismatch; do not overwrite")
            if expected_identity is not None:
                exact=response.read(size+1)
                require(len(exact)==size and digest(exact)==checksum,"R2 exact digest or size mismatch; do not overwrite")
            return False
    except urllib.error.HTTPError as exc:
        # Never log response bodies, headers or credentials.
        try:
            body=json.loads(exc.read(65536))
            codes=[str(e.get("code")) for e in body.get("errors",[]) if isinstance(e,dict)]
        except (ValueError,TypeError,AttributeError):
            codes=[]
        print("R2 object probe HTTP",exc.code,"provider codes",",".join(c for c in codes if re.fullmatch(r"[0-9]{1,10}|NoSuchKey",c)))
        require(exc.code==404 and codes in (["10007"],["NoSuchKey"]),"R2 object absence not proven by provider")
        return True

def r2_object_absent(object_key):
    return r2_read(object_key)

def verify_existing_objects(items,payloads):
    """No PUT fallback: reconstruct staged receipt from exact retained bytes."""
    require(len({m["object_key"] for m in items})==len(items),"duplicate retained R2 key")
    result=[]
    for m in items:
        d=m["canonical"]["public"];h=d["sha256"];body=payloads[h]
        require(m["object_key"]=="legacy-public-mirror/"+h+".pdf" and digest(body)==h and len(body)==m["size"],
                "invalid retained payload")
        require(not r2_read(m["object_key"],body),"orphan recovery R2 object missing; no upload")
        result.append({"id":m["canonical"]["id"],"sha256":h,"size":len(body),"action":"retained"})
    return result

@timed("r2.stage_batch")
def stage_objects(items,payloads,wrangler,output):
    # Preserve the existing serialized Publisher write authority. Parallelize
    # only distinct content-addressed keys within this authorized batch.
    env=dict(os.environ,WRANGLER_SEND_METRICS="false")
    keys=[m["object_key"] for m in items]
    require(len(keys)==len(set(keys)),"duplicate R2 staging key")
    for m in items:
        h=m["canonical"]["public"]["sha256"]
        require(m["object_key"]=="legacy-public-mirror/"+h+".pdf" and digest(payloads[h])==h,"invalid staging payload")
    def stage(m):
        started=time.monotonic()
        h=m["canonical"]["public"]["sha256"];b=payloads[h]
        action="retained"
        if r2_read(m["object_key"],b):
            path=output/(h+".pdf");path.write_bytes(b)
            r=timed("r2.wrangler_put")(subprocess.run)(["node",str(wrangler),"r2","object","put",BUCKET+"/"+m["object_key"],
                              "--file",str(path),"--content-type","application/pdf","--remote","--jurisdiction","eu"],
                              env=env,capture_output=True,text=True,encoding="utf-8",errors="replace",timeout=120)
            require(r.returncode==0,"R2 upload failed")
            require(not r2_read(m["object_key"],b),"R2 upload missing on readback")
            action="uploaded"
        print("R2 staged",m["canonical"]["id"],action,"seconds",round(time.monotonic()-started,2),flush=True)
        return {"id":m["canonical"]["id"],"sha256":h,"size":len(b),"action":action}
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        return list(pool.map(stage,items))

def archive_restoration_mode(raw_capsule):
    # Ordinary capsules retain their existing parse/authorization boundary.
    return isinstance(raw_capsule,bytes) and b'"archive_restoration_v1"' in raw_capsule and "archive_restoration_v1" in capsule_contract.parse(raw_capsule)

def archive_restoration_protected(auth):
    env=os.environ
    require(env.get("GITHUB_ACTIONS")=="true" and env.get("GITHUB_EVENT_NAME")=="workflow_dispatch"
            and env.get("GITHUB_REF")=="refs/heads/main" and env.get("GITHUB_REPOSITORY")==REPO
            and env.get("GITHUB_SHA")==auth
            and (env.get("PUBLISH_OPERATION")=="archive_restore" or env.get("RECOVERY_OPERATION") in ("resume","recover","reconcile_active")),
            "archive restoration requires explicit protected operation with exact current authorization")

def authorized_release_source(capsule,prior_target,target,document_source):
    if "archive_restoration_v1" in capsule:
        require(not capsule["documents"] and target==prior_target,"restoration changed document revision")
        return capsule["source_sha"]
    require(COMMIT.fullmatch(document_source),"invalid document source marker")
    if not capsule["documents"] and capsule.get("web_assets"):
        require(target==prior_target and capsule["web_assets"]["source_sha"]==capsule["source_sha"],
                "web-only document or audit anchor changed")
        return capsule["source_sha"]
    require(document_source==capsule["source_sha"],"document source differs from authorization")
    return document_source

def capsule_plan(capsule_bytes, authorization_bytes, previous, target, manifest,
                 frozen, canonical, unified, commit, source, run_id):
    """Reuse the existing incremental planner for an exact authorized append."""
    capsule=capsule_contract.verify_capsule(capsule_bytes,authorization_bytes)
    require(capsule["source_sha"]==source,"capsule source differs")
    mode=capsule_contract.verify_append(capsule,previous,target)
    if mode=="nothing_new":
        # A previous receipt is not a substitute for checking current live IDs.
        c,u=map(by_id,(canonical,unified))
        for d in capsule["documents"]:
            key=d["id"]
            require(key in c and key in u and
                    capsule_contract.public_identity(c[key])==d and
                    u[key].get("sha256")==d["sha256"] and
                    u[key].get("pdf")=="/"+d["pdf"],"no-op document not live")
        return manifest,[],[],[],[d["id"] for d in capsule["documents"]]
    result=plan(previous,target,manifest,frozen,canonical,unified,commit,source,run_id)
    _,added,pending,deferred,already=result
    expected={d["id"] for d in capsule["documents"]}
    require(not deferred and set(already)|{m["canonical"]["id"] for m in added+pending}==expected,
            "incremental planner differs from authorized capsule")
    return result

def release_tree(commit):
    require(COMMIT.fullmatch(commit),"invalid exact release revision")
    result=api("git/trees/"+commit+"?recursive=1")
    require(result.get("truncated") is False,"public tree truncated")
    return {e["path"]:e for e in result["tree"] if e["type"]!="tree"}

def direct_ref(auth):
    require(COMMIT.fullmatch(auth),"invalid exact authorization")
    return "refs/tags/cannainsider-release/"+auth

def direct_revision(auth):
    ref=direct_ref(auth)
    rows=api("git/matching-refs/"+ref.removeprefix("refs/"))
    exact=[r for r in rows if r.get("ref")==ref]
    require(len(exact)<=1,"duplicate release ref")
    if not exact:return None
    obj=exact[0]["object"]
    require(obj.get("type")=="commit" and COMMIT.fullmatch(obj.get("sha","")),"invalid immutable release reference")
    return obj["sha"]

def direct_guard(auth,target,*,recovery_head=None):
    recovery_head=recovery_head or dispatch_recovery_head(auth)
    require(branch("main")==(recovery_head or auth) and direct_revision(auth)==target,
            "authorized main or immutable public release moved")

def git_object_sha(data):
    return hashlib.sha1(b"blob "+str(len(data)).encode()+b"\x00"+data).hexdigest()

def fresh_phase_receipt_and_live(run_id,authorization_reads,phase):
    """Two independent read-only inputs after exact normal authorization.
    Both futures must complete successfully before any caller sees either
    result. No memo, no cross-phase snapshot, no write, no fallback on failure.
    Existing resolve_direct_anchor and all pre-write fresh guards remain.
    """
    require(type(authorization_reads) is _AuthorizationReads
            and authorization_reads.identity[0]==phase and authorization_reads.calls==1
            and type(run_id) is int and run_id>0,
            "parallel receipt/live inputs require exact current-phase authorization")
    receipt_evidence,live=parallel_reads(lambda fn:fn(),(
        lambda:receipt_for(run_id,evidence=True),live_registry),workers=2)
    require(type(receipt_evidence) is _ReceiptEvidence and receipt_evidence.run_id==run_id,
            "parallel phase receipt evidence differs")
    return receipt_evidence,live

def date_ledger_for_capsule(raw_capsule):
    cap=capsule_contract.parse(raw_capsule)
    if "date_corrections" not in cap:return None
    require(COMMIT.fullmatch(cap.get("source_sha") or ""),"invalid date source ref")
    return capsule_contract.date_ledger_from_inventory(raw(capsule_contract.DATE_SOURCE_PATH,cap["source_sha"]),cap)

class _AuthorizationReads:
    """One CLI phase only: memoize immutable exact-commit GET responses.
    Never stores a main ref, receipt, live registry, provider or policy result.
    Every direct_authorization call still verifies the fresh protected ref and
    reruns all authorization checks against its exact immutable Git inputs.
    """
    def __init__(self,phase,auth,capsule):
        require(phase in ("sync-plan","sync-stage","activate-plan","activate-prepare","activate-commit")
                and COMMIT.fullmatch(auth),"invalid phase authorization read identity")
        self.identity=(phase,auth,digest(capsule))
        self.values={}
        self.calls=0

    def begin(self,phase,auth,capsule):
        require(self.identity==(phase,auth,digest(capsule)) and self.calls<2,
                "authorization immutable reads cannot cross phase or capsule")
        self.calls+=1

    def read(self,key,fetch):
        require((len(key)==3 and key[0]=="raw" and key[1] in (AUTH_PATH,CAPSULE_PATH) and COMMIT.fullmatch(key[2]))
                or (len(key)==2 and key[0]=="api" and re.fullmatch(r"(?:git/commits/[0-9a-f]{40}|compare/[0-9a-f]{40}\.\.\.[0-9a-f]{40})",key[1])),
                "nonimmutable authorization read cannot be memoized")
        if key not in self.values:
            require(len(self.values)<8,"unexpected authorization immutable read count")
            self.values[key]=fetch()
        return self.values[key]

def _normal_document_authorization_reads(phase,auth,raw_capsule):
    typed=capsule_contract.parse(raw_capsule)
    if typed.get("documents") and not any(k in typed for k in ("recipient_corrections","date_corrections","archive_restoration_v1","web_assets")):
        return _AuthorizationReads(phase,auth,raw_capsule)
    return None

@timed("github.authorization")
def direct_authorization(auth,raw_capsule,*,recovery_head=None,recipient_git_plan=False,recipient_git_recovery=False,archive_restoration_plan=False,immutable_reads=None,phase=None):
    require(COMMIT.fullmatch(auth) and branch("main")== (recovery_head or auth),"authorization is not current protected main")
    if immutable_reads is not None:
        require(type(immutable_reads) is _AuthorizationReads and not any((recovery_head,recipient_git_plan,recipient_git_recovery,archive_restoration_plan)),
                "immutable authorization reads require normal same-head documents")
        immutable_reads.begin(phase,auth,raw_capsule)
    def exact_raw(path,commit):
        require(COMMIT.fullmatch(commit),"nonimmutable authorization content ref")
        return raw(path,commit) if immutable_reads is None else immutable_reads.read(("raw",path,commit),lambda:raw(path,commit))
    def exact_api(path):
        return api(path) if immutable_reads is None else immutable_reads.read(("api",path),lambda:api(path))
    if recovery_head:
        require(COMMIT.fullmatch(recovery_head) and api("compare/"+auth+"..."+recovery_head)["status"] in ("identical","ahead"),"original authorization not retained on protected main")
    auth_bytes=exact_raw(AUTH_PATH,auth)
    require(exact_raw(CAPSULE_PATH,auth)==raw_capsule,"capsule differs from exact main authorization")
    typed=capsule_contract.parse(raw_capsule)
    require(immutable_reads is None or (typed.get("documents") and not any(k in typed for k in ("recipient_corrections","date_corrections","archive_restoration_v1","web_assets"))),"non-document authorization cannot reuse immutable reads")
    date_mode="date_corrections" in typed
    require(not date_mode or recipient_git_plan or recipient_git_recovery,
            "date metadata may only use the protected manual metadata lane")
    cap=capsule_contract.verify_capsule(raw_capsule,auth_bytes,date_ledger_raw=date_ledger_for_capsule(raw_capsule))
    recipient_mode="recipient_corrections" in cap or date_mode

    restoration_mode="archive_restoration_v1" in cap
    require(restoration_mode==archive_restoration_plan,
            "archive restoration requires the exclusive typed plan; generic Publisher must not write")
    if restoration_mode:
        require(not recipient_git_plan and not recipient_git_recovery and recovery_head is None and not cap["documents"],
                "restoration plan requires current-head independent authorization")
        source=cap["source_sha"]
        auth_commit=exact_api("git/commits/"+auth)
        require([p["sha"] for p in auth_commit["parents"]]==[source],
                "restoration authorization must directly descend from exact reviewed main")
        change=exact_api("compare/"+source+"..."+auth)
        require(change.get("status")=="ahead" and change.get("total_commits")==1 and
                {f["filename"] for f in change["files"]}=={AUTH_PATH,CAPSULE_PATH} and
                all(f["status"] in ("added","modified") for f in change["files"]),
                "restoration authorization changed unrelated source paths")
        return cap,auth_bytes
    require(not recipient_mode or recipient_git_plan or recipient_git_recovery,
            "recipient metadata transaction not wired; no writes permitted")
    require(not recipient_git_plan or (recipient_mode and recovery_head is None),
            "not a current-head recipient correction Git plan")
    require(not recipient_git_recovery or (recipient_mode and not recipient_git_plan and recovery_head is not None),
            "not an exact read-only recipient correction recovery")
    source=cap["source_sha"]
    auth_commit=exact_api("git/commits/"+auth)
    parents=[p["sha"] for p in auth_commit["parents"]]
    require(len(parents)==1,"authorization must have one protected-main parent")
    web_only=(not cap["documents"] and cap.get("web_assets") is not None)
    authorization_base=parents[0] if web_only else source
    if not web_only:
        require(parents==[source],"authorization must be the immediate source commit child")
    change=exact_api("compare/"+authorization_base+"..."+auth)
    require(change.get("status")=="ahead" and change.get("total_commits")==1 and
            {f["filename"] for f in change["files"]}=={AUTH_PATH,CAPSULE_PATH} and
            all(f["status"] in ("added","modified") for f in change["files"]),
            "authorization commit changes unrelated paths")
    if web_only:
        require(cap["web_assets"]["source_sha"]==source,"web-only source differs from trusted web anchor")
    else:
        src=exact_api("git/commits/"+source)
        require(len(src["parents"])==1,"source handoff must be one isolated commit")
        changes=exact_api("compare/"+src["parents"][0]["sha"]+"..."+source)
        if date_mode:
            require(changes.get("status")=="ahead" and changes.get("total_commits")==1
                    and len(changes["files"])==1 and changes["files"][0]["filename"]==capsule_contract.DATE_SOURCE_PATH
                    and changes["files"][0]["status"] in ("added","modified"),
                    "date source commit changes anything but its exact correction inventory")
        elif recipient_mode:
            require(changes.get("status")=="ahead" and changes.get("total_commits")==1
                    and len(changes["files"])==1 and changes["files"][0]["filename"]==RECIPIENT_SOURCE_PATH
                    and changes["files"][0]["status"] in ("added","modified"),
                    "recipient source commit changes anything but its exact correction inventory")
            source_inventory=capsule_contract.parse(raw(RECIPIENT_SOURCE_PATH,source))
            require(set(source_inventory)=={"schema_version","recipient_corrections"}
                    and type(source_inventory["schema_version"]) is int and source_inventory["schema_version"]==1
                    and source_inventory["recipient_corrections"]==cap["recipient_corrections"],
                    "recipient Git source rows differ from exact protected capsule")
        else:
            require(changes.get("status")=="ahead" and changes.get("total_commits")==1 and
                    0<len(changes["files"])<=101 and
                    all(f["filename"].startswith(SOURCE_PREFIX) and f["status"] in ("added","modified","removed")
                        for f in changes["files"]),"source handoff changes unrelated paths")
    return cap,auth_bytes

def dispatch_recovery_head(auth):
    """Allow an exact older authorization only for an explicit manual dispatch.

    Push publication remains bound to its head authorization commit. Manual
    publication may reuse an immutable owner authorization already contained
    in protected main ancestry, but never a sibling or rewritten commit.
    """
    if (os.environ.get("GITHUB_EVENT_NAME")=="workflow_dispatch" and
            os.environ.get("GITHUB_ACTIONS")=="true" and
            os.environ.get("CANNAINSIDER_MANUAL_AUTH")=="true" and
            re.fullmatch(r"[1-9][0-9]*",os.environ.get("GITHUB_RUN_ID", ""))):
        head=branch("main")
        if auth==head:return None
        require(api("compare/"+auth+"..."+head).get("status") in ("identical","ahead"),
                "manual authorization is not an ancestor of protected main")
        return head
    return None

def recovery_approval_matches(original,current,old_registry,new_registry):
    """A later approval may renew receipts, never change the batch or its metadata."""
    require({k:v for k,v in original.items() if k!="source_sha"}==
            {k:v for k,v in current.items() if k!="source_sha"},
            "current approval changed the original batch or anchor")
    def normalized(registry):
        rows=by_id(registry)
        require(set(rows)=={d["id"] for d in original["documents"]},"recovery approval registry coverage")
        for d in original["documents"]:
            row=rows[d["id"]];p=row["public"]
            require(capsule_contract.public_identity(row)==d and
                    p.get("verification_status")=="published" and
                    isinstance(p.get("approval_receipt"),str) and p["approval_receipt"].strip(),
                    "recovery approval missing or changed")
        return {key:{**row,"public":{k:v for k,v in row["public"].items() if k!="approval_receipt"}} for key,row in rows.items()}
    require(normalized(old_registry)==normalized(new_registry),"current approval changed original metadata")

def verify_recovery_approval(auth,raw_capsule,head):
    original,_=direct_authorization(auth,raw_capsule,recovery_head=head)
    # Locate the current authorization's exact isolated commit, not a mutable
    # caller-selected revision. Both capsule and authorization must still match.
    commits=api("commits?sha="+head+"&path="+AUTH_PATH+"&per_page=1")
    require(isinstance(commits,list) and len(commits)==1,"current authorization commit unavailable")
    current_auth=commits[0]["sha"]
    current_bytes=raw(CAPSULE_PATH,head)
    current,current_approval=direct_authorization(current_auth,current_bytes,recovery_head=head)
    require(current_approval==raw(AUTH_PATH,head),"current authorization changed")
    recovery_approval_matches(original,current,
        json_raw(SOURCE_PREFIX+"data/documents-2026.json",original["source_sha"]),
        json_raw(SOURCE_PREFIX+"data/documents-2026.json",current["source_sha"]))
    return original

def direct_plan(cap,previous,source_registry,canonical,unified):
    """Build only the authorized append; unrelated source rows never enter it."""
    old,source,c,u=map(by_id,(previous,source_registry,canonical,unified))
    ids={d["id"] for d in cap["documents"]}
    require(ids==set(source),"source registry is not the exact authorized batch")
    require(all(capsule_contract.public_identity(source[d["id"]])==d for d in cap["documents"]),
            "source public identity differs from authorized capsule")
    require(set(c)==set(u),"live registry identity mismatch")
    existing=ids&set(old)
    if existing:
        require(existing==ids and all(old[k]==source[k] for k in ids),"mixed or changed existing release")
        require(all(k in c and canon_equal(old[k],c[k]) and
                    u[k].get("sha256")==old[k]["public"]["sha256"] and
                    u[k].get("pdf")=="/"+old[k]["public"]["pdf"] for k in ids),"no-op documents not exact in production")
        require(capsule_contract.verify_append(cap,previous,previous)=="nothing_new","invalid no-op")
        return "nothing_new",previous
    require(not ids&set(c),"authorized ID already live but not in prior receipt")
    target={**previous,"documents":[*previous["documents"],*[source[d["id"]] for d in cap["documents"]]]}
    if isinstance(target.get("counts"),dict) and "total" in target["counts"]:
        target["counts"]={**target["counts"],"total":len(target["documents"])}
    require(capsule_contract.verify_append(cap,previous,target)=="append","not an exact append")
    return "prepared",target

def direct_archive_restoration_plan(auth,raw_capsule,receipt_run,prior_manifest_ref):
    """Authenticated read-only restoration plan. No Git revision, R2 write or activation."""
    archive_restoration_protected(auth)
    require(os.environ.get("PUBLISH_OPERATION")=="archive_restore","archive restoration plan requires explicit publish operation")
    cap,_=direct_authorization(auth,raw_capsule,archive_restoration_plan=True)
    require(type(receipt_run) is int and receipt_run>0,"exact predecessor receipt required")
    prior_receipt=receipt_for(receipt_run)
    version,c,u=live_registry()
    capsule_contract.cold_start_anchor(cap,version,version,prior_receipt)
    prior=prior_receipt["target_sha"]
    require(prior==cap["prior_release_sha"],"restoration prior release mismatch")
    prior_bytes=prior_manifest_bytes(receipt_run,prior_receipt,prior_manifest_ref)
    spec=importlib.util.spec_from_file_location("restoration_contract",HERE/"restoration_contract.py")
    restoration=importlib.util.module_from_spec(spec);spec.loader.exec_module(restoration)
    restoration.verify_live_registry(c,u)
    future=restoration.target_manifest(json.loads(prior_bytes,object_pairs_hook=capsule_contract.unique))
    restoration.verify_transition(json.loads(prior_bytes,object_pairs_hook=capsule_contract.unique),future)
    historical=release_tree(restoration.SOURCE)
    def exact_blob(path,ref,expected):
        require(ref==restoration.SOURCE and historical[path]["sha"]==expected,"restoration historical tree identity")
        return git_blob(path,historical)
    payloads=restoration.exact_payloads(exact_blob)
    # No public mutation is possible through this planner.
    require(branch("main")==auth and live_registry()==(version,c,u),"restoration source/live anchor changed during exact read-only plan")
    candidate=(json.dumps(future,ensure_ascii=False,indent=2)+"\n").encode()
    return {"status":"archive_restoration_plan_verified","authorization_sha":auth,"capsule_sha256":digest(raw_capsule),
            "prior_receipt_run":receipt_run,"target_sha":prior,"runtime_version":version,
            "prior_manifest_sha256":digest(prior_bytes),"manifest_sha256":digest(candidate),
            "restorations":[{"id":r["id"],"sha256":r["sha256"],"size":len(payloads[r["sha256"]])} for r in restoration.ROWS],
            "document_count":len(c["documents"]),"deployment_authorized":False},candidate,payloads


@timed("github.direct_inputs")
def direct_inputs(auth,raw_capsule,receipt_run=None,*,recovery_snapshot=None,recovery_head=None,validated_snapshot=None,receipt_evidence=None,immutable_reads=None,phase=None):
    recovery_head=recovery_head or dispatch_recovery_head(auth)
    restoring=archive_restoration_mode(raw_capsule)
    if restoring:
        archive_restoration_protected(auth)
        cap,auth_bytes=direct_authorization(auth,raw_capsule,archive_restoration_plan=True)
    else:cap,auth_bytes=direct_authorization(auth,raw_capsule,recovery_head=recovery_head,immutable_reads=immutable_reads,phase=phase)
    if receipt_evidence is not None:
        require(receipt_run is not None,"receipt evidence requires exact run id")
        rr,receipt=receipt_run,reuse_checked_receipt(receipt_run,receipt_evidence)
    else:
        rr,receipt=(receipt_run,receipt_for(receipt_run)) if receipt_run else latest_receipt(include_direct=True, expected_target=cap["prior_release_sha"])
    require(validated_snapshot is None or recovery_snapshot is None,
            "validated live snapshot must not be used as recovery state")
    # Callers may reuse the full, freshly verified same-phase snapshot; they
    # must perform their independent fresh equality guard before any write.
    snapshot=recovery_snapshot if recovery_snapshot is not None else validated_snapshot
    version,c,u=live_registry() if snapshot is None else snapshot
    receipt=resolve_direct_anchor(receipt,version,c,u)
    require(receipt.get("runtime_version")==version,"prior receipt does not match the authorized prior version")
    prior=receipt["target_sha"]
    base=release_tree(prior)
    prev_bytes=git_blob("data/documents-2026.json",base)
    require(git_blob("web/data/documents-2026.json",base)==prev_bytes,"prior registry aliases differ")
    previous=json.loads(prev_bytes)
    if restoring or (not cap["documents"] and cap.get("web_assets") is not None):
        capsule_contract.cold_start_anchor(cap,version,version,receipt)
        return cap,rr,receipt,"web_only",previous,base,{},{}
    source=release_tree(cap["source_sha"])
    expected_source={SOURCE_PREFIX+"data/documents-2026.json",*[SOURCE_PREFIX+d["pdf"] for d in cap["documents"]]}
    require({p for p in source if p.startswith(SOURCE_PREFIX)}==expected_source,"source handoff contains unrelated objects")
    source_registry=json.loads(git_blob(SOURCE_PREFIX+"data/documents-2026.json",source))
    status,target=direct_plan(cap,previous,source_registry,c,u)
    if status=="nothing_new" and cap.get("web_assets"):
        status="web_only"
    if status=="nothing_new":
        return cap,rr,receipt,status,target,base,{},{}
    capsule_contract.cold_start_anchor(cap,version,version,receipt)
    entries={};new_blobs={}
    for d in cap["documents"]:
        rel=d["pdf"]
        require(rel not in base and "web/"+rel not in base,"public revision path collision")
        pdf=git_blob(SOURCE_PREFIX+rel,source)
        capsule_contract.verify_pdf(d,pdf,pdf)
        blob=source[SOURCE_PREFIX+rel]["sha"]
        require(blob==git_object_sha(pdf),"public derivative blob mismatch")
        descriptor(by_id(target)[d["id"]],prior,cap["source_sha"],1)
        entries[rel]=entries["web/"+rel]=blob
    registry=(json.dumps(target,ensure_ascii=False,indent=2)+"\n").encode()
    marker=(cap["source_sha"]+"\n").encode()
    for raw_bytes,paths in ((registry,("data/documents-2026.json","web/data/documents-2026.json")),
                            (marker,(".source-commit","web/.source-commit"))):
        blob=git_object_sha(raw_bytes);new_blobs[blob]=raw_bytes
        for path in paths:entries[path]=blob
    return cap,rr,receipt,status,target,base,entries,new_blobs

def verify_revision_tree(base,actual,entries):
    expected={k:(e["mode"],e["type"],e["sha"]) for k,e in base.items()}
    for path,blob in entries.items():expected[path]=("100644","blob",blob)
    observed={k:(e["mode"],e["type"],e["sha"]) for k,e in actual.items()}
    require(expected==observed,"public revision changed unexpected tree paths or modes")

@timed("github.revision_verify")
def verify_direct_revision(auth,target,prior,base,entries,*,recovery_head=None):
    if recovery_head:direct_guard(auth,target,recovery_head=recovery_head)
    else:direct_guard(auth,target)
    commit=api("git/commits/"+target)
    require([p["sha"] for p in commit["parents"]]==[prior] and
            commit["message"]=="CannaInsider exact public capsule "+auth,"unexpected release parent or identity")
    verify_revision_tree(base,release_tree(target),entries)
    if recovery_head:direct_guard(auth,target,recovery_head=recovery_head)
    else:direct_guard(auth,target)

def write_api(path,payload):
    # This function is called only by the protected main workflow's public
    # revision job. Its token has GitHub contents:write, never Cloudflare access.
    data=subprocess.check_output(["gh","api","--method","POST","repos/"+REPO+"/"+path,"--input","-"],
        input=json.dumps(payload).encode(),timeout=120)
    return json.loads(data)

def make_direct_revision(auth,raw_capsule,receipt_run,create=False,*,prior_manifest_ref=None):
    restoration_plan=None
    if archive_restoration_mode(raw_capsule):
        # The protected verify-release CLI and the revision writer both run
        # this exact, read-only gate before a Git tag can be written.
        restoration_plan,_,_=direct_archive_restoration_plan(auth,raw_capsule,receipt_run,prior_manifest_ref)
    cap,rr,receipt,status,target,base,entries,new_blobs=direct_inputs(auth,raw_capsule,receipt_run)
    report={"status":status,"prior_receipt_run":rr,"prior_release_sha":receipt["target_sha"],
            "source_sha":cap["source_sha"],"capsule_sha256":digest(raw_capsule)}
    if restoration_plan:
        require(status=="web_only" and restoration_plan["target_sha"]==receipt["target_sha"]
                and restoration_plan["runtime_version"]==receipt["runtime_version"]
                and restoration_plan["prior_receipt_run"]==rr and restoration_plan["capsule_sha256"]==report["capsule_sha256"],
                "restoration read-only plan changed before revision")
        report["restoration_plan"]=restoration_plan
    if status=="nothing_new":return report
    if status=="web_only":
        target_sha=receipt["target_sha"]
        if not create:return {**report,"target_sha":target_sha}
        require(os.environ.get("GITHUB_ACTIONS")=="true" and os.environ.get("GITHUB_REF")=="refs/heads/main"
                and os.environ.get("GITHUB_REPOSITORY")==REPO and os.environ.get("GITHUB_SHA")==auth
                and os.environ.get("GITHUB_EVENT_NAME") in ("push","workflow_dispatch"),
                "only trusted main may bind web-only release")
        require(branch("main")==auth and live_registry()[0]==receipt["runtime_version"],"release anchor moved")
        existing=direct_revision(auth)
        if existing is None:
            ref=write_api("git/refs",{"ref":direct_ref(auth),"sha":target_sha})
            require(ref.get("ref")==direct_ref(auth) and ref["object"]["sha"]==target_sha,
                    "immutable web-only release ref identity")
        else:
            require(existing==target_sha,"web-only release ref moved")
        direct_guard(auth,target_sha)
        return {**report,"status":"revision_ready","release_mode":"web_only","target_sha":target_sha}
    if not create:return report
    require(os.environ.get("GITHUB_ACTIONS")=="true" and os.environ.get("GITHUB_REF")=="refs/heads/main"
            and os.environ.get("GITHUB_REPOSITORY")==REPO and os.environ.get("GITHUB_SHA")==auth
            and os.environ.get("GITHUB_EVENT_NAME") in ("push","workflow_dispatch"),
            "only trusted main may create public revision")
    prior=receipt["target_sha"]
    require(branch("main")==auth and live_registry()[0]==receipt["runtime_version"],"release anchor moved")
    return {**report,"status":"revision_ready",
            "target_sha":write_exact_public_revision(auth,prior,base,entries,new_blobs,
                lambda: require(branch("main")==auth and live_registry()[0]==receipt["runtime_version"],
                                "release anchor changed before public ref"))}


def write_exact_public_revision(auth,prior,base,entries,new_blobs,guard,verify=None,*,same_tree=False):
    """Existing immutable Git writer, shared by document and recipient revisions."""
    if verify is None:
        verify=lambda target: verify_direct_revision(auth,target,prior,base,entries)
    if same_tree:
        require(not entries and not new_blobs and os.environ.get("GITHUB_ACTIONS")=="true"
                and os.environ.get("GITHUB_EVENT_NAME")=="workflow_dispatch"
                and os.environ.get("GITHUB_REF")=="refs/heads/main"
                and os.environ.get("GITHUB_REPOSITORY")==REPO
                and os.environ.get("GITHUB_JOB")=="create-public-revision"
                and os.environ.get("GITHUB_SHA")==auth and os.environ.get("AUTH_SHA")==auth
                and ((os.environ.get("PUBLISH_OPERATION")=="a10_metadata_only"
                      and os.environ.get("RECIPIENT_DRY_RUN")=="true" and os.environ.get("RECIPIENT_APPLY")!="true")
                     or (os.environ.get("PUBLISH_OPERATION")=="html_metadata_apply"
                      and os.environ.get("RECIPIENT_APPLY")=="true" and os.environ.get("RECIPIENT_DRY_RUN")!="true"
                      and not any(os.environ.get(k) for k in ("CLOUDFLARE_API_TOKEN","CLOUDFLARE_D1_API_TOKEN","CLOUDFLARE_ACCOUNT_ID")))
                     or (os.environ.get("PUBLISH_OPERATION")=="a10_metadata_worker_apply"
                      and os.environ.get("RECIPIENT_APPLY")=="true" and os.environ.get("RECIPIENT_DRY_RUN")!="true"
                      and not any(os.environ.get(k) for k in ("CLOUDFLARE_API_TOKEN","CLOUDFLARE_D1_API_TOKEN","CLOUDFLARE_ACCOUNT_ID")))),
                "same-tree revision is restricted to protected exact typed Git-only phase")
    guard()
    existing=direct_revision(auth)
    if existing:
        verify(existing)
        guard()
        return existing
    for blob,data in new_blobs.items():
        result=write_api("git/blobs",{"encoding":"base64","content":base64.b64encode(data).decode()})
        require(result.get("sha")==blob,"new public Git blob identity")
    base_sha=api("git/commits/"+prior)["tree"]["sha"]
    tree={"sha":base_sha} if same_tree else write_api("git/trees",{"base_tree":base_sha,"tree":[
        {"path":p,"mode":"100644","type":"blob","sha":h} for p,h in sorted(entries.items())]})
    require(COMMIT.fullmatch(tree.get("sha","")),"public tree identity")
    message="CannaInsider exact public capsule "+auth
    commit=write_api("git/commits",{"message":message,"tree":tree["sha"],"parents":[prior]})
    new=commit.get("sha","")
    require(COMMIT.fullmatch(new),"public commit identity")
    commit=api("git/commits/"+new)
    require([p["sha"] for p in commit["parents"]]==[prior] and commit.get("message")==message
            and commit.get("tree",{}).get("sha")==tree["sha"],"unexpected public commit readback")
    verify_revision_tree(base,release_tree(new),entries)
    guard()
    require(direct_revision(auth) is None,"immutable public ref appeared before creation")
    ref=write_api("git/refs",{"ref":direct_ref(auth),"sha":new})
    require(ref.get("ref")==direct_ref(auth) and ref["object"]["sha"]==new,"immutable public ref identity")
    verify(new)
    guard()
    return new


def recipient_git_live_anchor(cap, receipt, read=None):
    """Protected metadata Git plan anchor; D1 provider authentication is a later gate."""
    read=read if read is not None else read_host_raw
    expected_version=cap["prior_worker_version"]; expected_revision=cap["prior_release_sha"]
    require(receipt.get("status")=="live_readback_verified"
            and receipt.get("runtime_version")==expected_version
            and receipt.get("target_sha")==expected_revision
            and SHA.fullmatch(receipt.get("runtime_module_sha256") or "")
            and [row.get("host") for row in receipt.get("hosts",[])]==list(HOSTS),
            "recipient plan prior receipt differs from exact protected predecessor")
    public_registry=None; release_snapshot=None
    for host in HOSTS:
        release,rv=read(host,"/api/release")
        reg,uv=read(host,"/api/registry")
        final,fv=read(host,"/api/release")
        require(rv==uv==fv==expected_version and release==final,
                "recipient plan public release moved or edge versions differ")
        state=json.loads(release,object_pairs_hook=capsule_contract.unique)
        snap=state.get("runtime_snapshot_sha256")
        require(state.get("scope")=="d1-authoritative" and state.get("version")==expected_version
                and state.get("runtime_revision")==expected_revision and SHA.fullmatch(snap or "")
                and (release_snapshot is None or snap==release_snapshot)
                and (public_registry is None or reg==public_registry),
                "recipient plan public hosts disagree or D1 release anchor differs")
        if "runtime_snapshot_sha256" in receipt:
            require(receipt["runtime_snapshot_sha256"]==snap,"recipient plan prior receipt snapshot differs")
        release_snapshot=snap; public_registry=reg
    public=json.loads(public_registry,object_pairs_hook=capsule_contract.unique)
    require(all(row.get("registry_count")==len(by_id(public)) for row in receipt["hosts"]),
            "recipient plan live count differs from prior receipt")
    return {"runtime_version":expected_version,"runtime_revision":expected_revision,
            "runtime_snapshot_sha256":release_snapshot,"registry_sha256":digest(public_registry)},public


def recipient_git_entries(cap, predecessor_tree, public_registry, *, prior_receipt=None):
    """Read only four pinned JSON blobs. Generate one canonical blob and exactly two aliases."""
    def aliases(paths):
        require(all(predecessor_tree.get(p,{}).get("type")=="blob"
                    and predecessor_tree[p].get("mode")=="100644" for p in paths),
                "recipient Git prior aliases must be regular tracked blobs")
        left,right=(git_blob(p,predecessor_tree) for p in paths)
        require(left==right,"recipient Git prior aliases differ")
        return json.loads(left,object_pairs_hook=capsule_contract.unique)
    p=("data/documents-2026.json","web/data/documents-2026.json")
    prior=aliases(p)
    institution_paths=("data/institutions.json","web/data/institutions.json")
    institutions=aliases(institution_paths)["institutions"]
    catalog_bytes=None
    if "recipient_corrections" in cap and capsule_contract.multi_recipient_review(cap["recipient_corrections"]):
        previous=(prior_receipt or {}).get("editorial_overlay") or {}
        proof=(previous.get("files") or {}).get("data/institutions.json") or {}
        require(proof.get("sha256")==capsule_contract.REVIEWED_MULTI_CATALOG_SHA256
                and COMMIT.fullmatch(previous.get("payload_source_sha") or "")
                and COMMIT.fullmatch(proof.get("git_blob") or ""),
                "exact reviewed catalog is not sealed in the protected predecessor receipt")
        source_tree=release_tree(previous["payload_source_sha"])
        path=".release/cannainsider-web-source/data/institutions.json"
        require(source_tree.get(path,{}).get("sha")==proof["git_blob"],"retained catalog Git blob differs")
        catalog_bytes=git_blob(path,source_tree)
        require(len(catalog_bytes)==proof.get("size") and digest(catalog_bytes)==proof["sha256"],
                "retained catalog Git bytes differ")
        institutions=json.loads(catalog_bytes,object_pairs_hook=capsule_contract.unique)["institutions"]
    ids=[r["id"] for r in institutions]
    require(all(isinstance(id,str) and id for id in ids) and len(ids)==len(set(ids)),
            "recipient Git institution dictionary has invalid identifiers")
    public=by_id(public_registry)
    require(set(public)==set(by_id(prior)),"recipient Git predecessor differs from public document inventory")
    for patch in capsule_contract.metadata_changes(cap):
        current=public.get(patch["id"],{})
        require(current.get("pdf")==patch["pdf"] and current.get("sha256")==patch["sha256"]
                and current.get("issue_date")==patch.get("prior_issue_date",patch.get("issue_date")),
                "recipient Git planned row differs from exact live PDF identity")
    target=capsule_contract.metadata_corrected_registry(cap,prior,set(ids))
    payload=(json.dumps(target,ensure_ascii=False,indent=2)+"\n").encode()
    oid=git_object_sha(payload)
    entries=dict.fromkeys(p,oid); blobs={oid:payload}
    if catalog_bytes is not None:
        catalog_oid=git_object_sha(catalog_bytes);blobs[catalog_oid]=catalog_bytes
        entries.update(dict.fromkeys(institution_paths,catalog_oid))
    return entries,blobs


def plan_recipient_git_revision(auth,capsule_bytes,receipt_run):
    """Read-only plan. Existing writer remains fenced until protected workflow wiring."""
    cap,_=direct_authorization(auth,capsule_bytes,recipient_git_plan=True)
    require(("recipient_corrections" in cap or "date_corrections" in cap) and type(receipt_run) is int and receipt_run>0,
            "exact recipient capsule and prior production receipt run required")
    receipt=receipt_for(receipt_run)
    live,public=recipient_git_live_anchor(cap,receipt)
    tree=release_tree(live["runtime_revision"])
    entries,objects=recipient_git_entries(cap,tree,public,prior_receipt=receipt)
    report={"status":"recipient_metadata_only","prior_receipt_run":receipt_run,
            "source_sha":cap["source_sha"],"capsule_sha256":digest(capsule_bytes),
            "prior_runtime_module_sha256":receipt["runtime_module_sha256"],
            "changed_metadata_records":len(capsule_contract.metadata_changes(cap)),
            "changed_documents":0,"r2_writes":0,**live}
    return report,tree,entries,objects


def make_recipient_git_revision(auth,capsule_bytes,receipt_run,*,create=False,publication_run=None):
    if not create:
        return plan_recipient_git_revision(auth,capsule_bytes,receipt_run)
    require(type(publication_run) is int and publication_run>0
            and os.environ.get("GITHUB_RUN_ID")==str(publication_run)
            and os.environ.get("GITHUB_ACTIONS")=="true" and os.environ.get("GITHUB_REF")=="refs/heads/main"
            and os.environ.get("GITHUB_REPOSITORY")==REPO and os.environ.get("GITHUB_SHA")==auth
            and os.environ.get("GITHUB_EVENT_NAME") in ("push","workflow_dispatch")
            and os.environ.get("CANNAINSIDER_RECIPIENT_GIT_WRITE")=="true",
            "recipient Git creation requires the protected main writer; otherwise no writes")
    report,base,entries,blobs=plan_recipient_git_revision(auth,capsule_bytes,receipt_run)
    prior=report["runtime_revision"]
    def guard():
        cap,_=direct_authorization(auth,capsule_bytes,recipient_git_plan=True)
        receipt=receipt_for(receipt_run)
        state,_=recipient_git_live_anchor(cap,receipt)
        require((receipt.get("runtime_module_sha256")==report["prior_runtime_module_sha256"])
                and all(report.get(k)==v for k,v in state.items()) and branch("main")==auth,
                "recipient Git authorization or serving predecessor moved")
    def verify(target):
        verify_direct_revision(auth,target,prior,base,entries)
        tree=release_tree(target)
        require(all(git_blob(path,tree)==blobs[oid] for path,oid in entries.items()),
                "recipient Git alias byte readback differs")
    target=write_exact_public_revision(auth,prior,base,entries,blobs,guard,verify)
    return {**report,"status":"revision_ready","release_mode":"recipient_metadata_only","target_sha":target}


def verify_recipient_git_recovery(auth,capsule_bytes,receipt_run,target,recovery_head,*,
                                  original_run,original_attempt,prior_public_canonical,
                                  prior_public_canonical_sha256):
    """Prove an already-created release without live-prior assumptions or provider/Git writes.

    The caller must pass the canonical bytes and digest authenticated by the
    original durable attempt. Provider D1 rows and Worker state are separate gates.
    """
    require(type(receipt_run) is int and receipt_run>0 and COMMIT.fullmatch(target or "")
            and COMMIT.fullmatch(recovery_head or "") and type(prior_public_canonical) is bytes
            and SHA.fullmatch(prior_public_canonical_sha256 or "")
            and digest(prior_public_canonical)==prior_public_canonical_sha256,
            "exact recipient recovery Git identity or prior public canonical digest differs")
    run=trusted_recovery_producer(original_run,original_attempt,auth,recovery_head)
    require(run.get("event")=="workflow_dispatch" and run.get("head_sha")==auth,
            "recipient recovery requires original exact-head manual apply producer")
    attempt=api(f"actions/runs/{original_run}/attempts/{original_attempt}")
    require(attempt.get("id")==original_run and attempt.get("run_attempt")==original_attempt
            and attempt.get("path")==DIRECT_PUBLISH and attempt.get("head_branch")=="main"
            and attempt.get("repository",{}).get("full_name")==REPO
            and attempt.get("head_repository",{}).get("full_name")==REPO
            and attempt.get("event")=="workflow_dispatch" and attempt.get("head_sha")==auth
            and attempt.get("status")=="completed",
            "recipient recovery exact workflow attempt differs")
    cap,_=direct_authorization(auth,capsule_bytes,recovery_head=recovery_head,recipient_git_recovery=True)
    prior=receipt_for(receipt_run)
    prior_revision=cap["prior_release_sha"]
    canonical=capsule_contract.by_id(json.loads(prior_public_canonical,object_pairs_hook=capsule_contract.unique))
    require(prior.get("target_sha")==prior_revision!=target
            and prior.get("status")=="live_readback_verified"
            and prior.get("runtime_version")==cap["prior_worker_version"]
            and SHA.fullmatch(prior.get("runtime_module_sha256") or "")
            and [r.get("host") for r in prior.get("hosts",[])]==list(HOSTS)
            and all(r.get("registry_count")==len(canonical) for r in prior["hosts"]),
            "recipient recovery original prior receipt or canonical count differs")
    # Normalize only the identity fields needed by the already shared Git
    # planner. Public canonical carries the same fields nested under public.
    docs=[]
    for key,row in canonical.items():
        public=row.get("public") or {}
        path=public.get("pdf")
        docs.append({"id":key,"issue_date":row.get("issue_date"),
                     "pdf":"/"+path.lstrip("/") if isinstance(path,str) else None,"sha256":public.get("sha256")})
    base=release_tree(prior_revision)
    entries,blobs=recipient_git_entries(cap,base,{"documents":docs},prior_receipt=prior)
    def guard():
        verify_direct_revision(auth,target,prior_revision,base,entries,recovery_head=recovery_head)
        tree=release_tree(target)
        require(all(git_blob(path,tree)==blobs[oid] for path,oid in entries.items()),
                "recipient recovery exact Git canonical aliases differ")
        direct_guard(auth,target,recovery_head=recovery_head)
    guard()
    return cap,prior,guard


def prior_manifest_bytes(rr,receipt,ref):
    if receipt.get("manifest_sha256"):
        raw_bytes=trusted_artifact(rr,"cannainsider-public-mirror-manifest","legacy-public-mirror.json",8*1024*1024)
        require(digest(raw_bytes)==receipt["manifest_sha256"],"prior manifest artifact differs from production receipt")
        return raw_bytes
    require((receipt.get("runtime_version")==DIRECT_BOOT_VERSION or
             (receipt.get("runtime_version")==SLALOM_VERSION and receipt.get("runtime_transition_from")==DIRECT_BOOT_VERSION
              and receipt.get("code_commit")==SLALOM_CODE)) and receipt.get("target_sha")==DIRECT_BOOT_RELEASE
            and ref==DIRECT_BOOT_MANIFEST,"legacy anchor differs from observed reviewed #447 production; explicit rebaseline required")
    b=raw(MANIFEST,ref)
    require(digest(b)==DIRECT_BOOT_MANIFEST_SHA,"legacy production manifest digest differs")
    return b

@timed("sync.total")
def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--expected-gh-pages","--expected-public-revision",dest="expected_gh_pages")
    parser.add_argument("--expected-staging")
    parser.add_argument("--publication-run",type=int)
    parser.add_argument("--output")
    parser.add_argument("--direct-capsule",action="store_true")
    parser.add_argument("--plan-revision",action="store_true")
    parser.add_argument("--create-revision",action="store_true")
    parser.add_argument("--recipient-metadata-only",action="store_true")
    parser.add_argument("--receipt-run",type=int)
    parser.add_argument("--capsule",type=Path)
    parser.add_argument("--authorization-ref")
    parser.add_argument("--prior-manifest-ref")
    parser.add_argument("--stage-r2",action="store_true")
    parser.add_argument("--verify-staged-r2",action="store_true",help="read-only orphan recovery R2 proof")
    parser.add_argument("--wrangler",type=Path)
    args=parser.parse_args()
    require(not args.verify_staged_r2 or (args.direct_capsule and not args.stage_r2 and not args.create_revision and not args.plan_revision
            and os.environ.get("GITHUB_ACTIONS")=="true" and os.environ.get("GITHUB_EVENT_NAME")=="workflow_dispatch"
            and os.environ.get("GITHUB_REF")=="refs/heads/main" and os.environ.get("GITHUB_REPOSITORY")==REPO
            and os.environ.get("CANNAINSIDER_MANUAL_AUTH")=="true"),"retained R2 verification requires trusted manual recovery")
    require(not args.recipient_metadata_only or (args.plan_revision != args.create_revision and not args.verify_staged_r2),
            "recipient metadata Git flag requires exactly one Git revision operation")
    commit=args.expected_gh_pages;staging=args.expected_staging
    if args.plan_revision or args.create_revision:
        require(args.direct_capsule and args.capsule and args.authorization_ref and not args.stage_r2 and
                not(args.plan_revision and args.create_revision),"invalid revision operation")
        capsule_bytes=args.capsule.read_bytes()
        if args.recipient_metadata_only:
            result=make_recipient_git_revision(args.authorization_ref,capsule_bytes,args.receipt_run,
                   create=args.create_revision,publication_run=args.publication_run)
            if args.plan_revision:result=result[0]
        else:
            result=make_direct_revision(args.authorization_ref,capsule_bytes,args.receipt_run,args.create_revision,prior_manifest_ref=args.prior_manifest_ref)
        print(json.dumps(result))
        return
    require(isinstance(commit,str) and COMMIT.fullmatch(commit) and args.publication_run and args.output,"missing exact sync target")
    if args.direct_capsule:
        direct_guard(args.authorization_ref,commit)
        if args.stage_r2:
            require(os.environ.get("GITHUB_ACTIONS")=="true" and os.environ.get("GITHUB_REF")=="refs/heads/main"
                    and os.environ.get("GITHUB_REPOSITORY")==REPO and os.environ.get("GITHUB_SHA")==args.authorization_ref
                    and os.environ.get("GITHUB_RUN_ID")==str(args.publication_run),"direct R2 staging requires trusted main run")
        staging=BOOT_CODE
    else:
        require(isinstance(staging,str) and COMMIT.fullmatch(staging) and branch("gh-pages")==commit and branch(STAGING)==staging,"release or staging moved")
    def guard():
        if args.direct_capsule:direct_guard(args.authorization_ref,commit)
        else:require(branch("gh-pages")==commit and branch(STAGING)==staging,"release or staging moved")
    output=Path(args.output).resolve();require(not output.exists(),"output already exists")
    require(not args.stage_r2 or (args.wrangler and args.wrangler.is_file()),"existing Wrangler executable required for R2 stage")
    # The capsule route pins the prior manifest independently of staging.
    cloud=any((args.capsule,args.authorization_ref,args.prior_manifest_ref))
    if args.direct_capsule:
        require(args.capsule and args.authorization_ref and args.receipt_run,"direct capsule and exact prior receipt required")
        capsule_bytes=args.capsule.read_bytes()
        restoring=archive_restoration_mode(capsule_bytes)
        if restoring:archive_restoration_protected(args.authorization_ref)
        authorization_head=None if restoring else dispatch_recovery_head(args.authorization_ref)
        authorization_phase="sync-stage" if args.stage_r2 else "sync-plan"
        authorization_reads=None if restoring or authorization_head or args.verify_staged_r2 else _normal_document_authorization_reads(authorization_phase,args.authorization_ref,capsule_bytes)
        capsule,authorization_bytes=direct_authorization(args.authorization_ref,capsule_bytes,
             recovery_head=authorization_head,archive_restoration_plan=restoring,
             immutable_reads=authorization_reads,phase=authorization_phase)
        rr=args.receipt_run
        if authorization_reads is not None:
            receipt_evidence,(live_version,live_c,live_u)=fresh_phase_receipt_and_live(rr,authorization_reads,authorization_phase)
            receipt=json.loads(receipt_evidence.raw)
        else:
            receipt_evidence=receipt_for(rr,evidence=True) if not args.verify_staged_r2 else None
            receipt=json.loads(receipt_evidence.raw) if receipt_evidence is not None else receipt_for(rr)
            live_version,live_c,live_u=live_registry()
        receipt=resolve_direct_anchor(receipt,live_version,live_c,live_u)
        manifest_bytes=prior_manifest_bytes(rr,receipt,args.prior_manifest_ref)
        manifest=json.loads(manifest_bytes)
        frozen=json_raw("cannainsider3/archive-registry-baseline.json",BOOT_CODE)
    elif cloud:
        require(all((args.capsule,args.authorization_ref,args.prior_manifest_ref)),
                "capsule, protected authorization and prior manifest are required together")
        require(COMMIT.fullmatch(args.authorization_ref) and COMMIT.fullmatch(args.prior_manifest_ref),
                "exact authorization and prior manifest refs required")
        head=branch("main")
        require(api("compare/"+args.authorization_ref+"..."+head)["status"] in ("identical","ahead"),
                "authorization not on protected main ancestry")
        capsule_bytes=args.capsule.read_bytes()
        authorization_bytes=raw(".release/cannainsider-capsule-authorization.json",args.authorization_ref)
        capsule=capsule_contract.verify_capsule(capsule_bytes,authorization_bytes)
        manifest=json_raw(MANIFEST,args.prior_manifest_ref)
        frozen=json_raw("cannainsider3/archive-registry-baseline.json",staging)
    else:
        manifest=json_raw(MANIFEST,staging);frozen=json_raw("cannainsider3/archive-registry-baseline.json",staging)
        require((HERE/"legacy-public-mirror.json").read_bytes()==raw(MANIFEST,staging),"local manifest differs from pinned staging")
    if not args.direct_capsule:
        rr,receipt=(args.receipt_run,receipt_for(args.receipt_run)) if args.receipt_run else latest_receipt()
    previous=json_raw("data/documents-2026.json",receipt["target_sha"])
    tree=api("git/trees/"+commit+"?recursive=1")
    require(not tree["truncated"],"public tree truncated")
    tree={e["path"]:e for e in tree["tree"] if e["type"]=="blob"}
    read=(lambda rel:git_blob(rel,tree)) if args.direct_capsule else (lambda rel:public_blob(rel,commit,tree))
    source=read(".source-commit").decode().strip()
    require(COMMIT.fullmatch(source) and read("web/.source-commit").decode().strip()==source,"source identity mismatch")
    if args.direct_capsule:
        cap,checked_rr,checked_receipt,status,expected_target,base,entries,_=direct_inputs(
            args.authorization_ref,capsule_bytes,rr,validated_snapshot=(live_version,live_c,live_u),receipt_evidence=receipt_evidence,immutable_reads=authorization_reads,phase=authorization_phase)
        require(status in ("prepared","web_only") and checked_receipt==receipt and checked_rr==rr and cap==capsule,"direct plan changed")
        if status=="prepared":
            verify_direct_revision(args.authorization_ref,commit,receipt["target_sha"],base,entries)
        else:
            require(commit==receipt["target_sha"] and not entries,"web-only document revision changed")
        audit=None
    else:audit=transport_proof(args.publication_run,commit,source)
    b=read("data/documents-2026.json")
    require(read("web/data/documents-2026.json")==b,"registry aliases differ")
    target=json.loads(b)
    if args.direct_capsule:
        require(target==expected_target,"direct target registry differs")
        if capsule["documents"]:
            require(source==capsule["source_sha"],"direct document source differs")
    version,c,u=live_registry()
    if args.direct_capsule:require(version==live_version and c==live_c and u==live_u,"live registry changed during direct preparation")
    # A web-only release retains the exact prior document tree. Its separate
    # audited web source is authenticated by the capsule and used for the
    # receipt; never pretend the historical document source marker changed.
    release_source=source
    if args.direct_capsule:
        release_source=authorized_release_source(capsule,receipt["target_sha"],commit,source)
    restoring=bool(args.direct_capsule and "archive_restoration_v1" in capsule)
    restoration_readback=[]
    restoration_registry_hashes={}
    if restoring:
        archive_restoration_protected(args.authorization_ref)
        require(not args.verify_staged_r2 and target==previous and receipt["target_sha"]==commit and receipt.get("runtime_version")==version,
                "restoration must retain exact live document revision")
        spec=importlib.util.spec_from_file_location("restoration_contract",HERE/"restoration_contract.py")
        restoration=importlib.util.module_from_spec(spec);spec.loader.exec_module(restoration)
        restoration.verify_live_registry(c,u)
        next_manifest=restoration.target_manifest(manifest)
        historical=release_tree(restoration.SOURCE)
        def exact_blob(rel,ref,expected):
            require(ref==restoration.SOURCE and historical[rel]["sha"]==expected,"restoration historical tree identity")
            return git_blob(rel,historical)
        restoration_payloads=restoration.exact_payloads(exact_blob)
        for endpoint,obj in (("/data/documents-2026.json",c),("/api/registry",u)):
            pairs=[read_host_raw(host,endpoint) for host in HOSTS]
            require(pairs[0]==pairs[1] and pairs[0][1]==version and json.loads(pairs[0][0])==obj,"restoration prior registry bytes differ")
            restoration_registry_hashes[endpoint]=digest(pairs[0][0])
        prior_release_pairs=[read_host_raw(host,"/api/release") for host in HOSTS]
        require(prior_release_pairs[0]==prior_release_pairs[1] and prior_release_pairs[0][1]==version,"restoration prior release endpoint differs")
        prior_live_release=json.loads(prior_release_pairs[0][0])
        require(prior_live_release.get("version")==version and prior_live_release.get("runtime_revision")==commit
                and SHA.fullmatch(prior_live_release.get("runtime_snapshot_sha256") or ""),"restoration D1 snapshot anchor missing")
        restoration_runtime_snapshot_sha256=prior_live_release["runtime_snapshot_sha256"]
        added=[];pending=[];deferred=[];already=[]
    elif cloud:
        mode=capsule_contract.verify_append(capsule,previous,target)
        if mode=="append":
            capsule_contract.cold_start_anchor(capsule,version,version,receipt)
        else:
            require(receipt["target_sha"]==commit and receipt.get("runtime_version")==version,
                    "no-op requires exact successful live receipt")
        next_manifest,added,pending,deferred,already=capsule_plan(
            capsule_bytes,authorization_bytes,previous,target,manifest,frozen,c,u,
            commit,release_source,args.publication_run)
    else:
        next_manifest,added,pending,deferred,already=plan(previous,target,manifest,frozen,c,u,commit,source,args.publication_run)
    payloads={}
    for m in added+pending:
        p=m["canonical"]["public"];rel=p["pdf"];h=p["sha256"]
        b=read(rel)
        require(len(b)==m["size"] and b.startswith(b"%PDF-") and digest(b)==h and read("web/"+rel)==b,"published PDF identity mismatch")
        payloads[h]=b
    guard()
    output.mkdir()
    (output/"legacy-public-mirror.json").write_text(json.dumps(next_manifest,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    staged=[]
    if args.verify_staged_r2:
        require(payloads and not deferred,"orphan recovery requires exact nonempty retained batch")
        staged=verify_existing_objects(added+pending,payloads)
    if args.stage_r2 and restoring:
        lock=Path(tempfile.gettempdir())/"cannainsider-public-mirror-sync.lock"
        fd=os.open(lock,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
        try:
            guard();require(live_registry()==(version,c,u),"restoration live state moved before R2 stage")
            restoration_readback=restoration.stage(sys.modules[__name__],restoration_payloads,args.wrangler,output)
        finally:os.close(fd);lock.unlink()
    if args.stage_r2 and payloads:
        # Exclusive local lock, plus exact source/staging checks. Never run
        # parallel deployment sessions; existing distributed writer policy remains.
        lock=Path(tempfile.gettempdir())/"cannainsider-public-mirror-sync.lock"
        fd=os.open(lock,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
        try:
            guard();require(live_registry()[0]==version,"release moved before R2 stage")
            staged=stage_objects(added+pending,payloads,args.wrangler,output)
        finally:os.close(fd);lock.unlink()
    guard()
    report={"status":"staged" if staged else "prepared" if payloads else "deferred_only" if deferred else "no_append_delta",
            "source_gh_pages_commit":commit,"source_main_commit":release_source,"staging_commit":staging,
            "publication_workflow_run":args.publication_run,"trusted_audit_run":audit,"prior_receipt_run":rr,
            "prior_receipt_target":receipt["target_sha"],"live_version":version,"live_documents":len(c["documents"]),
            "added":[m["canonical"]["id"] for m in added],"pending_activation":[m["canonical"]["id"] for m in pending],
            "already_live":already,"deferred":deferred,"verified_pdf_bytes":sum(map(len,payloads.values())),
            "r2_readback":staged,"manifest_sha256":digest((output/"legacy-public-mirror.json").read_bytes()),
            "deployment_authorized":False}
    if cloud:
        report.update({"capsule_sha256":digest(capsule_bytes),
                       "authorization_ref":args.authorization_ref,
                       "prior_manifest_ref":args.prior_manifest_ref})
    if args.direct_capsule:report.update({"direct_capsule":True,"prior_manifest_sha256":digest(manifest_bytes)})
    if restoring:
        report.update({"archive_restoration_v1":restoration.VALUE,"restoration_readback":restoration_readback,
                       "restoration_registry_hashes":restoration_registry_hashes,"restoration_runtime_snapshot_sha256":restoration_runtime_snapshot_sha256})
    (output/"sync-receipt.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(report,ensure_ascii=False))
if __name__=="__main__":main()
