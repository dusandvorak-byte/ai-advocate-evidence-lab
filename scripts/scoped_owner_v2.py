"""Read-only, exact-document extension of the existing authenticated v2 policy.

No policy contents, credentials, PDF transformations or release authority.
Additional scopes are inert unless an exact registry row, exact bytes and a
hash-bound document-specific publisher review all agree. The caller must still authenticate
the existing v2 policy and run the complete scanner. Legacy CT scope is separate.
"""
import hashlib
import json
from pathlib import Path, PurePosixPath
import re

INDEX = "project-memory/private-redaction-policy-v2-scopes.json"
HEX = re.compile(r"[0-9a-f]{64}")
DOC_ID = re.compile(r"[a-z0-9][a-z0-9-]{0,159}")
REFERENCE = re.compile(r"https://github\.com/dusandvorak-byte/ai-advocate-evidence-lab/issues/[1-9][0-9]*#issuecomment-[1-9][0-9]*")
MAX_INDEX = 1024 * 1024
MAX_SCOPE_COUNT = 1000


class ScopeError(ValueError):
    pass


def require(condition, message):
    if not condition:
        raise ScopeError(message)


def unique_pairs(pairs):
    out = {}
    for key, value in pairs:
        require(key not in out, "duplicate scope field")
        out[key] = value
    return out


def read_json(path, limit=MAX_INDEX):
    require(path.is_file() and not path.is_symlink(), "scope evidence is not a regular file")
    with path.open("rb") as handle:
        raw = handle.read(limit + 1)
    require(0 < len(raw) <= limit, "scope evidence size invalid")
    return json.loads(raw, object_pairs_hook=unique_pairs), hashlib.sha256(raw).hexdigest()


def valid_sha(value):
    return isinstance(value, str) and HEX.fullmatch(value) is not None


def valid_path(value):
    return (isinstance(value, str) and len(value) <= 400
            and re.fullmatch(r"documents/[A-Za-z0-9_./-]+\.pdf", value) is not None
            and all(part not in ("", ".", "..") for part in value.split("/"))
            and PurePosixPath(value).as_posix() == value)


def valid_reference(value):
    return isinstance(value, str) and REFERENCE.fullmatch(value) is not None


def scope_index(root, contract):
    root = Path(root)
    path = root / INDEX
    if not path.exists() and not path.is_symlink():
        # Legacy deployments have no extension. Absence grants no scope.
        return []
    require(path.resolve().is_relative_to(root.resolve()), "scope index outside checkout")
    data, _ = read_json(path)
    return validate_index(data, contract)


def validate_index(data, contract):
    require(isinstance(data, dict) and set(data) == {"schema_version", "policy_file_sha256", "scopes"}
            and type(data["schema_version"]) is int and data["schema_version"] == 1
            and valid_sha(data["policy_file_sha256"])
            and data["policy_file_sha256"] == contract.get("approved_file_sha256")
            and isinstance(data["scopes"], list) and len(data["scopes"]) <= MAX_SCOPE_COUNT,
            "invalid exact-scope index")
    legacy = contract.get("scope") or {}
    seen = {key: {legacy.get(key)} for key in ("document_id", "public_path", "public_candidate_sha256")}
    fields = {"document_id", "public_path", "public_candidate_sha256", "source_original_sha256",
              "size_bytes", "page_count", "owner_decision_reference", "review_evidence_reference",
              "private_review_receipt_sha256", "review_attestation_sha256"}
    for scope in data["scopes"]:
        require(isinstance(scope, dict) and set(scope) == fields, "invalid exact scope fields")
        require(isinstance(scope["document_id"], str) and DOC_ID.fullmatch(scope["document_id"])
                and valid_path(scope["public_path"])
                and all(valid_sha(scope[k]) for k in ("public_candidate_sha256", "source_original_sha256",
                                                     "private_review_receipt_sha256", "review_attestation_sha256"))
                and type(scope["size_bytes"]) is int and 0 < scope["size_bytes"] <= 64 * 1024 * 1024
                and type(scope["page_count"]) is int and 0 < scope["page_count"] <= 10000
                and valid_reference(scope["owner_decision_reference"])
                and valid_reference(scope["review_evidence_reference"])
                and scope["owner_decision_reference"] != scope["review_evidence_reference"],
                "invalid exact scope identity")
        for key, values in seen.items():
            require(scope[key] not in values, "duplicate or legacy-overlapping exact scope")
            values.add(scope[key])
    return data["scopes"]


