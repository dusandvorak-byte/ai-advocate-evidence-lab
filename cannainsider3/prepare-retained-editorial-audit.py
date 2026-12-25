"""Existing protected audit lane: exactly 15 web payload paths or the fixed V9 cover successor, no PDF rebuild."""
import argparse
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import zipfile

sys.dont_write_bytecode=True

HERE=Path(__file__).resolve().parent
def module(name,filename):
    spec=importlib.util.spec_from_file_location(name,HERE/filename)
    out=importlib.util.module_from_spec(spec);spec.loader.exec_module(out);return out
payload=module("editorial_payload","editorial-retained-payload.py")
activation=module("activation","activate-public-mirror.py")
successor=module("editorial_successor","editorial-retained-successor.py")

def build_verified_package(repo,scope,prior_read,*,successor_payload=None):
    """Pure scoped adapter: checked proposed immutable blobs equal fresh projection."""
    paths=payload.inventory(successor_payload if successor_payload is not None else payload.PATHS)
    reviewed={p:(repo/"web"/p).read_bytes() for p in paths}
    pin_root=repo/payload.GIT_PREFIX
    files=list(pin_root.rglob("*"))
    if (pin_root.is_symlink() or any(p.is_symlink() for p in files) or
        {p.relative_to(pin_root).as_posix() for p in files if not p.is_dir()}!=set(paths)):
        raise ValueError("pinned editorial directory must contain exactly the 15 reviewed blobs")
    pinned={p:(pin_root/p).read_bytes() for p in paths}
    hashes=lambda rows:{p:payload.digest(b) for p,b in rows.items()}
    if successor_payload is None:
        prior={p:prior_read(p) for p in payload.HTML_PATHS}
        new=payload.design_only_projection(reviewed,hashes(reviewed),prior,hashes(prior))
    else:new=successor_payload
    if pinned!=new:
        raise ValueError("pinned editorial Git payload differs from the independent live projection")
    if (any(x not in new["explorer/index.html"] for x in (b'href="../brand.css"',b"language-menu.css",b"auto-translate.js"))
          or "Neveřejný náhled".encode() in new["explorer/index.html"]):
        raise ValueError("shared stylesheet or public Explorer labeling not reviewed")
    raw=io.BytesIO()
    with zipfile.ZipFile(raw,"w",compression=zipfile.ZIP_STORED) as z:
        def add(name,b):
            i=zipfile.ZipInfo(name,date_time=(1980,1,1,0,0,0));i.external_attr=0o100644<<16
            # A35 is a new schema: deterministic compression affects only its
            # sealed package bytes, never limits or legacy receipt reproduction.
            if payload.A35_PATH in paths:i.compress_type=zipfile.ZIP_DEFLATED
            z.writestr(i,b,compresslevel=9 if payload.A35_PATH in paths else None)
        add(payload.MARKER,(scope+"\n").encode())
        for p in paths:
            for a in ("","web/"):add(payload.PREFIX+a+p,pinned[p])
    body=raw.getvalue()
    payload.verify_artifact(body,scope,payload.digest(body),paths)
    return body

