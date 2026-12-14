#!/usr/bin/env python3
import importlib.util
import json
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from audit_git_lineage import check_lineage
from fragment_checkout_identity import exact_checkout_sha
from registry_pdf_fact_reuse import root_rows_by_path, registry_facts_from_row, validate_stage_rows, require_trusted_registry_reuse
import time

ROOT = Path(__file__).resolve().parents[1]
AUDIT_PATH = ROOT / "scripts" / "audit-release-evidence-2026-11-13.py"
FRAG_DIR = ROOT / "review-artifacts" / "release-audit-fragments"
OUT = ROOT / "review-artifacts" / "release-evidence-audit.json"

spec = importlib.util.spec_from_file_location("evidence_release_audit", AUDIT_PATH)
audit = importlib.util.module_from_spec(spec)
assert spec and spec.loader
spec.loader.exec_module(audit)


def current_checkout_sha():
    return exact_checkout_sha(ROOT)


def write_fragment(name, data, failures):
    FRAG_DIR.mkdir(parents=True, exist_ok=True)
    path = FRAG_DIR / f"{name}.json"
    payload = {
        "checkout_commit": current_checkout_sha(),
        "workflow_run_id": os.environ.get("GITHUB_RUN_ID"),
        "data": data,
        "failures": list(failures),
    }
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", "utf-8")
    print(json.dumps({"fragment": name, "failure_count": len(failures)}, ensure_ascii=False))


def load_fragment(name, run_id=None):
    payload = json.loads((FRAG_DIR / f"{name}.json").read_text("utf-8"))
    expected = current_checkout_sha()
    actual = str(payload.get("checkout_commit") or "")
    if actual != expected:
        raise RuntimeError(
            f"stale audit fragment {name}: checkout {actual or 'missing'} != {expected}"
        )
    if run_id is not None and payload.get("workflow_run_id") != run_id:
        raise RuntimeError(f"foreign workflow run fragment: {name}")
    if not isinstance(payload.get("data"), list) or not isinstance(payload.get("failures"), list):
        raise RuntimeError(f"invalid audit fragment: {name}")
    return payload


def cmd_generated():
    data, failures = audit.audit_generated()
    write_fragment("generated", data, failures)


def cmd_registry():
    data, failures = audit.audit_registry_public_derivatives()
    write_fragment("registry-derivatives", data, failures)


def transport_module():
    sys.path.insert(0, str(ROOT / "ops/shard-transfer"))
    import production_transport
    return production_transport


