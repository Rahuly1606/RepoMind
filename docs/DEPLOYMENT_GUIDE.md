# Deployment boundary

Use the local instructions in README.md. For a personal Linux VM, keep Compose bound to loopback and use an SSH tunnel to port 3001. Hosting, storage, bandwidth and cloud inference can cost money. Model memory requirements depend on model and context length. No minimum hardware specification has been validated.

### Optional GitHub identity overlay

The configuration in compose.oauth.yaml disables local login and removes the shared development token. It has not been validated with a live private account. Keep it behind a private HTTPS reverse proxy. Register the application in [GitHub developer settings](https://github.com/settings/developers), using the HTTPS origin followed by /login/oauth2/code/github for the callback. Set FRONTEND_URL to that origin without the final slash, and configure GITHUB_CLIENT_ID and GITHUB_CLIENT_SECRET in a local secret store.

Set GITHUB_TOKEN_DIR to an absolute, access-restricted directory outside the repository. An empty directory permits public imports. For private reads, provision a fine-grained GitHub token with read-only repository contents in gh-USERID.token, substituting the numeric GitHub account ID. Only grant repositories needed by that account. The directory is mounted read-only for both Python services. They check the token identity against the server-side owner. Token-backed snapshots require a token for content reads. Removing that file prevents further authenticated reads but does not purge stored data. Repository titles may remain listed. Delete the imported repository for data removal.

After building the images, include the OAuth overlay last in docker compose -f compose.yaml -f compose.full.yaml -f compose.oauth.yaml up -d --no-build. Do not use synthetic credentials outside configuration tests. The bundled shared development mode is for one user only. Public release still needs TLS, upstream body limits, access revocation tests and independent security review.
