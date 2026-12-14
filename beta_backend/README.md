# Shweta owner-hosted beta gateway

Provider credentials belong only on the server. Each invited tester receives a separate random access token; store only its SHA-256 hash in `SHWETA_BETA_TOKEN_HASHES` (JSON mapping user IDs to hashes). Never distribute a provider key or activation bundle.

Local owner setup:

For this workspace, `prepare_beta_backend.py` creates `.env.backend` from the already
configured owner keys, plus a private local invitation at
`beta-data/invites/owner-local.json`. It refuses to overwrite existing settings.
These private files must never go into a friend package or source repository.
The local invitation works only on the owner's PC. The assistant is not launched
by preparing or starting the backend.

1. Copy `beta_backend/.env.example` to `.env.backend` at the repository root and enter your provider keys there.
2. Run `.venv312\Scripts\python.exe -m beta_backend.create_invite friend1`. Give the displayed token only to that friend and put its hash mapping in `.env.backend`.
3. Run `START_BETA_BACKEND.cmd`. Local desktop testing uses `http://127.0.0.1:8787`; friends on other PCs need your deployed HTTPS URL, not this loopback URL.

Container build: `docker build -f beta_backend/Dockerfile -t shweta-beta .`. Start with an owner-managed environment file and persistent `/data` volume, publishing only `127.0.0.1:8787:8787` behind your HTTPS reverse proxy. The root `.dockerignore` excludes all desktop credentials and personal files from the build context. Docker runtime has not been verified on this development PC because Docker is unavailable.

Example container start on your server:

```sh
docker run -d --name shweta-beta --restart unless-stopped --env-file .env.backend -e SHWETA_BETA_DATABASE=/data/quota.sqlite3 -p 127.0.0.1:8787:8787 -v shweta-beta-data:/data shweta-beta
```

The generated `.env.backend` uses unquoted single-line values compatible with
Docker's env-file parser. Place your HTTPS proxy in front of this loopback binding;
give testers the HTTPS address, never the internal port. Check `/health` and then
`/v1/session` with each tester's token before sending their invitation.

Set `GROQ_API_KEY`, `SHWETA_BETA_TOKEN_HASHES`, and `SHWETA_BETA_DATABASE` through the host's secret configuration. Start one worker with `uvicorn beta_backend.app:create_app --factory --host 127.0.0.1 --port 8787 --workers 1 --no-access-log`.

For deployment, place an HTTPS reverse proxy in front of the loopback service, limit request bodies to 2 MiB, persist the SQLite database, and restrict access to server secrets and the database. Do not expose this development HTTP port directly. The service has a per-token daily request budget (default 200), 20 requests/minute, four concurrent upstream calls, bounded input/output, and fixed provider endpoints/models. Quotas count failed provider attempts too, preventing free retries from exhausting owner credits. No request content or access tokens are logged by the application.

This is an invitation beta, not a billing system. There is no public registration, subscription payment flow, or shared master desktop token. Token revocation requires removing the corresponding hash and restarting the single worker. Hosted TLS, monitoring, token provisioning, privacy consent, provider licensing and spending alerts must be configured before public distribution.

To remove a tester's quota history, first revoke their hash and stop the service,
then use a parameterized SQLite `DELETE FROM usage WHERE user = ?` for their user ID.
Delete their records from owner-managed backups according to your stated retention
policy. Restart the service after the update. Never give friends `.env.backend`.
