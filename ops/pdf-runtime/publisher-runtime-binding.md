# Publisher-bound structural checks

This code does not change the installed Publisher, activate a runtime, or
authorize a publication. The existing Publisher must explicitly adopt this
package and provide trusted pins from its reviewed installed configuration.
Do not take pins from a PDF, batch message, or uploaded intake file. Synthetic
test data is not authenticated private intake.

A trusted installed configuration binds exactly one local copy of a promoted
registry image by immutable digest, the inspector module bytes, and the scoped
Poppler-free policy bytes. The binding is JSON with exactly these five fields:

- `schema`: `cannainsider-publisher-runtime-binding-v1`
- `backend`: `qpdf-pypdf-pymupdf-poppler-free-v1`
- `image`: the approved exact `ghcr.io/dusandvorak-byte/ai-advocate-evidence-lab/pdf-runtime@sha256:…`
- `module_sha256`: the approved inspector file SHA-256
- `policy_sha256`: the approved scoped policy file SHA-256

The connecting Publisher supplies the separately approved binding file hash
and the SHA-256 of the authentic intake receipt it just verified. Run
`run_isolated_pdf_preflight.py` with its ordinary exact image/input pins,
plus `--publisher-binding`, `--trusted-binding-sha256`, and
`--authenticated-intake-sha256`. Bound mode rejects development flags and
unapproved image, source, policy, or intake changes. It attests process and
network isolation, uses a read-only mount, rechecks original bytes and source
revision, and verifies cleanup before writing an evidence file.

A bound structural result is not production readiness, policy authentication,
a privacy decision, consent, or a release authorization. No automatic
anonymization, no new Publisher, and no new publication path is introduced.
Before activation, test the actual private connection with the exact installed
configuration, capture its receipt, confirm a rollback target, and require the
existing contextual, duplicate, authorization and live verification gates.
