"""Existing protected Publisher A10 evidence capture (GET and fixed D1 SELECT).
No authorization, production change, reconstruction, PDF mutation, Git write,
stage, R2 write or raw D1/PDF artifact. Scope limited to immutable 21-row ledger.
"""
import argparse
import hashlib
import importlib.util
import json
import os
import re
from pathlib import Path

REVIEW_SHA="7eb3079185e45da17412d24b434e709ed30544a7fb3283d281ac76dd2482dd17"
PRIOR_RUN=51488134386
CURRENT_DOCUMENT_COUNT=491
CURRENT_SLALOM_COUNT=349
PRIOR_RECEIPT_SHA="6457a49ba66373fcd9c1f4db4f23821cfdcf3880037cdfd2ff3a201412797efc"
PRIOR_REV="7d156d6e5096f2c7d1287dd9fab79c797da98f18"
PRIOR_VERSION="c69b0c4f-ba0f-454f-bdb1-5dd5ad8d019b"
PRIOR_SNAPSHOT="c2afb0f44b32b8c0159a03ab451fd314f3595199a7ca155968f1268734790c43"
CANONICAL_SHA="028bbbab3e353e69ac7b140895ff4250397eb0271ea41fedf1bf9b362d983db4"
API_SHA="20c1d45f989a8af3a74c5c7e0392f0e890cc5ace7be3f2a3d8f4a1769c011a49"
SLALOM_SHA="498bd8de6ad54b651f4ba6461952b548870b086251e370cefc402f922932e1a8"
CURRENT_GIT_REGISTRY_SHA="bf399329a72a867a42c0b83236a63e864aba2b4f97b78fae3189ac7d048cc038"
AUDIT=49285275606
TRANSPORT=49290121179
OLD_READBACK=49294328193
OLD_READBACK_ARTIFACT=16755600337
OLD_READBACK_ARTIFACT_SHA="f38751aa53143fd293bae06ba8d67ba681b95d3363cd7952e33a2e8efee46072"
OLD_AUTH="283c7e57742008a7140003a3dfff625de2e9b048"
AUDIT_SOURCE="fb885e281c61c2d6942232f62e06691c356ac8de"
BASELINE="b0063618a8d6501308ea4c5f33f48663d5988b98"
FROZEN="69a15a580ad403ad425ac23cf13986e3224a87b5"
HOSTS=("https://cannainsider.eu","https://www.cannainsider.eu")
REPO="dusandvorak-byte/ai-advocate-evidence-lab"
SOURCE_PATH="ops/release-pipeline/a10-review-ledger.json"
HEX=re.compile(r"[0-9a-f]{64}")
COMMIT=re.compile(r"[0-9a-f]{40}")
SOURCE_REGISTRY_SHA="60b461f2c16ea960117b19ec2d87cd1615efd42eb4b2f890ef773097cd290016"
SOURCE_MANIFEST_PATH=re.compile(r"project-memory/documents-2026-supplement-[a-zA-Z0-9-]+[.]json")
MISSING_FROM_AGGREGATE=frozenset(("doc-cz-ekk-2026-10-15-pcr-krpo-krpt-gibs-infz-tp","doc-cz-msz-pha-2026-10-01-3-kzn-974-2026-114"))
REDACTION_MANIFEST="project-memory/redaction-manifest-2026-10-15.json"
PATH=re.compile(r"documents/(?:[A-Za-z0-9_-]+/)*[A-Za-z0-9_.-]+[.]pdf")

def req(ok,reason):
    if not ok:raise ValueError(reason)
def sha(b):return hashlib.sha256(b).hexdigest()
def git_oid(b):return hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()
def unique(pairs):
    x={}
    for k,v in pairs:
        req(k not in x,"duplicate JSON key");x[k]=v
    return x
def parse(raw):
    req(isinstance(raw,bytes) and 0<len(raw)<=32*1024*1024,"invalid proof bytes")
    return json.loads(raw,object_pairs_hook=unique)
def index(rows):
    x={r["id"]:r for r in rows};req(len(x)==len(rows),"duplicate row")
    return x
