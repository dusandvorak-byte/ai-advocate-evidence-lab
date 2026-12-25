"""Bounded restore of authenticated machine facts across runner contexts.
No changes to audit identities, scanner, PDF bytes, or publication authorization.
"""
import hmac
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
from pdf_audit_incremental import (trusted_origin, private_store, derived_key, api,
    successful_prior, unpack_verified, PREFIX, ENTRY, HASH, MAX_ENTRIES, MAX_ARCHIVE, REPO, WORKFLOW, COMMIT)
from pdf_audit_ledger import Ledger, MAX_ENTRY, cache_key, clean_facts, valid_origin
from routine_publication import successful_audit_runs

MAX_DOWNLOADS = 4
MAX_CANDIDATES = 8
OWNER = "dusandvorak-byte"
OWNER_ID = 306335470
REPO_ID = 1308955122
WORKFLOW_ID = 422511763
OWNER_SEED_PREFIX = PREFIX + "owner-seed-"
SEAL_STEP = "Seal authenticated owner manual fresh machine facts"
UPLOAD_STEP = "Upload authenticated owner manual fresh machine facts"


def owner_manual_run(run, origin):
    # No generic workflow_dispatch authority: the first attempt must be
    # directly dispatched by the immutable repository owner's GitHub account.
    owners = [run.get("actor"), run.get("triggering_actor")]
    repos = [run.get("repository"), run.get("head_repository")]
    return (type(run.get("id")) is int and run["id"] > 0 and run["id"] != origin["run_id"]
            and run.get("run_attempt") == 1 and run.get("status") == "completed"
            and run.get("conclusion") == "success" and run.get("event") == "workflow_dispatch"
            and run.get("path") == WORKFLOW and run.get("workflow_id") == WORKFLOW_ID and run.get("head_branch") == "main"
            and COMMIT.fullmatch(run.get("head_sha", "")) and run["head_sha"] != origin["source_commit"]
            and all(isinstance(a, dict) and a.get("login") == OWNER and a.get("id") == OWNER_ID for a in owners)
            and all(isinstance(r, dict) and r.get("full_name") == REPO and r.get("id") == REPO_ID
                    and (r.get("owner") or {}).get("login") == OWNER and (r.get("owner") or {}).get("id") == OWNER_ID
                    for r in repos))


def exact_producer_artifact(row, name, run):
    digest=row.get("digest")
    size=row.get("size_in_bytes")
    return (row.get("name") == name and row.get("expired") is False
            and type(row.get("id")) is int and row["id"] > 0
            and type(size) is int and size > 0 and isinstance(digest, str)
            and digest.startswith("sha256:") and HASH.fullmatch(digest[7:])
            and row.get("workflow_run") == {"id":run["id"],"repository_id":REPO_ID,
                "head_repository_id":REPO_ID,"head_branch":"main","head_sha":run["head_sha"]})


