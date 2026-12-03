PRAGMA foreign_keys = ON;
CREATE TABLE IF NOT EXISTS publications (
 id TEXT PRIMARY KEY,
 url_path TEXT NOT NULL UNIQUE CHECK (url_path LIKE '/documents/%'),
 sha256 TEXT NOT NULL CHECK (length(sha256)=64 AND sha256 NOT GLOB '*[^0-9a-f]*'),
 object_key TEXT NOT NULL UNIQUE,
 byte_length INTEGER NOT NULL CHECK (byte_length>0),
 timeline_date TEXT NOT NULL,
 title_cs TEXT NOT NULL,
 title_en TEXT NOT NULL,
 approval_ref TEXT NOT NULL CHECK (length(approval_ref)>0),
 published_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS publications_timeline ON publications(timeline_date DESC,id);
