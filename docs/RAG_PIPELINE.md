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
