"""Select a completed exact-SHA audit once, with no polling.

A successful trusted completion triggers read-only preflight. Publication
requires the existing single-file authorization commit immediately after
the audited source, whether approval arrives before or after completion.
Never execute artifact content or authorize a different commit.
"""
import json
import os
from pathlib import Path
import subprocess
import sys
from completion_identity import REPO, WORKFLOW, SHA

ROOT = Path(__file__).resolve().parents[2]
AUTH = ".release/evidence-lab-publication-authorization.json"
EVENTS = ("push", "workflow_dispatch")

def require(ok, message):
    if not ok:
        raise ValueError(message)

def git(*args):
    return subprocess.check_output(["git", "-C", str(ROOT), *args], text=True, timeout=30).strip()

def api(path):
    return json.loads(subprocess.check_output(["gh", "api", f"repos/{REPO}/{path}"], timeout=30))

def main_sha():
    sha = api("git/ref/heads/main")["object"]["sha"]
    require(isinstance(sha, str) and SHA.fullmatch(sha), "invalid current main")
    return sha

def authorization(head, parents, changed, data):
    if changed != [AUTH]:
        return None
    require(len(parents) == 1 and SHA.fullmatch(parents[0]) and parents[0] != head,
            "authorization must be a one-parent commit")
    require(type(data.get("schema_version")) is int and data["schema_version"] == 1
            and data.get("authorization_scope") == "publish-evidence-lab-gh-pages"
            and data.get("authorized") is True
            and data.get("authorized_target_sha") == parents[0],
            "invalid exact-parent publication authorization")
    return parents[0]

def trusted_run(run, target):
    require(isinstance(run,dict) and type(run.get("id")) is int and run["id"] > 0
            and type(run.get("run_attempt")) is int and run["run_attempt"] > 0
            and run.get("head_sha") == target and run.get("head_branch") == "main"
            and run.get("path") == WORKFLOW and run.get("event") in EVENTS
            and (run.get("repository") or {}).get("full_name") == REPO
            and (run.get("head_repository") or {}).get("full_name") == REPO,
            "untrusted audit run identity")
    return run

def select_run(event_run, actual, latest, target):
    """No fallback to old successful runs while a newer audit is pending."""
    trusted_run(latest,target)
    if event_run is not None:
        trusted_run(event_run,target)
        trusted_run(actual,target)
        require(event_run.get("status") == "completed" and event_run.get("conclusion") == "success",
                "completion event is not successful")
        require(actual["id"] == event_run["id"] and actual["run_attempt"] == event_run["run_attempt"],
                "completion event/API identity mismatch")
        if (latest["id"],latest["run_attempt"]) != (actual["id"],actual["run_attempt"]):
            return None
        require(actual.get("status") == "completed" and actual.get("conclusion") == "success",
                "completed audit is no longer successful")
    if latest.get("status") != "completed":
        return None
    require(latest.get("conclusion") == "success", "latest exact-SHA audit failed")
    return latest["id"]

def latest_run(target):
    listing = api(f"actions/workflows/trusted-pdf-shard-diagnostic.yml/runs?branch=main&head_sha={target}&per_page=100")
    runs = listing["workflow_runs"]
    require(type(listing["total_count"]) is int and listing["total_count"] <= 100
            and listing["total_count"] == len(runs), "ambiguous audit listing")
    if not runs:
        return None
    # Reject unexpected workflow or repository entries, not just wrong SHA.
    for run in runs:
        trusted_run(run,target)
    return max(runs,key=lambda r:(r["created_at"],r["id"]))

def emit(mode, target="", run_id=None, auth=""):
    with Path(os.environ["GITHUB_ENV"]).open("a",encoding="utf-8") as out:
        for key,value in (("RELEASE_MODE",mode),("AUDIT_TARGET_SHA",target),
                          ("DIAGNOSTIC_RUN_ID",str(run_id) if run_id else ""),
                          ("AUTHORIZED_TARGET_SHA",target if mode=="publish" else ""),
                          ("RELEASE_AUTH_SHA",auth)):
            out.write(f"{key}={value}\n")
    print(json.dumps({"event":"release-completion-selection","mode":mode,
                      "audit_target":target,"audit_run_id":run_id}),flush=True)

def main(purpose):
    require(purpose in ("validate","publish"), "invalid consumer")
    event_name=os.environ.get("GITHUB_EVENT_NAME")
    require(os.environ.get("GITHUB_ACTIONS")=="true" and
            os.environ.get("GITHUB_REPOSITORY")==REPO and
            os.environ.get("GITHUB_REF")=="refs/heads/main" and
            event_name in ("push","workflow_run"), "untrusted release context")
    event=json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text())
    head=git("rev-parse","HEAD")
    require(SHA.fullmatch(head) and head==os.environ.get("GITHUB_SHA"),"checkout not exact event SHA")
    if main_sha()!=head:
        emit("skip")
        return
    parents=git("show","-s","--format=%P",head).split()
    changed=git("diff","--name-only",parents[0],head).splitlines() if parents else []
    target=authorization(head,parents,changed,
                         json.loads((ROOT/AUTH).read_text()) if changed==[AUTH] else {})
    if event_name=="push":
        require(purpose=="publish", "only publisher accepts authorization push")
        # A push touching the file plus unrelated paths is not authorization.
        if target is None:
            emit("skip")
            return
        require(event.get("ref")=="refs/heads/main" and event.get("after")==head
                and event.get("before")==target, "authorization push lineage mismatch")
        event_run=None
    else:
        event_run=event["workflow_run"]
        audit_source=target or head
        if event_run.get("head_sha")!=audit_source:
            emit("skip")
            return
        trusted_run(event_run,audit_source)
        require(event_run.get("status")=="completed" and event_run.get("conclusion")=="success",
                "non-successful completion")
        if purpose=="publish" and target is None:
            emit("skip")
            return
    audit_target=target or head
    latest=latest_run(audit_target)
    if latest is None:
        require(event_run is None,"completion absent from authenticated audit listing")
        emit("skip")
        return
    # A pending approval push exits immediately; completion supplies the
    # other trigger. No sleep, dispatch loop, or runner held idle.
    actual=api(f"actions/runs/{event_run['id'] if event_run is not None else latest['id']}")
    if event_run is None:
        trusted_run(actual,audit_target)
        require(actual["id"]==latest["id"] and actual["run_attempt"]==latest["run_attempt"],
                "audit run API identity mismatch")
        if latest.get("status")!="completed" or actual.get("status")!="completed":
            emit("skip")
            return
        require(actual.get("conclusion")=="success", "audit API conclusion is not successful")
    selected=select_run(event_run,actual,latest,audit_target)
    if selected is None or main_sha()!=head:
        emit("skip")
        return
    emit("publish" if purpose=="publish" else "preflight",audit_target,selected,head if target else "")

if __name__=="__main__":
    require(len(sys.argv)==2,"usage: select_release.py validate|publish")
    main(sys.argv[1])
