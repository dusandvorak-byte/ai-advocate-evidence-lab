"""Trusted incremental final PDF machine-facts audit.

Only clean, authenticated exact-byte facts survive. Prior successful GitHub
main-run artifacts are transport, not authority: each entry has its own MAC,
engine, policy and byte identity. No consent or path decision is cached.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import threading
import zipfile

from pdf_audit_ledger import Ledger, cache_key, file_sha, MAX_ENTRY
from pdf_final_audit_identity import final_audit_fingerprint

ROOT = Path(__file__).resolve().parents[1]
REPO = "dusandvorak-byte/ai-advocate-evidence-lab"
# Stable GitHub workflow identifier, retained for historical artifact consumers.
WORKFLOW = ".github/workflows/trusted-pdf-shard-diagnostic.yml"
PREFIX = "incremental-pdf-machine-facts-"
ENTRY = re.compile(r"[0-9a-f]{64}\.json")
HASH = re.compile(r"[0-9a-f]{64}")
COMMIT = re.compile(r"[0-9a-f]{40}")
MAX_ENTRIES = 4096
MAX_ARCHIVE = 64 * 1024 * 1024


def trusted_origin(env):
    if not (env.get("GITHUB_ACTIONS") == "true"
            and env.get("GITHUB_EVENT_NAME") in ("push", "workflow_dispatch")
            and env.get("GITHUB_REF") == "refs/heads/main"
            and env.get("GITHUB_REPOSITORY") == REPO
            and env.get("GITHUB_WORKFLOW_REF") == REPO + "/" + WORKFLOW + "@refs/heads/main"
            and COMMIT.fullmatch(env.get("GITHUB_SHA", ""))
            and re.fullmatch(r"[1-9][0-9]*", env.get("GITHUB_RUN_ID", ""))
            and re.fullmatch(r"[1-9][0-9]*", env.get("GITHUB_RUN_ATTEMPT", ""))):
        raise ValueError("incremental audit requires trusted exact main workflow")
    return dict(repository=REPO, workflow=WORKFLOW, run_id=int(env["GITHUB_RUN_ID"]),
                run_attempt=int(env["GITHUB_RUN_ATTEMPT"]), source_commit=env["GITHUB_SHA"])


def private_store(value):
    path = Path(value)
    temp = Path(os.environ["RUNNER_TEMP"]).resolve(strict=True)
    if path.is_symlink() or path.parent.resolve(strict=True) != temp or path.name != "incremental-pdf-facts":
        raise ValueError("incremental cache must be isolated under runner temp")
    return path


def derived_key(master):
    # Domain-separated subkey; the existing policy authentication key is never
    # used directly as the ledger MAC key or written to an artifact.
    if not isinstance(master, str) or not master:
        raise ValueError("missing authenticated policy key")
    return hmac.new(master.encode("utf-8"), b"EvidenceLab/production-pdf-facts/subkey/v1\x00",
                    hashlib.sha256).digest()


class IncrementalAudit:
    def __init__(self, ledger, key, policy_sha, engine_sha, origin, allow_hits=True):
        self.ledger = ledger
        self.key = key
        self.policy_sha = policy_sha
        self.engine_sha = engine_sha
        self.origin = origin
        self.allow_hits = allow_hits
        self.lock = threading.Lock()
        self.used = set()
        self.stats = {"hits": 0, "fresh_scans": 0, "recorded": 0}

    def inspect(self, path, digest, scope, authenticated_identity, scan):
        if scope not in ("v1", "v2-exact") or not HASH.fullmatch(authenticated_identity):
            raise ValueError("invalid authenticated audit scope")
        if file_sha(path) != digest:
            raise ValueError("audit PDF bytes changed before scan")
        # Never publish raw policy identity. Scope separates v1 and v2 even
        # for identical candidate bytes. Scoped v2 callers authenticate and
        # check their exact path/registry/receipt before every lookup.
        opaque_identity = hmac.new(self.key, ("scope:" + scope + ":" + authenticated_identity).encode("ascii"),
                                   hashlib.sha256).hexdigest()
        opts = dict(policy_sha=self.policy_sha, private_policy_identity=opaque_identity,
                    engine_sha=self.engine_sha)
        entry_key = cache_key(digest, **opts)
        hit = self.ledger.lookup(pdf_path=path, **opts) if self.allow_hits else None
        if hit is not None:
            if file_sha(path) != digest:
                raise ValueError("audit PDF bytes changed after lookup")
            with self.lock:
                self.used.add(entry_key)
                self.stats["hits"] += 1
            return hit
        facts = scan(path)
        if file_sha(path) != digest:
            raise ValueError("audit PDF bytes changed during fresh scan")
        recorded = self.ledger.record(pdf_path=path, expected_pdf_sha=digest, facts=facts,
                                      origin=self.origin, **opts)
        with self.lock:
            self.stats["fresh_scans"] += 1
            self.stats["recorded"] += int(recorded)
            if recorded:
                self.used.add(entry_key)
        return facts

    def finish(self):
        # Keep only actually validated machine-facts entries, so stale policy
        # and engine revisions cannot accumulate across successive releases.
        for path in self.ledger.entries.iterdir():
            if not ENTRY.fullmatch(path.name) or path.stem not in self.used:
                if path.is_file() and not path.is_symlink():
                    path.unlink()
                else:
                    raise ValueError("unexpected ledger entry")
        (self.ledger.root / "cache-ready").write_text(self.origin["source_commit"] + "\n", encoding="ascii")
        print(json.dumps({"event": "incremental-final-pdf-audit", **self.stats,
                          "human_review_waived": False, "release_authorized": False}), flush=True)


def from_environment():
    if os.environ.get("EVIDENCE_LAB_INCREMENTAL_FINAL_AUDIT") != "1":
        return None
    origin = trusted_origin(os.environ)
    from publication_redaction import verified_private_policy_identity
    verified_private_policy_identity()  # Authenticate current policy before key derivation.
    key = derived_key(os.environ["EVIDENCE_LAB_PRIVATE_REDACTION_POLICY_HMAC_KEY"])
    store = private_store(os.environ["EVIDENCE_LAB_INCREMENTAL_CACHE_DIR"])
    try:
        engine = final_audit_fingerprint()
    except (OSError, ValueError, SyntaxError, subprocess.SubprocessError):
        print("Incremental cache unavailable: unknown audit engine; fresh scans required.", flush=True)
        return None
    policy_sha = file_sha(ROOT / "scripts/publication_redaction.py")
    ledger = Ledger(store, key, ROOT)
    return IncrementalAudit(ledger, key, policy_sha, engine, origin,
                            allow_hits=os.environ["GITHUB_EVENT_NAME"] == "push")


def api(suffix):
    return json.loads(subprocess.check_output(
        ["gh", "api", "repos/" + REPO + "/" + suffix], timeout=30))


def successful_prior(run, origin):
    return (type(run.get("id")) is int and run["id"] > 0 and run["id"] != origin["run_id"]
            and run.get("run_attempt") == 1
            and COMMIT.fullmatch(run.get("head_sha", ""))
            and run["head_sha"] != origin["source_commit"]
            and run.get("path") == WORKFLOW and run.get("head_branch") == "main"
            and run.get("event") == "push" and run.get("status") == "completed"
            and run.get("conclusion") == "success"
            and (run.get("repository") or {}).get("full_name") == REPO
            and (run.get("head_repository") or {}).get("full_name") == REPO)


def unpack_verified(archive, expected, destination):
    if archive.stat().st_size > MAX_ARCHIVE or file_sha(archive) != expected:
        raise ValueError("audit cache ZIP size or digest mismatch")
    with zipfile.ZipFile(archive) as z:
        members = z.infolist()
        if (len(members) > MAX_ENTRIES or sum(m.file_size for m in members) > MAX_ARCHIVE
                or len({m.filename for m in members}) != len(members)):
            raise ValueError("audit cache archive exceeds bounds")
        for member in members:
            if (not ENTRY.fullmatch(member.filename) or member.is_dir()
                    or member.file_size > MAX_ENTRY):
                raise ValueError("unexpected audit cache archive member")
        for member in members:
            with (destination / member.filename).open("xb") as out:
                out.write(z.read(member))


def restore(root):
    origin = trusted_origin(os.environ)
    root = private_store(root)
    root.mkdir(mode=0o700, exist_ok=False)
    entries = root / "entries"
    entries.mkdir(mode=0o700)
    if os.environ["GITHUB_EVENT_NAME"] != "push":
        print("Manual audit: fresh scans only.")
        return
    try:
        listing = api("actions/workflows/trusted-pdf-shard-diagnostic.yml/runs?branch=main&event=push&status=success&per_page=20")
        for summary in listing.get("workflow_runs", []):
            rid = summary.get("id")
            if type(rid) is not int or rid <= 0 or rid == origin["run_id"]:
                continue
            run = api("actions/runs/" + str(rid))
            if run.get("id") != rid or not successful_prior(run, origin):
                continue
            sha = run["head_sha"]
            if subprocess.run(["git", "merge-base", "--is-ancestor", sha, origin["source_commit"]],
                              cwd=ROOT, timeout=30, stdout=subprocess.DEVNULL,
                              stderr=subprocess.DEVNULL).returncode:
                continue
            listing = api(f"actions/runs/{rid}/artifacts?per_page=100")
            found = [a for a in listing.get("artifacts", []) if a.get("name") == PREFIX+sha
                     and a.get("expired") is False]
            if len(found) != 1:
                continue
            row = found[0]
            aid, digest, size = row.get("id"), row.get("digest"), row.get("size_in_bytes")
            if (type(aid) is not int or aid <= 0 or not isinstance(digest, str)
                    or not digest.startswith("sha256:") or not HASH.fullmatch(digest[7:])
                    or type(size) is not int or not 0 < size <= MAX_ARCHIVE):
                continue
            with tempfile.TemporaryDirectory(prefix="verified-pdf-facts-", dir=root) as tmp:
                tmp = Path(tmp)
                archive = tmp / "artifact.zip"
                with archive.open("xb") as out:
                    subprocess.run(["gh", "api", f"repos/{REPO}/actions/artifacts/{aid}/zip"],
                                   stdout=out, check=True, timeout=90)
                candidate = tmp / "entries"
                candidate.mkdir(mode=0o700)
                unpack_verified(archive, digest[7:], candidate)
                entries.rmdir()
                candidate.rename(entries)
            print(f"Restored signed machine facts from successful ancestor run {rid}.")
            return
    except (OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError, zipfile.BadZipFile):
        print("Prior cache unavailable or invalid; all misses require fresh scans.")
    print("No usable retained incremental evidence; cold audit.")


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] != "--restore":
        raise SystemExit("usage: pdf_audit_incremental.py --restore RUNNER_TEMP_DIR")
    restore(sys.argv[2])
