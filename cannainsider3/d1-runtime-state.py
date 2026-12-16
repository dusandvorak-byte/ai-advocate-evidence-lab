#!/usr/bin/env python3
"""Build an atomic D1 runtime-state transaction from one exact public revision.

Git is release/source evidence only. After this transaction commits, the active D1 row
is the canonical runtime metadata/relations snapshot consumed by the Worker.
"""
import argparse, hashlib, json, re, subprocess, tempfile
from pathlib import Path

SHA=re.compile(r"^[0-9a-f]{40}$")
HEX=re.compile(r"^[0-9a-f]{64}$")
FILES={
 "canonical":"web/data/documents-2026.json",
 "registry":"web/data/unified-registry.json",
 "slalom":"web/data/justice-slalom.json",
}
def run(*a): return subprocess.check_output(a)
def blob(repo,ref,path):
    b=run("git","-C",str(repo),"show",f"{ref}:{path}")
    if len(b)>16*1024*1024: raise ValueError("runtime snapshot component too large")
    json.loads(b)
    return b
def sqlq(s): return "'" + s.replace("'","''") + "'"
def main():
    p=argparse.ArgumentParser()
    p.add_argument("--repo",type=Path,default=Path("."))
    p.add_argument("--revision",required=True)
    p.add_argument("--authorization",required=True)
    p.add_argument("--manifest-sha256",required=True)
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    if not SHA.fullmatch(a.revision) or not SHA.fullmatch(a.authorization) or not HEX.fullmatch(a.manifest_sha256):
        raise ValueError("invalid release identity")
    parts={k:blob(a.repo,a.revision,v) for k,v in FILES.items()}
    canonical=json.loads(parts["canonical"]); registry=json.loads(parts["registry"]); slalom=json.loads(parts["slalom"])
    ids=[d["id"] for d in canonical.get("documents",[])]
    rids=[d["id"] for d in registry.get("documents",[])]
    if len(ids)!=len(set(ids)) or set(ids)!=set(rids): raise ValueError("canonical/registry identity mismatch")
    if registry.get("counts",{}).get("total")!=len(ids): raise ValueError("registry count mismatch")
    digest=hashlib.sha256(b"\0".join(parts[k] for k in ("canonical","registry","slalom"))).hexdigest()
    values=[a.revision,a.authorization,a.manifest_sha256,digest,*[parts[k].decode() for k in ("canonical","registry","slalom")],str(len(ids))]
    sql="""BEGIN IMMEDIATE;
CREATE TABLE IF NOT EXISTS runtime_release (
 revision TEXT PRIMARY KEY CHECK(length(revision)=40),
 authorization_sha TEXT NOT NULL CHECK(length(authorization_sha)=40),
 manifest_sha256 TEXT NOT NULL CHECK(length(manifest_sha256)=64),
 snapshot_sha256 TEXT NOT NULL CHECK(length(snapshot_sha256)=64),
 canonical_json TEXT NOT NULL,
 registry_json TEXT NOT NULL,
 slalom_json TEXT NOT NULL,
 document_count INTEGER NOT NULL CHECK(document_count>=0),
 active INTEGER NOT NULL DEFAULT 0 CHECK(active IN (0,1)),
 committed_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE UNIQUE INDEX IF NOT EXISTS runtime_release_one_active ON runtime_release(active) WHERE active=1;
UPDATE runtime_release SET active=0 WHERE active=1;
INSERT INTO runtime_release(revision,authorization_sha,manifest_sha256,snapshot_sha256,canonical_json,registry_json,slalom_json,document_count,active)
VALUES(%s,%s,%s,%s,%s,%s,%s,%s,1)
ON CONFLICT(revision) DO UPDATE SET
 authorization_sha=excluded.authorization_sha, manifest_sha256=excluded.manifest_sha256,
 snapshot_sha256=excluded.snapshot_sha256, canonical_json=excluded.canonical_json,
 registry_json=excluded.registry_json, slalom_json=excluded.slalom_json,
 document_count=excluded.document_count, active=1;
COMMIT;
""" % tuple(sqlq(x) if i<7 else x for i,x in enumerate(values))
    a.output.write_text(sql,encoding="utf-8")
    print(json.dumps({"revision":a.revision,"snapshot_sha256":digest,"document_count":len(ids)},separators=(",",":")))
if __name__=="__main__": main()
