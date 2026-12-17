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
