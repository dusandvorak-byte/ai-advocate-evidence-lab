#!/usr/bin/env python3
import base64, json, os, sqlite3, subprocess, tempfile, sys, hashlib
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory() as td:
    root=Path(td); data=root/"web/data"; data.mkdir(parents=True)
    canonical={"documents":[{"id":"doc-test-one","relations":[{"type":"case","id":"case-1"}],"public":{"pdf":"documents/test.pdf","sha256":"a"*64}}]}
    slalom={"schema_version":"1.0","filings":1,"rows":[{"id":"doc-test-one--CZ-TEST","document_id":"doc-test-one"}]}
    canonical["documents"][0]["large"]=("žluťoučký kůň ' ; \n"*25000)
    slalom["rows"][0]["large"]="x"*250000
    (data/"documents-2026.json").write_text(json.dumps(canonical,ensure_ascii=False),encoding="utf-8")
    (data/"justice-slalom.json").write_text(json.dumps(slalom))
    sql=root/"commit.sql"
    env={**os.environ,"D1_RUNTIME_FIXTURE_ROOT":str(root)}
    out=subprocess.check_output([sys.executable,str(ROOT/"cannainsider3/d1-runtime-state.py"),"--revision","1"*40,"--authorization","2"*40,"--manifest-sha256","3"*64,"--output",str(sql)],env=env,text=True)
    plan=json.loads(out); assert plan["document_count"]==1
    db=sqlite3.connect(":memory:"); db.execute("PRAGMA foreign_keys=ON"); db.executescript(sql.read_text(encoding="utf-8"))
    row=db.execute("SELECT revision,authorization_sha,document_count,canonical_json,slalom_json FROM runtime_release").fetchone()
    assert row[:3]==("1"*40,"2"*40,1)
    assert json.loads(row[3])==canonical and json.loads(row[4])==slalom
    assert row[3].encode()==(data/"documents-2026.json").read_bytes()
    assert row[4].encode()==(data/"justice-slalom.json").read_bytes()
    assert db.execute("SELECT count(*) FROM runtime_snapshot_chunks").fetchone()==(0,)
    assert max(len(line.encode()) for line in sql.read_text(encoding="utf-8").splitlines())<64000
    pointer=db.execute("SELECT singleton,revision FROM runtime_pointer").fetchone()
    assert pointer==(1,"1"*40)
    linked=db.execute("SELECT r.revision FROM runtime_pointer p JOIN runtime_release r ON r.revision=p.revision WHERE p.singleton=1").fetchone()
    assert linked==("1"*40,)
    # Resuming cannot replace a committed row or switch the pointer during staging.
    staged=root/"staged.sql"
    subprocess.check_output([sys.executable,str(ROOT/"cannainsider3/d1-runtime-state.py"),"--revision","1"*40,"--authorization","4"*40,"--manifest-sha256","5"*64,"--output",str(staged),"--stage-only"],env=env,text=True)
    db.executescript(staged.read_text(encoding="utf-8"))
    assert db.execute("SELECT authorization_sha,manifest_sha256 FROM runtime_release").fetchone()==("2"*40,"3"*64)
    subprocess.check_output([sys.executable,str(ROOT/"cannainsider3/d1-runtime-state.py"),"--revision","6"*40,"--authorization","4"*40,"--manifest-sha256","5"*64,"--output",str(staged),"--stage-only"],env=env,text=True)
    db.executescript(staged.read_text(encoding="utf-8"))
    assert db.execute("SELECT revision FROM runtime_pointer").fetchone()==("1"*40,)
    assert db.execute("SELECT authorization_sha FROM runtime_release WHERE revision=?",("6"*40,)).fetchone()==("4"*40,)
print("canonical D1 runtime transaction: OK")

