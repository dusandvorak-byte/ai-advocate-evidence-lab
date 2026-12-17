#!/usr/bin/env python3
import json, os, sqlite3, subprocess, tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory() as td:
    root=Path(td); data=root/"web/data"; data.mkdir(parents=True)
    canonical={"documents":[{"id":"doc-test-one","relations":[{"type":"case","id":"case-1"}],"public":{"pdf":"documents/test.pdf","sha256":"a"*64}}]}
    slalom={"schema_version":"1.0","filings":1,"rows":[{"id":"doc-test-one--CZ-TEST","document_id":"doc-test-one"}]}
    (data/"documents-2026.json").write_text(json.dumps(canonical))
    (data/"justice-slalom.json").write_text(json.dumps(slalom))
    sql=root/"commit.sql"
    env={**os.environ,"D1_RUNTIME_FIXTURE_ROOT":str(root)}
    out=subprocess.check_output(["python3",str(ROOT/"cannainsider3/d1-runtime-state.py"),"--revision","1"*40,"--authorization","2"*40,"--manifest-sha256","3"*64,"--output",str(sql)],env=env,text=True)
    plan=json.loads(out); assert plan["document_count"]==1
    db=sqlite3.connect(":memory:"); db.execute("PRAGMA foreign_keys=ON"); db.executescript(sql.read_text())
    row=db.execute("SELECT revision,authorization_sha,document_count,canonical_json,slalom_json FROM runtime_release").fetchone()
    assert row[:3]==("1"*40,"2"*40,1)
    assert json.loads(row[3])==canonical and json.loads(row[4])==slalom
    pointer=db.execute("SELECT singleton,revision FROM runtime_pointer").fetchone()
    assert pointer==(1,"1"*40)
    linked=db.execute("SELECT r.revision FROM runtime_pointer p JOIN runtime_release r ON r.revision=p.revision WHERE p.singleton=1").fetchone()
    assert linked==("1"*40,)
    # Resuming cannot replace a committed row or switch the pointer during staging.
    staged=root/"staged.sql"
    subprocess.check_output(["python3",str(ROOT/"cannainsider3/d1-runtime-state.py"),"--revision","1"*40,"--authorization","4"*40,"--manifest-sha256","5"*64,"--output",str(staged),"--stage-only"],env=env,text=True)
    db.executescript(staged.read_text())
    assert db.execute("SELECT authorization_sha,manifest_sha256 FROM runtime_release").fetchone()==("2"*40,"3"*64)
    subprocess.check_output(["python3",str(ROOT/"cannainsider3/d1-runtime-state.py"),"--revision","6"*40,"--authorization","4"*40,"--manifest-sha256","5"*64,"--output",str(staged),"--stage-only"],env=env,text=True)
    db.executescript(staged.read_text())
    assert db.execute("SELECT revision FROM runtime_pointer").fetchone()==("1"*40,)
    assert db.execute("SELECT authorization_sha FROM runtime_release WHERE revision=?",("6"*40,)).fetchone()==("4"*40,)
print("canonical D1 runtime transaction: OK")
