# Automatic activation of an exact public mirror append

This helper implements the remaining Worker activation step of the existing
CannaInsider Publisher. It is not a second publishing channel or a new PDF audit.

## Invocation

Run from the reviewed checkout of cannainsider-3-staging, using the existing
authorized VONS environment and private working directories. First run the
existing sync-public-mirrors.py with --stage-r2. For a nonempty staged result,
review and merge the existing one-file manifest PR. Keep the generated
legacy-public-mirror.json bytes exact (including final newline).

```powershell
python cannainsider3/activate-public-mirror.py --sync-dir <SYNC_OUTPUT_DIR> --expected-gh-pages <EXACT_GH_PAGES_SHA> --expected-staging <EXACT_CURRENT_STAGING_SHA> --manifest-pr <MERGED_MANIFEST_PR> --checkout <EXISTING_REPOSITORY_CHECKOUT> --config <EXISTING_AUTHORIZED_PRODUCTION_WRANGLER_JSON> --wrangler <EXISTING_WRANGLER_JS> --state <PRIVATE_PERSISTENT_ACTIVATION_STATE_JSON> --activate
```

Omit --activate for a read-only activation plan. A no_append_delta receipt
requires only --sync-dir and the two exact SHAs; no Wrangler deployment or
manifest PR is performed. The prior exact production receipt is validated.
For pending activation use the original reviewed merged manifest PR, not
another duplicate PR. For a new append, the manifest PR must merge on the
exact sync staging base. Any movement requires a fresh plan, not blind retry.

## Safety boundary

- Bootstrap code is the proven production tree 6beea3b53c3d5a697f1fbe1114af5644a50e2221,
  active Worker 112255f7-8742-424b-b67d-3c76d8d887a3, tag three-public-mirrors-0df7598.
  Only the reviewed append manifest and the pinned test-only count assertions
  are overlaid on that tree. Never deploy the unrelated staging runtime,
  including the unconfirmed Slalom changes. A future intentional runtime
  upgrade must independently establish a new production anchor before using
  the helper again. The exact reviewed Slalom candidate uses code
  `0cc6a6b56df70d70a0f21c39a02911bedf6917fd`, version
  `e96784ce-64f0-4681-add0-27442adac4ff`, tag `slalom-409-0cc6a6b56df7`.
  The helper recognizes both anchors; it migrates the persisted 409 state
  only when its exact prior version, manifest, config, source and count
  match the pinned transition and the candidate is actually active. A
  candidate upload or merge alone never changes the active anchor. Subsequent
  append uploads retain the selected runtime, including Slalom. Before the
  runtime-only deployment, verify the live registries and all twelve Slalom
  surfaces, the previous receipt and exact provider metadata, and keep the
  old version available for verified rollback. The original document receipt
  remains evidence for its exact document target, not a new document release.
- Verify the original archive byte identities, exact source transport and
  audit receipt, previous production receipt, current live registries and R2
  readback coverage. Require a completed review by the existing Codex bot for
  the exact manifest PR. No new review service.
- Reuse the authorized production configuration. Check the actual provider
  version, bindings and runtime metadata before activation. Upload the
  candidate as a version first, using Wrangler structured output; activate
  at 100% only when the exact guards remain true.
- Retain the prior version. If the live check fails, restore it only while
  this helper's version is still active, and verify both domains. A lost
  acknowledgement or ambiguous control-plane response is a stop condition,
  not a reason to retry deployment. The local lock cannot replace the
  existing single-writer rule across computers.
- Keep the private state path persistent across successful releases. An
  activation-attempt.json is written in the private work directory before
  switching traffic. If state writing fails after activation, reconcile the
  exact attempt against the provider and live registries; never guess an
  active version or overwrite another writer. No private config, secrets or
  activation state belongs in the public Git tree.

After worker_live_readback_verified, run the existing
cannainsider-production-readback.yml final production gate and verify the
exact receipt. The activation script does not issue that receipt or claim
complete publication. A nonempty deferred list still requires its separate
approved repair/metadata lane.

## Verification

python cannainsider3/test_activate_public_mirror.py -v

Nine unit cases cover exact append, pending activation, refusal of unrelated
or already-live changes, actual review identity, provider status shape,
propagation delay, rollback and rollback readback, concurrent writer,
lost acknowledgement and exact PDF readbacks. These are isolated tests, not
proof that the current authenticated Wrangler executor is operational.
The first real nonempty activation still requires the live provider and
existing production gate. No deployment is needed merely to test an
unchanged release.
