-- Isolated preview schema; never apply to production without migration review.
PRAGMA foreign_keys=ON;
CREATE TABLE IF NOT EXISTS publications (
 id TEXT PRIMARY KEY,
 legacy_path TEXT NOT NULL UNIQUE,
 document_date TEXT NOT NULL,
 title_cs TEXT NOT NULL,
 title_en TEXT NOT NULL,
 sha256 TEXT NOT NULL CHECK(length(sha256)=64 AND sha256 NOT GLOB '*[^0-9a-f]*'),
 object_key TEXT NOT NULL,
 approval_ref TEXT NOT NULL CHECK(length(approval_ref)>0),
 published_at TEXT NOT NULL,
 byte_length INTEGER NOT NULL CHECK(byte_length>0),
 section TEXT NOT NULL,
 CHECK(object_key='approved/' || sha256 || '.pdf')
);
CREATE INDEX IF NOT EXISTS publications_chronology ON publications(document_date DESC,id);
CREATE TABLE IF NOT EXISTS publication_events (
 event_id TEXT PRIMARY KEY,
 publication_id TEXT NOT NULL REFERENCES publications(id),
 sha256 TEXT NOT NULL,
 approval_ref TEXT NOT NULL,
 created_at TEXT NOT NULL
);
-- Private intake is deliberately absent from the public database.
