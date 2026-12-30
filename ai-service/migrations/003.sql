ALTER TABLE repo ADD COLUMN next_sync timestamptz;
CREATE TABLE checkpoint (
  job text NOT NULL REFERENCES repo(job) ON DELETE CASCADE ON UPDATE CASCADE,
  sha text NOT NULL,
  kind text NOT NULL,
  item text NOT NULL,
  payload text NOT NULL,
  PRIMARY KEY(job,kind,item)
);
-- A replacement is a new build, never a continuation of the old job.
CREATE FUNCTION clear_checkpoints() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  DELETE FROM checkpoint WHERE job=OLD.job;
  RETURN NEW;
END $$;
CREATE TRIGGER clear_checkpoints BEFORE UPDATE OF job ON repo FOR EACH ROW
 WHEN (OLD.job IS NOT NULL AND OLD.job IS DISTINCT FROM NEW.job)
 EXECUTE FUNCTION clear_checkpoints();
CREATE INDEX sync_due ON repo(next_sync) WHERE remote<>'' AND job IS NULL;
