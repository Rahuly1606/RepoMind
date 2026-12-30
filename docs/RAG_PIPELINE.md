# Retrieval

```mermaid
flowchart LR
 Q[Question and prior question] --> BM25Plus
 Q --> V[Optional Ollama vectors]
 BM25Plus --> R[Reciprocal rank fusion]
 V --> R
 R --> S[Symbol and graph bonuses]
 S --> E[Top five excerpts]
 E --> L[Configured model]
 L --> C[Numeric reference check]
```

The model receives at most 420 characters per excerpt and three previous turns. Before generation, the server slices the current file again, verifies the interval and checks the chunk digest. Cached results contain only IDs. Numeric references must resolve to supplied excerpts. The validator rejects selected unsupported type, identifier, negative and test claims. A rejected response displays matching source lines. These rules cannot establish entailment. Empty matches bypass generation.

For a calculation question naming one Python function with a single arithmetic return, evidence.direct_answer parses the function using Python ast and displays its expression without evaluating it. This avoids inferring business meaning from arithmetic. It does not resolve decorators or dynamic dispatch.

Full Compose uses Qdrant cosine queries and bounded Neo4j neighbor expansion for relationship questions with exact symbol matches. Reverse lookups follow callers for at most two hops. The search falls back to local data on network failures. A failed query embedding request can still return lexical results. Re-index when changing embedding models.

## Optional reranking and streaming

The intelligence overlay mounts the pinned MS MARCO MiniLM L-2 v2 ONNX model read-only. For native use run python scripts/model.py, install ai-service/ranking.txt into the Python environment and point RERANKER_DIR at .data/reranker before startup. The CPU model scores up to 16 candidates with a 256-token pair limit. Exact matches retain priority. The service blends initial rank with 1.5 times cross-encoder rank. Graph-specific symbol queries bypass the model. Errors and busy inference fall back to the fused ordering.

Streaming validates complete claims against numbered evidence before release. The server appends the source line for line selections. Checks cover references, numeric support and selected unsupported interpretations. Simple Python return expressions can be answered directly from the AST. A rejected answer can fall back to matching excerpts. These heuristics cannot establish general factual correctness. A valid source may still be irrelevant to a claim.

## Workspace retrieval and cache boundaries

The workspace retrieves up to three chunks per selected repository. This keeps large repositories from crowding out smaller ones. Literal HTTP paths receive priority. Answers are extractive, with an AST shortcut for unambiguous Python calculations. The runtime joins contract references only within the authorized selection. It checks SHA and index version again before returning. The UI labels the results using the original selection.

Redis stores rankings as chunk IDs in a hash keyed by the activated job UUID. A write refreshes the five-minute expiry of that hash. Fields include the embedding model, reranker, retrieval count and query. Equivalent caller, definition and return questions can share a ranking only when a full question template matches a unique case-sensitive symbol. Additional conditions, negations and unknown or ambiguous symbols retain the original query. This is constrained semantic caching. It does not interpolate by vector distance or reuse generated prose. Authorization still runs before retrieval and source hashes are checked against the selected snapshot.

The API exports repomind_cache_semantic_hits_total, repomind_cache_exact_hits_total, repomind_cache_misses_total and repomind_cache_errors_total. Semantic hits count normalized requests served from Redis, including repetitions of the same phrasing. Counters reset on process restart.

## Context and semantic contract matching

The Compare view keeps up to eight recent turns in memory. Each question receives a new retrieval and source validation pass. For a follow-up, the server resolves a supported pronoun or phrase such as “that endpoint” against a single prior subject. An explicit route overrides a previous reference. An unrelated standalone question clears the prior prompt history. The optional generation step receives at most two previous question fragments. Contract-focused generation sees only lines matching that relationship within the retrieved chunks. Model failures and rejected claims leave the deterministic evidence available.

When there is no literal match or explicit symbol and all selected indexes share an embedding model, the service can compare the question with descriptions of 2–24 existing links. It uses cosine similarity with a minimum score of 0.40 and a minimum lead of 0.05 over the second choice. These are development thresholds. Near ties and invalid vectors leave the prior ordering in place. Semantic matches are suggestions. They never join unrelated contracts or authorize cross-snapshot cache reuse.

For a matched contract the model selects evidence IDs. The backend discards unknown lines and incompatible caller or handler roles and formats each accepted role with its original path, line and citation. For other questions the model proposes statements tied to evidence lines. Checks reject invented literal function calls, unsupported database references and mismatched HTTP paths or methods. Partial provider responses are discarded. The checks remain heuristic.
