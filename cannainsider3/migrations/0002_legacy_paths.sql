-- Staging only; apply once using D1 migrations after backup and dependency check.
CREATE TABLE publications_next (
 id TEXT PRIMARY KEY,
 url_path TEXT NOT NULL UNIQUE CHECK (substr(url_path,1,1)='/' AND substr(url_path,1,2)<>'//' AND instr(url_path,'?')=0 AND instr(url_path,'#')=0 AND instr(url_path,char(92))=0 AND (url_path LIKE '/documents/%' OR lower(substr(url_path,-4))='.pdf') AND lower(url_path) NOT GLOB '/private/*' AND lower(url_path) NOT GLOB '/intake/*' AND lower(url_path) NOT GLOB '/admin/*' AND lower(url_path) NOT GLOB '/api/*'),
 sha256 TEXT NOT NULL CHECK (length(sha256)=64 AND sha256 NOT GLOB '*[^0-9a-f]*'),
 object_key TEXT NOT NULL UNIQUE,
 byte_length INTEGER NOT NULL CHECK (byte_length>0),
 timeline_date TEXT NOT NULL,
 title_cs TEXT NOT NULL,
 title_en TEXT NOT NULL,
 approval_ref TEXT NOT NULL CHECK (length(approval_ref)>0),
 published_at TEXT NOT NULL
);
INSERT INTO publications_next SELECT id,url_path,sha256,object_key,byte_length,timeline_date,title_cs,title_en,approval_ref,published_at FROM publications;
DROP TABLE publications;
ALTER TABLE publications_next RENAME TO publications;
CREATE INDEX publications_timeline ON publications(timeline_date DESC,id);
