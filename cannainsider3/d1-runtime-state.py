#!/usr/bin/env python3
"""Build the atomic canonical D1 runtime-state transaction for one public revision."""
import argparse, base64, hashlib, importlib.util, json, os, re, subprocess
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
def append_live_snapshot(target, context, revision, authorization, manifest_sha):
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
    require(receipt["status"]=="staged" and len(ids)==len(set(ids)) and ids
            and set(api)==set(live) and set(new)==set(live)|set(ids)
            and not set(live)&set(ids),"runtime append identity")
    require(receipt["live_documents"]==len(live),"runtime baseline count")
    manifest=json.loads(raw)["documents"]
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
    if "live_projection" in baseline:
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
def recipient_stage_sql(parts, revision, authorization, manifest_sha, prior_revision, prior_snapshot, document_count):
    """Chunked immutable stage. A stale pointer or existing revision writes no chunks."""
    def q(s):return sqlq(s)
    r=q(revision); old=q(prior_revision); snap=q(prior_snapshot)
    snapshot=digest(parts["canonical"],parts["slalom"])
    anchored=f"EXISTS (SELECT 1 FROM runtime_pointer p JOIN runtime_release a ON a.revision=p.revision WHERE p.singleton=1 AND p.revision={old} AND a.snapshot_sha256={snap})"
    absent=f"NOT EXISTS (SELECT 1 FROM runtime_release WHERE revision={r})"
    eligible=f"{anchored} AND {absent}"
    statements=[f"DELETE FROM runtime_snapshot_chunks WHERE revision={r} AND {eligible};"]
    for component,raw in parts.items():
        content=raw.decode("utf-8")
        for ordinal,offset in enumerate(range(0,len(content),8000)):
            chunk=q(content[offset:offset+8000])
            statements.append(f"INSERT INTO runtime_snapshot_chunks SELECT {r},{q(component)},{ordinal},{chunk} WHERE {eligible};")
    def assembled(component):
        return f"(SELECT group_concat(payload,'') FROM (SELECT payload FROM runtime_snapshot_chunks WHERE revision={r} AND component={q(component)} ORDER BY ordinal))"
    a=q(authorization); m=q(manifest_sha); target=q(snapshot)
    statements.append(f"INSERT INTO runtime_release(revision,authorization_sha,manifest_sha256,snapshot_sha256,canonical_json,slalom_json,document_count) SELECT {r},{a},{m},{target},{assembled('canonical')},{assembled('slalom')},{document_count} WHERE {eligible} ON CONFLICT(revision) DO NOTHING;")
    exact=f"EXISTS (SELECT 1 FROM runtime_release WHERE revision={r} AND authorization_sha={a} AND manifest_sha256={m} AND snapshot_sha256={target} AND document_count={document_count})"
    statements.append(f"DELETE FROM runtime_snapshot_chunks WHERE revision={r} AND {anchored} AND {exact};")
    require(all(len(s.encode("utf-8"))<=64000 for s in statements),"recipient D1 SQL statement too large")
    return "\n".join(statements)+"\n",snapshot

def recipient_pointer_sql(prior, target, *, rollback=False):
    """Emit exact D1 CAS for the existing serialized Publisher pointer step."""
    fields={"revision","authorization_sha","manifest_sha256","snapshot_sha256","document_count"}
    for row in (prior,target):
        require(isinstance(row,dict) and set(row)==fields
                and all(SHA.fullmatch(row[k] or "") for k in ("revision","authorization_sha"))
                and all(HEX.fullmatch(row[k] or "") for k in ("manifest_sha256","snapshot_sha256"))
                and type(row["document_count"]) is int and row["document_count"]>0,
                "invalid exact recipient pointer proof")
    require(prior["revision"]!=target["revision"] and prior["snapshot_sha256"]!=target["snapshot_sha256"]
            and prior["document_count"]==target["document_count"], "not a metadata-only D1 transition")
    before,after=(target,prior) if rollback else (prior,target)
    def lookup(row):
        return "EXISTS (SELECT 1 FROM runtime_release WHERE "+" AND ".join(
            k+"="+sqlq(row[k]) for k in ("revision","authorization_sha","manifest_sha256","snapshot_sha256"))+            " AND document_count="+str(row["document_count"])+")"
    return ("UPDATE runtime_pointer SET revision="+sqlq(after["revision"])+
            " WHERE singleton=1 AND revision="+sqlq(before["revision"])+
            " AND "+lookup(before)+" AND "+lookup(after)+";")


