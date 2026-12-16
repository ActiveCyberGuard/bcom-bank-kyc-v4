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

## OCR operations

| Symptom | Cause / action |
|---|---|
| Every new application lands in Compliance with "document could not be verified" | OCR engine unavailable or failing. Check `docker compose logs backend`; verify `rapidocr-onnxruntime` is installed (`pip list`). The system fails safe on purpose |
| First upload after start is slow | the OCR model loads on first use (about 1-2 s); later reads take about 1.5 s per image |
| Backend memory grows | the OCR engine needs roughly 0.5-1 GB RAM; give the container at least 1 GB |
| `pip install` fails on `rapidocr-onnxruntime` | it supports Python 3.8 to 3.12. Use Python 3.11 or 3.12, not 3.13 |
| Old applications have no OCR data | they are checked lazily on the next document-check or submission |

## Transactions and the Maintainer role

| Task | How |
|---|---|
| Change the 50 lakh limit | set `HIGH_VALUE_THRESHOLD` (whole taka) in the backend environment and restart |
| A customer is blocked and should not be | Compliance verifies, corrects the watchlist entry or the customer file, then the officer retries |
| Create the people who maintain the platform | Admin, User administration, role **Maintainer** (they get the pipeline and health only) |
| Pipeline page says "Not connected" | set `GITHUB_REPOSITORY=owner/repo` (and `GITHUB_TOKEN` if private), restart; log in as a Maintainer |
