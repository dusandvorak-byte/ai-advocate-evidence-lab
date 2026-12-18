#!/usr/bin/env python3
"""Build the atomic canonical D1 runtime-state transaction for one public revision."""
import argparse, base64, hashlib, json, os, re, subprocess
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
def require(ok,message):
    if not ok: raise ValueError(message)
def digest(canonical,slalom): return hashlib.sha256(canonical+b"\0"+slalom).hexdigest()
def encode(value): return json.dumps(value,ensure_ascii=False,separators=(",",":")).encode()
def by_id(registry):
    rows=registry["documents"]; indexed={row["id"]:row for row in rows}
    require(len(rows)==len(indexed),"duplicate registry identity")
    return indexed
def append_live_snapshot(target, context, revision, authorization, manifest_sha, *, web_only=False):
    """Keep the authenticated public projection; use Git only for the authorized delta.

    The historical Git snapshot can intentionally differ from deployed archive
    metadata. An append must never retrospectively repair the archive.
    """
    a=context["attempt"]; receipt=context["sync_receipt"]
    require(a["target_sha"]==revision and a["authorization_sha"]==authorization
            and a["manifest_sha256"]==manifest_sha,"runtime context identity")
    raw=base64.b64decode(context["manifest_base64"],validate=True)
    require(hashlib.sha256(raw).hexdigest()==manifest_sha,"runtime manifest identity")
    baseline=context["canonical"]; live=by_id(baseline); api=by_id(context["unified"]); new=by_id(target)
    ids=receipt["added"]+receipt["pending_activation"]
    require(receipt["status"]=="staged" and len(ids)==len(set(ids)) and (not ids if web_only else bool(ids))
            and set(api)==set(live) and set(new)==set(live)|set(ids)
            and not set(live)&set(ids),"runtime append identity")
    require(receipt["live_documents"]==len(live),"runtime baseline count")
    manifest=json.loads(raw)["documents"]
    require(not web_only or not manifest,"web-only manifest must not contain documents")
    approved={m["canonical"]["id"]:m["canonical"] for m in manifest}
    require(len(approved)==len(manifest),"duplicate exact manifest record")
    require(all(new[id]==approved.get(id) for id in ids),"runtime append differs from authorized manifest")
    original_paths={row.get("public",{}).get("pdf") for row in live.values()}
    original_hashes={row.get("public",{}).get("sha256") for row in live.values()}
    for id in ids:
        p=new[id]["public"]
        require(p["pdf"] not in original_paths and p["sha256"] not in original_hashes,"append public identity collision")
        original_paths.add(p["pdf"]); original_hashes.add(p["sha256"])
    documents=baseline["documents"]+[{**new[id],"publication_origin":"legacy_verified_publication"} for id in ids]
    canonical={**baseline,"documents":documents}
    if "live_projection" in baseline and not web_only:
        p=baseline["live_projection"];counts=dict(p["counts"])
        counts["total"]=len(documents)
        for id in ids:
            side=new[id].get("submission_side")
            bucket={"incoming_from_state_or_public_institution":"incoming","outgoing_from_user_or_alliance":"outgoing"}.get(side,"unclassified")
            counts[bucket]+=1
        canonical["live_projection"]={**p,"legacy_public_mirrors":p["legacy_public_mirrors"]+len(ids),"counts":counts}
    # Keep the frozen/native Slalom substrate of the exact old live view.
    # The reviewed Worker deterministically reprojects projection_only rows.
    slalom=context["slalom"]
    rows=slalom["rows"]; base=[r for r in rows if r.get("projection_only") is not True]
    require(len({r["id"] for r in rows})==len(rows) and len({r["document_id"] for r in rows})==slalom["filings"]
            and all(r["document_id"] in live for r in rows),"live Slalom identity")
    require(slalom.get("projection_new_rows",0)==len(rows)-len(base),"live Slalom projection coverage")
    slalom_base={k:v for k,v in slalom.items() if k not in ("projection_new_rows","projection_pending_count")}
    slalom_base.update(rows=base,filings=len({r["document_id"] for r in base}))
    return canonical,slalom_base
