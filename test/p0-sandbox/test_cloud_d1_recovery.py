import hashlib
import importlib
import json
import os
import sys
from pathlib import Path

ACCOUNT = "0f0e5d2092a89be0ef3bf82c1f2b62bb"
DB = "bbc6c667-7a03-4c22-a0e9-95b18cab9f7d"
WORKER = "ci-p0-test-59efe3e-b79c62"
ANCHOR = "544b5f01-421e-4f33-81ed-d75b4337a8fb"

PRIOR = "1" * 40
TARGET = "2" * 40

root = Path(__file__).resolve().parents[2]
source = root / "cannainsider3/activate-public-mirror.py"

assert hashlib.sha256(source.read_bytes()).hexdigest() == "7bcd9f5eeb14435654471b6b56d6afb7380b65db8e0790071d388dbc2110ac9e"

sys.path.insert(0, str(source.parent))
a = importlib.import_module("activate-public-mirror")

token = os.environ["CLOUDFLARE_D1_API_TOKEN"]
worker_token = os.environ["CLOUDFLARE_SANDBOX_API_TOKEN"]

a.WORKER = WORKER

def active():
    path = f"/accounts/{ACCOUNT}/workers/scripts/{WORKER}/deployments"
    rows = a.cf_read(ACCOUNT, worker_token, path)["deployments"]
    return a.parse_active(rows[0])

def query(sql):
    return a.cf_d1_query(ACCOUNT, token, DB, sql)

def pointer():
    return query("SELECT revision FROM runtime_pointer WHERE singleton=1")

assert active() == ANCHOR, "Unexpected sandbox Worker"
assert pointer() == [{"revision": PRIOR}], "Unexpected sandbox D1 baseline"

# Never reuse a real production revision.
# All writes are confined to the pinned sandbox database.
assert query("SELECT revision FROM runtime_release WHERE revision='"+TARGET+"'") == []

try:
    query(
        "INSERT INTO runtime_release "
        "(revision, authorization_sha, manifest_sha256, snapshot_sha256, "
        "canonical_json, slalom_json, document_count) "
        "SELECT '"+TARGET+"', authorization_sha, manifest_sha256, "
        "snapshot_sha256, canonical_json, slalom_json, document_count "
        "FROM runtime_release WHERE revision='"+PRIOR+"';"
    )

    assert query("SELECT revision FROM runtime_release WHERE revision='"+TARGET+"'") == [{"revision": TARGET}]

    query(a.resume_pointer_sql(PRIOR, TARGET))
    assert pointer() == [{"revision": TARGET}]

    try:
        a.restore_interrupted_pointer(
            query, active, PRIOR, TARGET,
            "00000000-0000-4000-8000-000000000001"
        )
    except ValueError as exc:
        assert "foreign Worker version" in str(exc)
    else:
        raise AssertionError("Foreign Worker was not rejected")

    assert pointer() == [{"revision": TARGET}]

    assert a.restore_interrupted_pointer(
        query, active, PRIOR, TARGET, ANCHOR
    ) is True

    assert pointer() == [{"revision": PRIOR}]

    assert a.restore_interrupted_pointer(
        query, active, PRIOR, TARGET, ANCHOR
    ) is True

finally:
    if active() == ANCHOR and pointer() == [{"revision": TARGET}]:
        a.restore_interrupted_pointer(
            query, active, PRIOR, TARGET, ANCHOR
        )

    if active() == ANCHOR and pointer() == [{"revision": PRIOR}]:
        query("DELETE FROM runtime_release WHERE revision='"+TARGET+"';")

assert active() == ANCHOR
assert pointer() == [{"revision": PRIOR}]
assert query("SELECT revision FROM runtime_release WHERE revision='"+TARGET+"'") == []

print(json.dumps({
    "status": "isolated_d1_recovery_verified",
    "foreign_worker_rejected": True,
    "pointer_restored": True,
    "idempotent_recovery": True,
    "production_writes": 0
}))
