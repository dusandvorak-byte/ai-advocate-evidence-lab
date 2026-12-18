# Durable private handoff — review gate

Scope: existing Publisher only. This patch changes the private-runtime adapter, not production Actions or owner approval.

## Recovery contract

The included `DriveCheckpointStore` implements append-only JSON phases using the owner-only Drive folder, separate short-lived scoped write credential, exact owner permission ID, SHA-256/size/version readback and duplicate/phase-gap rejection. The authenticated private runtime must wire `checkpoint_load(key)` and `checkpoint_save(key,state)` to its existing owner-only durable Drive store, with a single writer per publication queue. The key binds the exact public PDF descriptor and approved metadata digest. Save must durably commit before returning, and load must read the stored revision, not cached state. A missing, conflicting, or unverified store must fail closed. Never store Drive IDs, credentials, raw private originals, or approval evidence in public Git.

The adapter independently validates the currently authenticated exact approval, current live receipt, prior release/version, parent commits, and exact source and authorization trees. Checkpoint data is not authority. If prior production or main changed, stop and reconcile. An already-submitted exact authorization is recognized without a second ref update. A missing Git object is a blocker (unreferenced commits are not guaranteed permanent).

| Phase | Next action |
| --- | --- |
| source_ready | Verify exact source parent/tree and create authorization child |
| authorization_ready | Verify both trees, prior live version and base; submit once non-force |
| handoff_submitted | Existing Actions owns release; inspect receipt and final-readback |
| changed main/prior, missing objects or mismatched readback | Stop; no blind ref write |

The existing workflow already persists activation attempt/context and rollback anchors and offers recover/resume. Do not retry production blindly. The workflow retains its existing protected environment and exact authorization checks. This change does not convert an earlier approval into permission for changed bytes.

## Activation gate

Before merge/activation: review all changes; verify caller compatibility and provision authenticated cloud runtime with durable Drive readback, single-writer synchronization and exact approval lookup. Run an isolated end-to-end cold-start and interrupted handoff using synthetic data, then separately review production activation. Instantiate `DriveCheckpointStore(token, folder, owner_permission_id)` only in the authenticated private runtime and pass its `load` and `save` methods as checkpoint callbacks. The connector-operated publication route must explicitly integrate the same checkpoint protocol; currently this patch only changes the private adapter. Drive transport tests are synthetic and do not establish live credential or runtime provisioning. A cloud scheduler for pre-handoff tasks and automatic selection of safe production recovery are not implemented here. No VONS or ChatGPT availability should be assumed by the existing Actions after submission. Do not treat this patch as production readiness.

Local regression: `python3 test/test_private_drive_handoff.py -v`; `(cd ops/release-pipeline && python3 -m unittest -v test_publisher_capsule)`. Synthetic test interrupts after both checkpoints and after ref submission, checks tampered commit parent and changed main, and observes exactly one non-force ref update.

## Queue admission (P0 guard)

Before creating new Git objects and immediately before the non-force ref update, require the latest authorization retained on main to map to the exact verified live receipt target. An unresolved authorization (including an upload failure where old production remains live) blocks a fresh release. Check all nonterminal main Publisher run states; missing/ambiguous state fails closed. Reconciliation of an already-submitted exact checkpoint can still proceed without another ref write. Stable diagnostic codes distinguish unresolved authorization, unverified history, active run and unverified run state; no raw private exception details are needed. This is a queue admission guard, not a distributed lock or scheduler. A single authenticated private writer and separate production review remain prerequisites. Bootstrap without a verified retained authorization requires an explicitly reviewed baseline; never manufacture one.

## Cloudflare web-only blocker — 2026-12-17 verified diagnosis

The exact Charter 77 run `50160770157` completed its authorization and public revision, but the web-only upload failed at `wrangler versions upload --strict`. Its GitHub job log reports a conflict because the Worker had previously been modified through Script API; no activation-attempt or recovery-context artifact was produced. Do **not** retry that run's production job blindly, remove `--strict`, or regard `--keep-vars` as proof that binding inheritance is safe. The document-only lane already uses the direct Cloudflare Versions API with strict inherited bindings; the audited web-assets lane still uses Wrangler's asset-upload mechanism. These are technically different asset transports, and a code-only Versions API upload does not upload new static assets.

Before replacing web-assets transport, perform an isolated provider-supported integration proof that uploads actual immutable audited assets, preserves ASSETS and DB resource bindings, route patterns and Worker runtime settings, and creates a single inactive version with no traffic switch. Retain the exact version ID and digest-bound audited artifact, compare the pre/post provider resource shape, and simulate crash/lost response without a second upload. If the direct Versions API cannot accept the audited static asset payload, leave the production web-only lane blocked and obtain a supported Cloudflare asset-upload migration route—never silently deploy code without the Charter article bytes. A separate owner review remains mandatory before enabling this in protected production.

## Web-only recovery changes on the review branch (2026-12-18)

This section supersedes the earlier description of the web upload transport on this branch. Production activation remains subject to separate review. Only the existing protected production job may initialize the two checkpoint tables and their reservation trigger. A read-only preflight accepts an empty schema or an exact prefix of the pinned DDL for a zero-document release. Preparation verifies live D1 and both hosts, runs only missing statements, checks each result and preserves existing reservations. Existing incompatible schemas and foreign triggers stop publication. The document lane still requires its original checks.

An unacknowledged version POST allows bounded reads for the immediately following version with the same per-request random message and manifest tag while the active Worker remains pinned. Asset buckets and version creation are never resent. A process crash before saving trusted activation artifacts, an unresolved reservation, a missing candidate or any ambiguous identity requires reconciliation. A version from another account, including a sandbox version, cannot serve as the production candidate.

For an interrupted run with trusted artifacts, web-only resume checks the D1 checkpoint, the precise approved archive, both live hosts, the unchanged D1 snapshot and the candidate-specific preview before entering the existing activation transaction. It performs no D1 pointer mutation or document replacement. An unavailable preview blocks resume. The Publisher does not enable public previews or use the live site as a substitute. The initial production path continues to require the independent post-switch readback and verified rollback. Automated handling of a lost response within a run does not schedule another workflow or authorize an unattended production retry.
