-- Legacy staging bootstrap only: old eight-column publications table.
-- Back up and verify the exact old schema before execution. Existing rows remain intact.
-- Explicit sentinel values indicate unknown historical provenance/time, not approval.
ALTER TABLE publications ADD COLUMN approval_ref TEXT NOT NULL DEFAULT 'legacy-unrecorded';
ALTER TABLE publications ADD COLUMN published_at TEXT NOT NULL DEFAULT 'legacy-unknown';
CREATE UNIQUE INDEX publications_object_key_unique ON publications(object_key);
CREATE INDEX publications_timeline ON publications(timeline_date DESC,id);
CREATE TRIGGER publications_fastpublish_insert BEFORE INSERT ON publications
WHEN NEW.approval_ref IS NULL OR trim(NEW.approval_ref)='' OR NEW.approval_ref='legacy-unrecorded'
 OR NEW.published_at IS NULL OR datetime(NEW.published_at) IS NULL
 OR length(NEW.sha256)<>64 OR NEW.sha256 GLOB '*[^0-9a-f]*'
 OR NEW.object_key<>NEW.sha256||'.pdf' OR NEW.byte_length<=0
 OR substr(NEW.url_path,1,1)<>'/' OR instr(NEW.url_path,'//')>0
 OR instr(NEW.url_path,'?')>0 OR instr(NEW.url_path,'#')>0 OR instr(NEW.url_path,char(92))>0
 OR instr(NEW.url_path,'/./')>0 OR instr(NEW.url_path,'/../')>0 OR substr(NEW.url_path,-2)='/.' OR substr(NEW.url_path,-3)='/..'
 OR instr(lower(NEW.url_path),'%2e')>0 OR instr(lower(NEW.url_path),'%2f')>0 OR instr(lower(NEW.url_path),'%5c')>0
 OR instr(lower(NEW.url_path),'%25')>0 OR instr(lower(NEW.url_path),'%00')>0 OR instr(lower(NEW.url_path),'%3f')>0 OR instr(lower(NEW.url_path),'%23')>0
 OR lower(substr(NEW.url_path,-4))<>'.pdf'
 OR lower(NEW.url_path) GLOB '/private/*' OR lower(NEW.url_path) GLOB '/intake/*' OR lower(NEW.url_path) GLOB '/admin/*' OR lower(NEW.url_path) GLOB '/api/*'
BEGIN SELECT RAISE(ABORT,'invalid publication receipt or identity'); END;
CREATE TRIGGER publications_fastpublish_update BEFORE UPDATE OF approval_ref,published_at,sha256,object_key,byte_length,url_path ON publications
WHEN NEW.approval_ref IS NULL OR trim(NEW.approval_ref)='' OR NEW.approval_ref='legacy-unrecorded'
 OR NEW.published_at IS NULL OR datetime(NEW.published_at) IS NULL
 OR length(NEW.sha256)<>64 OR NEW.sha256 GLOB '*[^0-9a-f]*'
 OR NEW.object_key<>NEW.sha256||'.pdf' OR NEW.byte_length<=0
 OR substr(NEW.url_path,1,1)<>'/' OR instr(NEW.url_path,'//')>0
 OR instr(NEW.url_path,'?')>0 OR instr(NEW.url_path,'#')>0 OR instr(NEW.url_path,char(92))>0
 OR instr(NEW.url_path,'/./')>0 OR instr(NEW.url_path,'/../')>0 OR substr(NEW.url_path,-2)='/.' OR substr(NEW.url_path,-3)='/..'
 OR instr(lower(NEW.url_path),'%2e')>0 OR instr(lower(NEW.url_path),'%2f')>0 OR instr(lower(NEW.url_path),'%5c')>0
 OR instr(lower(NEW.url_path),'%25')>0 OR instr(lower(NEW.url_path),'%00')>0 OR instr(lower(NEW.url_path),'%3f')>0 OR instr(lower(NEW.url_path),'%23')>0
 OR lower(substr(NEW.url_path,-4))<>'.pdf'
 OR lower(NEW.url_path) GLOB '/private/*' OR lower(NEW.url_path) GLOB '/intake/*' OR lower(NEW.url_path) GLOB '/admin/*' OR lower(NEW.url_path) GLOB '/api/*'
BEGIN SELECT RAISE(ABORT,'invalid publication receipt or identity'); END;
