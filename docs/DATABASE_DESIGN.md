# Repository storage

Compose uses PostgreSQL with versioned SQL under ai-service/migrations. The migration runner holds a transaction-level advisory lock while applying new filenames. The repo row remains authoritative. An insert or job change creates an outbox row in the same transaction. Outbox messages contain opaque job IDs. A trigger records retired snapshot versions so a cleanup thread can delete Redis, graph and vector projections. Delivery IDs deduplicate signed push requests. Keep migrations immutable once applied. Back up the database and .env separately.

## Native SQLite

main.init creates repo and chat. A repo row owns both an optional original ZIP and a serialized index with text, line spans, vectors and graph edges. Owner/name/branch is unique. SHA identifies a GitHub commit or a ZIP digest. A nullable job token guards in-flight writes. Chat entries are grouped by repo and topic. A foreign key cascades deletes.

Back up the entire stopped database in .data/repos.db. Treat it as sensitive. Deleting a repository removes its rows but cannot revoke exported files, copies in backups or data sent to providers. No schema upgrade framework is installed.

## Saved repository selections

Migration 005 adds workspace and workspace_member to PostgreSQL. Native SQLite installs the same two tables. Workspace names are unique per owner and membership is unique per workspace and repository. Foreign keys cascade membership deletion from either parent. Removing a workspace preserves the repository and all its conversations. Deleting the final repository leaves an empty selection. Group membership follows repository IDs across refreshes. Retrieval validates access and snapshot hashes independently.
