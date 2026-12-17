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
    successful_prior, unpack_verified, PREFIX, ENTRY, HASH, MAX_ENTRIES, MAX_ARCHIVE, REPO)
from pdf_audit_ledger import Ledger, MAX_ENTRY, cache_key, clean_facts, valid_origin
from routine_publication import successful_audit_runs

MAX_DOWNLOADS = 4
MAX_CANDIDATES = 8

def import_entries(source, ledger):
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
        yield from successful_audit_runs(api, push_only=True)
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
            found = [a for a in artifacts.get("artifacts", []) if a.get("name") == PREFIX+sha
                     and a.get("expired") is False]
            if len(found) != 1:
                continue
            examined += 1
            run = api("actions/runs/" + str(rid))
            if run.get("id") != rid or not successful_prior(run, origin):
                continue
            if run["head_sha"] != sha:
                continue
            if subprocess.run(["git", "merge-base", "--is-ancestor", sha, origin["source_commit"]],
                              cwd=ROOT, timeout=30, stdout=subprocess.DEVNULL,
                              stderr=subprocess.DEVNULL).returncode:
                continue
            row = found[0]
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
                imported += import_entries(candidate, ledger)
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
    elif len(sys.argv) == 3 and sys.argv[1] == "--merge-retained":
        merge_retained(sys.argv[2])
    else:
        raise SystemExit("usage: restore_machine_facts.py [--merge-retained] RUNNER_TEMP_DIR")
