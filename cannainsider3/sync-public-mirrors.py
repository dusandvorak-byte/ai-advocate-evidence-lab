"""Incremental, already-public append-only mirror preparation and R2 transfer.

Use the existing authorized GitHub transport, production receipt, public
registry, EU R2 bucket and reviewed Worker manifest. No private input, new
audit, DB write or deployment. Default read-only. --stage-r2 stages only
missing content-addressed public bytes and verifies fresh readback.
"""
import argparse
import base64
import datetime
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import urllib.request
import zipfile

HERE=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location("public_transport",HERE/"prepare-archive-repairs.py")
transport=importlib.util.module_from_spec(spec);spec.loader.exec_module(transport)
api,require,digest=transport.api,transport.require,transport.digest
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
AUDIT=".github/workflows/trusted-pdf-shard-diagnostic.yml"
MAX_BATCH=50
sys.path.insert(0,str(HERE.parent/"ops"/"release-pipeline"))
import publisher_capsule as capsule_contract
def branch(name):return api("git/ref/heads/"+name)["object"]["sha"]
def raw(path,commit):return api("contents/"+path+"?ref="+commit,raw=True)
def json_raw(path,commit):return json.loads(raw(path,commit))
def public_blob(rel,commit,tree):
    # gh.exe raw binary stdout can be transformed by the Windows terminal
    # encoding layer. Fetch the exact Git blob as JSON/Base64 instead.
    e=tree.get(rel)
    require(e and e["type"]=="blob" and e["mode"]=="100644" and
            type(e["size"]) is int and 0<=e["size"]<=64*1024*1024,"missing or oversized public Git blob")
    obj=api("git/blobs/"+e["sha"])
    require(obj["sha"]==e["sha"] and obj["size"]==e["size"] and obj["encoding"]=="base64","Git blob descriptor mismatch")
    b=base64.b64decode("".join(obj["content"].split()),validate=True)
    require(len(b)==e["size"] and hashlib.sha1(b"blob "+str(len(b)).encode()+b"\x00"+b).hexdigest()==e["sha"],"Git blob differs")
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
def receipt_for(run_id):
    run_checked(run_id,READBACK)
    a=api("actions/runs/"+str(run_id)+"/artifacts?per_page=100")["artifacts"]
    a=[x for x in a if x["name"]=="cannainsider-production-receipt" and not x["expired"]]
    require(len(a)==1,"missing live production receipt")
    item=a[0]
    require(0<item["size_in_bytes"]<=1048576,"receipt archive size")
    # Download through the already authenticated CLI; verify the provider's
    # advertised artifact digest before extracting only receipt.json.
    b=api("actions/artifacts/"+str(item["id"])+"/zip",raw=True)
    require(len(b)==item["size_in_bytes"] and item.get("digest")=="sha256:"+digest(b),"receipt artifact digest")
    with zipfile.ZipFile(io.BytesIO(b)) as z:
        require(z.namelist()==["receipt.json"] and z.getinfo("receipt.json").file_size<=65536,"receipt archive shape")
        r=json.loads(z.read("receipt.json"))
    require(r.get("status")=="live_readback_verified" and COMMIT.fullmatch(r.get("target_sha","")) and
            [x["host"] for x in r["hosts"]]==list(HOSTS),"invalid prior production receipt")
    return r
def latest_receipt():
    runs=api("actions/workflows/cannainsider-production-readback.yml/runs?branch=main&status=success&per_page=30")["workflow_runs"]
    for r in runs:
        arts=api("actions/runs/"+str(r["id"])+"/artifacts?per_page=100")["artifacts"]
        if any(a["name"]=="cannainsider-production-receipt" and not a["expired"] for a in arts):
            return r["id"],receipt_for(r["id"])
    raise ValueError("no prior exact production receipt; establish baseline using existing readback workflow")
def read_host(host,path):
    url=host+path
    req=urllib.request.Request(url,headers={"Cache-Control":"no-cache","User-Agent":"CannaInsider-public-sync-readback/1.0"})
    with urllib.request.urlopen(req,timeout=45) as r:
        require(r.status==200 and r.geturl()==url,"live registry URL/status mismatch")
        b=r.read(8*1024*1024+1)
        require(len(b)<=8*1024*1024,"registry too large")
        return json.loads(b),r.headers.get("X-CannaInsider-Version")
