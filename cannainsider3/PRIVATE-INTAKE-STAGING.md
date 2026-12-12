# Private intake staging: deployment boundary

2026-12-12: isolated D1 database cannainsider-staging-intake-db, EU jurisdiction. Existing private R2 bucket cannainsider-staging-private has r2.dev access disabled and no connected custom domains. Public R2 also has no direct public domain. The public Worker binds only the public database and public bucket.

The schema private-intake-staging.sql is synthetic-only; source keys are constrained to test-only/quarantine/. It is NOT a production identity or signature verifier. Approval JSON is a storage field, not evidence of valid approval. Real originals remain prohibited until independent authenticated identity and scanner integrations, signed exact-copy receipt issuance, authorization, retention and restore checks are complete.

Live infrastructure smoke test: synthetic 1063-byte PDF, private R2 upload/readback exact SHA-256, isolated D1 quarantined row, attempted unapproved job rejected, private and unregistered public routes HTTP 404, zero matching public rows. Test-only fixture retained for traceability; no actual legal data entered the private cloud storage in this test.

Publication lock is deliberately non-expiring; interruption requires explicit reconciliation. No automatic takeover or public write. Cross-store atomicity, authenticated private adapter, final receipt validation, and recovery procedure remain deploy gates. Do not bind this database to the public Worker or run the schema against the existing public database.
