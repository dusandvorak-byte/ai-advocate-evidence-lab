"""Private queues for the existing CannaInsider Publisher, never a deployment API.

Two independent inventories; all unreviewed materials remain private.
Use the existing authenticated publication mechanism for each reviewed batch.
"""
from pathlib import Path
import argparse
import collections
import csv
import hashlib
import json
import re
import sys
import os

ROOT=Path(__file__).resolve().parents[1]
FIVE={
 "doc-cz-2026-12-11-os-pro-3104-nutna-obhajoba",
 "doc-cz-2026-12-11-os-pro-3106-nutna-obhajoba",
 "doc-cz-2026-12-09-mk-78516-sdeleni",
 "doc-cz-2026-12-02-cak-0014-vyzva",
 "doc-cz-2026-11-29-soudy-cak-dukazni-dodatek"}
HEX=re.compile(r"[a-f0-9]{64}")

def require(ok,msg):
    if not ok:raise ValueError(msg)

def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))

def private_dir(path):
    path=Path(path).expanduser().resolve()
    require(not path.is_relative_to(ROOT),"queue must be outside repository")
    require(not any((p/".git").exists() for p in (path,*path.parents)),
            "queue must be outside all Git worktrees")
    path.mkdir(parents=True,exist_ok=True)
    return path

def digest(path):
    with Path(path).open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()

def write_new(path,value):
    # Exclusive creation; a second initialization never erases decisions.
    with path.open("x",encoding="utf-8") as f:
        json.dump(value,f,ensure_ascii=False,indent=2);f.write("\n")

def init_new(directory,inventory,registry):
    directory=private_dir(directory)
    source=load(inventory)
    live=load(registry)
    byid={d["id"]:d for d in live["documents"]}
    require(len(byid)==len(live["documents"]),"duplicate live registry ID")
    published={d.get("public",{}).get(k) for d in byid.values()
               for k in ("sha256","source_original_sha256")}
    rows=[];seen=set()
    for item in source["items"]:
        sha=item["sha256"]
        require(isinstance(sha,str) and HEX.fullmatch(sha) and sha not in seen,"inventory digest identity")
        seen.add(sha)
        prior=item.get("public_registry_id")
        if sha in published or prior in byid:
            status="already_registered_or_related"
        elif "hold" in item.get("status","") or "scope_review_private" in item.get("status",""):
            status="held_review"
        else:
            status="pending_private_review"
        rows.append({"key":sha,"state":status,"source":item,
                     "exact_publication_authorized":False})
    value={"schema_version":1,"lane":"new","source_inventory_sha256":digest(inventory),
           "registry_sha256":digest(registry),"items":rows}
    write_new(directory/"new.json",value)
    return value

def init_repair(directory,audit_csv,index_path,registry):
    directory=private_dir(directory)
    live=load(registry);byid={d["id"]:d for d in live["documents"]}
    require(len(byid)==len(live["documents"]),"duplicate live registry ID")
    sources=load(index_path)["matches"]
    groups=collections.defaultdict(list)
    with Path(audit_csv).open(encoding="utf-8-sig",newline="") as f:
        for x in csv.DictReader(f,delimiter=";"):
            if x["id"]:groups[x["id"]].append(x)
    rows=[]
    for key,versions in groups.items():
        doc=byid.get(key);pub=(doc or {}).get("public") or {}
        match=[v for v in versions if v["sha256_verejne"]==pub.get("sha256")]
        orig=pub.get("source_original_sha256")
        candidates=[]
        if isinstance(orig,str) and HEX.fullmatch(orig):
            for source in sources.get(orig,[]):
                path=Path(source["path"])
                if path.is_file() and digest(path)==orig:
                    candidates=[{"path":str(path),"sha256":orig,"size":path.stat().st_size}];break
        state=("held_owner_keep_existing" if key in FIVE else
               "stale_or_missing_registry" if len(match)!=1 else
               "missing_exact_original" if not candidates else "pending_private_review")
        rows.append({"key":key,"state":state,"expected_public_sha256":pub.get("sha256"),
                     "public_path":pub.get("pdf"),"source_original_sha256":orig,
                     "candidate_originals":candidates,"audit_versions":versions,
                     "exact_publication_authorized":False})
    value={"schema_version":1,"lane":"repair","source_audit_sha256":digest(audit_csv),
           "registry_sha256":digest(registry),"items":rows}
    write_new(directory/"repair.json",value)
    return value

def counts(value):
    return {"lane":value["lane"],"total":len(value["items"]),
            "states":dict(collections.Counter(x["state"] for x in value["items"])),
            "publication_authorized":sum(x.get("exact_publication_authorized") is True for x in value["items"])}

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--queue-dir",required=True)
    sub=p.add_subparsers(dest="command",required=True)
    a=sub.add_parser("init-new");a.add_argument("--inventory",required=True);a.add_argument("--registry",required=True)
    a=sub.add_parser("init-repair");a.add_argument("--audit",required=True);a.add_argument("--index",required=True);a.add_argument("--registry",required=True)
    a=sub.add_parser("status");a.add_argument("lane",choices=["new","repair","both"])
    x=p.parse_args(argv);d=private_dir(x.queue_dir)
    if x.command=="init-new":result=[counts(init_new(d,x.inventory,x.registry))]
    elif x.command=="init-repair":result=[counts(init_repair(d,x.audit,x.index,x.registry))]
    else:result=[counts(load(d/(lane+".json"))) if (d/(lane+".json")).is_file() else {"lane":lane,"state":"not_initialized"} for lane in (["new","repair"] if x.lane=="both" else [x.lane])]
    print(json.dumps(result,ensure_ascii=True))

if __name__=="__main__":main()

