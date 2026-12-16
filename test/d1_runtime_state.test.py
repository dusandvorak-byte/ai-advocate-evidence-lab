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
    db=sqlite3.connect(":memory:"); db.executescript(sql.read_text())
    row=db.execute("SELECT revision,authorization_sha,document_count,active,canonical_json,slalom_json FROM runtime_release").fetchone()
    assert row[:4]==("1"*40,"2"*40,1,1)
    assert json.loads(row[4])==canonical and json.loads(row[5])==slalom
print("canonical D1 runtime transaction: OK")
