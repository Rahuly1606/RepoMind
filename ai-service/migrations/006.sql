CREATE TABLE IF NOT EXISTS workspace_thread (
 id text PRIMARY KEY,
 workspace_id text NOT NULL REFERENCES workspace(id) ON DELETE CASCADE,
 fingerprint text NOT NULL,
 title text NOT NULL,
 revision integer NOT NULL DEFAULT 0,
 updated bigint NOT NULL
);
CREATE INDEX IF NOT EXISTS thread_recent ON workspace_thread(workspace_id,updated);
CREATE TABLE IF NOT EXISTS workspace_turn (
 thread_id text NOT NULL REFERENCES workspace_thread(id) ON DELETE CASCADE,
 position_no integer NOT NULL,
 question text NOT NULL,
 response text NOT NULL,
 PRIMARY KEY(thread_id,position_no)
);