def require_publisher_context_review(attestation, page_count):
    """Validate actual authenticated publisher evidence, not a second person.

    This validates the evidence fields and exact page coverage. It does not
    perform a review, authenticate a caller, or grant permission to publish.
    The private caller remains responsible for authenticating the evidence.
    """
    require(isinstance(attestation, dict) and type(page_count) is int
            and 0 < page_count <= 10000, "invalid publisher review identity")
    require(attestation.get("reviewer_type") == "publisher_document_specific_contextual_review"
            and attestation.get("independent_human_review_claimed") is False,
            "truthful document-specific publisher review required")
    require(all(attestation.get(k) is True for k in (
        "context_review_completed", "owner_identity_preserved",
        "third_party_privacy_review_completed",
        "legacy_findings_all_owner_or_remediated",
        "necessary_third_party_redactions_verified")),
        "publisher contextual privacy review incomplete")
    text, images = attestation.get("native_text_pages_reviewed"), attestation.get("image_pages_reviewed")
    require(isinstance(text, list) and isinstance(images, list)
            and all(type(p) is int for p in text + images)
            and len(text) == len(set(text)) and len(images) == len(set(images))
            and set(text + images) == set(range(1, page_count + 1)),
            "incomplete exact page review")


def require_review(root, contract, scope):
    root = Path(root)
    path = root / ".release/pending/owner-v2" / (scope["document_id"] + ".json")
    require(path.resolve().is_relative_to(root.resolve()), "review outside checkout")
    a, digest = read_json(path)
    require(digest == scope["review_attestation_sha256"] and isinstance(a, dict),
            "exact review attestation digest differs")
    expected = {
        "schema": "evidence-lab-owner-v2-exact-context-review-v1",
        "document_id": scope["document_id"],
        "candidate_sha256": scope["public_candidate_sha256"],
        "source_original_sha256": scope["source_original_sha256"],
        "candidate_size_bytes": scope["size_bytes"],
        "page_count": scope["page_count"],
        "policy_revision": 2,
        "policy_file_sha256": contract["approved_file_sha256"],
        "private_review_receipt_sha256": scope["private_review_receipt_sha256"],
        "review_evidence_reference": scope["review_evidence_reference"],
        "owner_decision_reference": scope["owner_decision_reference"],
        "context_review_completed": True,
        "owner_identity_preserved": True,
        "third_party_privacy_review_completed": True,
        "legacy_findings_all_owner_or_remediated": True,
        "necessary_third_party_redactions_verified": True,
        "production_audit_required": True,
        "publication_authorized": False,
        "published": False,
    }
    require(all(type(a.get(k)) is type(v) and a.get(k) == v for k, v in expected.items()),
            "exact contextual review missing or inconsistent")
    require_publisher_context_review(a, scope['page_count'])


def require_row(scope, row):
    require(isinstance(row, dict) and row.get("id") == scope["document_id"]
            and row.get("release_excluded") is not True, "exact registry row missing")
    p = row.get("public")
    require(isinstance(p, dict)
            and p.get("pdf") == scope["public_path"]
            and p.get("sha256") == scope["public_candidate_sha256"]
            and p.get("source_original_sha256") == scope["source_original_sha256"]
            and type(p.get("source_public_size_bytes")) is int
            and p["source_public_size_bytes"] == scope["size_bytes"]
            and type(p.get("source_public_page_count")) is int
            and p["source_public_page_count"] == scope["page_count"]
            and p.get("approval_receipt") == scope["owner_decision_reference"],
            "exact registry scope mismatch")


def resolve_candidate(root, contract, row, digest, size, pages):
    """Select reviewed scope for already byte-verified normalized intake row."""
    p = row.get("public") or {}
    matches = [s for s in scope_index(root, contract)
               if row.get("id") == s["document_id"] or p.get("pdf") == s["public_path"]
               or digest == s["public_candidate_sha256"]]
    if not matches:
        return None
    require(len(matches) == 1, "ambiguous exact candidate")
    s = matches[0]
    require(digest == s["public_candidate_sha256"]
            and type(size) is int and size == s["size_bytes"]
            and type(pages) is int and pages == s["page_count"], "exact candidate bytes mismatch")
    require_row(s, row)
    require_review(root, contract, s)
    return s


def resolve_release(root, contract, path, digest, size, *, roots, registry_path):
    """Same scope at final audit, requiring registered path and exact bytes."""
    path = Path(path)
    rels = set()
    for base in roots:
        try:
            rels.add(path.resolve(strict=True).relative_to(Path(base).resolve(strict=True)).as_posix())
        except (OSError, ValueError):
            continue
    matches = [s for s in scope_index(root, contract)
               if digest == s["public_candidate_sha256"]
               or rels & {s["public_path"], "web/" + s["public_path"]}]
    if not matches:
        return None
    require(len(matches) == 1 and not path.is_symlink(), "ambiguous or unsafe exact release")
    s = matches[0]
    require(rels & {s["public_path"], "web/" + s["public_path"]}
            and digest == s["public_candidate_sha256"]
            and type(size) is int and size == s["size_bytes"], "exact release bytes/path mismatch")
    records, _ = read_json(Path(registry_path), limit=64 * 1024 * 1024)
    require(isinstance(records, dict) and isinstance(records.get("documents"), list), "registry unavailable")
    matching = [r for r in records["documents"] if isinstance(r, dict)
                and (r.get("id") == s["document_id"]
                     or (r.get("public") or {}).get("pdf") == s["public_path"]
                     or (r.get("public") or {}).get("sha256") == s["public_candidate_sha256"])]
    require(len(matching) == 1, "ambiguous exact registry identity")
    require_row(s, matching[0])
    require_review(root, contract, s)
    return s


