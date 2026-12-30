CREATE TABLE IF NOT EXISTS repo (
 id text PRIMARY KEY, owner text NOT NULL, name text NOT NULL, branch text NOT NULL,
 remote text NOT NULL, archive bytea, job text UNIQUE, state text NOT NULL,
 sha text, snapshot text, updated bigint, rowid bigserial UNIQUE,
 UNIQUE(owner,name,branch)
);
CREATE INDEX IF NOT EXISTS repo_owner ON repo(owner,rowid DESC);
CREATE TABLE IF NOT EXISTS chat (
 repo text REFERENCES repo(id) ON DELETE CASCADE, topic text NOT NULL,
 entry text NOT NULL, rowid bigserial PRIMARY KEY
);
CREATE INDEX IF NOT EXISTS chat_topic ON chat(repo,topic,rowid DESC);
CREATE TABLE IF NOT EXISTS outbox (
 job text PRIMARY KEY, created timestamptz DEFAULT now(), published timestamptz
);
CREATE TABLE IF NOT EXISTS delivery (
 id text PRIMARY KEY, received timestamptz DEFAULT now()
);
CREATE OR REPLACE FUNCTION queue_job() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
 IF NEW.job IS NOT NULL THEN
   INSERT INTO outbox(job) VALUES(NEW.job) ON CONFLICT DO NOTHING;
 END IF;
 RETURN NEW;
END $$;
DROP TRIGGER IF EXISTS repo_job ON repo;
CREATE TRIGGER repo_job AFTER INSERT OR UPDATE OF job ON repo
 FOR EACH ROW EXECUTE FUNCTION queue_job();
