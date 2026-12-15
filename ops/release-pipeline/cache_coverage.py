"""Fast, read-only preflight of the existing authenticated final-PDF ledger.

No PDF scanner is called here. A hit is accepted only by the existing exact
byte, policy, scope, engine and HMAC verifier. The authoritative audit and
release authorization remain unchanged. No secrets or document text logged.
"""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))


class MissingFact(Exception):
    pass


def strict_mode(receipt, source, changed, dependencies):
    if (receipt.get("scope") not in {"trusted-append-only-web-v1", "trusted-archive-repair-web-v1"}
            or receipt.get("source_sha") != source
            or type(receipt.get("new_pdf_count")) is not int
            or receipt["new_pdf_count"] < 0):
        raise ValueError("invalid trusted routine receipt")
    repairs = receipt.get("repair_pdf_count", 0)
    if type(repairs) is not int or repairs < 0 or (receipt["scope"] == "trusted-archive-repair-web-v1") != (repairs > 0):
        raise ValueError("invalid trusted repair receipt")
    return receipt["new_pdf_count"] == 0 and repairs == 0 and not set(changed) & set(dependencies)


def coverage(paths, cache, scoped, v1, roots, registry):
    if cache is None:
        return {"hits": 0, "missing": len(paths), "engine_unavailable": True}
    hits = missing = 0

    def no_scan(_):
        raise MissingFact

    for path in paths:
        raw = path.read_bytes()
        from hashlib import sha256
        digest = sha256(raw).hexdigest()
        match = scoped(path, digest, len(raw), roots=roots, registry_path=registry)
        scope, identity = ("v2-exact", match[0]) if match is not None else ("v1", v1)
        try:
            cache.inspect(path, digest, scope, identity, no_scan)
            hits += 1
        except MissingFact:
            missing += 1
    return {"hits": hits, "missing": missing, "engine_unavailable": False}


# Allow only the observed small cache gap to reach the unchanged authoritative
# incremental audit. This probe cannot authorize release or produce scan facts.
def bounded_cache_recovery(result):
    return (result["engine_unavailable"] is False
            and type(result["missing"]) is int and 0 <= result["missing"] <= 2
            and type(result["hits"]) is int and result["hits"] > 0)


def retained_context_counts(cache):
    # Diagnostic only. Verify MAC before counting; never authorize reuse from
    # these aggregates and never log digests, identities or PDF contents.
    import hmac
    from pdf_audit_ledger import MAX_ENTRY
    counts = {"authenticated_entries": 0, "matching_engine": 0, "matching_policy_code": 0}
    if cache is None:
        return counts
    for path in cache.ledger.entries.iterdir():
        try:
            if path.is_symlink() or not path.is_file() or path.stat().st_size > MAX_ENTRY:
                continue
            envelope = json.loads(path.read_bytes())
            payload = envelope["payload"]
            if not hmac.compare_digest(cache.ledger._mac(payload), envelope["hmac_sha256"]):
                continue
            counts["authenticated_entries"] += 1
            counts["matching_engine"] += int(payload["engine_sha256"] == cache.engine_sha)
            counts["matching_policy_code"] += int(payload["policy_sha256"] == cache.policy_sha)
        except (OSError, ValueError, TypeError, KeyError):
            continue
    return counts


def representative_paths(paths, generators):
    # Same representative selection as the authoritative final audit. Generated
    # source-web PDFs are checked independently, including their exact scope.
    from hashlib import sha256
    selected = {}
    for path in sorted(paths, key=lambda p: p.as_posix().lower()):
        digest = sha256(path.read_bytes()).hexdigest()
        selected.setdefault(digest, path)
    return list(dict.fromkeys([*generators, *selected.values()]))


def read_receipt(source):
    receipt_path = Path(os.environ["RUNNER_TEMP"]) / "routine-publication-prepared.json"
    if receipt_path.is_symlink() or not receipt_path.is_file():
        raise ValueError("missing trusted routine receipt")
    receipt = json.loads(receipt_path.read_text("utf-8"))
    strict_mode(receipt, source, (), ())  # Always validate the exact receipt.
    return receipt


