# RepoMind

Explore an unfamiliar codebase by searching real source, following possible callers and inspecting model evidence. This is a local development build. Read [implementation status](IMPLEMENTATION_STATUS.md) before using it.

![RepoMind indexing its own source](docs/overview-1300.png)

[Tablet](docs/overview-800.png) · [Mobile](docs/overview-390.png) · [Call explorer](docs/graph.png)

### Try source practice

Open Interview on a repository with named declarations. Answer with the exact file path or symbol name. Follow an evidence link to inspect the declaration, then return to Interview to continue. The final Markdown feedback file records your answers, corrections and discussion prompts. Progress lasts while the repository view stays mounted. The exercise scores source facts only. Follow-up explanations are self-assessed.

[Practice screenshot](docs/practice.png) · [Public GitHub import](docs/github.png)

```mermaid
flowchart LR
 Next.js --> Spring --> FastAPI
 FastAPI --> PostgreSQL
 PostgreSQL --> Outbox --> RabbitMQ --> Worker
 Worker --> PostgreSQL
 FastAPI --> Redis
 Worker --> Neo4j
 Worker --> Qdrant
 Worker --> TreeSitter
 Question --> BM25
 Question --> Vectors
 BM25 --> Fusion
 Vectors --> Fusion
 Fusion --> Graph --> Ollama --> References
```

### Windows native setup

Use Java 21, Maven, Node and Python 3.12. Run from the project root in PowerShell. Tested tools include JDK 21.0.7, Maven 3.9.16, Node 26.15.1 and Python 3.12.3. The app uses Spring Boot 3.5.14, Next.js 16.2.9, React 19.2.7 and FastAPI 0.115.12.

```powershell
python -m pip install --target .deps -r ai-service/requirements.txt
mvn -B -f backend/pom.xml package
npm --prefix frontend ci
npm --prefix frontend run build
./scripts/local.ps1
```