def scope(raw):
    req(sha(raw)==REVIEW_SHA,"A10 scope bytes differ")
    d=parse(raw);req(d["schema"]=="a10-public-copy-metadata-reconciliation-review-v1" and d["production_authorized"] is False,"not review-only evidence")
    x=index(d["records"]);req(len(x)==21 and sum(len(r["affected_slalom_rows"]) for r in x.values())==3,"A10 scope size")
    for r in x.values():
        req(r["publish"] is False and r["historical_frozen_commit"]==FROZEN and r["audited_baseline_commit"]==BASELINE
            and PATH.fullmatch(r["path"]) and HEX.fullmatch(r["old_sha256"]) and HEX.fullmatch(r["new_sha256"])
            and r["old_sha256"]!=r["new_sha256"],"invalid exact row")
    return x

def verify_history(api,raw):
    """Authenticate actual successful historical jobs and explicit OLD scope exclusion.
    No claim that this old owner authorization covers A10.
    """
    for run,head,steps in [(AUDIT,AUDIT_SOURCE,("Reverify canonical PDF provenance on exact staged tree","Upload prepared public tree and hardening report")),
           (TRANSPORT,OLD_AUTH,("Stáhnout a kryptograficky svázat auditovaný release tree","Publikovat ověřené soubory do jediné větve gh-pages","Ověřit mezikrok GitHub Pages po přenosu")),
           (OLD_READBACK,OLD_AUTH,("Verify exact new and repaired PDFs on the authoritative production domain",))]:
        r=api("actions/runs/"+str(run))
        req(r["id"]==run and r["head_sha"]==head and r["head_branch"]=="main" and r["conclusion"]=="success"
            and r["head_repository"]["full_name"]==REPO,"historical run identity differs")
        jobs=api("actions/runs/"+str(run)+"/jobs")["jobs"]
        done={s["name"] for j in jobs if j["conclusion"]=="success" for s in j["steps"] if s["conclusion"]=="success"}
        req(set(steps)<=done,"historical required job step did not pass")
    commit=api("commits/"+OLD_AUTH)
    req(commit["sha"]==OLD_AUTH and [p["sha"] for p in commit["parents"]]==[AUDIT_SOURCE]
        and [f["filename"] for f in commit["files"]]==[".release/evidence-lab-publication-authorization.json"],"historical authorization lineage differs")
    r=parse(raw(".release/evidence-lab-publication-authorization.json",OLD_AUTH))
    req(r.get("authorized") is True and r.get("authorized_target_sha")==AUDIT_SOURCE
        and r.get("authorization_scope")=="publish-evidence-lab-gh-pages"
        and "No other document or archive repair authorized" in r.get("note",""),
        "historical exclusion not authenticated")
    req(raw(".source-commit",BASELINE).decode().strip()==AUDIT_SOURCE,"historical transport source marker differs")
    artifacts=api("actions/runs/"+str(OLD_READBACK)+"/artifacts?per_page=100")["artifacts"]
    chosen=[a for a in artifacts if a["id"]==OLD_READBACK_ARTIFACT]
    req(len(chosen)==1 and chosen[0]["digest"]=="sha256:"+OLD_READBACK_ARTIFACT_SHA and chosen[0]["name"]=="cannainsider-production-receipt",
        "historical narrow MSP readback identity differs")
    return {"audit_run":AUDIT,"transport_run":TRANSPORT,"transport_commit":BASELINE,"audit_source":AUDIT_SOURCE,
            "historical_authorization_commit":OLD_AUTH,"historical_exclusion_verified":True,
            "historical_readback_run":OLD_READBACK,"historical_readback_artifact_id":OLD_READBACK_ARTIFACT,
            "historical_readback_artifact_sha256":OLD_READBACK_ARTIFACT_SHA,
            "historical_authorization_covers_this_repair":False}

