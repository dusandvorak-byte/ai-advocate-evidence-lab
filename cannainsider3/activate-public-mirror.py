"""Activate only a reviewed append-only public manifest on known production code.

Default: plan, no Cloudflare write. --activate uses the existing Wrangler
credentials/configuration. Never deploy arbitrary staging code, repair a PDF,
change storage bindings, or claim the final CannaInsider production receipt.
"""
import argparse
import base64
import datetime
import hashlib
import importlib.util
import json
import io
import mimetypes
import zipfile
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import tarfile
import time
import urllib.request
import uuid

HERE=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location("public_sync",HERE/"sync-public-mirrors.py")
sync=importlib.util.module_from_spec(spec);spec.loader.exec_module(sync)
restoration_spec=importlib.util.spec_from_file_location("restoration_contract",HERE/"restoration_contract.py")
restoration_contract=importlib.util.module_from_spec(restoration_spec);restoration_spec.loader.exec_module(restoration_contract)
public_copy_spec=importlib.util.spec_from_file_location("public_copy_contract",HERE/"public_copy_contract.py")
public_copy_contract=importlib.util.module_from_spec(public_copy_spec);public_copy_spec.loader.exec_module(public_copy_contract)
ep_spec=importlib.util.spec_from_file_location("editorial_payload",HERE/"editorial-retained-payload.py")
editorial_payload=importlib.util.module_from_spec(ep_spec);ep_spec.loader.exec_module(editorial_payload)
REPO=sync.REPO
MANIFEST=sync.MANIFEST
WORKER="cannainsider-3-production"
BOOT_CODE="6beea3b53c3d5a697f1fbe1114af5644a50e2221"
BOOT_VERSION="112255f7-8742-424b-b67d-3c76d8d887a3"
BOOT_TAG="three-public-mirrors-0df7598"
TEST_FILE="cannainsider3/legacy-public-mirror.test.mjs"
TEST_REF="8f79ad1fd599dda4a8ccf3d7f8daf15942f36bf7"
TEST_BLOB="69a630a38500f844f17a93d29814b3eb07948596"
UUID=re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}")
require=sync.require
sha=sync.digest
def load(path):return json.loads(Path(path).read_bytes())
def git_file(path,ref,expected_blob=None):
    item=sync.api("contents/"+path+"?ref="+ref)
    require(item["type"]=="file" and item["encoding"]=="base64" and item["size"]<=8*1024*1024,"public Git file identity")
    b=base64.b64decode("".join(item["content"].split()),validate=True)
    h=hashlib.sha1(b"blob "+str(len(b)).encode()+b"\x00"+b).hexdigest()
    require(len(b)==item["size"] and h==item["sha"] and (expected_blob is None or h==expected_blob),"public Git blob mismatch")
    return b
def version_tag(manifest_bytes):
    return "mirror-"+sha(manifest_bytes)[:40]
def select_append(prior,candidate,receipt,published,canonical,unified,*,web_only=False,restoring=False):
    if restoring:
        restoration_contract.verify_transition(prior,candidate)
        restoration_contract.verify_live_registry(canonical,unified)
        restoration_contract.validate_staged_receipt(receipt)
        return select_append(prior,prior,receipt,published,canonical,unified,web_only=True)

    old=prior["documents"];new=candidate["documents"]
    require({k:v for k,v in prior.items() if k!="documents"}=={k:v for k,v in candidate.items() if k!="documents"}
            and new[:len(old)]==old,"existing public descriptors changed")
    delta=new[len(old):]
    ids=[m["canonical"]["id"] for m in delta]
    expected=receipt["added"]+receipt["pending_activation"]
    require(len(ids)==len(set(ids)) and len(expected)==len(set(expected)) and set(ids)==set(expected),"manifest delta differs from staged receipt")
    if web_only:
        require(receipt["status"]=="no_append_delta" and not delta
                and not receipt["added"] and not receipt["pending_activation"]
                and not receipt["deferred"] and not receipt["r2_readback"],
                "web-only release is not an exact zero-document transaction")
    else:
        require(receipt["status"]=="staged" and 0<len(delta)<=sync.MAX_BATCH,"not a nonempty staged append")
    c,u,p=map(sync.by_id,(canonical,unified,published))
    require(set(c)==set(u),"pre-deployment registry identity")
    known={m["canonical"]["id"]:m for m in old}
    require(len(known)==len(old) and not set(ids)&set(c),"candidate already live or duplicate")
    for id,m in known.items():
        d=m["canonical"];r=u.get(id)
        require(r is not None and sync.canon_equal(d,c[id]) and r["sha256"]==d["public"]["sha256"]
                and r["pdf"]=="/"+d["public"]["pdf"],"old mirror not exact in live registry")
    keys={m["object_key"] for m in old}
    require(len(keys)==len(old),"duplicate prior object key")
    paths={r["pdf"] for r in u.values() if r.get("pdf")}
    proofs={x["id"]:x for x in receipt["r2_readback"]}
    require(len(proofs)==len(receipt["r2_readback"])==len(delta) and set(proofs)==set(ids),"R2 readback coverage")
    for m in delta:
        d=m["canonical"];id=d["id"];pub=d["public"];h=pub["sha256"]
        require(p.get(id)==d,"candidate differs from current exact published canonical record")
        validated=sync.descriptor(d,m["source_gh_pages_commit"],m["source_main_commit"],m["publication_workflow_run"])
        require(validated==m and m["object_key"] not in keys and "/"+pub["pdf"] not in paths,"candidate descriptor or path collision")
        require(proofs[id]["sha256"]==h and proofs[id]["size"]==m["size"] and proofs[id]["action"] in ("uploaded","retained"),"R2 staged identity mismatch")
        if id in receipt["added"]:
            require(m["source_gh_pages_commit"]==receipt["source_gh_pages_commit"] and m["source_main_commit"]==receipt["source_main_commit"]
                    and m["publication_workflow_run"]==receipt["publication_workflow_run"],"new descriptor provenance mismatch")
        keys.add(m["object_key"]);paths.add("/"+pub["pdf"])
    return delta
def verify_review(pr_number,staging,receipt,manifest_bytes):
    p=sync.api("pulls/"+str(pr_number))
    require(p["merged"] and p["base"]["ref"]==sync.STAGING and p["head"]["repo"]["full_name"]==REPO,"manifest PR not merged into staging")
    merge=p["merge_commit_sha"];head=p["head"]["sha"]
    require(sync.COMMIT.fullmatch(merge) and sync.COMMIT.fullmatch(head),"PR identity")
    mc=sync.api("git/commits/"+merge)
    require(len(mc["parents"])==2 and mc["parents"][1]["sha"]==head,"expected reviewed merge commit")
    # New append must be a one-file merge on the exact staging base.
    # Pending activation can reuse that merged manifest, with no duplicate PR.
    if receipt["added"]:
        require(mc["parents"][0]["sha"]==receipt["staging_commit"] and merge==staging,"manifest merge base or staging changed")
    else:
        require(sync.api("compare/"+merge+"..."+staging)["status"] in ("identical","ahead"),"manifest merge not retained")
    files=sync.api("pulls/"+str(pr_number)+"/files?per_page=100")
    require(len(files)==1 and files[0]["filename"]==MANIFEST,"manifest PR includes unrelated changes")
    comments=sync.api("issues/"+str(pr_number)+"/comments?per_page=100")
    states=[]
    for c in comments:
        # The existing review bot is the authority, never a hand-written
        # comment claiming that the review succeeded.
        if c.get("user",{}).get("login")!="chatgpt-codex-connector[bot]":continue
        for match in re.finditer(r"<!-- codex-review-state:v1 (\{[^\n]+\}) -->",c.get("body","")):
            states.append(json.loads(match.group(1)).get("code_review",{}))
    require(states and states[-1].get("commit_sha")==head and states[-1].get("status")=="completed"
            and states[-1].get("has_unresolved_findings") is False,"exact independent manifest review not confirmed")
    require(git_file(MANIFEST,merge)==manifest_bytes and git_file(MANIFEST,staging)==manifest_bytes,"reviewed manifest bytes differ")
    return merge
def parse_active(obj):
    # Wrangler deployments status --json returns a deployment with versions.
    require(isinstance(obj,dict),"invalid deployment status")
    versions=obj.get("versions")
    require(isinstance(versions,list) and len(versions)==1 and versions[0].get("percentage")==100,"production not a single 100% version")
    v=versions[0].get("version_id","")
    require(UUID.fullmatch(v),"deployment version identity")
    return v
def check_config(cfg,keep_assets=False):
    require(cfg.get("name")==WORKER and cfg.get("main")=="versioned-preview-worker.mjs"
            and cfg.get("r2_buckets")==[{"binding":"PUBLIC_PDF","bucket_name":sync.BUCKET,"jurisdiction":"eu"}]
            and {r["pattern"] for r in cfg.get("routes",[])}=={"cannainsider.eu/*","www.cannainsider.eu/*"}
            and cfg.get("assets",{}).get("binding")=="ASSETS" and cfg["assets"].get("run_worker_first") is True
            and cfg.get("version_metadata",{}).get("binding")=="CF_VERSION_METADATA"
            and len(cfg.get("d1_databases",[]))==1 and cfg["d1_databases"][0].get("binding")=="DB"
            and not any(k in cfg for k in ("kv_namespaces","services","queues","durable_objects","secrets_store_secrets","migrations","triggers","env","build")),"unexpected production configuration")
    if keep_assets:
        require("directory" not in cfg["assets"],"cloud keep_assets config must not reference a local archive")
        return None
    assets=Path(cfg["assets"]["directory"])
    require(assets.is_absolute() and assets.is_dir(),"existing absolute archive path required")
    return assets
def verify_assets(assets,manifest):
    expected={f["path"]:f for f in manifest["files"]}
    require(len(expected)==len(manifest["files"])==1867,"frozen asset identity")
    actual={p.relative_to(assets).as_posix():p for p in assets.rglob("*") if p.is_file()}
    require(set(actual)==set(expected),"frozen asset inventory changed")
    for rel,p in actual.items():
        f=expected[rel]
        require(not p.is_symlink() and p.stat().st_size==f["size"] and sha(p.read_bytes())==f["sha256"],"frozen asset differs: "+rel)
def public_readback_mismatch(path,url,expected,response):
    # For every failed predicate, retain only bounded diagnostic fields. A
    # redirect destination or arbitrary response header may contain secrets:
    # never log URL/query/fragment, header dumps or response bytes here.
    reported=response.headers.get("X-CannaInsider-Version")
    actual=(reported if UUID.fullmatch(reported or "") else "missing" if reported is None else "invalid")
    ray=response.headers.get("CF-Ray","")
    cache=response.headers.get("CF-Cache-Status","")
    age=response.headers.get("Age","")
    return {"path":path,"status":response.status,"final_url_exact":response.geturl()==url,
            "expected_version":expected,"actual_version":actual,
            "cf_ray":ray if re.fullmatch(r"[a-fA-F0-9]{12,24}-[A-Z]{3}",ray) else None,
            "cf_cache_status":cache if cache in {"HIT","MISS","EXPIRED","STALE","BYPASS","REVALIDATED","UPDATING","DYNAMIC","NONE","UNKNOWN"} else None,
            "age_seconds":int(age) if re.fullmatch(r"[0-9]{1,9}",age) else None}


@sync.timed("http.public_endpoint")
def read_public(host,path,version,*,recipient_peer=None):
    url=host+path
    req=urllib.request.Request(url,headers={"Cache-Control":"no-cache","User-Agent":"CannaInsider-public-sync-readback/1.0"})
    # Request the exact archive representation. Never strip or rewrite returned bytes.
    if path.startswith("/snapshot/") or path=="/ai-advocate-evidence-lab/snapshot/explorer/index.html":
        req.add_header("Accept","application/octet-stream")
    with sync.open_public_get(req,timeout=30) as r:
        if not (r.status==200 and r.geturl()==url and r.headers.get("X-CannaInsider-Version")==version):
            actual=r.headers.get("X-CannaInsider-Version")
            if recipient_peer and recipient_peer!=version and actual==recipient_peer and r.status==200 and r.geturl()==url:
                raise RecipientPropagationPending(host+path)
            diagnostic=public_readback_mismatch(path,url,version,r)
            diagnostic["host"]=host
            print("PUBLIC_READBACK_MISMATCH "+json.dumps(diagnostic,sort_keys=True),file=sys.stderr,flush=True)
            raise ValueError("runtime/status mismatch "+host+path)
        b=r.read(64*1024*1024+1)
        require(len(b)<=64*1024*1024,"response too large")
        return b,r.headers
def restoration_http_read(host,path,method,version,*,get=None,peer=None):
    if method=="GET":return (get or read_public)(host,path,version)
    require(method=="HEAD" and host in sync.HOSTS and any(path in restoration_contract.aliases(r["path"]) for r in restoration_contract.ROWS),
            "restoration HEAD outside exact public aliases")
    req=urllib.request.Request(host+path,method="HEAD",headers={"Cache-Control":"no-cache","User-Agent":"CannaInsider-public-sync-readback/1.0"})
    with urllib.request.build_opener(NoRedirect()).open(req,timeout=30) as resp:
        actual=resp.headers.get("X-CannaInsider-Version")
        if peer and peer!=version and actual==peer and resp.status==200 and resp.geturl()==host+path:
            raise RecipientPropagationPending(host+path)
        require(resp.status==200 and resp.geturl()==host+path and actual==version,
                "restoration HEAD version/status mismatch")
        return resp.read(),resp.headers

@sync.timed("activation.live_verification")
def verify_live(previous_c,previous_u,delta,version,expected_revision=None,*,verify_pdf_bytes=True,read=None,scroll_guard=False):
    read=read_public if read is None else read
    c0,u0=map(sync.by_id,(previous_c,previous_u))
    additions={m["canonical"]["id"]:m for m in delta}
    paths=(["/api/release"] if expected_revision else [])+["/data/documents-2026.json","/api/registry"]
    rows=sync.parallel_reads(lambda pair:read(*pair,version),[(host,path) for host in sync.HOSTS for path in paths])
    reads={(host,path):row for (host,path),row in zip(((host,path) for host in sync.HOSTS for path in paths),rows)}
    for host in sync.HOSTS:
        if scroll_guard:
            for path in ("/data/documents-2026.json","/api/registry"):
                raw,headers=reads[host,path]
                scroll_marks(raw,False)
                require(headers.get("Content-Type","").split(";",1)[0].strip().lower()=="application/json","R8.1 registry MIME differs")
        if expected_revision:
            release=json.loads(reads[host,"/api/release"][0])
            require(release.get("runtime_revision")==expected_revision,"D1 runtime revision mismatch: "+host)
        c=sync.by_id(json.loads(reads[host,"/data/documents-2026.json"][0]))
        uj=json.loads(reads[host,"/api/registry"][0]);u=sync.by_id(uj)
        require(set(c)==set(u)==set(c0)|set(additions) and uj["counts"]["total"]==len(u),"live registry count or identity mismatch: "+host)
        for registry, before, after in (("canonical", c0, c), ("api", u0, u)):
            for id, row in before.items():
                current = after[id]
                if current != row:
                    # Legacy unified rows omitted issue_date although their date
                    # already equalled the immutable canonical issue_date. Permit
                    # only its exact materialization on forward document activation.
                    # All other fields, explicit dates, and rollback stay exact.
                    historical_date = c0[id].get("issue_date")
                    if (registry == "api" and additions and expected_revision
                            and "issue_date" not in row
                            and isinstance(historical_date, str)
                            and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", historical_date)
                            and row.get("date") == historical_date
                            and c[id] == c0[id]
                            and current == {**row, "issue_date": historical_date}):
                        continue
                    fields = sorted(k for k in set(row) | set(current)
                                    if k not in row or k not in current or row[k] != current[k])
                    raise ValueError("prior registry row changed: " + host
                                     + " registry=" + registry + " id=" + str(id)
                                     + " fields=" + ",".join(fields))
        for id,m in additions.items():
            d=m["canonical"];p=d["public"]
            require(sync.canon_equal(d,c[id]) and u[id]["pdf"]=="/"+p["pdf"] and u[id]["sha256"]==p["sha256"],"new record differs: "+id)
    if verify_pdf_bytes:
        def verify_pdf(task):
            host,prefix,m=task
            d=m["canonical"];p=d["public"]
            b,h=read_public(host,prefix+p["pdf"],version)
            require(len(b)==m["size"] and sha(b)==p["sha256"] and h.get("Content-Type","").lower().startswith("application/pdf"),"PDF readback mismatch: "+d["id"])
        # Validate in workers, retaining neither PDF bytes nor historical PDFs.
        sync.parallel_reads(verify_pdf,[(host,prefix,m) for host in sync.HOSTS for m in delta for prefix in ("/","/web/")],workers=4)
    return len(c0)+len(delta)
class DeterministicChronologyMismatch(ValueError):
    """Authenticated-version chronology invariant failure, not propagation."""
CHRONOLOGY_CONTRACT_EXIT=78

@sync.timed("activation.transaction")
def activate_transaction(active,deploy,readback,rollback_readback,guard,old,new,wait=time.sleep):
    # Recheck the control plane, not only lagging edge responses. Never
    # retry an ambiguous deployment or roll back somebody else's version.
    guard();require(active()==old,"active production changed before activation")
    acknowledged=False
    try:
        deploy(new);acknowledged=True
        last=None
        for _ in range(6):
            try:
                require(active()==new,"provider deployment not yet visible")
                result=readback(new)
                guard();require(active()==new,"production changed after readback")
                return result
            except DeterministicChronologyMismatch:
                # The exact version was observed and its semantic contract failed.
                # Roll back through the same guarded branch immediately; no repeat.
                raise
            except Exception as e:
                last=e;wait(5)
        raise ValueError("production readback failed: "+str(last))
    except Exception as failure:
        try:v=active()
        except Exception as e:raise RuntimeError("activation outcome unconfirmed; inspect Cloudflare before any retry") from e
        if v==new:
            try:
                require(active()==new,"another deployment appeared; do not roll back")
                deploy(old)
                last=None
                for _ in range(6):
                    try:
                        require(active()==old,"rollback provider status not yet visible")
                        rollback_readback(old)
                        require(active()==old,"production changed during rollback")
                        break
                    except Exception as e:last=e;wait(5)
                else:raise RuntimeError("rollback live readback not confirmed") from last
            except Exception as e:raise RuntimeError("rollback outcome unconfirmed; inspect Cloudflare before any retry") from e
            raise ValueError("activation failed; previous version restored and verified on both hosts") from failure
        if v==old and acknowledged:
            raise ValueError("activation failed; provider reports previous version; verify both hosts") from failure
        if v==old:
            raise RuntimeError("activation acknowledgement lost; provider currently reports old version; inspect before retry") from failure
        raise ValueError("activation failed; another version is active; do not overwrite") from failure
@sync.timed("activation.cli")
def cli(args,cwd=None,env=None,timeout=180):
    cmd=[str(x) for x in args]
    try:
        return subprocess.check_output(cmd,cwd=cwd,env=env,timeout=timeout,stderr=subprocess.PIPE)
    except subprocess.CalledProcessError as e:
        # Preserve the exact failing command output in Actions logs. Production
        # must fail closed, but diagnostics must identify the broken contract.
        if e.stdout:
            sys.stderr.buffer.write(e.stdout)
        if e.stderr:
            sys.stderr.buffer.write(e.stderr)
        raise
def final_production_verifier_cli(args,cwd=None):
    """Only the fixed, existing Node verifier may emit the typed failure code."""
    require(len(args)>2 and str(args[0])=="node"
            and Path(args[1]).name=="verify-cannainsider-production.mjs",
            "unexpected final production verifier command")
    try:
        return cli(args,cwd=cwd)
    except subprocess.CalledProcessError as e:
        if e.returncode==CHRONOLOGY_CONTRACT_EXIT:
            raise DeterministicChronologyMismatch("authenticated chronology semantic invariant failed") from e
        raise

ATTEMPT_WORKFLOW=".github/workflows/cannainsider-publish.yml"

def trusted_attempt(run_id, run_attempt, expected_head):
    """Read immutable attempt bytes directly from the trusted Actions API.

    An in-progress run can read back its own uploaded v4 artifact. Recovery
    can read an earlier run, but cannot select arbitrary artifact producers.
    No private config, provider metadata or original PDF is in this artifact.
    """
    require(type(run_id) is int and run_id>0 and type(run_attempt) is int and run_attempt>0
            and sync.COMMIT.fullmatch(expected_head),"invalid attempt run identity")
    run=sync.api("actions/runs/"+str(run_id))
    require(run.get("path")==ATTEMPT_WORKFLOW and run.get("head_branch")=="main"
            and run.get("head_sha")==expected_head
            and run.get("event") in ("push","workflow_dispatch")
            and run.get("repository",{}).get("full_name")==REPO
            and run.get("head_repository",{}).get("full_name")==REPO
            and run.get("run_attempt",0)>=run_attempt,
            "attempt is not from the trusted main publisher")
    require(sync.api("compare/"+expected_head+"..."+sync.branch("main"))["status"] in
            ("identical","ahead"),"attempt workflow revision not retained on main")
    name="cannainsider-activation-attempt-"+str(run_id)+"-"+str(run_attempt)
    artifacts=sync.api("actions/runs/"+str(run_id)+"/artifacts?per_page=100")
    require(artifacts.get("total_count",101)<=100,"attempt artifact enumeration incomplete")
    found=[a for a in artifacts["artifacts"] if a.get("name")==name and not a.get("expired")]
    require(len(found)==1,"missing unique durable activation attempt")
    item=found[0]
    require(type(item.get("size_in_bytes")) is int and 0<item["size_in_bytes"]<=1048576,
            "invalid attempt artifact size")
    raw=sync.api("actions/artifacts/"+str(item["id"])+"/zip",raw=True)
    require(len(raw)==item["size_in_bytes"] and item.get("digest")=="sha256:"+sha(raw),
            "attempt artifact digest mismatch")
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        require(archive.namelist()==["activation-attempt.json"] and
                archive.getinfo("activation-attempt.json").file_size<=65536,
                "unexpected attempt archive contents")
        return archive.read("activation-attempt.json")

def activate_durable_attempt(expected, run_id, run_attempt, head, active, deploy,
                             readback, rollback_readback, guard, recovery=False):
    """Adapter to the existing bounded activation transaction.

    The caller must supply independently verified candidate/prior version
    metadata and exact live readback callbacks; no new upload on recovery.
    """
    return sync.capsule_contract.run_durable_activation(
        expected,lambda:trusted_attempt(run_id,run_attempt,head),active,deploy,
        readback,rollback_readback,guard,activate_transaction,recovery)

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        raise ValueError("unexpected Cloudflare API redirect")

@sync.timed("provider.versions_api")
def cf_version_api(account,token,method,suffix,body=None,content_type=None):
    require(re.fullmatch(r"[a-f0-9]{32}",account or "") and
            token and not any(c.isspace() for c in token),"missing Cloudflare environment authorization")
    require((method,suffix) in (("GET","?per_page=1"),("POST","?bindings_inherit=strict")),
            "unexpected version API operation")
    url="https://api.cloudflare.com/client/v4/accounts/"+account+"/workers/scripts/"+WORKER+"/versions"+suffix
    headers={"Authorization":"Bearer "+token,"Accept":"application/json"}
    if content_type:headers["Content-Type"]=content_type
    req=urllib.request.Request(url,data=body,headers=headers,method=method)
    with urllib.request.build_opener(NoRedirect()).open(req,timeout=120) as response:
        raw=response.read(4*1024*1024+1)
    require(len(raw)<=4*1024*1024,"oversized provider response")
    data=json.loads(raw)
    require(data.get("success") is True and not data.get("errors"),"Cloudflare version operation failed")
    return data["result"]

def cf_asset_api(account,token,operation,body,content_type):
    """Documented static asset endpoints only; never upload a script or deploy."""
    require(re.fullmatch(r"[a-f0-9]{32}",account or "") and valid_asset_token(token),
            "missing asset upload authorization")
    suffixes={"session":"/workers/scripts/"+WORKER+"/assets-upload-session",
              "bucket":"/workers/assets/upload?base64=true"}
    require(operation in suffixes,"unexpected asset API operation")
    request=urllib.request.Request("https://api.cloudflare.com/client/v4/accounts/"+account+suffixes[operation],
        data=body,headers={"Authorization":"Bearer "+token,"Content-Type":content_type,
                           "Accept":"application/json"},method="POST")
    try:
        with urllib.request.build_opener(NoRedirect()).open(request,timeout=120) as response:
            status=response.status;raw=response.read(4*1024*1024+1)
    except urllib.error.HTTPError as error:
        raise ValueError("Cloudflare asset operation HTTP "+str(error.code)+"; reconcile before retry") from None
    require(len(raw)<=4*1024*1024,"oversized asset API response")
    data=json.loads(raw)
    require(isinstance(data,dict) and data.get("success") is True and not data.get("errors"),
            "Cloudflare asset operation failed")
    return status,data.get("result")

def valid_asset_token(value):
    # Opaque bearer/JWT; never decode claims as proof or include it in diagnostics.
    return isinstance(value,str) and re.fullmatch(r"[A-Za-z0-9._~-]{1,16384}",value) is not None

def asset_manifest(directory):
    """Manifest only from the SHA-256 verified extracted public projection.

    Refuse special files rather than silently implementing different Wrangler
    ignore, header or redirect semantics. Provider hashes are transport keys;
    full SHA-256 remains the release/readback identity.
    """
    manifest={};objects={}
    require(directory.is_dir() and not directory.is_symlink(),"missing audited asset directory")
    for path in sorted(directory.rglob("*")):
        require(not path.is_symlink(),"unexpected asset symlink")
        rel=path.relative_to(directory)
        require(not any(part.lower() in (".git",".wrangler",".assetsignore","_headers","_redirects","_worker.js")
                        for part in rel.parts),"special asset controls require separate review")
        if path.is_dir():continue
        require(path.is_file() and all(not any(ord(c)<32 or c in "\\%?#" for c in part) for part in rel.parts),
                "unsupported asset path")
        require(path.stat().st_size<=25*1024*1024,"asset exceeds provider size limit")
        raw=path.read_bytes()
        extension=path.suffix.removeprefix(".")
        digest=hashlib.sha256(base64.b64encode(raw)+extension.encode("utf-8")).hexdigest()[:32]
        mime=mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        if path.suffix.lower() in (".js",".mjs"):mime="application/javascript"
        identity=(sha(raw),len(raw),mime,path)
        if digest in objects:
            require(objects[digest][:3]==identity[:3],"provider asset hash collision")
        else:objects[digest]=identity
        manifest["/"+rel.as_posix()]={"hash":digest,"size":len(raw)}
    require(0<len(manifest)<=20000,"invalid asset inventory size")
    return manifest,objects

def asset_bucket_multipart(bucket,objects):
    boundary="canna-"+uuid.uuid4().hex;parts=[];size=0
    for digest in bucket:
        full,size_expected,mime,path=objects[digest]
        require(path.is_file() and not path.is_symlink(),"asset changed before upload")
        raw=path.read_bytes()
        require(len(raw)==size_expected and sha(raw)==full,"asset bytes changed before upload")
        data=base64.b64encode(raw)
        part=("--"+boundary+"\r\nContent-Disposition: form-data; name=\""+digest+
              "\"; filename=\""+digest+"\"\r\nContent-Type: "+mime+"\r\n\r\n").encode()+data+b"\r\n"
        size+=len(part)
        require(size<=128*1024*1024,"asset bucket exceeds safe transfer limit")
        parts.append(part)
    return b"".join(parts)+("--"+boundary+"--\r\n").encode(),"multipart/form-data; boundary="+boundary

def upload_asset_inventory(directory,session,upload_bucket,guard):
    manifest,objects=asset_manifest(directory)
    guard()
    status,result=session(json.dumps({"manifest":manifest},separators=(",",":")).encode())
    require(status in (200,201) and isinstance(result,dict) and valid_asset_token(result.get("jwt"))
            and isinstance(result.get("buckets"),list),"invalid asset upload session")
    jwt=result["jwt"];buckets=result["buckets"];seen=set()
    # Validate the entire provider request before the first bucket write.
    for bucket in buckets:
        require(isinstance(bucket,list) and bucket,"invalid asset upload bucket")
        for digest in bucket:
            require(isinstance(digest,str) and digest in objects and digest not in seen,
                    "unknown or duplicate asset upload hash")
            seen.add(digest)
    if not buckets:
        guard();return jwt
    for index,bucket in enumerate(buckets):
        body,ctype=asset_bucket_multipart(bucket,objects)
        guard()
        status,result=upload_bucket(jwt,body,ctype)
        if index==len(buckets)-1:
            require(status==201 and isinstance(result,dict) and valid_asset_token(result.get("jwt")),
                    "asset upload completion not verified")
            completion=result["jwt"]
        else:
            require(status==202 and result in (None,{}),"unexpected intermediate asset upload response")
    guard()
    return completion

def cf_d1_query(account,token,database,sql):
    """Use only the dedicated D1 credential and exact verified database."""
    require(re.fullmatch(r"[a-f0-9]{32}",account or "") and token and
            not any(c.isspace() for c in token) and UUID.fullmatch(database or ""),
            "missing dedicated D1 authorization")
    url="https://api.cloudflare.com/client/v4/accounts/"+account+"/d1/database/"+database+"/query"
    request=urllib.request.Request(url,data=json.dumps({"sql":sql}).encode(),
        headers={"Authorization":"Bearer "+token,"Content-Type":"application/json","Accept":"application/json"},method="POST")
    try:
        with urllib.request.build_opener(NoRedirect()).open(request,timeout=60) as response:
            raw=response.read(4*1024*1024+1)
    except urllib.error.HTTPError as error:
        # Never log bearer credentials, SQL data or provider response bodies.
        try:
            codes=[str(e.get("code")) for e in json.loads(error.read(65536)).get("errors",[])]
        except (ValueError,TypeError,AttributeError):codes=[]
        raise ValueError("D1 query HTTP "+str(error.code)+" provider codes "+",".join(c for c in codes if re.fullmatch(r"[0-9]{1,10}",c))) from None
    require(len(raw)<=4*1024*1024,"oversized D1 response")
    data=json.loads(raw)
    require(data.get("success") is True and not data.get("errors"),"Cloudflare D1 query failed")
    rows=data.get("result")
    require(isinstance(rows,list) and len(rows)==1 and rows[0].get("success") is True
            and isinstance(rows[0].get("results"),list),"D1 query not verified")
    return rows[0]["results"]

def probe_d1(cfg):
    check_config(cfg,keep_assets=True)
    require(cf_d1_query(os.environ.get("CLOUDFLARE_ACCOUNT_ID"),os.environ.get("CLOUDFLARE_D1_API_TOKEN"),
                        cfg["d1_databases"][0]["database_id"],"SELECT 1 AS authorized")==[{"authorized":1}],
            "dedicated D1 read access not verified")

@sync.timed("provider.read")
def cf_read(account,token,path):
    require(re.fullmatch(r"[a-f0-9]{32}",account or "") and
            token and not any(c.isspace() for c in token),"missing Cloudflare read authorization")
    require(path.startswith("/accounts/"+account+"/workers/") or
            re.fullmatch(r"/zones/[a-f0-9]{32}/workers/routes",path),"unexpected configuration read path")
    req=urllib.request.Request("https://api.cloudflare.com/client/v4"+path,
            headers={"Authorization":"Bearer "+token,"Accept":"application/json"},method="GET")
    with urllib.request.build_opener(NoRedirect()).open(req,timeout=60) as response:
        limit=16*1024*1024 if path.endswith("?include=modules") else 4*1024*1024
        raw=response.read(limit+1)
    require(len(raw)<=limit,"oversized provider configuration response")
    data=json.loads(raw)
    require(data.get("success") is True and not data.get("errors"),"Cloudflare configuration read failed")
    return data["result"]

def sanitize_live_config(worker,version,routes,anchor):
    """Allowlist the live version's deployment contract; never export values
    from plain_text/json/secret bindings, author metadata or assets JWTs."""
    require(worker.get("name")==WORKER and version.get("id")==anchor and UUID.fullmatch(anchor),
            "provider configuration identity mismatch")
    rows=version.get("bindings")
    shape=sync.capsule_contract.binding_shape(rows)
    required={"ASSETS":"assets","DB":"d1","PUBLIC_PDF":"r2_bucket","CF_VERSION_METADATA":"version_metadata"}
    require(all(shape.get(k)==v for k,v in required.items()),"known production bindings changed")
    require(all(k in required or v in ("plain_text","json","secret_text") for k,v in shape.items()),
            "unexpected resource binding; explicit review required")
    by_name={r["name"]:r for r in rows}
    db=by_name["DB"].get("database_id") or by_name["DB"].get("id")
    require(isinstance(db,str) and UUID.fullmatch(db),"missing D1 database identity")
    r2=by_name["PUBLIC_PDF"]
    require(r2.get("bucket_name")==sync.BUCKET and r2.get("jurisdiction")=="eu","unexpected R2 resource")
    selected=[r["pattern"] for r in routes if r.get("script")==WORKER]
    require(sorted(selected)==["cannainsider.eu/*","www.cannainsider.eu/*"],"unexpected production routes")
    require(all(isinstance(r.get("pattern"),str) for r in routes),"invalid provider routes")
    # Read actual assets routing from the version API, not staging defaults.
    asset=version.get("assets",{}).get("config")
    require(isinstance(asset,dict) and asset.get("run_worker_first") is True and
            set(asset)<= {"run_worker_first","html_handling","not_found_handling","base_path"},
            "missing or unexpected live asset routing")
    require(all(isinstance(v,str) for k,v in asset.items() if k!="run_worker_first"),
            "invalid asset routing configuration")
    date=version.get("compatibility_date","")
    require(isinstance(date,str) and (sync.valid_date(date) or
            re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T00:00:00(?:Z|\\+00:00)",date)),
            "missing live compatibility date")
    date=date[:10]
    require(sync.valid_date(date),"invalid live compatibility date")
    # The Workers Versions API omits this field when no explicit flags are set.
    # Preserve explicit flags and reject malformed non-list values.
    flags=version.get("compatibility_flags",[])
    require(isinstance(flags,list) and all(isinstance(v,str) and re.fullmatch(r"[a-z0-9_]+",v) for v in flags),
            "missing live compatibility flags")
    require(not version.get("containers") and not version.get("migrations"),"unexpected production runtime features")
    cfg={"name":WORKER,"main":"versioned-preview-worker.mjs","compatibility_date":date,
         "compatibility_flags":flags,"routes":[{"pattern":p} for p in sorted(selected)],
         "assets":{"binding":"ASSETS",**asset},
         "version_metadata":{"binding":"CF_VERSION_METADATA"},
         "r2_buckets":[{"binding":"PUBLIC_PDF","bucket_name":sync.BUCKET,"jurisdiction":"eu"}],
         "d1_databases":[{"binding":"DB","database_id":db}]}
    for key,allowed in (("limits",{"cpu_ms","subrequests"}),("placement",{"mode"})):
        value=version.get(key)
        if value is not None:
            require(isinstance(value,dict) and set(value)<=allowed,"unexpected live runtime setting: "+key)
            if key=="limits":require(all(type(v) is int and v>0 for v in value.values()),"invalid limits")
            else:require(value.get("mode") in ("smart","off"),"invalid placement")
            cfg[key]=value
    check_config(cfg,keep_assets=True)
    return cfg,[{"name":k,"type":v} for k,v in sorted(shape.items())]

@sync.timed("provider.configuration")
def capture_live_configuration(account,token,worker_id,zone_id,reader=cf_read,live=sync.live_registry,*,validated_snapshot=None):
    require(re.fullmatch(r"[a-f0-9]{32}",worker_id or "") and re.fullmatch(r"[a-f0-9]{32}",zone_id or ""),
            "exact Worker ID and zone ID required")
    before=live() if validated_snapshot is None else validated_snapshot
    anchor=before[0]
    prefix="/accounts/"+account+"/workers/"
    worker,version,deployment_data,routes=sync.parallel_reads(
        lambda path:reader(account,token,path),
        [prefix+"workers/"+worker_id,prefix+"workers/"+worker_id+"/versions/"+anchor,
         prefix+"scripts/"+WORKER+"/deployments","/zones/"+zone_id+"/workers/routes"],workers=4)
    deployments=deployment_data.get("deployments",[])
    require(deployments and parse_active(deployments[0])==anchor,"provider traffic differs from public version")
    cfg,bindings=sanitize_live_config(worker,version,routes,anchor)
    after=live()
    require(after[0]==anchor,"production changed during configuration capture")
    if validated_snapshot is not None:
        require(after==validated_snapshot,"live registry changed during configuration capture")
    return anchor,cfg,bindings

def capture_resource_inventory(account, token, cfg):
    """Read resource metadata only; never export provider secrets or raw responses."""
    import datetime
    prefix = "/accounts/" + account
    report = {"captured_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
              "r2": {}, "d1": {}, "complete": False}
    def read(path, query="", jurisdiction=None):
        require(re.fullmatch(r"[a-f0-9]{32}", account or "") and token
                and not any(c.isspace() for c in token), "missing read authorization")
        require(path in ("/r2/buckets", "/d1/database") or
                re.fullmatch(r"/d1/database/[a-f0-9-]{36}", path), "unexpected inventory path")
        headers = {"Authorization": "Bearer " + token, "Accept": "application/json"}
        if jurisdiction:
            headers["cf-r2-jurisdiction"] = jurisdiction
        req = urllib.request.Request("https://api.cloudflare.com/client/v4" + prefix + path + query,
                                     headers=headers, method="GET")
        with urllib.request.build_opener(NoRedirect()).open(req, timeout=60) as response:
            raw = response.read(4*1024*1024+1)
        require(len(raw)<=4*1024*1024, "oversized inventory response")
        data = json.loads(raw)
        require(data.get("success") is True and not data.get("errors"), "inventory read failed")
        return data
    for jurisdiction in ("default", "eu", "us", "fedramp", "fedramp-high"):
        try:
            rows, cursor, seen = [], "", set()
            for _ in range(100):
                from urllib.parse import urlencode
                query = "?" + urlencode({"per_page": 1000, **({"cursor": cursor} if cursor else {})})
                data = read("/r2/buckets", query, jurisdiction)
                result = data["result"]
                rows.extend({k: r[k] for k in ("name", "jurisdiction", "location", "storage_class") if k in r}
                            for r in result["buckets"])
                cursor = result.get("cursor") or data.get("result_info", {}).get("cursor")
                if not cursor:
                    total = data.get("result_info", {}).get("total_count")
                    require(type(total) is int and total == len(rows), "R2 inventory count mismatch")
                    require(len({r.get("name") for r in rows}) == len(rows) and all(r.get("name") for r in rows), "duplicate or missing R2 identity")
                    break
                require(cursor not in seen, "repeated R2 cursor")
                seen.add(cursor)
            else:
                raise ValueError("R2 pagination limit")
            report["r2"][jurisdiction] = {"status": "ok", "buckets": rows}
        except Exception as exc:
            report["r2"][jurisdiction] = {"status": "unverified", "error_type": type(exc).__name__}
    try:
        rows = []
        for page in range(1, 101):
            data = read("/d1/database", "?per_page=100&page=" + str(page))
            batch = data["result"]
            rows.extend({k: r[k] for k in ("uuid", "name", "jurisdiction", "primary_location_hint") if k in r}
                        for r in batch)
            info = data.get("result_info", {})
            total = info.get("total_count")
            require(type(total) is int and total >= len(rows), "invalid D1 total count")
            require(info.get("page") == page, "unexpected D1 page")
            if len(rows) == total:
                require(len({r.get("uuid") for r in rows}) == len(rows) and all(r.get("uuid") for r in rows), "duplicate or missing D1 identity")
                break
            require(bool(batch), "premature end of D1 inventory")
        else:
            raise ValueError("D1 pagination limit")
        report["d1"] = {"status": "ok", "databases": rows}
    except Exception as exc:
        report["d1"] = {"status": "unverified", "error_type": type(exc).__name__}
    db = cfg["d1_databases"][0]["database_id"]
    try:
        detail = read("/d1/database/" + db)["result"]
        report["production_d1"] = {"status": "ok", **{k: detail[k] for k in
            ("uuid", "name", "jurisdiction", "primary_location_hint") if k in detail}}
    except Exception as exc:
        report["production_d1"] = {"status": "unverified", "error_type": type(exc).__name__}
    report["complete"] = (all(v["status"]=="ok" for v in report["r2"].values())
                          and report["d1"]["status"]=="ok"
                          and report["production_d1"]["status"]=="ok")
    return sanitize_resource_inventory(report, cfg)

def sanitize_resource_inventory(report, cfg):
    """Public artifact: counts and explicit jurisdictions, never private identities."""
    def counts(rows):
        out = {}
        for row in rows:
            value = row.get("jurisdiction")
            key = value if value in ("eu", "fedramp", "default", "us", "fedramp-high") else "unverified"
            out[key] = out.get(key, 0) + 1
        return out
    result = {"captured_at": report["captured_at"], "complete": report["complete"], "r2": {}}
    for scope, entry in report["r2"].items():
        result["r2"][scope] = {"status": entry["status"], "jurisdiction_counts": counts(entry.get("buckets", []))}
    entry = report["d1"]
    result["d1"] = {"status": entry["status"], "jurisdiction_counts": counts(entry.get("databases", []))}
    detail = report["production_d1"]
    value = detail.get("jurisdiction")
    result["production_d1"] = {"status": detail["status"],
        "jurisdiction": value if value in ("eu", "fedramp", "default", "us", "fedramp-high") else "unverified"}
    return result

def capture_config_cli():
    p=argparse.ArgumentParser(description="Read live production configuration without any provider write")
    p.add_argument("--capture-production-config",action="store_true",required=True)
    p.add_argument("--output",type=Path,required=True)
    args=p.parse_args()
    require(not args.output.exists(),"new output directory required")
    anchor,cfg,bindings=capture_live_configuration(
        os.environ.get("CLOUDFLARE_ACCOUNT_ID"),os.environ.get("CLOUDFLARE_API_TOKEN"),
        os.environ.get("CANNAINSIDER_WORKER_ID"),os.environ.get("CANNAINSIDER_ZONE_ID"))
    args.output.mkdir(mode=0o700)
    for name,value in (("wrangler.production.json",cfg),("production-bindings.json",bindings)):
        with (args.output/name).open("x",encoding="utf-8") as out:json.dump(value,out,indent=2)
    audit_token = os.environ.get("CLOUDFLARE_AUDIT_API_TOKEN")
    require(audit_token and audit_token != os.environ.get("CLOUDFLARE_API_TOKEN"), "separate audit token required")
    inventory = capture_resource_inventory(os.environ.get("CLOUDFLARE_ACCOUNT_ID"), audit_token, cfg)
    with (args.output/"cloudflare-resource-inventory.json").open("x", encoding="utf-8") as out:
        json.dump(inventory, out, indent=2)
    rows=cf_version_api(os.environ.get("CLOUDFLARE_ACCOUNT_ID"),os.environ.get("CLOUDFLARE_API_TOKEN"),"GET","?per_page=1").get("items",[])
    require(len(rows)==1 and UUID.fullmatch(rows[0].get("id","")),"latest version identity unavailable")
    latest=rows[0]["id"]
    details=cf_read(os.environ.get("CLOUDFLARE_ACCOUNT_ID"),os.environ.get("CLOUDFLARE_API_TOKEN"),
        "/accounts/"+os.environ["CLOUDFLARE_ACCOUNT_ID"]+"/workers/workers/"+os.environ["CANNAINSIDER_WORKER_ID"]+"/versions/"+latest)
    require(details.get("id")==latest,"latest provider identity mismatch")
    tag=details.get("annotations",{}).get("workers/tag","")
    report={"active_version":anchor,"latest_version":latest,"diverged":anchor!=latest,
            "mirror_tag":tag if isinstance(tag,str) and re.fullmatch(r"mirror-[a-f0-9]{40}",tag) else None}
    with (args.output/"version-reconciliation.json").open("x",encoding="utf-8") as out:json.dump(report,out,indent=2)
    print(json.dumps({"status":"live_config_captured","version":anchor,"bindings":len(bindings),**report}))

def keep_assets_metadata(cfg,provider_bindings,expected_bindings,tag):
    """No assets directory, completion JWT or secret values are transmitted."""
    check_config(cfg,keep_assets=True)
    sync.capsule_contract.verify_bindings(expected_bindings,provider_bindings)
    shape=sync.capsule_contract.binding_shape(provider_bindings)
    require(shape.get("ASSETS")=="assets","missing existing assets binding")
    require(re.fullmatch(r"mirror-[a-f0-9]{40}",tag),"invalid mirror tag")
    date=cfg.get("compatibility_date");flags=cfg.get("compatibility_flags",[])
    require(isinstance(date,str) and sync.valid_date(date) and
            isinstance(flags,list) and all(isinstance(v,str) for v in flags),
            "missing exact runtime compatibility configuration")
    # Only inherit bindings from the verified latest active version, never
    # read or copy secret values into the request or the public config.
    bindings=[{"name":name,"type":"assets" if kind=="assets" else "inherit"}
              for name,kind in sorted(shape.items())]
    metadata={"main_module":"worker.mjs","keep_assets":True,"bindings":bindings,
              "compatibility_date":date,"compatibility_flags":flags,
              "annotations":{"workers/tag":tag}}
    routing={k:v for k,v in cfg["assets"].items() if k in ("run_worker_first","html_handling","not_found_handling","base_path")}
    metadata["assets"]={"config":routing}
    for key in ("limits","placement"):
        if key in cfg:metadata[key]=cfg[key]
    return metadata

def version_multipart(metadata,bundle):
    require(metadata.get("keep_assets") is True and set(metadata.get("assets",{}))<={"config"},
            "asset upload is forbidden in keep_assets mode")
    return _version_multipart(metadata,bundle)

def audited_assets_version_multipart(metadata,bundle):
    require("keep_assets" not in metadata and set(metadata.get("assets",{}))=={"config","jwt"}
            and valid_asset_token(metadata["assets"]["jwt"]),"invalid audited asset version metadata")
    return _version_multipart(metadata,bundle)

def _version_multipart(metadata,bundle):
    require(isinstance(bundle,bytes) and 0<len(bundle)<=10*1024*1024,"invalid Worker bundle")
    raw=json.dumps(metadata,separators=(",",":")).encode()
    boundary="canna-"+uuid.uuid4().hex
    require(boundary.encode() not in raw and boundary.encode() not in bundle,"multipart boundary collision")
    parts=[]
    for name,mime,data in (("metadata","application/json",raw),("worker.mjs","application/javascript+module",bundle)):
        disposition='Content-Disposition: form-data; name="'+name+'"'
        if name!="metadata":disposition+='; filename="'+name+'"'
        parts.append(("--"+boundary+"\r\n"+disposition+"\r\nContent-Type: "+mime+"\r\n\r\n").encode()+data+b"\r\n")
    return b"".join(parts)+("--"+boundary+"--\r\n").encode(),"multipart/form-data; boundary="+boundary

def verify_uploaded_resources(before,after,config,*,web_assets=False):
    """Keep exact resource equality; permit only approved routing serialization.

    Versions API can express explicitly configured `none` asset routing fields
    which were omitted in legacy runtime metadata. Only the audited web-assets
    path may accept this additive representation; bindings, all other runtime
    fields and independent version-API configuration checks remain exact.
    """
    require(isinstance(before,dict) and isinstance(after,dict),"missing Worker resources")
    require(before.get("bindings") is not None and before["bindings"]==after.get("bindings"),
            "Worker resource/runtime settings changed or unavailable: bindings")
    prior=before.get("script_runtime");candidate=after.get("script_runtime")
    require(isinstance(prior,dict) and isinstance(candidate,dict),
            "Worker resource/runtime settings changed or unavailable: script_runtime")
    if prior==candidate:return
    if web_assets:
        original=prior.get("assets");updated=candidate.get("assets");routing=config.get("assets",{})
        if isinstance(original,dict) and isinstance(updated,dict):
            expected=dict(original)
            for key in ("html_handling","not_found_handling"):
                if key not in original and routing.get(key)=="none":
                    expected[key]="none"
            if candidate=={**prior,"assets":expected}:return
    raise ValueError("Worker resource/runtime settings changed or unavailable: script_runtime")

def original_orphan_run(run_id,attempt_number,authorization,head):
    require(type(run_id) is int and run_id>0 and type(attempt_number) is int and attempt_number>0,
            "invalid orphan run identity")
    run=sync.api("actions/runs/"+str(run_id))
    original_head=run.get("head_sha","")
    require(run.get("path")==ATTEMPT_WORKFLOW and run.get("head_branch")=="main"
            and sync.COMMIT.fullmatch(original_head) and run.get("run_attempt")==attempt_number
            and run.get("status")=="completed" and run.get("conclusion")=="failure"
            and run.get("event") in ("push","workflow_dispatch")
            and run.get("repository",{}).get("full_name")==REPO and run.get("head_repository",{}).get("full_name")==REPO
            and sync.api("compare/"+authorization+"..."+original_head).get("status") in ("identical","ahead")
            and sync.api("compare/"+original_head+"..."+head).get("status") in ("identical","ahead"),
            "orphan is not a failed exact protected publisher run")
    # Original authorization and capsule must be the same exact bytes at its head.
    for path in (sync.AUTH_PATH,sync.CAPSULE_PATH):
        require(sync.raw(path,original_head)==sync.raw(path,authorization),"orphan original approval mismatch")
    jobs=sync.api("actions/runs/"+str(run_id)+"/attempts/"+str(attempt_number)+"/jobs?per_page=100")
    require(jobs.get("total_count",101)<=100,"orphan jobs enumeration incomplete")
    production=[j for j in jobs["jobs"] if j.get("name")=="production"]
    require(len(production)==1 and production[0].get("conclusion")=="failure","orphan production job not failed")
    steps={step.get("name"):step for step in production[0].get("steps",[])}
    failed=steps.get("Verify live provider and stage only new immutable R2 objects",{})
    require(failed.get("conclusion")=="failure" and all(steps.get(n,{}).get("conclusion")=="skipped" for n in
         ("Persist activation attempt BEFORE switching traffic","Persist pre-switch public recovery context",
          "Capture D1 rollback anchor before authority switch","Stage canonical metadata and relations in D1")),
          "original run may have crossed the activation boundary")
    artifacts=sync.api("actions/runs/"+str(run_id)+"/artifacts?per_page=100")
    require(artifacts.get("total_count",101)<=100 and not any(
        item.get("name") in {"cannainsider-activation-attempt-"+str(run_id)+"-"+str(attempt_number),
        recovery_context_name(run_id,attempt_number)} for item in artifacts["artifacts"]),
        "ordinary durable recovery exists; do not reconstruct")
    return original_head,failed["started_at"],failed["completed_at"]


def verify_provider_worker_module(details,version,expected_digest,*,expected_bundle=None):
    """GET returns actual module bytes; its content_sha256 field is optional.

    Cloudflare's documented GET Worker Version response includes name,
    content_type and content_base64. Do not confuse Terraform's optional
    computed digest with a required provider response field. The independent
    exact decoded-byte digest remains mandatory and proof also compares bytes.
    """
    require(sync.SHA.fullmatch(expected_digest or ""),"invalid expected Worker module digest")
    modules=details.get("modules")
    require(details.get("id")==version and details.get("main_module")=="worker.mjs"
            and isinstance(modules,list) and len(modules)==1 and isinstance(modules[0],dict),
            "orphan exact single Worker module unavailable")
    module=modules[0];encoded=module.get("content_base64");decoded=None
    if isinstance(encoded,str):
        try:decoded=base64.b64decode(encoded,validate=True)
        except (ValueError,UnicodeError):pass
    actual=sha(decoded) if decoded is not None else None
    provider=module.get("content_sha256")
    # Only bounded metadata and recognized hash values are emitted. Never
    # include provider response, raw module bytes, base64, or arbitrary values.
    known={"name","content_type","content_base64","content_file","content_sha256"}
    diag={"module_fields":sorted(known&module.keys()),"unknown_field_count":len(module.keys()-known),
          "name_exact":module.get("name")=="worker.mjs","mime_exact":module.get("content_type")=="application/javascript+module",
          "name_type":type(module.get("name")).__name__,"mime_type":type(module.get("content_type")).__name__,
          "base64_type":type(encoded).__name__,"base64_valid":decoded is not None,
          "decoded_size":len(decoded) if decoded is not None else None,
          "expected_sha256":expected_digest,"decoded_sha256":actual,
          "provider_sha256_present":"content_sha256" in module,
          "provider_sha256":provider if isinstance(provider,str) and sync.SHA.fullmatch(provider) else None,
          "provider_digest_type":type(provider).__name__}
    print("Worker module identity "+json.dumps(diag,separators=(",",":")),file=sys.stderr,flush=True)
    require(diag["name_exact"] and diag["mime_exact"] and decoded is not None,
            "orphan Worker bundle identity differs: module name, MIME or base64")
    require("content_sha256" not in module or provider==expected_digest,
            "orphan Worker bundle identity differs: supplied provider digest")
    require(actual==expected_digest,"orphan actual module bytes differ: decoded SHA-256")
    if expected_bundle is not None:
        require(decoded==expected_bundle,"orphan actual module bytes differ: exact byte comparison")
    return actual


def verify_orphan_candidate(anchor,active,latest,metadata,details,configuration,config,expected_bindings,bundle,tag,guard,window):
    """GET-only recovery. A familiar tag is never proof of uploaded bytes."""
    def bound(new):
        guard()
        require(active()==anchor and latest()==new,"foreign active or latest Worker")
    require(active()==anchor,"orphan anchor changed")
    new=latest()
    require(UUID.fullmatch(new) and new!=anchor,"no inactive orphan")
    bound(new)
    prior=metadata(anchor);candidate=metadata(new)
    require(prior.get("id")==anchor and candidate.get("id")==new
            and candidate.get("annotations",{}).get("workers/tag")==tag,"orphan provider identity or tag mismatch")
    verify_uploaded_resources(prior.get("resources",{}),candidate.get("resources",{}),config)
    old=details(anchor);uploaded=details(new)
    require(old.get("id")==anchor and uploaded.get("id")==new and type(old.get("number")) is int
            and uploaded.get("number")==old["number"]+1,"orphan is not sole immediate successor")
    def stamp(value):return datetime.datetime.fromisoformat(value.replace("Z","+00:00"))
    require(stamp(window[0])<=stamp(uploaded["created_on"])<=stamp(window[1]),"orphan creation outside original failed step")
    verify_provider_worker_module(uploaded,new,sha(bundle),expected_bundle=bundle)
    for v in (anchor,new):
        current,bindings=configuration(v)
        require(current==config,"orphan Worker configuration changed")
        sync.capsule_contract.verify_bindings(expected_bindings,bindings)
    bound(new)
    return new


def verify_orphan_d1(query,live_revisions,prior,target):
    require(sync.COMMIT.fullmatch(prior) and sync.COMMIT.fullmatch(target) and prior!=target,
            "invalid orphan D1 anchor")
    require(query("SELECT revision FROM runtime_pointer WHERE singleton=1")==[{"revision":prior}],
            "orphan D1 pointer changed")
    require(list(live_revisions())==[prior for _ in sync.HOSTS],"orphan prior live revision changed")
    require(not query("SELECT revision FROM runtime_release WHERE revision='"+target+"'"),
            "orphan D1 target already staged")
    return True


def orphan_snapshot_for_manifest(query,receipt):
    """Authenticated D1 snapshot for proving the orphan bytes, never public readback."""
    rows=query("SELECT r.revision,r.authorization_sha,r.manifest_sha256,r.snapshot_sha256,r.canonical_json,r.slalom_json,r.document_count FROM runtime_pointer p JOIN runtime_release r ON r.revision=p.revision WHERE p.singleton=1")
    require(len(rows)==1,"orphan D1 active snapshot unavailable")
    r=rows[0]
    require(r["revision"]==receipt["target_sha"] and r["authorization_sha"]==receipt["authorization_sha"]
            and r["manifest_sha256"]==receipt["manifest_sha256"] and sync.SHA.fullmatch(r["snapshot_sha256"]),
            "orphan D1 snapshot receipt mismatch")
    cbytes=r["canonical_json"].encode();sbytes=r["slalom_json"].encode()
    require(sha(cbytes+b"\x00"+sbytes)==r["snapshot_sha256"],"orphan D1 snapshot content digest mismatch")
    canonical=json.loads(cbytes);slalom=json.loads(sbytes)
    docs=sync.by_id(canonical)
    require(len(docs)==r["document_count"] and all(h["registry_count"]==len(docs) for h in receipt["hosts"])
            and isinstance(slalom.get("rows"),list),"orphan D1 snapshot count mismatch")
    # Minimal identity projection used exclusively by the original deterministic
    # manifest planner. It does not assert availability of any public endpoint.
    identities=[];paths=set()
    for id,d in docs.items():
        p=d.get("public") or {};pdf=p.get("pdf");h=p.get("sha256")
        require(sync.ID.fullmatch(id) and (h is None or sync.SHA.fullmatch(h)),"orphan D1 document identity")
        if pdf:
            require(sync.PATH.fullmatch(pdf) and pdf not in paths and sync.SHA.fullmatch(h or ""),"orphan D1 public PDF identity")
            paths.add(pdf)
        identities.append({"id":id,"pdf":"/"+pdf if pdf else None,"sha256":h if pdf else None})
    return r["snapshot_sha256"],canonical,{"documents":identities,"counts":{"total":len(identities)}}


def verify_orphan_public_anchor(version,proof):
    require(proof["prior_worker_version"]==version,"orphan public version anchor mismatch")
    for host in sync.HOSTS:
        raw,_=read_public(host,"/api/release",version)
        row=json.loads(raw)
        require(row.get("version")==version and row.get("runtime_revision")==proof["prior_release_sha"]
            and row.get("runtime_snapshot_sha256")==proof["snapshot_sha256"] and row.get("scope")=="d1-authoritative",
            "orphan public D1 anchor changed")
    return version


def read_orphan_proof(run_id,authorization,original_run,original_attempt,head):
    require(type(run_id) is int and run_id>0,"exact independent orphan proof run required")
    run=sync.run_checked(run_id,ATTEMPT_WORKFLOW)
    require(run.get("event")=="workflow_dispatch" and sync.COMMIT.fullmatch(run.get("head_sha",""))
        and sync.api("compare/"+run["head_sha"]+"..."+head).get("status") in ("identical","ahead"),
        "orphan proof workflow provenance")
    jobs=sync.api("actions/runs/"+str(run_id)+"/jobs?per_page=100")
    require(jobs.get("total_count",101)<=100 and len([j for j in jobs["jobs"] if j.get("name")=="prove-orphan"
        and j.get("conclusion")=="success"])==1,"orphan read-only proof job not successful")
    proof=json.loads(sync.trusted_artifact(run_id,"cannainsider-orphan-proof","orphan-proof.json"))
    require(set(proof)-{"editorial_overlay_sha256"}=={"status","original_run","original_attempt","original_head","authorization_sha","target_sha",
          "prior_worker_version","new_version","prior_release_sha","snapshot_sha256","manifest_sha256","module_sha256","capsule_sha256","config_sha256","prior_receipt_run","r2_readback"}
        and ("editorial_overlay_sha256" not in proof or sync.SHA.fullmatch(proof["editorial_overlay_sha256"] or ""))
        and proof["status"]=="orphan_verified_inactive_read_only" and proof["original_run"]==original_run
        and proof["original_attempt"]==original_attempt and proof["authorization_sha"]==authorization
        and all(sync.COMMIT.fullmatch(proof[k]) for k in ("original_head","authorization_sha","target_sha","prior_release_sha"))
        and all(sync.SHA.fullmatch(proof[k]) for k in ("snapshot_sha256","manifest_sha256","module_sha256","capsule_sha256","config_sha256"))
        and UUID.fullmatch(proof["prior_worker_version"]) and UUID.fullmatch(proof["new_version"])
        and proof["prior_worker_version"]!=proof["new_version"] and type(proof["prior_receipt_run"]) is int
        and proof["prior_receipt_run"]>0 and isinstance(proof["r2_readback"],list) and proof["r2_readback"],
        "orphan proof artifact identity")
    return proof


def prove_orphan(args):
    """Dedicated no-write phase; no expensive public registry endpoints required."""
    require(os.environ.get("GITHUB_EVENT_NAME")=="workflow_dispatch" and os.environ.get("GITHUB_ACTIONS")=="true"
        and os.environ.get("GITHUB_REF")=="refs/heads/main" and os.environ.get("GITHUB_REPOSITORY")==REPO,
        "orphan proof requires protected manual invocation")
    require(all((args.authorization_ref,args.orphan_run,args.orphan_attempt,args.prior_receipt_run,args.capsule,
                 args.checkout,args.config,args.wrangler,args.expected_bindings,args.prior_manifest_ref,args.orphan_proof_output)),
        "orphan proof exact inputs required")
    head=sync.branch("main");require(head==os.environ.get("GITHUB_SHA"),"orphan proof main moved")
    raw=args.capsule.read_bytes();auth=args.authorization_ref
    cap=sync.verify_recovery_approval(auth,raw,head)
    require(cap["documents"] and not cap.get("web_assets"),"orphan proof only exact document append")
    target=sync.direct_revision(auth);require(sync.COMMIT.fullmatch(target or ""),"missing existing immutable target")
    prior=sync.receipt_for(args.prior_receipt_run)
    anchor=cap["prior_worker_version"]
    require(prior["runtime_version"]==anchor and prior["target_sha"]==cap["prior_release_sha"],"orphan prior receipt exact anchor")
    original_head,start,finish=original_orphan_run(args.orphan_run,args.orphan_attempt,auth,head)
    cfg=load(args.config);check_config(cfg,keep_assets=True);expected=load(args.expected_bindings)
    account=os.environ.get("CLOUDFLARE_ACCOUNT_ID");token=os.environ.get("CLOUDFLARE_API_TOKEN")
    worker_id=os.environ.get("CANNAINSIDER_WORKER_ID");zone_id=os.environ.get("CANNAINSIDER_ZONE_ID")
    env=dict(os.environ,WRANGLER_SEND_METRICS="false");env.pop("CLOUDFLARE_D1_API_TOKEN",None)
    def wr(*cmd):return json.loads(cli(["node",args.wrangler.resolve(),*cmd,"--name",WORKER],cwd=args.checkout.resolve(),env=env))
    def active():return parse_active(wr("deployments","status","--json"))
    def latest():
        rows=cf_version_api(account,token,"GET","?per_page=1").get("items",[])
        require(len(rows)==1 and UUID.fullmatch(rows[0].get("id","")),"orphan latest provider identity")
        return rows[0]["id"]
    prefix="/accounts/"+account+"/workers/workers/"+worker_id
    def details(v,modules=False):return cf_read(account,token,prefix+"/versions/"+v+("?include=modules" if modules else ""))
    def configuration(v):return sanitize_live_config(cf_read(account,token,prefix),details(v),
                    cf_read(account,token,"/zones/"+zone_id+"/workers/routes"),v)
    def q(sql):
        require(sql.startswith("SELECT ") and ";" not in sql,"orphan proof D1 read-only invariant")
        return cf_d1_query(account,os.environ.get("CLOUDFLARE_D1_API_TOKEN"),cfg["d1_databases"][0]["database_id"],sql)
    snapshot,c,u=orphan_snapshot_for_manifest(q,prior)
    def guard():
        sync.direct_guard(auth,target,recovery_head=head)
        require(active()==anchor,"orphan active changed")
        require(q("SELECT revision FROM runtime_pointer WHERE singleton=1")==[{"revision":prior["target_sha"]}]
            and q("SELECT snapshot_sha256 FROM runtime_release WHERE revision='"+prior["target_sha"]+"'")==[{"snapshot_sha256":snapshot}]
            and not q("SELECT revision FROM runtime_release WHERE revision='"+target+"'"),"orphan D1 state changed")
    guard()
    cap2,rr,checked,status,expected_target,base,entries,_=sync.direct_inputs(auth,raw,args.prior_receipt_run,
        recovery_head=head,validated_snapshot=(anchor,c,u))
    require(cap2==cap and rr==args.prior_receipt_run and checked==prior and status=="prepared",
            "orphan exact append plan differs")
    sync.verify_direct_revision(auth,target,prior["target_sha"],base,entries,recovery_head=head)
    prior_bytes=sync.prior_manifest_bytes(rr,prior,args.prior_manifest_ref)
    anchor_meta=wr("versions","view",anchor,"--json")
    require(anchor_meta.get("id")==anchor and anchor_meta.get("annotations",{}).get("workers/tag")==version_tag(prior_bytes),"orphan active prior manifest tag mismatch")
    prior_registry=sync.json_raw("data/documents-2026.json",prior["target_sha"])
    manifest,added,pending,deferred,already=sync.capsule_plan(raw,sync.raw(sync.AUTH_PATH,auth),prior_registry,expected_target,
        json.loads(prior_bytes),sync.json_raw("cannainsider3/archive-registry-baseline.json",BOOT_CODE),c,u,target,cap["source_sha"],args.orphan_run)
    require(not deferred and not already and added+pending,"orphan manifest exact append unavailable")
    candidate=(json.dumps(manifest,ensure_ascii=False,indent=2)+"\n").encode()
    tree=sync.release_tree(target);payload={}
    for m in added+pending:
        d=m["canonical"]["public"];data=sync.git_blob(d["pdf"],tree)
        require(data.startswith(b"%PDF-") and data==sync.git_blob("web/"+d["pdf"],tree),"orphan PDF source aliases differ")
        payload[d["sha256"]]=data
    retained=sync.verify_existing_objects(added+pending,payload)
    overlay,editorial_data=verified_orphan_editorial(prior,anchor,active,lambda v:details(v,True))
    bundle=build_original_worker(args.checkout.resolve(),args.wrangler.resolve(),cfg,candidate,prior["code_commit"],original_head,editorial_module=editorial_data)
    new=verify_orphan_candidate(anchor,active,latest,lambda v:wr("versions","view",v,"--json"),lambda v:details(v,v!=anchor),
          configuration,cfg,expected,bundle,version_tag(candidate),guard,(start,finish))
    guard()
    proof={"status":"orphan_verified_inactive_read_only","original_run":args.orphan_run,"original_attempt":args.orphan_attempt,
       "original_head":original_head,"authorization_sha":auth,"target_sha":target,"prior_worker_version":anchor,"new_version":new,
       "prior_release_sha":prior["target_sha"],"snapshot_sha256":snapshot,"manifest_sha256":sha(candidate),"module_sha256":sha(bundle),
       "capsule_sha256":sha(raw),"config_sha256":sha(args.config.read_bytes()),"prior_receipt_run":rr,"r2_readback":retained}
    if overlay:proof["editorial_overlay_sha256"]=sync.snapshot_digest(overlay)
    with args.orphan_proof_output.open("x",encoding="utf-8") as f:json.dump(proof,f,separators=(",",":"))
    print(proof["status"],proof["new_version"],proof["module_sha256"])


def ensure_original_worker_commit(repo,commit):
    """Materialize only the upstream commit already authenticated by the caller."""
    require(isinstance(commit,str) and sync.COMMIT.fullmatch(commit),"invalid original Worker producer commit")
    cmd=["git","-C",str(repo)]
    ref=commit+"^{commit}"
    found=subprocess.run([*cmd,"cat-file","-e",ref],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    if found.returncode!=0:
        origin=cli([*cmd,"remote","get-url","origin"]).decode().strip()
        require(origin in ("https://github.com/"+REPO,"https://github.com/"+REPO+".git","git@github.com:"+REPO+".git"),
                "unexpected original Worker repository origin")
        cli([*cmd,"fetch","--no-tags","--no-recurse-submodules","--depth=1","origin",commit])
    require(cli([*cmd,"rev-parse","--verify",ref]).decode().strip()==commit,"original Worker producer commit differs")


def build_original_worker(repo,wrangler,cfg,candidate,code_commit,original_head,*,editorial_module=None):
    """The old protected implementation owns overlays; never reconstruct from new main."""
    require(code_commit in (BOOT_CODE,sync.SLALOM_CODE),"unapproved runtime source")
    ensure_original_worker_commit(repo,original_head)
    if code_commit!=original_head:
        # The authenticated producer opens another worktree on this already
        # allowlisted runtime commit. Its object is also not in a shallow clone.
        ensure_original_worker_commit(repo,code_commit)
    with tempfile.TemporaryDirectory(prefix="canna-original-orphan-") as directory:
        work=Path(directory)/"original"
        cli(["git","-C",repo,"worktree","add","--detach",work,original_head])
        try:
            require(cli(["git","-C",work,"rev-parse","HEAD"]).decode().strip()==original_head
                and not cli(["git","-C",work,"status","--porcelain","--untracked-files=all"]),"original worker checkout not exact")
            require((work/"cannainsider3/wrangler.production.json").read_bytes()==
                 (HERE/"wrangler.production.json").read_bytes() and
                 (work/"cannainsider3/production-bindings.json").read_bytes()==
                 (HERE/"production-bindings.json").read_bytes(),"orphan configuration files changed")
            spec=importlib.util.spec_from_file_location("original_activation",work/"cannainsider3/activate-public-mirror.py")
            original=importlib.util.module_from_spec(spec);spec.loader.exec_module(original)
            kw={"editorial_module":editorial_module} if editorial_module is not None else {}
            return original.build_keep_assets_bundle(repo,wrangler,cfg,candidate,code_commit,**kw)
        finally:cli(["git","-C",repo,"worktree","remove","--force",work])

def upload_keep_assets(anchor,active,latest,metadata,upload,config,expected_bindings,bundle,tag,guard):
    """Create an inactive version. Refuse drift before and after the upload."""
    return upload_strict_version(anchor,active,latest,metadata,upload,config,expected_bindings,bundle,tag,guard)

def upload_strict_version(anchor,active,latest,metadata,upload,config,expected_bindings,bundle,tag,guard,
                          *,asset_directory=None,asset_session=None,asset_bucket=None,configuration=None,post_upload_guard=None,
                          superseded=None,verify_superseded=None,post_ack=None):
    """One strict Versions API path for both modes, never a deployment."""
    require((superseded is None and verify_superseded is None and post_ack is None) or
            (UUID.fullmatch(superseded or "") and superseded!=anchor and callable(verify_superseded)
             and callable(post_ack) and asset_directory is None and configuration is not None),"invalid explicit optimized supersede")
    expected_latest=superseded or anchor
    def unchanged():
        guard()
        require(active()==anchor and latest()==expected_latest,"active version is not latest upload; reconcile first")
        if configuration is not None:
            current,bindings=configuration(anchor)
            require(current==config,"approved production configuration changed")
            sync.capsule_contract.verify_bindings(expected_bindings,bindings)
            require(active()==anchor and latest()==expected_latest,"provider version changed during configuration check")
        if superseded:verify_superseded()
    unchanged()
    previous=metadata(anchor)
    require(previous.get("id")==anchor,"prior provider version identity")
    resources=previous.get("resources",{})
    require(resources.get("script_runtime") is not None,"missing provider runtime metadata")
    meta=keep_assets_metadata(config,resources.get("bindings"),expected_bindings,tag)
    if asset_directory is None:
        require(asset_session is None and asset_bucket is None,"unexpected asset transport")
        body,ctype=version_multipart(meta,bundle)
    else:
        require(asset_session is not None and asset_bucket is not None and configuration is not None,
                "missing verified web asset transport")
        completion=upload_asset_inventory(asset_directory,asset_session,asset_bucket,unchanged)
        del meta["keep_assets"]
        meta["assets"]["jwt"]=completion
        body,ctype=audited_assets_version_multipart(meta,bundle)
    unchanged()
    result=upload(body,ctype)
    new=result.get("id","")
    require(UUID.fullmatch(new) and new not in (anchor,expected_latest),"new version identity unavailable; do not retry")
    if post_ack:post_ack(new)  # Provider acknowledged UUID; NOT an authenticated activation attempt.
    uploaded=metadata(new)
    require(uploaded.get("id")==new and uploaded.get("annotations",{}).get("workers/tag")==tag,
            "uploaded version identity mismatch")
    verify_uploaded_resources(resources,uploaded.get("resources",{}),config,
                              web_assets=asset_directory is not None)
    if configuration is not None:
        for version in (anchor,new):
            current,bindings=configuration(version)
            require(current==config,"candidate asset routing or resource IDs changed")
            sync.capsule_contract.verify_bindings(expected_bindings,bindings)
    (post_upload_guard or guard)()
    require(active()==anchor and latest()==new,"provider changed during upload; no deployment")
    return new

def read_optimized_intent(run_id,attempt_number,head):
    require(str(run_id)==os.environ.get("GITHUB_RUN_ID") and str(attempt_number)==os.environ.get("GITHUB_RUN_ATTEMPT")
            and head==os.environ.get("GITHUB_SHA"),"optimized intent must belong to same protected transaction")
    raw=sync.trusted_artifact(run_id,"cannainsider-optimized-intent-"+str(attempt_number),"optimized-intent.json",16*1024*1024)
    record=json.loads(raw)
    require(set(record)-{"editorial_overlay_sha256"}=={"status","run_id","attempt","head","proof_run","authorization_sha","prior_worker_version",
            "superseded_version","superseded_module_sha256","target_sha","manifest_sha256","config_sha256","capsule_sha256",
            "module_sha256","snapshot_sha256","probes","slalom"}
        and ("editorial_overlay_sha256" not in record or sync.SHA.fullmatch(record["editorial_overlay_sha256"] or ""))
        and record["status"]=="optimized_worker_upload_intent" and record["run_id"]==run_id
        and record["attempt"]==attempt_number and record["head"]==head
        and all(sync.SHA.fullmatch(record[k]) for k in ("superseded_module_sha256","manifest_sha256","config_sha256","capsule_sha256","module_sha256","snapshot_sha256"))
        and record["module_sha256"]!=record["superseded_module_sha256"],"optimized upload intent identity")
    return raw,record


def verify_proven_inactive(anchor,proof,active,latest,metadata,details,configuration,config,expected_bindings):
    """The independent #291 proof is the original exact byte attestation.
    Re-read its immutable module digest and provider config, without a rebuild.
    """
    old=proof["new_version"]
    require(proof["prior_worker_version"]==anchor and active()==anchor and latest()==old,
            "optimized supersede active/latest mismatch")
    prior=metadata(anchor);orphan=metadata(old)
    require(prior.get("id")==anchor and orphan.get("id")==old and orphan.get("annotations",{}).get("workers/tag")==
            "mirror-"+proof["manifest_sha256"][:40],"optimized superseded identity mismatch")
    verify_uploaded_resources(prior.get("resources",{}),orphan.get("resources",{}),config)
    old_detail=details(anchor,False);current=details(old,True)
    require(type(old_detail.get("number")) is int and current.get("number")==old_detail["number"]+1,
            "optimized original not sole inactive successor")
    verify_provider_worker_module(current,old,proof["module_sha256"])
    for version in (anchor,old):
        cfg,b=configuration(version);require(cfg==config,"optimized original configuration changed")
        sync.capsule_contract.verify_bindings(expected_bindings,b)
    require(active()==anchor and latest()==old,"optimized supersede state changed")
    return current["number"]


def read_single_worker_bundle(dest, *, entry="versioned-preview-worker.mjs"):
    """Read only the exact configured module, never its Wrangler sidecars."""
    require(entry in ("versioned-preview-worker.mjs","versioned-editorial-worker.mjs"),
            "unexpected Worker entry")
    files=list(dest.rglob("*"))
    require(not dest.is_symlink() and not any(p.is_symlink() for p in files),
            "unexpected symlink in Worker bundle")
    # --outdir uses the exact configured entry basename and esbuild's .js
    # extension. Only its own optional root sourcemap may be ignored.
    module=dest/(entry.removesuffix(".mjs")+".js")
    auxiliary={dest/"README.md",module.with_suffix(".js.map")}
    require(all(p.is_file() for p in files if p in auxiliary),
            "unexpected non-file Worker auxiliary")
    modules=[p for p in files if p.is_file() and p not in auxiliary]
    require(modules==[module],"bundle not a single ES module: "+", ".join(sorted(str(p.relative_to(dest)) for p in modules)))
    bundle=modules[0].read_bytes()
    require(bool(bundle),"empty Worker module")
    return bundle

def install_registry_projection(work):
    """Install the reviewed registry identity and projection contract."""
    source = Path(__file__).resolve().parent
    target = work / "cannainsider3"
    for name in (
        "runtime-registry-contract.mjs",
        "runtime-registry-contract.test.mjs",
        "runtime-authority-integration.test.mjs",
    ):
        raw = (source / name).read_bytes()
        require(bool(raw), "empty registry contract")
        require(not (target / name).exists(), "unexpected registry contract")
        (target / name).write_bytes(raw)

def install_unified_registry_authority(work):
    """Project public registry membership from the active D1 snapshot."""
    worker = work / "cannainsider3/unified-preview-worker.mjs"
    text = worker.read_text()

    old = "async function load(env){"
    new = "async function loadTransport(env){"
    require(text.count(old) == 1, "transport boundary changed")
    text = text.replace(old, new)

    old = "async function loadRepairedCanonical(env,url,reg){"
    new = """async function load(env){
 const transport=await loadTransport(env);
 const q=await env.DB.prepare('SELECT r.canonical_json FROM runtime_pointer p JOIN runtime_release r ON r.revision=p.revision WHERE p.singleton=1').all();
 if(!Array.isArray(q.results)||q.results.length!==1)throw Error('Runtime release unavailable');
 const canonical=JSON.parse(q.results[0].canonical_json);
 return projectRuntimeRegistry(canonical,transport);
}
async function loadRepairedCanonical(env,url,reg){"""
    require(text.count(old) == 1, "canonical boundary changed")
    text = text.replace(old, new)

    text = "import {projectRuntimeRegistry,assertRegistryIdentity} from './runtime-registry-contract.mjs';\n" + text
    old = "const method=request.method,url=new URL(request.url);"
    new = """const method=request.method,url=new URL(request.url);
 const originalDB=env.DB;
 const snapshots=new Map();
 const db={prepare(sql){
   if(!sql.includes('FROM runtime_pointer p JOIN runtime_release r'))return originalDB.prepare(sql);
   return {all:async()=>{
     const key='active-runtime-release';
     if(!snapshots.has(key)){
       snapshots.set(key,originalDB.prepare(
         'SELECT r.revision,r.snapshot_sha256,r.canonical_json,r.slalom_json,r.document_count FROM runtime_pointer p JOIN runtime_release r ON r.revision=p.revision WHERE p.singleton=1'
       ).all());
     }
     return snapshots.get(key);
   }};
 }};
 env={...env,DB:db};"""
    require(text.count(old)==1,"request scope boundary changed")
    text=text.replace(old,new)
    mirror_changes = (
        (
            "const seen=new Set(),newRows=[];",
            "const seen=new Set(),newRows=[],nativeMirrorIds=[];",
        ),
        (
            "continue; // retain historical titles, metadata and evidence classification",
            "nativeMirrorIds.push(n.id);continue; // retain historical titles, metadata and evidence classification",
        ),
        (
            "documents:docs,counts:{total:docs.length,archive:base.documents.length",
            "documents:docs,native_mirror_ids:nativeMirrorIds,counts:{total:docs.length,archive:base.documents.length",
        ),
    )
    for before, after in mirror_changes:
        require(text.count(before) == 1, "native mirror identity boundary changed")
        text = text.replace(before, after)

    # Active D1 release membership and immutable, receipt-verified manifest
    # identity are authoritative for metadata. Do not fetch every historic R2
    # PDF for every registry GET; each PDF route still validates exact bytes.
    mirror_changes = (
        ("import {availableMirrors,mergeLegacyMirrors,findMirror,serveLegacyMirror}",
         "import {mirrors,mergeLegacyMirrors,findMirror,serveLegacyMirror}"),
        ("mergeLegacyMirrors(await loadNative(env),await availableMirrors(env),archivePaths)",
         "mergeLegacyMirrors(await loadNative(env),mirrors,archivePaths)"),
    )
    for before, after in mirror_changes:
        require(text.count(before)==1,"registry mirror read boundary changed")
        text=text.replace(before,after)

    worker.write_text(text)

def install_d1_runtime_authority(work):
    """Make the reviewed legacy runtime consume the single active D1 release snapshot."""
    canonical=work/"cannainsider3/canonical-live.mjs"
    text=canonical.read_text()
    old="""export async function loadCanonical(env,origin,unified){
 const read=async p=>{const r=await env.ASSETS.fetch(new Request(new URL(p,origin)));if(!r.ok)throw Error('Frozen data unavailable');return r.json();};
 const [base,inst,q]=await Promise.all([read('/data/documents-2026.json'),read('/data/institutions.json'),readNativeMetadata(env.DB)]);
 return {canonical:projectCanonical(base,unified,q.results,inst.institutions),institutions:inst.institutions};
}"""
    new="""export async function loadCanonical(env,origin,unified){
 const q=await env.DB.prepare('SELECT r.canonical_json FROM runtime_pointer p JOIN runtime_release r ON r.revision=p.revision WHERE p.singleton=1').all();
 if(!Array.isArray(q.results)||q.results.length!==1)throw Error('Canonical D1 release unavailable');
 const canonical=JSON.parse(q.results[0].canonical_json);
 if(!Array.isArray(canonical?.documents))throw Error('Canonical D1 release invalid');
 const r=await env.ASSETS.fetch(new Request(new URL('/data/institutions.json',origin)));
 if(!r.ok)throw Error('Institution dictionary unavailable');
 const inst=await r.json();
 return {canonical,institutions:inst.institutions};
}"""
    require(text.count(old)==1,"canonical runtime patch boundary changed")
    canonical.write_text(text.replace(old,new))
    slalom=work/"cannainsider3/native-slalom.mjs";text=slalom.read_text()
    start=text.index("export async function loadSlalom(env,origin){")
    end=text.index("\nfunction row(",start)
    require(start>=0 and end>start,"Slalom runtime patch boundary changed")
    new="""export async function loadSlalom(env,origin){
 const q=await env.DB.prepare('SELECT r.slalom_json FROM runtime_pointer p JOIN runtime_release r ON r.revision=p.revision WHERE p.singleton=1').all();
 if(!Array.isArray(q.results)||q.results.length!==1)throw Error('Slalom D1 release unavailable');
 const state=JSON.parse(q.results[0].slalom_json);
 if(!Array.isArray(state?.rows))throw Error('Slalom D1 release invalid');
 return state;
}"""
    slalom.write_text(text[:start]+new+text[end:])
    entry=work/"cannainsider3/versioned-preview-worker.mjs";text=entry.read_text()
    old="return new Response(request.method==='HEAD'?null:JSON.stringify({version:valid?version:null,scope:'migration-preview'}),{status:valid?200:503,headers:h});"
    new="""const q=valid?await env.DB.prepare('SELECT r.revision,r.snapshot_sha256 FROM runtime_pointer p JOIN runtime_release r ON r.revision=p.revision WHERE p.singleton=1').all():{results:[]};
   const state=Array.isArray(q.results)&&q.results.length===1?q.results[0]:null;
   return new Response(request.method==='HEAD'?null:JSON.stringify({version:valid?version:null,runtime_revision:state?.revision??null,runtime_snapshot_sha256:state?.snapshot_sha256??null,scope:'d1-authoritative'}),{status:valid&&state?200:503,headers:h});"""
    require(text.count(old)==1,"release identity patch boundary changed")
    entry.write_text(text.replace(old,new))
    # Reviewed runtime tests predate the D1-authoritative release snapshot.
    # Adapt only their fake DB bindings; production remains fail-closed on D1.
    unified=work/"cannainsider3/unified-preview-worker.test.mjs";text=unified.read_text()
    env_marker="const env=(failDb=false)=>"
    env_at=text.find(env_marker)
    env_end=text.find(";\ntest('new API",env_at)
    require(env_at>=0 and env_end>env_at,"unified D1 test fixture boundary changed")
    old_env=text[env_at:env_end+1]
    require("q.includes('native_document_metadata')?[]:[fresh]" in old_env,"unified DB fixture shape changed")
    canonical="const canonical=()=>({documents:[...baseline.documents.map(d=>({id:d.id,user_title:d.title_cs,title_en:d.title_en,issue_date:d.date,submission_side:d.side,document_type:d.document_type,public:{pdf:d.pdf?.slice(1)??null,sha256:d.pdf?d.sha256:(d.registry_sha256??null)}})),{id:fresh.id,user_title:fresh.title_cs,title_en:fresh.title_en,issue_date:null,received_date:null,timeline_date:fresh.timeline_date,institution_id:null,reference:null,case_ids:[],document_type:'other',topics:[],public:{html:null,pdf:fresh.url_path.slice(1),sha256:fresh.sha256,verification_status:'native_publication_registry'},relations:[],submission_side:'unclassified',submission_side_basis:'metadata_not_available',publication_origin:'fastpublish'}]});\n"
    new_env=old_env.replace("if(failDb)throw Error('down');return {results:q.includes('native_document_metadata')?[]:[fresh]};","if(failDb)throw Error('down');if(q.includes('FROM runtime_pointer'))return {results:[{canonical_json:JSON.stringify(canonical()),slalom_json:JSON.stringify({schema_version:'1.0',filings:0,rows:[],native_new_rows:0,native_row_ids:[]}),document_count:canonical().documents.length}]};return {results:q.includes('native_document_metadata')?[]:[fresh]};")
    require(new_env!=old_env,"unified D1 fixture patch not applied")
    text=text[:env_at]+canonical+new_env+text[env_end+1:]
    slalom_marker="e.DB.prepare=q=>({all:async()=>{\n   if(q.includes('JOIN native_filing_recipients'))return {results:[n]};"
    code=cli(["git","-C",work,"rev-parse","HEAD"]).decode().strip()
    require(code in (BOOT_CODE,sync.SLALOM_CODE),"unknown fixture source")
    require(text.count(slalom_marker)==(1 if code==sync.SLALOM_CODE else 0),"Slalom D1 test fixture boundary changed")
    slalom_replacement="e.DB.prepare=q=>({all:async()=>{\n   if(q.includes('FROM runtime_pointer'))return {results:[{canonical_json:JSON.stringify(canonical()),slalom_json:JSON.stringify({schema_version:'1.0',filings:2,rows:[{id:fresh.id+'--CZ-X',document_id:fresh.id,archive_number:2,number:2,recipient_order:0,date:fresh.timeline_date,recipient_id:'CZ-X',recipient_cs:'Soud',recipient_en:'Court',role:'primary',reference:'Ref',subject_cs:fresh.title_cs,subject_en:fresh.title_en,pdf:fresh.url_path.slice(1),pdf_sha256:fresh.sha256,pdf_kind:'reviewed_public_copy'},old],native_new_rows:1,native_row_ids:[fresh.id+'--CZ-X']})}]};\n   if(q.includes('JOIN native_filing_recipients'))return {results:[n]};"
    unified.write_text(text.replace(slalom_marker,slalom_replacement))
    versioned=work/"cannainsider3/versioned-preview-worker.test.mjs";text=versioned.read_text()
    old_version="const env={CF_VERSION_METADATA:{id:v}};"
    new_version="const env={CF_VERSION_METADATA:{id:v},DB:{prepare:()=>({all:async()=>({results:[{revision:'c'.repeat(40),snapshot_sha256:'d'.repeat(64)}]})})}};"
    require(text.count(old_version)==1,"release identity D1 test fixture boundary changed")
    versioned.write_text(text.replace(old_version,new_version))

# These modules are reviewed in the protected main implementation. The
# immutable old runtime remains the base of the single existing Publisher.
THEMATIC_MODULES = {
    "cannainsider3/runtime-godot.mjs",
    "cannainsider3/runtime-justice-slalom-projection.mjs",
    "cannainsider3/runtime-live-slalom-projection.mjs",
    "cannainsider3/runtime-thematic.test.mjs",
}

def install_live_thematic_views(work, code_commit, *, date_runtime=False, final_search=False):
    """Overlay only the current read-only thematic renderer; no D1/storage writes."""
    # The older pre-Slalom boot anchor is intentionally not promoted implicitly.
    if code_commit != sync.SLALOM_CODE:
        return set()
    for rel in THEMATIC_MODULES:
        raw = (HERE / Path(rel).name).read_bytes()
        if rel=="cannainsider3/runtime-godot.mjs" and not date_runtime:
            # Date-aware source must not accidentally change the rebuilt predecessor.
            ref="4ac99b23ca3e5da30d092742c501b04828efeb7b"
            expected="54962d96388ed5892596bbf5b8917839f294ff19"
            if hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest()!=expected:
                if subprocess.run(["git","-C",str(work),"cat-file","-e",ref+"^{commit}"],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL).returncode:
                    cli(["git","-C",work,"fetch","--no-tags","--depth=1","origin",ref])
                require(cli(["git","-C",work,"rev-parse",ref+":"+rel]).decode().strip()==expected,"historical Godot renderer blob differs")
                raw=cli(["git","-C",work,"show",ref+":"+rel])
        if final_search and rel in ("cannainsider3/runtime-godot.mjs","cannainsider3/runtime-thematic.test.mjs"):
            require(date_runtime,"final search needs exact date-aware predecessor")
            raw=final_search_runtime_variant(Path(rel).name)
        require(bool(raw) and not (work / rel).exists(), "unexpected thematic runtime source")
        (work / rel).write_bytes(raw)
    worker = work / "cannainsider3/unified-preview-worker.mjs"
    text = worker.read_text()
    replacements = (
        ("import {loadCanonical,godotAdditions,attachGodot,correctArchiveRegistryRow,attachPublishedAttachments} from './canonical-live.mjs';",
         "import {loadCanonical,correctArchiveRegistryRow,attachPublishedAttachments} from './canonical-live.mjs';\nimport {attachLiveGodot,godotUnavailable,canonicalForUnrenderedAttachments,attachExplicitLiveAnnexes,attachmentsUnavailable} from './runtime-godot.mjs';"),
        ("import {projectLiveSlalom,attachProjectedSlalom} from './live-slalom-projection.mjs';",
         "import {projectLiveSlalom,attachProjectedSlalom} from './runtime-live-slalom-projection.mjs';"),
        ("try{const {canonical,institutions}=await context;html=attachPublishedAttachments(attachGodot(original,godotAdditions(canonical,institutions),lang),canonical,lang);}",
         "try{const {registry,canonical,institutions}=await context;html=attachLiveGodot(original,canonical,registry,institutions,lang);try{html=attachExplicitLiveAnnexes(attachPublishedAttachments(html,canonicalForUnrenderedAttachments(html,canonical),lang),canonical,registry,lang);}catch(e){console.warn('attachment_projection_unavailable',e?.name||'Error');html=attachmentsUnavailable(html,lang);}}"),
        ("catch(e){console.warn('article_registry_unavailable',e?.name||'Error');}",
         "catch(e){console.warn('article_registry_unavailable',e?.name||'Error');html=godotUnavailable(original,lang);}"),
        ("if(original.includes('<!-- STATE-LOVE-HOME:BEGIN -->')){try{html=attachGodot(html,godotAdditions(canonical,institutions),lang);}catch(e){console.warn('native_godot_unavailable',e?.name||'Error');}}",
         "if(original.includes('<!-- STATE-LOVE-HOME:BEGIN -->')){try{html=attachLiveGodot(html,canonical,registry,institutions,lang);}catch(e){console.warn('native_godot_unavailable',e?.name||'Error');html=godotUnavailable(html,lang);}}"),
        ("html=original.replace('<section id=\"latest-records\"','<p role=\"status\">'+esc(warning)+'</p><section id=\"latest-records\"');",
         "html=godotUnavailable(original,lang).replace('<section id=\"latest-records\"','<p role=\"status\">'+esc(warning)+'</p><section id=\"latest-records\"');"),
    )
    for old,new in replacements:
        require(text.count(old)==1, "thematic renderer patch boundary changed")
        text=text.replace(old,new)
    worker.write_text(text)
    return THEMATIC_MODULES

def install_cover_chronology(work,code_commit,editorial_module):
    """One exact cosmetic chronology replacement, only on the fixed V9 cover lane."""
    if not editorial_module or not editorial_module.endswith(editorial_payload.COVER_MODULE_MARKER):
        return
    require(code_commit==sync.SLALOM_CODE,"V9 chronology requires the pinned legacy Worker source")
    worker=work/"cannainsider3/unified-preview-worker.mjs"
    src=worker.read_text()
    old=' return \'<!doctype html><html lang="\'+lang+\'"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>CannaInsider 3.0 – \'+(en?\'Chronology\':\'Chronologie\')+\'</title><style>body{font:16px system-ui;max-width:64rem;margin:2rem auto;padding:0 1rem;line-height:1.55}li{margin:.65rem 0}a{color:inherit}</style><main><h1>CannaInsider 3.0 – \'+(en?\'Chronology\':\'Chronologie\')+\'</h1><p>\'+reg.counts.total+(en?\' records; newest first.\':\' položek; nejnovější nahoře.\')+\'</p><p><a href="\'+(en?\'/en.html\':\'/\')+\'">\'+(en?\'Home\':\'Úvodní stránka\')+\'</a> · <a href="/chronology/?lang=\'+(en?\'cs\':\'en\')+\'">\'+(en?\'Česky\':\'English\')+\'</a></p><ol>\'+records.map(d=>entry(d,lang)).join(\'\')+\'</ol></main></html>\';'
    new=' const home=en?\'/en.html\':\'/\',latest=en?\'/news/15122026-014.html\':\'/zpravy/15122026-014.html\',archive=en?\'/news/index.html\':\'/zpravy/index.html\',support=en?\'/en.html#support\':\'/#podpora\';\n const seal=\'data:image/svg+xml;base64,PHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHZpZXdCb3g9IjAgMCA5NiA5NiIgcm9sZT0iaW1nIiBhcmlhLWxhYmVsbGVkYnk9InRpdGxlIj4KPHRpdGxlIGlkPSJ0aXRsZSI+Q2FubmFJbnNpZGVyIOKAkyBwZcSNZcWlIGTFr2thesWvIGEgc3ByYXZlZGxub3N0aTwvdGl0bGU+CjxjaXJjbGUgY3g9IjQ4IiBjeT0iNDgiIHI9IjQ0IiBmaWxsPSIjMjUzYzJjIi8+CjxjaXJjbGUgY3g9IjQ4IiBjeT0iNDgiIHI9IjQwLjQiIGZpbGw9Im5vbmUiIHN0cm9rZT0iI2Y0ZWZlNCIgc3Ryb2tlLXdpZHRoPSIxIiBvcGFjaXR5PSIuOCIvPgo8ZyBmaWxsPSIjZjRlZmU0Ij4KICA8IS0tIE9uZSBzZXZlbi1ibGFkZWQgbGVhZiwgZ3Jvd24gb3V0IG9mIHRoZSBwaWxsYXIgb2YganVzdGljZS4gLS0+CiAgPHBhdGggZD0iTTQ4IDEzQzQzIDIwIDQxIDI5IDQ0IDM4TDQ4IDQ2IDUyIDM4QzU1IDI5IDUzIDIwIDQ4IDEzWiIvPgogIDxwYXRoIGQ9Ik00NyA0NUMzNiA0MSAzMCAzMyAyOSAyMSAzOCAyNSA0MyAzNCA0NyA0NVoiLz4KICA8cGF0aCBkPSJNNDkgNDVDNjAgNDEgNjYgMzMgNjcgMjEgNTggMjUgNTMgMzQgNDkgNDVaIi8+CiAgPHBhdGggZD0iTTQ2IDQ2QzM0IDQ2IDI0IDQwIDIwIDMxIDMyIDMxIDQwIDM3IDQ2IDQ2WiIvPgogIDxwYXRoIGQ9Ik01MCA0NkM2MiA0NiA3MiA0MCA3NiAzMSA2NCAzMSA1NiAzNyA1MCA0NloiLz4KICA8cGF0aCBkPSJNNDYgNDhDMzcgNTIgMjkgNTEgMjQgNDUgMzQgNDMgNDAgNDUgNDYgNDhaIi8+CiAgPHBhdGggZD0iTTUwIDQ4QzU5IDUyIDY3IDUxIDcyIDQ1IDYyIDQzIDU2IDQ1IDUwIDQ4WiIvPgo8L2c+CjxwYXRoIGQ9Ik00OCA0M3YzMk0xOSA1NGMxMSAwIDE4LTMuNSAyOS0zLjVTNjYgNTQgNzcgNTRNMzcgNzhoMjIiIHN0cm9rZT0iI2Y0ZWZlNCIgZmlsbD0ibm9uZSIgc3Ryb2tlLXdpZHRoPSIzLjMiIHN0cm9rZS1saW5lY2FwPSJyb3VuZCIvPgo8Y2lyY2xlIGN4PSI0OCIgY3k9IjUwLjUiIHI9IjQuMyIgZmlsbD0iI2FkMzU0MSIgc3Ryb2tlPSIjZjRlZmU0IiBzdHJva2Utd2lkdGg9IjEuNiIvPgo8ZyBmaWxsPSJub25lIiBzdHJva2U9IiNmNGVmZTQiIHN0cm9rZS13aWR0aD0iMS44IiBzdHJva2UtbGluZWpvaW49InJvdW5kIj48cGF0aCBkPSJtMTkgNTQtOC41IDE0aDE3TDE5IDU0Wm01OCAwLTguNSAxNGgxN0w3NyA1NFoiLz48L2c+CjxwYXRoIGZpbGw9IiNmNGVmZTQiIGQ9Ik05IDY4aDIwYy0xLjYgNS4yLTUuMyA4LTEwIDhzLTguNC0yLjgtMTAtOFptNTggMGgyMGMtMS42IDUuMi01LjMgOC0xMCA4cy04LjQtMi44LTEwLThaIi8+Cjwvc3ZnPgo=\';\n return `<!doctype html><html lang="${lang}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>CannaInsider 3.0 – ${en?\'Chronology\':\'Chronologie\'}</title><link rel="icon" type="image/svg+xml" href="${seal}"><style>\n :root{color:#17211b;background:#f4efe4;font:16px/1.55 Arial,sans-serif}*{box-sizing:border-box}body{margin:0}a{color:inherit;text-underline-offset:.18em;overflow-wrap:anywhere}a:focus-visible{outline:2px solid #a72434;outline-offset:3px}.ci-chron-shell{max-width:1288px;margin:auto}.ci-chron-top{padding:8px clamp(12px,4vw,48px);background:#253c2c;color:#fff;font-size:.73rem;font-weight:700;letter-spacing:.06em}.ci-chron-mast{display:flex;align-items:center;justify-content:space-between;gap:12px;padding:clamp(12px,2.1vw,25px) clamp(12px,4vw,48px);background:#f4efe4;border-bottom:4px solid #17211b}.ci-chron-brand{display:grid;grid-template-columns:auto minmax(0,1fr);align-items:center;column-gap:clamp(5px,1.3vw,20px);min-width:0;text-decoration:none}.ci-brand-mark{grid-column:1;grid-row:1/span 2;width:clamp(31px,5.5vw,76px);height:auto}.ci-chron-brand b{grid-column:2;grid-row:1;font:700 clamp(24px,4.9vw,70px)/.95 Georgia,serif;letter-spacing:-.06em;white-space:nowrap;min-width:0}.ci-chron-brand b i{font:inherit;font-style:normal;color:#a72434}.ci-chron-brand small{grid-column:2;grid-row:2;font-weight:700;line-height:1.35}.ci-chron-heart{display:block;width:clamp(39px,5.5vw,76px);height:auto;object-fit:contain;mix-blend-mode:multiply}.ci-chron-nav{display:flex;flex-wrap:wrap;gap:0;align-items:center;background:#253c2c;padding:0 clamp(6px,4vw,48px);color:#fff}.ci-chron-nav a{display:inline-flex;align-items:center;padding:.5rem .85rem;min-height:44px;font-weight:700;text-decoration:none;border-bottom:3px solid transparent;white-space:normal}.ci-chron-nav a[aria-current=page]{border-bottom-color:#da5b58}.ci-chron-nav a:focus-visible{outline:2px solid #e8ad61;outline-offset:-3px}main{max-width:1100px;margin:0 auto;padding:clamp(18px,4vw,44px) clamp(12px,4vw,35px) 2rem}h1{font:700 clamp(28px,4.2vw,55px)/1.08 Georgia,serif;letter-spacing:-.035em;margin:0 0 .6rem}main>p{margin:.5rem 0 1.3rem;color:#37493c;font-weight:650}ol{margin:0;padding-inline-start:2rem;border-inline-start:2px solid #687c64}li{margin:0 0 .8rem;padding:.7rem .75rem;border-bottom:1px solid #bcbcab;background:#faf6eb;overflow-wrap:anywhere}li::marker{font-size:.8rem;color:#53634f}li time{font-weight:750;color:#253c2c}li a{font-weight:700}.ci-chron-return{display:flex;flex-wrap:wrap;gap:.45rem;margin-top:1rem}\n @media(max-width:600px){.ci-chron-brand b{font-size:clamp(21px,6.2vw,36px)}.ci-chron-brand small{font-size:.69rem}.ci-chron-heart{width:39px}.ci-chron-nav a{font-size:.82rem;padding:.5rem .6rem}ol{padding-inline-start:1.6rem}li{padding:.55rem .5rem}}\n @media(max-width:360px){.ci-chron-brand b{font-size:clamp(18px,5.8vw,22px)}.ci-brand-mark{width:31px}}\n </style></head><body><div class="ci-chron-shell"><div class="ci-chron-top">${en?\'Independent evidence memory\':\'Nezávislá důkazní paměť\'}</div><header class="ci-chron-mast"><a class="ci-chron-brand" href="${home}"><img class="ci-brand-mark" src="${seal}" alt="" aria-hidden="true" width="96" height="96"><b>CannaInsider<i>.EU</i></b><small>${en?\'Evidence reporter\':\'Reportér důkazů\'}</small></a><img class="ci-chron-heart" src="/assets/votruba/heart-red-grayscale.png" alt="" width="76" height="93"></header><nav class="ci-chron-nav" aria-label="${en?\'Main navigation\':\'Hlavní navigace\'}"><a href="${home}">${en?\'Home\':\'Úvodní stránka\'}</a><a href="${latest}">${en?\'Latest report\':\'Právě teď\'}</a><a href="${archive}">${en?\'News archive\':\'Archiv zpráv\'}</a><a href="/explorer/?lang=${lang}">${en?\'Evidence Explorer\':\'Spisovna\'}</a><a href="/chronology/?lang=${lang}" aria-current="page">${en?\'Chronology\':\'Chronologie\'}</a><a href="${support}">${en?\'Support\':\'Podpořit\'}</a><a href="/chronology/?lang=${en?\'cs\':\'en\'}">${en?\'Česky\':\'English\'}</a></nav><main><h1>CannaInsider 3.0 – ${en?\'Chronology\':\'Chronologie\'}</h1><p>${reg.counts.total}${en?\' records; newest first.\':\' položek; nejnovější nahoře.\'}</p><ol>${records.map(d=>entry(d,lang)).join(\'\')}</ol></main></div></body></html>`;'
    require(src.count(old)==1,"V9 chronology presentation boundary differs")
    worker.write_text(src.replace(old,new,1))


CONTEXT_CHRONOLOGY_MARKER=b'<meta name="ci-chronology-generation" content="context-v1">'
CONTEXT_CHRONOLOGY_HOMES={"index.html","en.html"}


def context_chronology_enabled(editorial_module):
    """The serialized opt-in is present once in exactly both sealed homes."""
    if not editorial_module or CONTEXT_CHRONOLOGY_MARKER.replace(b'"',b'\\"') not in editorial_module:
        return False
    require(editorial_module.endswith(editorial_payload.COVER_MODULE_MARKER),"chronology opt-in requires current retained generation")
    prefix=b"export const editorialFiles="
    lines=[line for line in editorial_module.splitlines() if line.startswith(prefix)]
    require(len(lines)==1 and lines[0].endswith(b";"),"invalid exact chronology editorial generation")
    files=json.loads(lines[0][len(prefix):-1])
    require(isinstance(files,dict) and set(files) in tuple(map(set,editorial_payload.CURRENT_PATHS)),
            "chronology generation inventory differs")
    counts={p:raw.count(CONTEXT_CHRONOLOGY_MARKER.decode('ascii')) for p,raw in files.items()}
    require({p for p,n in counts.items() if n}==CONTEXT_CHRONOLOGY_HOMES and all(counts[p]==1 for p in CONTEXT_CHRONOLOGY_HOMES),
            "chronology opt-in must occur exactly once in both sealed home files")
    return True


def context_chronology_expected(checkout,descriptor):
    """Bind readback opt-in to exact durable retained home blobs, without GETs."""
    if not descriptor or editorial_payload.COVER_PATH not in descriptor["files"]:
        return False
    counts=[]
    for name in sorted(CONTEXT_CHRONOLOGY_HOMES):
        path=checkout/editorial_payload.GIT_PREFIX/name
        require(path.is_file() and not path.is_symlink(),"missing exact retained chronology home pin")
        raw=path.read_bytes();row=descriptor["files"][name]
        require(len(raw)==row["size"] and sha(raw)==row["sha256"],"retained chronology home pin differs from durable descriptor")
        counts.append(raw.count(CONTEXT_CHRONOLOGY_MARKER))
    require(counts in ([0,0],[1,1]),"partial or duplicate retained chronology opt-in")
    return counts==[1,1]


def install_context_chronology(work,editorial_module,*,ch_revised=True):
    """Apply only to a newly sealed, explicitly opted-in editorial generation."""
    if not context_chronology_enabled(editorial_module):return
    worker=work/"cannainsider3/unified-preview-worker.mjs"
    src=worker.read_text()
    pairs=(
        ('function entry(d,lang){\n const title=label(d,lang),path=d.pdf||d.html;\n const link=path?\'<a href="\'+esc(path)+\'">\'+title+\'</a>\':title;\n const warning=d.integrity===\'registry_hash_missing\'?(lang===\'en\'?\' — historical registry hash not recorded\':\' — historický hash v registru chybí\'):d.integrity===\'no_pdf\'?(lang===\'en\'?\' — no PDF in archive\':\' — bez PDF v archivu\'):\'\';\n const context=d.covering_date?(lang===\'en\'?\'Covering record dated: \':\'Datum průvodní listiny: \')+\'<time datetime="\'+esc(d.covering_date)+\'">\'+esc(d.covering_date)+\'</time> · \'+(d.issue_date?(lang===\'en\'?\'Issue date: \':\'Datum vydání: \')+esc(d.issue_date):(lang===\'en\'?\'Issue date unknown\':\'Datum vydání nedoloženo\')):null;\n return \'<li>\'+(context??(d.date?\'<time datetime="\'+esc(d.date)+\'">\'+esc(d.date)+\'</time>\':(lang===\'en\'?\'Issue date unknown\':\'Datum listiny neznámé\')))+\' — \'+link+esc(warning)+\'</li>\';\n}\n', 'function chronologyPeople(c,authority,byInstitution,legacyRows,lang){\n const en=lang===\'en\',t=(cs,e)=>en?e:cs;\n const roles={primary:t(\'hlavní adresát\',\'main addressee\'),copy:t(\'na vědomí\',\'copy\'),simultaneous:t(\'současný adresát\',\'joint addressee\'),through:t(\'prostřednictvím\',\'via\')};\n const senderInstitution=authority(c.institution_id),i=byInstitution.get(c.institution_id);\n const incoming=[\'incoming_from_state_or_public_institution\',\'incoming_from_private_institution\'].includes(c.submission_side);\n const outgoing=c.submission_side===\'outgoing_from_user_or_alliance\';\n const owners=[\'person\',\'ngo\',\'association\'].includes(i?.type);\n const explicitAuthor=en?(c.author_en||c.author_cs):c.author_cs;\n const ownerAuthored=c.submission_side_basis===\'owner_authored_document\';\n const sender=explicitAuthor||(incoming||outgoing&&owners?senderInstitution:null)||(outgoing&&ownerAuthored?t(\'Dušan Dvořák\',\'Dušan Dvořák\'):null);\n const canonicalRecipients=c.justice_slalom?.recipients??c.recipients;\n const exactLegacy=legacyRows.filter(r=>r.pdf===c.public?.pdf&&r.pdf_sha256===c.public?.sha256&&r.date===c.issue_date);\n const input=Array.isArray(canonicalRecipients)&&canonicalRecipients.length?canonicalRecipients:\n   outgoing?exactLegacy.map(r=>({institution_id:r.recipient_id,role:r.role,reference:r.reference})):\n   [];\n const recipients=[],seen=new Set();\n const add=(id,role,reference,basis,unit)=>{\n  if(!byInstitution.has(id)||seen.has(id)||role&&!Object.hasOwn(roles,role))return;\n  seen.add(id);\n  recipients.push({id,name:authority(id)+(typeof unit===\'string\'&&unit.trim()?\', \'+unit:\'\'),role:roles[role]||\'\',reference:typeof reference===\'string\'?reference:\'\',\n    basis:basis===\'owner_attestation\'?t(\'adresát dle potvrzení autora; doručení nedoloženo\',\'addressee confirmed by author; delivery not established\'):\'\'});\n };\n for(const r of input)if(r&&typeof r===\'object\')add(r.institution_id,r.role,r.reference,r.basis,en?(r.unit_en||r.unit_cs):r.unit_cs);\n if(c.recipient_id&&byInstitution.has(c.recipient_id))add(c.recipient_id,null,\'\',null);\n const institutionalIds=new Set(recipients.map(r=>r.id));\n if((incoming||outgoing&&owners)&&senderInstitution)institutionalIds.add(c.institution_id);\n if(outgoing&&ownerAuthored&&byInstitution.has(\'CZ-DD\'))institutionalIds.add(\'CZ-DD\');\n return {sender:sender||t(\'Nedoložen\'+(outgoing?\' (Dušan / aliance)\':\'\'),\'Not established\'+(outgoing?\' (Dušan / alliance)\':\'\')),recipients,institutionalIds:[...institutionalIds]};\n}\nfunction entry(d,lang){\n const en=lang===\'en\', t=(cs,e)=>en?e:cs;\n const title=label(d,lang),path=d.pdf||d.html;\n const link=path?\'<a href="\'+esc(path)+\'">\'+title+\'</a>\':title;\n const fmt=value=>!en&&/^\\d{4}-\\d{2}-\\d{2}$/.test(value)?value.split(\'-\').reverse().join(\'.\'):value;\n const date=(label,value)=>value?label+\' <time datetime="\'+esc(value)+\'">\'+esc(fmt(value))+\'</time>\':label;\n const dates=[date(d.issue_date?t(\'Vydáno:\',\'Issued:\'):t(\'Datum vydání nedoloženo\',\'Issue date unknown\'),d.issue_date)];\n if(d.covering_date)dates.push(date(t(\'Průvodní listina:\',\'Covering record:\'),d.covering_date));\n else if(d.date&&d.date!==d.issue_date&&d.date!==d.received_date)dates.push(date(t(\'Datum evidence:\',\'Evidence date:\'),d.date));\n if(d.received_date)dates.push(date(t(\'Doručeno:\',\'Received:\'),d.received_date));\n if(d.publication_date)dates.push(date(t(\'Publikováno:\',\'Published:\'),d.publication_date));\n if(d.verified_date)dates.push(date(t(\'Zveřejnění ověřeno (ne první zveřejnění):\',\'Publication verified (not first publication):\'),d.verified_date));\n const dir=d.direction===\'state\'?t(\'Příchozí od orgánu veřejné moci nebo veřejné instituce\',\'Incoming from a public authority or institution\'):\n  d.direction===\'out\'?t(\'Listiny Dušana a aliance\',\'Outgoing submissions and records\'):\n  d.direction===\'private\'?t(\'Příchozí od soukromé instituce\',\'Incoming from a private institution\'):t(\'Ostatní / neurčený směr\',\'Direction not established\');\n const types={state_record:t(\'Listina veřejného orgánu\',\'Public-authority record\'),state_record_attachment:t(\'Příloha listiny veřejného orgánu\',\'Public-authority record attachment\'),\n  user_submission_attachment:t(\'Příloha podání\',\'Submission attachment\'),user_submission:t(\'Podání\',\'Submission\'),alliance_submission:t(\'Podání aliance\',\'Alliance submission\'),\n  appeal:t(\'Opravný prostředek\',\'Appeal\'),court_order:t(\'Soudní rozhodnutí\',\'Court order\'),official_response:t(\'Úřední odpověď\',\'Official response\'),\n  author_analysis:t(\'Autorská analýza\',\'Author analysis\'),private_institution_reply:t(\'Odpověď soukromé instituce\',\'Private institution reply\')};\n const info=[dir,types[d.canonical_type],d.reference].filter(Boolean).join(\' · \');\n const who=t(\'Odesílatel / autor: \',\'Sender / author: \'),to=t(\'Adresát: \',\'Addressee: \');\n const when=date(t(\'Kdy (datum listiny):\',\'When (document date):\'),d.issue_date);\n const recipients=d.people.recipients.length?d.people.recipients.map(r=>\'<span class="ci-chron-party" data-party-id="\'+esc(r.id)+\'"><b>\'+esc(r.name)+\'</b>\'+esc((r.role?\' (\'+r.role+\')\':\'\')+(r.reference?\' · \'+r.reference:\'\')+(r.basis?\' · \'+r.basis:\'\'))+\'</span>\').join(\'<br>\'):esc(t(\'Nedoložen\',\'Not established\'));\n const party=\'<div class="ci-chron-parties"><b>\'+esc(to)+\'</b>\'+recipients+(d.people.recipients.length>1?\'<br>\':\' · \')+\'<b>\'+esc(who)+\'</b>\'+esc(d.people.sender)+\' · \'+when+\'</div>\';\n const access=d.pdf?t(\'PDF\',\'PDF\'):d.html?t(\'Pouze HTML\',\'HTML only\'):t(\'Veřejný soubor nedostupný\',\'Public file unavailable\');\n const warning=d.integrity===\'registry_hash_missing\'?\' · \'+t(\'historický hash v registru chybí\',\'historical registry hash not recorded\'):\'\';\n return \'<li id="\'+esc(d.id)+\'" data-document-id="\'+esc(d.id)+\'" data-direction="\'+esc(d.direction)+\'">\'+party+\'<div class="ci-chron-subject"><b>\'+t(\'Co: \',\'Subject: \')+\'</b>\'+link+\'</div>\'+\n  \'<small>\'+esc(info)+\' · \'+esc(access+warning)+\'</small><br><small>\'+dates.join(\' · \')+\'</small></li>\';\n}\n'),
        ("function timeline(reg,canonical,lang){\n const dates=new Map(canonical.documents.map(d=>[d.id,{date:recordDisplayDate(d),issue_date:recordIssueDate(d),covering_date:hasAttachmentContext(d)?d.timeline_date:null}]));\n const records=reg.documents.map(d=>({...d,...dates.get(d.id)})).sort((a,b)=>(b.date??'').localeCompare(a.date??'')||a.id.localeCompare(b.id));\n", "function timeline(reg,canonical,lang,filter,institutions=[],slalom=null,institutionFilter=null){\n const byInstitution=new Map(institutions.map(i=>[i.id,i]));\n const authority=id=>{const i=byInstitution.get(id);return i?(lang==='en'?i.name_en||i.name_cs||i.name:i.name_cs||i.name||i.name_en):null;};\n const legacy=new Map();\n for(const r of slalom?.rows??[]){if(!legacy.has(r.document_id))legacy.set(r.document_id,[]);legacy.get(r.document_id).push(r);}\n const dates=new Map(canonical.documents.map(d=>[d.id,{\n  date:recordDisplayDate(d),issue_date:recordIssueDate(d),covering_date:hasAttachmentContext(d)?d.timeline_date:null,\n  canonical_type:d.document_type,reference:d.reference,people:chronologyPeople(d,authority,byInstitution,legacy.get(d.id)??[],lang),\n  received_date:d.received_date,publication_date:d.publication_date,\n  verified_date:d.publication_verification?.basis==='successful_protected_production_append_readback_both_hosts'&&\n   d.publication_verification.pdf_sha256===d.public?.sha256?d.publication_verified_date:null,\n  direction:d.submission_side==='incoming_from_state_or_public_institution'?'state':\n   d.submission_side==='outgoing_from_user_or_alliance'?'out':\n   d.submission_side==='incoming_from_private_institution'?'private':'unknown'\n }]));\n const records=reg.documents.map(d=>({...d,...dates.get(d.id)})).sort((a,b)=>(b.date??'').localeCompare(a.date??'')||a.id.localeCompare(b.id));\n"),
        (" const home=en?'/en.html':'/',latest=en?", ' const labels=en?{all:\'All records\',state:\'Godot – incoming public records\',out:\'Justice Slalom – outgoing submissions and records\',private:\'Incoming from private institutions\',unknown:\'Direction not established\'}:\n  {all:\'Všechny listiny\',state:\'Godot – listiny od státu a veřejných institucí\',out:\'Justiční slalom – listiny Dušana a aliance\',private:\'Listiny soukromých institucí\',unknown:\'Ostatní / neurčený směr\'};\n const keys=[\'all\',\'state\',\'out\',\'private\',\'unknown\'];\n const side=keys.includes(filter)?filter:\'all\';\n const usedInstitutions=new Set(records.flatMap(d=>d.people.institutionalIds));\n const institution=usedInstitutions.has(institutionFilter)?institutionFilter:\'\';\n const pool=institution?records.filter(d=>d.people.institutionalIds.includes(institution)):records;\n const shown=side===\'all\'?pool:pool.filter(d=>d.direction===side);\n const instituteParam=institution?\'&amp;institution=\'+encodeURIComponent(institution):\'\';\n const instituteOptions=[...usedInstitutions].map(id=>({id,name:authority(id)})).filter(r=>r.name).sort((a,b)=>a.name.localeCompare(b.name,lang));\n const instituteNav=\'<form method="get" action="/chronology/" class="ci-chron-institutions"><input type="hidden" name="lang" value="\'+lang+\'"><input type="hidden" name="side" value="\'+side+\'"><label for="chronology-institution">\'+(en?\'Institution\':\'Instituce\')+\'</label> <select id="chronology-institution" name="institution"><option value="">\'+(en?\'All institutions\':\'Všechny instituce\')+\'</option>\'+instituteOptions.map(r=>\'<option value="\'+esc(r.id)+\'"\'+(institution===r.id?\' selected\':\'\')+\'>\'+esc(r.name)+\'</option>\').join(\'\')+\'</select> <button type="submit">\'+(en?\'Show chronology\':\'Zobrazit chronologii\')+\'</button></form>\';\n const partiesNote=\'<p class="ci-chron-parties-note"><a href="/explorer/?view=courts&amp;lang=\'+lang+\'">\'+(en?\'Open court proceedings and links\':\'Otevřít soudní řízení a jejich vazby\')+\'</a><br>\'+(en?\'One record, multiple addressees. Document date is not proof of dispatch or delivery. Unknown roles are not inferred.\':\'Jedna listina, více adresátů. Datum listiny není dokladem odeslání ani doručení. Nedoložené role nedoplňujeme odhadem.\')+\'</p>\';\n const sideNav=\'<nav aria-label="\'+(en?\'Record direction\':\'Směr listin\')+\'" class="ci-chron-nav">\'+keys.map(key=>{\n  const count=key===\'all\'?pool.length:pool.filter(d=>d.direction===key).length;\n  return \'<a \'+(side===key?\'aria-current="page" \':\'\')+\'href="/chronology/?lang=\'+lang+\'&amp;side=\'+key+instituteParam+\'">\'+esc(labels[key])+\' (\'+count+\')</a>\';\n }).join(\'\')+\'</nav>\';\n const home=en?\'/en.html\':\'/\',latest=en?'),
        ("${records.map(d=>entry(d,lang)).join('')}", "${shown.map(d=>entry(d,lang)).join('')}"),
        ("<p>${reg.counts.total}${en?' records; newest first.':' položek; nejnovější nahoře.'}</p><ol>", "<p>${en?'Showing':'Zobrazeno'} ${shown.length} ${en?'records of':'položek z'} ${records.length} ${en?'total. Sorted by the documented chronology date (issue date when it is the chronology date).':'listin. Řazení podle doloženého data chronologie (datum vydání, pokud je datem chronologie).'} </p>${sideNav}${instituteNav}${partiesNote}<ol>"),
        ('/chronology/?lang=${en?\'cs\':\'en\'}">${en?\'Česky\':\'English\'}', '/chronology/?lang=${en?\'cs\':\'en\'}&amp;side=${side}${instituteParam}">${en?\'Česky\':\'English\'}'),
        ("if(path==='/chronology'||path==='/chronology/'){\n   const reg=await load(env);const {canonical}=await loadRepairedCanonical(env,url,reg);", "if(path==='/chronology'||path==='/chronology/'){\n   const reg=await load(env);const {canonical,institutions}=await loadRepairedCanonical(env,url,reg);\n   let slalom=null;try{slalom=await liveSlalom(env,url,()=>({registry:reg,canonical,institutions}));}catch(e){console.warn('chronology_recipient_projection_unavailable',e?.name||'Error');}"),
        ("timeline(reg,canonical,url.searchParams.get('lang')==='en'?'en':'cs')", "timeline(reg,canonical,url.searchParams.get('lang')==='en'?'en':'cs',url.searchParams.get('side'),institutions,slalom,url.searchParams.get('institution'))"),
        ('<style>\n :root{color:#17211b;background:#f4efe4;', '<link rel="stylesheet" href="/language-menu.css"><script src="/ai-advocate-evidence-lab/auto-translate.js?v=20260817-1-fix-20260825-2255" defer></script><style>.ci-chron-parties{line-height:1.55;font-size:.95rem;overflow-wrap:anywhere}.ci-chron-party{display:inline}.ci-chron-subject{font-size:1.12rem;margin:.5rem 0}.ci-chron-institutions{display:flex;flex-wrap:wrap;gap:.45rem;align-items:center;margin:.9rem 0}.ci-chron-institutions select{max-width:100%;min-height:44px;font:inherit}.ci-chron-institutions button{min-height:44px;font:inherit}.ci-chron-top.topline{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:.5rem}\n :root{color:#17211b;background:#f4efe4;'),
        ('<div class="ci-chron-top">${en?\'Independent evidence memory\':\'Nezávislá důkazní paměť\'}</div>', '<div class="ci-chron-top topline"><span>${en?\'Independent evidence memory\':\'Nezávislá důkazní paměť\'}</span><details class="language-menu"><summary>${en?\'Language\':\'Jazyk\'}</summary><div><a href="/chronology/?lang=cs&amp;side=${side}${instituteParam}" lang="cs">Čeština</a><a href="/chronology/?lang=en&amp;side=${side}${instituteParam}" lang="en">English</a></div></details></div>'),
    )
    for old,new in pairs:
        require(src.count(old)==1,"chronology context replacement boundary differs")
        src=src.replace(old,new,1)
    worker.write_text(src)
    install_actor_chronology(work,editorial_module,ch_revised=ch_revised)

ACTOR_CHRONOLOGY_MARKER=b'<meta name="ci-chronology-actor-generation" content="actor-v2">'

def actor_chronology_enabled(editorial_module):
    if not editorial_module or ACTOR_CHRONOLOGY_MARKER.replace(b'"', b'\\"') not in editorial_module:
        return False
    require(context_chronology_enabled(editorial_module), "actor presentation requires chronology context")
    prefix=b"export const editorialFiles="
    lines=[line for line in editorial_module.splitlines() if line.startswith(prefix)]
    require(len(lines)==1 and lines[0].endswith(b";"), "actor chronology generation invalid")
    files=json.loads(lines[0][len(prefix):-1])
    counts={p:raw.count(ACTOR_CHRONOLOGY_MARKER.decode('ascii')) for p,raw in files.items()}
    require({p for p,n in counts.items() if n}==CONTEXT_CHRONOLOGY_HOMES and all(counts[p]==1 for p in CONTEXT_CHRONOLOGY_HOMES), "actor opt-in must occur exactly once in both sealed homes")
    return True


def install_actor_chronology(work,editorial_module,*,ch_revised=True):
    if not actor_chronology_enabled(editorial_module):return
    worker=work/"cannainsider3/unified-preview-worker.mjs"
    projection=work/"cannainsider3/runtime-live-slalom-projection.mjs"
    src=worker.read_text()
    sl=projection.read_text()
    require(src.count("import {projectLiveSlalom,attachProjectedSlalom}")==1,"actor projection import boundary differs")
    src=src.replace("import {projectLiveSlalom,attachProjectedSlalom}","import {projectLiveSlalom,attachProjectedSlalom,reviewedPartyContext}",1)
    pairs=(
        (" const explicitAuthor=en?(c.author_en||c.author_cs):c.author_cs;", " const explicitAuthor=en?(c.author_en||c.author_cs):(c.author_cs||c.author_en);"),
        (" const institutionalIds=new Set(recipients.map(r=>r.id));\n if((incoming||outgoing&&owners)&&senderInstitution)institutionalIds.add(c.institution_id);\n if(outgoing&&ownerAuthored&&byInstitution.has('CZ-DD'))institutionalIds.add('CZ-DD');", ' const senderIds=new Set();\n const alias={"Dušan Dvořák":"CZ-DD","Mgr. Dušan Dvořák":"CZ-DD","Edukativní konopná klinika, z. s., zastoupená Mgr. Dušanem Dvořákem":"CZ-EKK","Educational Cannabis Clinic, represented by Mgr. Dušan Dvořák":"CZ-EKK","Ganja For All Animals, z. s.":"CZ-GFAA","Gabriela Foltová and Jan Kohout":"CZ-GF-JK"};\n if(incoming&&senderInstitution)senderIds.add(c.institution_id);\n if(outgoing){\n  const explicitNames=[c.author_cs,c.author_en].filter(v=>typeof v===\'string\'&&v.trim());\n  if(explicitNames.length){\n   const matches=explicitNames.map(name=>{\n    const exact=new Set();\n    if(Object.hasOwn(alias,name)&&byInstitution.has(alias[name]))exact.add(alias[name]);\n    for(const [id,actor] of byInstitution)if([\'person\',\'ngo\',\'association\'].includes(actor.type)&&[actor.name,actor.short_name,actor.name_cs,actor.name_en].includes(name))exact.add(id);\n    return exact;\n   });\n   if(matches.every(set=>set.size===1&&[...set][0]===[...matches[0]][0]))senderIds.add([...matches[0]][0]);\n  }else if(owners&&senderInstitution)senderIds.add(c.institution_id);\n  else if(ownerAuthored&&byInstitution.has(\'CZ-DD\'))senderIds.add(\'CZ-DD\');\n }\n const institutionalIds=new Set([...recipients.map(r=>r.id),...senderIds]);'),
        ('recipients,institutionalIds:[...institutionalIds]', 'recipients,senderIds:[...senderIds],institutionalIds:[...institutionalIds]'),
        ('seen.add(id);\n  recipients.push(', 'seen.add(id);\n  const context=reviewedPartyContext(c.id,c.public?.sha256,id,reference,lang,basis);\n  recipients.push('),
        ("reference:typeof reference==='string'?reference:'',", "reference:typeof reference==='string'?(context?.reference||reference):'',purpose:context?.purpose||'',source:context?.source||'',"),
        ("(r.basis?' · '+r.basis:'')", "(r.basis?' · '+r.basis:'')+(r.purpose?' · '+r.purpose+' ('+r.source+')':'')"),
        ("esc(d.people.sender)+' · '+when", '\'<span data-sender-ids="\'+esc(d.people.senderIds.join(\' \'))+\'">\'+esc(d.people.sender)+\'</span> · \'+when'),
        ("const when=date(t('Kdy (datum listiny):','When (document date):'),d.issue_date);", "const when=date(t('Kdy (datum listiny):','When (document date):'),d.issue_date)||t('Datum listiny nedoloženo','Document date unrecorded');"),
        ("const when=date(t('Kdy (datum listiny):','When (document date):'),d.issue_date)||t('Datum listiny nedoloženo','Document date unrecorded');", "const when=d.issue_date?date(t('Kdy (datum listiny):','When (document date):'),d.issue_date):t('Datum listiny nedoloženo','Document date unrecorded');"),
        ("(en?'Institution':'Instituce')", "(en?'Actor (sender or addressee)':'Aktér (odesílatel nebo adresát)')"),
        ("(en?'All institutions':'Všechny instituce')", "(en?'All actors':'Všichni aktéři')"),
    )
    # Historical predecessor must render byte-identically until the scoped CH02 correction.
    if not ch_revised:
        pairs=((" const institutionalIds=new Set(recipients.map(r=>r.id));\n if((incoming||outgoing&&owners)&&senderInstitution)institutionalIds.add(c.institution_id);\n if(outgoing&&ownerAuthored&&byInstitution.has('CZ-DD'))institutionalIds.add('CZ-DD');", ' const senderIds=new Set();\n const alias={"Dušan Dvořák":"CZ-DD","Mgr. Dušan Dvořák":"CZ-DD","Edukativní konopná klinika, z. s., zastoupená Mgr. Dušanem Dvořákem":"CZ-EKK","Educational Cannabis Clinic, represented by Mgr. Dušan Dvořák":"CZ-EKK","Ganja For All Animals, z. s.":"CZ-GFAA"};\n if(incoming&&senderInstitution)senderIds.add(c.institution_id);\n if(outgoing){\n  if(explicitAuthor){\n   const exact=new Set();\n   if(Object.hasOwn(alias,explicitAuthor)&&byInstitution.has(alias[explicitAuthor]))exact.add(alias[explicitAuthor]);\n   for(const [id,actor] of byInstitution)if([\'person\',\'ngo\',\'association\'].includes(actor.type)&&[actor.name,actor.name_cs,actor.name_en].includes(explicitAuthor))exact.add(id);\n   if(exact.size===1)senderIds.add([...exact][0]);\n  }else if(owners&&senderInstitution)senderIds.add(c.institution_id);\n  else if(ownerAuthored&&byInstitution.has(\'CZ-DD\'))senderIds.add(\'CZ-DD\');\n }\n const institutionalIds=new Set([...recipients.map(r=>r.id),...senderIds]);'),)+pairs[2:]
    for old,new in pairs:
        require(src.count(old)==1,"actor chronology replacement boundary differs")
        src=src.replace(old,new,1)
    slalom_pairs=(
        (' const role=roleNames[r.role];', ' const role=roleNames[r.role];\n const context=reviewedPartyContext(r.document_id,r.pdf_sha256,r.recipient_id,r.reference,lang,r.recipient_basis);'),
        ('const detail=(r.recipient_unit_cs?', 'const detail=(context?\'<br><small class="ci-party-purpose">\'+esc(context.purpose+\' (\'+context.source+\')\')+\'</small>\':\'\')+(r.recipient_unit_cs?'),
        ("esc(r.reference||t('Bez ověřeného č. j.','No verified reference'))", "esc(context?.reference||r.reference||t('Bez ověřeného č. j.','No verified reference'))"),
    )
    for old,new in slalom_pairs:
        require(sl.count(old)==1,"actor Slalom replacement boundary differs")
        sl=sl.replace(old,new,1)
    sl+="\n// Reviewed public copy, 14 Dec 2026, p.1 and p.25 (purpose of the filing, not delivery).\n// Exact identity plus exact reference; no aliases of a different document or guesses.\nexport function reviewedPartyContext(docId,sha,id,reference,lang,basis){\n if(docId!=='doc-cz-dd-2026-12-14-adventni-podani-os-osz-gibs-pcr'||sha!=='293c7514c1fcb1dd4fd7ed4d2285b51320c5dba4aed3ac32127cfc9390c3b43d')return null;\n const en=lang==='en',t=(cs,e)=>en?e:cs;\n const rows={\n 'CZ-PCR-KRPO':['KRPM-155553-3/ČJ-2026-141271; KRPM-100092/ČJ-2026-1412UO',t('Stížnost a žádost podle zákona č. 106/1999 Sb.','Complaint and request under Act No. 106/1999')],\n 'CZ-GIBS':['GI-3794/ČJ-2026-840502-P',t('Přímý adresát trestního oznámení','Direct addressee of criminal complaint')],\n 'CZ-OS-PRO':['15 Nt 3103/2026; 15 Nt 3104/2026; 15 Nt 3105/2026; 15 Nt 3106/2026',t('Hlavní adresát soudní stížnosti; čtyři spisy','Main addressee of court complaint; four files')],\n 'CZ-OSZ-PV':['1 ZT 11/2010; ZN 4/2026',t('Hlavní adresát stížnosti státnímu zastupitelství','Main addressee of complaint to public prosecutor')],\n 'CZ-MSP':['MSP-898/2026-OP-OSV/16',t('Procesní účel adresování nedoložen','Purpose of addressing not established')]\n };\n if(id==='CZ-MSP'&&basis==='owner_attestation'&&(reference===undefined||reference===''))return {purpose:rows[id][1],reference:'',source:t('adresát potvrzen autorem; aktuální č. j. nedoloženo','addressee confirmed by author; current reference not established')};\n if(!Object.hasOwn(rows,id)||rows[id][0]!==reference||(id==='CZ-MSP'&&basis!=='owner_attestation'))return null;\n return {purpose:rows[id][1],reference:id==='CZ-MSP'?t('Předchozí sdělení z 9. 12. 2026, č. j. ','Earlier communication dated 9 Dec 2026, ref. ')+reference:reference,source:id==='CZ-MSP'?t('kontext: str. 1; adresát potvrzen autorem','context: p. 1; addressee confirmed by author'):t('zdroj: str. 1, 25','source: pp. 1, 25')};\n}\n"
    if not ch_revised:
        added=" if(id==='CZ-MSP'&&basis==='owner_attestation'&&(reference===undefined||reference===''))return {purpose:rows[id][1],reference:'',source:t('adresát potvrzen autorem; aktuální č. j. nedoloženo','addressee confirmed by author; current reference not established')};\n"
        require(sl.count(added)==1,"historical actor projection boundary differs")
        sl=sl.replace(added,"",1)
    worker.write_text(src)
    projection.write_text(sl)



def ch01_ch02_revised_manifest(manifest_raw):
    """Select the actor generator from the scoped, authenticated canonical record.

    A retained old manifest must reproduce the existing Worker exactly. The new
    presentation is admitted only after the actual source correction. Future
    proven reference changes retain the corrected generation, never silently
    reinstate the old false reference. Canonical and capsule gates remain mandatory.
    """
    manifest=json.loads(manifest_raw,object_pairs_hook=sync.capsule_contract.unique)
    target=[entry["canonical"] for entry in manifest["documents"]
            if entry["canonical"]["id"]=="doc-cz-dd-2026-12-14-adventni-podani-os-osz-gibs-pcr"]
    require(len(target)<=1,"duplicate CH02 manifest identity")
    if not target:return False
    record=target[0]
    require(record.get("public",{}).get("sha256")=="293c7514c1fcb1dd4fd7ed4d2285b51320c5dba4aed3ac32127cfc9390c3b43d",
            "CH02 retained source identity differs")
    rows=[row for row in record.get("justice_slalom",{}).get("recipients",[])
          if row.get("institution_id")=="CZ-MSP"]
    require(len(rows)<=1,"duplicate CH02 MSp recipient")
    if not rows:return False
    row=rows[0]
    old="MSP-898/2026-OP-OSV/16"
    if row.get("reference")==old:
        require(row.get("role")=="simultaneous" and row.get("basis")=="owner_attestation",
                "CH02 historical recipient proof differs")
        return False
    if not row.get("reference"):
        require(row.get("role")=="simultaneous" and row.get("basis")=="owner_attestation",
                "CH02 corrected recipient proof differs")
    return True


def date_runtime_enabled(manifest_raw):
    manifest=json.loads(manifest_raw,object_pairs_hook=sync.capsule_contract.unique)
    fields={"publication_verified_at","publication_verified_date","publication_verification"}
    found=False
    for entry in manifest["documents"]:
        row=entry["canonical"];present=set(row)&fields
        if not present:continue
        proof=row.get("publication_verification") or {}
        require(present==fields and proof.get("basis")=="successful_protected_production_append_readback_both_hosts"
                and proof.get("pdf_sha256")==row.get("public",{}).get("sha256"),
                "retained publication verification metadata incomplete or foreign")
        found=True
    return found

def install_a35_church_card(work,editorial_module):
    if not editorial_payload.a35_module(editorial_module):return set()
    worker=work/"cannainsider3/unified-preview-worker.mjs"
    text=worker.read_text()
    import_line="import {hasAttachmentContext} from '../scripts/attachment-record-date.mjs';"
    boundary="   return send(await renderSlalomSurface(html,env,url,lang,()=>context),method,'text/html; charset=utf-8');\n  }\n  return frozen.fetch(request,env);"
    require(text.count(import_line)==text.count(boundary)==1,"A35 exact KC render seam differs")
    text=text.replace(import_line,import_line+"\nimport {countFreeChurchGodotCard} from './a35-kc-card.mjs';",1)
    text=text.replace(boundary,"   html=countFreeChurchGodotCard(html,path);\n"+boundary,1)
    rel="cannainsider3/a35-kc-card.mjs"
    with (work/rel).open("xb") as f:f.write((HERE/"a35-kc-card.mjs").read_bytes())
    worker.write_text(text)
    return {rel}

def final_search_runtime_variant(name):
    contract=editorial_successor_live_validator().final_search_contract()
    require(name in contract.RUNTIME_PINS,"unapproved final search runtime variant")
    leaf=name.replace(".test.mjs",".test.source.mjs") if name.endswith(".test.mjs") else name
    raw=(HERE/"final-search-variants"/leaf).read_bytes()
    contract.pinned(raw,"after",contract.RUNTIME_PINS[name],leaf)
    return raw

def install_global_scroll(work,*,final_search=False):
    # The fixed presentation enhancement belongs to the single existing
    # Worker HTML rewrite, not retained registry or archive bytes.
    entry=work/"cannainsider3/versioned-preview-worker.mjs"
    rewrite=work/"cannainsider3/legacy-link-rewrite.mjs"
    e=entry.read_text();r=rewrite.read_text()
    old="import {rewriteLegacyHtml} from './legacy-link-rewrite.mjs';"
    boundary="return rewriteLegacyHtml(request,await app.fetch(request,env,ctx));"
    require(e.count(old)==e.count(boundary)==1,"R8.1 exact Worker entry seam differs")
    e=e.replace(old,old+"\nimport {scrollAsset} from './global-scroll.mjs';",1)
    e=e.replace(boundary,"return scrollAsset(request)??rewriteLegacyHtml(request,await app.fetch(request,env,ctx));",1)
    old="const rewriter=new Rewriter();"
    require(sync.digest(rewrite.read_bytes())=="070ca6665c27b003743858f456605254cb11596bab21d105c14472b9d1a786d6" and r.count(old)==1,
            "R8.1 exact legacy HTML rewrite blob/seam differs")
    r="import {attachGlobalScroll} from './global-scroll.mjs';\n"+r.replace(old,"const rewriter=attachGlobalScroll(new Rewriter(),request,response);",1)
    entry.write_text(e);rewrite.write_text(r)
    tests=work/"cannainsider3/legacy-link-rewrite.test.mjs"
    original=tests.read_text()
    old="class Fake{on(sel,h){const attr=sel.slice(1,-1);"
    new="class Fake{onDocument(){return this;}on(sel,h){if(!sel.startsWith('['))return this;const attr=sel.slice(1,-1);"
    require(original.count(old)==1,"R8.1 exact retained rewrite test seam differs")
    tests.write_text(original.replace(old,new,1))
    files={"cannainsider3/global-scroll.mjs","cannainsider3/global-scroll.test.mjs"}
    for rel in files:
        with (work/rel).open("xb") as f:f.write(final_search_runtime_variant(Path(rel).name) if final_search else (HERE/Path(rel).name).read_bytes())
    return files

OUT01_GROUP_MARKER=b'<meta name="ci-chronology-technical-parts" content="out01-v1">'
OUT01_GROUP_HELPER='// BEGIN exact OUT-01 provenance group; shared with retained Worker renderer.\nfunction technicalPartGroup(rows){\n const parent="doc-cz-2026-12-15-ks-brno-29a93-spolecne-doplneni", original="33e5db7f0c5e21b74d8220343abe50b74293513f0ddd5ee281ebd4fb05abead4";\n const pins=[["d0dc0e3352bc59959e43feb750965e2c9a430ce97b2d34a5a69c08cd99dd836b",21],["7a56277f04c027867fc6e7fb0b45ca62068f8d946d62f9cc46fa868ceaf4dd0a",48],["b05fbba2cd61452077dc0967fe7addbee4127d47f3ad8a3aade6a206967dfcd9",63],["a4ac9b8563bb8f51ff36e1852926cfe253b5cf51dfd004691efce8a89447e463",78],["4e358291e796bbc686100ffe96a84174fc50ab95761ad43bec6b95cbcfd66349",93],["0b1c9d9c440c36353bdb6fa8e927c2b24639a96b58399295037af4e3fcc3365d",107]] .map(([sha,last],i,a)=>[parent+(i?\'-part-0\'+(i+1):\'\'),\'documents/2026-12-15/\'+parent.slice(7)+\'-part-0\'+(i+1)+\'.pdf\',sha,i?a[i-1][1]+1:1,last]);\n const byId=new Map(rows.map(d=>[d.id,d]));\n const parts=pins.map(([id,pdf,sha256,first,last],i)=>{\n  const d=byId.get(id),p=d?.public;\n  if(!d||d.release_excluded===true||d.issue_date!==\'2026-12-15\'||d.reference!==\'29 A 93/2026\'||d.submission_side!==\'outgoing_from_user_or_alliance\'||d.institution_id!==\'CZ-KS-BRN\'||d.received_date!==null||\n    p?.source_original_sha256!==original||p.pdf!==pdf||p.sha256!==sha256||p.source_public_page_count!==last-first+1||\n    typeof p.approval_receipt!==\'string\'||!p.approval_receipt.includes(\'Six consecutive parts represent one source document. Part \'+(i+1)+\'/6, source pages \'+first+\'–\'+last+\' of 107; not an independent filing or newly appended court annex.\')||\n    (i?(d.document_type!==\'user_submission_attachment\'||d.annex_index!==i||d.parent_document_id!==parent||d.relations?.filter(r=>r.type===\'priloha_k\'&&r.target_id===parent).length!==1||d.justice_slalom?.recipients?.length):(d.document_type!==\'alliance_submission\'||d.parent_document_id)))return null;\n  return {id,pdf:\'/\'+pdf,number:i+1,first,last};\n });\n // Exact set, no partial hiding or title-based guessing.\n if(parts.some(p=>!p)||rows.filter(d=>d.public?.source_original_sha256===original).length!==6||rows.length!==byId.size)return null;\n return {parent,parts,total:107};\n}\n// END exact OUT-01 provenance group\n'

def install_out01_group(work,editorial_module):
    if not editorial_module or OUT01_GROUP_MARKER.replace(b'"',b'\\"') not in editorial_module:return
    require(actor_chronology_enabled(editorial_module),"OUT01 grouping requires actor chronology")
    lines=[x for x in editorial_module.splitlines() if x.startswith(b"export const editorialFiles=")]
    # Decode using the existing context parser convention rather than trusting
    # a substring alone. A partial or repeated home opt-in is rejected.
    require(editorial_module.endswith(editorial_payload.COVER_MODULE_MARKER),"OUT01 grouping requires retained editorial generation")
    require(len(lines)==1 and lines[0].endswith(b";"),"OUT01 retained inventory invalid")
    files=json.loads(lines[0].split(b"=",1)[1][:-1])
    require(isinstance(files,dict) and set(files) in tuple(map(set,editorial_payload.CURRENT_PATHS)),"OUT01 retained inventory differs")
    counts={p:raw.count(OUT01_GROUP_MARKER.decode('ascii')) for p,raw in files.items()}
    require({p for p,n in counts.items() if n}==CONTEXT_CHRONOLOGY_HOMES and all(counts[p]==1 for p in CONTEXT_CHRONOLOGY_HOMES),"OUT01 opt-in requires both sealed homes")
    worker=work/"cannainsider3/unified-preview-worker.mjs"
    src=worker.read_text()
    pairs=(
      ("function entry(d,lang){",OUT01_GROUP_HELPER+"""function partLinks(d,lang){
       const g=d.technicalParts;if(!g)return '';
       return '<details data-technical-parts><summary>'+ (lang==='en'?'6 technical parts · one 107-page submission':'6 technických částí · 107 stran jednoho podání')+'</summary><p>'+(lang==='en'?'Not separate filings or new procedural annexes. Dispatch and delivery are not independently established.':'Nejde o samostatná podání ani nové procesní přílohy. Odeslání ani doručení není nezávisle doloženo.')+'</p>'+g.parts.map(p=>'<div data-technical-part-id="'+esc(p.id)+'"'+(p.number===1?'':' id="'+esc(p.id)+'"')+'><a href="'+esc(p.pdf)+'">'+(lang==='en'?'Part ':'Část ')+p.number+' · '+(lang==='en'?'source pages ':'původní strany ')+p.first+'–'+p.last+' · PDF</a> · <a href="/explorer/?lang='+lang+'&amp;view=all#'+encodeURIComponent(p.id)+'">'+(lang==='en'?'Record':'Listina')+'</a></div>').join('')+'</details>';
      }
      function entry(d,lang){"""),
      ("const records=reg.documents.map(d=>({...d,...dates.get(d.id)}))","const group=technicalPartGroup(canonical.documents);\n const records=reg.documents.map(d=>({...d,...dates.get(d.id),technicalParts:group?.parts.find(p=>p.id===d.id)?group:null})).filter(d=>!d.technicalParts||d.id===d.technicalParts.parent)"),
      ("+dates.join(' · ')+'</small></li>';","+dates.join(' · ')+'</small>'+partLinks(d,lang)+'</li>';"),
    )
    for old,new in pairs:
        require(src.count(old)==1,"OUT01 chronology boundary differs")
        src=src.replace(old,new,1)
    # Keep original bilingual sorting copy while distinguishing logical entries.
    old="${records.length} ${en?'total. Sorted by the documented chronology date (issue date when it is the chronology date).':'listin. Řazení podle doloženého data chronologie (datum vydání, pokud je datem chronologie).'}"
    new="${records.length} ${en?'logical entries ('+reg.documents.length+' registered records). Sorted by the documented chronology date (issue date when it is the chronology date).':'položek ('+reg.documents.length+' evidenčních záznamů). Řazení podle doloženého data chronologie (datum vydání, pokud je datem chronologie).'}"
    require(src.count(old)==1,"OUT01 logical count boundary differs")
    src=src.replace(old,new,1)
    worker.write_text(src)


@sync.timed("worker.build")
def build_keep_assets_bundle(repo,wrangler,cfg,candidate_bytes,code_commit=BOOT_CODE,*,editorial_module=None):
    """Build only the proven runtime plus the new manifest, never the asset tree."""
    require(code_commit in (BOOT_CODE,sync.SLALOM_CODE),"unapproved runtime source")
    origin=cli(["git","-C",repo,"remote","get-url","origin"]).decode().strip()
    require(origin in ("https://github.com/"+REPO,"https://github.com/"+REPO+".git","git@github.com:"+REPO+".git"),
            "unexpected repository origin")
    with tempfile.TemporaryDirectory(prefix="canna-code-only-") as directory:
        out=Path(directory);work=out/"checkout"
        cli(["git","-C",repo,"worktree","add","--detach",work,code_commit])
        try:
            require(cli(["git","-C",work,"rev-parse","HEAD"]).decode().strip()==code_commit and
                    not cli(["git","-C",work,"status","--porcelain","--untracked-files=all"]),"production checkout not exact")
            (work/MANIFEST).write_bytes(candidate_bytes)
            install_registry_projection(work)
            install_d1_runtime_authority(work)
            install_unified_registry_authority(work)
            date_runtime=date_runtime_enabled(candidate_bytes)
            require(not date_runtime or code_commit==sync.SLALOM_CODE,"date runtime requires the existing typed Slalom code anchor")
            final_search=editorial_payload.SITE_SEARCH_MODULE_MARKER in (editorial_module or b'').splitlines(keepends=True)
            thematic_files=(install_live_thematic_views(work,code_commit,date_runtime=date_runtime,final_search=True) if final_search else install_live_thematic_views(work,code_commit,date_runtime=date_runtime))
            install_cover_chronology(work,code_commit,editorial_module)
            install_context_chronology(work,editorial_module,ch_revised=ch01_ch02_revised_manifest(candidate_bytes))
            install_out01_group(work,editorial_module)
            restoration_manifest=json.loads(candidate_bytes,object_pairs_hook=sync.capsule_contract.unique)
            # Exact A10 marker, if present, follows the existing retained
            # manifest across future builds. No marker means the historical
            # predecessor bundle and generated file inventory remain exact.
            a10_transport_spec=importlib.util.spec_from_file_location("a10_transport_contract",HERE/"a10-transport-contract.py")
            a10_transport_contract=importlib.util.module_from_spec(a10_transport_spec)
            a10_transport_spec.loader.exec_module(a10_transport_contract)
            restoration_files=a10_transport_contract.install_worker(work,restoration_manifest)
            if restoration_contract.validate_manifest(restoration_manifest):
                adapter=work/"cannainsider3/archive-restoration.mjs"
                require(not adapter.exists(),"restoration adapter already exists in pinned runtime")
                adapter.write_bytes((HERE/"archive-restoration.mjs").read_bytes())
                worker=work/"cannainsider3/unified-preview-worker.mjs"
                worker.write_text(restoration_contract.install_worker(worker.read_text(),restoration_manifest))
                restoration_files.add("cannainsider3/archive-restoration.mjs")
            if public_copy_contract.validate_manifest(restoration_manifest):
                adapter=work/"cannainsider3/public-copy-alias.mjs"
                require(not adapter.exists(),"copy alias adapter already exists in pinned runtime")
                adapter.write_bytes((HERE/"public-copy-alias.mjs").read_bytes())
                worker=work/"cannainsider3/versioned-preview-worker.mjs"
                worker.write_text(public_copy_contract.install_worker(worker.read_text(),restoration_manifest))
                restoration_files.add("cannainsider3/public-copy-alias.mjs")
            thematic_files=thematic_files|install_a35_church_card(work,editorial_module)
            global_scroll=editorial_payload.HOME_LAYOUT_MODULE_MARKER in (editorial_module or b'').splitlines(keepends=True)
            if global_scroll:thematic_files=thematic_files|(install_global_scroll(work,final_search=True) if final_search else install_global_scroll(work))
            date_tracked=set()
            if date_runtime:
                active_renderers={"scripts/render-latest-records.mjs":"7b4d1ee15cd16224edd26e172b7a8f9c63574214",
                                  "scripts/render-latest-records.test.mjs":"44ff68b21c4e0371f995a18a95a78eccb15f6795"}
                for rel,old_blob in active_renderers.items():
                    require(cli(["git","-C",work,"rev-parse",code_commit+":"+rel]).decode().strip()==old_blob,
                            "immutable predecessor latest-record renderer blob differs")
                    raw=(HERE.parent/rel).read_bytes()
                    require(bool(raw) and (work/rel).is_file(),"date renderer overlay missing")
                    if (work/rel).read_bytes()!=raw:
                        (work/rel).write_bytes(raw)
                        date_tracked.add(rel)
            # Fetch only the immutable public test anchor if not already present.
            if subprocess.run(["git","-C",str(repo),"cat-file","-e",TEST_REF+"^{commit}"],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL).returncode:
                cli(["git","-C",repo,"fetch","--no-tags","--depth=1","origin",TEST_REF])
            test_object=TEST_REF+":"+TEST_FILE
            require(cli(["git","-C",repo,"rev-parse",test_object]).decode().strip()==TEST_BLOB,"reviewed test blob mismatch")
            test_bytes=cli(["git","-C",repo,"show",test_object])
            expected_changed={"cannainsider3/canonical-live.mjs","cannainsider3/native-slalom.mjs","cannainsider3/versioned-preview-worker.mjs","cannainsider3/unified-preview-worker.test.mjs","cannainsider3/versioned-preview-worker.test.mjs"}
            expected_changed.add("cannainsider3/unified-preview-worker.mjs")
            if global_scroll:expected_changed.update({"cannainsider3/legacy-link-rewrite.mjs","cannainsider3/legacy-link-rewrite.test.mjs"})
            expected_changed.update(thematic_files)
            expected_changed.update(date_tracked)
            expected_changed.update(restoration_files)
            expected_changed.update({
                "cannainsider3/runtime-registry-contract.mjs",
                "cannainsider3/runtime-registry-contract.test.mjs",
                "cannainsider3/runtime-authority-integration.test.mjs",
            })
            if cli(["git","-C",work,"show",code_commit+":"+MANIFEST])!=candidate_bytes:expected_changed.add(MANIFEST)
            if (work/TEST_FILE).read_bytes()!=test_bytes:expected_changed.add(TEST_FILE)
            (work/TEST_FILE).write_bytes(test_bytes)
            added={"cannainsider3/runtime-registry-contract.mjs","cannainsider3/runtime-registry-contract.test.mjs","cannainsider3/runtime-authority-integration.test.mjs"}|thematic_files|restoration_files
            untracked=set(cli(["git","-C",work,"ls-files","--others","--exclude-standard"]).decode().splitlines())
            require(untracked==added,"unexpected generated runtime files")
            require((set(cli(["git","-C",work,"diff","--name-only"]).decode().splitlines())|untracked)==expected_changed,
                    "unexpected candidate code diff")
            tests=sorted((work/"cannainsider3").glob("*.test.mjs"))+[work/"scripts/render-latest-records.test.mjs"]
            cli(["node","--test",*tests],cwd=work)
            # Wrangler is used exclusively as the local bundler. No asset
            # settings, provider credentials or binding values are needed.
            build=work/"cannainsider3/wrangler.code-only.json"
            entry="versioned-preview-worker.mjs"
            if editorial_module is not None:
                entry=install_editorial_entry(work/"cannainsider3",editorial_module)
            build.write_text(json.dumps({"name":WORKER,"main":entry,
                                         "compatibility_date":cfg["compatibility_date"],
                                         "compatibility_flags":cfg.get("compatibility_flags",[])}))
            dest=out/"bundle"
            env={k:v for k,v in os.environ.items() if not k.startswith("CLOUDFLARE_")}
            env["WRANGLER_SEND_METRICS"]="false"
            cli(["node",wrangler,"versions","upload","--dry-run","--config",build,"--outdir",dest],cwd=work,env=env)
            return read_single_worker_bundle(dest,entry=entry)
        finally:
            cli(["git","-C",repo,"worktree","remove","--force",work])

def install_editorial_entry(work,contents):
    require(type(contents) is bytes and 0<len(contents)<=3*1024*1024,"invalid generated editorial module")
    has_cover=contents.endswith(editorial_payload.COVER_MODULE_MARKER)
    has_catalog=contents.endswith(editorial_payload.CATALOG_MODULE_MARKER+editorial_payload.COVER_MODULE_MARKER)
    paths={"editorial-projection-data.mjs":contents,
           "editorial-retained-assets.mjs":(HERE/"editorial-retained-assets.mjs").read_bytes(),
           "versioned-editorial-worker.mjs":b"""import app from './versioned-preview-worker.mjs';
import {makeEditorialProjection,withEditorialAssets} from './editorial-retained-assets.mjs';
import {editorialManifest,editorialFiles} from './editorial-projection-data.mjs';
let exact;
export default {fetch(request,env,ctx){
 exact??=makeEditorialProjection(editorialManifest,editorialFiles).then(p=>withEditorialAssets(app,p));
 return exact.then(handler=>handler.fetch(request,env,ctx));
}};
"""}
    if has_cover:
        paths["editorial-retained-cover.mjs"]=(HERE/"editorial-retained-cover.mjs").read_bytes()
        entry=paths["versioned-editorial-worker.mjs"]
        paths["versioned-editorial-worker.mjs"]=entry.replace(
            b"import {makeEditorialProjection,withEditorialAssets} from './editorial-retained-assets.mjs';",
            b"import {withEditorialAssets} from './editorial-retained-assets.mjs';\n"
            b"import {makeCoverProjection as makeEditorialProjection} from './editorial-retained-cover.mjs';")
    if has_catalog:
        paths["institution-catalog-assets.mjs"]=(HERE/"institution-catalog-assets.mjs").read_bytes()
        paths["versioned-editorial-worker.mjs"]=paths["versioned-editorial-worker.mjs"].replace(
            b"import {makeCoverProjection as makeEditorialProjection} from './editorial-retained-cover.mjs';",
            b"import {makeCatalogProjection as makeEditorialProjection} from './institution-catalog-assets.mjs';")
    if editorial_payload.a35_module(contents):
        paths["a35-translation-assets.mjs"]=(HERE/"a35-translation-assets.mjs").read_bytes()
        if not has_catalog:paths["institution-catalog-assets.mjs"]=(HERE/"institution-catalog-assets.mjs").read_bytes()
        keep=(b"makeCatalogProjection as makeEditorialProjection} from './institution-catalog-assets.mjs';" if has_catalog else
              b"makeCoverProjection as makeEditorialProjection} from './editorial-retained-cover.mjs';")
        entry=paths["versioned-editorial-worker.mjs"]
        require(entry.count(keep)==1,"A35 exact editorial adapter seam differs")
        paths["versioned-editorial-worker.mjs"]=entry.replace(keep,
            b"makeA35Projection as makeEditorialProjection} from './a35-translation-assets.mjs';",1)
    if editorial_payload.HOME_LAYOUT_MODULE_MARKER in contents.splitlines(keepends=True):
        require(editorial_payload.a35_module(contents) and has_catalog,"shared home CSS requires exact A35/catalog runtime")
        paths["home-layout-assets.mjs"]=(HERE/"home-layout-assets.mjs").read_bytes()
        current=b"makeA35Projection as makeEditorialProjection} from './a35-translation-assets.mjs';"
        entry=paths["versioned-editorial-worker.mjs"]
        require(entry.count(current)==1,"shared home CSS runtime entry differs")
        paths["versioned-editorial-worker.mjs"]=entry.replace(current,
            b"makeHomeLayoutProjection as makeEditorialProjection} from './home-layout-assets.mjs';",1)
    if editorial_payload.SITE_SEARCH_MODULE_MARKER in contents.splitlines(keepends=True):
        require(editorial_payload.HOME_LAYOUT_MODULE_MARKER in contents.splitlines(keepends=True) and has_catalog,"final search requires exact previous runtime chain")
        paths["site-search-assets.mjs"]=(HERE/"site-search-assets.mjs").read_bytes()
        require(hashlib.sha256(paths["site-search-assets.mjs"]).hexdigest()==editorial_successor_live_validator().final_search_contract().WRAPPER_SHA,"exact reviewed site-search wrapper differs")
        current=b"makeHomeLayoutProjection as makeEditorialProjection} from './home-layout-assets.mjs';"
        entry=paths["versioned-editorial-worker.mjs"]
        require(entry.count(current)==1,"final search exact entry differs")
        paths["versioned-editorial-worker.mjs"]=entry.replace(current,b"makeSiteSearchProjection as makeEditorialProjection} from './site-search-assets.mjs';",1)
    for path,b in paths.items():
        with (work/path).open("xb") as f:f.write(b)
    return "versioned-editorial-worker.mjs"


# Fixed forensic scope for the exact failed source-only release. No arbitrary
# provider target, caller-supplied path, coordinates, or write operations.
FAILED_319_OLD="b3bda7ea-9f39-46fd-877a-2e9fa4d5ff59"
FAILED_319_VERSION="e8c22e5c-a79f-4b8a-bd10-69aee49e06b5"
FAILED_319_MODULE="3f61322e1e1d99582d51496f0a299c39f00056257a3b13aeb24d9ef8c7ada0cc"
FAILED_319_SNAPSHOT="72a23cd8ecb99079192173c1e4d611466c800eb404b2f803d3a9449b5c7c9d68"
FAILED_319_COMPARATOR="6a3ed6b1fd3ce14dc5ddfb76cd969f2e04a5c332825e4419c28cafdd2a18e83c"

def failed_319_preview_origin(worker,version):
    settings=worker.get("subdomain") or {}
    if settings.get("previews_enabled") is not True:return None
    suffix=settings.get("preview_url_suffix") or ""
    if not re.fullmatch(re.escape(WORKER)+r"\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.workers\.dev",suffix):
        return None
    expected="https://"+FAILED_319_VERSION[:8]+"-"+suffix
    return expected if any(x in (expected,expected+"/") for x in (version.get("urls") or [])) else None

def failed_319_preview_probe(origin):
    opener=urllib.request.build_opener(sync.R2NoRedirect())
    def read(path):
        url=origin+path
        req=urllib.request.Request(url,method="GET",headers={"Cache-Control":"no-cache",
            "User-Agent":"CannaInsider-public-sync-readback/1.0"})
        if path.startswith("/snapshot/"):req.add_header("Accept","application/octet-stream")
        try:
            response=opener.open(req,timeout=15)
        except urllib.error.HTTPError as error:
            response=error
        except (urllib.error.URLError,TimeoutError):
            return {"transport_error":True},None
        with response:
            d=public_readback_mismatch(path,url,FAILED_319_VERSION,response)
            d["redirect_offered"]=300<=response.status<400 and bool(response.headers.get("Location"))
            exact=(d["status"]==200 and d["final_url_exact"] and d["actual_version"]==FAILED_319_VERSION)
            body=response.read(2*1024*1024+1) if exact else b""
            return d,body if 0<len(body)<=2*1024*1024 else None
    live,l=read("/en.html")
    raw,h=read("/snapshot/en.html")
    exact=h is not None and len(h)==834433 and sha(h)==FAILED_319_SNAPSHOT
    same=False
    if exact and l is not None:
        try:same=verified_editorial_section(h,"/en.html")==verified_editorial_section(l,"/en.html")
        except ValueError:pass
    return {"live_en":live,"snapshot_en":raw,"snapshot_verified":exact,"live_editorial_section_verified":same}

EXPLORER_RUM_ZONE="3e7705027de76b25b7e94bab3127cf75"
EXPLORER_RUM_HOSTS=("cannainsider.eu","www.cannainsider.eu")

def classify_public_rum_beacon(raw,ray):
    """Classify the public automatic beacon without disclosing markup or token."""
    tags=[m for m in re.finditer(rb"<script\b[^>]*>[^<]*</script\s*>",raw,re.I)
          if re.search(rb"""\bsrc\s*=\s*['"]https://static\.cloudflareinsights\.com/beacon\.min\.js(?:[/?#][^'"\s]*)?['"]""",
                       m.group().split(b">",1)[0],re.I)]
    if not tags:return {"status":"not_seen"}
    if len(tags)!=1:return {"status":"ambiguous_multiple_beacons","count":len(tags)}
    match=tags[0];tag=match.group();tail=raw.lower().rfind(b"</body>")
    ray_prefix=ray.split("-",1)[0].encode("ascii") if re.fullmatch(r"[a-fA-F0-9]{12,24}-[A-Z]{3}",ray or "") else b""
    return {"status":"cloudflare_rum_beacon","size":len(tag),"sha256":sha(tag),"offset":match.start(),
            "before_body_close":tail>=match.end() and not raw[match.end():tail].strip(),
            "data_cf_beacon":b"data-cf-beacon" in tag.lower(),"contains_ray_prefix":bool(ray_prefix and ray_prefix in tag)}

def capture_explorer_rum_scope(account,zone,audit_token,publisher_token):
    if not re.fullmatch(r"[0-9a-f]{32}",account or "") or zone!=EXPLORER_RUM_ZONE:
        return {"status":"unverified_exact_configured_zone"}
    site_url="/accounts/"+account+"/rum/site_info/list"
    zone_url="/zones/"+zone+"/rulesets/phases/http_config_settings/entrypoint"
    opener=urllib.request.build_opener(sync.R2NoRedirect())
    def cloud_get(path):
        seen=set()
        for token in (audit_token,publisher_token):
            if not token or token in seen or any(c.isspace() for c in token):continue
            seen.add(token)
            url="https://api.cloudflare.com/client/v4"+path
            req=urllib.request.Request(url,method="GET",headers={"Authorization":"Bearer "+token,"Accept":"application/json"})
            try:
                with opener.open(req,timeout=12) as res:
                    if res.status!=200 or res.geturl()!=url:return "unverified_response",None
                    payload=res.read(1024*1024+1)
            except urllib.error.HTTPError as error:
                status=error.code;error.close()
                if status in (401,403):continue
                return "http_"+str(status),None
            except (urllib.error.URLError,TimeoutError):
                return "unverified_transport",None
            try:d=json.loads(payload) if len(payload)<=1024*1024 else {}
            except ValueError:return "unverified_envelope",None
            if not isinstance(d,dict) or d.get("success") is not True or d.get("errors"):
                return "unverified_envelope",None
            result=d.get("result")
            info=d.get("result_info") or {}
            if isinstance(result,list) and isinstance(info,dict) and type(info.get("total_count")) is int and info["total_count"]>len(result):
                return "unverified_incomplete_results",None
            return "readable",result
        return "permission_unverified_or_denied",None
    cfg_status,config=cloud_get(zone_url)
    rum_status,sites=cloud_get(site_url)
    result={"site_scope_status":rum_status,"configuration_scope_status":cfg_status}
    if sites is not None:
        if not isinstance(sites,list):result["site_status"]="unverified_shape"
        else:
            selected=[x for x in sites if isinstance(x,dict) and isinstance(x.get("ruleset"),dict)
                      and x["ruleset"].get("zone_tag")==zone]
            if not selected:result["site_status"]="no_exact_zone_site_reported"
            elif len(selected)!=1:result["site_status"]="unverified_ambiguous_zone_sites"
            else:
                site=selected[0];rs=site["ruleset"]
                result["site_status"]="exact_zone_site"
                result["auto_install"]=site.get("auto_install") if type(site.get("auto_install")) is bool else None
                result["rum_ruleset_enabled"]=rs.get("enabled") if type(rs.get("enabled")) is bool else None
                ident=rs.get("id","")
                if isinstance(ident,str) and (UUID.fullmatch(ident) or re.fullmatch(r"[0-9a-f]{32}",ident)):
                    status,extra=cloud_get("/accounts/"+account+"/rum/v2/"+ident+"/rules")
                    result["rum_rules_scope_status"]=status
                    if isinstance(extra,dict) and isinstance(extra.get("rules"),list):
                        result["exact_public_host_rule_counts"]={h:sum(isinstance(r,dict) and r.get("host")==h
                            for r in extra["rules"]) for h in EXPLORER_RUM_HOSTS}
    if isinstance(config,dict) and config.get("phase")=="http_config_settings" and isinstance(config.get("rules"),list):
        result["configured_disable_rum_values"]=[r["action_parameters"]["disable_rum"] for r in config["rules"]
            if isinstance(r,dict) and r.get("enabled") is not False and r.get("action")=="set_config"
            and isinstance(r.get("action_parameters"),dict) and type(r["action_parameters"].get("disable_rum")) is bool]
        result["configuration_expressions_evaluated"]=False
    elif config==[]:
        result["configuration_entrypoint_reported_empty"]=True

    result["public_baseline"]={}
    for host in EXPLORER_RUM_HOSTS:
        url="https://"+host+"/en.html"
        req=urllib.request.Request(url,method="GET",headers={"Cache-Control":"no-cache",
            "User-Agent":"CannaInsider-public-sync-readback/1.0"})
        try:
            with opener.open(req,timeout=12) as response:
                diag=public_readback_mismatch("/en.html",url,FAILED_319_OLD,response)
                if diag["status"]==200 and diag["final_url_exact"] and diag["actual_version"]==FAILED_319_OLD:
                    raw=response.read(2*1024*1024+1)
                    diag["beacon"]=classify_public_rum_beacon(raw,diag["cf_ray"]) if len(raw)<=2*1024*1024 else {"status":"unverified_large_response"}
                else:diag["beacon"]={"status":"unverified_response_identity"}
        except urllib.error.HTTPError as error:
            status=error.code;error.close();diag={"status":status,"beacon":{"status":"unverified_http_response"}}
        except (urllib.error.URLError,TimeoutError):
            diag={"beacon":{"status":"unverified_transport"}}
        result["public_baseline"][host]=diag
    return result


def capture_failed_editorial_319():
    require(os.environ.get("GITHUB_ACTIONS")=="true" and os.environ.get("GITHUB_EVENT_NAME")=="workflow_dispatch"
            and os.environ.get("GITHUB_REF")=="refs/heads/main" and os.environ.get("GITHUB_REPOSITORY")==REPO,
            "exact editorial 319 probe requires protected manual invocation")
    account=os.environ.get("CLOUDFLARE_ACCOUNT_ID");token=os.environ.get("CLOUDFLARE_API_TOKEN")
    worker_id=os.environ.get("CANNAINSIDER_WORKER_ID")
    require(re.fullmatch(r"[a-f0-9]{32}",worker_id or ""),"missing exact worker configuration")
    prefix="/accounts/"+(account or "")+"/workers/"
    endpoint=prefix+"workers/"+worker_id
    def guard():
        active=cf_read(account,token,prefix+"scripts/"+WORKER+"/deployments").get("deployments",[])
        latest=cf_version_api(account,token,"GET","?per_page=1").get("items",[])
        require(active and parse_active(active[0])==FAILED_319_OLD
                and len(latest)==1 and latest[0].get("id")==FAILED_319_VERSION,"exact #319 probe anchor changed")
    guard()
    worker=cf_read(account,token,endpoint)
    require(worker.get("name")==WORKER,"exact #319 probe Worker differs")
    version=cf_read(account,token,endpoint+"/versions/"+FAILED_319_VERSION+"?include=modules")
    verify_provider_worker_module(version,FAILED_319_VERSION,FAILED_319_MODULE)
    settings=worker.get("subdomain") or {}
    origin=failed_319_preview_origin(worker,version)
    report={"rollback_active_verified":True,"latest_inactive_verified":True,"candidate_module_sha256":FAILED_319_MODULE,
             "preview_explicitly_enabled":settings.get("previews_enabled") is True,
             "preview_suffix_present":bool(settings.get("preview_url_suffix")),
             "exact_version_url_available":origin is not None,
             "observability_enabled":(worker.get("observability") or {}).get("enabled") is True}
    if origin:report["preview"]=failed_319_preview_probe(origin)
    try:
        absent=sync.r2_read("legacy-public-mirror/"+FAILED_319_COMPARATOR+".pdf",
                            expected_identity=(FAILED_319_COMPARATOR,1423438))
        r2_status="absent" if absent else "verified"
    except (ValueError,urllib.error.URLError,TimeoutError):
        # Record this independent GET observation without emitting error data.
        # Neither absence nor an unverified response grants write permission.
        r2_status="unverified_blocked"
    report["r2_comparator_status"]=r2_status
    report["explorer_rum_scope"]=capture_explorer_rum_scope(account,os.environ.get("CANNAINSIDER_ZONE_ID"),
                                       os.environ.get("CLOUDFLARE_AUDIT_API_TOKEN"),token)
    guard()
    print("FAILED_319_GET_ONLY "+json.dumps(report,sort_keys=True),flush=True)


def retained_editorial_scope(capsule):
    web=capsule.get("web_assets")
    return bool(web and not capsule.get("documents") and set(web["paths"]) in
                tuple(map(set,(editorial_payload.PATHS,*editorial_payload.CURRENT_PATHS))))

def require_retained_editorial_scope(capsule):
    web=capsule.get("web_assets")
    if web and ((EDITORIAL_DISTINCT_PATHS|{editorial_payload.CATALOG_PATH,editorial_payload.A35_PATH,editorial_payload.SITE_SEARCH_PATH}).intersection(web["paths"])):
        require(retained_editorial_scope(capsule),"editorial assets may not enter the broad/full or document upload path")


def editorial_provider_digest(prior):
    digest=prior.get("runtime_module_sha256") or (prior.get("orphan_proof") or {}).get("module_sha256")
    require(sync.SHA.fullmatch(digest or ""),"retained editorial needs independently authenticated prior Worker module identity")
    return digest


def predecessor_editorial_digest(prior,run_id,head,rebuild):
    if prior.get("runtime_module_sha256") or (prior.get("orphan_proof") or {}).get("module_sha256"):
        return editorial_provider_digest(prior)
    # First adoption on a normal direct receipt may predate module fields.
    # Rebuild only the code from the authenticated producer, never static assets.
    run=sync.run_checked(run_id,sync.DIRECT_PUBLISH)
    producer=prior.get("recovered_head") or run["head_sha"]
    require(sync.COMMIT.fullmatch(producer) and sync.api("compare/"+producer+"..."+head).get("status") in ("identical","ahead"),
            "editorial prior code producer not retained on protected main")
    rebuilt=rebuild(producer)
    require(type(rebuilt) is bytes and rebuilt,"independent prior Worker code reconstruction unavailable")
    return sha(rebuilt)


def read_editorial_overlay(web,artifact,prior_version,prior_release,prior_run,git_reader=git_file,*,prior_overlay=None,catalog_read=None,a35_read=None,a11_recovery_version=None):
    raw=sync.api("actions/artifacts/"+str(artifact["id"])+"/zip",raw=True)
    require(0<len(raw)<=8*1024*1024 and sha(raw)==web["artifact_sha256"],"protected editorial ZIP digest differs")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        require(len(z.namelist())==2 and set(z.namelist())=={"editorial-payload.zip","editorial-proof.json"}
                and 0<z.getinfo("editorial-payload.zip").file_size<=5*1024*1024
                and 0<z.getinfo("editorial-proof.json").file_size<=4096,"protected editorial ZIP has unexpected contents")
        inner=z.read("editorial-payload.zip")
        proof=json.loads(z.read("editorial-proof.json"))
    source=web["source_sha"]
    base_proof={"source_sha":source,"prior_worker_version":prior_version,"prior_release_sha":prior_release,
                "prior_receipt_run":prior_run,"payload_sha256":sha(inner)}
    first_search=(editorial_payload.SITE_SEARCH_PATH in web["paths"] and editorial_payload.SITE_SEARCH_PATH not in ((prior_overlay or {}).get("files") or {}))
    if first_search:
        contract=editorial_successor_live_validator().final_search_contract()
        require(a11_recovery_version is None,"final search enrollment cannot use A11 recovery peer")
        intent=json.loads(git_reader(contract.INTENT,source),object_pairs_hook=sync.capsule_contract.unique)
        contract.intent_check(intent)
        require(intent["prior_receipt_run"]==prior_run and intent["prior_worker_version"]==prior_version and intent["prior_release_sha"]==prior_release,"final search immutable intent differs from requested prior")
        verified=sync.receipt_for(prior_run,evidence=True)
        anchor_receipt=json.loads(verified.raw)
        base_proof.update(contract.receipt_anchor(intent,anchor_receipt,verified.raw,authenticated_run=verified.run_id))
        require(anchor_receipt.get("editorial_overlay")==prior_overlay,"final search actual prior retained overlay differs")
        # Same Worker does not prove that the typed D1 pointer is unchanged.
        for host in sync.HOSTS:
            release=json.loads(read_public(host,"/api/release",prior_version)[0])
            contract.verify_release(base_proof,release,intent)
    manifest,files=editorial_payload.verify_artifact(inner,source,sha(inner),web["paths"])
    out01_marker=OUT01_GROUP_MARKER.decode("ascii")
    new_marker=[files[p].count(out01_marker) for p in ("index.html","en.html")]
    require(new_marker in ([0,0],[1,1]),"OUT01 retained marker partial or duplicate")
    first_out01=False
    if new_marker==[1,1]:
        require(prior_overlay is not None,"OUT01 requires prior retained overlay")
        old_marker=[]
        for p in ("index.html","en.html"):
            old=git_reader(editorial_payload.GIT_PREFIX+p,prior_overlay["payload_source_sha"],prior_overlay["files"][p]["git_blob"])
            require(sha(old)==prior_overlay["files"][p]["sha256"],"OUT01 immutable prior home differs")
            old_marker.append(old.count(OUT01_GROUP_MARKER))
        require(old_marker in ([0,0],[1,1]),"OUT01 prior retained marker partial or duplicate")
        first_out01=old_marker==[0,0]
    if first_out01:
        require(not first_search and a11_recovery_version is None,"OUT01 first enrollment cannot combine unrelated activation")
        contract=editorial_successor_live_validator().out01_contract();contract.require_protected_bound()
        intent=json.loads(git_reader(contract.INTENT,source),object_pairs_hook=sync.capsule_contract.unique)
        contract.intent_check(intent)
        verified=sync.receipt_for(prior_run,evidence=True);anchor_receipt=json.loads(verified.raw)
        proof_anchor=contract.receipt_anchor(intent,anchor_receipt,verified.raw,authenticated_run=verified.run_id)
        require(anchor_receipt.get("editorial_overlay")==prior_overlay and intent["prior_worker_version"]==prior_version and intent["prior_release_sha"]==prior_release,"OUT01 prior apply anchor differs")
        contract.verify_audit_proof(proof,source,sha(inner),proof_anchor)
        seen={h:{} for h in sync.HOSTS}
        for h in sync.HOSTS:
            for k,path in contract.PUBLIC_PATHS.items():
                seen[h][k]=read_public(h,path,prior_version)[0]
            contract.verify_release(proof_anchor,json.loads(seen[h]["release"]),intent)
        contract.verify_public(proof_anchor,seen)
        require(set(manifest)==set(contract.TARGET) and all(sha(editorial_payload.source_bytes(p,files[p]))==contract.TARGET[p]["sha256"] for p in manifest),"OUT01 exact candidate retained overlay differs")
    else:
        require(proof==base_proof,"protected editorial proof does not bind the exact production anchor")
    catalog=editorial_payload.CATALOG_PATH
    a35=editorial_payload.A35_PATH
    previous=(prior_overlay or {}).get("files") or {}
    extensions={catalog,a35}
    require((set(previous)&extensions)<=set(manifest),"retained extension cannot be removed")
    added=(set(manifest)-set(previous))&extensions
    if added:
        require(len(added)==1 and set(previous) in tuple(map(set,editorial_payload.CURRENT_PATHS))
                and set(manifest)==set(previous)|added
                and all(previous[p]["sha256"]==manifest[p]["sha256"] and previous[p]["size"]==manifest[p]["size"]
                        for p in previous),
                "extension-only asset release would alter previously retained content")
    require(editorial_payload.HOME_LAYOUT_PATH not in previous or editorial_payload.HOME_LAYOUT_PATH in manifest,
            "shared home stylesheet cannot be removed")
    if editorial_payload.HOME_LAYOUT_PATH in manifest and editorial_payload.HOME_LAYOUT_PATH not in previous:
        allowed=editorial_successor_live_validator().HOME_LAYOUT_CHANGES
        require(set(previous)==set(editorial_payload.A35_CATALOG_PATHS) and set(manifest)==set(editorial_payload.HOME_LAYOUT_PATHS)
            and {p for p in previous if previous[p]["sha256"]!=manifest[p]["sha256"]}|{editorial_payload.HOME_LAYOUT_PATH}==allowed,
            "shared home stylesheet enrollment differs from exact 18-to-19 scope")
    site_search=editorial_payload.SITE_SEARCH_PATH
    require(site_search not in previous or site_search in manifest,"retained site-search may not be removed")
    if site_search in manifest and site_search not in previous:
        editorial_successor_live_validator().final_search_contract().exact_enrollment(previous,manifest)
    # A11 recovery may observe the authenticated old OR exact inactive
    # successor now serving. Only unchanged retained catalog/A35 invariants
    # can use that peer; artifact proof remains bound to actual prior version.
    if a11_recovery_version is not None:
        require(UUID.fullmatch(a11_recovery_version) and set(previous)==set(manifest)==set(editorial_payload.HOME_LAYOUT_PATHS)
            and all(previous[p]["sha256"]==manifest[p]["sha256"] and previous[p]["size"]==manifest[p]["size"] for p in (catalog,a35)),
            "A11 recovery peer may verify only unchanged retained extensions")
    observed_version=a11_recovery_version or prior_version
    if catalog in manifest:
        read=catalog_read or read_recipient_public
        expected=previous[catalog]["sha256"] if catalog in previous else editorial_payload.CATALOG_PRIOR_SHA256
        if catalog in previous:
            require(expected in (editorial_payload.CATALOG_SHA256,editorial_payload.CATALOG_DIA_SHA256),
                    "unreviewed retained catalog predecessor")
            if manifest[catalog]["sha256"]!=expected:
                contract=editorial_successor_live_validator()
                intent=json.loads(git_reader(contract.INTENT,source),object_pairs_hook=sync.capsule_contract.unique)
                editorial_payload.verify_dia_catalog_transition(previous,manifest,intent=intent,prior_run=prior_run)
        for host in sync.HOSTS:
            raw,version=read(host,"/"+catalog)
            require(version==observed_version and sha(raw)==expected,"prior live institution catalog differs")
    if a35 in manifest:
        read=a35_read or read_public
        expected=editorial_payload.A35_SHA256 if a35 in previous else editorial_payload.A35_PRIOR_SHA256
        for host in sync.HOSTS:
            raw,headers=read(host,"/"+a35,observed_version)
            require(sha(raw)==expected and "javascript" in headers.get("Content-Type","").lower(),
                    "prior live translation script differs")
    descriptor={"design_source_sha":source,"payload_source_sha":source,"audit_run":web["audit_run"],
                "artifact_sha256":web["artifact_sha256"],"files":{}}
    for path in editorial_payload.inventory(web["paths"]):
        b=git_reader(editorial_payload.GIT_PREFIX+path,source)
        require(editorial_payload.source_bytes(path,files[path])==b,"protected editorial bytes differ from immutable Git payload")
        oid=hashlib.sha1(b"blob "+str(len(b)).encode("ascii")+b"\0"+b).hexdigest()
        descriptor["files"][path]={**manifest[path],"git_blob":oid}
    return descriptor,editorial_payload.payload_module(source,manifest,files)


def prepare_retained_editorial_version(prior,anchor,active,latest,details,build,upload,reader,*,first=None,prior_digest=None,before_target_build=None):
    """Reuse the one strict code-only uploader; never supply an assets directory."""
    require(active()==latest()==anchor,"retained assets require exact active/latest before build")
    prior_module=prior_digest() if prior_digest is not None else editorial_provider_digest(prior)
    old_details=details(anchor)
    verify_provider_worker_module(old_details,anchor,prior_module)
    if first is not None:
        descriptor,data=first()
    else:
        descriptor=prior.get("editorial_overlay")
        data=editorial_payload.retain_overlay_from_verified_receipt(prior,anchor,prior_module,active(),latest(),reader)
    require(descriptor is not None and type(data) is bytes and data,"missing retained editorial continuation")
    if before_target_build is not None:before_target_build(descriptor,data,prior_module)
    bundle=build(data)
    probes=editorial_target_probes(descriptor)
    require(active()==latest()==anchor,"retained assets changed during build")
    new=upload(bundle)
    new_details=details(new)
    verify_provider_worker_module(new_details,new,sha(bundle),expected_bundle=bundle)
    old_assets=old_details.get("assets") or {}
    new_assets=new_details.get("assets") or {}
    old_inventory=old_assets.get("asset_manifest_sha256")
    new_inventory=new_assets.get("asset_manifest_sha256")
    # Optional provider digest is useful only as an equality canary. Never
    # guess the provider serialization or recreate an asset inventory from it.
    if old_inventory is not None or new_inventory is not None:
        require(sync.SHA.fullmatch(old_inventory or "") and old_inventory==new_inventory,
                "provider retained asset manifest identity changed")
    return new,descriptor,bundle,probes


def verified_orphan_editorial(prior,anchor,active,details,reader=git_file):
    """Prove the old active module before loading immutable bytes; caller must also prove sole inactive successor."""
    descriptor=prior.get("editorial_overlay")
    if descriptor is None:return None,None
    require(active()==anchor,"orphan editorial active version changed")
    digest=editorial_provider_digest(prior)
    verify_provider_worker_module(details(anchor),anchor,digest)
    return descriptor,editorial_payload.immutable_overlay_from_verified_receipt(prior,anchor,digest,reader)


def editorial_proof_digest(record,descriptor):
    expected=sync.snapshot_digest(descriptor) if descriptor else None
    require(record.get("editorial_overlay_sha256")==expected,"durable orphan editorial identity differs")


def editorial_target_probes(descriptor):
    return {(h,"/snapshot/"+p):descriptor["files"][p]["sha256"] for h in sync.HOSTS for p in editorial_payload.inventory(descriptor["files"])}


# Fixed public runtime scroll resource identity (not a retained source asset).
# These are the exact bytes emitted by global-scroll.mjs; tested independently.
SCROLL_ASSETS={
    "/explorer/back-to-top.js":("84a7562c0325ca97877cab60a828e38ae4d4fe5e1bba08230f729e332b45db46",4009,"application/javascript"),
    "/explorer/back-to-top.css":("10c6f4c1c0bdea3d6d43933bd6e16515b3ad9d4c9f34ea1ed6e37ca3496c2f08",765,"text/css"),
}
SCROLL_MARKUP=(b'<link rel="stylesheet" href="/explorer/back-to-top.css" data-ci-scroll-style="r8.1">'
               b'<script src="/explorer/back-to-top.js" defer data-ci-scroll-runtime="r8.1"></script>')
SCROLL_MARKERS=(b'data-ci-scroll-style="r8.1"',b'data-ci-scroll-runtime="r8.1"')
SCROLL_ABSENT_SNAPSHOT_ALIASES=("/web/snapshot/explorer/index.html",
                                "/ai-advocate-evidence-lab/web/snapshot/explorer/index.html")
SCROLL_PDF_SAMPLE=("doc-cz-2026-12-14-msp-stav-ctyr-spz","/documents/2026-12-14/2026-12-14-msp-stav-ctyr-spz.pdf",
                   "452baecae1ee4a05648113c7b8423e1e987a64f91391ae070aa98ae090ab34b6",17388)

def scroll_enabled(descriptor):
    return bool(descriptor and "home-layout.css" in descriptor["files"])

def scroll_marks(raw,enabled):
    require(all(raw.count(marker)==int(enabled) for marker in SCROLL_MARKERS)
            and raw.count(SCROLL_MARKUP)==int(enabled),"R8.1 exact runtime scroll marker differs")

def strip_scroll_terminal(live):
    # The complete fixed insertion must be immediately before the single
    # closing body (or before the already pinned provider RUM). No removal of
    # arbitrary scripts, styles, whitespace, or interior source modifications.
    scroll_marks(live,True)
    at=live.index(SCROLL_MARKUP);after=live[at+len(SCROLL_MARKUP):]
    end=b"</body></html>\n"
    require(after==end or (after.endswith(end) and len(after)-len(end) in (EXPLORER_EXACT_RUM_SIZE,EXPLORER_EXACT_RUM_SIZE+1)
             and sha(after[:EXPLORER_EXACT_RUM_SIZE])==EXPLORER_EXACT_RUM_SHA256
             and after[EXPLORER_EXACT_RUM_SIZE:-len(end)] in (b"",b"\n")),
            "R8.1 scroll markup not at exact terminal boundary")
    return live[:at]+after

def scroll_http_read(host,path,method,version,status,*,peer=None):
    require(host in sync.HOSTS and UUID.fullmatch(version) and method in ("GET","HEAD")
            and (path in SCROLL_ASSETS or path in SCROLL_ABSENT_SNAPSHOT_ALIASES)
            and status in (200,404) and (path in SCROLL_ASSETS or (status==404 and method=="HEAD")),
            "R8.1 read outside fixed public route scope")
    url=host+path
    req=urllib.request.Request(url,method=method,headers={"Cache-Control":"no-cache","User-Agent":"CannaInsider-public-sync-readback/1.0"})
    try:
        # GET uses the existing bounded transient retry; HEAD never retries a
        # transport failure. A known stale peer can retry via the outer gate.
        resp=(sync.open_public_get(req,timeout=30) if method=="GET" else
              urllib.request.build_opener(NoRedirect()).open(req,timeout=30))
    except urllib.error.HTTPError as error:
        if error.code!=404:raise
        resp=error
    with resp as r:
        observed=r.headers.get("X-CannaInsider-Version")
        if peer and peer!=version and observed==peer and r.status in (200,404) and r.geturl()==url:
            raise RecipientPropagationPending(host+path)
        require(r.status==status and r.geturl()==url and observed==version,
                "R8.1 fixed route runtime/status mismatch "+host+path)
        raw=r.read(16385)
        require(len(raw)<=16384,"R8.1 fixed route response too large")
        return raw,r.headers

def verify_scroll_assets(version,enabled,*,peer=None,reader=None):
    reader=scroll_http_read if reader is None else reader
    tasks=[(host,path,method,pin,size,mime) for host in sync.HOSTS
           for path,(pin,size,mime) in SCROLL_ASSETS.items()
           for method in (("GET","HEAD") if enabled else ("HEAD",))]
    def check(task):
        host,path,method,pin,size,mime=task
        raw,headers=reader(host,path,method,version,200 if enabled else 404,peer=peer)
        require(headers.get("X-CannaInsider-Version")==version,"R8.1 resource version changed")
        if enabled:
            require(headers.get("Content-Type","").split(";",1)[0].strip().lower()==mime
                    and headers.get("X-Content-Type-Options","").lower()=="nosniff","R8.1 resource MIME/nosniff mismatch")
            size_header=headers.get("Content-Length")
            require(size_header is None or size_header==str(size),"R8.1 resource length mismatch")
            require((len(raw)==size and sha(raw)==pin) if method=="GET" else raw==b"",
                    "R8.1 resource bytes mismatch")
        else:require(raw==b"","R8.1 absent resource HEAD returned body")
        return {"host":host,"path":path,"method":method,"status":200 if enabled else 404,
                "sha256":pin if enabled and method=="GET" else None,"version":version}
    proof=sync.parallel_reads(check,tasks,workers=4)
    print("R8_1_SCROLL_ASSETS "+json.dumps(proof,sort_keys=True),file=sys.stderr,flush=True)

def verify_scroll_snapshot_aliases(version,descriptor,*,read=None,peer=None,reader=None):
    read=read_public if read is None else read
    reader=scroll_http_read if reader is None else reader
    pin=descriptor["files"]["explorer/index.html"]["sha256"]
    def check(host):
        # Raw snapshot is legitimately supported under root and the legacy
        # repo prefix. /web/snapshot and repo-prefix+/web/snapshot are frozen
        # fallback 404s; leave them exactly as the old active Worker did.
        raw,headers=read(host,"/ai-advocate-evidence-lab/snapshot/explorer/index.html",version)
        require(sha(raw)==pin and headers.get("Content-Type","").split(";",1)[0].strip().lower()=="text/html",
                "R8.1 raw historical alias differs")
        scroll_marks(raw,False)
        for path in SCROLL_ABSENT_SNAPSHOT_ALIASES:
            body,headers=reader(host,path,"HEAD",version,404,peer=peer)
            require(body==b"" and headers.get("X-CannaInsider-Version")==version,"R8.1 absent snapshot alias differs")
    sync.parallel_reads(check,list(sync.HOSTS),workers=2)

def verify_scroll_pdf(version,canonical,*,read=None):
    read=read_public if read is None else read
    item,path,pin,size=SCROLL_PDF_SAMPLE
    row=sync.by_id(canonical)[item]["public"]
    require(row.get("pdf")==path[1:] and row.get("sha256")==pin and row.get("source_public_size_bytes")==size,
            "R8.1 exact fixed PDF canary identity changed")
    def check(host):
        raw,headers=read(host,path,version)
        require(len(raw)==size and sha(raw)==pin and headers.get("Content-Type","").split(";",1)[0].strip().lower()=="application/pdf",
                "R8.1 exact fixed PDF canary differs")
    sync.parallel_reads(check,list(sync.HOSTS),workers=2)
    print("R8_1_SCROLL_PDF "+json.dumps({"version":version,"sha256":pin,"size":size,"hosts":list(sync.HOSTS)}),file=sys.stderr,flush=True)

def verify_scroll_rollback(version,descriptor,*,read=None,peer=None):
    enabled=scroll_enabled(descriptor);read=read_public if read is None else read
    verify_scroll_assets(version,enabled,peer=peer)
    for host in sync.HOSTS:
        raw,headers=read(host,"/snapshot/explorer/index.html",version)
        require(sha(raw)==descriptor["files"]["explorer/index.html"]["sha256"],"R8.1 rollback raw Explorer differs")
        scroll_marks(raw,False)
        live,h=read(host,"/explorer/",version)
        require(h.get("Content-Type","").split(";",1)[0].strip().lower()=="text/html","R8.1 rollback live Explorer MIME differs")
        verify_live_explorer_html(host,"/explorer/",raw,live,h,global_scroll=enabled)
    verify_scroll_snapshot_aliases(version,descriptor,read=read,peer=peer)

def editorial_readback(probes,version,descriptor,*,read=None,scroll_peer=None):
    read=read_public if read is None else read
    require(probes==editorial_target_probes(descriptor),"retained editorial probe inventory differs")
    paths=editorial_payload.inventory(descriptor["files"])
    verify_web_readback({k:v for k,v in probes.items() if not k[1].endswith(("/"+editorial_payload.COVER_PATH,"/"+editorial_payload.CATALOG_PATH,"/"+editorial_payload.A35_PATH,"/"+editorial_payload.HOME_LAYOUT_PATH,"/"+editorial_payload.SITE_SEARCH_PATH))},
                        version,web={"paths":list(editorial_payload.PATHS)},read=read,global_scroll=scroll_enabled(descriptor))
    if editorial_payload.COVER_PATH in paths:
        cover=editorial_payload.COVER_PATH
        for host in sync.HOSTS:
            for path in ("/"+cover,"/web/"+cover,"/snapshot/"+cover):
                data,head=read(host,path,version)
                editorial_payload.text_or_cover(cover,data)
                require(head.get("Content-Type","").split(";",1)[0].strip().lower()=="image/webp",
                        "approved Charter cover MIME mismatch")
    if editorial_payload.CATALOG_PATH in paths:
        catalog=editorial_payload.CATALOG_PATH
        for host in sync.HOSTS:
            for path in ("/"+catalog,"/web/"+catalog,"/snapshot/"+catalog):
                data,head=read(host,path,version)
                editorial_payload.text_or_cover(catalog,data)
                require(head.get("Content-Type","").split(";",1)[0].strip().lower()=="application/json",
                        "approved institution catalog MIME mismatch")
    if editorial_payload.HOME_LAYOUT_PATH in paths:
        path="/"+editorial_payload.HOME_LAYOUT_PATH
        for host in sync.HOSTS:
            for alias in (path,"/web"+path,"/ai-advocate-evidence-lab"+path,"/snapshot"+path):
                data,head=read(host,alias,version)
                editorial_payload.text_or_cover(editorial_payload.HOME_LAYOUT_PATH,data)
                require(head.get("Content-Type","").split(";",1)[0].strip().lower()=="text/css",
                        "shared home layout MIME differs")
            for name in ("index.html","en.html"):
                for alias in ("/"+name,"/snapshot/"+name):
                    html,_=read(host,alias,version)
                    require(html.count(editorial_successor_live_validator().HOME_LAYOUT_LINK)==1 and b'<style id="ci-v7-home-layout">' not in html,
                            "shared home layout is absent or duplicated")
    if editorial_payload.A35_PATH in paths:
        path="/"+editorial_payload.A35_PATH
        for host in sync.HOSTS:
            for alias in (path,"/web"+path,"/ai-advocate-evidence-lab"+path,"/snapshot"+path):
                data,head=read(host,alias,version)
                editorial_payload.text_or_cover(editorial_payload.A35_PATH,data)
                require("javascript" in head.get("Content-Type","").lower(),"A35 script MIME differs")
            for name,lang,label,stale in (("index.html","cs","Státu lásky čas: ověřený přehled","197 státních a veřejných listin"),
                                          ("en.html","en","State Love Time: verified overview","197 state and public-institution records")):
                live,_=read(host,"/kc/"+name,version)
                article='<article><span>GODOT ONLINE</span><h3>'
                expected=(article+'<a href="/explorer/?view=godot&amp;lang='+lang+'">'+label+'</a></h3></article>').encode()
                obsolete=(article+stale+'</h3></article>').encode()
                require(live.count(expected)==1 and obsolete not in live,"A35 live KC count-free card differs")
    if editorial_payload.SITE_SEARCH_PATH in paths:
        path="/"+editorial_payload.SITE_SEARCH_PATH
        for host in sync.HOSTS:
            for alias in (path,"/web"+path,"/ai-advocate-evidence-lab"+path,"/snapshot"+path):
                raw,headers=read(host,alias,version)
                editorial_payload.text_or_cover(editorial_payload.SITE_SEARCH_PATH,raw)
                require(headers.get("Content-Type","").split(";",1)[0].strip().lower() in ("application/javascript","text/javascript") and headers.get("X-Content-Type-Options","").lower()=="nosniff","site-search MIME/nosniff differs")
    # Historical aliases obey the same independent version, digest and MIME
    # checks, but need not wait for unrelated host/path pairs.
    def check_historical(item):
        (host,path),digest=item
        alias="/snapshot/web/"+path.removeprefix("/snapshot/")
        response,headers=read(host,alias,version)
        size=descriptor["files"][path.removeprefix("/snapshot/")]["size"]
        if sha(response)!=digest:
            raise exact_web_asset_mismatch("retained editorial historical alias differs",host,alias,response,
                                           headers,digest,size)
        if alias.endswith("/"+editorial_payload.COVER_PATH):
            editorial_payload.text_or_cover(editorial_payload.COVER_PATH,response)
            require(headers.get("Content-Type","").split(";",1)[0].strip().lower()=="image/webp","approved Charter cover historical MIME mismatch")
        if alias.endswith("/explorer/index.html"):
            require(headers.get("Content-Type","").split(";",1)[0].strip().lower()=="text/html","invalid Explorer historical MIME")
            b,live_headers=read(host,"/web/explorer/",version)
            require(live_headers.get("Content-Type","").split(";",1)[0].strip().lower()=="text/html",
                    "Explorer historical directory alias has invalid MIME "+host+"/web/explorer/")
            verify_live_explorer_html(host,"/web/explorer/",response,b,live_headers,global_scroll=scroll_enabled(descriptor))
    sync.parallel_reads(check_historical,list(probes.items()),workers=4)
    if scroll_enabled(descriptor):
        verify_scroll_assets(version,True,peer=scroll_peer)
        verify_scroll_snapshot_aliases(version,descriptor,read=read,peer=scroll_peer)


WEB_ASSET_EXACT = {"index.html","en.html","news-feed.js","kc/index.html"}
WEB_ASSET_PREFIXES = ("zpravy/","news/")

def classify_asset_release(changed_paths):
    """Keep the ordinary document publisher on the zero-asset fast path.

    Only an already audited public-tree transport may request an asset refresh,
    and only for the narrow article/navigation surface. Everything else fails
    closed instead of silently turning a document release into a site deploy.
    """
    paths=set(changed_paths)
    web={p for p in paths if p in WEB_ASSET_EXACT or p.startswith(WEB_ASSET_PREFIXES)}
    ordinary={p for p in paths if p not in web}
    forbidden={p for p in ordinary if not (p.startswith("documents/") or p.startswith("web/documents/") or
        p.startswith("data/") or p.startswith("web/data/") or p in {".source-commit","web/.source-commit"})}
    require(not forbidden,"unreviewed asset release scope: "+", ".join(sorted(forbidden)))
    return "approved-web-change" if web else "document-only"

PROBE_PATHS=("/brand.css","/assets/konopi-je-lek-logo.jpg")
def audited_web_asset_delta(prior_release,target_release):
    """Return the narrow audited article/navigation delta between two public trees."""
    old=sync.release_tree(prior_release);new=sync.release_tree(target_release)
    changed={p for p in set(old)|set(new) if old.get(p,{}).get("sha")!=new.get(p,{}).get("sha")}
    mode=classify_asset_release(changed)
    if mode=="document-only":return mode,{}
    selected={p:new[p] for p in changed if p in WEB_ASSET_EXACT or p.startswith(WEB_ASSET_PREFIXES)}
    require(selected and all(e.get("type")=="blob" and e.get("mode")=="100644" for e in selected.values()),
            "approved web asset must be a regular public blob")
    return mode,selected

def materialize_web_asset_delta(target_release,entries,dest):
    """Materialize only exact Git blobs selected by the audited web delta."""
    require(not dest.exists(),"new web asset directory required")
    tree=sync.release_tree(target_release)
    require(entries and all(tree.get(p,{}).get("sha")==e.get("sha") for p,e in entries.items()),
            "web asset selection changed")
    dest.mkdir(mode=0o700)
    for rel,e in sorted(entries.items()):
        data=sync.git_blob(rel,tree)
        out=dest/rel;out.parent.mkdir(parents=True,exist_ok=True);out.write_bytes(data)
    return {p:sha((dest/p).read_bytes()) for p in sorted(entries)}

def trusted_web_audit_artifact(web):
    """Shared read-only evidence identity for established web and exact A11 lanes.
    Caller still MUST verify its matching protected authorization and scope.
    """
    run=sync.run_checked(web["audit_run"],sync.AUDIT)
    require(run.get("head_sha")==web["source_sha"],"trusted web audit source differs")
    result=sync.api("actions/runs/"+str(web["audit_run"])+"/artifacts?per_page=100")
    name="trusted-public-tree-"+web["source_sha"]
    rows=[x for x in result.get("artifacts",[]) if x.get("name")==name and not x.get("expired")]
    require(len(rows)==1 and rows[0].get("digest")=="sha256:"+web["artifact_sha256"],"trusted web artifact identity differs")
    return rows[0]


def audited_web_anchor(capsule,authorization_ref=None,raw_capsule=None):
    """Authenticate the exact trusted Evidence Lab audit artifact, never gh-pages."""
    web=capsule.get("web_assets")
    if not web:return None,{}
    artifact=trusted_web_audit_artifact(web)
    if authorization_ref is not None:
        # The single direct Publisher exact protected-main authorization
        # binds the full capsule, including audit source, run, ZIP digest and
        # approved paths. Do not start the retired gh-pages writer.
        checked,_=sync.direct_authorization(authorization_ref,raw_capsule)
        require(checked==capsule and checked["source_sha"]==web["source_sha"],
                "web assets lack exact direct Publisher authorization")
    else:
        auth=sync.json_raw(".release/evidence-lab-publication-authorization.json",sync.branch("main"))
        require(auth.get("authorized") is True and auth.get("authorization_scope")=="publish-evidence-lab-gh-pages"
                and auth.get("authorized_target_sha")==web["source_sha"],"web assets lack exact Evidence Lab authorization")
    return web,artifact

EDITORIAL_ASSET_PATHS=frozenset({
    'en.html',
    'explorer/app.mjs',
    'explorer/case-cards.mjs',
    'explorer/curated-labels.mjs',
    'explorer/document-evidence.mjs',
    'explorer/index.html',
    'explorer/registry.mjs',
    'explorer/spisovna.css',
    'explorer/thematic.mjs',
    'index.html',
    'live-dockets.js',
    'news/15122026-014.html',
    'news/index.html',
    'zpravy/15122026-014.html',
    'zpravy/index.html',
})
EDITORIAL_DISTINCT_PATHS=frozenset(p for p in EDITORIAL_ASSET_PATHS if p.startswith("explorer/") or p=="live-dockets.js")


def audited_web_projection(raw_zip,web,destination):
    """Authenticate and materialize only the canonical staged public projection."""
    require(sha(raw_zip)==web["artifact_sha256"],"trusted web artifact bytes differ")
    require(not destination.exists(),"new web asset directory required")
    with zipfile.ZipFile(io.BytesIO(raw_zip)) as z:
        names=z.namelist()
        require(len(names)==len(set(names)),"duplicate trusted web artifact member")
        for info in z.infolist():
            n=info.filename
            require(not n.startswith("/") and "\\" not in n and ":" not in n
                    and all(p not in ("",".","..") for p in n.rstrip("/").split("/"))
                    and (info.external_attr>>16)&0o170000 in (0,0o100000,0o040000),
                    "unsafe trusted web artifact path")
        prefix="release-site/"
        require(prefix+"index.html" in names and prefix+".source-commit" in names
                and prefix+"web/.source-commit" in names,"audited public asset tree incomplete")
        for marker in (".source-commit","web/.source-commit"):
            require(z.read(prefix+marker).decode("utf-8").strip()==web["source_sha"],
                    "trusted web artifact source marker differs")
        require(all(prefix+p in names and not z.getinfo(prefix+p).is_dir() for p in web["paths"]),
                "authorized web asset missing from trusted artifact")
        home=z.read(prefix+"index.html").decode("utf-8")
        en_member=prefix+"en.html"
        editorial_tree=("CI-EDITORIAL-BEGIN" in home or
                        (en_member in names and b"CI-EDITORIAL-BEGIN" in z.read(en_member)))
        if editorial_tree or EDITORIAL_DISTINCT_PATHS.intersection(web["paths"]):
            require(set(web["paths"])==EDITORIAL_ASSET_PATHS,"incomplete authorized editorial asset scope")
            for path in EDITORIAL_ASSET_PATHS:
                alias=prefix+"web/"+path
                require(alias in names and not z.getinfo(alias).is_dir() and z.read(prefix+path)==z.read(alias),
                        "audited editorial historical alias differs "+path)
        require("justice-slalom-shell state-love-shell" in home
                and "home-rollup justice-slalom state-love-panel" in home,
                "trusted web artifact lost current Justice Slalom shell")
        if "zpravy/15122026-014.html" in web["paths"]:
            require('data-nav-current-article href="zpravy/15122026-014.html"' in home,
                    "trusted web artifact homepage does not link current Charter article")
        if "news/15122026-014.html" in web["paths"]:
            require('data-nav-current-article href="news/15122026-014.html"' in z.read(prefix+"en.html").decode("utf-8"),
                    "trusted web artifact English navigation differs")
        probes={(h,"/snapshot/"+p):sha(z.read(prefix+p)) for h in sync.HOSTS for p in web["paths"]}
        destination.mkdir(mode=0o700)
        for info in z.infolist():
            if not info.filename.startswith(prefix) or info.is_dir():continue
            out=destination/info.filename[len(prefix):]
            out.parent.mkdir(parents=True,exist_ok=True)
            with out.open("xb") as f:f.write(z.read(info))
    return probes


def verified_editorial_section(raw, public):
    """Select the audited static editorial sections before dynamic hydration."""
    section=re.findall(rb"<!-- CI-EDITORIAL-BEGIN -->(.*?)<!-- CI-EDITORIAL-END -->",raw,re.S)
    require(len(section)==1,"missing or duplicate editorial section "+public)
    block=section[0]
    court_href=b"/en.html#live-dockets" if public=="/en.html" else b"/#live-dockets"
    require(all(block.count(token)==1 for token in (
        b'id="ci-story-title"',b'id="ci-editorial-entry"',b'href="/explorer/"',
        b'href="'+court_href+b'"',b'href="/explorer/?view=godot"',b'href="/explorer/?view=slalom"'
    )) and raw.count(b'id="live-dockets"')==1,"editorial entries or legacy anchor differ "+public)
    return block


def exact_byte_difference(expected,actual):
    """Report shape only; prefix and suffix never overlap."""
    limit=min(len(expected),len(actual))
    prefix=next((i for i,(l,r) in enumerate(zip(expected,actual)) if l!=r),limit)
    suffix=0
    while suffix<limit-prefix and expected[-1-suffix]==actual[-1-suffix]:
        suffix+=1
    return {"first_difference_offset":prefix if expected!=actual else None,
            "common_prefix_bytes":prefix,"common_suffix_bytes":suffix,
            "expected_gzip_magic":expected.startswith(b"\x1f\x8b"),"actual_gzip_magic":actual.startswith(b"\x1f\x8b"),
            "expected_utf8_bom":expected.startswith(b"\xef\xbb\xbf"),"actual_utf8_bom":actual.startswith(b"\xef\xbb\xbf")}


def exact_web_asset_mismatch(reason,host,path,raw,headers,want_sha,want_size,*,expected_bytes=None):
    # This is diagnostic only: expose exact identity and bounded public
    # representation metadata, never a response body or raw header values.
    def safe(name,pattern):
        value=headers.get(name,"")
        return value if re.fullmatch(pattern,value) else None
    detail={"host":host,"path":path,"expected_sha256":want_sha,"expected_size":want_size,
            "actual_sha256":sha(raw),"actual_size":len(raw),
            "content_encoding":safe("Content-Encoding",r"[A-Za-z0-9 ,_-]{1,48}"),
            "content_type":safe("Content-Type",r"[A-Za-z0-9/+_.=-]{1,64}(?:; charset=[A-Za-z0-9_-]{1,20})?"),
            "actual_version":safe("X-CannaInsider-Version",UUID),
            "cf_ray":safe("CF-Ray",r"[a-fA-F0-9]{12,24}-[A-Z]{3}")}
    if expected_bytes is not None:
        detail.update(exact_byte_difference(expected_bytes,raw))
    return ValueError(reason+" "+json.dumps(detail,sort_keys=True))


# Protected capture #334: both public hosts independently returned this exact
# 366-byte provider RUM element. No wider normalization or security changes.
EXPLORER_EXACT_RUM_SHA256="8145d92c4eba0d04a147026653b971b44ce2dbec200264c94a232ce7d651a409"
EXPLORER_EXACT_RUM_SIZE=366


def verify_live_explorer_html(host,path,raw,live,headers,*,global_scroll=False):
    require(host in sync.HOSTS and path in ("/explorer/index.html","/explorer/","/web/explorer/"),
            "unexpected Explorer live verifier scope")
    if global_scroll:
        scroll_marks(raw,False)
        live=strip_scroll_terminal(live)
    if live==raw:return
    # Compare both sides as exact bytes; the only additional representation is
    # one pinned provider tag plus optional LF at this one terminal boundary.
    end=b"</body></html>\n"
    offset=len(raw)-len(end)
    added=len(live)-len(raw)
    if (raw.endswith(end) and raw.count(end)==1 and raw.count(b"</body>")==1
            and added in (EXPLORER_EXACT_RUM_SIZE,EXPLORER_EXACT_RUM_SIZE+1)
            and live[:offset]==raw[:offset] and live[offset+added:]==end):
        pinned=live[offset:offset+EXPLORER_EXACT_RUM_SIZE]
        trailing=live[offset+EXPLORER_EXACT_RUM_SIZE:offset+added]
        pin=sha(pinned)
        if trailing in (b"",b"\n") and pin==EXPLORER_EXACT_RUM_SHA256 and pinned not in raw:
            print("EXPLORER_PINNED_RUM "+json.dumps({"host":host,"path":path,"app_sha256":sha(raw),
                  "wire_sha256":sha(live),"rum_sha256":pin,"inserted_bytes":added},sort_keys=True),file=sys.stderr,flush=True)
            return
    reason={"/explorer/index.html":"live static asset differs",
            "/explorer/":"Explorer directory alias differs",
            "/web/explorer/":"Explorer historical directory alias differs"}[path]
    raise exact_web_asset_mismatch(reason,host,path,live,headers,sha(raw),len(raw),
                                   expected_bytes=raw if path=="/explorer/index.html" else None)


def editorial_successor_live_validator():
    spec=importlib.util.spec_from_file_location("editorial_successor",HERE/"editorial-retained-successor.py")
    out=importlib.util.module_from_spec(spec);spec.loader.exec_module(out);return out


def verify_web_readback(probes,version,*,web,read=None,global_scroll=False):
    """Check exact archived bytes and user-facing projections separately."""
    read=read_public if read is None else read
    declared=set(web["paths"])
    editorial=bool(declared & EDITORIAL_DISTINCT_PATHS)
    if editorial:require(declared==EDITORIAL_ASSET_PATHS,"incomplete authorized editorial asset scope")
    successor=editorial_successor_live_validator() if editorial else None
    require(set(probes)=={(host,"/snapshot/"+p) for host in sync.HOSTS for p in declared},
            "readback probes differ from authorized host and path scope")
    # Each host/path pair is an independent, fresh read-only verifier. Keep
    # the exact per-pair checks and bounded workers; never reuse response bytes.
    def check(item):
        (host,path),digest=item
        require(path.startswith("/snapshot/"),"invalid exact web readback path")
        raw,snapshot_headers=read(host,path,version)
        if sha(raw)!=digest:
            raise exact_web_asset_mismatch("audited static asset readback mismatch",host,path,raw,
                                           snapshot_headers,digest,None)
        public=path.removeprefix("/snapshot")
        live,live_headers=read(host,public,version)
        if global_scroll and public.endswith(".html"):
            scroll_marks(raw,False);scroll_marks(live,True)
        if editorial:successor.verify_live_search(raw,live,public[1:])
        if editorial and public in ("/index.html","/en.html"):
            require(verified_editorial_section(raw,public)==verified_editorial_section(live,public),
                    "live editorial content differs from audited snapshot "+public)
            successor.verify_live_home_successor(raw,live,public[1:])
        if public.startswith("/explorer/"):
            mime=live_headers.get("Content-Type","").split(";",1)[0].strip().lower()
            expected=({"text/html"} if public.endswith(".html") else {"text/css"} if public.endswith(".css")
                      else {"application/javascript","text/javascript"} if public.endswith(".mjs") else set())
            require(mime in expected,"invalid Explorer MIME "+public)
            if public=="/explorer/index.html":
                alias,alias_headers=read(host,"/explorer/",version)
                require(alias_headers.get("Content-Type","").split(";",1)[0].strip().lower()=="text/html",
                        "Explorer directory alias has invalid MIME "+host+"/explorer/")
                if editorial:
                    verify_live_explorer_html(host,public,raw,live,live_headers,global_scroll=global_scroll)
                    verify_live_explorer_html(host,"/explorer/",raw,alias,alias_headers,global_scroll=global_scroll)
                    return
                if alias!=live:
                    raise exact_web_asset_mismatch("Explorer directory alias differs",host,"/explorer/",alias,
                                                   alias_headers,sha(live),len(live))
        if public in ("/index.html","/en.html","/kc/index.html"):
            pattern=rb'data-nav-current-article href="[^"]+"'
            matches=re.findall(pattern,raw)
            require(len(matches)==1 and re.findall(pattern,live)==matches,
                    "live current article navigation differs from audited snapshot")
        elif public in ("/zpravy/index.html","/news/index.html"):
            pattern=rb'<article class="archive-item">(?:(?!</article>).)*REPORT 15122026-014(?:(?!</article>).)*</article>'
            matches=re.findall(pattern,raw,re.S)
            require(len(matches)==1 and re.findall(pattern,live,re.S)==matches,
                    "live Charter archive entry differs")
        elif public in ("/zpravy/15122026-014.html","/news/15122026-014.html"):
            if editorial:successor.verify_live_charta_successor(raw,live,public[1:])
            for pattern in (rb'<article>.*?</article>',rb'<style>.*?</style>'):
                matches=re.findall(pattern,raw,re.S)
                require(len(matches)==1 and re.findall(pattern,live,re.S)==matches,
                        "live Charter authored text, links or presentation differs")
        else:
            if sha(live)!=digest:
                raise exact_web_asset_mismatch("live static asset differs",host,public,live,live_headers,digest,len(raw),expected_bytes=raw)
    sync.parallel_reads(check,list(probes.items()),workers=4)


def upload_audited_web_assets(args,cfg,web,artifact,tag,guard,candidate,code_commit,strict_upload):
    """Upload exact staged public assets and the same reviewed D1 runtime bundle."""
    require(sync.COMMIT.fullmatch(web["source_sha"]),"invalid audited asset source")
    guard()
    with tempfile.TemporaryDirectory(prefix="canna-web-assets-") as raw:
        root=Path(raw);assets=root/"public"
        raw_zip=sync.api("actions/artifacts/"+str(artifact["id"])+"/zip",raw=True)
        probes=audited_web_projection(raw_zip,web,assets)
        worker=root/"runtime.mjs"
        worker.write_bytes(build_keep_assets_bundle(args.checkout.resolve(),args.wrangler.resolve(),
                                                    cfg,candidate,code_commit))
        upload_cfg=json.loads(json.dumps(cfg));upload_cfg["main"]=str(worker)
        upload_cfg["assets"]=dict(upload_cfg["assets"]);upload_cfg["assets"]["directory"]=str(assets)
        # Provider inventory uses pattern-only objects; Wrangler accepts those
        # exact patterns as strings. Never change the canonical config or routes.
        routes=upload_cfg["routes"]
        require(len(routes)==2 and all(isinstance(r,dict) and set(r)=={"pattern"} for r in routes)
                and {r["pattern"] for r in routes}=={"cannainsider.eu/*","www.cannainsider.eu/*"},
                "unexpected audited web routes")
        upload_cfg["routes"]=[r["pattern"] for r in routes]
        config_path=root/"wrangler.web-assets.json";config_path.write_text(json.dumps(upload_cfg),encoding="utf-8")
        env=dict(os.environ,WRANGLER_SEND_METRICS="false")
        env.pop("WRANGLER_OUTPUT_FILE_PATH",None)
        command=["node",args.wrangler.resolve(),"versions","upload","--config",config_path,"--name",WORKER,
                 "--tag",tag,"--keep-vars","--strict"]
        # Validate the actual generated config and bundle without uploading.
        cli([*command,"--dry-run"],cwd=args.checkout.resolve(),env=env)
        guard()
        # The local dry-run is validation only. Both production modes use the
        # same explicitly selected strict Versions API; never fall back from a
        # rejected Wrangler upload or invoke the legacy Script API.
        new=strict_upload(worker.read_bytes(),assets)
        require(UUID.fullmatch(new),"missing inactive asset version identity")
        guard();return new,probes

def recovery_context_name(run_id,attempt_number):
    require(type(run_id) is int and run_id>0 and type(attempt_number) is int and attempt_number>0,"invalid recovery artifact identity")
    return "cannainsider-activation-context-"+str(run_id)+"-"+str(attempt_number)
def capture_live_slalom(version,*,read=None):
    read=read_public if read is None else read
    states=[json.loads(read(h,"/data/justice-slalom.json",version)[0]) for h in sync.HOSTS]
    require(len(states)==2 and states[0]==states[1],"Slalom snapshots disagree across hosts")
    require(isinstance(states[0].get("rows"),list),"invalid live Slalom snapshot")
    return states[0]
def verify_slalom_history(before,after,delta):
    old={r["id"]:r for r in before["rows"]}; new={r["id"]:r for r in after["rows"]}
    require(len(old)==len(before["rows"]) and len(new)==len(after["rows"]) and set(old)<=set(new),"Slalom history identity changed")
    outgoing={m["canonical"]["id"] for m in delta if m["canonical"].get("submission_side")=="outgoing_from_user_or_alliance"}
    require(all(new[k]["document_id"] in outgoing for k in set(new)-set(old)),"unexpected new Slalom relation")
    for k,row in old.items():
        expected=dict(row)
        if set(new)-set(old): expected["number"]=new[k]["number"]
        require(new[k]==expected,"historical Slalom row changed: "+k)
    if not set(new)-set(old):
        # Match the read-only projection's pending classification: eligible
        # outgoing non-independent documents (including appeals) are pending
        # even with recipients; independent filings without recipients are
        # pending too. Allow only the exact derived counter increment and
        # preserve every other field and the entire row order.
        expected=dict(before)
        pending=0
        for item in delta:
            d=item["canonical"]
            date=d.get("issue_date")
            if (d.get("submission_side")=="outgoing_from_user_or_alliance"
                    and isinstance(date,str) and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}",date)
                    and date>="2026-07-01"
                    and (d.get("document_type")!="user_submission"
                         or not (d.get("justice_slalom",{}).get("recipients") or d.get("recipients")))):
                try: time.strptime(date,"%Y-%m-%d")
                except ValueError: continue
                pending+=1
        if pending and type(before.get("projection_pending_count")) is int:
            require(before["projection_pending_count"]>=0,"invalid Slalom pending counter")
            expected["projection_pending_count"]+=pending
        require(expected==after,"Slalom projection changed without new relations")
def make_recovery_context(attempt,receipt,candidate,canonical,unified,probes,target_probes=None):
    require(sha(candidate)==attempt["manifest_sha256"],"context manifest identity")
    return {"attempt":attempt,"sync_receipt":receipt,"manifest_base64":base64.b64encode(candidate).decode(),
            "canonical":canonical,"unified":unified,
            "assets":[{"host":h,"path":p,"sha256":v} for (h,p),v in sorted(probes.items())],
            "target_assets":[{"host":h,"path":p,"sha256":v} for (h,p),v in sorted((target_probes or {}).items())]}
def read_recovery_context(run_id,attempt_number,head,*,require_terminal=True):
    # The original run may have failed or been cancelled after switching traffic.
    # Trust the exact protected workflow and immutable artifact, never a caller's files.
    original=sync.api("actions/runs/"+str(run_id))
    if require_terminal:require(original.get("status")=="completed","original publication run is not terminal")
    raw=trusted_attempt(run_id,attempt_number,head)
    attempt=sync.capsule_contract.validate_attempt(json.loads(raw))
    sync.capsule_contract.verify_durable_attempt(raw,attempt)
    context=json.loads(sync.trusted_artifact(run_id,recovery_context_name(run_id,attempt_number),"activation-context.json",16*1024*1024))
    required={"attempt","sync_receipt","manifest_base64","canonical","unified","assets","target_assets"}
    editorial_keys={"editorial_overlay","runtime_module_sha256"}
    require(set(context) in (required,required|{"slalom"},required|{"slalom","orphan_proof"},
                             required|{"slalom"}|editorial_keys,required|{"slalom","orphan_proof"}|editorial_keys) and context["attempt"]==attempt,
            "recovery context differs from authenticated attempt")
    candidate=base64.b64decode(context["manifest_base64"],validate=True)
    require(sha(candidate)==attempt["manifest_sha256"],"recovery manifest identity")
    probes={(p["host"],p["path"]):p["sha256"] for p in context["assets"]}
    require(len(probes)==len(context["assets"]) and set(probes)=={(h,p) for h in sync.HOSTS for p in PROBE_PATHS}
            and all(sync.SHA.fullmatch(v) for v in probes.values()),"recovery asset probe identity")
    target_probes={(p["host"],p["path"]):p["sha256"] for p in context["target_assets"]}
    require(len(target_probes)==len(context["target_assets"]) and all(sync.SHA.fullmatch(v) for v in target_probes.values()),"target asset probe identity")
    return attempt,context,candidate,probes,target_probes

def read_authorized_recovery_context(run_id,attempt_number,authorization,head):
    original=sync.trusted_recovery_producer(run_id,attempt_number,authorization,head)
    producer=original["head_sha"]
    recovery=read_recovery_context(run_id,attempt_number,producer)
    attempt=recovery[0]
    require(attempt["authorization_sha"]==authorization
        and attempt["capsule_sha256"]==sha(sync.raw(sync.CAPSULE_PATH,authorization)),
        "durable attempt differs from exact original owner authorization")
    return producer,recovery


def verify_optimized_resume_source(run_id,attempt_number,authorization,producer,head,attempt,context):
    """Only a durably prepared, already staged optimized transaction."""
    proof=context["orphan_proof"]
    original=sync.trusted_recovery_producer(run_id,attempt_number,authorization,head)
    require(original.get("head_sha")==producer and original.get("run_attempt")==attempt_number
        and original.get("conclusion")=="failure","optimized resume requires exact failed producer")
    jobs=sync.api("actions/runs/"+str(run_id)+"/attempts/"+str(attempt_number)+"/jobs?per_page=100")
    require(jobs.get("total_count",101)<=100 and len(jobs.get("jobs",[]))==jobs.get("total_count"),"optimized resume jobs enumeration incomplete")
    production=[j for j in jobs["jobs"] if j.get("name")=="production"]
    require(len(production)==1 and production[0].get("conclusion")=="failure","optimized original production step not failed")
    steps={step.get("name"):step.get("conclusion") for step in production[0].get("steps",[])}
    require(all(steps.get(n)=="success" for n in (
        "Upload single reviewed optimized successor of authenticated inactive Worker",
        "Retain unverified optimized version upload acknowledgment even on failure",
        "Persist optimized Worker exact upload intent BEFORE new version POST",
        "Persist activation attempt BEFORE switching traffic","Persist pre-switch public recovery context",
        "Capture D1 rollback anchor before authority switch","Persist D1 rollback anchor BEFORE authority switch",
        "Stage canonical metadata and relations in D1"))
        and steps.get("Activate prepared version and verify production, or roll back")=="failure"
        and steps.get("Persist final production receipt")=="skipped",
        "optimized resume original durable staging boundary unavailable")
    require(sync.raw(sync.AUTH_PATH,head)==sync.raw(sync.AUTH_PATH,authorization)
        and sync.raw(sync.CAPSULE_PATH,head)==sync.raw(sync.CAPSULE_PATH,authorization),"optimized resume original approval changed")
    independent=read_orphan_proof(proof["proof_run"],authorization,proof["run"],proof["attempt"],head)
    checked,intent=sync.verified_optimized_history(run_id,attempt_number,producer,attempt,proof)
    editorial_proof_digest(independent,context.get("editorial_overlay"))
    editorial_proof_digest(intent,context.get("editorial_overlay"))
    require(independent==checked and intent.get("slalom")==context.get("slalom")
        and intent.get("probes")==context.get("assets") and independent.get("r2_readback")==context["sync_receipt"].get("r2_readback"),
        "optimized resume durable context differs from original intent")
    return independent


def authenticate_web_recovery_approval(authorization,raw_capsule,head,*,resume=False):
    """Keep the original attempt binding. Permit one exact LF renewal only for
    protected retained-editorial resume with a second authenticated approval."""
    original,original_auth=sync.direct_authorization(authorization,raw_capsule,recovery_head=head)
    head_auth=sync.raw(sync.AUTH_PATH,head)
    head_capsule=sync.raw(sync.CAPSULE_PATH,head)
    commits=sync.api("commits?sha="+head+"&path="+sync.AUTH_PATH+"&per_page=1")
    require(isinstance(commits,list) and len(commits)==1 and sync.COMMIT.fullmatch(commits[0].get("sha","")),
            "current web authorization commit unavailable")
    current=commits[0]["sha"]
    if current==authorization:
        require(head_auth==original_auth and head_capsule==raw_capsule,
                "web authorization changed since original attempt")
        return original,None
    env=os.environ
    require(resume and retained_editorial_scope(original) and env.get("GITHUB_ACTIONS")=="true"
            and env.get("GITHUB_EVENT_NAME")=="workflow_dispatch" and env.get("GITHUB_REF")=="refs/heads/main"
            and env.get("GITHUB_REPOSITORY")==REPO and env.get("GITHUB_JOB")=="recover-production"
            and env.get("RECOVERY_OPERATION")=="resume" and env.get("GITHUB_SHA")==head,
            "web authorization superseded")
    # This is deliberately not generic semantic equivalence, whitespace
    # stripping or fallback to an old approval. The sole recognized renewal
    # changes the raw capsule by adding exactly one final LF.
    require(head_capsule==raw_capsule+b"\n",
            "web reauthorization changed more than one final LF")
    require(sync.api("compare/"+authorization+"..."+current).get("status")=="ahead",
            "web renewal does not descend from exact original approval")
    renewed,renewed_auth=sync.direct_authorization(current,head_capsule,recovery_head=head)
    require(renewed_auth==head_auth and renewed==original,
            "latest web renewal does not authorize the exact original retained release")
    return original,{"authorization_sha":current,"capsule_sha256":sha(head_capsule)}


def web_resume_record(capsule,attempt,receipt,mode,delta,probes):
    if "archive_restoration_v1" in capsule:
        require(not capsule["documents"] and mode=="nothing_new" and not delta
                and attempt["target_sha"]==capsule["prior_release_sha"]
                and attempt["prior_version"]==capsule["prior_worker_version"],"restoration resume anchor differs")
        restoration_contract.validate_staged_receipt(receipt)
        return {"attempt":attempt,"archive_restoration_v1":capsule["archive_restoration_v1"],
                "restoration_readback":receipt["restoration_readback"],"restoration_registry_hashes":receipt["restoration_registry_hashes"],
                "snapshots":[[h,p,probes[h,p]] for h,p in sorted(probes)]}
    web=capsule["web_assets"]
    require(not capsule["documents"] and mode=="nothing_new" and not delta
            and receipt["status"]=="no_append_delta"
            and not any(receipt[k] for k in ("added","pending_activation","deferred","r2_readback"))
            and attempt["target_sha"]==capsule["prior_release_sha"]
            and attempt["prior_version"]==capsule["prior_worker_version"],"web resume requires unchanged document authority")
    paths={(host,"/snapshot/"+p) for host in sync.HOSTS for p in web["paths"]}
    require(paths and set(probes)==paths and all(sync.SHA.fullmatch(v) for v in probes.values()),
            "web resume requires complete authenticated snapshot coverage")
    return {"attempt":attempt,"web_assets":web,"snapshots":[[h,p,probes[h,p]] for h,p in sorted(paths)]}

def resume_prior_pointer(query, old_revision, live_revisions):
    """Derive a missing pre-D1 anchor only from independently verified live state."""
    require(len(live_revisions)==len(sync.HOSTS) and len(set(live_revisions))==1,
            "prior D1 revision differs across hosts")
    expected=live_revisions[0]
    require(expected in (None,old_revision),"unexpected prior live D1 revision")
    tables=query("SELECT name FROM sqlite_master WHERE type='table' AND name IN ('runtime_release','runtime_pointer')")
    names={r["name"] for r in tables}
    require(names in (set(),{"runtime_release","runtime_pointer"}),"partial runtime D1 schema")
    rows=query("SELECT revision FROM runtime_pointer WHERE singleton=1") if names else []
    require(len(rows)<=1 and (rows[0]["revision"] if rows else None)==expected,
            "D1 pointer does not agree with exact prior live revision")
    return expected

def resume_pointer_sql(prior,target,restore=False):
    require(sync.COMMIT.fullmatch(target) and (prior is None or sync.COMMIT.fullmatch(prior))
            and prior!=target,"invalid resume D1 anchors")
    if restore:
        return ("DELETE FROM runtime_pointer WHERE singleton=1 AND revision='"+target+"';" if prior is None else
                "UPDATE runtime_pointer SET revision='"+prior+"' WHERE singleton=1 AND revision='"+target+"';")
    if prior is None:
        return "INSERT INTO runtime_pointer(singleton,revision) SELECT 1,'"+target+"' WHERE NOT EXISTS (SELECT 1 FROM runtime_pointer WHERE singleton=1);"
    return "UPDATE runtime_pointer SET revision='"+target+"' WHERE singleton=1 AND revision='"+prior+"';"

def restore_interrupted_pointer(query, active, prior, target, anchor):
    """Restore only the authenticated interrupted transaction."""
    sql = resume_pointer_sql(prior, target, restore=True)

    def pointer():
        rows = query("SELECT revision FROM runtime_pointer WHERE singleton=1")
        require(len(rows)<=1, "invalid D1 pointer")
        return rows[0]["revision"] if rows else None

    require(active()==anchor, "foreign Worker version; stop recovery")
    current=pointer()
    require(current in (prior,target), "foreign D1 pointer; stop recovery")

    if current==target:
        require(active()==anchor, "Worker changed before D1 rollback")
        query(sql)

    require(pointer()==prior and active()==anchor,
            "interrupted D1 rollback not verified")
    return True


def verify_resume_r2(delta,tree):
    for m in delta:
        d=m["canonical"]["public"]
        b=sync.git_blob(d["pdf"],tree)
        require(len(b)==m["size"] and sha(b)==d["sha256"] and
                b==sync.git_blob("web/"+d["pdf"],tree),"recovery PDF aliases differ")
        require(not sync.r2_read(m["object_key"],b),"previously staged R2 object missing")

def reconcile_active_snapshot(query, active, latest, source_guard, public_release, readback, target, new, authorization, manifest_sha256, plan):
    """Issue a receipt for the exact already-active transaction; never mutate or roll back."""
    require(isinstance(plan,dict) and sync.SHA.fullmatch(plan.get("snapshot_sha256","")) and
            type(plan.get("document_count")) is int and plan["document_count"]>0,"invalid deterministic D1 plan")
    expected={"authorization_sha":authorization,"manifest_sha256":manifest_sha256,
              "snapshot_sha256":plan["snapshot_sha256"],"document_count":plan["document_count"]}
    def verify_current():
        source_guard()
        require(active()==latest()==new,"active version drift during receipt reconciliation")
        require(query("SELECT revision FROM runtime_pointer WHERE singleton=1")==[{"revision":target}],"D1 pointer differs")
        rows=query("SELECT authorization_sha,manifest_sha256,snapshot_sha256,document_count,canonical_json,slalom_json FROM runtime_release WHERE revision='"+target+"'")
        require(len(rows)==1,"exact active D1 snapshot unavailable")
        r=rows[0]
        require({k:r[k] for k in expected}==expected and
                sha(r["canonical_json"].encode()+b"\x00"+r["slalom_json"].encode())==plan["snapshot_sha256"],
                "active D1 snapshot differs from original deterministic plan")
        for host in sync.HOSTS:
            row=public_release(host)
            require(row.get("version")==new and row.get("runtime_revision")==target and
                    row.get("runtime_snapshot_sha256")==plan["snapshot_sha256"] and row.get("scope")=="d1-authoritative",
                    "public D1 snapshot differs")
    verify_current()
    result=readback(new)
    require(isinstance(result,dict) and result.get("status")=="live_readback_verified" and
            result.get("runtime_version")==new and result.get("target_sha")==target,
            "final production receipt not verified")
    verify_current()
    return result


def reconcile_active_web_snapshot(query,active,latest,source_guard,public_release,readback,target,new,prior_receipt):
    """Receipt-only for an already active editorial Worker; only read callbacks."""
    require(prior_receipt.get("status")=="live_readback_verified" and prior_receipt.get("target_sha")==target,
            "web receipt reconciliation requires unchanged prior document authority")
    def verify_current():
        source_guard()
        require(active()==latest()==new,"active version drift during web receipt reconciliation")
        snapshot,_,_=orphan_snapshot_for_manifest(query,prior_receipt)
        for host in sync.HOSTS:
            row=public_release(host)
            require(row.get("version")==new and row.get("runtime_revision")==target
                    and row.get("runtime_snapshot_sha256")==snapshot and row.get("scope")=="d1-authoritative",
                    "public web D1 snapshot differs")
        return snapshot
    before=verify_current()
    result=readback(new)
    require(isinstance(result,dict) and result.get("status")=="live_readback_verified"
            and result.get("runtime_version")==new and result.get("target_sha")==target
            and result.get("changed_documents")==result.get("downloaded_pdfs")==0,
            "web production receipt not verified")
    require(verify_current()==before,"web D1 snapshot changed during receipt reconciliation")
    return result


def reconcile_archive_restoration_active(query,active,latest,guard,readback,target,new,snapshot):
    """Exact restoration may follow a prior web-only receipt; D1 still pins last document release."""
    def verify():
        guard();require(active()==latest()==new,"restoration active version drift")
        return verified_web_activation_pointer(query(WEB_ACTIVATION_POINTER_SQL),target,snapshot)
    before=verify()
    result=readback(new)
    require(result.get("status")=="live_readback_verified" and result.get("runtime_version")==new
            and result.get("target_sha")==target and result.get("runtime_snapshot_sha256")==snapshot
            and result.get("archive_restoration_v1")==restoration_contract.VALUE,
            "restoration active receipt identity differs")
    require(verify()==before,"restoration active D1 snapshot changed")
    return result

def archive_restoration_recovery_callbacks(query,active,latest,guard,target,new,snapshot,check_objects,readback,rollback_readback):
    """Read-only guards shared by exact interrupted restoration recovery."""
    def verify(v):
        guard()
        require(active()==v and latest()==new,"restoration recovery provider changed")
        verified_web_activation_pointer(query(WEB_ACTIVATION_POINTER_SQL),target,snapshot)
    def checked_new(v):
        verify(v)
        # New objects are required only to accept active-new readback. Missing
        # or corrupt objects must never prevent authenticated rollback.
        check_objects()
        result=recipient_wait_for_propagation(lambda:readback(v),lambda:verify(v))
        verify(v)
        return result
    def checked_old(v):
        verify(v)
        result=recipient_wait_for_propagation(lambda:rollback_readback(v),lambda:verify(v))
        verify(v)
        return result
    return checked_new,checked_old


def recipient_local_module(filename):
    spec=importlib.util.spec_from_file_location(filename,HERE/(filename+".py"))
    result=importlib.util.module_from_spec(spec);spec.loader.exec_module(result)
    return result


def recipient_activation_candidate(context_raw, context_digest, capsule_raw, authorization_raw,
                                   authorization, revision, prior_manifest_raw, *, date_ledger_raw=None):
    """Derive the only admissible D1 state and retained-manifest successor."""
    helper=recipient_local_module("recipient-metadata-transaction")
    contract=sync.capsule_contract
    require(len(context_raw)<=32*1024*1024 and sha(context_raw)==context_digest,
            "authenticated recipient context differs")
    ctx=json.loads(context_raw,object_pairs_hook=contract.unique)
    cap=contract.verify_capsule(capsule_raw,authorization_raw,date_ledger_raw=date_ledger_raw)
    require(("recipient_corrections" in cap or "date_corrections" in cap) and cap["documents"]==[]
            and ctx["authorization_commit"]==authorization and ctx["target_revision"]==revision
            and ctx["prior_revision"]==cap["prior_release_sha"]!=revision
            and ctx["prior_worker_version"]==cap["prior_worker_version"]
            and ctx["capsule_sha256"]==sha(capsule_raw),"recipient context identity differs")
    prior_c=ctx["canonical_json"].encode()
    prior_s=ctx["slalom_json"].encode()
    require(sha(prior_c+b"\0"+prior_s)==ctx["prior_snapshot_sha256"],"prior D1 bytes differ")
    prior=json.loads(prior_c,object_pairs_hook=contract.unique)
    require(len(contract.by_id(prior))==ctx["prior_document_count"],"prior D1 count differs")
    corrected=contract.metadata_corrected_registry(cap,prior,set(ctx["institution_ids"]))
    prior_manifest=json.loads(prior_manifest_raw,object_pairs_hook=contract.unique)
    manifest=helper.corrected_retained_manifest(contract,cap,ctx,corrected,prior_manifest)
    manifest_raw=helper.encode(manifest)+b"\n"
    require(sha(manifest_raw)==ctx["manifest_sha256"],"retained manifest candidate differs")
    snapshot=sha(helper.encode(corrected)+b"\0"+prior_s)
    require(snapshot!=ctx["prior_snapshot_sha256"],"recipient stage is a no-op")
    return ctx,cap,manifest_raw,corrected,snapshot


RECIPIENT_D1_READ=("SELECT r.revision,r.snapshot_sha256,r.canonical_json,r.slalom_json,r.document_count "
                   "FROM runtime_pointer p JOIN runtime_release r ON r.revision=p.revision WHERE p.singleton=1")
RECIPIENT_PUBLIC_PATHS=("/api/release","/api/registry","/data/documents-2026.json","/data/institutions.json")


def read_recipient_public(host,path):
    require(host in sync.HOSTS and path in RECIPIENT_PUBLIC_PATHS,"recipient observation outside approved routes")
    if path!="/data/institutions.json":return sync.read_host_raw(host,path)
    url=host+path
    req=urllib.request.Request(url,headers={"Cache-Control":"no-cache","User-Agent":"CannaInsider-recipient-readback/1.0"})
    with sync.open_public_get(req,timeout=45) as response:
        require(response.status==200 and response.geturl()==url,"recipient institution URL/status mismatch")
        body=response.read(2*1024*1024+1)
        require(0<len(body)<=2*1024*1024,"recipient dictionary missing or oversized")
        return body,response.headers.get("X-CannaInsider-Version")


def capture_relation_review_proof_inputs(*, capsule_raw, ledger_raw, receipt_raw, state_receipt_raw,
                                         guard, active, latest, details, query, public=read_public):
    """Read-only proof for the existing protected Publisher. No CLI dispatch,
    no writes, no raw snapshot artifact; reuse recipient_provider_inputs.
    The existing protected guard must own the fixed current release identity.
    """
    tx=recipient_local_module("recipient-metadata-transaction")
    contract=sync.capsule_contract
    cap=contract.verify_relation_review_capsule(capsule_raw,ledger_raw,receipt_raw)
    prior=contract.relation_correction_module().load(receipt_raw)
    guard()
    version=active()
    require(UUID.fullmatch(version) and latest()==version==prior["runtime_version"],"relation Worker anchor differs")
    module=verify_provider_worker_module(details(version),version,prior["runtime_module_sha256"])
    rows=query(RECIPIENT_D1_READ)
    require(isinstance(rows,list) and len(rows)==1,"one exact active relation D1 row required")
    obs={}
    paths=("/api/release","/api/registry","/data/documents-2026.json","/data/justice-slalom.json")
    for host in tx.HOSTS:
        obs[host]=tuple(public(host,path,version)[0] for path in paths)
    context=tx.capture_relation_review_context(contract,capsule_bytes=capsule_raw,ledger_raw=ledger_raw,
        receipt_raw=receipt_raw,state_receipt_raw=state_receipt_raw,provider_active=version,provider_latest=version,
        provider_module_sha256=module,d1_row=rows[0],public=obs)
    guard()
    require(active()==latest()==version and query(RECIPIENT_D1_READ)==rows,"relation anchor changed during capture")
    for host in tx.HOSTS:
        require(public(host,paths[0],version)[0]==obs[host][0],"public release moved during capture")
    return tx.seal_relation_review_proof(contract,cap,context,ledger_raw,receipt_raw)


def run_relation_review_readonly(*, ledger_path, config, checkout, wrangler, output):
    """Existing Publisher protected workflow dispatch. Writes only the sealed
    proof file in RUNNER_TEMP. Cannot create a Git revision, inactive Worker,
    R2 object, D1 row, deployment, or production receipt.
    """
    import argparse
    env=os.environ
    relation=sync.capsule_contract.relation_correction_module()
    require(env.get("GITHUB_ACTIONS")=="true" and env.get("GITHUB_REPOSITORY")==REPO
            and env.get("GITHUB_EVENT_NAME")=="workflow_dispatch" and env.get("GITHUB_REF")=="refs/heads/main"
            and env.get("GITHUB_JOB")=="relation-review" and env.get("PUBLISH_OPERATION")=="relation_review_readonly"
            and env.get("AUTH_SHA")==env.get("GITHUB_SHA") and sync.COMMIT.fullmatch(env.get("AUTH_SHA") or "")
            and env.get("PRIOR_RECEIPT_RUN")==str(relation.RECEIPT_RUN) and env.get("RELATION_REVIEW_SHA")==relation.REVIEW_SHA
            and env.get("PRIOR_RECEIPT_SHA")==relation.RECEIPT_SHA
            and sync.SHA.fullmatch(env.get("RELATION_CAPSULE_SHA") or "")
            and env.get("GITHUB_RUN_ID","").isdigit() and env.get("GITHUB_RUN_ATTEMPT","").isdigit(),
            "relation review outside exact protected manual read-only lane")
    head=env["GITHUB_SHA"]
    def guard():
        require(sync.branch("main")==head,"relation review source main moved")
    guard()
    expected=checkout/".release/cannainsider-source/relation-review-420.json"
    require(ledger_path.resolve()==expected.resolve() and expected.is_file() and not expected.is_symlink(),
            "relation ledger not exact reviewed source path")
    ledger=expected.read_bytes()
    require(sha(ledger)==relation.REVIEW_SHA,"relation ledger digest differs")
    prior=sync.receipt_for(relation.RECEIPT_RUN,evidence=True).raw
    require(sha(prior)==relation.RECEIPT_SHA,"prior receipt bytes differ")
    state=sync.receipt_for(relation.STATE_RECEIPT_RUN,evidence=True).raw
    relation.validate_state_receipt(ledger,prior,state)
    cap=relation.capsule_for_review(head,ledger,prior)
    raw=relation.encode(cap)
    require(sha(raw)==env["RELATION_CAPSULE_SHA"],"review capsule SHA not exactly selected")
    args=argparse.Namespace(config=config,checkout=checkout,wrangler=wrangler)
    _,_,active,latest,details,query,_,_=recipient_provider_inputs(args,guard)
    proof=capture_relation_review_proof_inputs(capsule_raw=raw,ledger_raw=ledger,receipt_raw=prior,state_receipt_raw=state,
        guard=guard,active=active,latest=latest,details=details,query=query)
    guard()
    proof.update(run_id=int(env["GITHUB_RUN_ID"]),run_attempt=int(env["GITHUB_RUN_ATTEMPT"]),
                 source_sha=head,capsule_sha256=sha(raw),prior_receipt_run=relation.RECEIPT_RUN)
    require(output.parent.resolve()==Path(env["RUNNER_TEMP"]).resolve()
            and output.name=="relation-readonly-proof.json" and not output.exists() and not output.is_symlink(),
            "invalid protected proof destination")
    fd=os.open(output,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    with os.fdopen(fd,"wb") as stream:stream.write(relation.encode(proof)+b"\n")
    print(json.dumps({"status":proof["status"],"proof_sha256":sha(output.read_bytes()),
                      "changed_metadata_records":proof["changed_metadata_records"],"production_authority":False},
                      separators=(",",":")))


def capture_recipient_inputs(*, capsule_raw,authorization_raw,authorization,revision,
                             prior_receipt,prior_manifest_raw,guard,active,latest,details,
                             query,public=read_recipient_public,date_ledger_raw=None):
    """Authenticated read-only capture; every supplied transport is a fixed read operation."""
    tx=recipient_local_module("recipient-metadata-transaction")
    contract=sync.capsule_contract
    cap=contract.verify_capsule(capsule_raw,authorization_raw,date_ledger_raw=date_ledger_raw)
    require(("recipient_corrections" in cap or "date_corrections" in cap) and cap["documents"]==[]
            and sha(prior_manifest_raw)==prior_receipt["manifest_sha256"],"recipient prior receipt/manifest differs")
    guard()
    version=active()
    require(UUID.fullmatch(version) and latest()==version==prior_receipt["runtime_version"],"recipient Worker anchor differs")
    module=verify_provider_worker_module(details(version),version,prior_receipt["runtime_module_sha256"])
    rows=query(RECIPIENT_D1_READ)
    require(isinstance(rows,list) and len(rows)==1,"one exact active recipient D1 row required")
    row=rows[0]
    # Historical #345 receipts do not contain this digest. Both live releases
    # and the SHA-256 of raw D1 bytes still have to agree in capture_context.
    if "runtime_snapshot_sha256" in prior_receipt:
        require(prior_receipt["runtime_snapshot_sha256"]==row["snapshot_sha256"],"recipient receipt snapshot differs")
    obs={};dictionary=None
    for host in tx.HOSTS:
        (release,rv),(registry,uv),(canonical,cv),(institutions,iv)=[public(host,path) for path in RECIPIENT_PUBLIC_PATHS]
        require(rv==uv==cv==iv==version,"mixed recipient public versions")
        require(dictionary is None or dictionary==institutions,"recipient institution dictionaries differ")
        dictionary=institutions
        obs[host]=(version,json.loads(release,object_pairs_hook=contract.unique),registry,canonical)
    if "recipient_corrections" in cap and contract.multi_recipient_review(cap["recipient_corrections"]):
        require(sha(dictionary)==contract.REVIEWED_MULTI_CATALOG_SHA256,
                "exact reviewed multi-recipient catalog is not live")
    institution_ids=[r["id"] for r in json.loads(dictionary,object_pairs_hook=contract.unique)["institutions"]]
    ctx=tx.capture_context(contract,capsule_bytes=capsule_raw,authorization_bytes=authorization_raw,
        authorization_commit=authorization,target_revision=revision,manifest_sha256=sha(prior_manifest_raw),
        prior_receipt=prior_receipt,provider_active=version,provider_latest=version,provider_module_sha256=module,
        d1_row=row,public=obs,known_institutions=institution_ids,date_ledger_raw=date_ledger_raw)
    old=json.loads(row["canonical_json"],object_pairs_hook=contract.unique)
    corrected=contract.metadata_corrected_registry(cap,old,set(institution_ids))
    retained=tx.corrected_retained_manifest(contract,cap,ctx,corrected,json.loads(prior_manifest_raw,object_pairs_hook=contract.unique))
    manifest=tx.encode(retained)+b"\n"
    ctx["manifest_sha256"]=sha(manifest)
    raw=tx.encode(ctx)+b"\n"
    recipient_activation_candidate(raw,sha(raw),capsule_raw,authorization_raw,authorization,revision,prior_manifest_raw,date_ledger_raw=date_ledger_raw)
    guard()
    require(active()==latest()==version and query(RECIPIENT_D1_READ)==rows,"recipient anchor changed during capture")
    for host in tx.HOSTS:
        release,observed_version=public(host,"/api/release")
        require(observed_version==version and json.loads(release,object_pairs_hook=contract.unique)==obs[host][1],
                "recipient live release changed during capture")
    return raw,manifest


def recipient_protected_inputs(args, *, phase="capture"):
    env=os.environ
    require(args.cloud_ci and args.direct_capsule and args.capsule and args.recipient_context
            and args.authorization_ref and args.expected_gh_pages and args.config and args.checkout and args.wrangler
            and args.prior_manifest_ref and args.prior_receipt_run
            and args.prepare_version==(phase=="prepare") and args.activate_prepared==(phase=="activate")
            and not any((args.activate,args.recover,args.orphan_run))
            and env.get("GITHUB_ACTIONS")=="true" and env.get("GITHUB_REPOSITORY")==REPO
            and env.get("GITHUB_EVENT_NAME")=="workflow_dispatch" and env.get("GITHUB_REF")=="refs/heads/main"
            and env.get("GITHUB_JOB")=="production" and env.get("PUBLISH_OPERATION")=="recipient_metadata_only"
            and env.get("AUTH_SHA")==env.get("GITHUB_SHA")==args.authorization_ref,
            "recipient capture outside the protected production read-only lane")
    raw=args.capsule.read_bytes()
    auth=args.authorization_ref
    target=args.expected_gh_pages
    rr=args.prior_receipt_run
    report,base,entries,blobs=sync.plan_recipient_git_revision(auth,raw,rr)
    prior=sync.receipt_for(rr)
    require(report["status"]=="recipient_metadata_only" and report["prior_receipt_run"]==rr
            and report["capsule_sha256"]==sha(raw) and report["runtime_revision"]==prior["target_sha"]
            and report["prior_runtime_module_sha256"]==prior["runtime_module_sha256"]
            and target==sync.direct_revision(auth),"recipient protected plan or revision differs")
    def guard():
        # This shared verifier is the exact immutable tree/commit guard used
        # by make_recipient_git_revision after metadata-only alias planning.
        sync.verify_direct_revision(auth,target,prior["target_sha"],base,entries)
        tree=sync.release_tree(target)
        require(all(sync.git_blob(path,tree)==blobs[oid] for path,oid in entries.items()),
                "recipient Git alias byte readback differs")
    before=sync.prior_manifest_bytes(rr,prior,args.prior_manifest_ref)
    return (raw,auth,target,prior,before,*recipient_provider_inputs(args,guard))


def recipient_provider_inputs(args,guard):
    env=os.environ
    cfg=load(args.config);check_config(cfg,keep_assets=True)
    account=env.get("CLOUDFLARE_ACCOUNT_ID")
    token=env.get("CLOUDFLARE_API_TOKEN")
    d1_token=env.get("CLOUDFLARE_D1_API_TOKEN")
    worker_id=env.get("CANNAINSIDER_WORKER_ID")
    require(d1_token and token and d1_token!=token and re.fullmatch(r"[a-f0-9]{32}",worker_id or ""),
            "recipient capture requires dedicated D1 credential and exact Worker identity")
    db=cfg["d1_databases"][0]["database_id"]
    def active():
        return parse_active(json.loads(cli(["node",args.wrangler.resolve(),"deployments","status","--json","--name",WORKER],
                   cwd=args.checkout.resolve(),env=env.copy())))
    def latest():
        items=cf_version_api(account,token,"GET","?per_page=1").get("items",[])
        require(len(items)==1,"recipient provider latest version unavailable")
        return items[0]["id"]
    def details(version):
        return cf_read(account,token,"/accounts/"+account+"/workers/workers/"+worker_id+"/versions/"+version+"?include=modules")
    def query(sql):
        require(sql==RECIPIENT_D1_READ,"recipient capture query is not the fixed read")
        return cf_d1_query(account,d1_token,db,sql)
    return (cfg,guard,active,latest,details,query,account,token)


def capture_recipient_context_cli(args):
    raw,auth,target,prior,before,cfg,guard,active,latest,details,query,account,token=recipient_protected_inputs(args)
    rr=args.prior_receipt_run
    outputs=(args.recipient_context,args.sync_dir/"legacy-public-mirror.json")
    require(not any(p.exists() or p.is_symlink() for p in outputs),"recipient capture output already exists")
    context,manifest=capture_recipient_inputs(capsule_raw=raw,authorization_raw=sync.raw(sync.AUTH_PATH,auth),
        authorization=auth,revision=target,prior_receipt=prior,prior_manifest_raw=before,guard=guard,
        active=active,latest=latest,details=details,query=query,date_ledger_raw=sync.date_ledger_for_capsule(raw))
    for path,body in zip(outputs,(context,manifest)):
        fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
        with os.fdopen(fd,"wb") as stream:stream.write(body)
    print(json.dumps({"status":"recipient_context_captured","context_sha256":sha(context),
                      "manifest_sha256":sha(manifest),"prior_receipt_run":rr},separators=(",",":")))


def prepare_recipient_inactive(ctx,cap,prior,prior_manifest,candidate,*,code_commit,build,active,latest,
                               details,metadata,configuration,upload,cfg,bindings,guard,git_reader):
    """Reuse strict code-only upload after independently rebuilding the old module."""
    anchor=ctx["prior_worker_version"]
    require(active()==latest()==anchor and code_commit==prior.get("code_commit")==sync.SLALOM_CODE,
            "recipient preparation requires the exact pinned predecessor code")
    prior_details=details(anchor)
    old_digest=ctx["prior_runtime_module_sha256"]
    require(prior.get("runtime_module_sha256")==old_digest,"recipient predecessor module proof differs")
    descriptor=prior.get("editorial_overlay")
    overlay=editorial_payload.retain_overlay_from_verified_receipt(prior,anchor,old_digest,active(),latest(),git_reader)
    require(descriptor is not None and type(overlay) is bytes and overlay,"immutable retained editorial bytes unavailable")
    rebuilt=build(prior_manifest,overlay)
    verify_provider_worker_module(prior_details,anchor,old_digest,expected_bundle=rebuilt)
    bundle=build(candidate,overlay)
    require(bundle!=rebuilt and sha(candidate)==ctx["manifest_sha256"],"recipient candidate module or manifest did not match")
    version=upload_strict_version(anchor,active,latest,metadata,upload,cfg,bindings,bundle,
                                  version_tag(candidate),guard,configuration=configuration)
    new_details=details(version)
    verify_provider_worker_module(new_details,version,sha(bundle),expected_bundle=bundle)
    for field in ("assets","compatibility_date","compatibility_flags"):
        require(new_details.get(field)==prior_details.get(field),"retained provider version metadata differs: "+field)
    guard()
    require(active()==anchor and latest()==version,"prepared recipient version not the only inactive successor")
    return version,sha(bundle),descriptor


def recipient_persist_once(path,body):
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    with os.fdopen(fd,"wb") as stream:
        stream.write(body)
        stream.flush()
        os.fsync(stream.fileno())


def prepare_recipient_context_cli(args):
    require(args.attempt_output and args.context_output and args.expected_bindings and args.recipient_context_sha256
            and not any(p.exists() or p.is_symlink() for p in (args.attempt_output,args.context_output)),
            "new recipient attempt/quorum outputs required")
    raw,auth,target,prior,before,cfg,guard,active,latest,details,query,account,token=recipient_protected_inputs(args,phase="prepare")
    context=args.recipient_context.read_bytes()
    auth_raw=sync.raw(sync.AUTH_PATH,auth)
    ctx,cap,candidate,_corrected,snapshot=recipient_activation_candidate(context,args.recipient_context_sha256,
                                                                     raw,auth_raw,auth,target,before,date_ledger_raw=sync.date_ledger_for_capsule(raw))
    recaptured,recalculated=capture_recipient_inputs(capsule_raw=raw,authorization_raw=auth_raw,
        authorization=auth,revision=target,prior_receipt=prior,prior_manifest_raw=before,guard=guard,
        active=active,latest=latest,details=details,query=query,date_ledger_raw=sync.date_ledger_for_capsule(raw))
    require(recaptured==context and recalculated==candidate==(args.sync_dir/"legacy-public-mirror.json").read_bytes(),
            "recipient capture has drifted or candidate file differs")
    env=os.environ
    prefix="/accounts/"+account+"/workers/workers/"+env["CANNAINSIDER_WORKER_ID"]
    zone=env.get("CANNAINSIDER_ZONE_ID")
    require(re.fullmatch(r"[a-f0-9]{32}",zone or ""),"exact recipient Cloudflare zone required")
    def configuration(version):
        return sanitize_live_config(cf_read(account,token,prefix),
                cf_read(account,token,prefix+"/versions/"+version),
                cf_read(account,token,"/zones/"+zone+"/workers/routes"),version)
    def metadata(version):
        return json.loads(cli(["node",args.wrangler.resolve(),"versions","view",version,"--json","--name",WORKER],
                              cwd=args.checkout.resolve(),env=env.copy()))
    code=prior["code_commit"]
    def build(manifest,overlay):
        return build_keep_assets_bundle(args.checkout.resolve(),args.wrangler.resolve(),cfg,manifest,code,editorial_module=overlay)
    def guarded_state():
        guard()
        rows=query(RECIPIENT_D1_READ)
        expected={"revision":ctx["prior_revision"],"snapshot_sha256":ctx["prior_snapshot_sha256"],
                  "canonical_json":ctx["canonical_json"],"slalom_json":ctx["slalom_json"],"document_count":ctx["prior_document_count"]}
        require(rows==[expected],"D1 changed after recipient capture")
        for host in sync.HOSTS:
            body,version=read_recipient_public(host,"/api/release")
            release=json.loads(body,object_pairs_hook=sync.capsule_contract.unique)
            require(version==release.get("version")==ctx["prior_worker_version"]
                and release.get("scope")=="d1-authoritative" and release.get("runtime_revision")==ctx["prior_revision"]
                and release.get("runtime_snapshot_sha256")==ctx["prior_snapshot_sha256"],"live recipient anchor differs")
    guarded_state()
    if sync.capsule_contract.copy_note_review(cap.get("recipient_corrections")):
        public_copy_contract.verify_live(sync.HOSTS,ctx["prior_worker_version"],read_public,successor=False)
    prior_slalom=capture_live_slalom(ctx["prior_worker_version"])
    prior_fields=recipient_read_d1_release(account,env["CLOUDFLARE_D1_API_TOKEN"],cfg["d1_databases"][0]["database_id"],ctx["prior_revision"])
    prior_identity={k:prior_fields[k] for k in ("authorization_sha","manifest_sha256")}
    require(prior_fields["snapshot_sha256"]==ctx["prior_snapshot_sha256"]
            and prior_fields["canonical_json"]==ctx["canonical_json"] and prior_fields["slalom_json"]==ctx["slalom_json"],
            "authenticated D1 predecessor identity differs from capture")
    version,module,overlay=prepare_recipient_inactive(ctx,cap,prior,before,candidate,code_commit=code,
        build=build,active=active,latest=latest,details=details,metadata=metadata,configuration=configuration,
        upload=lambda body,ctype:cf_version_api(account,token,"POST","?bindings_inherit=strict",body,ctype),
        cfg=cfg,bindings=load(args.expected_bindings),guard=guarded_state,git_reader=git_file)
    contract=sync.capsule_contract
    attempt=contract.make_attempt(cap,target,auth,raw,candidate,args.config.read_bytes(),version)
    attempt_bytes=contract.attempt_bytes(attempt)
    state={"status":"recipient_inactive_prepared","mode":"recipient_metadata_only","run_id":int(env["GITHUB_RUN_ID"]),
           "run_attempt":int(env["GITHUB_RUN_ATTEMPT"]),"recipient_context_sha256":sha(context),
           "attempt_sha256":sha(attempt_bytes),"prior_receipt_run":args.prior_receipt_run,
           "prior_snapshot_sha256":ctx["prior_snapshot_sha256"],"target_snapshot_sha256":snapshot,
           "runtime_module_sha256":module,"code_commit":code,"editorial_overlay":overlay,
           "prior_slalom":prior_slalom,"prior_d1_identity":prior_identity,
           "prior_manifest_ref":args.prior_manifest_ref,
           "prior_public_canonical_json":ctx["prior_public_canonical_json"],
           "prior_public_canonical_sha256":sha(ctx["prior_public_canonical_json"].encode()),
           "prior_registry_sha256":ctx["registry_sha256"],"institution_ids":ctx["institution_ids"]}
    if "date_corrections" in cap:
        state["prior_public_registry_json"]=ctx["prior_public_registry_json"]
        state["date_review_sha256"]=ctx["date_review_sha256"]
    recipient_persist_once(args.attempt_output,attempt_bytes)
    recipient_persist_once(args.context_output,(json.dumps(state,separators=(",",":"))+"\n").encode())
    print(json.dumps({"status":state["status"],"version":version,"target_sha":target,
                      "manifest_sha256":sha(candidate),"runtime_module_sha256":module},separators=(",",":")))


def recipient_verified_pointer(row,expected,canonical,slalom):
    """Trust exact query results, not the CLI-generated stage summary."""
    fields=("revision","authorization_sha","manifest_sha256","snapshot_sha256","document_count")
    require(isinstance(row,dict) and set(row)==set(fields)|{"canonical_json","slalom_json"}
            and all(row[k]==expected[k] for k in fields)
            and row["canonical_json"]==canonical and row["slalom_json"]==slalom
            and sha(canonical.encode()+b"\0"+slalom.encode())==expected["snapshot_sha256"],
            "authenticated D1 row proof differs")
    return {k:row[k] for k in fields}


def recipient_compare_and_switch(query,guard,active_pointer,prior,target,*,rollback=False):
    """CAS only while the existing release/provider guard still owns the switch."""
    d1=recipient_local_module("d1-runtime-state")
    before,after=(target,prior) if rollback else (prior,target)
    guard()
    require(active_pointer()==before,"foreign D1 predecessor")
    query(d1.recipient_pointer_sql(prior,target,rollback=rollback))
    require(active_pointer()==after,"recipient D1 CAS did not reach exact successor")


def recipient_classify_recovery(active,latest,pointer,prior_worker,target_worker,prior,target):
    """Classify without a retry upload or guessing if an attempt already switched."""
    require(prior_worker!=target_worker and prior!=target,"non-distinct recipient states")
    states={
        (prior_worker,prior_worker):("prior_live",None),
        (prior_worker,target_worker):("prepared_inactive","pointer_switched_worker_inactive"),
        (target_worker,target_worker):("worker_switched_pointer_prior","switched_pending_readback"),
    }
    pair=states.get((active,latest))
    if pair is None:return "foreign"
    if pointer==prior:return pair[0]
    if pointer==target:return pair[1] or "foreign"
    return "foreign"


def verify_recipient_staged_rows(ctx,cap,corrected,snapshot,stage,prior_record,target_record,prior_d1_identity):
    """Match the D1 stage summary and independently retrieved prior/target rows."""
    tx=recipient_local_module("recipient-metadata-transaction")
    target={"revision":ctx["target_revision"],"authorization_sha":ctx["authorization_commit"],
            "manifest_sha256":ctx["manifest_sha256"],"snapshot_sha256":snapshot,"document_count":ctx["prior_document_count"]}
    prior={"revision":ctx["prior_revision"],"authorization_sha":prior_d1_identity["authorization_sha"],
           "manifest_sha256":prior_d1_identity["manifest_sha256"],"snapshot_sha256":ctx["prior_snapshot_sha256"],
           "document_count":ctx["prior_document_count"]}
    require(stage=={"status":"date_metadata_stage_prepared" if "date_corrections" in cap else "recipient_metadata_stage_prepared","revision":target["revision"],
              "prior_revision":prior["revision"],"snapshot_sha256":target["snapshot_sha256"],
              "prior_snapshot_sha256":prior["snapshot_sha256"],"document_count":target["document_count"],
              "changed_metadata_records":len(sync.capsule_contract.metadata_changes(cap)),"changed_documents":0,"r2_writes":0},
              "detached D1 stage summary differs")
    prior=recipient_verified_pointer(prior_record,prior,ctx["canonical_json"],ctx["slalom_json"])
    target=recipient_verified_pointer(target_record,target,tx.encode(corrected).decode(),ctx["slalom_json"])
    return prior,target


def recipient_worker_first_switch(*,prior_worker,target_worker,prior,target,active,latest,pointer,
                                  query,deploy,guard,readback,rollback_readback,worker_first_readback,recovering=False):
    """A10 only: the exact successor Worker can serve both immutable pointers.
    Never expose the old Worker to the target pointer. Recovery of an ambiguous
    pre-CAS/rollback interruption restores the predecessor without new upload.
    """
    def state():
        return recipient_classify_recovery(active(),latest(),pointer(),prior_worker,target_worker,prior,target)
    def owned(expected):
        guard();require(state()==expected,"A10 Worker-first ownership drift")
    def restore():
        guard();current=state()
        require(current in ("prepared_inactive","pointer_switched_worker_inactive","worker_switched_pointer_prior","switched_pending_readback"),
                "A10 foreign Worker-first rollback state")
        if pointer()==target:
            # Even a legacy unsafe combination is repaired by restoring D1
            # before any Worker deployment. CAS is still exact and guarded.
            recipient_compare_and_switch(query,guard,pointer,prior,target,rollback=True)
        guard();current=state()
        if current=="worker_switched_pointer_prior":
            # The prior pointer is already restored; a failed successor proof
            # must not prevent the known-safe old Worker from being restored.
            owned("worker_switched_pointer_prior");deploy(prior_worker)
        owned("prepared_inactive");require(rollback_readback() is True,"A10 predecessor readback not verified");owned("prepared_inactive")
    guard();current=state()
    if recovering and current in ("prior_live","prepared_inactive"):
        require(rollback_readback() is True,"A10 predecessor readback not verified");owned(current);return None
    if recovering and current in ("pointer_switched_worker_inactive","worker_switched_pointer_prior"):
        restore();return None
    require(current in ("prepared_inactive","switched_pending_readback"),"A10 foreign Worker-first state")
    try:
        if current=="prepared_inactive":
            owned("prepared_inactive");deploy(target_worker)
            owned("worker_switched_pointer_prior")
            # Both hosts must return exact predecessor data from successor
            # Worker, not merely a successful provider configuration update.
            require(worker_first_readback() is True,"A10 intermediate readback not verified");owned("worker_switched_pointer_prior")
            recipient_compare_and_switch(query,lambda:owned("worker_switched_pointer_prior"),pointer,prior,target)
        owned("switched_pending_readback")
        result=readback();require(result is True,"A10 target readback not verified");owned("switched_pending_readback")
        return result
    except Exception:
        guard()
        if state() in ("prepared_inactive","pointer_switched_worker_inactive","worker_switched_pointer_prior","switched_pending_readback"):
            restore()
            if recovering:return None
        raise


def commit_recipient_prepared(*, prior_worker,target_worker,prior,target,active,latest,pointer,
                               query,deploy,guard,readback,rollback_readback,worker_first_readback=None):
    """Run only for the existing serialized protected transaction after durable proof."""
    if worker_first_readback is not None:
        return recipient_worker_first_switch(prior_worker=prior_worker,target_worker=target_worker,prior=prior,target=target,
            active=active,latest=latest,pointer=pointer,query=query,deploy=deploy,guard=guard,readback=readback,
            rollback_readback=rollback_readback,worker_first_readback=worker_first_readback)
    def state():
        return recipient_classify_recovery(active(),latest(),pointer(),prior_worker,target_worker,prior,target)
    guard()
    current=state()
    if current=="switched_pending_readback":
        # Reconciliation never uploads and never moves an already switched pointer.
        return readback()
    require(current=="prepared_inactive","recipient transaction is foreign, interrupted or already rolled back")
    try:
        recipient_compare_and_switch(query,guard,pointer,prior,target)
        guard()
        require(state()=="pointer_switched_worker_inactive","recipient pointer switched into a foreign state")
        deploy(target_worker)
        require(state()=="switched_pending_readback","recipient Worker did not reach sole successor")
        guard()
        return readback()
    except Exception:
        # Never roll back unknown Provider or D1 state. Re-read all identities
        # rather than treating a failed deploy/read timeout as a known state.
        guard()
        current=state()
        if current in ("pointer_switched_worker_inactive","switched_pending_readback","worker_switched_pointer_prior"):
            if pointer()==target:
                recipient_compare_and_switch(query,guard,pointer,prior,target,rollback=True)
            guard()
            require(latest()==target_worker and pointer()==prior,"recipient rollback ownership drift")
            serving=active()
            require(serving in (prior_worker,target_worker),"recipient rollback Worker drift")
            if serving==target_worker:deploy(prior_worker)
            require(active()==prior_worker and latest()==target_worker and pointer()==prior,
                    "recipient rollback did not restore exact predecessor")
            rollback_readback()
        raise


RECIPIENT_RELEASE_COLUMNS=("revision,authorization_sha,manifest_sha256,snapshot_sha256,document_count,"
                           "canonical_json,slalom_json")


def recipient_read_d1_release(account,token,db,revision,*,allow_missing=False):
    require(sync.COMMIT.fullmatch(revision or ""),"invalid recipient runtime revision")
    rows=cf_d1_query(account,token,db,"SELECT "+RECIPIENT_RELEASE_COLUMNS+" FROM runtime_release WHERE revision='"+revision+"'")
    if allow_missing and rows==[]:return None
    require(isinstance(rows,list) and len(rows)==1 and rows[0].get("revision")==revision,"exact recipient D1 revision row unavailable")
    return rows[0]


def recipient_durable_state(args,context_raw,expected_attempt):
    env=os.environ
    run,attempt=args.attempt_run,args.attempt_number
    require(str(run)==env.get("GITHUB_RUN_ID") and str(attempt)==env.get("GITHUB_RUN_ATTEMPT"),
            "recipient durable artifacts must belong to this exact protected run attempt")
    protected=trusted_attempt(run,attempt,args.authorization_ref)
    require(protected==args.attempt_output.read_bytes(),"local attempt differs from immutable protected artifact")
    sync.capsule_contract.verify_durable_attempt(protected,expected_attempt)
    raw=sync.trusted_artifact(run,recovery_context_name(run,attempt),"activation-context.json",16*1024*1024)
    state=json.loads(raw,object_pairs_hook=sync.capsule_contract.unique)
    fields={"status","mode","run_id","run_attempt","recipient_context_sha256","attempt_sha256","prior_receipt_run",
                         "prior_snapshot_sha256","target_snapshot_sha256","runtime_module_sha256","code_commit",
                         "editorial_overlay","prior_slalom","prior_d1_identity","prior_manifest_ref",
                         "prior_public_canonical_json","prior_public_canonical_sha256","prior_registry_sha256","institution_ids"}
    context=json.loads(context_raw,object_pairs_hook=sync.capsule_contract.unique)
    if "date_review_sha256" in context:
        fields|={"prior_public_registry_json","date_review_sha256"}
        require(state.get("prior_public_registry_json")==context["prior_public_registry_json"]
                and state.get("date_review_sha256")==context["date_review_sha256"],"durable date proof transport differs")
    require(set(state)==fields and state["status"]=="recipient_inactive_prepared" and state["mode"]=="recipient_metadata_only"
            and state["run_id"]==run and state["run_attempt"]==attempt
            and state["recipient_context_sha256"]==sha(context_raw)==args.recipient_context_sha256
            and state["attempt_sha256"]==sha(protected)
            and state["prior_receipt_run"]==args.prior_receipt_run
            and sync.SHA.fullmatch(state["runtime_module_sha256"]),"protected recipient state differs from this attempt")
    return state


def activate_recipient_context_cli(args):
    require(args.final_receipt and not args.final_receipt.exists() and not args.final_receipt.is_symlink()
            and args.recipient_stage and args.attempt_output and args.expected_bindings and args.recipient_context_sha256
            and args.attempt_run and args.attempt_number,"exact prepared recipient inputs required")
    raw,auth,target,prior,before,cfg,guard,active,latest,details,_query,account,token=recipient_protected_inputs(args,phase="activate")
    context=args.recipient_context.read_bytes()
    auth_raw=sync.raw(sync.AUTH_PATH,auth)
    ctx,cap,candidate,corrected,snapshot=recipient_activation_candidate(context,args.recipient_context_sha256,
                                                                     raw,auth_raw,auth,target,before,date_ledger_raw=sync.date_ledger_for_capsule(raw))
    contract=sync.capsule_contract
    require(candidate==(args.sync_dir/"legacy-public-mirror.json").read_bytes(),"prepared recipient manifest differs")
    claimed=contract.validate_attempt(json.loads(args.attempt_output.read_bytes(),object_pairs_hook=contract.unique))
    expected_attempt=contract.make_attempt(cap,target,auth,raw,candidate,args.config.read_bytes(),claimed["new_version"])
    state=recipient_durable_state(args,context,expected_attempt)
    return recipient_switch_with_verified_inputs(args,ctx,cap,candidate,corrected,snapshot,state,expected_attempt,
        raw,auth,target,prior,cfg,guard,active,latest,details,account,token)


def recipient_switch_with_verified_inputs(args,ctx,cap,candidate,corrected,snapshot,state,expected_attempt,
             raw,auth,target,prior,cfg,guard,active,latest,details,account,token,*,recovering=False):
    contract=sync.capsule_contract
    old=ctx["prior_worker_version"]; new=expected_attempt["new_version"]
    require(state["target_snapshot_sha256"]==snapshot and state["prior_snapshot_sha256"]==ctx["prior_snapshot_sha256"]
            and state["code_commit"]==prior["code_commit"]==sync.SLALOM_CODE and state["editorial_overlay"]==prior["editorial_overlay"],
            "recipient durable proof or pinned editorial metadata differs")
    env=os.environ
    d1_token=env["CLOUDFLARE_D1_API_TOKEN"]; db=cfg["d1_databases"][0]["database_id"]
    def d1(sql):return cf_d1_query(account,d1_token,db,sql)
    stage=recipient_stage_summary(ctx,cap,snapshot) if recovering else json.loads(
        args.recipient_stage.read_bytes(),object_pairs_hook=contract.unique)
    prior_row=recipient_read_d1_release(account,d1_token,db,ctx["prior_revision"])
    target_row=recipient_read_d1_release(account,d1_token,db,target,allow_missing=recovering)
    if target_row is not None:
        previous,staged=verify_recipient_staged_rows(ctx,cap,corrected,snapshot,stage,prior_row,target_row,state["prior_d1_identity"])
    else:
        previous=recipient_verified_pointer(prior_row,{"revision":ctx["prior_revision"],**state["prior_d1_identity"],
            "snapshot_sha256":ctx["prior_snapshot_sha256"],"document_count":ctx["prior_document_count"]},
            ctx["canonical_json"],ctx["slalom_json"])
        staged=None
    def pointer():
        rows=d1("SELECT "+",".join("r."+k for k in ("revision","authorization_sha","manifest_sha256","snapshot_sha256","document_count"))
                +" FROM runtime_pointer p JOIN runtime_release r ON r.revision=p.revision WHERE p.singleton=1")
        require(isinstance(rows,list) and len(rows)==1,"one exact active recipient pointer required")
        return rows[0]
    prefix="/accounts/"+account+"/workers/workers/"+env["CANNAINSIDER_WORKER_ID"]
    zone=env.get("CANNAINSIDER_ZONE_ID")
    require(re.fullmatch(r"[a-f0-9]{32}",zone or ""),"exact recipient Cloudflare zone required")
    expected_bindings=load(args.expected_bindings)
    def verify_providers():
        guard()
        for v,h in ((old,ctx["prior_runtime_module_sha256"]),(new,state["runtime_module_sha256"])):
            verify_provider_worker_module(details(v),v,h)
            actual,bindings=sanitize_live_config(cf_read(account,token,prefix),
                   cf_read(account,token,prefix+"/versions/"+v),
                   cf_read(account,token,"/zones/"+zone+"/workers/routes"),v)
            require(actual==cfg,"recipient provider configuration changed")
            contract.verify_bindings(expected_bindings,bindings)
        require(latest() in ((old,new) if recovering else (new,)),"recipient successor is no longer latest")
    def deploy(v):
        require(v in (old,new),"recipient deploy outside exact attempt")
        cli(["node",args.wrangler.resolve(),"versions","deploy",v+"@100","--yes","--name",WORKER],
            cwd=args.checkout.resolve(),env=env.copy())
    anchors={old:(ctx["prior_revision"],ctx["prior_snapshot_sha256"]),new:(target,snapshot)}
    def scoped_read(host,path,version):
        return read_public(host,path,version,recipient_peer=(old if version==new else new))
    def observe(version):
        output={}
        for host in sync.HOSTS:
            (release,rv),(registry,uv),(canonical,cv)=[read_recipient_public(host,path) for path in RECIPIENT_PUBLIC_PATHS[:3]]
            release=json.loads(release,object_pairs_hook=contract.unique)
            recipient_verify_propagation_sample(host,version,(rv,uv,cv),release,anchors)
            slalom=json.loads(scoped_read(host,"/data/justice-slalom.json",version)[0],object_pairs_hook=contract.unique)
            output[host]=(version,release,registry,canonical,slalom)
        return output
    def permit_read_only_retry(worker,row):
        guard()
        require(active()==worker and latest()==new and pointer()==row,
                "recipient provider/pointer changed while waiting for readback")
    overlay=state["editorial_overlay"]
    probes=editorial_target_probes(overlay)
    def read_new():
        observed=observe(new)
        if "date_corrections" in cap:
            home_reads={}
            def date_editorial_read(host,path,version):
                body,headers=scoped_read(host,path,version)
                if path in ("/index.html","/en.html"):home_reads[host,path]=body
                return body,headers
            editorial_readback(probes,new,overlay,read=date_editorial_read)
            for host in sync.HOSTS:
                for path,lang,article in (("/index.html","cs","/zpravy/04082026-010.html"),
                                          ("/en.html","en","/news/04082026-010.html")):
                    require((host,path) in home_reads,"date runtime audited home response missing")
                    verify_date_runtime_html(home_reads[host,path],corrected,lang,home=True)
                    verify_date_runtime_html(scoped_read(host,article,new)[0],corrected,lang)
        else:
            editorial_readback(probes,new,overlay,read=scoped_read)
        if contract.party_review(cap.get("recipient_corrections")) or contract.party_reference_review(cap.get("recipient_corrections")):
            for host in sync.HOSTS:
                for lang in ("cs","en"):
                    verify_party_chronology_html(scoped_read(host,"/chronology/?lang="+lang,new)[0],
                                                 corrected,cap["recipient_corrections"],lang)
        result=recipient_activation_readback(cap,ctx,corrected,snapshot,state["prior_slalom"],observed,
                                             new,state["runtime_module_sha256"],html_parity=True)
        if contract.copy_note_review(cap.get("recipient_corrections")):
            result["verified_public_alias_pdf_gets"]=public_copy_contract.verify_live(sync.HOSTS,new,scoped_read,successor=True)
        require(active()==latest()==new and pointer()==staged,"recipient successor changed during readback")
        return {**result,"source_sha":cap["source_sha"],"baseline_sha":ctx["prior_revision"],
                "authorization_sha":auth,"capsule_sha256":sha(raw),"manifest_sha256":sha(candidate),
                "code_commit":state["code_commit"],"editorial_overlay":overlay,"verified_at":datetime.datetime.now(datetime.timezone.utc).isoformat(),
                "hosts":[{"host":h,"registry_count":ctx["prior_document_count"],"verified_documents":0} for h in sync.HOSTS]}
    def readback():
        return recipient_wait_for_propagation(read_new,lambda:permit_read_only_retry(new,staged))
    def read_old():
        for h,(_v,release,registry,canonical,slalom) in observe(old).items():
            require(release.get("version")==old and release.get("scope")=="d1-authoritative"
                 and release.get("runtime_revision")==ctx["prior_revision"]
                 and release.get("runtime_snapshot_sha256")==ctx["prior_snapshot_sha256"]
                 and sha(registry)==ctx["registry_sha256"] and canonical.decode()==ctx["prior_public_canonical_json"]
                 and slalom==state["prior_slalom"],"recipient rollback live readback mismatch "+h)
        editorial_readback(probes,old,overlay,read=scoped_read)
        if contract.copy_note_review(cap.get("recipient_corrections")):
            public_copy_contract.verify_live(sync.HOSTS,old,scoped_read,successor=False)
    def rollback_readback():
        return recipient_wait_for_propagation(read_old,lambda:permit_read_only_retry(old,previous))
    if recovering and staged is None:
        require(not args.recipient_resume_prepared,"recipient explicit resume requires the exact staged D1 row")
        verify_providers()
        require(active()==old and pointer()==previous,"missing staged row in mixed recipient recovery")
        rollback_readback()
        require(active()==old and pointer()==previous,"recipient predecessor moved during verification")
        print(json.dumps({"status":"previous_version_verified","mode":"recipient_metadata_only"}))
        return
    if not recovering and contract.copy_note_review(cap.get("recipient_corrections")):
        require(active()==old and pointer()==previous,"copy alias predecessor moved")
        public_copy_contract.verify_live(sync.HOSTS,old,scoped_read,successor=False)
    switch=recover_recipient_prepared if recovering else commit_recipient_prepared
    if recovering and args.recipient_resume_prepared:
        require(active()==old and latest()==new and pointer()==previous,
                "recipient explicit resume requires exact staged inactive attempt on verified prior pair")
        rollback_readback()
        verify_providers()
        require(active()==old and latest()==new and pointer()==previous,
                "recipient predecessor changed after resume verification")
        switch=commit_recipient_prepared
    result=switch(prior_worker=old,target_worker=new,prior=previous,target=staged,
        active=active,latest=latest,pointer=pointer,query=d1,deploy=deploy,guard=verify_providers,readback=readback,
        rollback_readback=rollback_readback)
    if recovering and result is None:
        print(json.dumps({"status":"previous_version_verified","mode":"recipient_metadata_only"}))
        return
    if recovering:
        result.update({"recovered_run":args.attempt_run,"recovered_attempt":args.attempt_number,
                       "recovered_head":auth,"recovery_head":os.environ["GITHUB_SHA"]})
        args.sync_dir.mkdir(mode=0o700,parents=False,exist_ok=False)
        recipient_persist_once(args.sync_dir/"legacy-public-mirror.json",candidate)
    recipient_persist_once(args.final_receipt,(json.dumps(result,separators=(",",":"))+"\n").encode())
    print(json.dumps({"status":"published" if recovering else result["status"],"mode":result["mode"],"target_sha":target,
                      "changed_metadata_records":result["changed_metadata_records"]},separators=(",",":")))


class RecipientPropagationPending(ValueError):
    """Only an already authenticated member of the exact old/new pair is stale."""


def recipient_verify_propagation_sample(host,wanted,versions,release,anchors):
    require(len(versions)==3 and set(versions)<=set(anchors) and wanted in anchors,
            "foreign recipient Worker readback: "+host)
    rv=versions[0]
    require(release.get("version")==rv and release.get("scope")=="d1-authoritative"
            and (release.get("runtime_revision"),release.get("runtime_snapshot_sha256")) in anchors.values(),
            "foreign recipient revision/snapshot readback: "+host)
    if any(v!=wanted for v in versions) or (release["runtime_revision"],release["runtime_snapshot_sha256"])!=anchors[wanted]:
        raise RecipientPropagationPending(host+"/api/release")


def require_exact_web_only_baseline(capsule,delta,receipt,target,prior,candidate,prior_bytes):
    """Propagation tolerance applies only to exact immutable document state."""
    contract=sync.capsule_contract
    require(capsule.get("web_assets") and capsule.get("documents")==[] and not delta
            and receipt.get("status")=="no_append_delta"
            and all(receipt.get(k)==[] for k in ("added","pending_activation","deferred","r2_readback"))
            and target==prior==capsule["prior_release_sha"]
            and json.loads(candidate,object_pairs_hook=contract.unique)==json.loads(prior_bytes,object_pairs_hook=contract.unique),
            "web-only activation changed document, mirror or R2 state")


WEB_ACTIVATION_POINTER_SQL=("SELECT p.revision,r.snapshot_sha256 FROM runtime_pointer p "
                            "JOIN runtime_release r ON p.revision=r.revision WHERE p.singleton=1")


def verified_web_activation_pointer(rows,target,snapshot=None):
    require(isinstance(rows,list) and len(rows)==1 and set(rows[0])=={"revision","snapshot_sha256"}
            and rows[0]["revision"]==target and sync.SHA.fullmatch(rows[0]["snapshot_sha256"] or "")
            and (snapshot is None or rows[0]["snapshot_sha256"]==snapshot),
            "web-only D1 revision/snapshot mismatch")
    return rows[0]["snapshot_sha256"]


def read_web_activation_pair(host,path,version,old,new,target,snapshot):
    require(version in (old,new) and old!=new,"unknown web-only readback Worker")
    other=old if version==new else new
    # Release is special: prove the immutable D1 identity even on a known
    # stale Worker before considering a retry. All ordinary HTTP/URL errors
    # and all foreign/missing Worker headers fail without retrying.
    if path=="/api/release":
        body,observed=read_recipient_public(host,path)
        release=json.loads(body,object_pairs_hook=sync.capsule_contract.unique)
        require(observed in (old,new) and release.get("version")==observed
                and release.get("scope")=="d1-authoritative" and release.get("runtime_revision")==target
                and release.get("runtime_snapshot_sha256")==snapshot,
                "foreign web-only release identity: "+host)
        if observed!=version:raise RecipientPropagationPending(host+path)
        return body,{"X-CannaInsider-Version":observed}
    return read_public(host,path,version,recipient_peer=other)


def recipient_wait_for_propagation(readback,guard,*,tries=12,seconds=75,clock=time.monotonic,sleep=time.sleep):
    """Retry reads only on known stale old/new identity, not HTTP/hash/schema errors."""
    deadline=clock()+seconds
    for attempt in range(tries):
        try:return readback()
        except RecipientPropagationPending as pending:
            remaining=deadline-clock()
            if attempt+1==tries or remaining<=0:
                raise ValueError("recipient known-version propagation deadline expired: "+str(pending)) from pending
            guard()
            sleep(min(2+attempt,8,remaining))
            guard()


def recipient_stage_summary(ctx,cap,snapshot):
    return {"status":"date_metadata_stage_prepared" if "date_corrections" in cap else "recipient_metadata_stage_prepared","revision":ctx["target_revision"],
            "prior_revision":ctx["prior_revision"],"snapshot_sha256":snapshot,
            "prior_snapshot_sha256":ctx["prior_snapshot_sha256"],"document_count":ctx["prior_document_count"],
            "changed_metadata_records":len(sync.capsule_contract.metadata_changes(cap)),"changed_documents":0,"r2_writes":0}


def recover_recipient_prepared(*, prior_worker,target_worker,prior,target,active,latest,pointer,
                                query,deploy,guard,readback,rollback_readback,worker_first_readback=None):
    """Recover only this exact attempt. Never upload or retry an inactive, possibly rolled-back attempt."""
    if worker_first_readback is not None:
        return recipient_worker_first_switch(prior_worker=prior_worker,target_worker=target_worker,prior=prior,target=target,
            active=active,latest=latest,pointer=pointer,query=query,deploy=deploy,guard=guard,readback=readback,
            rollback_readback=rollback_readback,worker_first_readback=worker_first_readback,recovering=True)
    def state():
        return recipient_classify_recovery(active(),latest(),pointer(),prior_worker,target_worker,prior,target)
    guard()
    current=state()
    if current in ("prior_live","prepared_inactive"):
        rollback_readback()
        require(state()==current,"recipient predecessor moved during recovery verification")
        return None
    require(current in ("pointer_switched_worker_inactive","worker_switched_pointer_prior","switched_pending_readback"),
            "foreign recipient recovery state; no change")
    # Either the exact pointer was already switched, or an interruption occurred
    # after reverting the pointer. Continue the corresponding direction only.
    if current=="worker_switched_pointer_prior":
        require(state()==current,"recipient rollback state changed")
        deploy(prior_worker)
        require(state()=="prepared_inactive","recipient rollback did not restore exact predecessor")
        rollback_readback()
        return None
    try:
        if current=="pointer_switched_worker_inactive":
            require(state()==current,"recipient switch moved before recovery deployment")
            deploy(target_worker)
        require(state()=="switched_pending_readback","recipient recovery yielded unexpected serving state")
        guard()
        return readback()
    except Exception:
        guard()
        observed=state()
        if observed in ("pointer_switched_worker_inactive","switched_pending_readback","worker_switched_pointer_prior"):
            if pointer()==target:
                recipient_compare_and_switch(query,guard,pointer,prior,target,rollback=True)
            guard()
            require(latest()==target_worker and pointer()==prior,"recipient rollback drift")
            serving=active()
            require(serving in (prior_worker,target_worker),"recipient rollback Worker drift")
            if serving==target_worker:deploy(prior_worker)
            require(state()=="prepared_inactive","recipient recovery could not prove exact rollback")
            rollback_readback()
            return None
        raise


def recipient_rederive_recovery_context(*, state,attempt,receipt,prior_row,raw):
    """Assemble exact original context from protected public evidence and fresh raw D1 bytes."""
    tx=recipient_local_module("recipient-metadata-transaction")
    pub=state["prior_public_canonical_json"]
    require(type(pub) is str and sha(pub.encode())==state["prior_public_canonical_sha256"]
            and sync.SHA.fullmatch(state["prior_registry_sha256"] or "")
            and isinstance(state["institution_ids"],list)
            and all(isinstance(v,str) and v for v in state["institution_ids"])
            and len(set(state["institution_ids"]))==len(state["institution_ids"]),
            "recipient recovery prior public evidence differs")
    expected={"revision":attempt["prior_release_sha"],**state["prior_d1_identity"],
              "snapshot_sha256":state["prior_snapshot_sha256"],"document_count":prior_row["document_count"]}
    recipient_verified_pointer(prior_row,expected,prior_row["canonical_json"],prior_row["slalom_json"])
    require(prior_row["revision"]==receipt["target_sha"]
            and attempt["prior_version"]==receipt["runtime_version"]
            and all(h["registry_count"]==prior_row["document_count"] for h in receipt["hosts"]),
            "recipient recovery receipt is not the raw D1 predecessor")
    ctx={"prior_revision":prior_row["revision"],"prior_worker_version":attempt["prior_version"],
         "prior_snapshot_sha256":prior_row["snapshot_sha256"],"prior_document_count":prior_row["document_count"],
         "registry_sha256":state["prior_registry_sha256"],"prior_runtime_module_sha256":receipt["runtime_module_sha256"],
         "target_revision":attempt["target_sha"],"authorization_commit":attempt["authorization_sha"],
         "capsule_sha256":sha(raw),"manifest_sha256":attempt["manifest_sha256"],
         "canonical_json":prior_row["canonical_json"],"slalom_json":prior_row["slalom_json"],
         "prior_public_canonical_json":pub,"institution_ids":state["institution_ids"]}
    cap=sync.capsule_contract.parse(raw)
    if "date_corrections" in cap:
        require(state.get("date_review_sha256")==cap["date_corrections"]["publication_review_sha256"]==sync.capsule_contract.DATE_REVIEW_SHA256
                and isinstance(state.get("prior_public_registry_json"),str)
                and sha(state["prior_public_registry_json"].encode())==state["prior_registry_sha256"],
                "date recovery durable transport or proof differs")
        ctx["prior_public_registry_json"]=state["prior_public_registry_json"]
        ctx["date_review_sha256"]=state["date_review_sha256"]
    else:
        require("date_review_sha256" not in state and "prior_public_registry_json" not in state,"date proof outside typed recovery")
    context=tx.encode(ctx)+b"\n"
    require(sha(context)==state["recipient_context_sha256"],"reconstructed recipient context differs from original attempt")
    return context


def recover_recipient_context_cli(args):
    env=os.environ
    require(args.cloud_ci and args.direct_capsule and args.capsule and args.authorization_ref and args.expected_gh_pages
            and args.config and args.checkout and args.wrangler and args.prior_manifest_ref and args.expected_bindings
            and args.attempt_run and args.attempt_number and args.final_receipt and not args.final_receipt.exists()
            and args.sync_dir and not args.sync_dir.exists()
            and not any((args.resume,args.reconcile_active,args.activate,args.prepare_version,args.activate_prepared,args.orphan_run))
            and env.get("GITHUB_ACTIONS")=="true" and env.get("GITHUB_REPOSITORY")==REPO
            and env.get("GITHUB_EVENT_NAME")=="workflow_dispatch" and env.get("GITHUB_REF")=="refs/heads/main"
            and env.get("GITHUB_JOB")=="recover-production" and env.get("RECOVERY_OPERATION")=="recover"
            and env.get("AUTH_SHA")==args.authorization_ref and env.get("GITHUB_SHA")==sync.branch("main"),
            "recipient recovery outside protected existing recovery job")
    raw=args.capsule.read_bytes();auth=args.authorization_ref;target=args.expected_gh_pages
    head=env["GITHUB_SHA"];run=args.attempt_run;number=args.attempt_number
    producer=sync.trusted_recovery_producer(run,number,auth,head)
    require(producer.get("head_sha")==auth and producer.get("event")=="workflow_dispatch"
            and producer.get("conclusion") in ("success","failure","cancelled","timed_out"),
            "recipient recovery is not the exact original terminal dispatch")
    require(not args.recipient_resume_prepared or producer["conclusion"] in ("failure","cancelled","timed_out"),
            "explicit recipient resume only accepts a terminal failed/interrupted original attempt")
    contract=sync.capsule_contract
    attempt_raw=trusted_attempt(run,number,auth)
    attempt=contract.validate_attempt(json.loads(attempt_raw,object_pairs_hook=contract.unique))
    contract.verify_durable_attempt(attempt_raw,attempt)
    state_raw=sync.trusted_artifact(run,recovery_context_name(run,number),"activation-context.json",16*1024*1024)
    state=json.loads(state_raw,object_pairs_hook=contract.unique)
    require(state.get("status")=="recipient_inactive_prepared" and state.get("mode")=="recipient_metadata_only"
            and state.get("run_id")==run and state.get("run_attempt")==number and state.get("attempt_sha256")==sha(attempt_raw)
            and state.get("prior_manifest_ref")==args.prior_manifest_ref
            and attempt["target_sha"]==target and attempt["authorization_sha"]==auth 
            and attempt["capsule_sha256"]==sha(raw) and attempt["config_sha256"]==sha(args.config.read_bytes()),
            "protected recipient recovery attempt, context or current config differs")
    proof_raw=sync.trusted_artifact(run,"cannainsider-recipient-apply-proof-"+str(run)+"-"+str(number),
                                    "recipient-apply-proof.json",64*1024)
    proof=json.loads(proof_raw,object_pairs_hook=contract.unique)
    proof_identity={"authorization_sha":auth,"target_revision":target,"capsule_sha256":sha(raw),
                    "context_sha256":state["recipient_context_sha256"],"run_id":run,"run_attempt":number}
    require(set(proof)==set(proof_identity)|{"dry_run_id","dry_run_attempt","dry_run_artifact_id","dry_run_zip_sha256","dry_run_inner_sha256"}
            and all(proof[k]==v for k,v in proof_identity.items())
            and all(type(proof[k]) is int and proof[k]>0 for k in ("dry_run_id","dry_run_attempt","dry_run_artifact_id"))
            and all(sync.SHA.fullmatch(proof[k] or "") for k in ("dry_run_zip_sha256","dry_run_inner_sha256")),
            "protected recipient recovery does not match the same-attempt dry-run proof")
    receipt_run=state["prior_receipt_run"]
    cap,prior,guard=sync.verify_recipient_git_recovery(auth,raw,receipt_run,target,head,original_run=run,original_attempt=number,
        prior_public_canonical=state["prior_public_canonical_json"].encode(),
        prior_public_canonical_sha256=state["prior_public_canonical_sha256"])
    before=sync.prior_manifest_bytes(receipt_run,prior,args.prior_manifest_ref)
    cfg,guard,active,latest,details,_query,account,token=recipient_provider_inputs(args,guard)
    prior_row=recipient_read_d1_release(account,env["CLOUDFLARE_D1_API_TOKEN"],cfg["d1_databases"][0]["database_id"],attempt["prior_release_sha"])
    context=recipient_rederive_recovery_context(state=state,attempt=attempt,receipt=prior,prior_row=prior_row,raw=raw)
    ctx,rehydrated_cap,candidate,corrected,snapshot=recipient_activation_candidate(context,sha(context),raw,
        sync.raw(sync.AUTH_PATH,auth),auth,target,before,date_ledger_raw=sync.date_ledger_for_capsule(raw))
    require(cap==rehydrated_cap and attempt==contract.make_attempt(cap,target,auth,raw,candidate,args.config.read_bytes(),
                                                                  attempt["new_version"]),
            "protected recipient attempt differs from reconstructed exact candidate")
    return recipient_switch_with_verified_inputs(args,ctx,cap,candidate,corrected,snapshot,state,attempt,
        raw,auth,target,prior,cfg,guard,active,latest,details,account,token,recovering=True)


def verify_date_runtime_html(raw,canonical,lang,*,home=False):
    """Read-only production view proof: preserve exact event membership, dates
    and explicit publication readback labels in existing pages."""
    text=raw.decode("utf-8")
    en=lang=="en";order="doc-cz-pcr-krpt-2026-08-20-rr-ku-54-2021"
    by_id=sync.capsule_contract.by_id(canonical)
    expected={d["id"] for d in by_id.values()
              if d.get("submission_side")=="incoming_from_state_or_public_institution"
              and d.get("document_type")!="state_record_attachment" and d.get("release_excluded") is not True
              and ((d.get("timeline_date") if d["id"]==order else d.get("issue_date")) or "")>="2026-05-01"}
    table_id="en-chronology-list" if en else "chronologie-seznam"
    tables=re.findall(r'<table id="'+table_id+r'"[^>]*>.*?</table>',text,re.S)
    require(len(tables)==1,"date runtime Godot table unavailable")
    attr="data-document-id" if en else "data-state-love-id"
    rows=re.findall(r'<tr[^>]*'+attr+r'="([^"]+)"[^>]*>.*?</tr>',tables[0],re.S)
    require(len(rows)==len(set(rows))==len(expected) and set(rows)==expected,"date runtime Godot membership differs")
    row=re.findall(r'<tr[^>]*'+attr+r'="'+order+r'"[^>]*>.*?</tr>',tables[0],re.S)
    label="Evidence/receipt date; order issued" if en else "Datum evidence/doručení; rozkaz vydán"
    require(len(row)==1 and 'data-issue-date="2021-11-11" data-event-date="2026-08-20"' in row[0]
            and label in row[0],"date runtime does not distinguish order source from evidence event")
    if home:
        cards=re.findall(r'<article class="latest-record-card"[^>]*data-document-id="([^"]+)"[^>]*>.*?</article>',text,re.S)
        rows_count=len([d for d in by_id.values() if d.get("release_excluded") is not True])
        require(len(cards)==len(set(cards))==rows_count,"date runtime home card membership differs")
        marker="Publication verified:" if en else "Zveřejnění ověřeno:"
        proofs={d["id"] for d in by_id.values() if d.get("publication_verification")}
        actual=set()
        for m in re.finditer(r'<article class="latest-record-card"[^>]*data-document-id="([^"]+)"[^>]*>.*?</article>',text,re.S):
            if marker in m[0]:actual.add(m[1])
        require(actual==proofs,"date runtime verified publication labels differ")
        count_label=(str(len(expected))+" state and public-institution records in Godot" if en else str(len(expected))+" listin státu a veřejných institucí v Godotu")
        require(count_label in text,"date runtime institutional count differs")
    return True


def verify_party_chronology_html(raw, canonical, changes,lang):
    """Check the three exact enrolled party records in the existing chronology."""
    from html import escape,unescape
    text=raw.decode("utf-8")
    en=lang=="en"
    rows=re.findall(r'<li id="(doc-[a-z0-9-]+)" data-document-id="(doc-[a-z0-9-]+)" data-direction="(state|out|private|unknown)">(.*?)</li>',text,re.S)
    by_id=sync.capsule_contract.by_id(canonical)
    by_row={i:body for i,_,_,body in rows}
    parts=re.findall(r'<div data-technical-part-id="(doc-[a-z0-9-]+)"(?: id="(doc-[a-z0-9-]+)")?>(.*?)</div>',text,re.S)
    # Strictly scoped presentation change. The canonical record inventory
    # remains authoritative; only this exact six-part source may be nested.
    nested_ids=set()
    if parts:
        parent="doc-cz-2026-12-15-ks-brno-29a93-spolecne-doplneni"
        ids=[parent]+[parent+"-part-0"+str(i) for i in range(2,7)]
        expected_ranges=[(1,21),(22,48),(49,63),(64,78),(79,93),(94,107)]
        require([i for i,_,_ in parts]==ids and all(i in by_id for i in ids) and parent in by_row,"OUT01 grouped chronology membership differs")
        for idx,(i,anchor,body) in enumerate(parts):
            record=by_id[i];pub=record["public"];first,last=expected_ranges[idx]
            require(anchor==("" if idx==0 else i) and pub.get("source_original_sha256")=="33e5db7f0c5e21b74d8220343abe50b74293513f0ddd5ee281ebd4fb05abead4"
                    and pub.get("source_public_page_count")==last-first+1 and (not idx or record.get("parent_document_id")==parent)
                    and body.count('<a href="/'+escape(pub["pdf"].lstrip("/"),quote=True)+'">')==1 and str(first)+"–"+str(last) in body,
                    "OUT01 grouped chronology evidence differs")
            if idx:nested_ids.add(i);by_row[i]=body
    require(len(rows)+len(nested_ids)==len(by_id) and len({i for i,_,_,_ in rows})==len(rows)
            and not nested_ids.intersection(i for i,_,_,_ in rows) and all(i==j and i in by_id for i,j,_,_ in rows),"party chronology membership differs")
    for change in changes:
        record=by_id[change["id"]];body=by_row[change["id"]]
        wanted=[r["institution_id"] for r in change.get("recipients",(record.get("justice_slalom") or {}).get("recipients",[]))]
        if "recipient_id" in change:wanted.append(change["recipient_id"])
        actual=re.findall(r'data-party-id="([A-Z0-9-]+)"',body)
        if wanted:require(actual==wanted,"party chronology addressee order differs")
        if "author_cs" in change:
            require(escape(change["author_en" if en else "author_cs"]) in body,
                    "party chronology author missing")
        require(body.count('<a href="'+escape(change["pdf"],quote=True)+'">')==1
                and ("Subject: " if en else "Co: ") in body,"party chronology source link differs")
        if wanted:
            for r in change.get("recipients",[]):
                if r.get("reference"):require(escape(r["reference"]) in body,"party chronology reference missing")
                if r.get("basis")=="owner_attestation":
                    require(("addressee confirmed by author" if en else "adresát dle potvrzení autora") in body,
                            "party chronology owner attribution missing")
                    if "reference" not in r:
                        span=re.findall(r'<span class="ci-chron-party" data-party-id="'+re.escape(r["institution_id"])+r'">(.*?)</span>',body,re.S)
                        require(len(span)==1 and "MSP-898/2026-OP-OSV/16" not in unescape(span[0])
                                and ("addressee confirmed by author" if en else "adresát dle potvrzení autora") in span[0],
                                "historical reference falsely shown as current addressee reference or provenance missing")
    return True


def recipient_activation_readback(cap,ctx,corrected,snapshot,prior_slalom,observed,
                                  activated,module_digest,html_parity):
    helper=recipient_local_module("recipient-metadata-transaction")
    require(html_parity is True,"unchanged editorial HTML parity not verified")
    result=helper.verify_no_r2_readback(sync.capsule_contract,cap,ctx,corrected,snapshot,
                                        prior_slalom,observed,activated,module_digest)
    if "date_corrections" in cap:
        result.update(metadata_kind="date",date_review_sha256=cap["date_corrections"]["publication_review_sha256"])
    return {**result,"status":"live_readback_verified","mode":"recipient_metadata_only",
            "runtime_version":activated,"runtime_revision":ctx["target_revision"],
            "verified_documents":0,"r2_reads":0}


@sync.timed("activation.phase")
def cloud_ci_plan(args):
    """Resolve the live rollback anchor without persistent VONS state.

    Read-only provider preflight. The workflow must durably persist the
    candidate version/attempt before enabling the existing activation transaction.
    """
    require(all((args.capsule,args.authorization_ref,args.expected_bindings,args.checkout,
                 args.config,args.wrangler)), "missing cloud CI input")
    refs=(args.authorization_ref,args.expected_gh_pages) if args.direct_capsule else (args.authorization_ref,args.prior_manifest_ref,args.expected_gh_pages,args.expected_staging)
    for ref in refs:
        require(isinstance(ref,str) and sync.COMMIT.fullmatch(ref),"cloud CI requires exact commit identities")
    head=sync.branch("main")
    require(sync.api("compare/"+args.authorization_ref+"..."+head)["status"] in ("identical","ahead"),
            "capsule authorization not on protected main ancestry")
    recovering=args.recover
    reconcile_active=getattr(args,"reconcile_active",False)
    optimized_resume=False
    producer_head=head
    orphan=bool(args.orphan_run)
    optimized=bool(getattr(args,"optimized_bundle",None))
    require(not optimized or (orphan and os.environ.get("PUBLISH_OPERATION")=="orphan_optimized"),"optimized supersede requires explicit workflow mode")
    if orphan:
        independent_proof=read_orphan_proof(args.orphan_proof_run,args.authorization_ref,args.orphan_run,args.orphan_attempt,head)
        require(args.direct_capsule and args.orphan_attempt and (args.prepare_version or args.activate_prepared) and not recovering
                and os.environ.get("GITHUB_EVENT_NAME")=="workflow_dispatch","orphan recovery requires explicit protected document operation")
        sync.verify_recovery_approval(args.authorization_ref,args.capsule.read_bytes(),head)
    recovery_head=head if recovering else None
    web_resume_renewal=None
    restoring=bool(args.direct_capsule and sync.archive_restoration_mode(args.capsule.read_bytes()))
    authorization_phase="activate-commit" if args.activate_prepared else "activate-prepare" if args.prepare_version else "activate-plan"
    authorization_reads=None
    if args.direct_capsule:
        if restoring:
            sync.archive_restoration_protected(args.authorization_ref)
            require(not orphan and not optimized and args.authorization_ref==head,"restoration may recover only its exact retained current authorization")
            capsule,auth=sync.direct_authorization(args.authorization_ref,args.capsule.read_bytes(),archive_restoration_plan=True)
        elif recovering and args.authorization_ref!=head and json.loads(args.capsule.read_bytes()).get("web_assets") and not json.loads(args.capsule.read_bytes())["documents"]:
            capsule,web_resume_renewal=authenticate_web_recovery_approval(
                args.authorization_ref,args.capsule.read_bytes(),head,resume=args.resume)
            auth=sync.raw(sync.AUTH_PATH,args.authorization_ref)
        elif recovering and args.authorization_ref!=head:
            capsule=sync.verify_recovery_approval(args.authorization_ref,args.capsule.read_bytes(),head)
            auth=sync.raw(sync.AUTH_PATH,args.authorization_ref)
        else:
            raw_capsule=args.capsule.read_bytes()
            authorization_head=sync.dispatch_recovery_head(args.authorization_ref)
            if not (recovering or orphan or authorization_head):
                authorization_reads=sync._normal_document_authorization_reads(authorization_phase,args.authorization_ref,raw_capsule)
            capsule,auth=sync.direct_authorization(args.authorization_ref,raw_capsule,recovery_head=authorization_head,
                                                 immutable_reads=authorization_reads,phase=authorization_phase)
    else:
        auth=git_file(".release/cannainsider-capsule-authorization.json",args.authorization_ref)
        capsule=sync.capsule_contract.verify_capsule(args.capsule.read_bytes(),auth)
    require(not capsule.get("recipient_corrections") and not capsule.get("date_corrections"),
            "recipient metadata activation remains fenced until protected workflow wiring is verified")
    if recovering:
        require(args.direct_capsule and args.attempt_run and args.attempt_number and args.final_receipt and not args.final_receipt.exists(),"exact original attempt and new receipt output required")
        require(os.environ.get("GITHUB_EVENT_NAME")=="workflow_dispatch","recovery requires protected manual invocation")
        producer_head,recovered=read_authorized_recovery_context(args.attempt_run,args.attempt_number,args.authorization_ref,head)
        recovered_attempt,context,recovered_candidate,recovered_probes,recovered_target_probes=recovered
        optimized_resume=bool(context.get("orphan_proof",{}).get("superseded_version"))
        if optimized_resume:
            require(args.resume or reconcile_active,"optimized durable transaction requires exact resume or read-only reconciliation mode")
            independent_resume=verify_optimized_resume_source(args.attempt_run,args.attempt_number,args.authorization_ref,
                producer_head,head,recovered_attempt,context)
        receipt=context["sync_receipt"]
        require(not args.sync_dir.exists(),"recovery output directory must be new")
    else:receipt=load(args.sync_dir/"sync-receipt.json")
    require(receipt.get("capsule_sha256")==sha(args.capsule.read_bytes()) and
            receipt.get("authorization_ref")==args.authorization_ref and
            receipt.get("prior_manifest_ref")==args.prior_manifest_ref,"sync receipt not bound to exact capsule")
    target=args.expected_gh_pages
    require(bool(receipt.get("direct_capsule"))==args.direct_capsule,"sync receipt route mismatch")
    def release_guard():
        if args.direct_capsule:
            if recovery_head:
                sync.direct_guard(args.authorization_ref,target,recovery_head=recovery_head)
                if web_resume_renewal:
                    sync.direct_guard(web_resume_renewal["authorization_sha"],target,recovery_head=recovery_head)
            else:sync.direct_guard(args.authorization_ref,target)
        else:require(sync.branch("gh-pages")==target and sync.branch(sync.STAGING)==args.expected_staging,"public source moved")
    release_guard()
    require(receipt["source_gh_pages_commit"]==target and receipt["source_main_commit"]==capsule["source_sha"],"public source moved")
    # Normal direct phases reuse only their own fresh fully verified receipt.
    # Recovery and orphan modes retain their independent full chain checks.
    if authorization_reads is not None:
        receipt_evidence,(version,c,u)=sync.fresh_phase_receipt_and_live(receipt["prior_receipt_run"],authorization_reads,authorization_phase)
        prior_receipt=json.loads(receipt_evidence.raw)
    else:
        receipt_evidence=sync.receipt_for(receipt["prior_receipt_run"],evidence=True) if args.direct_capsule and not recovering and not orphan else None
        prior_receipt=json.loads(receipt_evidence.raw) if receipt_evidence is not None else sync.receipt_for(receipt["prior_receipt_run"])
        if recovering:
            c,u=context["canonical"],context["unified"]
        else:
            version,c,u=sync.live_registry()
    require(receipt["live_version"]==(recovered_attempt["prior_version"] if recovering else version) and receipt["live_documents"]==len(c["documents"]),
            "live registry changed since staging")
    config=args.config.resolve()
    cfg=load(config);check_config(cfg,keep_assets=True)
    if orphan and os.environ.get("CANNAINSIDER_PUBLIC_PREFLIGHT")=="true":
        snapshot_record=sync.verify_public_preflight_identity(json.loads((Path(os.environ["RUNNER_TEMP"])/"public-preflight.json").read_bytes()))
        def check_d1(sql):
            return cf_d1_query(os.environ.get("CLOUDFLARE_ACCOUNT_ID"),os.environ.get("CLOUDFLARE_D1_API_TOKEN"),cfg["d1_databases"][0]["database_id"],sql)
        snap,d1_c,_=orphan_snapshot_for_manifest(check_d1,prior_receipt)
        require(snap==snapshot_record["snapshot_sha256"]==independent_proof["snapshot_sha256"] and d1_c==c==snapshot_record["canonical"]
                and u==snapshot_record["unified"] and snapshot_record["revision"]==prior_receipt["target_sha"]
                and snapshot_record["version"]==independent_proof["prior_worker_version"],"durable full public snapshot differs from authenticated D1")
    if optimized_resume and not reconcile_active:
        def check_resume_d1(sql):
            return cf_d1_query(os.environ.get("CLOUDFLARE_ACCOUNT_ID"),os.environ.get("CLOUDFLARE_D1_API_TOKEN"),cfg["d1_databases"][0]["database_id"],sql)
        snap,d1_c,_=orphan_snapshot_for_manifest(check_resume_d1,prior_receipt)
        require(snap==independent_resume["snapshot_sha256"] and d1_c==c and independent_resume["prior_release_sha"]==prior_receipt["target_sha"],
                "optimized resume durable prior D1 snapshot differs")
        verify_orphan_public_anchor(recovered_attempt["prior_version"],independent_resume)
    env=dict(os.environ,WRANGLER_SEND_METRICS="false")
    env.pop("CLOUDFLARE_D1_API_TOKEN",None)
    # Read/deploy commands address the existing Worker by name. Do not feed
    # Wrangler an assets config without a directory, which is not an upload config.
    def wr(*cmd):
        return json.loads(cli(["node",args.wrangler.resolve(),*cmd,"--name",WORKER],
                              cwd=args.checkout.resolve(),env=env))
    active=parse_active(wr("deployments","status","--json"))
    reconcile_web=bool(reconcile_active and recovering and args.direct_capsule and (restoring or retained_editorial_scope(capsule)))
    require(not reconcile_active or (recovering and (optimized_resume or reconcile_web)
            and active==recovered_attempt["new_version"]),"reconcile requires exact already-active reviewed version")
    if recovering:
        version=active
        require(version in (recovered_attempt["prior_version"],recovered_attempt["new_version"]),
                "foreign active version; stop recovery")
    else:
        require(active==version,"provider and live version differ")
    no_op=receipt["status"]=="no_append_delta"
    if args.direct_capsule:
        prior_receipt=sync.resolve_direct_anchor(prior_receipt,recovered_attempt["prior_version"] if recovering else version,c,u)
    code_commit=prior_receipt.get("code_commit",BOOT_CODE)
    require(code_commit in (BOOT_CODE,sync.SLALOM_CODE),"unknown runtime source in trusted prior anchor")
    if no_op:
        # Receipt-only editorial reconciliation starts after the same candidate
        # is active. The authenticated predecessor still owns document authority.
        anchor=recovered_attempt["prior_version"] if reconcile_web else version
        require(prior_receipt["target_sha"]==target and prior_receipt.get("runtime_version")==anchor,
                "no-op requires exact successful live receipt")
    else:
        old=recovered_attempt["prior_version"] if recovering else active
        anchor=sync.capsule_contract.cold_start_anchor(capsule,old,old if recovering else version,prior_receipt)
    meta=wr("versions","view",anchor,"--json")
    require(meta.get("id")==anchor,"active metadata identity mismatch")
    prior_bytes=sync.prior_manifest_bytes(receipt["prior_receipt_run"],prior_receipt,args.prior_manifest_ref) if args.direct_capsule else git_file(MANIFEST,args.prior_manifest_ref)
    if args.direct_capsule:require(sha(prior_bytes)==receipt.get("prior_manifest_sha256"),"prior manifest receipt identity mismatch")
    require(meta.get("annotations",{}).get("workers/tag")==
            (BOOT_TAG if anchor==BOOT_VERSION else sync.SLALOM_TAG if anchor==sync.SLALOM_VERSION else version_tag(prior_bytes)),
            "active version tag/provenance mismatch")
    if anchor==sync.SLALOM_VERSION:require(code_commit==sync.SLALOM_CODE,"Slalom code anchor missing")
    if anchor==BOOT_VERSION:
        require(args.prior_manifest_ref==BOOT_CODE,"bootstrap manifest anchor mismatch")
    resources=meta.get("resources",{})
    require(resources.get("script_runtime") is not None,"missing provider runtime metadata")
    sync.capsule_contract.verify_bindings(load(args.expected_bindings),resources.get("bindings"))
    tree=sync.api("git/trees/"+target+"?recursive=1")
    require(not tree["truncated"],"public tree truncated")
    tree={e["path"]:e for e in tree["tree"] if e["type"]=="blob"}
    read=(lambda rel:sync.git_blob(rel,tree)) if args.direct_capsule else (lambda rel:sync.public_blob(rel,target,tree))
    source=read(".source-commit").decode().strip()
    web_only=bool(restoring or (args.direct_capsule and not capsule["documents"] and capsule.get("web_assets")))
    require_retained_editorial_scope(capsule)
    retained_web=web_only and not restoring and retained_editorial_scope(capsule)
    previous_editorial=prior_receipt.get("editorial_overlay")
    require(not (previous_editorial and web_only and not retained_web and not restoring),"legacy full-tree web release cannot replace retained editorial assets")
    require(not (retained_web and (orphan or optimized or optimized_resume)),
            "orphan modes require an exact document append, not an editorial release")
    require(not reconcile_web or retained_web or restoring,"receipt-only editorial reconciliation scope differs")
    require(sync.COMMIT.fullmatch(source) and read("web/.source-commit").decode().strip()==source,
            "source aliases differ")
    if args.direct_capsule:
        sync.authorized_release_source(capsule,prior_receipt["target_sha"],target,source)
    else:
        require(source==capsule["source_sha"],"document source differs from authorization")
    b=read("data/documents-2026.json")
    require(b==read("web/data/documents-2026.json"),"registry aliases differ")
    if args.direct_capsule:
        cap,rr,checked,status,expected,base,entries,_=sync.direct_inputs(args.authorization_ref,args.capsule.read_bytes(),receipt["prior_receipt_run"],recovery_snapshot=(anchor,c,u) if recovering else None,recovery_head=recovery_head,validated_snapshot=None if recovering else (version,c,u),receipt_evidence=receipt_evidence,immutable_reads=authorization_reads,phase=authorization_phase)
        require(cap==capsule and checked==prior_receipt and status in ("prepared","web_only") and expected==json.loads(b),
                "direct revision differs from authorized plan")
        if status=="prepared":
            sync.verify_direct_revision(args.authorization_ref,target,prior_receipt["target_sha"],base,entries,recovery_head=recovery_head)
        else:
            require(target==prior_receipt["target_sha"] and not entries,"web-only changed document revision")
    target_registry=json.loads(b)
    prior_registry=sync.json_raw("data/documents-2026.json",prior_receipt["target_sha"])
    if restoring:
        require(prior_registry==target_registry and target==prior_receipt["target_sha"],"restoration changed document registry")
        mode="nothing_new"
    else:mode=sync.capsule_contract.verify_append(capsule,prior_registry,target_registry)
    if mode=="nothing_new" and not web_only:
        require(receipt["status"]=="no_append_delta" and
                not any(receipt[k] for k in ("added","pending_activation","deferred","r2_readback")),
                "inconsistent no-op receipt")
        live=sync.by_id(c)
        for doc in capsule["documents"]:
            require(doc["id"] in live and sync.capsule_contract.public_identity(live[doc["id"]])==doc,
                    "no-op document not live")
        print(json.dumps({"status":"nothing_new","prior_version":anchor}))
        return
    if args.provider_preflight or args.prepare_version or args.activate_prepared or recovering:
        # Compare actual version routing and resource IDs too, not only
        # names/types returned by legacy Wrangler metadata.
        account=os.environ.get("CLOUDFLARE_ACCOUNT_ID")
        token=os.environ.get("CLOUDFLARE_API_TOKEN")
        worker_id=os.environ.get("CANNAINSIDER_WORKER_ID")
        zone_id=os.environ.get("CANNAINSIDER_ZONE_ID")
        def recovery_identity():
            current=parse_active(wr("deployments","status","--json"))
            require(current==version,"provider changed during recovery")
            # Provider identity is checked before D1 recovery.

            return (current,)
        captured_version,live_cfg,live_bindings=capture_live_configuration(
            account,token,worker_id,zone_id,
            live=recovery_identity if recovering else sync.live_registry, validated_snapshot=None if recovering else (version,c,u))
        require(captured_version==(version if recovering else anchor) and live_cfg==cfg,
                "approved production config differs from actual live version")
        sync.capsule_contract.verify_bindings(load(args.expected_bindings),live_bindings)
    if args.provider_preflight:
        expected_status="no_append_delta" if web_only else "prepared"
        require(receipt["status"]==expected_status and not receipt["r2_readback"] and not receipt["deferred"],
                "provider preflight requires exact non-writing sync receipt")
        require(set(receipt["added"]+receipt["pending_activation"])=={d["id"] for d in capsule["documents"]},
                "prepared delta differs from capsule")
        account=os.environ.get("CLOUDFLARE_ACCOUNT_ID");token=os.environ.get("CLOUDFLARE_API_TOKEN")
        rows=cf_version_api(account,token,"GET","?per_page=1").get("items",[])
        require(len(rows)==1 and rows[0].get("id")==anchor,"active version is not latest upload; reconcile first")
        release_guard()
        require(parse_active(wr("deployments","status","--json"))==anchor and sync.live_registry()[0]==anchor
                and sync.branch("main")==head,"production changed before staging")
        if restoring:
            token_d1=os.environ.get("CLOUDFLARE_D1_API_TOKEN")
            require(token_d1,"dedicated D1 token required for restoration")
            verified_web_activation_pointer(cf_d1_query(account,token_d1,cfg["d1_databases"][0]["database_id"],WEB_ACTIVATION_POINTER_SQL),
                                            target,receipt["restoration_runtime_snapshot_sha256"])
            restoration_contract.exact_public_readback(restoration_http_read,anchor,
                receipt["restoration_registry_hashes"]["/data/documents-2026.json"],
                receipt["restoration_registry_hashes"]["/api/registry"],target,
                receipt["restoration_runtime_snapshot_sha256"],restored=False)
        print(json.dumps({"status":"provider_preflight_verified","prior_version":anchor,"target_sha":target}))
        return
    candidate=recovered_candidate if recovering else (args.sync_dir/"legacy-public-mirror.json").read_bytes()
    require(sha(candidate)==receipt["manifest_sha256"],"candidate manifest differs from exact staged receipt")
    if args.candidate_manifest_ref:
        require(sync.COMMIT.fullmatch(args.candidate_manifest_ref) and
                candidate==git_file(MANIFEST,args.candidate_manifest_ref),"candidate manifest differs from pinned public revision")
    delta=select_append(json.loads(prior_bytes),json.loads(candidate),receipt,target_registry,c,u,web_only=web_only,restoring=restoring)
    if restoring and (not recovering or args.resume or reconcile_active):restoration_contract.verify_staged_objects(sync)
    require({m["canonical"]["id"] for m in delta}=={d["id"] for d in capsule["documents"]},
            "staged append differs from authorized capsule")
    release_guard()
    expected_active=version if recovering else anchor
    require(parse_active(wr("deployments","status","--json"))==expected_active
            and (recovery_identity()[0] if recovering else verify_orphan_public_anchor(expected_active,independent_proof)
                 if orphan else sync.live_registry()[0])==expected_active,
            "production changed during preflight")
    if args.prepare_version or args.activate_prepared or recovering:
        require(not(args.prepare_version and args.activate_prepared),"choose only one activation phase")
        require(os.environ.get("GITHUB_ACTIONS")=="true" and os.environ.get("GITHUB_REF")=="refs/heads/main"
                and os.environ.get("GITHUB_REPOSITORY")==REPO and
                os.environ.get("GITHUB_EVENT_NAME") in ("push","workflow_dispatch")
                and os.environ.get("GITHUB_SHA")==head and
                (recovering or args.authorization_ref==head or
                 (os.environ.get("GITHUB_EVENT_NAME")=="workflow_dispatch" and
                  sync.api("compare/"+args.authorization_ref+"..."+head).get("status") in ("identical","ahead"))),
                "trusted exact main publisher required")
        account=os.environ.get("CLOUDFLARE_ACCOUNT_ID")
        token=os.environ.get("CLOUDFLARE_API_TOKEN")
        require(re.fullmatch(r"[a-f0-9]{32}",account or "") and token,"missing production environment authorization")
        def editorial_prior_digest():
            return predecessor_editorial_digest(prior_receipt,receipt["prior_receipt_run"],head,
                lambda producer:build_original_worker(args.checkout.resolve(),args.wrangler.resolve(),
                    cfg,prior_bytes,code_commit,producer))
        def editorial_details(version):
            worker_id=os.environ.get("CANNAINSIDER_WORKER_ID")
            require(re.fullmatch(r"[a-f0-9]{32}",worker_id or ""),"missing editorial provider Worker identity")
            return cf_read(account,token,"/accounts/"+account+"/workers/workers/"+worker_id+"/versions/"+version+"?include=modules")
        def active_version():return parse_active(wr("deployments","status","--json"))
        def latest_version():
            rows=cf_version_api(account,token,"GET","?per_page=1").get("items",[])
            require(len(rows)==1 and UUID.fullmatch(rows[0].get("id","")),"latest version identity unavailable")
            return rows[0]["id"]
        def guard():
            release_guard()
            require(sync.branch("main")==head and (verify_orphan_public_anchor(anchor,independent_proof)
                 if orphan else sync.live_registry()[0])==anchor,"source or live production changed")
            if retained_web and editorial_payload.SITE_SEARCH_PATH in capsule["web_assets"]["paths"] and editorial_payload.SITE_SEARCH_PATH not in ((previous_editorial or {}).get("files") or {}):
                for host in sync.HOSTS:
                    release=json.loads(read_public(host,"/api/release",anchor)[0])
                    require(release=={"version":anchor,"runtime_revision":prior_receipt["target_sha"],"runtime_snapshot_sha256":prior_receipt["runtime_snapshot_sha256"],"scope":"d1-authoritative"},"final search exact prior pointer changed before provider write")
        if args.activate_prepared or recovering:
            if recovering:attempt=recovered_attempt
            else:
                require(args.attempt_output and args.attempt_output.is_file() and args.attempt_run and args.attempt_number
                        and args.final_receipt and not args.final_receipt.exists(),"exact durable attempt and output required")
                attempt=sync.capsule_contract.validate_attempt(load(args.attempt_output))
                require(str(args.attempt_run)==os.environ.get("GITHUB_RUN_ID") and str(args.attempt_number)==os.environ.get("GITHUB_RUN_ATTEMPT"),"activation context must belong to current run attempt")
                persisted,context,persisted_candidate,recovered_probes,recovered_target_probes=read_recovery_context(args.attempt_run,args.attempt_number,head,require_terminal=False)
                require(persisted==attempt and persisted_candidate==candidate and context["sync_receipt"]==receipt
                        and context["canonical"]==c and context["unified"]==u,"persisted context does not match live pre-switch state")
            new=attempt["new_version"]
            if optimized_resume:
                proof=context["orphan_proof"]
            if orphan:
                proof=context.get("orphan_proof",{})
                require(proof.get("run")==args.orphan_run and proof.get("attempt")==args.orphan_attempt
                        and proof.get("proof_run")==args.orphan_proof_run and sync.COMMIT.fullmatch(proof.get("head",""))
                        and sync.SHA.fullmatch(proof.get("module_sha256","")),"orphan durable proof mismatch")
                if optimized:
                    intent_raw,intent=read_optimized_intent(args.attempt_run,args.attempt_number,head)
                    require(proof.get("intent_sha256")==sha(intent_raw) and proof.get("superseded_version")==independent_proof["new_version"]==intent["superseded_version"]
                        and proof.get("superseded_module_sha256")==independent_proof["module_sha256"]==intent["superseded_module_sha256"]
                        and proof["module_sha256"]==intent["module_sha256"] and new!=proof["superseded_version"],"optimized durable proof mismatch")
                else:
                    require(independent_proof["new_version"]==new and independent_proof["module_sha256"]==proof.get("module_sha256"),"orphan durable proof mismatch")
            expected=sync.capsule_contract.make_attempt(capsule,target,args.authorization_ref,
                       args.capsule.read_bytes(),candidate,config.read_bytes(),new)
            require(attempt==expected and (recovering and not args.resume or latest_version()==new) and active_version()==expected_active,
                    "prepared version does not match exact expected transaction")
            next_editorial=context.get("editorial_overlay")
            require(bool(next_editorial)==bool(retained_web or previous_editorial),"durable editorial continuation proof missing or unexpected")
            if next_editorial:
                if retained_web:
                    web=capsule["web_assets"]
                    require(next_editorial["design_source_sha"]==next_editorial["payload_source_sha"]==web["source_sha"]
                            and next_editorial["audit_run"]==web["audit_run"] and next_editorial["artifact_sha256"]==web["artifact_sha256"],
                            "durable retained editorial source differs from exact capsule")
                else:require(next_editorial==previous_editorial,"document append/recovery changed retained editorial proof")
                verify_provider_worker_module(editorial_details(anchor),anchor,editorial_prior_digest())
                verify_provider_worker_module(editorial_details(new),new,context["runtime_module_sha256"])
                if "orphan_proof" in context:
                    require(context["runtime_module_sha256"]==context["orphan_proof"]["module_sha256"],"orphan context Worker module differs")
                require(recovered_target_probes==editorial_target_probes(next_editorial),"durable retained editorial target probes differ")
            uploaded=wr("versions","view",new,"--json")
            require(uploaded.get("id")==new and
                    uploaded.get("annotations",{}).get("workers/tag")==version_tag(candidate),
                    "uploaded version identity mismatch")
            verify_uploaded_resources(resources,uploaded.get("resources",{}),cfg,
                                      web_assets=bool(capsule.get("web_assets")))
            # Validate the new version asset routing without activating it.
            api_prefix="/accounts/"+account+"/workers/workers/"+worker_id
            new_details=cf_read(account,token,api_prefix+"/versions/"+new)
            worker_details=cf_read(account,token,api_prefix)
            routes=cf_read(account,token,"/zones/"+zone_id+"/workers/routes")
            new_cfg,new_bindings=sanitize_live_config(worker_details,new_details,routes,new)
            require(new_cfg==cfg,"candidate asset routing or resource IDs changed")
            if orphan or optimized_resume:
                detailed=cf_read(account,token,api_prefix+"/versions/"+new+"?include=modules")
                verify_provider_worker_module(detailed,new,proof["module_sha256"])
                if optimized or optimized_resume:
                    old_details=cf_read(account,token,api_prefix+"/versions/"+proof["superseded_version"]+"?include=modules")
                    verify_provider_worker_module(old_details,proof["superseded_version"],proof["superseded_module_sha256"])
                    require(detailed.get("number")==old_details.get("number")+1,"optimized version not sole successor")

            sync.capsule_contract.verify_bindings(load(args.expected_bindings),new_bindings)
            if args.resume:
                original=sync.api("actions/runs/"+str(args.attempt_run))
                require(original.get("status")=="completed" and original.get("conclusion") in ("failure","cancelled","timed_out")
                        and original.get("run_attempt")==args.attempt_number,"resume requires exact failed terminal attempt")
                require(web_only or (not capsule.get("web_assets") and mode=="append"),"resume requires web only or exact document append")
                require(active_version()==anchor and latest_version()==new,"resume requires original inactive candidate and active rollback anchor")
                if not web_only:verify_resume_r2(delta,tree)
            # Keep the existing final independent gate inside the transaction
            # so CZ/EN chronology failure also triggers verified rollback.
            with tempfile.TemporaryDirectory(prefix="canna-final-readback-") as tmp:
                tmp=Path(tmp);oldfile=tmp/"previous.json";newfile=tmp/"target.json"
                oldfile.write_text(json.dumps(prior_registry));newfile.write_text(json.dumps(target_registry))
                probes=recovered_probes
                target_probes=recovered_target_probes
                if not recovering:require(all(sha(read_public(h,p,anchor)[0])==value for (h,p),value in probes.items()),"static assets changed before switch")
                web_scoped_read=None
                def check_assets(version,new_side=False):
                    read=web_scoped_read or read_public
                    if new_side and next_editorial:
                        editorial_readback(target_probes,version,next_editorial,read=web_scoped_read,scroll_peer=anchor if web_scoped_read else None)
                    elif new_side and capsule.get("web_assets"):
                        verify_web_readback(target_probes,version,web=capsule["web_assets"],read=web_scoped_read)
                    else:
                        require(all(sha(read(host,p,version)[0])==value
                                    for (host,p),value in probes.items()),"static asset readback mismatch")
                        if scroll_enabled(next_editorial) or scroll_enabled(previous_editorial):
                            require(previous_editorial is not None,"R8.1 rollback missing prior editorial descriptor")
                            verify_scroll_rollback(version,previous_editorial,read=read,peer=new if web_scoped_read else None)
                    if web_only and scroll_enabled(next_editorial)!=scroll_enabled(previous_editorial):
                        verify_scroll_pdf(version,c,read=read)
                def source_guard():
                    release_guard()
                    require(sync.branch("main")==head,"release source changed during activation")
                def deploy(v):
                    if v==new:source_guard()
                    require(v in (anchor,new) and active_version()==(anchor if v==new else new),"unexpected active version before switch")
                    cli(["node",args.wrangler.resolve(),"versions","deploy",v+"@100","--yes","--name",WORKER],
                        cwd=args.checkout.resolve(),env=env)
                def exact_restoration_proof(v,restored):
                    def read(h,p,method,ver):
                        return restoration_http_read(h,p,method,ver,get=web_scoped_read,peer=(anchor if ver==new else new) if web_scoped_read else None)
                    return restoration_contract.exact_public_readback(read,v,
                        receipt["restoration_registry_hashes"]["/data/documents-2026.json"],
                        receipt["restoration_registry_hashes"]["/api/registry"],target,
                        receipt["restoration_runtime_snapshot_sha256"],restored=restored)
                def readback(v):
                    # The mandatory independent final verifier below downloads
                    # every new PDF on both hosts and aliases and checks hash,
                    # size and MIME. Keep every historical row and runtime
                    # check here, without downloading the identical bytes twice.
                    verify_live(c,u,delta,v,target,verify_pdf_bytes=False,read=web_scoped_read,scroll_guard=scroll_enabled(next_editorial) or scroll_enabled(previous_editorial));check_assets(v,True)
                    if "slalom" in context:
                        verify_slalom_history(context["slalom"],capture_live_slalom(v,read=web_scoped_read),delta)
                    output=tmp/("final-"+uuid.uuid4().hex+".json")
                    final_production_verifier_cli(["node",args.checkout.resolve()/"scripts/verify-cannainsider-production.mjs",
                         oldfile,newfile,prior_receipt["target_sha"],target,output,
                         *(["--web-only"] if web_only else []),
                         *(["--chronology-context"] if context_chronology_expected(args.checkout.resolve(),next_editorial) else [])],cwd=args.checkout.resolve())
                    result=load(output)
                    require(result.get("status")=="live_readback_verified" and result.get("runtime_version")==v
                            and result.get("target_sha")==target and result.get("changed_documents")==len(delta)
                            and result.get("downloaded_pdfs")==len(delta)
                            and result.get("hosts")==[{"host":h,"registry_count":len(c["documents"])+len(delta),
                                                      "verified_documents":len(delta)} for h in sync.HOSTS],
                            "final production receipt mismatch")
                    if restoring:
                        result={**result,"archive_restoration_v1":restoration_contract.VALUE,
                                "restoration_verified":exact_restoration_proof(v,True),
                                "restoration_readback":receipt["restoration_readback"],
                                "restored_pdf_count":2,"restored_alias_count":16,
                                "restoration_r2_writes":sum(p["action"]=="uploaded" for p in receipt["restoration_readback"]),
                                "runtime_revision":target,"runtime_snapshot_sha256":receipt["restoration_runtime_snapshot_sha256"],
                                "restoration_registry_hashes":receipt["restoration_registry_hashes"]}
                    return {**result,"manifest_sha256":sha(candidate),"authorization_sha":args.authorization_ref,
                            "capsule_sha256":sha(args.capsule.read_bytes()),"source_sha":capsule["source_sha"],"code_commit":code_commit}
                def rollback_readback(v):
                    verify_live(c,u,[],v,target if web_scoped_read else None,read=web_scoped_read,scroll_guard=scroll_enabled(next_editorial) or scroll_enabled(previous_editorial));check_assets(v)
                    if "slalom" in context:
                        verify_slalom_history(context["slalom"],capture_live_slalom(v,read=web_scoped_read),[])
                    if restoring:exact_restoration_proof(v,False)
                    return True
                if reconcile_active and not reconcile_web:
                    require(not web_only and mode=="append" and not capsule.get("web_assets"),"reconcile supports exact document append only")
                    source_guard()
                    require(active_version()==latest_version()==new,"already-active reconciliation version changed")
                    verify_resume_r2(delta,tree)
                    d1_token=os.environ.get("CLOUDFLARE_D1_API_TOKEN")
                    require(d1_token,"dedicated D1 token required")
                    dbid=cfg["d1_databases"][0]["database_id"]
                    def query(sql):return cf_d1_query(account,d1_token,dbid,sql)
                    context_file=tmp/"verified-context.json"
                    context_file.write_text(json.dumps(context,ensure_ascii=False),encoding="utf-8")
                    plan=json.loads(cli([sys.executable,args.checkout.resolve()/"cannainsider3/d1-runtime-state.py",
                         "--repo",args.checkout.resolve(),"--revision",target,"--authorization",args.authorization_ref,
                         "--manifest-sha256",sha(candidate),"--output",tmp/"read-only-plan.sql","--stage-only",
                         "--activation-context",context_file],cwd=args.checkout.resolve(),env=env))
                    result=reconcile_active_snapshot(query,active_version,latest_version,source_guard,
                        lambda host:json.loads(read_public(host,"/api/release",new)[0]),readback,target,new,
                        args.authorization_ref,sha(candidate),plan)
                    result={**result,"recovery_head":head,"recovered_run":args.attempt_run,"recovered_attempt":args.attempt_number,"recovered_head":producer_head,"orphan_proof":proof,"orphan_adoption_attempt":args.attempt_number}
                    if next_editorial:
                        editorial_readback(recovered_target_probes,new,next_editorial)
                        result={**result,"editorial_overlay":next_editorial,"runtime_module_sha256":context["runtime_module_sha256"]}
                    args.sync_dir.mkdir()
                    (args.sync_dir/"legacy-public-mirror.json").write_bytes(candidate)
                    with args.final_receipt.open("x",encoding="utf-8") as stream:json.dump(result,stream,indent=2)
                    print(json.dumps({"status":"published","target_sha":target,"runtime_version":new}))
                    return
                # Preserve document authority during web-only activation.
                if web_only and (not recovering or args.resume):
                    if restoring:
                        require(target==prior_receipt["target_sha"] and not delta,"restoration changed prior release")
                        restoration_contract.verify_transition(json.loads(prior_bytes),json.loads(candidate))
                        restoration_contract.validate_staged_receipt(receipt)
                    else:require_exact_web_only_baseline(capsule,delta,receipt,target,prior_receipt["target_sha"],candidate,prior_bytes)

                    web_d1_token=os.environ.get("CLOUDFLARE_D1_API_TOKEN")
                    require(web_d1_token,"dedicated D1 token required")

                    web_dbid=cfg["d1_databases"][0]["database_id"]

                    def current_web_pointer():
                        return cf_d1_query(account,web_d1_token,web_dbid,WEB_ACTIVATION_POINTER_SQL)
                    web_pointer=verified_web_activation_pointer(current_web_pointer(),target,
                                                               receipt["restoration_runtime_snapshot_sha256"] if restoring else prior_receipt.get("runtime_snapshot_sha256"))
                    def verify_web_activation_pointer():
                        rows=cf_d1_query(
                            account,web_d1_token,web_dbid,
                            "SELECT revision FROM runtime_pointer WHERE singleton=1"
                        )
                        require(rows==[{"revision":target}],
                                "web activation D1 pointer mismatch")

                    def verify_web_activation_snapshot():
                        verify_web_activation_pointer()
                        require(verified_web_activation_pointer(current_web_pointer(),target,web_pointer)==web_pointer,
                                "web-only D1 identity changed")

                    def web_scoped_read(host,path,version):
                        return read_web_activation_pair(host,path,version,anchor,new,target,web_pointer)

                    web_original_deploy=deploy
                    web_original_readback=readback
                    web_original_rollback=rollback_readback

                    def deploy(v):
                        verify_web_activation_snapshot()
                        require(latest_version()==new,"web-only prepared candidate is not the exact latest version")
                        return web_original_deploy(v)

                    def web_guard_readback(v):
                        source_guard()
                        verify_web_activation_snapshot()
                        require(active_version()==v and latest_version()==new,
                                "web-only provider changed during propagation readback")

                    def web_wait(v, verifier):
                        web_guard_readback(v)
                        result=recipient_wait_for_propagation(lambda:verifier(v),lambda:web_guard_readback(v))
                        web_guard_readback(v)
                        return result

                    def readback(v):
                        return web_wait(v,web_original_readback)

                    def rollback_readback(v):
                        return web_wait(v,web_original_rollback)

                    if not recovering:
                        # Establish this exact prior D1 revision, snapshot and
                        # both-host baseline before the initial Worker switch.
                        rollback_readback(anchor)

                if reconcile_web:
                    web_resume_record(capsule,expected,receipt,mode,delta,target_probes)
                    require(next_editorial and target==prior_receipt["target_sha"] and (restoring or candidate==prior_bytes),
                            "web reconciliation changed authenticated document manifest")
                    if restoring:
                        restoration_contract.verify_transition(json.loads(prior_bytes),json.loads(candidate))
                    d1_token=os.environ.get("CLOUDFLARE_D1_API_TOKEN")
                    require(d1_token,"dedicated D1 token required for web receipt reconciliation")
                    dbid=cfg["d1_databases"][0]["database_id"]
                    def query_web_receipt(sql):
                        require(sql.startswith("SELECT ") and ";" not in sql,"web receipt reconciliation is read only")
                        return cf_d1_query(account,d1_token,dbid,sql)
                    if restoring:
                        result=reconcile_archive_restoration_active(query_web_receipt,active_version,latest_version,source_guard,
                            readback,target,new,receipt["restoration_runtime_snapshot_sha256"])
                    else:
                        result=reconcile_active_web_snapshot(query_web_receipt,active_version,latest_version,source_guard,
                            lambda host:json.loads(read_public(host,"/api/release",new)[0]),readback,target,new,prior_receipt)
                    result={**result,"recovery_head":head,"recovered_run":args.attempt_run,
                        "recovered_attempt":args.attempt_number,"recovered_head":producer_head}
                    args.sync_dir.mkdir()
                    (args.sync_dir/"legacy-public-mirror.json").write_bytes(candidate)
                elif args.resume and web_only:
                    record=web_resume_record(capsule,expected,receipt,mode,delta,target_probes)
                    record["runtime_revision"]=target
                    record["runtime_snapshot_sha256"]=web_pointer
                    if web_resume_renewal:record["web_resume_renewal"]=web_resume_renewal
                    def web_guard():
                        source_guard()
                        require(active_version()==anchor and latest_version()==new,"web resume version drift")
                    web_guard()
                    rollback_readback(anchor)
                    if args.resume_check:
                        with args.resume_anchor.open("x",encoding="utf-8") as stream:json.dump(record,stream,sort_keys=True)
                        print(json.dumps({"status":"resume_preflight_verified","prior_version":anchor,"new_version":new}))
                        return
                    key="cannainsider-resume-anchor-"+os.environ["GITHUB_RUN_ID"]+"-"+os.environ["GITHUB_RUN_ATTEMPT"]
                    saved=sync.trusted_artifact(int(os.environ["GITHUB_RUN_ID"]),key,"resume-anchor.json")
                    require(json.loads(saved)==record==load(args.resume_anchor),"durable web resume anchor differs")
                    def web_deploy(v):
                        if v==new:web_guard()
                        deploy(v)
                    web_guard()
                    result=activate_durable_attempt(expected,args.attempt_run,args.attempt_number,
                        producer_head,active_version,web_deploy,readback,rollback_readback,source_guard)
                    require(active_version()==new,"web activation not retained")
                    result={**result,"recovery_head":head,"recovered_run":args.attempt_run,"recovered_attempt":args.attempt_number,"recovered_head":producer_head}
                    if web_resume_renewal:result["web_resume_renewal"]=web_resume_renewal
                    args.sync_dir.mkdir()
                    (args.sync_dir/"legacy-public-mirror.json").write_bytes(candidate)
                elif args.resume or (args.activate_prepared and not recovering and not web_only):
                    # Reconfirm the entire old public baseline and retained assets
                    # before any D1 mutation. A foreign or mixed state fails closed.
                    source_guard()
                    require(active_version()==anchor and latest_version()==new,"production changed before resume")
                    if optimized_resume:
                        # #303 already verified the full prior public registry and
                        # both public Slalom surfaces before staging. Retain its
                        # exact context; fresh prior immutable D1 identity and
                        # static asset checks are sufficient BEFORE switch.
                        verify_orphan_public_anchor(anchor,independent_resume)
                        check_assets(anchor)
                        current_slalom=context["slalom"]
                    else:
                        rollback_readback(anchor)
                        current_slalom=capture_live_slalom(anchor)
                    require("slalom" not in context or context["slalom"]==current_slalom,"prior Slalom snapshot changed")
                    context={**context,"slalom":current_slalom}
                    d1cfg=args.checkout.resolve()/"cannainsider3/wrangler.d1.json"
                    require(load(d1cfg).get("d1_databases")==[{"binding":"DB","database_id":cfg["d1_databases"][0]["database_id"]}],
                            "D1 command config differs from verified production binding")
                    d1_token=os.environ.get("CLOUDFLARE_D1_API_TOKEN")
                    require(d1_token,"dedicated D1 token required; do not broaden Worker/R2 token")
                    dbid=cfg["d1_databases"][0]["database_id"]
                    def d1(*cmd):
                        return cli(["node",args.wrangler.resolve(),"d1","execute","DB","--remote","--config",d1cfg,*cmd],
                                   cwd=args.checkout.resolve(),env={**env,"CLOUDFLARE_API_TOKEN":d1_token})
                    def query(sql):
                        return cf_d1_query(account,d1_token,dbid,sql)
                    def pointer():
                        rows=query("SELECT revision FROM runtime_pointer WHERE singleton=1")
                        require(len(rows)<=1,"invalid D1 pointer")
                        return rows[0]["revision"] if rows else None
                    prior=resume_prior_pointer(query,prior_receipt["target_sha"],
                        [json.loads(read_public(h,"/api/release",anchor)[0]).get("runtime_revision") for h in sync.HOSTS])
                    original_name="cannainsider-d1-rollback-anchor-"+str(args.attempt_run)+"-"+str(args.attempt_number)
                    artifacts=sync.api("actions/runs/"+str(args.attempt_run)+"/artifacts?per_page=100")
                    require(artifacts.get("total_count",101)<=100,"original anchor enumeration incomplete")
                    found=[x for x in artifacts["artifacts"] if x.get("name")==original_name]
                    require((args.resume and not optimized_resume) or len(found)==1,"missing durable D1 rollback anchor")
                    if found:
                        raw_prior=sync.trusted_artifact(args.attempt_run,original_name,"prior-d1-revision").decode()
                        require(raw_prior==(prior or ""),"original D1 rollback anchor differs from live")
                    context_file=tmp/"verified-context.json"
                    context_file.write_text(json.dumps(context,ensure_ascii=False),encoding="utf-8")
                    sql=tmp/"resume.sql"
                    plan=json.loads(cli([sys.executable,args.checkout.resolve()/"cannainsider3/d1-runtime-state.py",
                         "--repo",args.checkout.resolve(),"--revision",target,"--authorization",args.authorization_ref,
                         "--manifest-sha256",sha(candidate),"--output",sql,"--stage-only",
                         "--activation-context",context_file,*(["--replace-unpublished"] if args.resume and not optimized_resume else [])],cwd=args.checkout.resolve(),env=env))
                    anchor_record={"attempt":expected,"prior_d1":prior,"slalom_sha256":sync.snapshot_digest(current_slalom),
                                   "snapshot_sha256":plan["snapshot_sha256"]}
                    def verify_staged_target():
                        rows=query("SELECT authorization_sha,manifest_sha256,snapshot_sha256,document_count FROM runtime_release WHERE revision='"+target+"'")
                        require(rows==[{"authorization_sha":args.authorization_ref,"manifest_sha256":sha(candidate),
                            "snapshot_sha256":plan["snapshot_sha256"],"document_count":plan["document_count"]}],
                            "D1 staged snapshot differs from original transaction")
                    if optimized_resume:
                        require(pointer()==prior,"optimized resume D1 pointer already moved")
                        verify_staged_target()
                    if args.resume:
                        require(args.resume_anchor,"resume D1 anchor output required")
                        if args.resume_check:
                            with args.resume_anchor.open("x",encoding="utf-8") as stream:json.dump(anchor_record,stream,sort_keys=True)
                            print(json.dumps({"status":"resume_preflight_verified","prior_version":anchor,"new_version":new}))
                            return
                        run_id=int(os.environ["GITHUB_RUN_ID"]);run_attempt=int(os.environ["GITHUB_RUN_ATTEMPT"])
                        raw=sync.trusted_artifact(run_id,"cannainsider-resume-anchor-"+str(run_id)+"-"+str(run_attempt),"resume-anchor.json")
                        require(json.loads(raw)==anchor_record and load(args.resume_anchor)==anchor_record,"durable resume D1 anchor differs")
                    def resume_guard():
                        source_guard()
                        require(active_version()==anchor and latest_version()==new,"production changed before resume write")
                    resume_guard()
                    if args.resume and not optimized_resume:d1("--yes","--file",sql)
                    verify_staged_target()
                    def restore_pointer():
                        return restore_interrupted_pointer(
                            query,active_version,prior,target,anchor)
                    def resume_deploy(v):
                        if v==new:
                            resume_guard()
                            if optimized_resume:verify_orphan_public_anchor(anchor,independent_resume)
                            require(pointer()==prior,"D1 pointer changed before activation")
                            query(resume_pointer_sql(prior,target))
                            require(pointer()==target,"D1 switch not verified")
                            resume_guard()
                        deploy(v)
                    rollback_verified=False
                    def resume_rollback(v):
                        nonlocal rollback_verified
                        restore_pointer()
                        result=rollback_readback(v)
                        rollback_verified=True
                        return result
                    try:
                        # Reuse the same durable activation and final public readback.
                        result=activate_durable_attempt(expected,args.attempt_run,args.attempt_number,
                            producer_head,active_version,resume_deploy,readback,resume_rollback,source_guard)
                    except Exception:
                        if active_version()==anchor:
                            restore_pointer()
                            # The activation transaction may have just verified
                            # the full rollback. Avoid repeating its expensive
                            # live registry and asset downloads in the same attempt.
                            if not rollback_verified:rollback_readback(anchor)
                        raise
                    require(pointer()==target and active_version()==new,"final resume authority mismatch")
                    if args.resume:
                        result={**result,"recovery_head":head,"recovered_run":args.attempt_run,"recovered_attempt":args.attempt_number,"recovered_head":producer_head}
                        args.sync_dir.mkdir()
                        (args.sync_dir/"legacy-public-mirror.json").write_bytes(candidate)
                elif recovering:
                    recovered={}
                    recovery_restore=None

                    if web_only:
                        require(
                            target==prior_receipt["target_sha"],
                            "web-only recovery changed document revision"
                        )

                        d1_token=os.environ.get(
                            "CLOUDFLARE_D1_API_TOKEN"
                        )
                        require(
                            d1_token,
                            "dedicated D1 token required for web recovery"
                        )

                        dbid=cfg["d1_databases"][0]["database_id"]

                        def verify_web_pointer():
                            source_guard()
                            if restoring:
                                verified_web_activation_pointer(
                                    cf_d1_query(account,d1_token,dbid,WEB_ACTIVATION_POINTER_SQL),
                                    target,receipt["restoration_runtime_snapshot_sha256"])
                            else:
                                rows=cf_d1_query(
                                    account,d1_token,dbid,
                                    "SELECT revision FROM runtime_pointer WHERE singleton=1"
                                )
                                require(rows==[{"revision":target}],"web-only D1 pointer mismatch")

                        verify_web_pointer()
                        if restoring:
                            def web_scoped_read(host,path,version):
                                return read_web_activation_pair(host,path,version,anchor,new,target,receipt["restoration_runtime_snapshot_sha256"])
                            restoration_new,restoration_old=archive_restoration_recovery_callbacks(
                                lambda sql:cf_d1_query(account,d1_token,dbid,sql),active_version,latest_version,source_guard,
                                target,new,receipt["restoration_runtime_snapshot_sha256"],
                                lambda:restoration_contract.verify_staged_objects(sync),readback,rollback_readback)

                        original_deploy=deploy

                        def deploy(v):
                            verify_web_pointer()
                            return original_deploy(v)

                    if not web_only:
                        d1_token=os.environ.get("CLOUDFLARE_D1_API_TOKEN")
                        require(d1_token,"dedicated D1 token required for recovery")
                        dbid=cfg["d1_databases"][0]["database_id"]

                        def recovery_query(sql):
                            return cf_d1_query(account,d1_token,dbid,sql)

                        original_name=(
                            "cannainsider-d1-rollback-anchor-"
                            +str(args.attempt_run)+"-"+str(args.attempt_number)
                        )

                        raw_prior=sync.trusted_artifact(
                            args.attempt_run,original_name,
                            "prior-d1-revision"
                        ).decode()

                        prior=raw_prior or None

                        require(
                            prior in (None,prior_receipt["target_sha"]),
                            "original D1 rollback anchor mismatch"
                        )
                        require(
                            sync.COMMIT.fullmatch(target)
                            and target!=prior,
                            "invalid recovery target"
                        )

                        source_guard()

                        rows=recovery_query(
                            "SELECT revision FROM runtime_pointer WHERE singleton=1"
                        )
                        require(len(rows)<=1,"invalid D1 pointer")
                        current=rows[0]["revision"] if rows else None

                        require(
                            current in (prior,target),
                            "foreign D1 pointer; stop recovery"
                        )

                        def verify_recovery_provenance():
                            staged=recovery_query(
                                "SELECT authorization_sha,manifest_sha256 "
                                "FROM runtime_release WHERE revision='"+target+"'"
                            )
                            require(staged==[{
                                "authorization_sha":args.authorization_ref,
                                "manifest_sha256":sha(candidate)
                            }],"D1 recovery target provenance mismatch")

                        if current==target:
                            verify_recovery_provenance()

                        def recovery_restore():
                            source_guard()
                            rows=recovery_query(
                                "SELECT revision FROM runtime_pointer WHERE singleton=1"
                            )
                            require(len(rows)<=1,"invalid D1 recovery pointer")
                            if rows==[{"revision":target}]:
                                verify_recovery_provenance()
                            return restore_interrupted_pointer(
                                recovery_query,active_version,
                                prior,target,anchor
                            )

                    if not web_only:
                        original_deploy=deploy

                        def deploy(v):
                            source_guard()

                            rows=recovery_query(
                                "SELECT revision FROM runtime_pointer WHERE singleton=1"
                            )

                            require(
                                len(rows)<=1,
                                "invalid D1 pointer before recovery deployment"
                            )

                            current=rows[0]["revision"] if rows else None

                            require(
                                current in (prior,target),
                                "foreign D1 pointer before recovery deployment"
                            )

                            if current==target:
                                verify_recovery_provenance()

                            return original_deploy(v)

                    def checked_readback(v):
                        if restoring:
                            # Only active-new reconciliation needs the new R2
                            # objects. A failed/missing object must not disable
                            # rollback to the authenticated previous bytes.
                            recovered.update(restoration_new(v))
                            return True
                        if web_only:
                            verify_web_pointer()
                        last=None
                        for _ in range(6):
                            try:
                                require(active_version()==v,"active version changed during recovery")
                                recovered.update(readback(v));return True
                            except Exception as e:last=e;time.sleep(5)
                        raise ValueError("recovered release readback not confirmed") from last
                    def checked_rollback(v):
                        if restoring:
                            return restoration_old(v)
                        if web_only:
                            verify_web_pointer()
                        if recovery_restore is not None:
                            recovery_restore()
                        last=None
                        for _ in range(6):
                            try:return rollback_readback(v)
                            except Exception as e:last=e;time.sleep(5)
                        raise ValueError("rollback readback not confirmed") from last
                    status=activate_durable_attempt(expected,args.attempt_run,args.attempt_number,
                        producer_head,active_version,deploy,checked_readback,checked_rollback,source_guard,recovery=True)
                    if status!="published":
                        print(json.dumps({"status":status,"runtime_version":anchor}));return
                    result={**recovered,"recovery_head":head,"recovered_run":args.attempt_run,"recovered_attempt":args.attempt_number,"recovered_head":producer_head}
                    args.sync_dir.mkdir()
                    (args.sync_dir/"legacy-public-mirror.json").write_bytes(candidate)
                else:
                    result=activate_durable_attempt(expected,args.attempt_run,args.attempt_number,
                        os.environ.get("GITHUB_SHA",""),active_version,deploy,readback,rollback_readback,source_guard)
                if orphan or optimized_resume:
                    result={**result,"recovery_head":head,"orphan_proof":proof,"orphan_adoption_attempt":args.attempt_number}
                require(isinstance(result,dict) and result.get("status")=="live_readback_verified",
                        "final production receipt not verified")
                if next_editorial:
                    result={**result,"editorial_overlay":next_editorial,"runtime_module_sha256":context["runtime_module_sha256"]}
                with args.final_receipt.open("x",encoding="utf-8") as stream:
                    json.dump(result,stream,indent=2)
                print(json.dumps({"status":"published","target_sha":target,"runtime_version":new}))
                return
        require(args.attempt_output and not args.attempt_output.exists(),"new attempt output path required")
        if restoring:
            token_d1=os.environ.get("CLOUDFLARE_D1_API_TOKEN")
            require(token_d1,"dedicated D1 token required for restoration")
            verified_web_activation_pointer(cf_d1_query(account,token_d1,cfg["d1_databases"][0]["database_id"],WEB_ACTIVATION_POINTER_SQL),
                                            target,receipt["restoration_runtime_snapshot_sha256"])


        web_anchor,web_artifact=audited_web_anchor(capsule,args.authorization_ref if args.direct_capsule else None,
                                                   args.capsule.read_bytes())
        asset_mode="approved-web-change" if web_anchor else "document-only"
        target_probes={}
        expected_bindings=load(args.expected_bindings)
        def configuration(v):
            api_prefix="/accounts/"+account+"/workers/workers/"+worker_id
            return sanitize_live_config(cf_read(account,token,api_prefix),
                cf_read(account,token,api_prefix+"/versions/"+v),
                cf_read(account,token,"/zones/"+zone_id+"/workers/routes"),v)
        def strict_upload(bundle,assets=None):
            return upload_strict_version(anchor,active_version,latest_version,
                lambda v:wr("versions","view",v,"--json"),
                lambda body,ctype:cf_version_api(account,token,"POST","?bindings_inherit=strict",body,ctype),
                cfg,expected_bindings,bundle,version_tag(candidate),guard,configuration=configuration,post_upload_guard=release_guard,
                asset_directory=assets,
                asset_session=(lambda body:cf_asset_api(account,token,"session",body,"application/json")) if assets else None,
                asset_bucket=(lambda jwt,body,ctype:cf_asset_api(account,jwt,"bucket",body,ctype)) if assets else None)
        if optimized and not args.optimized_intent_output:
            intent_raw,intent=read_optimized_intent(int(os.environ["GITHUB_RUN_ID"]),int(os.environ["GITHUB_RUN_ATTEMPT"]),head)
            probes={(p["host"],p["path"]):p["sha256"] for p in intent["probes"]}
            require(set(probes)=={(h,p) for h in sync.HOSTS for p in PROBE_PATHS},"optimized intent probe coverage")
            slalom=intent["slalom"]
        else:
            probe_keys=[(h,p) for h in sync.HOSTS for p in PROBE_PATHS]
            probes=dict(zip(probe_keys,sync.parallel_reads(lambda pair:sha(read_public(*pair,anchor)[0]),probe_keys,workers=4)))
            slalom=capture_live_slalom(anchor)
        require(active_version()==anchor,"active changed before context capture")
        guard()
        if orphan:
            require(asset_mode=="document-only" and mode=="append" and receipt["publication_workflow_run"]==args.orphan_run,
                    "orphan supports only exact original document append")
            original_head,start,finish=original_orphan_run(args.orphan_run,args.orphan_attempt,args.authorization_ref,head)
            d1token=os.environ.get("CLOUDFLARE_D1_API_TOKEN")
            def prior_pointer():
                return verify_orphan_d1(lambda sql:cf_d1_query(account,d1token,cfg["d1_databases"][0]["database_id"],sql),
                    lambda:[json.loads(read_public(h,"/api/release",anchor)[0]).get("runtime_revision") for h in sync.HOSTS],
                    prior_receipt["target_sha"],target)
            prior_pointer()
            api_prefix="/accounts/"+account+"/workers/workers/"+worker_id
            details=lambda v,modules:cf_read(account,token,api_prefix+"/versions/"+v+("?include=modules" if modules else ""))
            metadata=lambda v:wr("versions","view",v,"--json")
            next_editorial,editorial_data=verified_orphan_editorial(prior_receipt,anchor,active_version,lambda v:details(v,True))
            editorial_proof_digest(independent_proof,next_editorial)
            if next_editorial:target_probes=editorial_target_probes(next_editorial)
            if optimized:
                old=independent_proof["new_version"]
                def check_old():return verify_proven_inactive(anchor,independent_proof,active_version,latest_version,metadata,details,
                    configuration,cfg,expected_bindings)
                old_number=check_old()
                new=old
                old_digest=independent_proof["module_sha256"]
            else:
                bundle=build_original_worker(args.checkout.resolve(),args.wrangler.resolve(),cfg,candidate,code_commit,original_head,editorial_module=editorial_data)
                new=verify_orphan_candidate(anchor,active_version,latest_version,metadata,
                    lambda v:details(v,v!=anchor),configuration,cfg,expected_bindings,bundle,version_tag(candidate),guard,(start,finish))
                old_digest=sha(bundle)
            prior_pointer()
            verify_resume_r2(delta,tree)
            d1_sha_rows=cf_d1_query(account,d1token,cfg["d1_databases"][0]["database_id"],
                "SELECT snapshot_sha256 FROM runtime_release WHERE revision='"+prior_receipt["target_sha"]+"'")
            require(independent_proof["target_sha"]==target and independent_proof["prior_worker_version"]==anchor
                    and independent_proof["new_version"]==new and independent_proof["manifest_sha256"]==sha(candidate)
                    and independent_proof["module_sha256"]==old_digest and independent_proof["capsule_sha256"]==sha(args.capsule.read_bytes())
                    and independent_proof["config_sha256"]==sha(config.read_bytes()) and independent_proof["original_head"]==original_head
                    and independent_proof["prior_receipt_run"]==receipt["prior_receipt_run"]
                    and d1_sha_rows==[{"snapshot_sha256":independent_proof["snapshot_sha256"]}]
                    and independent_proof["r2_readback"]==receipt["r2_readback"],"durable orphan proof differs from adoption")
            if optimized:
                current_run=int(os.environ["GITHUB_RUN_ID"]);current_attempt=int(os.environ["GITHUB_RUN_ATTEMPT"])
                identity={"status":"optimized_worker_upload_intent","run_id":current_run,"attempt":current_attempt,
                    "head":head,"proof_run":args.orphan_proof_run,"authorization_sha":args.authorization_ref,
                    "prior_worker_version":anchor,"superseded_version":old,"superseded_module_sha256":old_digest,
                    "target_sha":target,"manifest_sha256":sha(candidate),"config_sha256":sha(config.read_bytes()),
                    "capsule_sha256":sha(args.capsule.read_bytes()),"snapshot_sha256":independent_proof["snapshot_sha256"],
                    "probes":[{"host":h,"path":p,"sha256":v} for (h,p),v in sorted(probes.items())],"slalom":slalom}
                if next_editorial:identity["editorial_overlay_sha256"]=sync.snapshot_digest(next_editorial)
                if args.optimized_intent_output:
                    bundle=build_keep_assets_bundle(args.checkout.resolve(),args.wrangler.resolve(),cfg,candidate,code_commit,editorial_module=editorial_data)
                    require(sha(bundle)!=old_digest,"optimized build did not change original Worker")
                    identity["module_sha256"]=sha(bundle)
                    guard();check_old()
                    with args.optimized_bundle.open("xb") as f:f.write(bundle)
                    with args.optimized_intent_output.open("x",encoding="utf-8") as f:json.dump(identity,f,separators=(",",":"))
                    print("optimized_worker_upload_intent",identity["module_sha256"]);return
                bundle=args.optimized_bundle.read_bytes();identity["module_sha256"]=sha(bundle)
                require(identity==intent,"optimized bundle or exact durable intent differs")
                # One POST under both original immutable-module proof and same-run intent.
                ack_path=args.optimized_bundle.with_name("optimized-upload-ack.json")
                require(not ack_path.exists(),"optimized upload acknowledgment already recorded; no POST")
                def retain_unverified_ack(version):
                    ack={"status":"provider_upload_acknowledged_unverified","run_id":current_run,"attempt":current_attempt,
                        "head":head,"authorization_sha":args.authorization_ref,"target_sha":target,
                        "prior_worker_version":anchor,"superseded_version":old,"new_version":version,
                        "intent_sha256":sha(intent_raw),"expected_module_sha256":sha(bundle),"manifest_sha256":sha(candidate)}
                    with ack_path.open("x",encoding="utf-8") as f:json.dump(ack,f,separators=(",",":"))
                new=upload_strict_version(anchor,active_version,latest_version,metadata,
                    lambda body,ctype:cf_version_api(account,token,"POST","?bindings_inherit=strict",body,ctype),
                    cfg,expected_bindings,bundle,version_tag(candidate),guard,configuration=configuration,
                    post_upload_guard=release_guard,superseded=old,verify_superseded=check_old,post_ack=retain_unverified_ack)
                new_detail=details(new,True);verify_provider_worker_module(new_detail,new,sha(bundle),expected_bundle=bundle)
                require(new_detail.get("number")==old_number+1,"optimized upload not sole successor")
                verify_provider_worker_module(details(old,True),old,old_digest)
                require(active_version()==anchor and latest_version()==new,"optimized uploaded state changed")

        elif retained_web or previous_editorial:
            def out01_original_rebuild(descriptor,data,prior_module):
                # Only first marker enrollment requires the extra immutable old
                # Worker reconstruction; keep ordinary document/retained paths.
                marker=OUT01_GROUP_MARKER.replace(b'"',b'\\"')
                if not retained_web or marker not in data:return
                old_overlay=editorial_payload.retain_overlay_from_verified_receipt(prior_receipt,anchor,prior_module,active_version(),latest_version(),git_file)
                if marker in old_overlay:return
                contract=editorial_successor_live_validator().out01_contract()
                contract.require_protected_bound()
                intent=json.loads(git_file(contract.INTENT,descriptor["payload_source_sha"]),object_pairs_hook=sync.capsule_contract.unique)
                contract.intent_check(intent)
                evidence=sync.receipt_for(receipt["prior_receipt_run"],evidence=True)
                require(json.loads(evidence.raw)==prior_receipt,"OUT01 original prior receipt differs")
                producer=contract.authenticate_prior_builder(sync,evidence,prior_receipt)
                actual=contract.rebuild_prior(intent=intent,receipt=prior_receipt,receipt_bytes=evidence.raw,authenticated_run=evidence.run_id,
                    producer=producer,prior_manifest=prior_bytes,old_overlay=old_overlay,
                    guard=guard,active=active_version,latest=latest_version,details=editorial_details,
                    rebuild=lambda builder,manifest,overlay:build_original_worker(args.checkout.resolve(),args.wrangler.resolve(),cfg,manifest,code_commit,builder,editorial_module=overlay),
                    verify_provider=verify_provider_worker_module)
                require(actual==prior_module,"OUT01 independently rebuilt original module differs")
            new,next_editorial,bundle,target_probes=prepare_retained_editorial_version(
                prior_receipt,anchor,active_version,latest_version,editorial_details,
                lambda data:build_keep_assets_bundle(args.checkout.resolve(),args.wrangler.resolve(),
                    cfg,candidate,code_commit,editorial_module=data),
                strict_upload,git_file,
                first=(lambda:read_editorial_overlay(web_anchor,web_artifact,anchor,prior_receipt["target_sha"],
                                                    receipt["prior_receipt_run"],prior_overlay=previous_editorial)) if retained_web else None,
                prior_digest=editorial_prior_digest,before_target_build=out01_original_rebuild)
        elif asset_mode=="approved-web-change":
            new,target_probes=upload_audited_web_assets(args,cfg,web_anchor,web_artifact,version_tag(candidate),guard,
                                                         candidate,code_commit,strict_upload)
        else:
            bundle=build_keep_assets_bundle(args.checkout.resolve(),args.wrangler.resolve(),cfg,candidate,code_commit)
            new=strict_upload(bundle)
        attempt=sync.capsule_contract.make_attempt(capsule,target,args.authorization_ref,
                 args.capsule.read_bytes(),candidate,config.read_bytes(),new)
        with args.attempt_output.open("xb") as stream:
            stream.write(sync.capsule_contract.attempt_bytes(attempt))
        require(args.context_output and not args.context_output.exists(),"new recovery context output required")
        with args.context_output.open("x",encoding="utf-8") as stream:
            context=make_recovery_context(attempt,receipt,candidate,c,u,probes,target_probes)
            context["slalom"]=slalom
            if retained_web or previous_editorial:
                context["editorial_overlay"]=next_editorial
                context["runtime_module_sha256"]=sha(bundle)
            if orphan:context["orphan_proof"]={"run":args.orphan_run,"attempt":args.orphan_attempt,"head":original_head,"module_sha256":sha(bundle),"proof_run":args.orphan_proof_run}
            if optimized:context["orphan_proof"].update({"superseded_version":old,"superseded_module_sha256":old_digest,"intent_sha256":sha(intent_raw)})
            json.dump(context,stream,separators=(",",":"))
        guard()
        require(active_version()==anchor and latest_version()==new,"provider changed after durable preparation")
        print(json.dumps({"status":"inactive_version_prepared","prior_version":anchor,
                          "new_version":new,"target_sha":target,"keep_assets":asset_mode=="document-only" or retained_web}))
        return
    print(json.dumps({"status":"cloud_ci_preflight_verified","prior_version":anchor,
                      "target_sha":target,"manifest_sha256":sha(candidate),
                      "new_ids":[m["canonical"]["id"] for m in delta],
                      "deployment_authorized":False}))

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--sync-dir",type=Path,required=True)
    p.add_argument("--expected-gh-pages","--expected-public-revision",dest="expected_gh_pages",required=True)
    p.add_argument("--expected-staging")
    p.add_argument("--direct-capsule",action="store_true")
    p.add_argument("--manifest-pr",type=int)
    p.add_argument("--checkout",type=Path)
    p.add_argument("--config",type=Path)
    p.add_argument("--wrangler",type=Path)
    p.add_argument("--state",type=Path)
    p.add_argument("--cloud-ci",action="store_true",help="stateless exact capsule preflight")
    p.add_argument("--capsule",type=Path)
    p.add_argument("--authorization-ref",help="protected main ancestor containing capsule authorization")
    p.add_argument("--prior-manifest-ref")
    p.add_argument("--candidate-manifest-ref")
    p.add_argument("--expected-bindings",type=Path)
    p.add_argument("--provider-preflight",action="store_true",help="verify live provider before any R2 write")
    p.add_argument("--prepare-version",action="store_true",help="upload an inactive code-only version with retained assets")
    p.add_argument("--attempt-output",type=Path)
    p.add_argument("--activate-prepared",action="store_true")
    p.add_argument("--recover",action="store_true")
    p.add_argument("--reconcile-active",action="store_true",help="read-only receipt of exact already-active optimized append")
    p.add_argument("--orphan-run",type=int)
    p.add_argument("--orphan-attempt",type=int)
    p.add_argument("--orphan-proof-run",type=int)
    p.add_argument("--optimized-bundle",type=Path)
    p.add_argument("--optimized-intent-output",type=Path)
    p.add_argument("--orphan-proof-output",type=Path)
    p.add_argument("--prior-receipt-run",type=int)
    p.add_argument("--resume",action="store_true",help="continue exact authenticated inactive document version")
    p.add_argument("--resume-check",action="store_true",help="read-only resume preflight and durable D1 anchor")
    p.add_argument("--resume-anchor",type=Path)
    p.add_argument("--capture-recipient-context",action="store_true")
    p.add_argument("--recipient-context",type=Path)
    p.add_argument("--recipient-context-sha256")
    p.add_argument("--recipient-stage",type=Path)
    p.add_argument("--recipient-resume-prepared",action="store_true")
    p.add_argument("--context-output",type=Path)
    p.add_argument("--attempt-run",type=int)
    p.add_argument("--attempt-number",type=int)
    p.add_argument("--final-receipt",type=Path)
    p.add_argument("--activate",action="store_true")
    args=p.parse_args()
    if args.capture_recipient_context:return capture_recipient_context_cli(args)
    if args.recipient_context and args.prepare_version:return prepare_recipient_context_cli(args)
    if args.recipient_context and args.activate_prepared:return activate_recipient_context_cli(args)
    typed_recovery=sync.capsule_contract.parse(args.capsule.read_bytes()) if args.recover and args.capsule else {}
    recipient_recovery=bool("recipient_corrections" in typed_recovery or "date_corrections" in typed_recovery)
    require(not args.recipient_resume_prepared or recipient_recovery,"explicit resume requires protected recipient recovery")
    if recipient_recovery:return recover_recipient_context_cli(args)
    if args.orphan_proof_output:return prove_orphan(args)
    require(bool(args.orphan_run)==bool(args.orphan_attempt),"orphan run and attempt must be paired")
    require(not args.resume or (args.cloud_ci and args.recover and args.resume_anchor),"resume requires cloud recovery and anchor")
    require(not args.resume_check or args.resume,"resume-check requires resume")
    require(not args.reconcile_active or (args.cloud_ci and args.recover and not args.resume and not args.resume_check),"reconcile-active requires protected recovery and excludes resume")
    if args.cloud_ci:
        require(not args.state and not args.manifest_pr,"cloud CI does not use local state or manifest PR")
        require(sum((args.provider_preflight,args.prepare_version,args.activate_prepared,args.recover))<=1,"choose one cloud phase")
        require(not args.activate,"cloud CI activation disabled until durable attempt handoff is installed")
        return cloud_ci_plan(args)
    require(not args.direct_capsule and args.expected_staging and not args.provider_preflight and not args.prepare_version and not args.activate_prepared and not args.recover and not args.attempt_output,"prepared activation is cloud CI only")
    receipt=load(args.sync_dir/"sync-receipt.json")
    target=args.expected_gh_pages;staging=args.expected_staging
    def guard():
        require(sync.COMMIT.fullmatch(target) and sync.COMMIT.fullmatch(staging) and sync.branch("gh-pages")==target and sync.branch(sync.STAGING)==staging,"source or staging changed")
    guard()
    require(receipt["source_gh_pages_commit"]==target,"sync receipt target differs")
    v,c,u=sync.live_registry()
    require(receipt["live_version"]==v and receipt["live_documents"]==len(c["documents"]),"production changed since sync")
    prior_receipt=sync.receipt_for(receipt["prior_receipt_run"])
    require(prior_receipt["target_sha"]==receipt["prior_receipt_target"],"prior production receipt differs")
    if receipt["status"]=="no_append_delta":
        require(not any(receipt[k] for k in ("added","pending_activation","deferred","r2_readback")),"inconsistent no-op")
        print(json.dumps({"status":"no_activation_needed","version":v,"documents":len(c["documents"]),"target":target,"final_receipt_required":receipt["prior_receipt_target"]!=target or prior_receipt.get("runtime_version")!=v}))
        return
    require(receipt["status"]=="staged","sync has no staged append; retain any deferred IDs")
    require(args.manifest_pr and all(x is not None for x in (args.checkout,args.config,args.wrangler,args.state)),"reviewed manifest PR and existing executor/config/state required")
    candidate_bytes=(args.sync_dir/"legacy-public-mirror.json").read_bytes()
    require(sha(candidate_bytes)==receipt["manifest_sha256"],"sync manifest digest")
    merged=verify_review(args.manifest_pr,staging,receipt,candidate_bytes)
    state=load(args.state) if args.state.exists() else {"version":BOOT_VERSION,"code_commit":BOOT_CODE,"manifest_commit":BOOT_CODE}
    require(state["version"]==v and state["code_commit"]==BOOT_CODE,"active code has no proven mirror-only anchor; rebaseline independently")
    prior_bytes=git_file(MANIFEST,state["manifest_commit"])
    if state["version"]!=BOOT_VERSION:require(state["manifest_sha256"]==sha(prior_bytes),"previous activation state differs")
    tree=sync.api("git/trees/"+target+"?recursive=1")
    require(not tree["truncated"],"public tree truncated")
    tree={e["path"]:e for e in tree["tree"] if e["type"]=="blob"}
    source=sync.public_blob(".source-commit",target,tree).decode().strip()
    require(source==receipt["source_main_commit"] and sync.public_blob("web/.source-commit",target,tree).decode().strip()==source,"source identity mismatch")
    require(sync.transport_proof(receipt["publication_workflow_run"],target,source)==receipt["trusted_audit_run"],"exact audit provenance changed")
    b=sync.public_blob("data/documents-2026.json",target,tree)
    require(b==sync.public_blob("web/data/documents-2026.json",target,tree),"registry aliases differ")
    delta=select_append(json.loads(prior_bytes),json.loads(candidate_bytes),receipt,json.loads(b),c,u)
    report={"status":"activation_prepared","source_gh_pages_commit":target,"manifest_commit":merged,"code_commit":BOOT_CODE,
            "prior_version":v,"new_ids":[m["canonical"]["id"] for m in delta],"deferred":receipt["deferred"],"final_receipt_required":True}
    if not args.activate:
        print(json.dumps(report));return
    # Hold the same local publication lock through upload/deploy/readback.
    # This is not a distributed lock: the established single-writer rule and
    # provider checks are still required. Never automatically retry a timeout.
    lock=Path(tempfile.gettempdir())/"cannainsider-public-mirror-sync.lock"
    fd=os.open(lock,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
    try:
        require(args.wrangler.is_file() and args.config.is_file(),"existing authorized Wrangler/config not available")
        config_bytes=args.config.read_bytes()
        if state["version"]!=BOOT_VERSION:require(state["config_sha256"]==sha(config_bytes),"production config changed")
        cfg=json.loads(config_bytes.decode("utf-8-sig"));assets=check_config(cfg)
        # Exact active production tree, NOT the staging tree with Slalom changes.
        repo=args.checkout.resolve()
        origin=cli(["git","-C",repo,"remote","get-url","origin"]).decode().strip()
        require(origin in ("https://github.com/"+REPO,"https://github.com/"+REPO+".git","git@github.com:"+REPO+".git"),"unexpected repository origin")
        cli(["git","-C",repo,"fetch","origin","refs/heads/"+sync.STAGING])
        out=Path(tempfile.mkdtemp(prefix="canna-mirror-activate-"))
        print(json.dumps({"status":"private_activation_workspace","path":str(out)}),flush=True)
        work=out/"checkout"
        cli(["git","-C",repo,"worktree","add","--detach",work,BOOT_CODE])
        require(cli(["git","-C",work,"rev-parse","HEAD"]).decode().strip()==BOOT_CODE and not cli(["git","-C",work,"status","--porcelain","--untracked-files=all"]),"production checkout not exact")
        verify_assets(assets,load(work/"cannainsider3/archive-baseline-69a15a5.json"))
        (work/MANIFEST).write_bytes(candidate_bytes)
        # Test-only count assertions from the reviewed append tool; no runtime
        # change. Exact Git blob pin prevents pulling unrelated staged code.
        (work/TEST_FILE).write_bytes(git_file(TEST_FILE,TEST_REF,TEST_BLOB))
        changed=set(cli(["git","-C",work,"diff","--name-only"]).decode().splitlines())
        require(changed=={MANIFEST,TEST_FILE},"unexpected candidate code diff")
        tests=sorted((work/"cannainsider3").glob("*.test.mjs"))+[work/"scripts/render-latest-records.test.mjs"]
        cli(["node","--test",*tests],cwd=work)
        config=work/"cannainsider3/wrangler.production-cutover.local.json";config.write_bytes(config_bytes)
        env=dict(os.environ,WRANGLER_SEND_METRICS="false")
        def wr(*args,extra=None):
            return cli(["node",args0,*args,"--config",config],cwd=work,env={**env,**(extra or {})})
        args0=args.wrangler.resolve()
        def active():return parse_active(json.loads(wr("deployments","status","--json")))
        require(active()==v,"Cloudflare control plane differs from live version")
        def metadata(version):return json.loads(wr("versions","view",version,"--json"))
        previous=metadata(v)
        require(previous.get("id")==v and previous.get("annotations",{}).get("workers/tag")==
                (BOOT_TAG if v==BOOT_VERSION else version_tag(prior_bytes)),"active version tag/provenance mismatch")
        guard();require(sync.live_registry()[0]==v,"production changed before upload")
        structured=out/"wrangler-upload.ndjson"
        wr("versions","upload","--tag",version_tag(candidate_bytes),"--message","EvidenceLab mirror "+merged,
           "--keep-vars","--strict",extra={"WRANGLER_OUTPUT_FILE_PATH":str(structured)})
        records=[json.loads(line) for line in structured.read_text(encoding="utf-8").splitlines()]
        records=[r for r in records if r.get("type")=="version-upload" and r.get("worker_name")==WORKER]
        require(len(records)==1 and UUID.fullmatch(records[0].get("version_id","")),"upload identity unavailable; no deployment")
        new=records[0]["version_id"];uploaded=metadata(new)
        require(uploaded.get("id")==new and uploaded.get("annotations",{}).get("workers/tag")==version_tag(candidate_bytes),"uploaded version identity mismatch")
        # Never change live resource bindings or runtime settings as part of a
        # document-only deployment; fail closed if the provider omits metadata.
        for key in ("bindings","script_runtime"):
            a=previous.get("resources",{}).get(key);b=uploaded.get("resources",{}).get(key)
            require(a is not None and a==b,"Worker resource/runtime settings changed or unavailable: "+key)
        # Durable private attempt receipt before any live change; never
        # reconstruct a lost acknowledgement by starting another deployment.
        attempt={**report,"new_version":new,"manifest_sha256":sha(candidate_bytes),"config_sha256":sha(config_bytes)}
        (out/"activation-attempt.json").write_text(json.dumps(attempt,indent=2)+"\n",encoding="utf-8")
        def deploy(version):wr("versions","deploy",version+"@100","--yes","--message","Exact public mirror activation")
        def readback(version):return verify_live(c,u,delta,version)
        def rollback_readback(version):return verify_live(c,u,[],version)
        total=activate_transaction(active,deploy,readback,rollback_readback,guard,v,new)
        saved={"version":new,"code_commit":BOOT_CODE,"manifest_commit":merged,"manifest_sha256":sha(candidate_bytes),"config_sha256":sha(config_bytes),
               "source_gh_pages_commit":target,"previous_version":v,"documents":total}
        args.state.parent.mkdir(parents=True,exist_ok=True)
        tmp=args.state.with_name(args.state.name+"."+uuid.uuid4().hex+".tmp")
        tmp.write_text(json.dumps(saved,indent=2)+"\n",encoding="utf-8")
        os.replace(tmp,args.state)
        print(json.dumps({**report,**saved,"status":"worker_live_readback_verified","final_receipt_required":True}))
    finally:
        os.close(fd);lock.unlink()

# A11 exact combined metadata review/activation seam. This is intentionally
# not dispatched from CLI or new workflow until a post-A10 rebind, protected
# proof, exact source/code review, and explicit capsule admission are in main.
# Existing verify_capsule denies this unknown scope; do not broaden old lanes.

def capture_a11_review_proof_inputs(*,ledger_raw,receipt_raw,manifest_raw,guard,active,latest,details,query,
                                     protected_source_sha,run_id,run_attempt,public=read_public):
    """Use the existing serialized Publisher read-only provider inputs only.
    Returns a digest-only proof; neither this function nor its projection
    writes Git, D1, PDF, R2, Worker versions, or production authorization.
    """
    tx=recipient_local_module('recipient-metadata-transaction');contract=sync.capsule_contract
    mod=contract.relation_correction_module();guard()
    require(sha(ledger_raw)==mod.A11_COMBINED_SHA and sha(receipt_raw)==mod.A11_COMBINED_RECEIPT_SHA
            and sha(manifest_raw)==mod.A11_COMBINED_PRIOR_MANIFEST_SHA,"A11 exact sealed source/receipt/manifest differs")
    receipt=mod.load(receipt_raw);version=active()
    require(UUID.fullmatch(version) and latest()==version==receipt['runtime_version'],"A11 protected Worker predecessor differs")
    module=verify_provider_worker_module(details(version),version,receipt['runtime_module_sha256'])
    rows=query(RECIPIENT_D1_READ);require(isinstance(rows,list) and len(rows)==1,"A11 one exact active D1 snapshot required")
    observed={}
    for h in sync.HOSTS:
        observed[h]={}
        for k,path in tx.A11_PUBLIC_PATHS.items():
            body,headers=public(h,path,version)
            observed[h][k]=(body,headers.get('X-CannaInsider-Version'))
    context=tx.capture_a11_review_context(contract,ledger_raw=ledger_raw,receipt_raw=receipt_raw,manifest_raw=manifest_raw,
        provider_active=version,provider_latest=version,provider_module_sha256=module,d1_row=rows[0],public=observed)
    guard();require(active()==latest()==version and query(RECIPIENT_D1_READ)==rows,"A11 predecessor changed during protected review")
    for h in sync.HOSTS:
        body,headers=public(h,tx.A11_PUBLIC_PATHS['release'],version)
        require((body,headers.get('X-CannaInsider-Version'))==observed[h]['release'],"A11 public release moved during capture")
    return tx.seal_a11_review_proof(context,protected_source_sha=protected_source_sha,run_id=run_id,run_attempt=run_attempt)


def a11_verified_target_overlay(web,prior_receipt,prior_run,*,git_reader=git_file,catalog_read=None,a35_read=None,a11_recovery_version=None):
    """Reuse unchanged exact retained-audit artifact and source Git readers.
    No general mixed web lane. The reviewed final nine assets are pinned; all
    ten remaining assets, including original heart, cover, catalog, and A35,
    are preserved. The audit source may differ from the runtime builder source.
    """
    tx=recipient_local_module('recipient-metadata-transaction')
    require(set(web)=={'source_sha','audit_run','artifact_sha256','paths'} and len(web['paths'])==19
            and set(web['paths'])==set(editorial_payload.HOME_LAYOUT_PATHS),"A11 exact retained target inventory differs")
    artifact=trusted_web_audit_artifact(web)
    descriptor,overlay=read_editorial_overlay(web,artifact,prior_receipt['runtime_version'],prior_receipt['target_sha'],prior_run,
        git_reader,prior_overlay=prior_receipt['editorial_overlay'],catalog_read=catalog_read,a35_read=a35_read,a11_recovery_version=a11_recovery_version)
    previous=prior_receipt['editorial_overlay']['files'];next_files=descriptor['files']
    require(set(previous)==set(next_files)==set(editorial_payload.HOME_LAYOUT_PATHS),"A11 retained inventory changed")
    changed={p for p in previous if previous[p]!=next_files[p]}
    # One combined audit is preferred. If exact compaction already reached
    # production, only the seven remaining Explorer assets can differ.
    expected=set(tx.A11_EXPECTED_WEB_DIGESTS)
    remaining=expected-{'index.html','en.html'}
    require(changed==expected or (changed==remaining and all(previous[p]['sha256']==tx.A11_EXPECTED_WEB_DIGESTS[p] for p in ('index.html','en.html'))),
        "A11 exact nine (or already compacted seven) editorial delta differs")
    require(all(next_files[p]['sha256']==digest for p,digest in tx.A11_EXPECTED_WEB_DIGESTS.items()),
        "A11 target editorial bytes differ from reviewed UX candidate")
    return descriptor,overlay


def prepare_exact_reviewed_metadata_version(*,anchor,base_code_commit,prior_builder_sha,target_builder_sha,
        prior_manifest,target_manifest,prior_manifest_sha256,target_manifest_sha256,prior_module_sha256,target_module_sha256,
        prior_overlay,target_overlay,repo,wrangler,cfg,bindings,active,latest,details,metadata,configuration,upload,guard):
    """Common inactive build/upload primitive after a typed caller has
    authenticated its exact owner capsule, protected proof and prior receipt.
    No data/capsule admission here; A10 SHA-only and A11 relation/role
    semantics remain independent, and neither may use the generic append lane.
    """
    require(base_code_commit==sync.SLALOM_CODE and sync.COMMIT.fullmatch(prior_builder_sha or "")
            and sync.COMMIT.fullmatch(target_builder_sha or "") and prior_builder_sha!=target_builder_sha
            and sha(prior_manifest)==prior_manifest_sha256 and sha(target_manifest)==target_manifest_sha256
            and prior_manifest_sha256!=target_manifest_sha256
            and sync.SHA.fullmatch(prior_module_sha256 or "") and sync.SHA.fullmatch(target_module_sha256 or "")
            and prior_module_sha256!=target_module_sha256 and isinstance(prior_overlay,bytes) and prior_overlay
            and isinstance(target_overlay,bytes) and target_overlay,
            "typed metadata inactive build identities differ")
    guard();require(active()==latest()==anchor,"typed metadata prior is not sole active/latest")
    old_details=details(anchor)
    old_bundle=build_original_worker(repo,wrangler,cfg,prior_manifest,base_code_commit,prior_builder_sha,editorial_module=prior_overlay)
    verify_provider_worker_module(old_details,anchor,prior_module_sha256,expected_bundle=old_bundle)
    guard();require(active()==latest()==anchor,"typed metadata prior moved during original rebuild")
    target_bundle=build_original_worker(repo,wrangler,cfg,target_manifest,base_code_commit,target_builder_sha,editorial_module=target_overlay)
    require(target_bundle!=old_bundle and sha(target_bundle)==target_module_sha256,
            "typed metadata exact approved target module differs")
    guard();require(active()==latest()==anchor,"typed metadata prior moved during target build")
    new=upload_strict_version(anchor,active,latest,metadata,upload,cfg,bindings,target_bundle,
                              version_tag(target_manifest),guard,configuration=configuration)
    actual=details(new);verify_provider_worker_module(actual,new,target_module_sha256,expected_bundle=target_bundle)
    for key in ("assets","compatibility_date","compatibility_flags"):
        require(actual.get(key)==old_details.get(key),"typed metadata provider version metadata differs: "+key)
    guard();require(active()==anchor and latest()==new,"typed metadata inactive version ownership differs")
    return new,target_module_sha256


def prepare_a11_reviewed_inactive(*,capsule_raw,authorization_raw,proof_raw,context,prior_receipt,
                           prior_manifest,target_overlay,target_overlay_descriptor,repo,wrangler,cfg,bindings,
                           active,latest,details,metadata,configuration,upload,guard,git_reader=git_file):
    """Future admitted exact A11 path uses existing strict Versions upload.
    Import the prior builder from its AUTHENTICATED original source checkout,
    never the currently modified HERE overlays. Build exact authorized new
    source separately. Both builds use the established immutable boot/Slalom
    baseline. No generic arbitrary `code_commit` or standalone deployment.
    """
    tx=recipient_local_module('recipient-metadata-transaction');contract=sync.capsule_contract
    # This first check intentionally fails now (unknown scope); future exact
    # typed admission and trusted protected proof must exist before any build.
    cap=contract.verify_a11_capsule(capsule_raw,authorization_raw)
    require(tx.A11_SCOPE in cap and cap['documents']==[],"A11 future exact capsule not admitted")
    anchor=context['prior_worker_version'];guard()
    require(active()==latest()==anchor and context['prior_manifest_sha256']==sha(prior_manifest)==prior_receipt['manifest_sha256']
            and prior_receipt['runtime_version']==anchor and prior_receipt['target_sha']==context['prior_revision']
            and (prior_receipt.get('mode')=='a10_metadata_worker_v1' and prior_receipt.get('runtime_builder_sha')==context['prior_builder_sha']
                 and prior_receipt.get('prior_builder_sha')==context.get('a10_original_builder_sha')
                 and context.get('original_worker_receipt_sha256')==contract.relation_correction_module().A11_COMBINED_RECEIPT_SHA
                 or prior_receipt.get('mode')!='a10_metadata_worker_v1' and
                    (prior_receipt['authorization_sha']==context['prior_builder_sha'] or prior_receipt.get('mode')=='a10_metadata_only'
                     and context.get('original_worker_receipt_sha256')==contract.relation_correction_module().A11_COMBINED_RECEIPT_SHA))
            and prior_receipt['code_commit']==context['base_code_commit']==sync.SLALOM_CODE
            and prior_receipt['runtime_module_sha256']==context['prior_module_sha256'],"A11 protected predecessor runtime/build identity differs")
    old_overlay=editorial_payload.retain_overlay_from_verified_receipt(prior_receipt,anchor,context['prior_module_sha256'],
                                                                      active(),latest(),git_reader)
    # Re-obtain target descriptor/module from the existing trusted audit
    # transport, never accept an arbitrary caller-provided module.
    verified_descriptor,verified_overlay=a11_verified_target_overlay(cap[tx.A11_SCOPE]['web_assets'],prior_receipt,context['prior_receipt_run'],git_reader=git_reader)
    require(verified_descriptor==target_overlay_descriptor and verified_overlay==target_overlay,
            "A11 target editorial artifact differs from authorized bytes")
    cap=tx.a11_approved_activation_scope(contract,capsule_raw,authorization_raw,context=context,
             proof_raw=proof_raw,prior_overlay=old_overlay,target_overlay=target_overlay,target_overlay_descriptor=target_overlay_descriptor)
    scope=cap[tx.A11_SCOPE]
    return prepare_exact_reviewed_metadata_version(anchor=anchor,base_code_commit=scope['base_code_commit'],
        prior_builder_sha=scope['prior_builder_sha'],target_builder_sha=scope['target_builder_sha'],
        prior_manifest=prior_manifest,target_manifest=context['target_manifest'],
        prior_manifest_sha256=scope['prior_manifest_sha256'],target_manifest_sha256=scope['target_manifest_sha256'],
        prior_module_sha256=scope['prior_module_sha256'],target_module_sha256=scope['target_runtime_module_sha256'],
        prior_overlay=old_overlay,target_overlay=target_overlay,repo=repo,wrangler=wrangler,cfg=cfg,bindings=bindings,
        active=active,latest=latest,details=details,metadata=metadata,configuration=configuration,upload=upload,guard=guard)


def stage_a11_reviewed_snapshot(*,capsule_raw,authorization_raw,proof_raw,context,prior_overlay,target_overlay,target_overlay_descriptor,
                                  authorization,revision,guard):
    """Return existing immutable stage SQL only, never execute a query.
    The future protected caller must verify the exact Git successor and owns
    serialization; this function cannot be reached through today's parser.
    """
    tx=recipient_local_module('recipient-metadata-transaction');contract=sync.capsule_contract
    cap,parts=tx.a11_stage_parts(contract,capsule_raw,authorization_raw,context=context,proof_raw=proof_raw,
                                prior_overlay=prior_overlay,target_overlay=target_overlay,target_overlay_descriptor=target_overlay_descriptor)
    require(sync.COMMIT.fullmatch(revision or '') and sync.COMMIT.fullmatch(authorization or '')
            and revision!=context['prior_revision'],"invalid protected A11 target/authorization identity")
    guard();d1=recipient_local_module('d1-runtime-state')
    sql,snapshot=d1.recipient_stage_sql(parts,revision,authorization,context['target_manifest_sha256'],
               context['prior_revision'],context['prior_snapshot_sha256'],context['document_count'])
    require(snapshot==context['target_snapshot_sha256'],"A11 exact stage snapshot differs")
    guard();return sql,snapshot


def commit_a11_reviewed_prepared(*,capsule_raw,authorization_raw,proof_raw,context,prior_overlay,target_overlay,target_overlay_descriptor,
        target_version,verified_target_module,prior_record,target_record,prior_identity,target_revision,authorization,
        config_raw,run_id,run_attempt,read_durable,active,latest,pointer,query,deploy,details,guard,readback,recovering=False,resume_prepared=False):
    """Reuse existing sole inactive Worker + serialized D1 CAS and rollback.
    No independent retry upload, no alternate D1 writer or activation path.
    Both old and target provider module identities + exact staged rows are
    rechecked before entering the established commit function.
    """
    tx=recipient_local_module('recipient-metadata-transaction');contract=sync.capsule_contract
    cap=tx.a11_approved_activation_scope(contract,capsule_raw,authorization_raw,context=context,proof_raw=proof_raw,
                                         prior_overlay=prior_overlay,target_overlay=target_overlay,target_overlay_descriptor=target_overlay_descriptor)
    scope=cap[tx.A11_SCOPE];guard()
    # Durable remote attempt and state must be byte-exact BEFORE any pointer
    # or deployment operation; future dispatcher supplies existing trusted
    # artifact reader rather than accepting a local file or state flag.
    tx.verify_a11_durable_state(contract,cap,capsule_raw,context,proof_raw,authorization=authorization,
        revision=target_revision,config_raw=config_raw,target_version=target_version,target_module=verified_target_module,
        run_id=run_id,run_attempt=run_attempt,read_durable=read_durable)
    guard()
    require(UUID.fullmatch(target_version or '') and target_version!=context['prior_worker_version']
            and sync.SHA.fullmatch(verified_target_module or '') and verified_target_module!=scope['prior_module_sha256'],
            "A11 target provider identity differs")
    verify_provider_worker_module(details(context['prior_worker_version']),context['prior_worker_version'],scope['prior_module_sha256'])
    verify_provider_worker_module(details(target_version),target_version,verified_target_module)
    require(set(prior_identity)=={'authorization_sha','manifest_sha256'} and prior_identity['manifest_sha256']==context['prior_manifest_sha256']
            and sync.COMMIT.fullmatch(prior_identity['authorization_sha'] or '') and sync.COMMIT.fullmatch(authorization or '')
            and sync.COMMIT.fullmatch(target_revision or ''),"A11 exact predecessor and target D1 identity differs")
    p={'revision':context['prior_revision'],'authorization_sha':prior_identity['authorization_sha'],
       'manifest_sha256':prior_identity['manifest_sha256'],'snapshot_sha256':context['prior_snapshot_sha256'],
       'document_count':context['document_count']}
    t={'revision':target_revision,'authorization_sha':authorization,'manifest_sha256':context['target_manifest_sha256'],
       'snapshot_sha256':context['target_snapshot_sha256'],'document_count':context['document_count']}
    p=recipient_verified_pointer(prior_record,p,context['prior_canonical'].decode(),context['prior_raw_slalom'].decode())
    t=recipient_verified_pointer(target_record,t,context['target_canonical'].decode(),context['prior_raw_slalom'].decode())
    def checked(rollback=False):
        version=context['prior_worker_version'] if rollback else target_version
        observed=readback(version)
        return tx.verify_a11_public_readback(context,observed,target_version=target_version,target_revision=target_revision,rollback=rollback)
    guard()
    state=recipient_classify_recovery(active(),latest(),pointer(),context['prior_worker_version'],target_version,p,t)
    require(not resume_prepared or recovering,"A11 resume requires authenticated original attempt")
    if recovering and (state!="prepared_inactive" or not resume_prepared):
        # Existing recovery function finishes already owned CAS, completes an
        # interrupted rollback, or verifies a prior/prepared state. Never
        # uploads, repeats CAS for an already switched pointer, or guesses.
        return recover_recipient_prepared(prior_worker=context['prior_worker_version'],target_worker=target_version,prior=p,target=t,
            active=active,latest=latest,pointer=pointer,query=query,deploy=deploy,guard=guard,
            readback=lambda:checked(False),rollback_readback=lambda:checked(True))
    return commit_recipient_prepared(prior_worker=context['prior_worker_version'],target_worker=target_version,prior=p,target=t,
        active=active,latest=latest,pointer=pointer,query=query,deploy=deploy,guard=guard,
        readback=lambda:checked(False),rollback_readback=lambda:checked(True))


if __name__=="__main__":
    if "--capture-production-config" in sys.argv:capture_config_cli()
    else:main()
