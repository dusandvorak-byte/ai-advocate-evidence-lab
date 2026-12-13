-- Additive migration, existing native_document_metadata rows stay immutable.
-- Apply only via approved production migration procedure; not an auto-run migration.
-- NULL means unknown, not the timeline or deployment date.
ALTER TABLE native_document_metadata ADD COLUMN issue_date TEXT
 CHECK(issue_date IS NULL OR (length(issue_date)=10 AND issue_date GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]' AND COALESCE(date(issue_date,'+0 days')=issue_date,0) AND substr(issue_date,1,4)<>'0000'));
ALTER TABLE native_document_metadata ADD COLUMN received_date TEXT
 CHECK(received_date IS NULL OR (length(received_date)=10 AND received_date GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]' AND COALESCE(date(received_date,'+0 days')=received_date,0) AND substr(received_date,1,4)<>'0000'));
