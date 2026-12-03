PRAGMA foreign_keys = ON;
CREATE TABLE IF NOT EXISTS publications (
 id TEXT PRIMARY KEY NOT NULL,
 legacy_path TEXT NOT NULL UNIQUE CHECK (legacy_path LIKE '/documents/%'),
 document_date TEXT NOT NULL CHECK (document_date GLOB '????-??-??'),
 title_cs TEXT NOT NULL CHECK (length(title_cs)>0),
 title_en TEXT NOT NULL CHECK (length(title_en)>0),
 sha256 TEXT NOT NULL CHECK (length(sha256)=64 AND sha256 NOT GLOB '*[^0-9a-f]*'),
 object_key TEXT NOT NULL CHECK (object_key='approved/' || sha256 || '.pdf'),
 byte_length INTEGER NOT NULL CHECK (byte_length>0),
 section TEXT NOT NULL CHECK (length(section)>0),
 approval_ref TEXT NOT NULL CHECK (length(approval_ref)>0),
 published_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS publications_chronology ON publications(document_date DESC,id);
