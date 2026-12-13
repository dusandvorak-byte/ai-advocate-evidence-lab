-- Reviewed proposal only; apply after native-release-authorization.sql.
-- Same existing D1. No initial active epoch, no automatic production enable.
-- Every policy, signer, owner-role or evidence invalidation MUST retire the
-- current epoch in this ledger BEFORE the change is effective. In-flight
-- publications either commit before that transaction or fail closed after it.
-- New epochs require independently provisioned trust and evidence; never reuse.
CREATE TABLE native_release_authority_epochs (
 epoch_sha256 TEXT PRIMARY KEY NOT NULL CHECK(length(epoch_sha256)=64 AND epoch_sha256 NOT GLOB '*[^0-9a-f]*'),
 policy_sha256 TEXT NOT NULL CHECK(length(policy_sha256)=64 AND policy_sha256 NOT GLOB '*[^0-9a-f]*'),
 signer_sha256 TEXT NOT NULL CHECK(length(signer_sha256)=64 AND signer_sha256 NOT GLOB '*[^0-9a-f]*'),
 state TEXT NOT NULL CHECK(state IN ('active','retired'))
);
CREATE UNIQUE INDEX native_release_one_active_epoch ON native_release_authority_epochs(state) WHERE state='active';
CREATE TRIGGER native_release_epoch_initial BEFORE INSERT ON native_release_authority_epochs
 WHEN NEW.state<>'active' OR EXISTS(SELECT 1 FROM native_release_authority_epochs WHERE epoch_sha256=NEW.epoch_sha256 OR state='active')
 BEGIN SELECT RAISE(ABORT,'fresh authority epoch required'); END;
CREATE TRIGGER native_release_epoch_transition BEFORE UPDATE ON native_release_authority_epochs
 WHEN OLD.state<>'active' OR NEW.state<>'retired' OR NEW.epoch_sha256 IS NOT OLD.epoch_sha256
 OR NEW.policy_sha256 IS NOT OLD.policy_sha256 OR NEW.signer_sha256 IS NOT OLD.signer_sha256
 BEGIN SELECT RAISE(ABORT,'authority epoch may only be retired'); END;
CREATE TRIGGER native_release_epoch_retain BEFORE DELETE ON native_release_authority_epochs
 BEGIN SELECT RAISE(ABORT,'authority epoch history retained'); END;
CREATE TABLE native_release_authority_fences (
 request_id TEXT PRIMARY KEY NOT NULL REFERENCES native_release_authorizations(request_id),
 request_sha256 TEXT NOT NULL,
 epoch_sha256 TEXT NOT NULL REFERENCES native_release_authority_epochs(epoch_sha256)
);
CREATE TRIGGER native_release_authority_fence_initial BEFORE INSERT ON native_release_authority_fences
 WHEN EXISTS(SELECT 1 FROM native_release_authority_fences WHERE request_id=NEW.request_id)
 OR NOT EXISTS(SELECT 1 FROM native_release_authorizations a
 JOIN native_release_authority_epochs e ON e.epoch_sha256=NEW.epoch_sha256
 WHERE a.request_id=NEW.request_id AND a.request_sha256=NEW.request_sha256
 AND a.state='reserved' AND a.expires_at_s>unixepoch('now') AND e.state='active')
 BEGIN SELECT RAISE(ABORT,'current authority epoch and reservation required'); END;
CREATE TRIGGER native_release_authority_fence_immutable BEFORE UPDATE ON native_release_authority_fences
 BEGIN SELECT RAISE(ABORT,'authority fence immutable'); END;
CREATE TRIGGER native_release_authority_fence_retain BEFORE DELETE ON native_release_authority_fences
 BEGIN SELECT RAISE(ABORT,'authority fence retained'); END;
CREATE TRIGGER native_release_effective_authority_guard BEFORE INSERT ON native_release_commits
 WHEN NOT EXISTS(SELECT 1 FROM native_release_authority_fences f
 JOIN native_release_authority_epochs e ON e.epoch_sha256=f.epoch_sha256
 WHERE f.request_id=NEW.request_id AND f.request_sha256=NEW.request_sha256 AND e.state='active')
 BEGIN SELECT RAISE(ABORT,'current effective authority epoch required'); END;
-- Release noncommitted reservations atomically on epoch retirement. A new
-- exact request under a new epoch may reserve the same document, never reuse
-- the retired request or fence.
CREATE TRIGGER native_release_epoch_revoke_reservations AFTER UPDATE ON native_release_authority_epochs
 WHEN NEW.state='retired'
 BEGIN UPDATE native_release_authorizations SET state='revoked' WHERE state='reserved'
 AND request_id IN (SELECT request_id FROM native_release_authority_fences WHERE epoch_sha256=NEW.epoch_sha256); END;
