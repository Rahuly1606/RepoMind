# Test scope

Run the README commands on an empty local workspace. The Python tests exercise archive policy, parsing across six languages, search order, reuse, cancellation, invalid replacement archives, foreign-owner rejection and deletion. SessionTest calls gateway methods with Spring mock sessions. It does not run OAuth.

The Playwright script writes a local copy of RepoMind source via scripts/fixture.py before testing (run that fixture command separately). It checks the dashboard width at 390, 800 and 1300 pixels, follows a graph node to source, searches for scan, downloads the Markdown map, requests re-indexing and deletes its own branch. TEST_CHAT=1 additionally waits for a source link. A visible link does not prove that a model claim is supported.

Run python scripts/fixture.py and node tests/practice.cjs against Compose to check a three-question practice round, inspect citations, draft a question, export feedback and restart. VERIFY_HISTORY=1 alongside VERIFY_GITHUB=1 in tests/stack.py exercises live GitHub commits, pull requests and first-page file patches. It requires REST quota. The arithmetic answer checked by VERIFY_CHAT is deterministic and does not measure LLM accuracy.

Keep new evaluation questions separate from development queries and measure citations manually before drawing conclusions about generation.

## Distributed tests

Run python tests/performance.py against the loopback stack to repeat the two-file warm-search probe. To exercise checkpoint and scheduling transactions on a disposable PostgreSQL deployment run `Get-Content -Raw tests/database_resume.py | docker compose exec -T ai python -` from PowerShell. It uses real SQL and an isolated deterministic embedding fixture. Production model calls are covered separately by tests/stack.py when VERIFY_FULL is set.

With Compose on 3001, set PYTHONPATH as in README and run python tests/stack.py. VERIFY_FULL=1 requires active Qdrant and Neo4j indexing. VERIFY_CHAT=1 checks the arithmetic evidence path and conversation persistence, rename and deletion. VERIFY_GITHUB=1 fetches a real public repository. VERIFY_WEBHOOK=1 additionally signs test events with the generated .env secret. Use an empty test workspace for these checks. Run node tests/github.cjs for the public import browser journey.

On a disposable stack only, python tests/recovery.py temporarily stops the worker, RabbitMQ and Redis in turn and attempts to restart each in a finally block. It checks pending delivery, cancellation, refresh deduplication, continued source access, outbox recovery and retrieval without Redis. Never run this test against a shared deployment.

## Intelligence overlay checks

Run `node --experimental-strip-types --test tests/stream.mjs` with Node 22. With the full intelligence stack running, set PYTHONPATH as in README and run `python tests/live_stream.py`. This checks gateway authentication, stale snapshots, progressive events, persisted history, a literal return value, and linked Zipkin spans for indexing and chat. Run `python scripts/fixture.py` then `node tests/chat.cjs` with Edge and Playwright installed to check stop, retry, history and source navigation. The browser test writes two screenshots under docs.

With the full Compose stack and PYTHONPATH configured, run `python tests/live_workspace.py` from the repository root. This uses the Docker CLI to inspect local Neo4j and API metrics, and Edge to inspect the Compare screen. It imports two temporary ZIPs and removes its fixtures. Run only in a disposable development workspace. The test updates docs/workspace.png. Unit coverage in tests/test_workspace.py includes identical paths, missing and unauthorized selections, duplicates, same-SHA reindexing, corrupt rankings, comments and HTTP method mismatches.

Run `python tests/semantic_eval.py` with Ollama all-minilm available on the host for the six-question contract probe. The full workspace test expects the intelligence stack with all-minilm and qwen2.5:0.5b. It asks a follow-up with generation enabled and checks the selected TypeScript line, token isolation, semantic topic selection and Edge conversation reset. It also updates docs/workspace-followup.png. Run `python -m unittest discover -s tests` for offline ambiguity, scope, expiry, interrupted output and line validation checks.

The saved-workspace checks in tests/live_workspace.py race two writes against one revision, then verify persisted history through the browser after reload and rename. tests/stack.py additionally verifies purge after same-SHA reindex. tests/live_stream.py checks both endpoints of a caller citation. Run Maven tests with `mvn -B -f backend/pom.xml test` for the isolated OAuth code exchange, state mismatch, token disposal, profile, session rotation, epoch revocation and Flyway on H2. No GitHub credentials are needed for these fixture tests.
