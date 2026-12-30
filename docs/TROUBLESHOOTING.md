# Troubleshooting

* A blank workspace after sign-in can indicate a stopped service. Check gateway.log, ai.log, http://127.0.0.1:8080/actuator/health and http://127.0.0.1:8000/health.
* A failed import preserves the old version. Verify the exact GitHub branch and read permissions or inspect archive limits. Re-index retries the same input.
* A model error can indicate a missing model, insufficient memory or a timeout. Check ollama list. Stop concurrent builds before testing on limited hardware. Clear EMBEDDING_MODEL and re-index for lexical-only retrieval.
* For a duplicate repository, choose a different branch label or reopen the existing entry. Deleting it removes conversations.
* Docker and native development use different databases. Inspect the correct workspace before concluding that data was lost.
