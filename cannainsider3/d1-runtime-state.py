#!/usr/bin/env python3
"""Build the atomic canonical D1 runtime-state transaction for one public revision."""
import argparse, hashlib, json, os, re, subprocess
from pathlib import Path
SHA=re.compile(r"^[0-9a-f]{40}$"); HEX=re.compile(r"^[0-9a-f]{64}$")
FILES={"canonical":"web/data/documents-2026.json","slalom":"web/data/justice-slalom.json"}
def blob(repo,ref,path):
    fixture=os.environ.get("D1_RUNTIME_FIXTURE_ROOT")
    if fixture:
        b=(Path(fixture)/path).read_bytes()
        if len(b)>16*1024*1024: raise ValueError("runtime snapshot component too large")
        json.loads(b); return b
    name=os.environ.get("GITHUB_REPOSITORY")
    if not name: raise ValueError("missing GitHub repository identity")
    b=subprocess.check_output(["gh","api","-H","Accept: application/vnd.github.raw+json",f"repos/{name}/contents/{path}?ref={ref}"])
    if len(b)>16*1024*1024: raise ValueError("runtime snapshot component too large")
    json.loads(b); return b
def sqlq(s): return "'" + s.replace("'","''") + "'"
def main():
    p=argparse.ArgumentParser(); p.add_argument("--repo",type=Path,default=Path("."))
    p.add_argument("--revision",required=True); p.add_argument("--authorization",required=True)
    p.add_argument("--manifest-sha256",required=True); p.add_argument("--output",type=Path,required=True)
    p.add_argument("--stage-only",action="store_true",help="insert immutable snapshot without changing runtime pointer")
    a=p.parse_args()
    if not SHA.fullmatch(a.revision) or not SHA.fullmatch(a.authorization) or not HEX.fullmatch(a.manifest_sha256):
        raise ValueError("invalid release identity")
    parts={k:blob(a.repo,a.revision,v) for k,v in FILES.items()}
    canonical=json.loads(parts["canonical"]); slalom=json.loads(parts["slalom"])
    ids=[d["id"] for d in canonical.get("documents",[])]
    if len(ids)!=len(set(ids)): raise ValueError("canonical identity mismatch")
    if not isinstance(slalom.get("rows"),list): raise ValueError("Slalom relation snapshot invalid")
    digest=hashlib.sha256(parts["canonical"]+b"\0"+parts["slalom"]).hexdigest()
    values=[a.revision,a.authorization,a.manifest_sha256,digest,str(len(ids))]
    sql="""CREATE TABLE IF NOT EXISTS runtime_release (
 revision TEXT PRIMARY KEY CHECK(length(revision)=40),
 authorization_sha TEXT NOT NULL CHECK(length(authorization_sha)=40),
 manifest_sha256 TEXT NOT NULL CHECK(length(manifest_sha256)=64),
 snapshot_sha256 TEXT NOT NULL CHECK(length(snapshot_sha256)=64),
 canonical_json TEXT NOT NULL,
 slalom_json TEXT NOT NULL,
 document_count INTEGER NOT NULL CHECK(document_count>=0),
 committed_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS runtime_pointer (
 singleton INTEGER PRIMARY KEY CHECK(singleton=1),
 revision TEXT NOT NULL REFERENCES runtime_release(revision)
);
CREATE TABLE IF NOT EXISTS runtime_snapshot_chunks (
 revision TEXT NOT NULL, component TEXT NOT NULL, ordinal INTEGER NOT NULL,
 payload TEXT NOT NULL, PRIMARY KEY(revision,component,ordinal)
);
"""
    revision=sqlq(a.revision)
    statements=[f"DELETE FROM runtime_snapshot_chunks WHERE revision={revision};"]
    for component, raw in parts.items():
        content=raw.decode("utf-8")
        for ordinal, offset in enumerate(range(0,len(content),8000)):
            chunk=sqlq(content[offset:offset+8000])
            statements.append(f"INSERT INTO runtime_snapshot_chunks VALUES({revision},{sqlq(component)},{ordinal},{chunk});")
    def assembled(component):
        return f"(SELECT group_concat(payload,'') FROM (SELECT payload FROM runtime_snapshot_chunks WHERE revision={revision} AND component={sqlq(component)} ORDER BY ordinal))"
    fields=",".join(sqlq(x) for x in values[:4])
    statements.append(f"INSERT INTO runtime_release(revision,authorization_sha,manifest_sha256,snapshot_sha256,canonical_json,slalom_json,document_count) VALUES({fields},{assembled('canonical')},{assembled('slalom')},{values[4]}) ON CONFLICT(revision) DO NOTHING;")
    statements.append(f"DELETE FROM runtime_snapshot_chunks WHERE revision={revision};")
    if not a.stage_only:
        statements.append(f"INSERT INTO runtime_pointer(singleton,revision) SELECT 1,revision FROM runtime_release WHERE revision={revision} AND authorization_sha={sqlq(a.authorization)} AND manifest_sha256={sqlq(a.manifest_sha256)} AND snapshot_sha256={sqlq(digest)} ON CONFLICT(singleton) DO UPDATE SET revision=excluded.revision;")
    if any(len(statement.encode("utf-8"))>64000 for statement in statements):
        raise ValueError("D1 SQL statement exceeds conservative byte budget")
    sql+="\n".join(statements)+"\n"
    a.output.write_text(sql,encoding="utf-8")
    print(json.dumps({"revision":a.revision,"snapshot_sha256":digest,"document_count":len(ids)},separators=(",",":")))
if __name__=="__main__": main()
