-- Isolated EU staging intake DB, never bind to public Worker.
-- Synthetic-only until independent identity/scanner and retention gates are satisfied.
CREATE TABLE intake_versions (
  intake_id TEXT NOT NULL,
  version INTEGER NOT NULL CHECK(version>=0),
  source_sha256 TEXT NOT NULL CHECK(length(source_sha256)=64 AND source_sha256 NOT GLOB '*[^0-9a-f]*'),
  source_key TEXT NOT NULL UNIQUE CHECK(source_key LIKE 'test-only/quarantine/%'),
  state TEXT NOT NULL CHECK(state IN ('quarantined','approved','revoked')),
  receipt_json TEXT CHECK(receipt_json IS NULL OR json_valid(receipt_json)),
  CHECK(state<>'approved' OR receipt_json IS NOT NULL),
  PRIMARY KEY(intake_id,version)
);
CREATE TABLE publication_jobs (
  intake_id TEXT NOT NULL,
  version INTEGER NOT NULL,
  receipt_sha256 TEXT NOT NULL UNIQUE CHECK(length(receipt_sha256)=64 AND receipt_sha256 NOT GLOB '*[^0-9a-f]*'),
  owner_token TEXT NOT NULL UNIQUE,
  state TEXT NOT NULL CHECK(state IN ('held','verified','reconcile')),
  acquired_at TEXT NOT NULL,
  finished_at TEXT,
  PRIMARY KEY(intake_id,version),
  FOREIGN KEY(intake_id,version) REFERENCES intake_versions(intake_id,version),
  CHECK((state='held' AND finished_at IS NULL) OR (state<>'held' AND finished_at IS NOT NULL))
);
CREATE TRIGGER job_requires_approval BEFORE INSERT ON publication_jobs
WHEN NOT EXISTS(SELECT 1 FROM intake_versions WHERE intake_id=NEW.intake_id AND version=NEW.version AND state='approved')
BEGIN SELECT RAISE(ABORT,'approval required'); END;
-- Non-expiring lock: no automatic takeover after timeout; reconcile manually.
CREATE TRIGGER lock_intake_update BEFORE UPDATE ON intake_versions
WHEN EXISTS(SELECT 1 FROM publication_jobs WHERE intake_id=OLD.intake_id AND version=OLD.version AND state IN ('held','reconcile'))
BEGIN SELECT RAISE(ABORT,'publication lock requires reconciliation'); END;
CREATE TRIGGER lock_intake_delete BEFORE DELETE ON intake_versions
BEGIN SELECT RAISE(ABORT,'intake history retained'); END;
CREATE TRIGGER job_insert_guard BEFORE INSERT ON publication_jobs
WHEN NEW.state<>'held' OR NEW.finished_at IS NOT NULL
BEGIN SELECT RAISE(ABORT,'new job must hold lock'); END;
CREATE TRIGGER job_immutable BEFORE UPDATE ON publication_jobs
WHEN NEW.intake_id<>OLD.intake_id OR NEW.version<>OLD.version OR NEW.receipt_sha256<>OLD.receipt_sha256 OR NEW.owner_token<>OLD.owner_token OR NEW.acquired_at<>OLD.acquired_at OR OLD.state<>'held' OR NEW.state NOT IN ('verified','reconcile')
BEGIN SELECT RAISE(ABORT,'invalid job transition'); END;
CREATE TRIGGER job_no_delete BEFORE DELETE ON publication_jobs
BEGIN SELECT RAISE(ABORT,'publication history retained'); END;