def verify_owner_manual_seed(run, origin, listing):
    # Ordinary audit only, with the exact staged pair and own seed upload all
    # successful in the same full job. Recovery and editorial/read-only jobs
    # never seed this route. Artifact provenance is not release authorization.
    if not owner_manual_run(run, origin):
        return None
    artifacts=listing.get("artifacts", [])
    if not isinstance(artifacts, list) or len(artifacts)>100 or listing.get("total_count")!=len(artifacts):
        return None
    expected=[OWNER_SEED_PREFIX+run["head_sha"],"trusted-public-tree-"+run["head_sha"],
              "evidence-lab-pdf-shard-diagnostic-"+run["head_sha"]]
    selected=[]
    for name in expected:
        rows=[a for a in artifacts if a.get("name")==name]
        if len(rows)!=1 or not exact_producer_artifact(rows[0],name,run):
            return None
        selected.append(rows[0])
    if len({a["id"] for a in selected})!=3 or selected[0]["size_in_bytes"]>MAX_ARCHIVE:
        return None
    jobs=api(f"actions/runs/{run['id']}/attempts/1/jobs?per_page=100")
    rows=jobs.get("jobs", [])
    if not isinstance(rows,list) or len(rows)>100 or jobs.get("total_count")!=len(rows):
        return None
    audit=[j for j in rows if j.get("name")=="audit"]
    if len(audit)!=1 or audit[0].get("conclusion")!="success" or any(
            j.get("conclusion") not in ("success","skipped") for j in rows):
        return None
    if any(j.get("conclusion")!="skipped" for j in rows
           if j.get("name") in ("retained-editorial","a10-policy-readonly")):
        return None
    steps=audit[0].get("steps",[])
    required=("Refresh audited public tree with append-only changes",
              "Reverify canonical PDF provenance on exact staged tree",
              "Reuse verified PDF facts; scan only missing exact identities",
              "Verify all fragments are present and assemble",
              "Upload prepared public tree and hardening report",
              "Upload sanitized release evidence",SEAL_STEP,UPLOAD_STEP)
    positions=[]
    for name in (*required,"Emergency full reconstruction (explicit manual recovery only)"):
        found=[st for st in steps if st.get("name")==name]
        if len(found)!=1 or found[0].get("conclusion")!=("success" if name in required else "skipped"):
            return None
        if name in required:positions.append(steps.index(found[0]))
    if positions!=sorted(positions):
        return None
    return selected[0]


def verify_owner_seed_export(root):
    origin=trusted_origin(os.environ)
    env=os.environ
    if not (env.get("GITHUB_EVENT_NAME")=="workflow_dispatch" and origin["run_attempt"]==1
            and env.get("GITHUB_ACTOR")==OWNER and env.get("GITHUB_ACTOR_ID")==str(OWNER_ID)
            and env.get("GITHUB_TRIGGERING_ACTOR")==OWNER
            and env.get("GITHUB_REPOSITORY_ID")==str(REPO_ID)
            and env.get("GITHUB_REPOSITORY_OWNER")==OWNER and env.get("GITHUB_REPOSITORY_OWNER_ID")==str(OWNER_ID)
            and env.get("EVIDENCE_LAB_OWNER_SEED_ORDINARY")=="true"):
        raise ValueError("manual seed requires first owner ordinary audit")
    root=private_store(root)
    marker=root/"cache-ready"
    if marker.is_symlink() or not marker.is_file() or marker.read_text("ascii").strip()!=origin["source_commit"]:
        raise ValueError("manual seed is not from exact completed scan")
    key=derived_key(env["EVIDENCE_LAB_PRIVATE_REDACTION_POLICY_HMAC_KEY"])
    ledger=Ledger(root,key,ROOT)
    entries=list(ledger.entries.iterdir())
    if not 0<len(entries)<=MAX_ENTRIES:
        raise ValueError("manual seed entry inventory invalid")
    # Manual scan cannot take hits. Every entry must be signed by this exact
    # run and attempt, never imported from a previous context or relabelled.
    with tempfile.TemporaryDirectory(prefix="verified-owner-seed-",dir=root) as tmp:
        checked=Ledger(Path(tmp),key,ROOT)
        if import_entries(ledger.entries,checked,expected_origin=origin)!=len(entries):
            raise ValueError("manual seed entry authentication incomplete")
    print(json.dumps({"event":"owner-manual-fresh-machine-facts-sealed",
                      "authenticated_entries":len(entries),"release_authorized":False}),flush=True)


