-- DRAFT #380: local/synthetic ledger rehearsal only.
-- Never apply to production or bind to a public Worker. No authorization issuer.
-- Times are epoch milliseconds from a trusted private service, not caller JSON.
PRAGMA foreign_keys=ON;
CREATE TABLE rehearsal_owner_requests (
 request_id TEXT PRIMARY KEY NOT NULL CHECK(length(request_id)=32 AND request_id NOT GLOB '*[^0-9a-f]*'),
 request_sha256 TEXT NOT NULL UNIQUE CHECK(length(request_sha256)=64 AND request_sha256 NOT GLOB '*[^0-9a-f]*'),
 document_id TEXT NOT NULL CHECK(document_id LIKE 'doc-%'),
 revision INTEGER NOT NULL CHECK(revision>0),
 expires_ms INTEGER NOT NULL,
 created_ms INTEGER NOT NULL CHECK(created_ms>0 AND expires_ms>created_ms),
 state TEXT NOT NULL DEFAULT 'pending' CHECK(state IN ('pending','reserved','revoked','consumed')),
 fence TEXT UNIQUE,
 updated_ms INTEGER NOT NULL CHECK(updated_ms>=created_ms),
 CHECK((state='pending' AND fence IS NULL) OR (state IN ('reserved','consumed') AND fence IS NOT NULL) OR state='revoked')
) STRICT;
-- Revoked requests stay in history. New request IDs may be issued after revocation.
CREATE UNIQUE INDEX rehearsal_one_active_revision
 ON rehearsal_owner_requests(document_id,revision) WHERE state IN ('pending','reserved','consumed');
CREATE TRIGGER rehearsal_insert_guard BEFORE INSERT ON rehearsal_owner_requests
 WHEN NEW.state<>'pending' OR NEW.fence IS NOT NULL OR NEW.updated_ms<>NEW.created_ms
 OR EXISTS(SELECT 1 FROM rehearsal_owner_requests r WHERE r.request_id=NEW.request_id OR r.request_sha256=NEW.request_sha256 OR (r.document_id=NEW.document_id AND r.revision=NEW.revision AND r.state IN ('pending','reserved','consumed')))
 BEGIN SELECT RAISE(ABORT,'initial pending required'); END;
CREATE TRIGGER rehearsal_transition_guard BEFORE UPDATE ON rehearsal_owner_requests
 WHEN NEW.request_id IS NOT OLD.request_id OR NEW.request_sha256 IS NOT OLD.request_sha256
 OR NEW.document_id IS NOT OLD.document_id OR NEW.revision IS NOT OLD.revision
 OR NEW.expires_ms IS NOT OLD.expires_ms OR NEW.created_ms IS NOT OLD.created_ms
 OR NEW.updated_ms<OLD.updated_ms
 OR EXISTS(SELECT 1 FROM rehearsal_owner_requests r WHERE r.fence=NEW.fence AND r.request_id<>OLD.request_id)
 OR NOT (
  (OLD.state='pending' AND NEW.state='reserved' AND NEW.fence IS NOT NULL AND NEW.updated_ms<OLD.expires_ms)
  OR (OLD.state IN ('pending','reserved') AND NEW.state='revoked' AND NEW.fence IS OLD.fence)
  OR (OLD.state='reserved' AND NEW.state='consumed' AND NEW.fence IS OLD.fence AND NEW.updated_ms<OLD.expires_ms)
 )
 BEGIN SELECT RAISE(ABORT,'invalid immutable ledger transition'); END;
CREATE TRIGGER rehearsal_no_delete BEFORE DELETE ON rehearsal_owner_requests
 BEGIN SELECT RAISE(ABORT,'history retained'); END;
-- A rehearsal commit marker represents an atomic local test, NOT a public release.
CREATE TABLE rehearsal_commit_markers (
 request_id TEXT PRIMARY KEY NOT NULL REFERENCES rehearsal_owner_requests(request_id),
 fence TEXT NOT NULL,
 committed_ms INTEGER NOT NULL
) STRICT;
CREATE TRIGGER rehearsal_marker_guard BEFORE INSERT ON rehearsal_commit_markers
 WHEN EXISTS(SELECT 1 FROM rehearsal_commit_markers m WHERE m.request_id=NEW.request_id) OR NOT EXISTS (
 SELECT 1 FROM rehearsal_owner_requests r WHERE r.request_id=NEW.request_id
 AND r.state='consumed' AND r.fence=NEW.fence AND r.updated_ms=NEW.committed_ms
 )
 BEGIN SELECT RAISE(ABORT,'consumed exact fence required'); END;
CREATE TRIGGER rehearsal_marker_no_update BEFORE UPDATE ON rehearsal_commit_markers
 BEGIN SELECT RAISE(ABORT,'immutable marker'); END;
CREATE TRIGGER rehearsal_marker_no_delete BEFORE DELETE ON rehearsal_commit_markers
 BEGIN SELECT RAISE(ABORT,'immutable marker'); END;
-- Caller must update reserved -> consumed via exact ID, hash, fence and time CAS,
-- then insert marker in the SAME transaction. Roll back unless exactly one row
-- changes. The marker is not a D1/R2 production publication; a real service must
-- co-locate authorization linearization with public metadata visibility.
-- No lease takeover: unknown outcomes require reconciliation. No DDL for live DB.