def cmd_pdf_shard(index, count):
    compact = os.environ.get("EVIDENCE_LAB_MINIMAL_SHARD_TRANSPORT") == "1"
    manifest = None
    if compact:
        transport = transport_module()
        sha, run = transport.trusted_identity()
        if count != transport.COUNT or not 0 <= index < count:
            raise ValueError("invalid compact shard assignment")
        bundle = Path(os.environ["EVIDENCE_LAB_SHARD_BUNDLE"])
        manifest = transport.validate_manifest((bundle/"manifest.json").read_bytes(),
            os.environ["EVIDENCE_LAB_SHARD_MANIFEST_SHA256"],sha,run)
        registry_path = bundle/"web-registry.json"
        if (transport.file_sha(registry_path) != manifest["web_registry_sha256"]
                or transport.file_sha(audit.CANONICAL_REGISTRY) != manifest["canonical_registry_sha256"]):
            raise ValueError("compact shard registry mismatch")
    else:
        registry_path = audit.WEB / "data/documents-2026.json"
    registry = json.loads(registry_path.read_text("utf-8"))
    registry_by_path = {}
    derivative_paths = set()
    markers = ("generated", "public_copy", "text_copy", "redacted", "not_byte_identical")

    for item in registry.get("documents", []):
        public = item.get("public") or {}
        rel = str(public.get("pdf") or "")
        if not rel:
            continue
        registry_by_path.setdefault(rel, []).append({
            "id": item.get("id"),
            "verification_status": public.get("verification_status"),
        })
        status = " ".join([
            str(public.get("verification_status") or ""),
            str(public.get("public_copy_note") or ""),
            rel,
        ]).lower()
        if __import__("re").search(r"(?i)(verejna|veřejná|textova|textová|redigovan|public[-_ ]?copy)", rel) or any(marker in status for marker in markers):
            derivative_paths.add(rel)

    canonical = json.loads(audit.CANONICAL_REGISTRY.read_text("utf-8"))
    for item in canonical.get("documents", []):
        public = item.get("public") or {}
        rel = str(public.get("pdf") or "")
        if not rel:
            continue
        refs = registry_by_path.setdefault(rel, [])
        item_id = item.get("id")
        if item_id and not any(ref.get("id") == item_id for ref in refs):
            refs.append({"id": item_id, "verification_status": public.get("verification_status")})
        status = " ".join([
            str(public.get("verification_status") or ""),
            str(public.get("public_copy_note") or ""),
            rel,
        ]).lower()
        if __import__("re").search(r"(?i)(verejna|veřejná|textova|textová|redigovan|public[-_ ]?copy)", rel) or any(marker in status for marker in markers):
            derivative_paths.add(rel)

    pdfs = audit.publication_pdf_paths(audit.PUBLICATION_ROOT)
    rows = []
    failures = []
    if not pdfs and not compact:
        failures.append(f"no PDF-signature/suffix candidates found under publication root {audit.PUBLICATION_ROOT}")

    # Group byte-identical compatibility copies before sharding. The expensive
    # qpdf / PyMuPDF / pdftotext pass is content-derived, so one representative
    # can safely provide facts for every path with the same SHA-256.
    groups = {}
    for path in pdfs:
        digest = audit.sha256_file(path)
        groups.setdefault(digest, []).append(path)

    # Deterministic longest-processing-time approximation: large unique payloads
    # are assigned first to the currently lightest shard. This avoids the long
    # tail caused by naive path-stride sharding while keeping output reproducible.
    shard_groups = [[] for _ in range(count)]
    shard_weights = [0 for _ in range(count)]
    weighted_groups = []
    for digest, paths in groups.items():
        paths.sort(key=lambda p: p.as_posix().lower())
        weighted_groups.append((paths[0].stat().st_size, digest, paths))
    weighted_groups.sort(key=lambda item: (-item[0], item[1]))

    if compact:
        expected = {p:g["sha256"] for g in manifest["shards"][index] for p in g["paths"]}
        actual = {p.relative_to(audit.PUBLICATION_ROOT).as_posix():digest
                  for digest, paths in groups.items() for p in paths}
        if actual != expected:
            raise ValueError("compact shard PDF inventory mismatch")
        for group in manifest["shards"][index]:
            digest = group["sha256"]
            paths = [audit.PUBLICATION_ROOT/p for p in group["paths"]]
            if any(p.stat().st_size != group["size"] for p in paths):
                raise ValueError("compact shard size mismatch")
            shard_groups[index].append((digest, paths))
            shard_weights[index] += group["size"]
        print(json.dumps({"event":"compact-shard-audit","shard":index,
                          "assigned_digests":len(groups),"assigned_paths":len(pdfs),
                          "fresh_audit_required":True}),flush=True)
    elif os.environ.get("EVIDENCE_LAB_SHARD_COST_SCHEDULE") == "1":
        require_trusted_registry_reuse(os.environ)
        if current_checkout_sha() != os.environ.get("GITHUB_SHA") or count != 16:
            raise ValueError("timing schedule requires exact trusted checkout")
        planner_path = ROOT / "ops/shard-planning/cost_planner.py"
        planner_spec = importlib.util.spec_from_file_location("cost_planner", planner_path)
        planner = importlib.util.module_from_spec(planner_spec)
        planner_spec.loader.exec_module(planner)
        identities = [(digest, size) for size, digest, _ in weighted_groups]
        timings = planner.load_observations(planner_path.parent, identities)
        bins, _ = planner.schedule(identities, count, timings)
        by_digest = {digest: (size, paths) for size, digest, paths in weighted_groups}
        if sorted(d for part in bins for d in part) != sorted(by_digest):
            raise ValueError("timing schedule digest coverage mismatch")
        for target, part in enumerate(bins):
            for digest in part:
                size, paths = by_digest[digest]
                shard_groups[target].append((digest, paths))
                shard_weights[target] += size
        print(json.dumps({"event": "pdf-shard-timing-schedule", "matched_hints": len(timings),
                          "unique_digests": len(identities), "shard": index,
                          "fresh_audit_required": True}), flush=True)
    else:
        for size_bytes, digest, paths in weighted_groups:
            target = min(range(count), key=lambda shard: (shard_weights[shard], shard))
            shard_groups[target].append((digest, paths))
            shard_weights[target] += size_bytes

    def inspect_group(group):
        group_started = time.monotonic()
        file_sha, identical_paths = group
        representative = identical_paths[0]
        facts = audit.pdf_facts(representative)
        local_rows = []
        local_failures = []
        for path in identical_paths:
            published_rel = path.relative_to(audit.PUBLICATION_ROOT).as_posix()
            compatibility_copy = audit.PUBLICATION_ROOT != audit.WEB and published_rel.startswith("web/")
            source_rel = published_rel[4:] if compatibility_copy else published_rel
            refs = registry_by_path.get(source_rel, [])
            is_derivative = source_rel in derivative_paths
            checks = {
                "excluded_id69_digest_absent": file_sha != audit.EXCLUDED_ID69_SHA256,
                "pdf_header_prefix_clean": not facts["non_whitespace_prefix_before_pdf_header"],
                "pdf_eof_present": facts["pdf_eof_present"],
                "pdf_revision_markers_bound": facts["pdf_revision_markers_bound"],
                "pdf_single_revision_only": facts["pdf_single_revision_only"],
                "qpdf_structurally_valid": facts["qpdf_structurally_valid"],
                "pdf_trailing_payload_absent": not facts["non_whitespace_suffix_after_pdf_eof"],
                "machine_privacy_not_failed": facts["machine_privacy_status"] != "FAIL_PRIVATE_OR_METADATA_CHANNEL",
                "inline_images_absent": facts.get("inline_image_stream_count", 0) == 0,
                "forbidden_identifiers_absent": not facts["known_private_identifier_hits"],
                "embedded_files_absent": facts["embedded_file_count"] == 0,
                "file_attachment_annotations_absent": facts["file_attachment_annotation_count"] == 0,
                "associated_files_absent": facts["associated_file_reference_count"] == 0,
                "embedded_file_objects_absent": facts["embedded_file_object_count"] == 0,
                "suspicious_info_metadata_absent": not facts["suspicious_metadata_keys"],
                "xmp_private_or_suspicious_absent": not facts["xmp_known_private_identifier_hits"] and not facts["xmp_suspicious"],
            }
            if audit.signed_original_allowed(facts,refs,source_rel,file_sha,is_derivative):
                del checks["pdf_single_revision_only"]
                checks["pdf_signed_original_revisions_verified"] = True
            if is_derivative:
                checks["derivative_xmp_removed"] = not facts["xmp_present"]
            if not all(checks.values()):
                local_failures.append(f"final staged PDF privacy failure {published_rel}: {checks}")
            local_rows.append({
                "published_path": published_rel,
                "source_web_path": source_rel,
                "compatibility_copy": compatibility_copy,
                "registered": bool(refs),
                "registry_ids": [ref.get("id") for ref in refs if ref.get("id")],
                "verification_statuses": [ref.get("verification_status") for ref in refs if ref.get("verification_status")],
                "derivative": is_derivative,
                "sha256": file_sha,
                "page_count": facts["page_count"],
                "metadata_keys_present": facts["metadata_keys_present"],
                "xmp_present": facts["xmp_present"],
                "embedded_file_count": facts["embedded_file_count"],
                "file_attachment_annotation_count": facts["file_attachment_annotation_count"],
                "associated_file_reference_count": facts["associated_file_reference_count"],
                "embedded_file_object_count": facts["embedded_file_object_count"],
                "machine_privacy_status": facts["machine_privacy_status"],
                "suspicious_metadata_keys": facts["suspicious_metadata_keys"],
                "xmp_known_private_identifier_hits": facts["xmp_known_private_identifier_hits"],
                "xmp_suspicious": facts["xmp_suspicious"],
                "known_private_identifier_hits": facts["known_private_identifier_hits"],
                "content_privacy_signals": facts["content_privacy_signals"],
                "checks": checks,
                **audit.signed_original.report_evidence(facts,checks),
            })
        return local_rows, local_failures, {
            "sha256": file_sha, "size_bytes": representative.stat().st_size,
            "elapsed_ms": max(1, round((time.monotonic() - group_started) * 1000)),
        }

    selected_groups = shard_groups[index]
    shard_started = time.monotonic()
    workers = max(1, min(int(os.environ.get("EVIDENCE_LAB_PDF_SHARD_WORKERS", "2")), len(selected_groups) or 1))
    group_timings = []
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(inspect_group, group) for group in selected_groups]
        for future in as_completed(futures):
            local_rows, local_failures, timing = future.result()
            group_timings.append(timing)
            rows.extend(local_rows)
            failures.extend(local_failures)
    rows.sort(key=lambda row: row["published_path"])
    failures.sort()
    shadow = audit.shadow_ledger()
    if shadow is not None:
        print(json.dumps({"event": "pdf-shard-ledger-shadow", "shard": index, **shadow.metrics()}, ensure_ascii=False), flush=True)
    print(json.dumps({
        "pdf_path_count": len(manifest["rows"]) if compact else len(pdfs),
        "unique_pdf_digest_count": sum(map(len, manifest["shards"])) if compact else len(groups),
        "deduplicated_path_count": (len(manifest["rows"]) - sum(map(len,manifest["shards"]))) if compact else len(pdfs) - len(groups),
        "shard": index,
        "shard_unique_digest_count": len(shard_groups[index]),
        "shard_weight_bytes": shard_weights[index],
        "parallel_workers": workers,
        "scan_wall_ms": round((time.monotonic() - shard_started) * 1000),
    }, ensure_ascii=False))
    write_fragment(f"pdf-shard-{index}-of-{count}", rows, failures)
    if os.environ.get("EVIDENCE_LAB_SHARD_COST_MEASURE") == "1":
        # Public staged PDF digests and sizes only, no policy or content.
        print(json.dumps({"event": "pdf-shard-cost-measurement",
                          "checkout_commit": current_checkout_sha(),
                          "workflow_run_id": os.environ.get("GITHUB_RUN_ID"),
                          "shard": index, "shard_count": count,
                          "workers": workers,
                          "groups": sorted(group_timings, key=lambda row: row["sha256"]),
                          "production_schedule_changed": False}), flush=True)


