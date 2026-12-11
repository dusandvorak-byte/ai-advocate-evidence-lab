-- Staging only. Retains existing table constraints and rows.
CREATE TRIGGER publications_path_insert BEFORE INSERT ON publications BEGIN
 SELECT CASE WHEN EXISTS (
 WITH RECURSIVE scan(rest,decoded,bad) AS (
 SELECT NEW.url_path,'',0
 UNION ALL
 SELECT substr(rest,CASE WHEN substr(rest,1,1)='%' THEN 4 ELSE 2 END),
 decoded || CASE WHEN substr(rest,1,1)='%' THEN char((instr('0123456789abcdef',lower(substr(rest,2,1)))-1)*16+instr('0123456789abcdef',lower(substr(rest,3,1)))-1) ELSE substr(rest,1,1) END,
 bad OR (substr(rest,1,1)='%' AND (length(rest)<3 OR lower(substr(rest,2,2)) GLOB '*[^0-9a-f]*'))
 FROM scan WHERE rest<>'' AND bad=0
 ) SELECT 1 FROM scan WHERE bad OR (rest='' AND (lower(decoded) GLOB '/private/*' OR lower(decoded) GLOB '/intake/*' OR lower(decoded) GLOB '/admin/*' OR lower(decoded) GLOB '/api/*'))
 ) THEN RAISE(ABORT,'invalid publication path') END;
END;
-- Staging only. Retains existing table constraints and rows.
CREATE TRIGGER publications_path_update BEFORE UPDATE OF url_path ON publications BEGIN
 SELECT CASE WHEN EXISTS (
 WITH RECURSIVE scan(rest,decoded,bad) AS (
 SELECT NEW.url_path,'',0
 UNION ALL
 SELECT substr(rest,CASE WHEN substr(rest,1,1)='%' THEN 4 ELSE 2 END),
 decoded || CASE WHEN substr(rest,1,1)='%' THEN char((instr('0123456789abcdef',lower(substr(rest,2,1)))-1)*16+instr('0123456789abcdef',lower(substr(rest,3,1)))-1) ELSE substr(rest,1,1) END,
 bad OR (substr(rest,1,1)='%' AND (length(rest)<3 OR lower(substr(rest,2,2)) GLOB '*[^0-9a-f]*'))
 FROM scan WHERE rest<>'' AND bad=0
 ) SELECT 1 FROM scan WHERE bad OR (rest='' AND (lower(decoded) GLOB '/private/*' OR lower(decoded) GLOB '/intake/*' OR lower(decoded) GLOB '/admin/*' OR lower(decoded) GLOB '/api/*'))
 ) THEN RAISE(ABORT,'invalid publication path') END;
END;
