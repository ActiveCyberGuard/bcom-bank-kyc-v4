# Runbook

## Run locally with Docker (optional, needs Docker Desktop)

```bash
bash infrastructure/scripts/gen-env.sh                  # Windows: powershell infrastructure\scripts\gen-env.ps1
echo 'DEMO_PASSWORD=Choose!AStrongOne1' >> .env
docker compose up -d --build                            # db, migrate, backend, frontend, gateway
docker compose --profile demo run --rm seed             # optional demo users + 14 synthetic applicants
open http://localhost:8080
docker compose -f docker-compose.yml -f docker-compose.monitoring.yml up -d   # Grafana on :3000
```
Without Docker, use SQLite as in the root `README.md`.

## Deploy / rollback commands

| Action | Command |
|---|---|
| Deploy a tag | `bash infrastructure/scripts/deploy.sh <image_tag>` |
| Roll back to previous | `bash infrastructure/scripts/rollback.sh` |
| Roll back to a given tag | `bash infrastructure/scripts/rollback.sh <image_tag>` |
| Verify health | `bash infrastructure/scripts/verify.sh http://localhost:8080` |
| From GitHub | Actions → **Rollback** → Run workflow (environment + tag) |

`deploy.sh` order: record previous tag → `pg_dump` backup → pull → **migrate (abort on failure, nothing switched)** → switch containers → verify → **auto-rollback if unhealthy**.

## Database migrations

* Create: `alembic revision --autogenerate -m "msg"`, then **review** the file. CI fails if models and migrations drift.
* Rules: additive first (expand), remove later (contract), so the previous image keeps working on the new schema and rollback is safe.
* If a migration was destructive and must be undone: stop the app, `pg_restore --clean -d bcom_kyc backups/pre-<tag>-*.dump`, then deploy the old tag.

## Incidents

| Symptom | Check |
|---|---|
| Users cannot log in (423) | account locked 15 min; Admin → User administration → Unlock |
| 429 everywhere | gateway rate limit; check for a client loop in logs |
| `/health/ready` 503 | database down: `docker compose ps db`, `docker compose logs db` |
| Audit page shows **TAMPERED** | treat as a security incident: freeze writes, compare with the latest backup, identify the first invalid id |
| Backend refuses to start with key error | `SECRET_KEY` < 32 chars or `FIELD_ENCRYPTION_KEY` not base64 of 32 bytes |
| Decryption failures after restore | wrong `FIELD_ENCRYPTION_KEY`; PII cannot be recovered without the original key |

## Backups and keys

* Back up the `pgdata` volume (nightly `pg_dump`) and the `uploads` volume together.
* **Back up `.env` securely.** Losing `FIELD_ENCRYPTION_KEY` makes every stored PII field and document permanently unreadable.

## Monitoring

`/metrics` (internal only): `bcom_http_requests_total`, `bcom_http_request_seconds`. Grafana dashboard "BCom Digital KYC - API" shows rate, p95 latency, 5xx and 401/403/429. Logs are JSON on stdout (`docker compose logs backend`).
