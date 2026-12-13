-- Proposed production migration, requires separate permitted execution.
-- Apply after native-public-metadata-dates.sql. No private source/evidence bytes,
-- owner identities, credentials or signing keys in this public-data database.
-- Only the separately authenticated private authorization service may reserve.
CREATE TABLE native_release_authorizations (
 request_id TEXT PRIMARY KEY NOT NULL CHECK(length(request_id)=32 AND request_id NOT GLOB '*[^0-9a-f]*'),
 request_sha256 TEXT NOT NULL UNIQUE CHECK(length(request_sha256)=64 AND request_sha256 NOT GLOB '*[^0-9a-f]*'),
 document_id TEXT NOT NULL,
 public_sha256 TEXT NOT NULL CHECK(length(public_sha256)=64 AND public_sha256 NOT GLOB '*[^0-9a-f]*'),
 metadata_sha256 TEXT NOT NULL CHECK(length(metadata_sha256)=64 AND metadata_sha256 NOT GLOB '*[^0-9a-f]*'),
 fence_sha256 TEXT NOT NULL UNIQUE CHECK(length(fence_sha256)=64 AND fence_sha256 NOT GLOB '*[^0-9a-f]*'),
 expires_at_s INTEGER NOT NULL CHECK(expires_at_s>0),
 state TEXT NOT NULL CHECK(state IN ('reserved','revoked','consumed'))
);
CREATE UNIQUE INDEX native_release_one_active_create ON native_release_authorizations(document_id)
 WHERE state IN ('reserved','consumed');
CREATE TRIGGER native_release_initial BEFORE INSERT ON native_release_authorizations
 WHEN NEW.state<>'reserved' OR NEW.expires_at_s<=unixepoch('now')
 OR EXISTS(SELECT 1 FROM native_release_authorizations a WHERE a.request_id=NEW.request_id
  OR a.request_sha256=NEW.request_sha256 OR a.fence_sha256=NEW.fence_sha256
  OR (a.document_id=NEW.document_id AND a.state IN ('reserved','consumed')))
 BEGIN SELECT RAISE(ABORT,'fresh reservation required'); END;
CREATE TABLE native_release_commits (
 request_id TEXT PRIMARY KEY NOT NULL REFERENCES native_release_authorizations(request_id),
 request_sha256 TEXT NOT NULL,
 document_id TEXT NOT NULL UNIQUE REFERENCES publications(id),
 public_sha256 TEXT NOT NULL,
 metadata_sha256 TEXT NOT NULL,
 fence_sha256 TEXT NOT NULL,
 committed_at_s INTEGER NOT NULL
);
CREATE TRIGGER native_release_transition BEFORE UPDATE ON native_release_authorizations
 WHEN NEW.request_id IS NOT OLD.request_id OR NEW.request_sha256 IS NOT OLD.request_sha256
 OR NEW.document_id IS NOT OLD.document_id OR NEW.public_sha256 IS NOT OLD.public_sha256
 OR NEW.metadata_sha256 IS NOT OLD.metadata_sha256 OR NEW.fence_sha256 IS NOT OLD.fence_sha256
 OR NEW.expires_at_s IS NOT OLD.expires_at_s
 OR NOT (OLD.state='reserved' AND
  (NEW.state='revoked' OR (NEW.state='consumed' AND EXISTS(
   SELECT 1 FROM native_release_commits c WHERE c.request_id=OLD.request_id
    AND c.request_sha256=OLD.request_sha256 AND c.document_id=OLD.document_id
    AND c.public_sha256=OLD.public_sha256 AND c.metadata_sha256=OLD.metadata_sha256
    AND c.fence_sha256=OLD.fence_sha256))))
 BEGIN SELECT RAISE(ABORT,'invalid authorization transition'); END;
CREATE TRIGGER native_release_commit_guard BEFORE INSERT ON native_release_commits
 WHEN NEW.committed_at_s<>unixepoch('now')
 OR EXISTS(SELECT 1 FROM native_release_commits c WHERE c.request_id=NEW.request_id OR c.document_id=NEW.document_id)
 OR NOT EXISTS(
  SELECT 1 FROM native_release_authorizations a
   JOIN publications p ON p.id=a.document_id AND p.sha256=a.public_sha256
   JOIN native_document_metadata m ON m.document_id=p.id AND m.public_sha256=p.sha256
  WHERE a.request_id=NEW.request_id AND a.request_sha256=NEW.request_sha256
   AND a.document_id=NEW.document_id AND a.public_sha256=NEW.public_sha256
   AND a.metadata_sha256=NEW.metadata_sha256 AND a.fence_sha256=NEW.fence_sha256
   AND a.state='reserved' AND a.expires_at_s>unixepoch('now')
   AND p.approval_ref='owner-v2:'||a.request_id||':'||a.request_sha256
   AND p.object_key=a.public_sha256||'.pdf')
 BEGIN SELECT RAISE(ABORT,'current exact reservation and complete publication required'); END;
CREATE TRIGGER native_release_consume AFTER INSERT ON native_release_commits
 BEGIN UPDATE native_release_authorizations SET state='consumed' WHERE request_id=NEW.request_id; END;
CREATE TRIGGER native_release_auth_retain BEFORE DELETE ON native_release_authorizations
 BEGIN SELECT RAISE(ABORT,'authorization history retained'); END;
CREATE TRIGGER native_release_commit_immutable BEFORE UPDATE ON native_release_commits
 BEGIN SELECT RAISE(ABORT,'commit immutable'); END;
CREATE TRIGGER native_release_commit_retain BEFORE DELETE ON native_release_commits
 BEGIN SELECT RAISE(ABORT,'commit history retained'); END;