def cmd_okte():
    data, failures = audit.audit_okte()
    write_fragment("okte", data, failures)


def cmd_redacted():
    data, failures = audit.audit_redacted_analysis()
    write_fragment("redacted", data, failures)


def cmd_assemble(count):
    reuse = os.environ.get("EVIDENCE_LAB_REGISTRY_FACTS_REUSE") == "1"
    run_id = require_trusted_registry_reuse(os.environ) if reuse else None
    incremental = os.environ.get("EVIDENCE_LAB_INCREMENTAL_FINAL_AUDIT") == "1"
    if reuse and (count != (1 if incremental else 16) or current_checkout_sha() != os.environ.get("GITHUB_SHA")):
        raise ValueError("registry reuse requires exact trusted audit checkout")
    compact = os.environ.get("EVIDENCE_LAB_MINIMAL_SHARD_TRANSPORT") == "1"
    if compact:
        transport = transport_module()
        sha, compact_run = transport.trusted_identity()
        if not reuse or count != transport.COUNT or run_id != compact_run:
            raise ValueError("compact assembly requires trusted exact-run reconciliation")
        # Independent inventory and schedule from the original full tree.
        manifest = transport.make_manifest(audit.PUBLICATION_ROOT,
            audit.WEB/"data/documents-2026.json",audit.CANONICAL_REGISTRY,sha,compact_run)
        if transport.digest(transport.json_bytes(manifest)) != os.environ["EVIDENCE_LAB_SHARD_MANIFEST_SHA256"]:
            raise ValueError("compact transport differs from full staged tree")
    generated_fragment = load_fragment("generated", run_id)
    generated = generated_fragment["data"]
    fragment_failures = list(generated_fragment["failures"])
    all_web_pdfs = []
    for index in range(count):
        shard_fragment = load_fragment(f"pdf-shard-{index}-of-{count}", run_id)
        if compact:
            transport.validate_fragment_assignment(manifest,index,shard_fragment["data"])
        all_web_pdfs.extend(shard_fragment["data"])
        fragment_failures += list(shard_fragment["failures"])
    all_web_pdfs.sort(key=lambda row: row["published_path"])
    if compact:
        print(json.dumps({"event":"compact-shard-assembly","exact_full_tree_match":True,"paths":len(all_web_pdfs),"shards":count}),flush=True)

    if reuse:
        started = time.monotonic()
        # All staged paths (including mirrors) must match freshly audited bytes
        # in this workflow run. Reuse never suppresses a shard failure.
        expected = {p.relative_to(audit.PUBLICATION_ROOT).as_posix(): audit.sha256_file(p)
                    for p in audit.publication_pdf_paths(audit.PUBLICATION_ROOT)}
        root_rows = validate_stage_rows(all_web_pdfs, expected)
        def same_run_facts(local, rel):
            return registry_facts_from_row(root_rows.get(rel), rel, audit.sha256_file(local))
        registry_derivatives, registry_failures = audit.audit_registry_public_derivatives(same_run_facts)
        fragment_failures += registry_failures
        print(json.dumps({"event": "registry-facts-reuse", "rows": len(registry_derivatives),
                          "validated_staged_paths": len(expected), "elapsed_ms": round((time.monotonic()-started)*1000),
                          "exact_pdf_facts_authoritative": True, "registry_failure_count": len(registry_failures)}), flush=True)
    else:
        registry_fragment = load_fragment("registry-derivatives")
        registry_derivatives = registry_fragment["data"]
        fragment_failures += list(registry_fragment["failures"])
        if os.environ.get("EVIDENCE_LAB_REGISTRY_FACTS_SHADOW") == "1":
            started = time.monotonic()
            try:
                root_rows = root_rows_by_path(all_web_pdfs)
                def same_run_facts(local, rel):
                    return registry_facts_from_row(root_rows.get(rel), rel, audit.sha256_file(local))
                shadow_rows, shadow_failures = audit.audit_registry_public_derivatives(same_run_facts)
                equal = shadow_rows == registry_derivatives and shadow_failures == registry_fragment["failures"]
                print(json.dumps({"event": "registry-facts-shadow", "rows": len(shadow_rows),
                                  "exact_match": equal, "elapsed_ms": round((time.monotonic()-started)*1000),
                                  "fresh_registry_scan_authoritative": True}), flush=True)
            except Exception as exc:
                print(json.dumps({"event": "registry-facts-shadow", "exact_match": False,
                                  "error_type": type(exc).__name__, "fresh_registry_scan_authoritative": True}), flush=True)

    reconciliation, reconciliation_fail = audit.audit_registry_reconciliation(all_web_pdfs)
    id68_fidelity, id68_fail = audit.audit_id68_fidelity(all_web_pdfs, generated)

    precomputed_facts = {}
    for row in all_web_pdfs:
        rel = row["source_web_path"]
        precomputed_facts.setdefault(rel, {
            "page_count": row["page_count"],
            "metadata_keys_present": row["metadata_keys_present"],
            "xmp_present": row["xmp_present"],
            "embedded_file_count": row["embedded_file_count"],
            "file_attachment_annotation_count": row["file_attachment_annotation_count"],
            "associated_file_reference_count": row["associated_file_reference_count"],
            "embedded_file_object_count": row["embedded_file_object_count"],
            "machine_privacy_status": row["machine_privacy_status"],
            "suspicious_metadata_keys": row["suspicious_metadata_keys"],
            "xmp_known_private_identifier_hits": row["xmp_known_private_identifier_hits"],
            "xmp_suspicious": row["xmp_suspicious"],
            "known_private_identifier_hits": row["known_private_identifier_hits"],
            "content_privacy_signals": row["content_privacy_signals"],
        })

    okte, okte_fail = audit.audit_okte(precomputed_facts)
    redacted, redact_fail = audit.audit_redacted_analysis(precomputed_facts)

    hardening_path = ROOT / "project-memory/privacy-hardening-report.json"
    hardening = json.loads(hardening_path.read_text("utf-8"))
    hardening_fail = list(hardening.get("hard_failures") or [])
    if hardening.get("hard_failure_count") != len(hardening_fail):
        hardening_fail.append("privacy hardening failure count does not match hard failure list")

    failures = fragment_failures + reconciliation_fail + id68_fail + hardening_fail + okte_fail + redact_fail
    checkout_sha = current_checkout_sha()
    expected_head = os.environ.get("EXPECTED_HEAD_SHA", "").strip()
    event_base = os.environ.get("EXPECTED_BASE_SHA", "").strip()

    remote = subprocess.run(
        ["git", "ls-remote", "origin", "refs/heads/main"],
        check=False, capture_output=True, text=True,
    )
    remote_main_sha = remote.stdout.split()[0] if remote.returncode == 0 and remote.stdout.strip() else None
    # A later push can advance remote main while an event-bound audit runs.
    # Fetch its object for the ancestry check but never substitute it as base.
    if remote_main_sha:
        probe = subprocess.run(["git", "cat-file", "-e", remote_main_sha + "^{commit}"], capture_output=True)
        if probe.returncode != 0:
            fetch = subprocess.run(
                ["git", "fetch", "--no-tags", "origin", "refs/heads/main"],
                capture_output=True, text=True,
            )
            if fetch.returncode != 0:
                failures.append("cannot fetch remote main object for independent ancestry check")
    def git_command(args):
        return subprocess.run(args, capture_output=True, text=True)

    expected_base, expected_base_source, base_is_ancestor, merge_base, lineage_failures = check_lineage(
        checkout=checkout_sha,
        expected_head=expected_head,
        expected_base=event_base,
        remote_main=remote_main_sha,
        github_actions=os.environ.get("GITHUB_ACTIONS") == "true",
        run=git_command,
        event_name=os.environ.get("GITHUB_EVENT_NAME", "push"),
    )
    failures.extend(lineage_failures)

    report = {
        "schema_version": "1.1-sliced",
        "scope": "nonpublishing integration evidence; sliced execution",
        "checkout_commit": checkout_sha,
        "expected_pr_head_commit": expected_head or None,
        "expected_base_commit": expected_base or None,
        "expected_base_source": expected_base_source,
        "base_is_ancestor": base_is_ancestor,
        "merge_base_commit": merge_base,
        "remote_main_commit": remote_main_sha,
        "github_event_sha": os.environ.get("GITHUB_SHA"),
        "generated_public_derivatives": generated,
        "registry_public_derivatives": registry_derivatives,
        "all_final_web_pdfs": all_web_pdfs,
        "registry_web_stage_reconciliation": reconciliation,
        "id68_source_public_fidelity": id68_fidelity,
        "privacy_hardening": hardening,
        "okte_originals": okte,
        "redacted_okte_analysis": redacted,
        "execution": {
            "pdf_shard_count": count,
            "pdf_audit_mode": "incremental-exact-machine-facts" if incremental else "legacy-fresh-shards",
            "staged_pdf_path_count": len(all_web_pdfs),
            "unique_pdf_digest_count": len({row["sha256"] for row in all_web_pdfs}),
            "deduplicated_pdf_path_count": len(all_web_pdfs) - len({row["sha256"] for row in all_web_pdfs}),
        },
        "summary": {
            "generated_derivative_count": len(generated),
            "registry_public_derivative_count": len(registry_derivatives),
            "all_final_staged_pdf_count": len(all_web_pdfs),
            "source_web_pdf_count": reconciliation.get("source_web_pdf_count"),
            "canonical_registry_reference_count": reconciliation.get("canonical_registry_reference_count"),
            "canonical_missing_from_source_count": reconciliation.get("canonical_missing_from_source_count"),
            "unregistered_source_pdf_count": reconciliation.get("unregistered_source_pdf_count"),
            "staged_set_exact_match": reconciliation.get("staged_set_exact_match"),
            "id69_absent_from_final_release_state": reconciliation.get("id69_absent_from_final_release_state"),
            "privacy_hardened_derivative_count": hardening.get("changed_derivative_count"),
            "okte_original_count": len(okte.get("annexes", [])),
            "hard_failure_count": len(failures),
            "hard_failures": failures,
            "human_content_privacy_review_still_required": True,
        },
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", "utf-8")
    print(json.dumps(report["summary"], ensure_ascii=False))
    if failures:
        raise SystemExit("\n".join(failures))


def main():
    if len(sys.argv) < 2:
        raise SystemExit("usage: sliced.py generated|registry|pdf-shard I N|okte|redacted|assemble N")
    cmd = sys.argv[1]
    if cmd == "generated":
        cmd_generated()
    elif cmd == "registry":
        cmd_registry()
    elif cmd == "incremental":
        if os.environ.get("EVIDENCE_LAB_INCREMENTAL_FINAL_AUDIT") != "1":
            raise ValueError("incremental command requires trusted audit mode")
        require_trusted_registry_reuse(os.environ)
        if current_checkout_sha() != os.environ.get("GITHUB_SHA"):
            raise ValueError("incremental audit requires exact checkout")
        cmd_generated()
        cmd_pdf_shard(0, 1)
        cache = audit.incremental_audit()
        if cache is not None:
            cache.finish()
    elif cmd == "pdf-shard":
        cmd_pdf_shard(int(sys.argv[2]), int(sys.argv[3]))
    elif cmd == "okte":
        cmd_okte()
    elif cmd == "redacted":
        cmd_redacted()
    elif cmd == "assemble":
        cmd_assemble(int(sys.argv[2]))
    else:
        raise SystemExit(f"unknown command: {cmd}")


if __name__ == "__main__":
    main()
