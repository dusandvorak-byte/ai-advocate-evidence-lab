from __future__ import annotations

import codecs
import hashlib
import hmac
import json
import os
import re
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONTRACT_PATH = ROOT / "project-memory/private-redaction-policy-contract.json"
MAX_PDF_LITERAL_STACK_DEPTH = 262_144


class RedactionPolicyError(RuntimeError):
    pass


def _load_contract() -> dict:
    data = json.loads(CONTRACT_PATH.read_text("utf-8"))
    if data.get("status") != "binding":
        raise RedactionPolicyError("private redaction policy contract is not binding")
    if not data.get("policy_id") or not data.get("revision_token"):
        raise RedactionPolicyError("private redaction policy contract is incomplete")
    return data


def _private_policy_path(contract: dict) -> Path:
    env_name = contract.get("private_policy_env") or "EVIDENCE_LAB_PRIVATE_REDACTION_POLICY"
    raw = os.environ.get(env_name, "").strip()
    if not raw:
        raise RedactionPolicyError("required private redaction policy is unavailable")
    path = Path(raw).expanduser().resolve()
    if not path.is_file():
        raise RedactionPolicyError("required private redaction policy is unavailable")
    if not contract.get("allow_private_policy_inside_repository", False):
        try:
            path.relative_to(ROOT.resolve())
        except ValueError:
            pass
        else:
            raise RedactionPolicyError("private redaction policy must not be stored inside the public repository")
    return path


def _compile_rule(rule: dict) -> tuple[str, re.Pattern[str], str]:
    rule_id = str(rule.get("id") or "").strip()
    replacement = str(rule.get("replacement") or "").strip()
    mode = str(rule.get("mode") or "literal").strip()
    value = str(rule.get("value") or "")
    if not rule_id or not replacement or not value:
        raise RedactionPolicyError("private redaction rule is incomplete")
    flags = re.IGNORECASE if rule.get("ignore_case", True) else 0
    if mode == "literal":
        pattern = re.compile(re.escape(value), flags)
    elif mode == "regex":
        pattern = re.compile(value, flags)
    else:
        raise RedactionPolicyError("private redaction rule mode is unsupported")
    return rule_id, pattern, replacement


