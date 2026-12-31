# RepoMind delivery status

Distributed deployment and integration checks completed for the paths below. The full specification remains incomplete. This is a single-user development deployment on http://127.0.0.1:3001.

| Feature | Classification | Evidence or gap |
|---|---|---|
| Java and frontend builds, Python startup | IMPLEMENTED AND VERIFIED | Native Windows builds, operating stack and screenshots |
| Local session, logout, rate control | IMPLEMENTED AND VERIFIED | Browser login and three JUnit tests of session behavior |
| Repository ownership checks | PARTIALLY IMPLEMENTED | Python tests reject a second owner. No multi-account browser test |
| ZIP import and background jobs | IMPLEMENTED AND VERIFIED | Native and Compose. Verified queued cancellation, stale delivery and duplicate refresh handling |
| Six initial languages, AST boundaries and retrieval | IMPLEMENTED AND VERIFIED | Small parser fixtures, source map and eight retrieval queries |
| Extended languages and framework-specific extraction | PARTIALLY IMPLEMENTED | Additional grammar mappings, limited framework awareness |
| Embeddings and hybrid query ranking | IMPLEMENTED AND VERIFIED | Ollama all-minilm evaluation. Native default is lexical plus graph |
| Source viewer, line highlighting and call navigation | IMPLEMENTED AND VERIFIED | Headless Edge, desktop and narrow layouts |
| Change impact | PARTIALLY IMPLEMENTED | Two levels of inferred callers. No runtime or database analysis |
| Source map Markdown export | IMPLEMENTED AND VERIFIED | Browser download event |
| AI chat and citations | PARTIALLY IMPLEMENTED | Real Ollama requests, evidence hashes, claim filters and an AST calculation path. No comprehensive entailment verification |
| Interview practice | PARTIALLY IMPLEMENTED | Verified one-question progression, exact file and caller checks, follow-ups, source links and scored Markdown export in Edge. No free-form grading or persistent practice sessions |
| Conversation lifecycle | IMPLEMENTED AND VERIFIED | Ask, history, rename, list and clear through the Compose gateway |
| Workspace search and comparison | IMPLEMENTED AND VERIFIED | Edge checked two repositories, selection changes, HTTP evidence and file additions and removals |
| Public GitHub ingestion | IMPLEMENTED AND VERIFIED | Browser and stack tests of octocat/Hello-World master with archive SHA verification |
| Private import and OAuth | PARTIALLY IMPLEMENTED | Loopback OAuth callback, invalid state, session rotation and login token disposal tested. Live GitHub OAuth, private imports and provider revocation remain unverified |
| Git history | PARTIALLY IMPLEMENTED | Live requests returned three commits and 30 PRs. Verified changed files for one of each. Limited to first-page patches. No historical reasoning or review generation |
| Gemini and OpenAI-compatible generation | IMPLEMENTED BUT NOT VERIFIED | No provider credentials configured |
| Refresh and webhooks | IMPLEMENTED AND VERIFIED | Manual and locally signed push refresh, forged body rejection, delivery replay and unchanged-file reuse. Live GitHub webhook registration still requires a reachable URL |
| Docker Compose | IMPLEMENTED AND VERIFIED | Seven-service base plus full overlay with Qdrant and Neo4j. Host-built Maven JAR and host Ollama. Alternative local-ai profile and Linux wrapper unverified |
| PostgreSQL and RabbitMQ | IMPLEMENTED AND VERIFIED | Versioned SQL, transactional outbox, worker and broker downtime recovery, publisher confirms, consumer acknowledgements |
| Redis, Qdrant and Neo4j | IMPLEMENTED AND VERIFIED | Redis fallback during outage, full snapshot publication, retrieval and deletion checks. Graph stores invocation edges and hashed contract references |
| CI and monitoring | PARTIALLY IMPLEMENTED | Prometheus returned a live sample and Grafana provisioned six panels. Remote Actions not run |
| Scheduled refresh | PARTIALLY IMPLEMENTED | Off by default. Tested due-job selection, deduplication and outbox insertion in PostgreSQL. No unattended long run |
| File and vector checkpoints | IMPLEMENTED AND VERIFIED | Simulated interruption using PostgreSQL and a deterministic embedding fixture. Confirmed reuse, different SHA rejection and cleanup |
| JPA and Flyway | IMPLEMENTED AND VERIFIED | Spring Data account repository and Flyway gateway schema on PostgreSQL and H2. Python retains repository and chat storage. Repository storage is not fully normalized |
| Streaming chat | IMPLEMENTED AND VERIFIED | Edge stop and retry, exactly one stored answer, source navigation and gateway SSE. Process-local cancellation. A commit already in progress may finish |
| Selective cross-encoder | IMPLEMENTED AND VERIFIED | Pinned ONNX model on CPU, verified live inference and fallback tests. Graph nDCG@10 matched baseline with increased latency |
| Distributed tracing | PARTIALLY IMPLEMENTED | Zipkin parent links verified from Java to retrieval, reranking and generation and through the outbox to the indexing worker. Browser and individual storage spans remain open |
| Multi-repository retrieval and answers | PARTIALLY IMPLEMENTED | One to six authorized snapshots per request, globally numbered citations, literal return values and extractive answers. Named selections verified with SQLite, PostgreSQL and Edge. Optional generated explanations and scoped follow-ups verified. Saved workspaces persist turns. Custom selections remain in memory. Reference resolution is limited to supported phrases |
| Semantic retrieval cache | IMPLEMENTED AND VERIFIED | Constrained equivalence classes for caller, definition and return questions. Live Redis hit and metrics checked. No approximate vector-based answer reuse |
| Contract graph | PARTIALLY IMPLEMENTED | Tree-sitter invocation extraction, literal HTTP, topic, queue, configuration, SQL and import matching. Neo4j REFERENCES edges verified. Python import aliases and parameterized HTTP paths tested. Runtime validation and dynamic dispatch remain open |
| Multi-turn workspace context | IMPLEMENTED AND VERIFIED | Edge and live gateway resolved a follow-up to GET /orders and cited shop.ts line 2. Context expires after 30 minutes. Changed membership, stale versions and invalid signatures are rejected |
| Semantic contract matching | PARTIALLY IMPLEMENTED | Local embedding comparison over verified links, with tie and minimum similarity checks. Six development questions passed. Broader calibration remains open |
| Saved workspace conversations | IMPLEMENTED AND VERIFIED | SQLite and PostgreSQL. Edge reload, rename, resume, deletion, stale revision rejection, paging, concurrent replies and re-index cleanup |
| Account management | IMPLEMENTED AND VERIFIED | Profile UI, database-backed display name, server-managed session epoch and disabled account checks. Native development profile uses in-memory H2 |

