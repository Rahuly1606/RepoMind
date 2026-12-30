# Local development only

Keep all ports on loopback and use a trusted single-user machine. Development sessions share one identity. Local ZIP bytes including ignored files remain in the database to support re-indexing. Remove secrets before importing. No encryption at rest is provided. The scanner never executes imported files.

Treat model output as untrusted. Cloud mode can transmit source, questions and conversation history to the chosen provider. Keep ALLOW_CLOUD disabled unless authorized. Never put secrets in frontend settings. Production use requires independent security review, hardened upload limits, OAuth integration tests, per-user private access controls and isolation of internal services.
