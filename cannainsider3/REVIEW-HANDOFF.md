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


## Local private-directory adapter

Use `node cannainsider3/review-handoff-local.mjs <private-directory> <trusted-policy-sha256>` on an access-controlled local filesystem outside any public repository or synced public folder. Fixed filenames: source.pdf, public-copy.pdf, metadata.json, review.json, and AA-01.evidence through AA-14.evidence for each reported PASS. Evidence files are exact bytes, not fabricated digest placeholders. The policy digest must come from a trusted independent policy source. Do not copy the report's claimed policy hash as a trust anchor.

The adapter opens files read-only, rejects symlinks/indirect paths, bounds PDF/JSON/evidence sizes (20 MiB/128 KiB/2 MiB respectively), checks file identity during reading and matches actual evidence SHA-256. It assumes a private directory with no hostile concurrent writers; not an OS sandbox, not evidence authenticity or semantics verification, not a signature verifier. No filesystem writes or network. CLI outputs summary only; exit 0 means structurally consistent reported APPROVED, 2 means BLOCKED or REJECTED, 1 means invalid or incomplete input. None of these statuses authorize publication.

Synthetic CI at 10c054c365a98d2931c3f1315cbf5090f13f38b9, run 49010194855, job 150747232458: 22/22 passed including 8 local adapter cases. Full suite ~183 ms; local blocked fixture test ~26 ms including setup, not real-document end-to-end latency. Tested on Linux runner only. No actual private directory or production integration has been provisioned; no scanner waiver or paid service activation.
