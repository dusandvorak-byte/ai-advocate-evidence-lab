# P6 operator preflight (local only)

The tool operator-pdf-preflight.py runs Microsoft Defender custom scan without remediation, exact SHA-256 checks before/after, and conservative PyMuPDF structural checks. It is not a sandbox, is not an approval issuer and must not be used on unknown incoming or private documents. No publish workflow depends on it. Run only on a synthetic fixture or already-public approved copy with a pinned digest.

Actual Windows VONS checks on 2026-12-12: Defender on-demand scan succeeded despite disabled real-time protection; engine 1.1.26110.6, definitions 1.465.60.0 updated the same day. Synthetic 1063 B PDF preflight 1226 ms; already-public Annex 3 (302215 B, SHA256 9e1d37506d0d991a17cb91c7dae43ceccbb4c531c3f0d0f6d947323afd57eea6), 4 pages, preflight 229 ms. Both exit 0 and unchanged hashes. These are preflight results, not full sandbox, independent attestation or privacy review.

The scanner service must still run inside an isolated least-privilege environment, with bounded CPU/memory, restricted network and verified sample submission policy, independent signing keys and an audit trail. The real identity provider, role provisioning and authenticated receipt issuance remain unconfigured. No change to endpoint protection settings, no deployment of public or private HTTP endpoint and no new legal document publication in this step.
