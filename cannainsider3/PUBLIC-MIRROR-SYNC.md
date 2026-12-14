# Incremental public mirror synchronization

Use the already authorized source publication, not the private intake or a new PDF audit.

## Existing publisher entry point

From an exact reviewed checkout of `cannainsider-3-staging`, resolve current gh-pages and staging SHA, and the successful actual transport run for that exact public tree. On the existing authorized workstation use:

```powershell
python cannainsider3/sync-public-mirrors.py --expected-gh-pages <public-sha> --expected-staging <staging-sha> --publication-run <actual-transport-run-id> --output <new-private-working-directory> --stage-r2 --wrangler <existing-wrangler-js-path>
```

Omit `--stage-r2` and `--wrangler` for a read-only plan. The helper uses the latest unexpired successful existing CannaInsider production receipt as delta baseline, the successful actual transport and exact audit provenance, current apex/www registry identity, and immutable Git blobs plus both GitHub PDF aliases. It transfers only newly approved public bytes that are not already mirrored. Existing R2 objects are read back rather than overwritten. New keys are written only after explicit absence, then freshly read back. No PDF scanner, new authorization, database write, new server or token is involved.

- `no_append_delta`: no new upload, no PR, no deployment; cite the prior exact production receipt only if its target equals current gh-pages. A later source commit with already-live records still needs the existing production readback.
- `staged`: the generated manifest is an append-only candidate; existing descriptors stay intact. Verify the receipt and exact staging/source SHAs again; use the existing reviewed manifest PR path. If only `pending_activation` is present, do not append duplicate descriptors or open a second equivalent PR. Reuse the current reviewed staging state.
- `prepared`: a read-only plan, not an R2 readback or activation receipt.
- `deferred_only` or nonempty `deferred`: report unresolved IDs, use the separate existing archive-repair/metadata route for existing-ID changes; do not silently claim the whole release is complete. A deferred record does not prevent preparation of independent eligible new records.

After exact manifest review and merge, use the existing Worker configuration and authorized version upload/deploy procedure. Keep the prior version for rollback; do not deploy if unrelated changes or competing writer activity are detected. Verify both live registries and new PDF aliases, then use `gh workflow run cannainsider-production-readback.yml --ref main --repo dusandvorak-byte/ai-advocate-evidence-lab` if an exact successful receipt does not already exist. Only that receipt confirms production publication. A Slalom-only or CSS change does not require the PDF audit.

The helper serializes R2 writes on the existing workstation, but does not claim a distributed lock or autonomously approve/deploy a Worker. Continue to serialize the existing production writer and recheck versions. The existing private publisher skill orchestrates those reviewed steps; no new recurring manual owner approval is required for unchanged, already-approved public copies. Cloudflare activation and the next nonempty end-to-end run remain separate from this transfer helper.

## Tests

`python cannainsider3/test_sync_public_mirrors.py -v`

The tests cover append-only selection, independent repair deferral, no-op, already-live and staged rows, missing prior IDs, path collisions, missing exact approval, and R2 no-overwrite/readback behavior. Historical exact mirror pins are retained while append-only count assertions no longer need per-release edits.
