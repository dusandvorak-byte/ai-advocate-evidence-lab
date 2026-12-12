# Approval Authority handoff — review only

The handoff is a private exchange between preparer and independent reviewer, not a publication receipt or a public endpoint. The prototype is deliberately isolated from FastPublish and production trust.

Input: exact source PDF bytes, exact derivative PDF bytes, exact UTF-8 metadata JSON bytes, UTF-8 review JSON bytes, and trusted caller's expected policy SHA-256. All digests are lowercase SHA-256 of exact bytes. Metadata must include document_id and public_sha256 matching the report. The current module validates identity, not semantic correctness of metadata.

Review JSON fields:
- schema_version: 1
- review_id: EL-AA- followed by uppercase letters/digits/hyphens
- document_id: canonical doc- identifier
- source_sha256, source_byte_length
- public_sha256, public_byte_length
- metadata_sha256, policy_sha256
- checks: exactly AA-01 through AA-14, each once, with id, status (PASS/BLOCKED/FAIL), evidence_sha256 (digest for PASS; null otherwise)
- verdict: REJECTED if any FAIL; BLOCKED if none fail but at least one BLOCKED; APPROVED otherwise.

A PASS evidence digest is a reported reference, not proof the test was independently performed. Evidence artifacts must be reviewed/authenticated independently. Missing evidence must not be fabricated. Prior narrative reports need a new structured export; do not infer missing policy digest or evidence digests. Scanner AA-11 remains BLOCKED if not independently performed. Never treat a generic AI verdict as a signed production authorization.

Output contains only review handoff identity, digests, reported verdict, blocked/failed check IDs, next_step, and publication_authorized:false. An all-PASS report still requires independent authenticated authorization. No network, persistence, uploads, production keys, scanner bypass or state transition.

Test run 49009819764 at commit 3f5fc23e9436db3f1a9710472716aa5a2c72e412: 14/14 pass. Benchmark 1000 tiny synthetic checks in 46ms; not large-file or production latency. No real private document tested. Next: private exchange adapter, actual evidence verification and authorization identities, atomic publication metadata, end-to-end measured release after authorized approval. No paid scanner service activated.
