CREATE TABLE IF NOT EXISTS retired (version text PRIMARY KEY);
CREATE OR REPLACE FUNCTION retire_version() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE old_version text;
BEGIN
 old_version := OLD.snapshot::json->>'version';
 IF old_version IS NOT NULL THEN
   INSERT INTO retired VALUES(old_version) ON CONFLICT DO NOTHING;
 END IF;
 RETURN NULL;
END $$;
DROP TRIGGER IF EXISTS retire ON repo;
CREATE TRIGGER retire AFTER DELETE OR UPDATE OF snapshot ON repo FOR EACH ROW EXECUTE FUNCTION retire_version();
