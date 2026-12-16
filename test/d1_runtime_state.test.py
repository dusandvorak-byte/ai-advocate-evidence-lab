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
    def plan_release(revision="1"*40, authorization="2"*40, manifest="3"*64):
        out=subprocess.check_output(["python3",str(ROOT/"cannainsider3/d1-runtime-state.py"),"--revision",revision,"--authorization",authorization,"--manifest-sha256",manifest,"--output",str(sql)],env=env,text=True)
        return json.loads(out),sql.read_text()
    plan,first_sql=plan_release()
    assert plan["document_count"]==1
    db=sqlite3.connect(":memory:"); db.execute("PRAGMA foreign_keys=ON"); db.executescript(first_sql)
    row=db.execute("SELECT revision,authorization_sha,document_count,canonical_json,slalom_json FROM runtime_release").fetchone()
    assert row[:3]==("1"*40,"2"*40,1)
    assert json.loads(row[3])==canonical and json.loads(row[4])==slalom
    pointer=db.execute("SELECT singleton,revision FROM runtime_pointer").fetchone()
    assert pointer==(1,"1"*40)
    linked=db.execute("SELECT r.revision FROM runtime_pointer p JOIN runtime_release r ON r.revision=p.revision WHERE p.singleton=1").fetchone()
    assert linked==("1"*40,)
    def release_rows():
        return db.execute("SELECT * FROM runtime_release ORDER BY revision").fetchall()
    def active_revision():
        return db.execute("SELECT revision FROM runtime_pointer WHERE singleton=1").fetchone()[0]
    db.execute("UPDATE runtime_release SET committed_at='2000-01-01 00:00:00'")
    db.commit()
    first=release_rows()
    db.executescript(first_sql)
    assert release_rows()==first and active_revision()=="1"*40, "exact replay changed persisted state"
    _,next_sql=plan_release(revision="4"*40)
    db.executescript(next_sql)
    baseline=release_rows()
    assert len(baseline)==2 and active_revision()=="4"*40
    def reject_conflict(statement):
        try:
            db.executescript(statement)
        except sqlite3.IntegrityError:
            pass
        else:
            raise AssertionError("conflicting replay accepted for an existing revision")
        assert release_rows()==baseline, "rejected replay modified immutable release"
        assert active_revision()=="4"*40, "rejected replay moved runtime pointer"
    reject_conflict(plan_release(authorization="5"*40)[1])
    reject_conflict(plan_release(manifest="6"*64)[1])
    (data/"documents-2026.json").write_text(json.dumps({"documents":canonical["documents"]+[{"id":"doc-test-two"}]}))
    reject_conflict(plan_release()[1])
    (data/"documents-2026.json").write_text(json.dumps(canonical))
    (data/"justice-slalom.json").write_text(json.dumps({"rows":[]}))
    reject_conflict(plan_release()[1])
    # Explicit exact replay of the retained version must still support rollback.
    db.executescript(first_sql)
    assert active_revision()=="1"*40 and release_rows()==baseline
print("canonical D1 runtime transaction: OK (initial, exact replay, new release, 4 rejected conflicts, exact rollback)")
