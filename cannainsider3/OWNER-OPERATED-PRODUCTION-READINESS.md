# Owner-operated FastPublish — production readiness

## Verified owner approval

GitHub REST approval history for run 49013043139 returned state approved by account dusandvorak-byte (numeric ID 306335470), for environment fastpublish-authorization-pending (ID 30542099858). Run attempt 1, exact commit ba073a60808ccdbdd8a8bc9b4ece8ca400b22cb0, workflow ID 451424429, job 150756644380 completed successfully 2026-12-12 18:59:26 UTC. Job start 18:59:24 UTC. This is a real owner approval of the no-write rehearsal only, not a document authorization or an independent human privacy review. The API response does not establish exact approval time or MFA for that approval.

## Approved usability model

Dušan is the single human operator and final owner decision-maker. Automated publication must execute the exact authorized release, without a second technical operator. AI-assisted independent review is a distinct review process, not proof of a separate human signer. Existing production security requirements are not removed by this document.

## Remaining production blockers

- The existing approved-copy receipt accepts staging scope only, requires four distinct actors and two distinct trusted signing keys. The owner-operated GitHub gate does not satisfy those conditions by itself.
- The scanner verifier accepts staging keys and test-only object paths. A clean synthetic test is not evidence for a real document. Real required scanner evidence must be verified before an actual release. No paid scanner is provisioned and no waiver is implied.
- The existing private bridge writes only a publication row. Local transactional metadata tests are not a deployed integration. Exact generic issue-date persistence remains unresolved.
- No production private publisher, production signing trust, or privately verified document-level authorization is deployed. No production credentials should be attached to this public-repository rehearsal environment.

## Release acceptance

Before enabling a production write path, a separately reviewed owner-operated authorization contract must distinguish owner consent from genuine independent review and bind exact document bytes, metadata, applicable policy and actual evidence. The authenticated request must identify the exact immutable revision, not just a branch or an unbound GitHub run. A separate restricted private execution service must enforce the current requirements and recheck them at commit, preserve D1 atomic metadata writes, verify exact R2 readback, reconcile ambiguous outcomes and record both production domains' readback. No synthetic approvals may authorize real files. Only a genuine release within 120 seconds after valid approval closes the latency target. Historical archives and rollback remain intact.

This is a readiness record, not a new authorization issuer, policy waiver, or deployed publisher.