def main():
    p=argparse.ArgumentParser(); p.add_argument("--repo",type=Path,default=Path("."))
    p.add_argument("--revision",required=True); p.add_argument("--authorization",required=True)
    p.add_argument("--manifest-sha256",required=True); p.add_argument("--output",type=Path,required=True)
    p.add_argument("--web-only",action="store_true")
    p.add_argument("--stage-only",action="store_true",help="insert immutable snapshot without changing runtime pointer")
    p.add_argument("--activation-context",type=Path,help="verified pre-switch public snapshot and exact manifest")
    p.add_argument("--replace-unpublished",action="store_true",help="archive and replace only the exact old, inactive Git-derived attempt")
    a=p.parse_args()
    if not SHA.fullmatch(a.revision) or not SHA.fullmatch(a.authorization) or not HEX.fullmatch(a.manifest_sha256):
        raise ValueError("invalid release identity")
    parts={k:blob(a.repo,a.revision,v) for k,v in FILES.items()}
    old_digest=digest(parts["canonical"],parts["slalom"])
    require(not a.replace_unpublished or (a.stage_only and a.activation_context),"replacement requires an exact recovery context and stage-only")
    require(not a.web_only or (a.stage_only and a.activation_context),"web-only requires exact staged context")
    if a.activation_context:
        canonical,slalom=append_live_snapshot(json.loads(parts["canonical"]),json.loads(a.activation_context.read_bytes()),
                                             a.revision,a.authorization,a.manifest_sha256,web_only=a.web_only)
        parts={"canonical":encode(canonical),"slalom":encode(slalom)}
    canonical=json.loads(parts["canonical"]); slalom=json.loads(parts["slalom"])
    ids=[d["id"] for d in canonical.get("documents",[])]
    if len(ids)!=len(set(ids)): raise ValueError("canonical identity mismatch")
    if not isinstance(slalom.get("rows"),list): raise ValueError("Slalom relation snapshot invalid")
    snapshot_digest=digest(parts["canonical"],parts["slalom"])
    values=[a.revision,a.authorization,a.manifest_sha256,snapshot_digest,str(len(ids))]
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
    if a.replace_unpublished and old_digest!=snapshot_digest:
        # A failed unactivated release is not a published revision. Preserve its
        # exact old snapshot in an immutable audit table before guarded repair.
        sql+="CREATE TABLE IF NOT EXISTS runtime_superseded_release (revision TEXT NOT NULL, authorization_sha TEXT NOT NULL, manifest_sha256 TEXT NOT NULL, snapshot_sha256 TEXT NOT NULL, canonical_json TEXT NOT NULL, slalom_json TEXT NOT NULL, document_count INTEGER NOT NULL, committed_at TEXT NOT NULL, PRIMARY KEY(revision,snapshot_sha256));\n"
        match=f"revision={revision} AND authorization_sha={sqlq(a.authorization)} AND manifest_sha256={sqlq(a.manifest_sha256)} AND snapshot_sha256={sqlq(old_digest)} AND NOT EXISTS (SELECT 1 FROM runtime_pointer WHERE revision={revision})"
        statements.append(f"INSERT INTO runtime_superseded_release SELECT revision,authorization_sha,manifest_sha256,snapshot_sha256,canonical_json,slalom_json,document_count,committed_at FROM runtime_release WHERE {match} ON CONFLICT(revision,snapshot_sha256) DO NOTHING;")
        statements.append(f"UPDATE runtime_release SET snapshot_sha256={sqlq(snapshot_digest)},canonical_json={assembled('canonical')},slalom_json={assembled('slalom')},document_count={values[4]} WHERE {match} AND EXISTS (SELECT 1 FROM runtime_superseded_release WHERE revision={revision} AND snapshot_sha256={sqlq(old_digest)});")
    statements.append(f"DELETE FROM runtime_snapshot_chunks WHERE revision={revision};")
    if not a.stage_only:
        statements.append(f"INSERT INTO runtime_pointer(singleton,revision) SELECT 1,revision FROM runtime_release WHERE revision={revision} AND authorization_sha={sqlq(a.authorization)} AND manifest_sha256={sqlq(a.manifest_sha256)} AND snapshot_sha256={sqlq(snapshot_digest)} ON CONFLICT(singleton) DO UPDATE SET revision=excluded.revision;")
    if any(len(statement.encode("utf-8"))>64000 for statement in statements):
        raise ValueError("D1 SQL statement exceeds conservative byte budget")
    sql+="\n".join(statements)+"\n"
    a.output.write_text(sql,encoding="utf-8")
    print(json.dumps({"revision":a.revision,"snapshot_sha256":snapshot_digest,"document_count":len(ids)},separators=(",",":")))
if __name__=="__main__": main()
