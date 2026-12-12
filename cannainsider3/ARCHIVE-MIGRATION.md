# CannaInsider 3.0 archive migration preview

Owner direction: replace the old publication mechanism, not the evidence archive. Do not remove gh-pages or disable its deployment until complete route/content parity, native publication, privacy checks and rollback have been verified.

Pinned prior public release: gh-pages 69a15a580ad403ad425ac23cf13986e3224a87b5. Verified export: 1867 file paths, 844 PDF paths including aliases, 923 distinct Git blobs, 249967872 bytes. Local exact SHA-256 manifest 3af7b373b60b2c00c473afbe0cb51cf3b7c8024beac63f4cbaf60f65eb7a2223. Only previously published public bytes, no private source. Git archive conversion was rejected on a length mismatch; use exact git cat-file blob export instead.

Independent preview Worker cannainsider-3-archive-staging: immutable Cloudflare Static Assets baseline, read-only existing staging public D1 and R2, no external origin fetch, no private binding. Preserve root, legacy repository prefix and web paths. Frozen assets take priority over conflicting dynamic paths. Native chronology and FastPublish view are separate; they are not yet a full historical registry. No custom domain or production routes. Noindex preview.

Cutover blockers: full live hash/route parity (including legacy links and browser UI), complete native metadata migration, new document workflow with genuine approval and scanner, verify December backlog, independent deployment/rollback drills. No deletion of old evidence or publication history. Keep existing PR #378 correction independent while transitioning. Static snapshot publication is one-time migration, not per-document work. Analytics remain isolated.

## Live deployment and verification, 2026-12-12

Cloudflare version df4daed8-3159-4ebc-860f-3c76f2b57d4b. Upload 86.04 s, trigger deployment 1.65 s. Service https://cannainsider-3-archive-staging.openroyalacademy.workers.dev. Sample 19/19 checks; full live GET SHA-256 parity 1867/1867 files plus 10 route/boundary/native checks, total 1877/1877, 0 failures, 53.836 s. Native view /fastpublish/ currently lists 3 documents only. No production domain cutover or old workflow retirement. The exact manifest is stored with this revision; verify its pinned SHA before reuse. No public assets or credentials committed in this migration change.