def host_classification(receipt, source):
    from pdf_final_audit_identity import dependency_paths
    if subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip() != source:
        raise ValueError("checkout mismatch")
    prior = receipt.get("prior_source", "")
    import re
    if not isinstance(prior, str) or not re.fullmatch(r"[a-f0-9]{40}", prior):
        raise ValueError("invalid prior source")
    subprocess.run(["git", "merge-base", "--is-ancestor", prior, source], cwd=ROOT, check=True)
    changed = subprocess.check_output(["git", "diff", "--name-only", "-z", prior, source], cwd=ROOT).decode().split("\0")
    deps = [*dependency_paths(ROOT), "project-memory/private-redaction-policy-contract.json",
            "project-memory/private-redaction-policy-v2-contract.json"]
    return strict_mode(receipt, source, changed, deps)


def offline_classification(receipt, source, mode):
    # The reviewed host wrapper calculates ancestry and delta using Git.
    # The pinned decoder image intentionally has no Git executable. It receives
    # only a fixed mode and independently checks the exact detached checkout
    # and receipt. It cannot authorize release or provide scan facts.
    if mode not in ("presentation", "normal"):
        raise ValueError("invalid offline classification")
    head = ROOT / ".git" / "HEAD"
    if head.is_symlink() or not head.is_file() or head.read_text("ascii").strip() != source:
        raise ValueError("offline checkout mismatch")
    if mode == "presentation" and not strict_mode(receipt, source, (), ()):
        raise ValueError("presentation mode contradicts exact receipt")
    return mode == "presentation"


def main(args=()):
    from pdf_audit_incremental import trusted_origin, from_environment
    from publication_redaction import verified_private_policy_identity, scoped_v2_release_matchers
    origin = trusted_origin(os.environ)
    if os.environ.get("GITHUB_EVENT_NAME") != "push":
        raise ValueError("cache preflight requires trusted push")
    source = origin["source_commit"]
    receipt = read_receipt(source)
    if list(args) == ["--classify"]:
        print("presentation" if host_classification(receipt, source) else "normal")
        return
    if list(args) in (["--offline", "presentation"], ["--offline", "normal"]):
        if os.environ.get("EVIDENCE_LAB_OFFLINE_FRAGMENT") != "1":
            raise ValueError("offline mode requires isolated runtime")
        strict = offline_classification(receipt, source, args[1])
    elif not args:
        strict = host_classification(receipt, source)
    else:
        raise ValueError("invalid preflight arguments")
    if not strict:
        # New/repair/engine changes must follow the unchanged authoritative
        # incremental audit. This optional coverage probe cannot block them.
        print(json.dumps({"event": "final-pdf-cache-preflight", "presentation_only": False,
                          "new_pdf_count": receipt["new_pdf_count"],
                          "fresh_scans_performed": 0, "release_authorized": False}))
        return
    # A legitimate scanner/policy upgrade or new PDF batch still requires the
    # normal incremental audit; this preflight is diagnostic in that case.
    spec = importlib.util.spec_from_file_location("preflight_audit", ROOT / "scripts/audit-release-evidence-2026-11-13.py")
    audit = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(audit)
    start = time.monotonic()
    paths = representative_paths(audit.publication_pdf_paths(audit.PUBLICATION_ROOT),
                                 [target for _, _, target, _ in audit.load_generator_records()])
    if not paths:
        raise ValueError("empty PDF inventory")
    cache = from_environment()
    result = coverage(paths, cache, scoped_v2_release_matchers, verified_private_policy_identity(),
                      (audit.PUBLICATION_ROOT, audit.WEB), audit.CANONICAL_REGISTRY)
    print(json.dumps({"event": "final-pdf-cache-preflight", "presentation_only": strict,
                      "new_pdf_count": receipt["new_pdf_count"], "candidates": len(paths),
                      **result, **retained_context_counts(cache),
                      "elapsed_ms": round((time.monotonic()-start)*1000),
                      "fresh_scans_performed": 0, "release_authorized": False}), flush=True)
    if strict and not bounded_cache_recovery(result):
        raise SystemExit("Presentation-only release stopped before redundant PDF scans: authenticated facts unavailable beyond bounded recovery. Inspect cache/runtime identity; explicit recovery required.")


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except Exception as exc:
        raise SystemExit("PDF cache preflight failed: " + type(exc).__name__) from None
