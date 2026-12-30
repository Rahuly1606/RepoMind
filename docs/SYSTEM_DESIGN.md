# Distributed deployment

```mermaid
flowchart LR
 Browser --> Next --> Spring --> FastAPI
 FastAPI --> PostgreSQL
 PostgreSQL --> Publisher --> RabbitMQ --> Worker
 Worker --> GitHub
 Worker --> PostgreSQL
 Worker --> Qdrant
 Worker --> Neo4j
 Worker --> Ollama
 FastAPI --> Redis
 FastAPI --> Qdrant
 FastAPI --> Neo4j
 FastAPI --> Ollama
```

### Startup

Use scripts/compose.ps1 or the following from the project root. The local runtime Dockerfile copies a Maven-built executable JAR. The default Dockerfile instead builds inside Docker. The verified Windows path used the runtime Dockerfile.

```powershell
python scripts/setup.py
mvn -B -f backend/pom.xml '-Dartifact.name=repomind-compose' package
$env:BACKEND_DOCKERFILE='Dockerfile.local'
docker compose build ai backend frontend
docker compose up -d --no-build --wait
```

To enable graph and vector stores, start Ollama with all-minilm and qwen2.5:0.5b available on the host. Run the following to switch the same deployment to full mode.

```powershell
docker compose -f compose.yaml -f compose.full.yaml up -d --no-build --wait
```

Re-index existing repositories after changing modes or models. For monitoring, append --profile monitoring before up. Prometheus scrapes internal /metrics and listens on loopback port 9091. Grafana is on 3002 with admin and the generated GRAFANA_PASSWORD. The dashboard charts six database gauges. Verify resource capacity first. Add -f compose.intelligence.yaml after provisioning with python scripts/model.py to enable Zipkin on loopback port 9411. Include that file when stopping this stack. W3C trace context crosses the gateway, API, transactional outbox, RabbitMQ and worker. Chat includes retrieval, optional reranking and provider spans. Export is best effort. The local collector uses volatile storage. Browser and individual database calls have no spans. Stop with docker compose -f compose.yaml -f compose.full.yaml --profile monitoring --profile local-ai down. Preserve volumes and .env.

### Delivery and recovery

The worker does not run uploaded code. PostgreSQL commits the job ID and outbox record together. The publisher locks a bounded set of pending rows and waits for RabbitMQ publisher confirms before marking them published. Delivery is at least once. A worker takes a session advisory lock on the job ID and looks it up again. A stale delivery has no matching row and can be acknowledged without a write. An in-flight replacement can finish computing after cancellation, but activation is conditional on the same job ID. A terminal failure keeps the previous snapshot and rejects the delivery into repomind.index.dead. Retry with Re-index.

One process handles one job at a time. RabbitMQ heartbeats run while parsing occurs on a separate thread. Unacknowledged deliveries return after loss of a consumer. The PostgreSQL worker saves batches of 20 parsed files and 16 vectors. A redelivery reads the original source again, reuses checkpoints with a matching job and SHA and checks the embedding model for vector reuse. A job change clears the checkpoints. An explicit retry creates a new job. A crash between writing an external projection and recording its retirement can leave orphaned data. Do not rely on exactly-once execution.

Set SYNC_INTERVAL_SECONDS in .env to opt into periodic remote refresh. Zero disables it. Positive values are clamped to at least 300 seconds. The API checks for due imports every 30 seconds in groups of 16. It skips ZIPs and active jobs. The scheduler uses a row lock and the same outbox as manual refresh. It downloads a branch archive on each scheduled run, even if the SHA has not changed.

### Query and deletion

Authorization checks precede every repository lookup. The activated job UUID selects a Redis hash, Qdrant collection and Neo4j version. Redis stores chunk IDs for five minutes. Source text is reconstructed from the current snapshot and checked against chunk hashes and coordinates. Vector and graph stores hold identifiers and derived data. PostgreSQL retains a redundant copy to support fallback. Network errors during retrieval can fall back to local ranking. During indexing a projection failure rejects the new build.

PostgreSQL deletion cascades to conversations. A retirement trigger schedules removal from secondary stores on a separate thread. Deletion is eventually consistent across these stores. Avoid switching from full to base mode while retirements are pending. The default development account is shared. This topology has not been security-reviewed for public deployment.