def recipient_correction_stage(args, context_path, context_sha, capsule_path, auth_path, *, date_ledger_raw=None):
    """Prepare existing D1 writer input only; trusted workflow checks artifact identity."""
    require(args.stage_only and not args.replace_unpublished and not args.activation_context,
            "recipient correction requires immutable stage-only")
    require(HEX.fullmatch(context_sha or ""), "invalid recipient context SHA-256")
    raw=context_path.read_bytes()
    require(len(raw)<=32*1024*1024 and hashlib.sha256(raw).hexdigest()==context_sha,
            "recipient context hash or size differs")
    root=Path(__file__).resolve().parents[1]
    spec=importlib.util.spec_from_file_location("recipient_capsule",root/"ops/release-pipeline/publisher_capsule.py")
    contract=importlib.util.module_from_spec(spec);spec.loader.exec_module(contract)
    context=json.loads(raw,object_pairs_hook=contract.unique)
    fields={"prior_revision","prior_worker_version","prior_snapshot_sha256",
                           "prior_document_count","registry_sha256","prior_runtime_module_sha256",
                           "target_revision","authorization_commit","capsule_sha256","manifest_sha256",
                           "canonical_json","slalom_json","prior_public_canonical_json","institution_ids"}
    require(set(context)==fields or (context.get("date_review_sha256")==contract.DATE_REVIEW_SHA256 and set(context)==fields|{"prior_public_registry_json","date_review_sha256"}),
            "unexpected metadata staging context")
    cap_bytes=capsule_path.read_bytes()
    typed=contract.parse(cap_bytes)
    if "date_corrections" in typed and date_ledger_raw is None:
        # Protected source ref already sealed by the capsule and this exact
        # durable context; never fetch a user-supplied arbitrary path.
        require(context.get("date_review_sha256")==contract.DATE_REVIEW_SHA256
                and SHA.fullmatch(typed.get("source_sha") or ""), "date stage source context missing")
        date_ledger_raw=contract.date_ledger_from_inventory(blob(args.repo,typed["source_sha"],contract.DATE_SOURCE_PATH),typed)
    cap=contract.verify_capsule(cap_bytes,auth_path.read_bytes(),date_ledger_raw=date_ledger_raw)
    date_mode="date_corrections" in cap
    if date_mode:
        require(context.get("date_review_sha256")==cap["date_corrections"]["publication_review_sha256"]
                and hashlib.sha256(context.get("prior_public_registry_json","").encode()).hexdigest()==context["registry_sha256"],
                "date ledger or prior transport context differs")
    require((date_mode or "recipient_corrections" in cap) and context["authorization_commit"]==args.authorization
            and context["target_revision"]==args.revision and context["manifest_sha256"]==args.manifest_sha256
            and context["capsule_sha256"]==contract.digest(cap_bytes)
            and context["prior_revision"]==cap["prior_release_sha"]!=args.revision
            and context["prior_worker_version"]==cap["prior_worker_version"]
            and all(HEX.fullmatch(context[k] or "") for k in ("prior_snapshot_sha256","registry_sha256","prior_runtime_module_sha256")),
            "recipient staging does not match authenticated capsule or predecessor")
    prior_c=context["canonical_json"].encode(); prior_s=context["slalom_json"].encode()
    require(digest(prior_c,prior_s)==context["prior_snapshot_sha256"],"prior D1 committed snapshot hash differs")
    old=json.loads(prior_c,object_pairs_hook=contract.unique);slalom=json.loads(prior_s,object_pairs_hook=contract.unique)
    n=context["prior_document_count"]
    require(type(n) is int and n>0 and len(by_id(old))==n and isinstance(slalom.get("rows"),list),
            "prior D1 snapshot shape differs")
    git_old=blob(args.repo,context["prior_revision"],"data/documents-2026.json")
    git_old_alias=blob(args.repo,context["prior_revision"],"web/data/documents-2026.json")
    target=blob(args.repo,args.revision,"data/documents-2026.json")
    mirror=blob(args.repo,args.revision,"web/data/documents-2026.json")
    require(git_old==git_old_alias and target==mirror,"protected canonical registry aliases differ")
    old_git_registry=json.loads(git_old,object_pairs_hook=contract.unique)
    target_registry=json.loads(target,object_pairs_hook=contract.unique)
    institutions=context["institution_ids"]
    require(isinstance(institutions,list) and all(isinstance(x,str) for x in institutions)
            and len(set(institutions))==len(institutions),"invalid authenticated institution set")
    contract.verify_metadata_correction(cap,old_git_registry,target_registry,set(institutions))
    corrected_d1=contract.metadata_corrected_registry(cap,old,set(institutions))
    parts={"canonical":encode(corrected_d1),"slalom":prior_s}
    sql,after=recipient_stage_sql(parts,args.revision,args.authorization,args.manifest_sha256,
                                 context["prior_revision"],context["prior_snapshot_sha256"],n)
    args.output.write_text(sql,encoding="utf-8")
    print(json.dumps({"status":"date_metadata_stage_prepared" if date_mode else "recipient_metadata_stage_prepared","revision":args.revision,"prior_revision":context["prior_revision"],
         "snapshot_sha256":after,"prior_snapshot_sha256":context["prior_snapshot_sha256"],"document_count":n,
         "changed_metadata_records":len(contract.metadata_changes(cap)),"changed_documents":0,"r2_writes":0},separators=(",",":")))


