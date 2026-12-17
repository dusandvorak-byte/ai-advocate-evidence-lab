# Publisher optimization log — 2026-12-17
OPT-001: dedicated D1 token verified in run 49950147861; Worker/R2 authority unchanged.
OPT-002: bounded SQL chunks, ordered reconstruction, immutable release rows; local regression passed. D1 remote acceptance pending.
OPT-003: large synthetic Unicode registry regression passed; actual production snapshot acceptance pending.
OPT-004/006/007: duplicate checks and legacy triggers still require audit; no trigger disabled yet.
OPT-005: single existing Publisher retained; no additional production writer.
OPT-008/009: original four-PDF transaction and dual-host readback pending.
OPT-010: this log records changes and remaining work.
OPT-011: Drive checkpoint exists; automatic backup pending.
Local validation: D1 runtime regression and 38 activation tests passed. No production mutation performed.

## Historical registry divergence — P0.1–P0.3 (2026-12-17)
- Compared original authenticated activation context from run 49939020310 attempt 1 (416 live rows) against exact target 38cea880cbe41d979d853c79269c2c2f7b7e820e (420 rows). 47 historical rows differed; 23 had different PDF SHA-256 values, 24 dropped publication_origin, 7 dropped title_en. All 23 differing live SHA values agree with the prior API hashes and paths. No historical repair was authorized by this append.
- Both production hosts still reported rollback Worker ac8b6094-7191-4ece-a1c0-9708c3d6ab1a. Both returned the same Slalom snapshot: 291 rows versus 282 in the Git target, 9 missing rows and 43 changed shared rows in Git (numbering, PDF hashes or copy kind).
- Root cause: immutable runtime D1 staging consumed raw Git projection instead of the exact prior public projection and approved delta. The existing strict prior-row check correctly rejected this.
- Fix: preserve exact prior public canonical rows; admit only authorized manifest delta, keep legacy publication origin and projection counters. Preserve live Slalom substrate and replay the reviewed projection. Bind the corrected snapshot digest and Slalom digest to the durable resume anchor. A guarded recovery-only replacement archives the exact stale, inactive Git-derived attempt; active or foreign rows cannot be replaced. Existing exact authorization, R2 proof and rollback checks remain unchanged.
- Local regression: 416 historical + 4 new rows, 47 differing historical rows, guard against active/foreign snapshot replacement, no pointer switch, idempotent retry, SQL byte limit. Production acceptance and Slalom replay against the actual data are not yet certified. Do not retry production until tests and CI pass.
- OPT-004/006/007, PR #455 and #458 remain separate follow-up work. No new writer and no new PDF upload.
- Isolated acceptance on the real GitHub Actions artifact 17065047764 (materialized archive SHA-256 719939e4d55112b2b9dcd6c979a6358138aff38738a3f4a7fe1a1302211b9588), exact Git blob 8156aa8c311f4e90a417f05dd6cf14fe3843fd4b, exact live 291-row Slalom and reviewed projection: PASS. SQLite staged 420 rows, preserved all 416 prior canonical rows exactly, inserted four approved rows, archived the exact inactive stale snapshot, and kept the pointer unchanged. Repeating the same repair was idempotent. Largest SQL line 8597 bytes. Corrected snapshot SHA-256 6cf92e7b71b3136e1863c82e229422e4a989f505e0690f791161afd6a2e4b44a. Reviewed JS projection reproduced the entire 291-row public Slalom snapshot exactly. Local activation suite: 41 passed. Production verification remains pending.

## Integrated recovery and editorial checkpoint (2026-12-17)
- PR #497 diagnostic merged; PR #498 historical-state repair merged as b09eb2535a23f3f6c51c0558fba9602ecc611253. Main contract-only CI 50038982700 succeeded, production skipped.
- PR #455 merged as 278bc7375fee4362bdd732b53639867308322442. Historical audit routing now separates the explicit cloud-only paths, still rejects unreviewed changes and retains checks for PDF/privacy/shared policy. All 8 PR CI runs passed. Historical trigger retirement is not yet complete.
- PR #458 merged as 0443dc0ad722e9893f5a4145e067daea1d167ab8. Both archive indexes, EN latest-news and bilingual navigation link to the full article; Czech and English author content preserved. All PR CI runs passed. Public article deployment not verified.
- OPT-004: cloud activation retains exact prior-row, revision, Slalom, asset, control-plane and final independent verification. Skip the first redundant PDF download pass only inside that mandatory final verification path; final receipt must cover both hosts, counts, all changed documents and all PDF bytes. For four append-only documents this avoids 16 duplicate GETs. In resume rollback, skip repeated full registry/asset readback only after the same rollback completed successfully; control-plane and D1 pointer must still match. 41 activation tests and production-sized D1 regression pass locally.
- Production recovery has not started: the latest confirmed workflow_dispatch run is still 49955353230 (failed, rollback confirmed). Two browser submissions did not produce a run ID. Do not retry blindly or upload PDFs again. Exact intended resume: run 49939020310 attempt 1, authorization 141af173cde1bc55f875dff81eab3f63a618e5ee, original target 38cea880cbe41d979d853c79269c2c2f7b7e820e. No new production mutation observed.
- Web-only publication still requires a safe asset overlay contract: the upload path references an absent versioned-preview-worker.mjs and the document-only final verifier returns no_document_delta for zero additions. Rebuilding the whole historical asset tree from Git risks replacing live historical PDF bytes (23 differing SHA-256 values). Preserve exact live assets and allow only audited changes before permitting the editorial production release.
- Private owner-only Drive backups (SHA-256 verified):
  - PR498: 1W8ZpVnhheFku4hpipj5dmcj9a8tlYvLG, 04a574cf418f52f54ac448340a29c30e12c1af0a8bb2e8f99ff7522ff76e000a
  - PR455: 1HAjCuKAGoTLbLVW4vXZp1pO9o5fSm5BZ, c490cdfe45e0ab183a9b6324aa239f08120c6a4d81c3e80e5b4ccb54b9f439cb
  - PR458: 1UuSh2HfU3-DbDU2xDhgJaX_VZR3wWB5b, 55c4747c07e5b627d8b8b5c873a6018a6c4dfe153115658c2a38862711e525ec
