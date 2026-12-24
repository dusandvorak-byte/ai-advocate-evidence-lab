# CannaInsider.eu authoritative document release gate (#437)

**Production acceptance is CannaInsider.eu, never GitHub Pages.** The legacy source workflow keeps its name for compatibility but its success means audited transport to gh-pages only. A second read-only workflow is the production acceptance gate. Both new and archive-repair lanes use the same gate.

- The source inputs are the exact published registry and the last successful production readback receipt. The initial 404-record source commit is a bootstrap boundary, not a new verification claim for the historical archive.
- Verify only new/changed public records, with exact public byte length and SHA-256 for new/changed PDFs; metadata-only deltas check registries, chronology links and HEAD without downloading unchanged PDF bodies. Existing public URLs cannot silently move or disappear.
- Apex CannaInsider.eu is checked first, followed by www. Both normal and /web PDF aliases, both public registries, both chronology languages and a common live runtime version must agree. Any mismatch fails the production gate. No fallback to GitHub Pages.
- Only a fully successful gate produces the receipt artifact and advances the delta baseline. Failed/missing or expired receipts never advance it. The no-document-delta case does not claim another publication.
- The transport workflow triggers an initial independent production check. It may fail while Cloudflare is still synchronizing; this does not invalidate the trusted source artifact or block mirroring.
- After Cloudflare has deployed, the existing publisher must invoke `gh workflow run cannainsider-production-readback.yml --ref main` (or rerun the pending check) and only report production success after its green gate and exact receipt. The publisher must not treat the source workflow success alone as end-to-end success. This dispatch still needs wiring in any external publisher/plugin not in this repository.

## Verified rehearsal

2026-12-14 11:55:29 UTC: read-only local exact delta test against live apex and www, source baseline 58154c90eb0f9d6950eac8f780b14056e7191808, target 7b91b53719e07c1b46ae2bbd2d99e31514019e60, runtime 112255f7-8742-424b-b67d-3c76d8d887a3, 407 live registry entries on each host, 3/3 exact changed documents verified, no historical PDFs redownloaded. Five regression tests passed. This is a local rehearsal receipt, not a GitHub Actions run receipt.