def make_catalog_successor(receipt,read_previous,read_old_catalog,read_source,read_pin,git_file,*,extension=None,replacement=False):
    old=(receipt.get("editorial_overlay") or {})
    extension=extension or payload.CATALOG_PATH
    if extension not in (payload.A35_PATH,payload.CATALOG_PATH):
        raise ValueError("unapproved retained extension")
    old_paths=payload.inventory(old.get("files",{}))
    if replacement:
        if extension!=payload.CATALOG_PATH or set(old_paths)!=set(payload.SITE_SEARCH_PATHS):
            raise ValueError("DIA catalog requires exact retained 20-path predecessor")
        prior_sha=payload.CATALOG_SHA256
    else:
        if payload.COVER_PATH not in old_paths or extension in old_paths:
            raise ValueError("exact prior editorial inventory required before enrollment")
        prior_sha=(payload.A35_PRIOR_SHA256 if extension==payload.A35_PATH else payload.CATALOG_PRIOR_SHA256)
    if payload.digest(read_old_catalog())!=prior_sha:
        raise ValueError("exact prior shared asset bytes differ")
    out={}
    for path in old_paths:
        d=old["files"][path]
        raw=read_previous(path)
        retained=git_file(payload.GIT_PREFIX+path,old["payload_source_sha"],d["git_blob"])
        if (len(raw)!=d["size"] or payload.digest(raw)!=d["sha256"]
                or raw!=retained or (not (replacement and path==extension) and raw!=read_pin(path))):
            raise ValueError("catalog-only predecessor asset differs "+path)
        if replacement and path==extension and payload.digest(raw)!=payload.CATALOG_SHA256:
            raise ValueError("DIA catalog predecessor receipt bytes differ")
        out[path]=raw
    path=extension
    raw=read_source(path)
    if raw!=read_pin(path):raise ValueError("extension source and immutable pin differ")
    payload.text_or_cover(path,raw)
    if extension==payload.CATALOG_PATH and payload.digest(raw)!=(payload.CATALOG_DIA_SHA256 if replacement else payload.CATALOG_SHA256):
        raise ValueError("catalog successor does not match exact authorized version")
    out[path]=raw
    return out

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--prior-receipt-run",type=int,required=True)
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--proof",type=Path,required=True)
    args=parser.parse_args()
    sync=activation.sync
    scope=os.environ.get("GITHUB_SHA","")
    repo=HERE.parent
    if not (os.environ.get("GITHUB_ACTIONS")=="true" and os.environ.get("GITHUB_REF")=="refs/heads/main"
            and os.environ.get("GITHUB_EVENT_NAME")=="workflow_dispatch"
            and os.environ.get("GITHUB_REPOSITORY")==sync.REPO and sync.COMMIT.fullmatch(scope)
            and subprocess.check_output(["git","-C",str(repo),"rev-parse","HEAD"],text=True).strip()==scope
            and not subprocess.check_output(["git","-C",str(repo),"status","--porcelain"],text=True)):
        raise ValueError("editorial artifact requires exact clean protected workflow source")
    intent_path=repo/successor.INTENT
    intent=None
    receipt_bytes=None
    if intent_path.exists() or intent_path.is_symlink():
        if intent_path.is_symlink():raise ValueError("successor intent is not a regular Git blob")
        raw=intent_path.read_bytes()
        if not 0<len(raw)<=successor.MAX_COVER_INTENT:raise ValueError("invalid bounded successor intent size")
        item=json.loads(raw,object_pairs_hook=activation.sync.capsule_contract.unique)
        intent=successor.verify_source_delta(repo,item["base_sha"],scope)
        if args.prior_receipt_run!=intent["prior_receipt_run"]:
            raise ValueError("editorial successor prior receipt run differs from reviewed intent")
        evidence=sync.receipt_for(args.prior_receipt_run,evidence=True)
        receipt_bytes=evidence.raw
        receipt=json.loads(receipt_bytes)
    else:receipt=sync.receipt_for(args.prior_receipt_run)
    anchor=receipt["runtime_version"]
    final_search=intent is not None and intent["schema"]==successor.FINAL_SEARCH_SCHEMA
    r498_ui=intent is not None and intent["schema"]==successor.R498_UI_SCHEMA
    r498_p2_ui=intent is not None and intent["schema"]==successor.R498_P2_UI_SCHEMA
    out01=intent is not None and intent["schema"]==successor.OUT01_SCHEMA
    final_contract=successor.final_search_contract() if final_search else successor.r498_ui_contract() if r498_ui else successor.r498_p2_ui_contract() if r498_p2_ui else successor.out01_contract() if out01 else None
    if out01:
        final_contract.require_protected_bound()
        final_contract.authenticate_prior_builder(sync,evidence,receipt)
    if r498_ui:final_contract.authenticate_data_proof(sync,base_sha=intent["base_sha"])
    final_anchor=(final_contract.receipt_anchor(intent,receipt,receipt_bytes,authenticated_run=evidence.run_id) if final_contract is not None else None)
    def identity():
        r=[json.loads(activation.read_public(h,"/api/release",anchor)[0]) for h in sync.HOSTS]
        if len(r)!=2 or r[0]!=r[1] or r[0].get("version")!=anchor or r[0].get("runtime_revision")!=receipt["target_sha"]:
            raise ValueError("editorial frozen production anchor differs")
        if final_contract is not None:
            for release in r:final_contract.verify_release(final_anchor,release,intent)
    def prior(p):
        r=[activation.read_public(h,"/snapshot/"+p,anchor)[0] for h in sync.HOSTS]
        if len(r)!=2 or r[0]!=r[1]:raise ValueError("snapshot bytes differ across both hosts")
        return r[0]
    identity()
    if final_contract is not None:
        pairs=[(h,k,path) for h in sync.HOSTS for k,path in final_contract.PUBLIC_PATHS.items()]
        reads=sync.parallel_reads(lambda pair:activation.read_public(pair[0],pair[2],anchor)[0],pairs,workers=4)
        seen={h:{} for h in sync.HOSTS}
        for (h,k,_),raw in zip(pairs,reads):seen[h][k]=raw
        final_contract.verify_public(final_anchor,seen)
        if out01:out01_public=seen[sync.HOSTS[0]]
        if r498_p2_ui:
            sys.path.insert(0,str(repo/"ops/release-pipeline"))
            import publisher_r498_citations_review as citation
            import publisher_r498_p2_combined as combined
            manifest=sync.prior_manifest_bytes(args.prior_receipt_run,receipt,None)
            ledger=sync.raw(citation.LEDGER_PATH,scope)
            if ledger!=(repo/citation.LEDGER_PATH).read_bytes():raise ValueError("P2 exact ledger source differs")
            expected=citation.review(receipt_bytes,seen,manifest,ledger)
            combined.verify_public_review(sync,intent["public_transport"],expected,source=intent["base_sha"])
            hydrated_before=seen[sync.HOSTS[0]]
            hydrated_target,_=citation.project(hydrated_before["canonical"],manifest,ledger)
    if intent is None:data=build_verified_package(repo,scope,prior)
    elif intent["schema"] in successor.EXACT_EXTENSION_PATHS:
        extension=successor.EXACT_EXTENSION_PATHS[intent["schema"]]
        path="/"+extension
        def prior_extension():
            if extension==payload.CATALOG_PATH:
                reads=[activation.read_recipient_public(host,path) for host in sync.HOSTS]
                if any(version!=anchor for _,version in reads):raise ValueError("prior catalog version differs")
                bodies=[raw for raw,_ in reads]
            else:
                bodies=[activation.read_public(h,path,anchor)[0] for h in sync.HOSTS]
            if bodies[0]!=bodies[1]:raise ValueError("prior shared asset differs across hosts")
            return bodies[0]
        projected=make_catalog_successor(receipt,prior,prior_extension,
            lambda p:(repo/"web"/p).read_bytes(),lambda p:(repo/payload.GIT_PREFIX/p).read_bytes(),activation.git_file,
            extension=extension,replacement=intent["schema"]==successor.CATALOG_DIA_SCHEMA)
        data=build_verified_package(repo,scope,prior,successor_payload=projected)
    else:
        def read_endpoint(pair):return activation.read_public(pair[0],"/snapshot/"+pair[1],anchor)[0]
        prior_paths=payload.inventory(receipt["editorial_overlay"]["files"])
        paths=(prior_paths if set(prior_paths).intersection((payload.CATALOG_PATH,payload.A35_PATH)) else
               payload.COVER_PATHS if intent["schema"]==successor.COVER_SCHEMA else payload.PATHS)
        if intent["schema"]==successor.HOME_LAYOUT_SCHEMA:
            paths=payload.HOME_LAYOUT_PATHS
        if intent["schema"] in (successor.FINAL_SEARCH_SCHEMA,successor.R498_UI_SCHEMA,successor.R498_P2_UI_SCHEMA):
            paths=payload.SITE_SEARCH_PATHS
        pairs=[(h,p) for h in sync.HOSTS for p in prior_paths]
        seen=dict(zip(pairs,sync.parallel_reads(read_endpoint,pairs,workers=4)))
        def checked(p):
            x,y=(seen[h,p] for h in sync.HOSTS)
            if x!=y:raise ValueError("successor snapshot bytes differ across both hosts "+p)
            return x
        projected=successor.projection(paths,intent,receipt,receipt_bytes,checked,
            lambda p:(repo/payload.GIT_PREFIX/p).read_bytes(),lambda p:(repo/"web"/p).read_bytes(),activation.git_file,
            read_base_source=lambda p:successor.read_blob(repo,intent["base_sha"],"web/"+p),authenticated_receipt_run=evidence.run_id if final_contract is not None else None)
        if out01:
            homes={p:{"source":(successor.read_blob(repo,intent["base_sha"],"web/"+p),(repo/"web"/p).read_bytes()),"payload":(checked(p),projected[p])} for p in final_contract.HOMES}
            out01_hydrated=final_contract.hydration_replay(canonical=out01_public["canonical"],registry=out01_public["registry"],institutions=out01_public["institutions"],homes=homes,immutable_reader=activation.git_file)
        if r498_p2_ui:
            homes={p:{"source":(successor.read_blob(repo,intent["base_sha"],"web/"+p),(repo/"web"/p).read_bytes()),"payload":(checked(p),projected[p])} for p in final_contract.HOMES}
            hydrated_count=final_contract.hydration_replay(canonical=hydrated_before["canonical"],target=hydrated_target,registry=hydrated_before["registry"],institutions=hydrated_before["institutions"],homes=homes,immutable_reader=activation.git_file)
        data=build_verified_package(repo,scope,prior,successor_payload=projected)
    identity()
    with args.output.open("xb") as f:f.write(data)
    proof={"source_sha":scope,"prior_worker_version":anchor,"prior_release_sha":receipt["target_sha"],
           "prior_receipt_run":args.prior_receipt_run,"payload_sha256":payload.digest(data)}
    if final_contract is not None:proof.update(final_anchor)
    if r498_ui:final_contract.verify_audit_proof(proof,scope,payload.digest(data))
    if r498_p2_ui:
        proof.update(hydration_replay_count=hydrated_count,text_bytes=2095031)
        final_contract.verify_audit_proof(proof,scope,payload.digest(data),intent["public_transport"])
    if out01:
        proof.update(out01_part_count=6,out01_logical_rows=final_contract.PINS["logical_rows"],out01_hydration_replay_count=out01_hydrated,text_bytes=final_contract.PINS["text_bytes"])
        final_contract.verify_audit_proof(proof,scope,payload.digest(data),final_anchor)
    with args.proof.open("x",encoding="utf-8") as f:json.dump(proof,f,separators=(",",":"),sort_keys=True)
    print("verified_editorial_scope",len(projected) if intent is not None else len(payload.PATHS),payload.digest(data))

if __name__=="__main__":main()