def main():
    p=argparse.ArgumentParser(); p.add_argument("--repo",type=Path,default=Path("."))
    p.add_argument("--revision",required=True); p.add_argument("--authorization",required=True)
    p.add_argument("--manifest-sha256",required=True); p.add_argument("--output",type=Path,required=True)
    p.add_argument("--stage-only",action="store_true",help="insert immutable snapshot without changing runtime pointer")
    p.add_argument("--activation-context",type=Path,help="verified pre-switch public snapshot and exact manifest")
    p.add_argument("--replace-unpublished",action="store_true",help="archive and replace only the exact old, inactive Git-derived attempt")
    p.add_argument("--recipient-correction-context",type=Path)
    p.add_argument("--recipient-correction-context-sha256")
    p.add_argument("--recipient-correction-capsule",type=Path)
    p.add_argument("--recipient-correction-authorization",type=Path)
    a=p.parse_args()
    if not SHA.fullmatch(a.revision) or not SHA.fullmatch(a.authorization) or not HEX.fullmatch(a.manifest_sha256):
        raise ValueError("invalid release identity")
    recipient=(a.recipient_correction_context,a.recipient_correction_context_sha256,
               a.recipient_correction_capsule,a.recipient_correction_authorization)
    if any(v is not None for v in recipient):
        require(all(v is not None for v in recipient),"incomplete recipient staging inputs")
        return recipient_correction_stage(a,*recipient)
    parts={k:blob(a.repo,a.revision,v) for k,v in FILES.items()}
    old_digest=digest(parts["canonical"],parts["slalom"])
    require(not a.replace_unpublished or (a.stage_only and a.activation_context),"replacement requires an exact recovery context and stage-only")
    if a.activation_context:
        canonical,slalom=append_live_snapshot(json.loads(parts["canonical"]),json.loads(a.activation_context.read_bytes()),
                                             a.revision,a.authorization,a.manifest_sha256)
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