Open [the workspace](http://127.0.0.1:3000), choose Open local workspace, then Import repository. Select a ZIP or enter a GitHub owner/repo and branch. Wait for Ready. Select Source and search for a function. Architecture shows inferred callers. Ask AI requires a model. The gateway listens on 8080 and the internal service on 8000. Use Ctrl+C to stop the launcher.

For a local test ZIP run `python scripts/fixture.py` and select .data/RepoMind.zip. Search for scan. Ask how scan handles archive paths.

### Models and access

No credentials are required for ZIP search. Start Ollama and run `ollama pull qwen2.5:0.5b` and `ollama pull all-minilm`. With the local container created during development use `docker start repomind-models` if stopped. Set $env:EMBEDDING_MODEL='all-minilm' before starting the launcher and re-index for dense search. Without that variable retrieval uses lexical and graph signals. The small generation model can miss instructions or produce incorrect answers.

Native mode reads process environment variables. For Gemini, create a key in [Google AI Studio](https://aistudio.google.com/apikey). Set GEMINI_API_KEY securely, choose an available GEMINI_MODEL and set LLM_PROVIDER=gemini and ALLOW_CLOUD=yes only if you consent to sending excerpts and chat history. Usage may incur charges. No cloud fallback is automatic.

For private development imports, create a fine-grained token in [GitHub settings](https://github.com/settings/personal-access-tokens) limited to the selected repositories with read-only contents. Set GITHUB_TOKEN in the launcher environment. Every local session shares this access. Do not expose the app on a network. OAuth is incomplete and not needed for local mode.

### Docker Compose

Use [the Compose workspace](http://127.0.0.1:3001) for the distributed stack. It has a separate database from the native workspace. The Windows helper uses Maven on the host and writes repomind-compose.jar independently of the native executable.

```powershell
./scripts/compose.ps1
# Or, with the embedding model running on the host
./scripts/compose.ps1 -Full
```

On Linux or macOS use `sh scripts/compose.sh` or `sh scripts/compose.sh full`. Base mode runs PostgreSQL, RabbitMQ, Redis, an indexing worker, FastAPI, Spring and Next.js. Full mode adds Neo4j and Qdrant. It expects host Ollama with all-minilm installed. Set OLLAMA_BASE_URL to an address reachable from Docker if necessary. A missing embedding service prevents new full-mode indexes from activating.

For a local Ollama container instead, set OLLAMA_BASE_URL=http://ollama:11434 in .env, include `--profile local-ai` in your Compose command and pull the two model names using `docker compose exec ollama ollama pull MODEL`. Use `python scripts/setup.py` to generate local credentials before running Compose directly. Preserve .env across restarts. See [system design](docs/SYSTEM_DESIGN.md) for the tested commands, optional monitoring and delivery semantics.

For a first public import, use `octocat/Hello-World` with branch `master`. The archive commit appears under Overview. The GitHub history API has a separate rate limit.

### Checks

```powershell
$env:PYTHONPATH="$PWD/.deps;$PWD/ai-service"
python -m unittest discover -s tests
python tests/evaluate.py
python tests/accuracy.py
python tests/retrieval_suite.py
python tests/stack.py
python scripts/fixture.py
node tests/browser.cjs
```

The stack test requires Compose on port 3001. Browser checks require Edge, the running native stack and a fresh fixture generated by the command above. They import and delete their own fixture. Set TEST_CHAT=1 to include model interaction. Run `node tests/github.cjs` against Compose for the public browser flow.

See [API](docs/API_DOCUMENTATION.md), [design](docs/ARCHITECTURE.md), [retrieval](docs/RAG_PIPELINE.md), [measurements](docs/BENCHMARKS.md), [security](SECURITY.md) and [100 interview answers](PROJECT_INTERVIEW_CONTEXT.md). The [OAuth setup guide](docs/DEPLOYMENT_GUIDE.md) covers private token provisioning. Priorities include stronger citation evaluation, verified live authentication and browser regression coverage.

## Streaming and tracing

With Docker Desktop, Maven, Java 21, Python and the two Ollama models described above, run `./scripts/compose.ps1 -Full -Intelligence -Monitoring` from PowerShell. The first run downloads a pinned quantized cross-encoder and tokenizer. Later runs verify cached files. Open [RepoMind](http://127.0.0.1:3001) and [Zipkin](http://127.0.0.1:9411). Use Ask AI on an indexed repository. Stop generation cancels an active request. See [streaming](docs/chat-stream.png), [source citations](docs/chat-result.png) and [test instructions](docs/TESTING.md).


## Cross-repository analysis

In **Compare**, choose one to six indexed snapshots and enter a question such as `Which services use /orders?`. Enter a name and choose Save workspace to reuse the selection after refresh. Removing a saved workspace keeps the repositories. Expand a connection to inspect both endpoints. Each source shows the repository, branch, short commit or archive hash, path and lines. Change the selection to clear previous results. File comparison below the search works independently.

[Workspace screenshot](docs/workspace.png) · [Retrieval and caching](docs/RAG_PIPELINE.md) · [Graph limits](docs/KNOWLEDGE_GRAPH.md)


## Workspace follow-ups

In Compare, ask `Which services use /orders?` followed by `Who calls it?`. The second question shows the interpreted route and uses fresh retrieval. Choose **New conversation** to start a separate discussion. Custom selections keep recent turns in memory. Save a workspace before asking to keep the conversation in the database.

Enable **Generate explanation with the configured AI provider** to request model claims alongside source excerpts. The default provider is local Ollama. With cloud access explicitly enabled, selected excerpts, paths and recent question context may be sent to that provider. No generated explanation is shown if generation fails or all claims fail validation.

[Follow-up example](docs/workspace-followup.png) · [Workspace API](docs/API_DOCUMENTATION.md)


## Saved conversations and profiles

Open Compare, select a named workspace and ask a question. Reopen the same workspace after a reload and select a thread from Saved conversations. You can rename a thread, load earlier turns or delete it. A second reply based on the same revision is rejected. Reopen the thread before retrying.

**Retention:** Removing a workspace, deleting a member repository or successfully re-indexing any member clears the affected saved conversations, including on a same-commit rebuild. This prevents serving evidence from a retired index. A failed refresh leaves the active snapshot in place.

Use Profile to change your display name or sign out all sessions for the current account. Development sessions share one account. The [deployment guide](docs/DEPLOYMENT_GUIDE.md) explains the GitHub OAuth configuration and the [database guide](docs/DATABASE_DESIGN.md) explains schema ownership. See the [saved conversation example](docs/persistent-workspace.png).
