# Canonical private PDF preflight — proposed integration

This module relocates the candidate structural inspection into the existing
Publisher source tree. No new publisher, scheduler, public storage path or
public deployment workflow is introduced. It preserves the restrictive hybrid
xref, raw action, signature, sealed-byte, parser and budget checks; it accepts
a separate authenticated intake receipt at the `inspect` boundary. The
`inspect_structure` boundary is deliberately development-only and does not
require or manufacture an intake receipt.

The QPDF CLI remains supported. A runtime with a provisioned, verified QPDF
shared library can instead use the documented QPDFJob C ABI for the exact
`--check` job. This is executed as a bounded child process, not in the parent
parser process. Warnings and nonzero exit codes remain failures. This is not
a QPDF version or vulnerability attestation; the deployment runtime must be
verified. Linux UAPI seal constants are used when the Python build does not
export them. Actual kernel seal readback is mandatory in both cases.

Synthetic tests (no production secrets or private documents):
```sh
python test/test_private_pdf_preflight.py -v
python test/test_private_pdf_parser_output.py
# For an explicitly verified native library runtime, set:
# CANNAINSIDER_TEST_QPDF_LIBRARY=/absolute/path/to/verified/libqpdf.so
```

The Python module and policy here are a **review candidate**, not the active
main contract. Both the development-only flag and authorization=false are
preserved. To adopt: review source and runtime isolation, bind the exact
canonical code and policy hashes on main and update the existing owner-only
plugin to retrieve the canonical bytes via the authenticated source reader.
Only after readback confirms adoption may the obsolete bundled inspector be
removed. Preserve the existing connector, contextual privacy review,
semantic duplicate checks, exact metadata/owner approval, and public capsule
workflow. The older pinned path must fail closed until the migration is
complete. No production authorization or source document is included here.
