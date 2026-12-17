# Durable private handoff — review gate

Scope: existing Publisher only. This patch changes the private-runtime adapter, not production Actions or owner approval.

## Recovery contract

The authenticated private runtime must wire `checkpoint_load(key)` and `checkpoint_save(key,state)` to its existing owner-only durable Drive store, with a single writer per publication queue. The key binds the exact public PDF descriptor and approved metadata digest. Save must durably commit before returning, and load must read the stored revision, not cached state. A missing, conflicting, or unverified store must fail closed. Never store Drive IDs, credentials, raw private originals, or approval evidence in public Git.

The adapter independently validates the currently authenticated exact approval, current live receipt, prior release/version, parent commits, and exact source and authorization trees. Checkpoint data is not authority. If prior production or main changed, stop and reconcile. An already-submitted exact authorization is recognized without a second ref update. A missing Git object is a blocker (unreferenced commits are not guaranteed permanent).

| Phase | Next action |
| --- | --- |
| source_ready | Verify exact source parent/tree and create authorization child |
| authorization_ready | Verify both trees, prior live version and base; submit once non-force |
| handoff_submitted | Existing Actions owns release; inspect receipt and final-readback |
| changed main/prior, missing objects or mismatched readback | Stop; no blind ref write |

The existing workflow already persists activation attempt/context and rollback anchors and offers recover/resume. Do not retry production blindly. The workflow retains its existing protected environment and exact authorization checks. This change does not convert an earlier approval into permission for changed bytes.

## Activation gate

Before merge/activation: review all changes; verify caller compatibility and provision authenticated cloud runtime with durable Drive readback, single-writer synchronization and exact approval lookup. Run an isolated end-to-end cold-start and interrupted handoff using synthetic data, then separately review production activation. The connector-operated publication route must explicitly integrate the same checkpoint protocol; currently this patch only changes the private adapter. A cloud scheduler for pre-handoff tasks and automatic selection of safe production recovery are not implemented here. No VONS or ChatGPT availability should be assumed by the existing Actions after submission. Do not treat this patch as production readiness.

Local regression: `python3 test/test_private_drive_handoff.py -v`; `(cd ops/release-pipeline && python3 -m unittest -v test_publisher_capsule)`. Synthetic test interrupts after both checkpoints and after ref submission, checks tampered commit parent and changed main, and observes exactly one non-force ref update.
