-- Reject nested percent escapes without rewriting existing URLs.
CREATE TRIGGER publications_nested_escape_insert BEFORE INSERT ON publications WHEN lower(NEW.url_path) GLOB '*%25[0-9a-f][0-9a-f]*' BEGIN SELECT RAISE(ABORT,'nested URL escape'); END;
CREATE TRIGGER publications_nested_escape_update BEFORE UPDATE OF url_path ON publications WHEN lower(NEW.url_path) GLOB '*%25[0-9a-f][0-9a-f]*' BEGIN SELECT RAISE(ABORT,'nested URL escape'); END;
