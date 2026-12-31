# Deployment boundary

Use the local instructions in README.md. For a personal Linux VM, keep Compose bound to loopback and use an SSH tunnel to port 3001. Hosting, storage, bandwidth and cloud inference can cost money. Model memory requirements depend on model and context length. No minimum hardware specification has been validated.

### Optional GitHub identity overlay

The configuration in compose.oauth.yaml disables local login and removes the shared development token. It has not been validated with a live private account. Keep it behind a private HTTPS reverse proxy. Register the application in [GitHub developer settings](https://github.com/settings/developers), using the HTTPS origin followed by /login/oauth2/code/github for the callback. Set FRONTEND_URL to that origin without the final slash, and configure GITHUB_CLIENT_ID and GITHUB_CLIENT_SECRET in a local secret store.

Set GITHUB_TOKEN_DIR to an absolute, access-restricted directory outside the repository. An empty directory permits public imports. For private reads, provision a fine-grained GitHub token with read-only repository contents in gh-USERID.token, substituting the numeric GitHub account ID. Only grant repositories needed by that account. The directory is mounted read-only for both Python services. They check the token identity against the server-side owner. Token-backed snapshots require a token for content reads. Removing that file prevents further authenticated reads but does not purge stored data. Repository titles may remain listed. Delete the imported repository for data removal.

After building the images, include the OAuth overlay last in docker compose -f compose.yaml -f compose.full.yaml -f compose.oauth.yaml up -d --no-build. Do not use synthetic credentials outside configuration tests. The bundled shared development mode is for one user only. Public release still needs TLS, upstream body limits, access revocation tests and independent security review.

## Account controls and database prerequisites

The gateway in Compose uses the PostgreSQL service and applies Flyway migrations in the gateway schema before accepting requests. Outside Compose, production requires SPRING_DATASOURCE_URL, SPRING_DATASOURCE_USERNAME and SPRING_DATASOURCE_PASSWORD for PostgreSQL. The deployment account needs permission to create the gateway schema and its objects on first startup. Protect database credentials and restrict network access. The bundled stack uses the same database credentials for the gateway and repository service.

Production requires an HTTPS origin, matching OAuth callback, secure HttpOnly session cookies and a trusted proxy that preserves Origin. The login flow derives the owner from the numeric GitHub ID. The login access token is removed from the authorized-client service after the callback. Repository tokens remain separate. Sign out everywhere advances the account epoch, invalidating previous sessions on the next API request. Profile changes do not alter repository ownership. Local login is enabled only in the development environment with the development profile.

The gateway limits OAuth initiation to 120 attempts per minute per process. API throttling is per session. These bounds do not coordinate across replicas. Use independent rate controls at the reverse proxy for an exposed deployment. The tests use a loopback provider with synthetic credentials. A real GitHub application and callback are still required to validate production login.
