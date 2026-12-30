# Native design

For the distributed Compose deployment see [system design](SYSTEM_DESIGN.md). The following describes scripts/local.ps1 and scripts/local.sh.

```mermaid
flowchart LR
 Browser --> Next --> Spring --> FastAPI
 FastAPI --> SQLite
 Worker --> SQLite
 Worker --> GitHub
 Worker --> Ollama
 FastAPI --> Ollama
```

One Uvicorn process owns one polling thread. A second process would need a transactional claim protocol. Worker progress and final writes depend on the job token. A failed or cancelled build preserves the active version. Retrying starts from the archive or latest branch head. An unchanged path and text let the builder reuse parsed data.

Spring handles sessions and OAuth infrastructure. Python hosts Tree-sitter, model clients and ranking. SQLite minimizes local setup but imposes single-writer contention and expensive snapshot decoding. See the [interview guide](../PROJECT_INTERVIEW_CONTEXT.md) for scaling tradeoffs.
