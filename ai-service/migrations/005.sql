CREATE TABLE IF NOT EXISTS workspace (
 id text PRIMARY KEY, owner text NOT NULL, name text NOT NULL, UNIQUE(owner,name)
);
CREATE TABLE IF NOT EXISTS workspace_member (
 workspace_id text REFERENCES workspace(id) ON DELETE CASCADE,
 repo_id text REFERENCES repo(id) ON DELETE CASCADE,
 PRIMARY KEY(workspace_id,repo_id)
);
CREATE INDEX IF NOT EXISTS workspace_repo ON workspace_member(repo_id);