def source_manifest_proof(public, key, source_registry, manifest_reader):
    """Bind the existing supplement row to the immutable audit source.
    The two exact supplement-only records are not invented as aggregate rows.
    Source manifest digest is not the successor PDF hash or a new privacy grant.
    """
    path=public.get("source_manifest")
    req(isinstance(path,str) and SOURCE_MANIFEST_PATH.fullmatch(path),"source supplement path outside exact public registry")
    raw=manifest_reader(path);rows=index(parse(raw)["documents"]);req(key in rows,"source supplement identity missing")
    m=rows[key]["public"]
    req(m.get("pdf")==public["pdf"] and m.get("source_original_sha256")==public.get("source_original_sha256"),
        "source supplement PDF/original provenance differs")
    if key in MISSING_FROM_AGGREGATE:
        req(key not in source_registry and m.get("sha256") is None,"supplement-only source representation changed")
    else:
        req(key in source_registry and HEX.fullmatch(m.get("sha256") or "")
            and source_registry[key]["public"]["sha256"]==m["sha256"]
            and source_registry[key]["public"]["pdf"]==public["pdf"],"historical aggregate/supplement identity differs")
    result={"source_manifest_path":path,"source_manifest_sha256":sha(raw),"source_manifest_git_blob":git_oid(raw),
            "source_manifest_public_sha256":m.get("sha256"),"source_manifest_verification_status":m.get("verification_status"),
            "source_aggregate_row_present":key in source_registry}
    pm=public.get("public_copy_manifest")
    if pm is not None:
        req(key=="doc-cz-ekk-2026-10-15-pcr-krpo-krpt-gibs-infz-tp" and pm==REDACTION_MANIFEST
            and m.get("public_copy_manifest")==pm and m.get("redacted_original_sha256")==public.get("redacted_original_sha256"),
            "unexpected derivative redaction manifest")
        raw=manifest_reader(pm);matches=[r for r in parse(raw)["documents"] if r.get("document_id")==key]
        req(len(matches)==1 and matches[0].get("source_original_sha256")==public.get("source_original_sha256")
            and matches[0].get("source_pages")==public.get("source_original_page_count"),"redaction manifest original differs")
        result["redaction_manifest"]={"path":pm,"sha256":sha(raw),"git_blob":git_oid(raw),"copy_kind":matches[0].get("public_copy_kind")}
    return result