def _canonical_private_policy_bytes(data: dict) -> bytes:
    signed = {
        "policy_id": data.get("policy_id"),
        "revision": data.get("revision"),
        "revision_token": data.get("revision_token"),
        "rules": data.get("rules") or [],
        "forbidden": data.get("forbidden") or [],
    }
    return json.dumps(signed, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def _verify_private_policy_authentication(contract: dict, data: dict) -> str:
    expected = str(contract.get("approved_policy_hmac") or "").strip().lower()
    if not re.fullmatch(r"[0-9a-f]{64}", expected):
        raise RedactionPolicyError("private redaction policy authentication is not provisioned")
    if contract.get("hmac_algorithm") != "sha256":
        raise RedactionPolicyError("private redaction policy HMAC algorithm is unsupported")
    key_env = str(contract.get("hmac_key_env") or "").strip()
    key = os.environ.get(key_env, "") if key_env else ""
    if not key:
        raise RedactionPolicyError("private redaction policy authentication key is unavailable")
    actual = hmac.new(key.encode("utf-8"), _canonical_private_policy_bytes(data), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(actual, expected):
        raise RedactionPolicyError("private redaction policy authentication failed")
    return actual


def authenticated_private_policy_document() -> tuple[dict, dict, str]:
    contract = _load_contract()
    path = _private_policy_path(contract)
    data = json.loads(path.read_text("utf-8"))
    if data.get("policy_id") != contract.get("policy_id"):
        raise RedactionPolicyError("private redaction policy identity mismatch")
    if data.get("revision") != contract.get("revision"):
        raise RedactionPolicyError("private redaction policy revision mismatch")
    if data.get("revision_token") != contract.get("revision_token"):
        raise RedactionPolicyError("private redaction policy token mismatch")
    authenticated_identity = _verify_private_policy_authentication(contract, data)
    return contract, data, authenticated_identity


def _compile_policy_text_matchers(data: dict):
    rules = [_compile_rule(rule) for rule in data.get("rules") or []]
    if not rules:
        raise RedactionPolicyError("private redaction policy has no rules")
    forbidden = []
    for item in data.get("forbidden") or []:
        mode = str(item.get("mode") or "literal").strip()
        value = str(item.get("value") or "")
        if not value:
            raise RedactionPolicyError("private forbidden matcher is incomplete")
        if mode not in {"literal", "regex"}:
            raise RedactionPolicyError("private forbidden matcher mode is unsupported")
        flags = re.IGNORECASE if item.get("ignore_case", True) else 0
        forbidden.append(re.compile(re.escape(value), flags) if mode == "literal" else re.compile(value, flags))
    if not forbidden:
        raise RedactionPolicyError("private redaction policy has no forbidden matchers")
    return rules, forbidden


V2_INTAKE_CONTRACT_PATH = ROOT / "project-memory/private-redaction-policy-v2-contract.json"


def authenticated_v2_intake_matchers(document_id: str, candidate_sha256: str,
                                    size_bytes: int, page_count: int):
    """Authenticate the complete v2 policy for its exact private intake scope.

    This is detection only. The v1 global policy, public hardener, and release
    hold are unchanged. Neither a manifest nor a clean scan authorizes release.
    """
    contract = json.loads(V2_INTAKE_CONTRACT_PATH.read_text("utf-8"))
    return _authenticated_v2_scope_matchers(contract, document_id, candidate_sha256, size_bytes, page_count)


def _authenticated_v2_scope_matchers(contract, document_id, candidate_sha256, size_bytes, page_count):
    scope = contract.get("scope") or {}
    if (contract.get("status") not in {"binding_private_intake_only", "binding_private_intake_and_exact_public_audit"}
            or contract.get("production_release_authorized") is not False
            or contract.get("automatic_pdf_rewrite_enabled") is not False
            or contract.get("visual_review_required") is not True
            or contract.get("legacy_contract_unchanged") is not True
            or contract.get("fail_closed") is not True
            or contract.get("allow_private_policy_inside_repository") is not False
            or contract.get("policy_id") != "evidence-lab-private-redaction-policy"
            or contract.get("revision") != 2
            or contract.get("revision_token") != "2026-12-14-v2"
            or contract.get("hmac_algorithm") != "sha256"
            or contract.get("hmac_domain") != "EvidenceLab-policy-v2-exact-file"
            or contract.get("private_policy_env") != "EVIDENCE_LAB_PRIVATE_REDACTION_POLICY_V2"
            or contract.get("hmac_key_env") != "EVIDENCE_LAB_PRIVATE_REDACTION_POLICY_V2_HMAC_KEY"
            or type(size_bytes) is not int or type(page_count) is not int
            or (document_id, candidate_sha256, size_bytes, page_count) != (
                scope.get("document_id"), scope.get("public_candidate_sha256"),
                scope.get("size_bytes"), scope.get("page_count"))):
        raise RedactionPolicyError("v2 policy scope or contract mismatch")
    path = _private_policy_path(contract)
    with path.open("rb") as handle:
        raw = handle.read(256 * 1024 + 1)
    expected_sha = contract.get("approved_file_sha256")
    expected_hmac = contract.get("approved_policy_hmac")
    if (not isinstance(expected_sha, str) or not re.fullmatch(r"[0-9a-f]{64}", expected_sha)
            or not isinstance(expected_hmac, str) or not re.fullmatch(r"[0-9a-f]{64}", expected_hmac)
            or not 0 < len(raw) <= 256 * 1024
            or len(raw) != contract.get("approved_file_size_bytes")
            or not hmac.compare_digest(hashlib.sha256(raw).hexdigest(), expected_sha)):
        raise RedactionPolicyError("v2 exact policy digest mismatch")
    key = os.environ.get(contract["hmac_key_env"], "")
    import base64
    try:
        if len(base64.b64decode(key, validate=True)) != 32:
            raise ValueError("wrong key size")
    except (ValueError, TypeError):
        raise RedactionPolicyError("v2 policy authentication key unavailable or invalid") from None
    actual = hmac.new(key.encode("utf-8"), b"EvidenceLab-policy-v2-exact-file\x00" + raw, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(actual, expected_hmac):
        raise RedactionPolicyError("v2 policy authentication failed")
    def unique_fields(pairs):
        result = {}
        for k, v in pairs:
            if k in result:
                raise RedactionPolicyError("duplicate v2 policy field")
            result[k] = v
        return result
    data = json.loads(raw, object_pairs_hook=unique_fields)
    if (any(data.get(k) != contract[k] for k in ("policy_id", "revision", "revision_token"))
            or data.get("execution", {}).get("automatic_pdf_rewrite_enabled") is not False
            or data.get("execution", {}).get("require_visual_review_of_images") is not True
            or data.get("execution", {}).get("require_exact_pdf_identity") is not True
            or data.get("execution", {}).get("on_match") != "hold_for_context_review"):
        raise RedactionPolicyError("v2 execution constraints mismatch")
    rules, forbidden = _compile_policy_text_matchers(data)
    matchers = _prepare_private_byte_matchers(data)
    if len(matchers) != len(rules) + len(forbidden):
        raise RedactionPolicyError("incomplete v2 matcher compilation")
    return actual, matchers, lambda text: _policy_text_hits(text, rules, forbidden)


@contextmanager
def sealed_v2_pdf_snapshot(raw: bytes, expected_sha: str):
    """Reuse the existing kernel-sealed-input model for scoped production PDF scans."""
    import fcntl
    if hashlib.sha256(raw).hexdigest() != expected_sha:
        raise RedactionPolicyError("v2 snapshot digest mismatch")
    seals = (fcntl.F_SEAL_WRITE | fcntl.F_SEAL_GROW |
             fcntl.F_SEAL_SHRINK | fcntl.F_SEAL_SEAL)
    fd = os.memfd_create("evidence-v2-exact-pdf", os.MFD_ALLOW_SEALING | getattr(os, "MFD_CLOEXEC", 0))
    try:
        offset = 0
        while offset < len(raw):
            count = os.write(fd, raw[offset:offset + 1024 * 1024])
            if count <= 0:
                raise RedactionPolicyError("v2 snapshot write failed")
            offset += count
        fcntl.fcntl(fd, fcntl.F_ADD_SEALS, seals)
        if fcntl.fcntl(fd, fcntl.F_GET_SEALS) & seals != seals:
            raise RedactionPolicyError("v2 snapshot sealing failed")
        snapshot = Path(f"/proc/{os.getpid()}/fd/{fd}")
        if hashlib.sha256(snapshot.read_bytes()).hexdigest() != expected_sha:
            raise RedactionPolicyError("v2 sealed snapshot digest mismatch")
        yield snapshot
        if hashlib.sha256(snapshot.read_bytes()).hexdigest() != expected_sha:
            raise RedactionPolicyError("v2 snapshot changed during inspection")
    finally:
        os.close(fd)


def require_v2_context_review(contract: dict, receipt: dict) -> None:
    """Require the separately recorded exact-candidate contextual review."""
    scope = contract["scope"]
    attestation_path = ".release/pending/ct-pilot-context-review-attestation.json"
    evidence = scope.get("review_evidence_reference")
    receipt_sha = scope.get("private_review_receipt_sha256")
    if (scope.get("context_review_attestation_path") != attestation_path
            or not isinstance(evidence, str) or not evidence
            or evidence == scope.get("final_owner_decision_reference")
            or not isinstance(receipt_sha, str) or not re.fullmatch(r"[0-9a-f]{64}", receipt_sha)
            or receipt.get("private_review_receipt_sha256") != receipt_sha):
        raise RedactionPolicyError("separate exact private review evidence missing")
    a = json.loads((ROOT / attestation_path).read_text("utf-8"))
    expected = {
        "schema": "evidence-lab-exact-context-review-attestation-v1",
        "document_id": scope["document_id"],
        "candidate_sha256": scope["public_candidate_sha256"],
        "candidate_size_bytes": scope["size_bytes"],
        "page_count": scope["page_count"],
        "policy_revision": 2,
        "policy_file_sha256": contract["approved_file_sha256"],
        "private_review_receipt_sha256": receipt_sha,
        "review_evidence_reference": evidence,
        "owner_decision_reference": scope["final_owner_decision_reference"],
        "context_review_completed": True,
        "reviewer_type": "assistant_document_specific_contextual_review",
        "prior_third_party_redactions_retained": True,
        "additional_redaction_required_not_observed": True,
        "local_hmac_authentication_performed": False,
        "independent_human_review_claimed": False,
        "production_audit_required": True,
        "publication_authorized": False,
        "published": False,
    }
    if any(type(a.get(k)) is not type(v) or a.get(k) != v for k, v in expected.items()):
        raise RedactionPolicyError("exact private context review attestation differs")
    text_pages = a.get("native_text_pages_reviewed")
    image_pages = a.get("image_pages_reviewed")
    if (not isinstance(text_pages, list) or not isinstance(image_pages, list)
            or not text_pages or not image_pages
            or any(type(p) is not int for p in text_pages + image_pages)
            or set(text_pages + image_pages) != set(range(1, scope["page_count"] + 1))):
        raise RedactionPolicyError("exact private contextual page coverage incomplete")


def scoped_v2_release_matchers(path: Path, candidate_sha256: str, size_bytes: int,
                               *, roots: tuple[Path, ...], registry_path: Path):
    """Select v2 only for the exact owner-approved PDF and its declared mirrors.

    Fail closed on a mismatching candidate or receipt. All other documents
    continue to use v1. This is a read-only selection, not deployment authority.
    """
    contract = json.loads(V2_INTAKE_CONTRACT_PATH.read_text("utf-8"))
    scope = contract.get("scope") or {}
    rel = scope.get("public_path")
    expected = scope.get("public_candidate_sha256")
    allowed = False
    if isinstance(rel, str):
        for root in roots:
            try:
                relative = path.resolve(strict=True).relative_to(root.resolve(strict=True)).as_posix()
            except (OSError, ValueError):
                continue
            if relative in {rel, "web/" + rel}:
                allowed = True
                break
    if not allowed and candidate_sha256 != expected:
        from scoped_owner_v2 import resolve_release
        additional = resolve_release(ROOT, contract, path, candidate_sha256, size_bytes,
                                     roots=roots, registry_path=registry_path)
        return _authenticated_additional_v2(contract, additional) if additional is not None else None
    if (not allowed or candidate_sha256 != expected
            or size_bytes != scope.get("size_bytes")
            or contract.get("status") != "binding_private_intake_and_exact_public_audit"
            or contract.get("production_audit_scope_enabled") is not True
            or contract.get("production_release_authorized") is not False):
        raise RedactionPolicyError("exact v2 release candidate identity mismatch")
    receipt = json.loads((ROOT / ".release/pending/ct-pilot-2026-11-23.json").read_text("utf-8"))
    if (receipt.get("status") != "APPROVED_EXACT_SCOPED_V2_RELEASE"
            or receipt.get("publish") is not True
            or receipt.get("document_id") != scope.get("document_id")
            or receipt.get("public_sha256") != expected
            or receipt.get("public_size_bytes") != size_bytes
            or receipt.get("page_count") != scope.get("page_count")
            or receipt.get("source_original_sha256") != scope.get("source_original_sha256")
            or receipt.get("proposed_public_path") != rel
            or receipt.get("approval_receipt") != scope.get("final_owner_decision_reference")
            or receipt.get("review_evidence_reference") != scope.get("review_evidence_reference")
            or receipt.get("policy_revision") != 2):
        raise RedactionPolicyError("exact v2 release receipt unavailable or inconsistent")
    require_v2_context_review(contract, receipt)
    records = json.loads(registry_path.read_text("utf-8")).get("documents")
    if not isinstance(records, list):
        raise RedactionPolicyError("exact v2 canonical registry unavailable")
    matching = [r for r in records if r.get("id") == scope.get("document_id")]
    if len(matching) != 1:
        raise RedactionPolicyError("exact v2 registry identity mismatch")
    item = matching[0]
    public = item.get("public") or {}
    if (item.get("release_excluded") is True
            or item.get("issue_date") != "2026-11-23"
            or item.get("reference") != "10 C 69/2026"
            or public.get("pdf") != rel or public.get("sha256") != expected
            or public.get("source_original_sha256") != scope.get("source_original_sha256")
            or public.get("source_public_size_bytes") != size_bytes):
        raise RedactionPolicyError("exact v2 registry scope mismatch")
    return authenticated_v2_intake_matchers(scope["document_id"], expected, size_bytes, scope["page_count"])


def _authenticated_additional_v2(contract, scope):
    # The existing policy bytes, secret, HMAC domain and execution conditions
    # are unchanged. Only a separate, exact reviewed scope may be selected.
    if (contract.get("status") != "binding_private_intake_and_exact_public_audit"
            or contract.get("production_audit_scope_enabled") is not True
            or contract.get("production_release_authorized") is not False):
        raise RedactionPolicyError("additional v2 scope not enabled")
    tag, matchers, text_hits = _authenticated_v2_scope_matchers(
        {**contract, "scope": scope}, scope["document_id"],
        scope["public_candidate_sha256"], scope["size_bytes"], scope["page_count"])
    # Cache identity binds exact scope and review evidence as well as policy.
    identity = hashlib.sha256(b"EvidenceLab-v2-reviewed-scope\\x00" + tag.encode("ascii") +
        json.dumps(scope, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()
    return identity, matchers, text_hits


def scoped_v2_candidate_matchers(row, digest, size_bytes, page_count):
    """Use the same exact scope in routine intake and final audit."""
    from scoped_owner_v2 import resolve_candidate
    contract = json.loads(V2_INTAKE_CONTRACT_PATH.read_text("utf-8"))
    scope = resolve_candidate(ROOT, contract, row, digest, size_bytes, page_count)
    return _authenticated_additional_v2(contract, scope) if scope is not None else None


def load_private_policy() -> tuple[dict, list[tuple[str, re.Pattern[str], str]], list[re.Pattern[str]], str]:
    contract, data, authenticated_identity = authenticated_private_policy_document()
    rules, forbidden = _compile_policy_text_matchers(data)
    return contract, rules, forbidden, authenticated_identity


def verified_private_policy_identity() -> str:
    _, _, _, authenticated_identity = load_private_policy()
    return authenticated_identity


def redact_public_text(text: str) -> str:
    _, rules, _, _ = load_private_policy()
    out = text
    for _, pattern, replacement in rules:
        out = pattern.sub(replacement, out)
    return out


def _iter_pdf_decoded_string_payloads(raw: bytes) -> Iterator[bytes]:
    """Yield decoded PDF hex and literal strings in bounded linear time.

    Literal strings are decoded as one streaming top-level segment. Balanced
    nested parentheses are retained as literal content, escapes are decoded
    incrementally, and an unmatched outer literal is still yielded at EOF so
    malformed binary prefixes cannot hide a later identifier. No overlapping
    raw slices are rescanned.
    """
    n = len(raw)
    remaining_budget = max(1_048_576, n * 4)
    hex_chars = b"0123456789abcdefABCDEF"

    i = 0
    while i < n:
        if raw[i] != 60 or (i + 1 < n and raw[i + 1] == 60):
            i += 1
            continue
        j = i + 1
        buf = bytearray()
        valid = True
        while j < n and raw[j] != 62:
            byte = raw[j]
            if byte in b" \t\r\n\x0c\x00":
                j += 1
                continue
            if byte not in hex_chars:
                valid = False
                break
            buf.append(byte)
            if len(buf) > remaining_budget * 2:
                raise RedactionPolicyError("decoded PDF string payload budget exceeded")
            j += 1
        if valid and j < n and raw[j] == 62 and buf:
            if len(buf) % 2:
                buf.append(48)
            try:
                payload = bytes.fromhex(buf.decode("ascii"))
            except ValueError:
                payload = b""
            if payload:
                if len(payload) > remaining_budget:
                    raise RedactionPolicyError("decoded PDF string payload budget exceeded")
                remaining_budget -= len(payload)
                yield payload
            i = j + 1
        else:
            i = max(i + 1, j)

    escapes = {
        ord("n"): 10,
        ord("r"): 13,
        ord("t"): 9,
        ord("b"): 8,
        ord("f"): 12,
        ord("("): 40,
        ord(")"): 41,
        ord("\\"): 92,
    }

    i = 0
    while i < n:
        if raw[i] != 40:
            i += 1
            continue

        depth = 1
        meaningful = False
        payload = bytearray()
        i += 1

        def append_decoded(value: int, *, marks_content: bool = True) -> None:
            nonlocal meaningful
            if len(payload) >= remaining_budget:
                raise RedactionPolicyError("decoded PDF string payload budget exceeded")
            payload.append(value)
            if marks_content:
                meaningful = True

        while i < n and depth:
            byte = raw[i]

            if byte == 92:
                i += 1
                if i >= n:
                    break
                escaped = raw[i]
                if escaped in escapes:
                    append_decoded(escapes[escaped])
                    i += 1
                    continue
                if 48 <= escaped <= 55:
                    digits = bytearray([escaped])
                    i += 1
                    while i < n and len(digits) < 3 and 48 <= raw[i] <= 55:
                        digits.append(raw[i])
                        i += 1
                    append_decoded(int(digits.decode("ascii"), 8) & 255)
                    continue
                if escaped == 13:
                    i += 1
                    if i < n and raw[i] == 10:
                        i += 1
                    continue
                if escaped == 10:
                    i += 1
                    continue
                append_decoded(escaped)
                i += 1
                continue

            if byte == 40:
                depth += 1
                if depth > MAX_PDF_LITERAL_STACK_DEPTH:
                    raise RedactionPolicyError("PDF literal nesting limit exceeded")
                append_decoded(40, marks_content=False)
                i += 1
                continue

            if byte == 41:
                depth -= 1
                if depth:
                    append_decoded(41, marks_content=False)
                i += 1
                continue

            append_decoded(byte)
            i += 1

        if payload and meaningful:
            result = bytes(payload)
            remaining_budget -= len(result)
            yield result


def _pdf_decoded_string_payloads(raw: bytes) -> list[bytes]:
    return list(_iter_pdf_decoded_string_payloads(raw))


def _prepare_private_byte_matchers(data: dict) -> tuple[tuple[str, re.Pattern[str]], ...]:
    items = list(data.get("rules") or []) + list(data.get("forbidden") or [])
    compiled = []
    for index, item in enumerate(items, start=1):
        mode = str(item.get("mode") or "literal").strip()
        value = str(item.get("value") or "")
        if not value:
            continue
        flags = re.IGNORECASE if item.get("ignore_case", True) else 0
        if mode == "literal":
            pattern = re.compile(re.escape(value), flags)
        elif mode == "regex":
            pattern = re.compile(value, flags)
        else:
            continue
        compiled.append((f"private_raw_match_{index}", pattern))
    return tuple(compiled)


def prepared_private_byte_matchers() -> tuple[tuple[str, re.Pattern[str]], ...]:
    _, data, _ = authenticated_private_policy_document()
    return _prepare_private_byte_matchers(data)


def forbidden_public_identifier_byte_hits(
    raw: bytes,
    prepared_matchers: tuple[tuple[str, re.Pattern[str]], ...] | None = None,
    *,
    scan_pdf_strings: bool = True,
) -> list[str]:
    matchers = prepared_matchers if prepared_matchers is not None else prepared_private_byte_matchers()
    if not matchers:
        return []
    matched: set[str] = set()
    encodings = ("utf-8", "cp1250", "iso-8859-2", "utf-16-be", "utf-16-le")

    def scan_candidate(candidate: bytes) -> bool:
        for encoding in encodings:
            offsets = (0, 1) if encoding.startswith("utf-16") and len(candidate) > 1 else (0,)
            for offset in offsets:
                text = codecs.decode(memoryview(candidate)[offset:], encoding, errors="ignore")
                for opaque, pattern in matchers:
                    if opaque not in matched and pattern.search(text):
                        matched.add(opaque)
                if len(matched) == len(matchers):
                    return True
        return False

    if scan_candidate(raw):
        return [opaque for opaque, _ in matchers if opaque in matched]
    if scan_pdf_strings:
        for payload in _iter_pdf_decoded_string_payloads(raw):
            if scan_candidate(payload):
                break
    return [opaque for opaque, _ in matchers if opaque in matched]


def _policy_text_hits(text: str, rules, forbidden) -> list[str]:
    combined = []
    seen = set()
    for _, pattern, _ in rules:
        key = (pattern.pattern, pattern.flags)
        if key not in seen:
            seen.add(key)
            combined.append(pattern)
    for pattern in forbidden:
        key = (pattern.pattern, pattern.flags)
        if key not in seen:
            seen.add(key)
            combined.append(pattern)
    return [f"private_match_{index + 1}" for index, pattern in enumerate(combined) if pattern.search(text)]



def forbidden_public_identifiers(text: str) -> list[str]:
    _, rules, forbidden, _ = load_private_policy()
    return _policy_text_hits(text, rules, forbidden)


def identity_proof_candidate_matchers(
    *,
    policy_bytes: bytes,
    receipt_bytes: bytes,
    trusted_receipt_sha256: str,
    trusted_contract_sha256: str,
):
    """Reuse a previously authenticated exact-policy identity for a PRIVATE
    Windows candidate check only. Pins must originate in the independently
    verified historical control-plane record, never in request data.
    This is deliberately separate from the mandatory HMAC runtime and cannot
    authorize publication, certify a PDF or set production authentication.
    """
    contract_bytes = CONTRACT_PATH.read_bytes()
    for raw, pin in ((receipt_bytes, trusted_receipt_sha256),
                     (contract_bytes, trusted_contract_sha256)):
        if (not isinstance(raw, bytes) or not 0 < len(raw) <= 1024 * 1024
                or not isinstance(pin, str) or not re.fullmatch(r"[0-9a-f]{64}", pin)
                or not hmac.compare_digest(hashlib.sha256(raw).hexdigest(), pin)):
            raise RedactionPolicyError("untrusted candidate identity evidence")
    if not isinstance(policy_bytes, bytes) or not 0 < len(policy_bytes) <= 1024 * 1024:
        raise RedactionPolicyError("invalid candidate policy bytes")
    contract, receipt, data = (json.loads(x) for x in
                               (contract_bytes, receipt_bytes, policy_bytes))
    if (not all(isinstance(x, dict) for x in (contract, receipt, data))
            or contract.get("status") != "binding"
            or contract.get("hmac_algorithm") != "sha256"
            or not re.fullmatch(r"[0-9a-f]{64}", str(contract.get("approved_policy_hmac", "")))
            or receipt.get("schema") != "policy-identity-comparison-v1"
            or receipt.get("local_canonical_policy_matches_authenticated_ci") is not True
            or receipt.get("policy_identity_match_proof_only") is not True
            or receipt.get("local_hmac_key_provisioned") is not False
            or receipt.get("publication_authorized") is not False):
        raise RedactionPolicyError("invalid candidate identity evidence")
    expected = receipt.get("local_policy_file_sha256")
    if not isinstance(expected, str) or not hmac.compare_digest(
            hashlib.sha256(policy_bytes).hexdigest(), expected):
        raise RedactionPolicyError("candidate policy changed since authenticated identity proof")
    for key in ("policy_id", "revision", "revision_token"):
        if not contract.get(key) or data.get(key) != contract[key]:
            raise RedactionPolicyError("candidate policy contract mismatch")
    rules, forbidden = _compile_policy_text_matchers(data)
    byte_matchers = _prepare_private_byte_matchers(data)
    if len(byte_matchers) != len(rules) + len(forbidden):
        raise RedactionPolicyError("incomplete candidate matcher compilation")
    return rules, forbidden, byte_matchers


if __name__ == "__main__":
    import sys
    sys.stdout.write(redact_public_text(sys.stdin.read()))