## Verification and follow-up

The [saved conversation browser test](docs/persistent-workspace.png) reopened a named thread after reload and resolved the next question using server-side history. Two simultaneous PostgreSQL replies against one revision produced one success and one conflict. Re-indexing or deleting any member clears affected saved conversations. The workspace API does not persist custom-selection history.

The gateway applied Flyway V1 in the gateway schema and retained an account and identity after restart. Production-profile tests used a loopback OAuth provider. Compose now checks Spring and frontend readiness. A live streaming question identified checkout as a possible caller of subtotal with both citations. The caller shortcut only reports retrieved graph edges. General model accuracy is unproven.

The [multi-turn example](docs/workspace-followup.png) uses a TypeScript client and a Python service. For matched contracts the model selects source lines and RepoMind formats verified roles. Other explanations use line-checked model prose. Tests cover a false database claim, wrong HTTP methods, imported aliases, shadowing and ambiguous path templates. The latest retrieval benchmark retained graph nDCG@10 of 0.9745. Re-index existing snapshots to rebuild call edges.

The [workspace browser run](docs/workspace.png) imported TypeScript and Python fixtures, found a candidate GET /orders connection, displayed both sources, saved and reopened the selection, removed it without deleting repositories, narrowed the search, compared file trees and rejected a deleted repository. Unit tests cover a revoked token fixture, ownership, repeated IDs, missing or replaced snapshots, cache outage and corruption, ambiguous symbols, HTTP method mismatch and shared imports. Streaming checks now restrict type, symbol and arithmetic evidence to the selected line.

The latest full Compose run included the intelligence and monitoring overlays. Live tests checked unauthenticated requests, stale SHA rejection, source links, history, explicit stop and retry, ZIP indexing, GitHub archive verification, signed refresh, replay and tampering. A model response that inferred behavior from a Python declaration now falls back to source lines. A direct return question identified sum(items) from the AST. The small development evaluation is documented in [BENCHMARKS](docs/BENCHMARKS.md). See [streaming UI](docs/chat-stream.png) and [result](docs/chat-result.png).

Eight JUnit, 54 Python and two browser stream decoder tests passed. Ten synthetic answer checks and four source corruption checks passed. Earlier native browser checks covered import, navigation, source links, export, re-index request and deletion. The distributed browser test covered public import, file preview, workspace lookup, chat and interview navigation, and deletion. See docs/BENCHMARKS.md for evaluation limits and docs/SYSTEM_DESIGN.md for deployment and recovery.

Use one worker thread in native SQLite mode. Compose runs separate API and worker processes. APP_ENV=development and SERVICE_KEY are supplied by launchers. GITHUB_TOKEN is optional for local authenticated reads. No external secrets are required for ZIP use. Docker Desktop and local Ollama were available. Both models were downloaded. No cloud credentials were used.

Next priorities are live OAuth validation, a held-out model evaluation, richer semantic graph extraction, historical snapshots, robust provider controls, formal load tests, complete frontend coverage and production hardening. Local sessions share data. Raw ZIPs persist until deletion. See SECURITY.md.

The latest Edge tests passed on the full Compose workspace. A separate twelve-question retrieval corpus reached mean Recall@10 of 1.0 with local embeddings. Earlier Ollama runs produced factual errors despite valid numeric references. Specific regression guards now cover those examples. No general model quality target is claimed.

Verified on resumption: gateway tests distinguish upstream failures from access denial. A nested PostgreSQL rollback defect was fixed and the failed test fixture removed. The last full API run passed archive ingestion, caller retrieval, re-indexing, deterministic calculation, conversation lifecycle, GitHub import, signature checks and deletion. The REST test separately checked commits, pull requests and patches. Prometheus returned a live repository count and the provisioned Grafana dashboard contained six panels. Monitor ports are loopback 9091 and 3002. See docs/TESTING.md to repeat the checks.
