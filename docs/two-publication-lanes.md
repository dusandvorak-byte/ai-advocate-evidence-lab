# Two publication lanes (CannaInsider Publisher)

The **new** and **archive repair** queues are separate private preparation
inventories, not independent deployers. Never place either private inventory,
source PDF, or a not-yet-reviewed candidate in the public Git repository.

- New lane: the existing append-only path. New ID, new PDF, source manifest
  addition, English metadata. No replacement is permitted here.
- Repair lane: one reviewed replacement supplement per release. Existing ID,
  existing PDF URL, exact prior public SHA-256, exact replacement SHA-256,
  original SHA-256, page count, size and fidelity. Stable dates, titles,
  recipient metadata and ID. Separate explicit owner and independent
  content-review references are required. No mixing both lanes in a commit.
  The ordinary authenticated PDF scanner and exact release authorization
  remain unchanged. Current policy may block even a legitimate original;
  do not rewrite it or bypass the scanner to make the check pass.

Use `scripts/publication_queue.py --queue-dir <private-dir> init-new --inventory <private-inventory.json> --registry <verified-live-registry.json>`
and `init-repair --audit <private-audit-candidates.csv> --index <private-sha-index.json> --registry <verified-live-registry.json>`.
`status both` reports only counts. Initialization is exclusive and never
overwrites an existing queue. The five previously published December copies
remain on owner hold in the repair queue. All imports start unauthorized.

## Exact repair receipt

A repair supplement is named
`project-memory/documents-2026-supplement-repair-<batch>.json` and is
added to the existing binding document-sources manifest with role "batch".
The shape is `{"schema_version":1,"publication_lane":"archive_repair","documents":[...],"repairs":[...]}`.
Use the already verified **final** public registry as the baseline, not a
raw source record. A receipt contains `id,path,old_sha256,new_sha256,source_original_sha256,size,pages,fidelity,owner_approval,independent_review`.
The fidelity is either `byte_identical` or `targeted_redaction`. Use
`publication_repair.patch_for(old_record, receipt)` to compute the sole
authorized metadata patch. The receipt digest is computed by
`publication_repair.review_identity(receipt)`. The owner and independent
reviewer must each actually review the exact candidate privately, then
author the respective line `APPROVED_ARCHIVE_REPAIR_V1 <digest>` and
`REVIEWED_ARCHIVE_REPAIR_V1 <digest>` in separate authenticated GitHub
comments. Generic code reviews are not PDF content reviews. Do not write
the attestation on behalf of an independent reviewer.

Only already-reviewed, public-safe bytes may be staged in a public Git
branch. The trusted pipeline verifies the two comment identities, exact
audited prior PDF hash, replacement hash/size/page count, unique ownership,
all unchanged registry records and complete PDF inventory. Specialized
generator receipts, held IDs, and exact prior batch pins are not eligible
for the generic lane; they need a separately reviewed path. The full
existing final audit and exact release approval still run. Generic full recovery is intentionally blocked after any archive repair is
introduced in source history or published in gh-pages. A dedicated reviewed
reconstruction path must be implemented before that recovery is allowed.

The production release remains serialized. An unresolved private repair
does not block a new publication. Do not merge a repair candidate with
unfinished privacy/technical evidence. Cloudflare must mirror only an
already published, verified GitHub release; until the replacement overlay
is deployed and live readback passes, do not claim a cross-domain repair.

