# Development measurements

### Second retrieval corpus

tests/retrieval_suite.py defines twelve files and twelve questions with file-level labels. The labels were set before running the suite. It covers code, config, SQL, lexical lookup, relationships and two-hop impact. On the Windows machine described below, Python queried the native index with local Ollama all-minilm. Each query ran once per mode. Timings include retrieval, projection fallback to in-process structures and source verification. They exclude the public API and answer generation.

| Method | Recall@10 | Precision@10 | MRR | nDCG@10 | p50 / p95 / p99 ms |
|---|---:|---:|---:|---:|---|
| Lexical + symbols | .8750 | .1000 | .9583 | .8844 | 1.03 / 4.02 / 6.64 |
| Lexical + symbols + graph | .9583 | .1167 | .9583 | .9422 | .91 / 142.79 / 281.30 |
| Hybrid | 1.0000 | .1250 | .9583 | .9491 | 117.46 / 422.69 / 628.42 |
| Hybrid + graph | 1.0000 | .1250 | .9583 | .9745 | 146.91 / 571.26 / 667.60 |

The evaluator deduplicates file paths within the first ten chunks. Precision uses ten as the denominator even for fewer results. There are only 15 relevant file labels across 12 questions, so the maximum mean precision is .125. The corpus is small relative to K. This limits the usefulness of Recall@10. These numbers are unsuitable for a production quality claim. Run python tests/retrieval_suite.py with EMBEDDING_MODEL unset and again with all-minilm. The earlier evaluation below used a different, changing corpus.

### Distributed iteration

On the running full Compose stack, tests/performance.py issued a search through Next.js and Spring on a two-file Python ZIP. The first search took 145.12 ms. Thirty repeated searches from two concurrent clients measured 55.39 ms p50, 77.83 ms p95 and 80.04 ms p99. This includes HTTP, authorization, snapshot reads and retrieval. It measures repeated retrieval of one exact symbol without answer generation. Do not extrapolate to large repositories or cached model output.

On the same CPU and Python version, the expanded nine-file development set returned the expected file within ten chunks for all eight queries. BM25 plus symbol boosting and the conditional graph path both obtained MRR 0.8542. The measured p50/p95/p99 were 64.13/102.46/111.38 ms and 48.30/67.45/71.75 ms respectively. These times cover in-process search only. The eight questions do not adequately exercise the graph. A separate unit fixture verifies a two-hop reverse walk. Earlier unconditional graph bonuses reduced MRR on the development queries. Changes to the evaluated code itself also affect rankings.

tests/accuracy.py exercises ten synthetic output checks and four corrupted source references. All passed after the validator change. Two cases initially evaded the checks. This is a regression set, not a held-out estimate of answer faithfulness. A real local generation inferred a discount from a multiplication. A subsequent deterministic AST path returned the literal expression in the integration test. This corrects the tested class of questions without establishing general model accuracy.

### Earlier five-file baseline

Windows 11, Intel64 Family 6 Model 154 Stepping 3, Python 3.12.3. Eight questions over five RepoMind files with one expected file suffix per question. One sequential pass per mode. Latencies include tokenization and ranking, exclude initial indexing, HTTP gateway and generation. Concurrent builds and memory pressure affected timings. Runs used different formatting revisions. Do not infer a speedup from row order.

|Method|File Recall@10|MRR|p50 ms|p95 ms|p99 ms|
|---|---:|---:|---:|---:|---:|
|BM25Plus and symbol boost|1|0.9375|69.16|88.35|92.81|
|With graph|1|1|77.95|114.96|121.39|
|Hybrid with Ollama all-minilm|1|1|1897.01|3760.68|4356.26|
|Hybrid with graph|1|1|1441.13|2122.06|2255.80|

Run tests/evaluate.py with EMBEDDING_MODEL unset and again with all-minilm. This small development set exposed a source filtering defect. It is not a held-out benchmark. Citation support, generation quality, cold start and concurrent throughput have not been measured.

One successful structured qwen2.5:0.5b response took 46.73 s at Ollama on CPU. It described ZIP bytes as a string. Source numbering passed, factual accuracy did not. This single observation cannot establish percentiles.

## Cross-encoder evaluation

On the same 12-file, 12-question development fixture in tests/retrieval_suite.py with all-minilm, mean Recall@10 was 1.0, Precision@10 was 0.125 and MRR was 0.9583. These figures measure retrieval only.

| Graph search variant | nDCG@10 | p50 ms | p95 ms | p99 ms |
|---|---:|---:|---:|---:|
| Hybrid | 0.9745 | 57.47 | 71.03 | 74.01 |
| Selective cross-encoder | 0.9745 | 89.50 | 123.21 | 134.71 |

Always reranking graph results reduced nDCG@10 to 0.9562. Bypassing it for targeted graph queries restored baseline quality with additional latency. Without graph search, nDCG@10 moved from 0.9491 to 0.9518. This single Windows CPU run is too small for reliable tail latency estimates or claims of a general improvement.

## Workspace and graph regression

After the switch to parsed call sites, the 12-question all-minilm and ONNX run retained mean Recall@10 of 1.0, MRR of 0.9583 and graph nDCG@10 of 0.9745. Graph p50, p95 and p99 were 157.38, 226.54 and 227.16 ms in a development environment during a Compose rebuild. These times are workload dependent. The eight-question lexical run across 17 files reached Recall@10 of 1.0 and MRR of 0.8125. Ten synthetic claim checks passed and four corrupted references were rejected. None of these results measures general answer accuracy.

The two-repository live fixture checked a TypeScript fetch against a Python GET handler and confirmed a normalized caller query hit Redis. The test asserts behavior rather than throughput. The contract matches are candidates for human review.

## Multi-turn and semantic checks

With local Ollama all-minilm, the contract probe in tests/semantic_eval.py selected the expected endpoint, event topic, configuration key and queue. It abstained on the two unrelated questions. Six development examples do not measure general accuracy. The matching descriptions are English and the fixture has four candidate links.

After Python alias resolution, the 12-query development run with embeddings and ONNX reranking retained Recall@10 of 1.0, MRR of 0.9583 and graph nDCG@10 of 0.9745. Graph p50, p95 and p99 were 183.66, 249.17 and 256.25 ms on the development system while other work was running. The small sample and background workload make these timings unsuitable for capacity planning.

The local model initially cited a configuration line for a fetch call and separately inferred an unsupported database read. The regression suite now rejects both. Matched contract explanations use constrained line selection and server-rendered descriptions. Assess open-ended generation separately.