def _contract():
    import publication_redaction as legacy
    return json.loads(legacy.V2_INTAKE_CONTRACT_PATH.read_bytes())


def authenticated_scope_matchers(contract, scope):
    """Authenticate the existing v2 exact policy via its unchanged pilot entrypoint."""
    import publication_redaction as legacy
    require(contract.get("status") == "binding_private_intake_and_exact_public_audit"
            and contract.get("production_audit_scope_enabled") is True
            and contract.get("production_release_authorized") is False,
            "additional v2 scope not enabled")
    pilot = contract["scope"]
    tag, matchers, text_hits = legacy.authenticated_v2_intake_matchers(
        pilot["document_id"], pilot["public_candidate_sha256"],
        pilot["size_bytes"], pilot["page_count"])
    require(tag == contract["approved_policy_hmac"], "authenticated policy identity differs")
    # Cache identity binds exact scope and review evidence as well as policy.
    identity = hashlib.sha256(b"EvidenceLab-v2-reviewed-scope\x00" + tag.encode("ascii") +
        json.dumps(scope, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()
    return identity, matchers, text_hits


def scoped_v2_candidate_matchers(row, digest, size_bytes, page_count):
    import publication_redaction as legacy
    contract = _contract()
    scope = resolve_candidate(legacy.ROOT, contract, row, digest, size_bytes, page_count)
    return authenticated_scope_matchers(contract, scope) if scope is not None else None


def scoped_v2_release_matchers(path, candidate_sha256, size_bytes, *, roots, registry_path):
    import publication_redaction as legacy
    contract = _contract()
    additional = resolve_release(legacy.ROOT, contract, path, candidate_sha256, size_bytes,
                                 roots=roots, registry_path=registry_path)
    if additional is not None:
        return authenticated_scope_matchers(contract, additional)
    return legacy.scoped_v2_release_matchers(path, candidate_sha256, size_bytes,
                                             roots=roots, registry_path=registry_path)


REVIEW_PATH = re.compile(r"\.release/pending/owner-v2/([a-z0-9][a-z0-9-]{0,159})\.json")


def verify_append_index(old, new, contract, changes):
    """Only add exact scopes and their new review files in the new-PDF lane."""
    before = validate_index(old, contract) if old is not None else []
    after = validate_index(new, contract)
    require(after[:len(before)] == before, "retained exact scopes changed")
    added = after[len(before):]
    actual_reviews = {rel for status, rel in changes if REVIEW_PATH.fullmatch(rel)}
    require(all(status == "A" for status, rel in changes if REVIEW_PATH.fullmatch(rel)),
            "existing scope review is immutable")
    expected = {".release/pending/owner-v2/" + s["document_id"] + ".json" for s in added}
    require(actual_reviews == expected, "unbound exact review files")
    new_pdfs = {rel for status, rel in changes if status == "A" and rel.startswith("web/documents/") and rel.endswith(".pdf")}
    require({"web/" + s["public_path"] for s in added} <= new_pdfs,
            "additional scope requires exact new PDF in the same append")
    return added


def review_identity(contract, scope):
    # Stable before posting references; bind the exact private review record
    # and policy commitment, never any actual personal value.
    fields = {k: v for k, v in scope.items() if k not in
              ("owner_decision_reference", "review_evidence_reference", "review_attestation_sha256")}
    fields["policy_file_sha256"] = contract["approved_file_sha256"]
    return hashlib.sha256(json.dumps(fields, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()


def verify_review_authors(contract, scope, api):
    """Authenticate owner consent and a separately recorded publisher review.

    The same authorized account may record both events; this is not an
    independent human review. The exact context attestation, all-page coverage,
    private evidence digest and authenticated policy scan remain mandatory.
    """
    digest = review_identity(contract, scope)
    for field, marker in (("owner_decision_reference", "APPROVED_OWNER_V2_SCOPE_V1"),
                          ("review_evidence_reference", "PUBLISHER_CONTEXT_REVIEW_V1")):
        url = scope[field]
        require(valid_reference(url), "invalid review reference")
        number, comment = re.search(r"/issues/(\d+)#issuecomment-(\d+)$", url).groups()
        record = api("issues/comments/" + comment)
        author = (record.get("user") or {}).get("login")
        require(record.get("id") == int(comment) and record.get("html_url") == url
                and record.get("issue_url") == "https://api.github.com/repos/dusandvorak-byte/ai-advocate-evidence-lab/issues/" + number
                and isinstance(author, str) and author, "review author or comment identity mismatch")
        require(author == "dusandvorak-byte" and record.get("author_association") == "OWNER",
                "authenticated owner/publisher account mismatch")
        require(marker + " " + digest in (record.get("body") or "").splitlines(),
                "exact owner consent or publisher review record missing")
