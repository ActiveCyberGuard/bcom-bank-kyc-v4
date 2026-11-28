# BCom Digital KYC — BCom Bank PLC
*Banking on Trust. Secured by Technology.*  **DEMO / NON-PRODUCTION. Synthetic data only.**

## What is in the box
Digital KYC and account-opening portal with maker-checker approvals, automated KYC/AML screening, a configurable risk engine,
a hash-chained audit trail and an end-to-end DevSecOps pipeline.

New in this version
- **OCR document cross-check:** the NID number and date of birth are read from the uploaded NID copy (PNG, JPG, PDF). A mismatch
  or unreadable document is marked, scored and routed to Compliance for a manual check.
- **Role-aware dashboards:** officer, reviewer, compliance and admin each see counts that describe their own work.
- **DevSecOps pipeline is Admin-only** (panel on the Admin dashboard plus a full page).
- A **Back** button on every page except the dashboard.

## Verified in the build environment
104 tests pass on **SQLite and PostgreSQL 16**, 96% coverage, Ruff and Bandit clean, `pip-audit` and `npm audit` report 0 known
vulnerabilities, workflows pass actionlint, Dockerfiles pass hadolint, gitleaks finds no secrets, OCR proven to work with the
network disabled. Not run here: Docker builds and the GitHub pipeline (no Docker or GitHub in the sandbox).

## Quick start without Docker (Python 3.11 or 3.12, NOT 3.13)
    cd backend
    python -m venv .venv && . .venv/bin/activate          # Windows: .venv\Scripts\Activate.ps1
    pip install -r requirements-dev.txt                    # includes the OCR engine (about 300 MB)
    cp .env.example .env     # fill SECRET_KEY and FIELD_ENCRYPTION_KEY (commands inside the file)
    alembic upgrade head
    DEMO_PASSWORD='<strong password>' python -m scripts.seed_demo
    uvicorn app.main:app --reload                          # http://localhost:8000/docs

    cd frontend && npm install && npm run dev              # http://localhost:5173

## Quick start with Docker
    bash infrastructure/scripts/gen-env.sh                 # Windows: powershell infrastructure\scripts\gen-env.ps1
    docker compose up -d --build
    docker compose --profile demo run --rm seed            # optional demo data (only seeds an empty database)
    # http://localhost:8080

## Documentation
`docs/architecture.md` · `docs/data-flow.md` · `docs/pipeline.md` · `docs/security.md` · `docs/runbook.md`

## Limitations
- OCR accuracy depends on scan quality, reads English/Latin digits only, and was tested on synthetic cards, not real photos.
- GitHub pipeline and Docker images are validated statically here; a first real run may need small tuning.
- UI primitives are shadcn/ui-*style* components written by hand. No frontend unit tests yet.
- See `docs/security.md` for the full list.