def capture(*,ledger_raw,prior_receipt_raw,guard,active,latest,details,verify_module,query,public,tree,blob,api,raw,parallel):
    picks=scope(ledger_raw);req(sha(prior_receipt_raw)==PRIOR_RECEIPT_SHA,"prior receipt bytes differ")
    prior=parse(prior_receipt_raw)
    req(prior["status"]=="live_readback_verified" and prior["runtime_version"]==PRIOR_VERSION
        and prior["target_sha"]==PRIOR_REV and [r["host"] for r in prior["hosts"]]==list(HOSTS)
        and all(r["registry_count"]==CURRENT_DOCUMENT_COUNT for r in prior["hosts"]),"prior receipt identity differs")
    guard();version=active();req(version==latest()==PRIOR_VERSION,"active Worker anchor differs")
    module=verify_module(details(version),version,prior["runtime_module_sha256"])
    req(module==prior["runtime_module_sha256"],"active Worker module differs")
    q=query();req(isinstance(q,list) and len(q)==1,"one exact active D1 row required")
    row=q[0];req(row["revision"]==PRIOR_REV and row["snapshot_sha256"]==PRIOR_SNAPSHOT and row["document_count"]==CURRENT_DOCUMENT_COUNT
        and sha(row["canonical_json"].encode()+b"\0"+row["slalom_json"].encode())==PRIOR_SNAPSHOT,"raw D1 anchor differs")
    rc=index(parse(row["canonical_json"].encode())["documents"]);rs=index(parse(row["slalom_json"].encode())["rows"])
    paths=("/api/release","/api/registry","/data/documents-2026.json","/data/justice-slalom.json")
    pairs=parallel(lambda t:public(t[0],t[1],version)[0],[(h,p) for h in HOSTS for p in paths])
    req(pairs[:4]==pairs[4:],"public hosts differ")
    release,api_body,canonical_body,slalom_body=pairs[:4]
    req(parse(release)=={"version":version,"runtime_revision":PRIOR_REV,"runtime_snapshot_sha256":PRIOR_SNAPSHOT,"scope":"d1-authoritative"}
        and sha(api_body)==API_SHA and sha(canonical_body)==CANONICAL_SHA and sha(slalom_body)==SLALOM_SHA,"public prior differs")
    c=index(parse(canonical_body)["documents"]);a=index(parse(api_body)["documents"]);s=index(parse(slalom_body)["rows"])
    req(len(c)==len(a)==len(rc)==CURRENT_DOCUMENT_COUNT and set(c)==set(a)==set(rc) and len(s)==CURRENT_SLALOM_COUNT,"current row coverage differs")
    history=verify_history(api,raw)
    source_aggregate=raw("project-memory/documents-2026.json",AUDIT_SOURCE)
    req(sha(source_aggregate)==SOURCE_REGISTRY_SHA,"historic source registry digest differs")
    source_registry=index(parse(source_aggregate)["documents"])
    source_paths={rc[k]["public"]["source_manifest"] for k in picks}
    req(len(source_paths)==15 and all(SOURCE_MANIFEST_PATH.fullmatch(p) for p in source_paths),"source supplement inventory differs")
    manifest_paths=source_paths|{REDACTION_MANIFEST}
    source_bytes=dict(zip(sorted(manifest_paths),parallel(lambda path:raw(path,AUDIT_SOURCE),sorted(manifest_paths))))
    oldtree,newtree,currenttree=[tree(r) for r in (FROZEN,BASELINE,PRIOR_REV)]
    git_registry=blob("data/documents-2026.json",currenttree)
    req(sha(git_registry)==CURRENT_GIT_REGISTRY_SHA,"current Git registry body differs")
    g=index(parse(git_registry)["documents"])
    req(len(g)==CURRENT_DOCUMENT_COUNT and set(g)==set(rc),"current public Git registry differs")
    req(blob("data/documents-2026.json",currenttree)==blob("web/data/documents-2026.json",currenttree),"Git registry aliases differ")
    def one(r):
        k,path,old,new=r["id"],r["path"],r["old_sha256"],r["new_sha256"]
        p=rc[k]["public"];req(p==c[k]["public"] and p.get("pdf")==path and p.get("sha256")==old
            and a[k]["pdf"]=="/"+path and a[k]["sha256"]==a[k]["registry_sha256"]==old
            and p.get("verification_status")==r["public_copy_status"]
            and p.get("source_original_sha256")==r.get("source_original_sha256")
            and {**p,"sha256":new}==g[k]["public"],"raw/public/Git identity or provenance differs")
        sids=sorted(r["affected_slalom_rows"])
        req(sids==sorted(k0 for k0,v in s.items() if v["document_id"]==k)==sorted(k0 for k0,v in rs.items() if v["document_id"]==k),"Slalom exact scope differs")
        req(all(s[x]["pdf"]==rs[x]["pdf"]==path and s[x]["pdf_sha256"]==rs[x]["pdf_sha256"]==old for x in sids),"Slalom stale SHA differs")
        oldbytes=blob(path,oldtree);newbytes=blob(path,newtree)
        req(oldbytes.startswith(b"%PDF-") and sha(oldbytes)==old and git_oid(oldbytes)==r["historical_frozen_git_blob_sha1"]
            and newbytes.startswith(b"%PDF-") and sha(newbytes)==new and git_oid(newbytes)==r["audited_git_blob_sha1"]
            and blob("web/"+path,newtree)==newbytes and blob(path,currenttree)==newbytes and blob("web/"+path,currenttree)==newbytes,
            "immutable Git PDF identity differs")
        for host in HOSTS:
            body,_=public(host,"/"+path,version)
            req(body.startswith(b"%PDF-") and sha(body)==new,"actual public PDF differs")
        source_proof=source_manifest_proof(p,k,source_registry,lambda path:source_bytes[path])
        # No raw file/content, private health/contact, or original reconstruction.
        return {"source_proof":source_proof,"id":k,"path":path,"old_sha256":old,"new_sha256":new,"source_original_sha256":p.get("source_original_sha256"),
                "verification_status":p["verification_status"],"source_manifest":p.get("source_manifest"),
                "public_copy_manifest":p.get("public_copy_manifest"),"historical_git_old":r["historical_frozen_git_blob_sha1"],
                "historical_git_new":r["audited_git_blob_sha1"],"affected_slalom_rows":sids,"hosts_verified":list(HOSTS),
                "private_policy_provenance_re_attestation":"PENDING"}
    proofs=parallel(one,list(picks.values()))
    guard();req(active()==latest()==version and query()==q,"provider/D1 moved during protected review")
    for host in HOSTS:req(public(host,"/api/release",version)[0]==release,"public anchor moved")
    return {"status":"a10_readonly_exact_sha_evidence_verified","production_authority":False,"release":parse(release),
        "review_ledger_sha256":REVIEW_SHA,"prior_receipt_sha256":PRIOR_RECEIPT_SHA,"history":history,
        "public_hashes":{"canonical":CANONICAL_SHA,"api":API_SHA,"slalom":SLALOM_SHA},"changed_scope":{"canonical":21,"api":42,"slalom":3},
        "document_count":CURRENT_DOCUMENT_COUNT,"r2_writes":0,"pdf_writes":0,"private_policy_provenance_receipt_issued":False,"records":proofs}