def import_entries(source, ledger, *, expected_origin=None):
    """Only import individually MAC-verified clean facts. Newest valid key wins."""
    count = 0
    existing = list(ledger.entries.glob("*.json"))
    total = sum(p.stat().st_size for p in existing)
    for path in sorted(source.iterdir()):
        try:
            if (not ENTRY.fullmatch(path.name) or path.is_symlink() or
                    not path.is_file() or path.stat().st_size > MAX_ENTRY):
                continue
            raw = path.read_bytes()
            env = json.loads(raw)
            if set(env) != {"payload", "hmac_sha256"}:
                continue
            p = env["payload"]
            if set(p) != {"schema", "key", "pdf_sha256", "policy_sha256",
                          "private_policy_identity", "engine_sha256", "origin", "facts", "scope"}:
                continue
            if (type(p["schema"]) is not int or p["schema"] != 1 or
                    p["scope"] != "machine-facts-only" or not valid_origin(p["origin"]) or
                    (expected_origin is not None and p["origin"] != expected_origin) or
                    not clean_facts(p["facts"]) or
                    not hmac.compare_digest(ledger._mac(p), env["hmac_sha256"])):
                continue
            key = cache_key(p["pdf_sha256"], p["policy_sha256"],
                            p["private_policy_identity"], p["engine_sha256"])
            if p["key"] != key or path.stem != key:
                continue
            dest = ledger.entries / path.name
            if dest.exists():
                continue
            if len(existing) + count >= MAX_ENTRIES or total + len(raw) > MAX_ARCHIVE:
                break
            with dest.open("xb") as out:
                out.write(raw)
            count += 1
            total += len(raw)
        except (OSError, ValueError, TypeError, KeyError, AttributeError, OverflowError):
            continue
    return count

def retained_ledger(root, key, *, create=False):
    # A sibling of the scanner cache, never mounted into its container.
    # finish() may prune the working cache but cannot prune this snapshot.
    retained = root.parent / "incremental-pdf-facts-retained"
    if retained.is_symlink():
        raise ValueError("unsafe retained cache")
    if create:
        retained.mkdir(mode=0o700, exist_ok=False)
    elif not retained.is_dir():
        return None
    return Ledger(retained, key, ROOT)


def preserve_contexts(ledger, retained):
    return import_entries(ledger.entries, retained)


def rejoin_contexts(ledger, retained):
    # Current-run exact facts have priority within the same global limits.
    # Every old entry is authenticated again; never relabel an old identity.
    return import_entries(retained.entries, ledger)


def merge_retained(root):
    origin = trusted_origin(os.environ)
    if os.environ["GITHUB_EVENT_NAME"] != "push":
        raise ValueError("retention requires trusted push")
    root = private_store(root)
    marker = root / "cache-ready"
    if (marker.is_symlink() or not marker.is_file() or
            marker.read_text("ascii").strip() != origin["source_commit"]):
        raise ValueError("cache is not from the completed exact audit")
    key = derived_key(os.environ["EVIDENCE_LAB_PRIVATE_REDACTION_POLICY_HMAC_KEY"])
    ledger = Ledger(root, key, ROOT)
    retained = retained_ledger(root, key)
    count = rejoin_contexts(ledger, retained) if retained is not None else 0
    print(json.dumps({"event": "multi-context-machine-facts-retention",
                      "authenticated_entries_rejoined": count,
                      "release_authorized": False}), flush=True)


def available_runs():
    try:
        yield from successful_audit_runs(api)
    except (OSError, ValueError, TypeError, subprocess.SubprocessError):
        return  # Cache transport is optional; no permission to skip scans.


