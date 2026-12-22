"""Existing protected audit lane: exactly 15 web payload paths, no PDF rebuild."""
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

def build_verified_package(repo,scope,prior_read):
    """Pure scoped adapter: checked proposed immutable blobs equal fresh projection."""
    reviewed={p:(repo/"web"/p).read_bytes() for p in payload.PATHS}
    prior={p:prior_read(p) for p in payload.HTML_PATHS}
    pin_root=repo/payload.GIT_PREFIX
    files=list(pin_root.rglob("*"))
    if (pin_root.is_symlink() or any(p.is_symlink() for p in files) or
        {p.relative_to(pin_root).as_posix() for p in files if not p.is_dir()}!=set(payload.PATHS)):
        raise ValueError("pinned editorial directory must contain exactly the 15 reviewed blobs")
    pinned={p:(pin_root/p).read_bytes() for p in payload.PATHS}
    hashes=lambda rows:{p:payload.digest(b) for p,b in rows.items()}
    new=payload.design_only_projection(reviewed,hashes(reviewed),prior,hashes(prior))
    if pinned!=new:
        raise ValueError("pinned editorial Git payload differs from the independent live projection")
    if (any(x not in new["explorer/index.html"] for x in (b'href="../brand.css"',b"language-menu.css",b"auto-translate.js"))
          or "Neveřejný náhled".encode() in new["explorer/index.html"]):
        raise ValueError("shared stylesheet or public Explorer labeling not reviewed")
    raw=io.BytesIO()
    with zipfile.ZipFile(raw,"w",compression=zipfile.ZIP_STORED) as z:
        def add(name,b):
            i=zipfile.ZipInfo(name,date_time=(1980,1,1,0,0,0));i.external_attr=0o100644<<16
            z.writestr(i,b)
        add(payload.MARKER,(scope+"\n").encode())
        for p in payload.PATHS:
            for a in ("","web/"):add(payload.PREFIX+a+p,pinned[p])
    body=raw.getvalue()
    payload.verify_artifact(body,scope,payload.digest(body),payload.PATHS)
    return body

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
    receipt=sync.receipt_for(args.prior_receipt_run)
    anchor=receipt["runtime_version"]
    def identity():
        r=[json.loads(activation.read_public(h,"/api/release",anchor)[0]) for h in sync.HOSTS]
        if len(r)!=2 or r[0]!=r[1] or r[0].get("version")!=anchor or r[0].get("runtime_revision")!=receipt["target_sha"]:
            raise ValueError("editorial frozen production anchor differs")
    def prior(p):
        r=[activation.read_public(h,"/snapshot/"+p,anchor)[0] for h in sync.HOSTS]
        if len(r)!=2 or r[0]!=r[1]:raise ValueError("snapshot bytes differ across both hosts")
        return r[0]
    identity(); data=build_verified_package(repo,scope,prior); identity()
    with args.output.open("xb") as f:f.write(data)
    proof={"source_sha":scope,"prior_worker_version":anchor,"prior_release_sha":receipt["target_sha"],
           "prior_receipt_run":args.prior_receipt_run,"payload_sha256":payload.digest(data)}
    with args.proof.open("x",encoding="utf-8") as f:json.dump(proof,f,separators=(",",":"),sort_keys=True)
    print("verified_editorial_scope",len(payload.PATHS),payload.digest(data))

if __name__=="__main__":main()
