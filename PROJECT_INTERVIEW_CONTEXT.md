# RepoMind engineering interview

The questions below cover the native SQLite implementation. The distributed deployment now implements several of the alternatives discussed below. Read [the distributed design](docs/SYSTEM_DESIGN.md) for its current transaction boundaries. Start with backend/src/main/java/dev/repo/Application.java, ai-service/main.py, ai-service/indexer.py and frontend/app/page.tsx.

### Distributed follow-ups

**Where can the same job be delivered twice?** In ai-service/distributed.py, a publisher can crash after a broker confirm and before the PostgreSQL transaction commits. The worker serializes work by job ID and checks that it still belongs to an active row.

**What happens when a repository is deleted?** PostgreSQL cascades to chat and records the old version. Cleanup removes Redis keys, Qdrant collections and Neo4j nodes asynchronously. A version identifier prevents those records from being selected for another repository.

**How is a GitHub import pinned?** fetch_snapshot reads the Git archive commit comment and requires a 40-character hexadecimal SHA. It strips the variable archive root for file comparisons. A push signal queues another read of the current branch.

**How do you handle a plausible but unsupported AI answer?** evidence.py compares source hashes and ranges, validates numeric references and rejects selected unsupported claims. It answers a narrow set of arithmetic questions from the syntax tree. General claim verification remains open.

**1. What problem does RepoMind solve?** It connects a repository question to inspectable source lines.

**2. Follow-up. Where is that visible?** frontend/app/page.tsx renders numbered hits that open the source pane.

**3. Why separate Java and Python?** Spring manages sessions while Python has native bindings for parsing and ranking.

**4. Follow-up. What crosses the boundary?** An action body, a server-selected owner and an internal key.

**5. Where does a browser connect?** Next forwards /api to Spring.

**6. Follow-up. Why HTTP/1.1 internally?** A cleartext HTTP/2 upgrade left Uvicorn without the request body in testing.

**7. How is development login enabled?** Application.java checks APP_ENV for development.

**8. Follow-up. Who shares that identity?** Every local browser, so the interface must stay private.

**9. What authenticates production users in the code?** Spring OAuth login is configured for GitHub.

**10. Follow-up. Does that grant private reads?** No. The scope requests user identity only.

**11. What prevents an owner override?** Application.api derives the owner from authentication or the server session.

**12. Follow-up. What if the client posts an owner field?** Request does not use it for authorization.

**13. Where are access checks enforced?** main.execute selects by owner and ID before repository actions.

**14. Follow-up. How are list queries scoped?** The owner is bound as a SQL parameter.

**15. What prevents direct internal requests?** action checks X-Key with compare_digest.

**16. Follow-up. What if this key leaks?** A caller with network access could impersonate owners.

**17. How does logout work?** The gateway invalidates the session.

**18. Follow-up. Where does the timeout live?** backend/src/main/resources/application.properties sets 30 minutes.

**19. What limits request frequency?** A synchronized session counter caps requests per minute.

**20. Follow-up. Can it stop login abuse?** No. New sessions reset it.

**21. How does a GitHub import start?** execute validates an owner and repository pair.

**22. Follow-up. What pins the download?** process resolves the branch through the commits endpoint and uses its SHA.

**23. How is a redirect bounded?** github checks HTTPS and the codeload hostname.

**24. Follow-up. Where is the token sent?** Only on the initial GitHub API client in development.

**25. How are ZIP snapshots identified?** digest hashes the archive bytes.

**26. Follow-up. Could identical files have different snapshot IDs?** Yes. ZIP metadata changes the digest.

**27. What prevents traversal?** scan rejects absolute and parent paths and never extracts to disk.

**28. Follow-up. How are symlinks handled?** Unix link mode causes rejection.

**29. How are archive sizes constrained?** scan checks compressed input and total declared expansion.

**30. Follow-up. What still needs hardening?** The HTTP body can be allocated before application checks run.

**31. What is ignored?** IGNORE matches generated directories, common secret filenames and binary extensions.

**32. Follow-up. Is this sufficient to protect secrets?** No. Plaintext secrets in ordinary files can pass.

**33. What was a false positive?** A broad private-key substring skipped indexer.py itself.

**34. Follow-up. How was it fixed?** The scanner now looks for a PEM opening marker.

**35. What ignore syntax is supported?** scan uses fnmatch patterns from .repomindignore.

**36. Follow-up. Does negation work?** There is no Git-style re-inclusion.

**37. How are imports scheduled?** An insert persists a job token and Queued state together.

**38. Follow-up. What wakes the worker?** A thread polls SQLite every 300 milliseconds.

**39. Why persist job state?** init can requeue interrupted work.

**40. Follow-up. Where does recovery resume?** At fetch, without per-file checkpoints.

**41. What prevents duplicate refresh jobs?** The update requires job is null.

**42. Follow-up. How are duplicate imports detected?** A unique owner, name and branch tuple.

**43. How does cancellation work?** The action clears the token.