def restore(root):
    origin = trusted_origin(os.environ)
    root = private_store(root)
    root.mkdir(mode=0o700, exist_ok=False)
    (root / "entries").mkdir(mode=0o700)
    if os.environ["GITHUB_EVENT_NAME"] != "push":
        print("Manual audit: fresh scans only.")
        return
    ledger = Ledger(root, derived_key(os.environ["EVIDENCE_LAB_PRIVATE_REDACTION_POLICY_HMAC_KEY"]), ROOT)
    downloads = examined = imported = 0
    for summary in available_runs():
        if downloads >= MAX_DOWNLOADS or examined >= MAX_CANDIDATES:
            break
        rid = summary.get("id")
        if type(rid) is not int or rid <= 0 or rid == origin["run_id"]:
            continue
        try:
            # Route-only successes have no retained facts and must not
            # consume the bounded candidate/download budget.
            sha = summary.get("head_sha", "")
            artifacts = api(f"actions/runs/{rid}/artifacts?per_page=100")
            event=summary.get("event")
            prefix=OWNER_SEED_PREFIX if event=="workflow_dispatch" else PREFIX
            found = [a for a in artifacts.get("artifacts", []) if a.get("name") == prefix+sha
                     and a.get("expired") is False]
            if len(found) != 1:
                continue
            examined += 1
            run = api("actions/runs/" + str(rid))
            if run.get("id") != rid:
                continue
            manual=run.get("event")=="workflow_dispatch"
            if manual:
                row=verify_owner_manual_seed(run,origin,artifacts)
                if row is None:
                    continue
                expected_origin=dict(repository=REPO,workflow=WORKFLOW,run_id=rid,run_attempt=1,source_commit=sha)
            else:
                if not successful_prior(run,origin):
                    continue
                row=found[0]
                expected_origin=None
            if run["head_sha"] != sha:
                continue
            if subprocess.run(["git", "merge-base", "--is-ancestor", sha, origin["source_commit"]],
                              cwd=ROOT, timeout=30, stdout=subprocess.DEVNULL,
                              stderr=subprocess.DEVNULL).returncode:
                continue
            aid, digest, size = row.get("id"), row.get("digest"), row.get("size_in_bytes")
            if (type(aid) is not int or aid <= 0 or not isinstance(digest, str)
                    or not digest.startswith("sha256:") or not HASH.fullmatch(digest[7:])
                    or type(size) is not int or not 0 < size <= MAX_ARCHIVE):
                continue
            downloads += 1
            with tempfile.TemporaryDirectory(prefix="verified-pdf-facts-", dir=root) as tmp:
                tmp = Path(tmp)
                archive = tmp / "artifact.zip"
                with archive.open("xb") as out:
                    subprocess.run(["gh", "api", f"repos/{REPO}/actions/artifacts/{aid}/zip"],
                                   stdout=out, check=True, timeout=30)
                candidate = tmp / "entries"
                candidate.mkdir(mode=0o700)
                unpack_verified(archive, digest[7:], candidate)
                if manual:
                    # Reject the entire manual seed if any member is invalid
                    # or came from a different run. Never re-sign entries.
                    verified=Ledger(tmp/"authenticated",ledger.key,ROOT)
                    if import_entries(candidate,verified,expected_origin=expected_origin)!=len(list(candidate.iterdir())):
                        continue
                    candidate=verified.entries
                imported += import_entries(candidate, ledger,expected_origin=expected_origin)
        except (OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError, zipfile.BadZipFile):
            continue
    try:
        retained = retained_ledger(root, ledger.key, create=True)
        preserved = preserve_contexts(ledger, retained)
    except (OSError, ValueError):
        preserved = 0  # Optional snapshot; never waive the authoritative audit.
    print(json.dumps({"event":"multi-context-machine-facts-restore",
                      "authenticated_entries_preserved":preserved,
                      "archives_attempted":downloads,"runs_examined":examined,
                      "authenticated_entries_imported":imported,
                      "release_authorized":False}), flush=True)

if __name__ == "__main__":
    if len(sys.argv) == 2:
        restore(sys.argv[1])
    elif len(sys.argv) == 3 and sys.argv[1] == "--verify-owner-seed":
        verify_owner_seed_export(sys.argv[2])
    elif len(sys.argv) == 3 and sys.argv[1] == "--merge-retained":
        merge_retained(sys.argv[2])
    else:
        raise SystemExit("usage: restore_machine_facts.py [--merge-retained|--verify-owner-seed] RUNNER_TEMP_DIR")