def live_registry():
    snapshots=[]
    for host in HOSTS:
        version,v=read_host(host,"/api/release")
        canonical,cv=read_host(host,"/data/documents-2026.json")
        unified,uv=read_host(host,"/api/registry")
        require(version.get("version") and v==cv==uv==version["version"],"runtime version changed")
        c,u=by_id(canonical),by_id(unified)
        require(set(c)==set(u) and unified["counts"]["total"]==len(u),"live registry identity mismatch")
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
def stage_objects(items,payloads,wrangler,output):
    results=[]
    env=dict(os.environ,WRANGLER_SEND_METRICS="false")
    def cli(*args):
        return subprocess.run(["node",str(wrangler),"r2","object",*args,"--remote","--jurisdiction","eu"],
                              env=env,capture_output=True,text=True,encoding="utf-8",errors="replace",timeout=120)
    for m in items:
        h=m["canonical"]["public"]["sha256"];b=payloads[h]
        path=output/(h+".pdf");path.write_bytes(b)
        read=output/("readback-"+h+".pdf")
        key=BUCKET+"/"+m["object_key"]
        r=cli("get",key,"--file",str(read));action="retained"
        if r.returncode:
            msg=r.stdout+"\n"+r.stderr
            require(re.search(r"does not exist|object not found|NoSuchKey|no such key",msg,re.I) and not re.search(r"403|unauthorized|authentication|permission denied",msg,re.I),"R2 read failed without explicit object absence")
            read.unlink(missing_ok=True)
            r=cli("put",key,"--file",str(path),"--content-type","application/pdf")
            require(r.returncode==0,"R2 upload failed")
            r=cli("get",key,"--file",str(read));action="uploaded"
        require(r.returncode==0 and read.is_file() and read.read_bytes()==b,"R2 exact readback mismatch; do not overwrite")
        results.append({"id":m["canonical"]["id"],"sha256":h,"size":len(b),"action":action})
    return results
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

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--expected-gh-pages",required=True)
    parser.add_argument("--expected-staging",required=True)
    parser.add_argument("--publication-run",type=int,required=True)
    parser.add_argument("--output",required=True)
    parser.add_argument("--receipt-run",type=int)
    parser.add_argument("--capsule",type=Path)
    parser.add_argument("--authorization-ref")
    parser.add_argument("--prior-manifest-ref")
    parser.add_argument("--stage-r2",action="store_true")
    parser.add_argument("--wrangler",type=Path)
    args=parser.parse_args();commit=args.expected_gh_pages;staging=args.expected_staging
    require(COMMIT.fullmatch(commit) and COMMIT.fullmatch(staging) and branch("gh-pages")==commit and branch(STAGING)==staging,"release or staging moved")
    output=Path(args.output).resolve();require(not output.exists(),"output already exists")
    require(not args.stage_r2 or (args.wrangler and args.wrangler.is_file()),"existing Wrangler executable required for R2 stage")
    # The capsule route pins the prior manifest independently of staging.
    cloud=any((args.capsule,args.authorization_ref,args.prior_manifest_ref))
    if cloud:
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
    rr,receipt=(args.receipt_run,receipt_for(args.receipt_run)) if args.receipt_run else latest_receipt()
    previous=json_raw("data/documents-2026.json",receipt["target_sha"])
    tree=api("git/trees/"+commit+"?recursive=1")
    require(not tree["truncated"],"public tree truncated")
    tree={e["path"]:e for e in tree["tree"] if e["type"]=="blob"}
    source=public_blob(".source-commit",commit,tree).decode().strip()
    require(COMMIT.fullmatch(source) and public_blob("web/.source-commit",commit,tree).decode().strip()==source,"source identity mismatch")
    audit=transport_proof(args.publication_run,commit,source)
    b=public_blob("data/documents-2026.json",commit,tree)
    require(public_blob("web/data/documents-2026.json",commit,tree)==b,"registry aliases differ")
    target=json.loads(b)
    version,c,u=live_registry()
    if cloud:
        mode=capsule_contract.verify_append(capsule,previous,target)
        if mode=="append":
            capsule_contract.cold_start_anchor(capsule,version,version,receipt)
        else:
            require(receipt["target_sha"]==commit and receipt.get("runtime_version")==version,
                    "no-op requires exact successful live receipt")
        next_manifest,added,pending,deferred,already=capsule_plan(
            capsule_bytes,authorization_bytes,previous,target,manifest,frozen,c,u,
            commit,source,args.publication_run)
    else:
        next_manifest,added,pending,deferred,already=plan(previous,target,manifest,frozen,c,u,commit,source,args.publication_run)
    payloads={}
    for m in added+pending:
        p=m["canonical"]["public"];rel=p["pdf"];h=p["sha256"]
        b=public_blob(rel,commit,tree)
        require(len(b)==m["size"] and b.startswith(b"%PDF-") and digest(b)==h and public_blob("web/"+rel,commit,tree)==b,"published PDF identity mismatch")
        payloads[h]=b
    require(branch("gh-pages")==commit and branch(STAGING)==staging,"release moved during preparation")
    output.mkdir()
    (output/"legacy-public-mirror.json").write_text(json.dumps(next_manifest,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    staged=[]
    if args.stage_r2 and payloads:
        # Exclusive local lock, plus exact source/staging checks. Never run
        # parallel deployment sessions; existing distributed writer policy remains.
        lock=Path(tempfile.gettempdir())/"cannainsider-public-mirror-sync.lock"
        fd=os.open(lock,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
        try:
            require(branch("gh-pages")==commit and branch(STAGING)==staging and live_registry()[0]==version,"release moved before R2 stage")
            staged=stage_objects(added+pending,payloads,args.wrangler,output)
        finally:os.close(fd);lock.unlink()
    require(branch("gh-pages")==commit and branch(STAGING)==staging,"release moved; do not activate prepared manifest")
    report={"status":"staged" if staged else "prepared" if payloads else "deferred_only" if deferred else "no_append_delta",
            "source_gh_pages_commit":commit,"source_main_commit":source,"staging_commit":staging,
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
    (output/"sync-receipt.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(report,ensure_ascii=False))
if __name__=="__main__":main()