# Production-sized regression: a Git target may contain stale historical
# hashes and metadata, while authorization is for exactly four new records.
with tempfile.TemporaryDirectory() as td:
    root=Path(td); data=root/"web/data"; data.mkdir(parents=True)
    rev,auth="a"*40,"b"*40
    old=[{"id":f"doc-regression-{i}","submission_side":"incoming_from_state_or_public_institution",
          "public":{"pdf":f"documents/{i}.pdf","sha256":hashlib.sha256(str(i).encode()).hexdigest()}} for i in range(416)]
    git_old=json.loads(json.dumps(old))
    for row in git_old[:23]: row["public"]["sha256"]="f"*64
    for row in git_old[23:47]: row["publication_origin"]="stale"
    new=[{"id":f"doc-regression-new-{i}","submission_side":"incoming_from_state_or_public_institution",
          "public":{"pdf":f"documents/new-{i}.pdf","sha256":hashlib.sha256(f"new-{i}".encode()).hexdigest()}} for i in range(4)]
    target={"documents":git_old+new}
    live_slalom={"schema_version":"1.0","filings":2,"rows":[
        {"id":"base","document_id":old[0]["id"],"number":2},
        {"id":"projected","document_id":old[1]["id"],"number":1,"projection_only":True}],
        "native_new_rows":0,"projection_new_rows":1,"projection_pending_count":0}
    raw_manifest=json.dumps({"documents":[{"canonical":d} for d in new]}).encode()
    manifest=hashlib.sha256(raw_manifest).hexdigest()
    context={"attempt":{"target_sha":rev,"authorization_sha":auth,"manifest_sha256":manifest},
             "sync_receipt":{"added":[d["id"] for d in new],"pending_activation":[],"status":"staged","live_documents":416},
             "manifest_base64":base64.b64encode(raw_manifest).decode(),"canonical":{"documents":old},
             "unified":{"documents":[{"id":d["id"]} for d in old]},"slalom":live_slalom}
    (data/"documents-2026.json").write_text(json.dumps(target),encoding="utf-8")
    (data/"justice-slalom.json").write_text(json.dumps({"rows":[]}),encoding="utf-8")
    ctx=root/"context.json";ctx.write_text(json.dumps(context),encoding="utf-8")
    sql=root/"stage.sql"
    env={**os.environ,"D1_RUNTIME_FIXTURE_ROOT":str(root)}
    args=[sys.executable,str(ROOT/"cannainsider3/d1-runtime-state.py"),"--revision",rev,"--authorization",auth,
          "--manifest-sha256",manifest,"--output",str(sql),"--stage-only"]
    def build(extra=()):
        return json.loads(subprocess.check_output([*args,*extra],env=env,text=True))
    stale=build(); stale_sql=sql.read_text(encoding="utf-8")
    repaired=build(["--activation-context",str(ctx),"--replace-unpublished"]); repair_sql=sql.read_text(encoding="utf-8")
    assert repaired["document_count"]==420 and stale["snapshot_sha256"]!=repaired["snapshot_sha256"]
    db=sqlite3.connect(":memory:");db.executescript(stale_sql)
    db.execute("INSERT INTO runtime_pointer VALUES(1,?)",(rev,))
    db.executescript(repair_sql)
    assert db.execute("SELECT snapshot_sha256 FROM runtime_release").fetchone()==(stale["snapshot_sha256"],)
    assert db.execute("SELECT count(*) FROM runtime_superseded_release").fetchone()==(0,)
    db.execute("DELETE FROM runtime_pointer")
    db.executescript(repair_sql);db.executescript(repair_sql)
    row=db.execute("SELECT snapshot_sha256,canonical_json,slalom_json FROM runtime_release").fetchone()
    assert row[0]==repaired["snapshot_sha256"] and json.loads(row[1])["documents"][:416]==old
    assert json.loads(row[1])["documents"][416:]==[{**d,"publication_origin":"legacy_verified_publication"} for d in new]
    assert json.loads(row[2])["rows"]==live_slalom["rows"][:1]
    assert db.execute("SELECT snapshot_sha256 FROM runtime_superseded_release").fetchone()==(stale["snapshot_sha256"],)
    assert db.execute("SELECT count(*) FROM runtime_pointer").fetchone()==(0,)
    # Foreign staged rows cannot be rewritten.
    db=sqlite3.connect(":memory:");db.executescript(stale_sql)
    db.execute("UPDATE runtime_release SET authorization_sha=?",("c"*40,))
    db.executescript(repair_sql)
    assert db.execute("SELECT authorization_sha,snapshot_sha256 FROM runtime_release").fetchone()==("c"*40,stale["snapshot_sha256"])
    context["sync_receipt"]["added"].pop();ctx.write_text(json.dumps(context),encoding="utf-8")
    result=subprocess.run([*args,"--activation-context",str(ctx)],env=env,capture_output=True)
    assert result.returncode!=0
print("production-sized live baseline regression: OK")