def run(*, checkout,config,wrangler,output):
    env=os.environ
    req(env.get("GITHUB_ACTIONS")=="true" and env.get("GITHUB_REPOSITORY")==REPO and env.get("GITHUB_REF")=="refs/heads/main"
        and env.get("GITHUB_EVENT_NAME")=="workflow_dispatch" and env.get("GITHUB_JOB")=="a10-readonly-review"
        and env.get("PUBLISH_OPERATION")=="public_copy_sha_review_readonly" and env.get("AUTH_SHA")==env.get("GITHUB_SHA")
        and env.get("PRIOR_RECEIPT_RUN")==str(PRIOR_RUN) and env.get("A10_REVIEW_SHA")==REVIEW_SHA
        and env.get("A10_RECEIPT_SHA")==PRIOR_RECEIPT_SHA,"A10 protected read-only inputs differ")
    req(COMMIT.fullmatch(env["GITHUB_SHA"]),"missing exact source head")
    spec=importlib.util.spec_from_file_location("activation",checkout/"cannainsider3/activate-public-mirror.py")
    m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);sync=m.sync
    def guard():req(sync.branch("main")==env["GITHUB_SHA"],"main moved during protected A10 proof")
    guard()
    source=checkout/SOURCE_PATH
    req(source.is_file() and not source.is_symlink(),"exact immutable source ledger missing")
    ledger=source.read_bytes();scope(ledger)
    prior=sync.receipt_for(PRIOR_RUN,evidence=True).raw
    args=argparse.Namespace(config=config,checkout=checkout,wrangler=wrangler)
    _,_,active,latest,details,query,_,_=m.recipient_provider_inputs(args,guard)
    proof=capture(ledger_raw=ledger,prior_receipt_raw=prior,guard=guard,active=active,latest=latest,details=details,
        verify_module=m.verify_provider_worker_module,query=lambda:query(m.RECIPIENT_D1_READ),public=m.read_public,
        tree=sync.release_tree,blob=sync.git_blob,api=sync.api,raw=sync.raw,parallel=sync.parallel_reads)
    guard()
    req(output.parent.resolve()==Path(env["RUNNER_TEMP"]).resolve() and output.name=="a10-readonly-proof.json"
        and not output.exists() and not output.is_symlink(),"invalid proof destination")
    proof.update(source_sha=env["GITHUB_SHA"],run_id=int(env["GITHUB_RUN_ID"]),run_attempt=int(env["GITHUB_RUN_ATTEMPT"]))
    fd=os.open(output,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    with os.fdopen(fd,"wb") as stream:stream.write(json.dumps(proof,ensure_ascii=False,separators=(",",":")).encode()+b"\n")
    print(json.dumps({"status":proof["status"],"proof_sha256":sha(output.read_bytes()),"production_authority":False}))
