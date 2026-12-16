# Architecture

BCom Digital KYC is a three-tier web application behind a single edge gateway. **DEMO / NON-PRODUCTION: synthetic data only.**

```mermaid
flowchart LR
  U[Browser<br/>React + TypeScript SPA] -->|HTTPS-ready| G[Nginx gateway<br/>rate limit, headers, /metrics blocked]
  G -->|/| F[Frontend container<br/>static files]
  G -->|/api /health| B[FastAPI backend]
  B --> AUTH[Auth + RBAC layer<br/>JWT, Argon2, lockout]
  B --> KYC[KYC screening service]
  B --> RISK[Risk engine<br/>configurable rules]
  B --> WF[Approval workflow service<br/>maker-checker]
  B --> AUD[Audit service<br/>hash chain]
  KYC & RISK & WF & AUD --> DB[(PostgreSQL 16)]
  B --> DOC[(Encrypted document volume<br/>outside web root)]
  P[Prometheus] -->|scrape /metrics| B
  GR[Grafana] --> P
```

## Layers and responsibilities

| Layer | Code | Responsibility |
|---|---|---|
| Presentation | `frontend/src` | Screens, client-side validation (Zod), no business rules that matter for security |
| Gateway | `infrastructure/nginx` | Only published port, rate limits, security headers, hides `/metrics`, body-size limit |
| API | `backend/app/api` | HTTP concerns only: routing, status codes, dependency injection |
| AuthN/AuthZ | `backend/app/security` | Argon2id, JWT (pinned HS256), revocation list, `require_roles()`, rate limiter |
| Domain services | `backend/app/services` | `screening_service`, `risk_service`, `application_service` (state machine), `audit_service`, `document_service` |
| Persistence | `backend/app/models`, `migrations` | SQLAlchemy models; Alembic is the only way the schema changes |
| Infra | `docker-compose.yml`, `.github` | Containers, pipeline, deploy and rollback scripts |

## Key design decisions

* **Separation of concerns:** routes never contain business rules; services never know about HTTP.
* **Authorization is enforced on the server.** Hidden menu items are only UX.
* **PII is stored as one AES-256-GCM blob per applicant**, bound to the record id (a copied blob does not decrypt elsewhere). Duplicate detection uses a keyed HMAC "blind index", so the NID itself is never stored in clear.
* **Workflow is an explicit state machine:** `DRAFT → SUBMITTED → KYC_SCREENING → PENDING_REVIEW | PENDING_COMPLIANCE → APPROVED | REJECTED`. Every transition writes `status_history` and an audit record.
* **Audit log is append-only at two levels:** an ORM guard and a PostgreSQL trigger (verified against PostgreSQL 16, including `TRUNCATE`), and hash-chained so tampering is detectable.
* **Backend is never published.** Only the gateway is, so client IP (rate limiting, audit) comes from the trusted `X-Forwarded-For` the gateway overwrites.

## Data model (summary)

`users` · `revoked_tokens` · `applicants` (encrypted PII blob + non-sensitive columns) · `application_documents` · `status_history` · `accounts` · `watchlist_entries` (mock) · `risk_rules` · `audit_logs`.

## OCR service

`backend/app/services/ocr_service.py` reads the NID number and date of birth from the uploaded NID copy and compares them with the
form. It runs inside the backend container (no external call), writes only encrypted results, and feeds the screening engine
(`document_ocr` check) and the risk engine (`doc_mismatch`, `doc_unverified`). The OCR packages add about 300 MB to the Python
environment (about 175 MB in the Docker image, which uses headless OpenCV).

## Role-based dashboards

Each role's counts come from its own scope, computed in `dashboard_service.py`:

| Role | Cards describe |
|---|---|
| Officer | applications I created (drafts, in progress, approved, rejected, high risk) |
| Reviewer | my review queue, approved/rejected **by me**, escalated by me |
| Compliance | cases that reached Compliance, critical, document-check flags, approved/rejected by me |
| Admin | bank-wide submitted applications and system health (no pipeline) |
| Maintainer | no business numbers at all: the **DevSecOps pipeline** and platform health only |

Every card links to a list with the same filter, and a test asserts that the card number equals the list size.