**44. Follow-up. What if work finishes late?** The final update requires the old token and affects zero rows.

**45. When does the active index change?** A single SQL update replaces snapshot and SHA.

**46. Follow-up. What happens on failure?** process records the error class while retaining the last successful data.

**47. Why use SQLite locally?** One database file keeps installation and atomic activation simple.

**48. Follow-up. Why avoid several workers here?** Polling has no atomic multi-consumer claim.

**49. Where could RabbitMQ help?** A durable queue could distribute work across machines.

**50. Follow-up. What would still be needed?** Idempotent consumers and an outbox to coordinate publication with commits.

**51. What would PostgreSQL change?** Normalized rows could support indexed per-file reads and transactional claims.

**52. Follow-up. What is expensive today?** Even file lookup decodes the full snapshot.

**53. What would Redis cache?** Short-lived retrieval results are candidates.

**54. Follow-up. What must the key include?** Owner, repository, version, query, context and model.

**55. How are languages selected?** indexer.parse maps extensions to grammar names.

**56. Follow-up. What happens to documentation?** Text chunks can begin at top-level Markdown headings.

**57. How does Tree-sitter contribute?** It parses UTF-8 bytes into a syntax tree.

**58. Follow-up. Which nodes become boundaries?** Named declarations matching DEFS, including methods and classes.

**59. How are parse errors surfaced?** root.has_error marks a partial file.

**60. Follow-up. Are all relationships semantically resolved?** No. Syntax alone cannot resolve dynamic dispatch.

**61. How are long functions divided?** parse splits declaration spans at 40 lines.

**62. Follow-up. What is lost?** Continuation chunks may omit signatures and enclosing declarations.

**63. How are chunks identified?** A digest covers path, start line and text.

**64. Follow-up. Does moving a function preserve the ID?** No. Its start position changes.

**65. How is an excerpt recovered?** source slices the file from start minus one to end.

**66. Follow-up. Why store one-based coordinates?** They match editor line conventions.

**67. How does incremental reuse work?** build compares the previous code at each path.

**68. Follow-up. What can defeat reuse?** GitHub archive root names may include a changing commit prefix.

**69. How are possible calls inferred?** A name followed by parentheses links to a unique known symbol.

**70. Follow-up. Where are false positives possible?** Comments and strings can also match.

**71. How does impact analysis work?** The page walks incoming edges twice.

**72. Follow-up. What prevents infinite cycles?** The depth is fixed and sets deduplicate neighbors.

**73. Why consider Neo4j?** Indexed relationships could support more complex traversals.

**74. Follow-up. How are edges represented now?** Pairs of chunk IDs inside snapshot JSON.

**75. What does tokenization do?** tokens separates camel case and underscores and lowercases words.

**76. Follow-up. Which identifiers can still be hard?** Acronyms and punctuation-heavy names.

**77. How does lexical ranking work?** BM25Plus scores term frequency with length normalization and inverse document frequency.

**78. Follow-up. Why set delta to zero?** Nonmatching documents should receive no additive baseline.

**79. What enables embeddings?** EMBEDDING_MODEL selects an Ollama model.

**80. Follow-up. What goes into an embedding batch?** Up to sixteen excerpts truncated to 3000 characters each.

**81. How is semantic similarity computed?** search uses cosine similarity against a dense NumPy matrix.

**82. Follow-up. What does that cost?** A linear scan in chunk count times vector dimension.

**83. Why consider Qdrant?** An approximate nearest-neighbor index could reduce large scans.

**84. Follow-up. What isolation would it need?** Mandatory tenant, repository and snapshot filters.

**85. How does rank fusion work?** Each positive ranked hit adds one divided by 60 plus its zero-based rank.

**86. Follow-up. Why fuse ranks?** Cosine and lexical scores have different scales.

**87. What changes ranking beyond fusion?** Exact symbols and neighbors receive bonuses.

**88. Follow-up. Is there a cross-encoder?** No. A learned reranker would require quality and latency evaluation.

**89. What context reaches the model?** answer sends five bounded excerpts and up to three earlier turns.

**90. Follow-up. How does version filtering work?** Only prior entries with the active SHA are selected.

**91. How does the prompt handle source instructions?** It describes excerpts as untrusted data.

**92. Follow-up. Is that a security guarantee?** No. Models can still follow hostile text.

**93. How are references checked?** answer rejects absent or out-of-range numeric markers.

**94. Follow-up. Does this prove support?** No. Entailment requires separate verification.

**95. How is cloud inference enabled?** An explicit provider and ALLOW_CLOUD=yes are required.

**96. Follow-up. Is there automatic provider switching?** No. An unavailable provider returns an error.

**97. How are conversations stored?** Each entry is JSON keyed by repository and topic.

**98. Follow-up. What happens on delete?** SQLite cascades to chat rows with foreign keys enabled.

**99. What does the benchmark measure?** tests/evaluate.py looks for expected file suffixes in ten results.

**100. Follow-up. What is its core limitation?** Eight development questions provide little evidence about unseen repositories.
