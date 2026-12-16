# DevSecOps pipeline

```mermaid
flowchart LR
  S1[S1 Source policy] --> S2[S2 Lint + types]
  S1 --> S3[S3 Tests on PostgreSQL<br/>coverage >= 70%]
  S1 --> S4[S4 Gitleaks, pip-audit,<br/>npm audit, Bandit, Trivy]
  S3 --> S2b[S2 SonarQube gate]
  S2 & S3 & S4 --> S5[S5 Build + Trivy image scan]
  S5 & S2b --> S6[S6 Push to GHCR<br/>tag = commit SHA]
  S6 --> D[S7 Dev, automatic]
  D --> ST[S7 Staging, automatic<br/>S9 migrate, S11 verify, S8 ZAP]
  ST --> A{{Manual approval}} --> P[S7 Production<br/>S9 migrate, S11 verify]
  ST -. failed health .-> RB[S10 rollback]
```

**Anything red blocks everything to its right.** A committed secret (S4), a failing test or coverage below 70% (S3), a high or critical CVE (S4/S5) or a failed ZAP rule (S8) stops the release. This was demonstrated locally: gitleaks exits 1 on a planted key, **and keeps failing after the file is deleted** because the full git history is scanned.

| Stage | Where | Gate |
|---|---|---|
| S1 Source control | `pipeline.yml` `s1-source`, branch protection | branch naming, no tracked `.env`, PR review |
| S2 Code quality | `s2-lint`, `s2-sonar` | Ruff, type-check, build, SonarQube quality gate |
| S3 Automated testing | `s3-tests` | pytest on PostgreSQL 16; `--cov-fail-under=70`; migration up/down; trigger check |
| S4 Security scanning | `s4-security` (+ optional `s4-depcheck`) | Gitleaks, pip-audit, npm audit (high), Bandit, Trivy fs |
| S5 Build | `s5-build` | pinned base images, lockfiles, Trivy image scan (HIGH/CRITICAL) |
| S6 Artifact management | `s6-publish` | immutable tag = commit SHA, private GHCR, no secrets in images |
| S7 Deployment | `deploy.yml` | Dev auto, Staging auto after gates, Production needs approval |
| S8 Dynamic testing | `deploy.yml` (staging) | OWASP ZAP baseline; rules marked FAIL in `security/zap-rules.tsv` block |
| S9 Database migration | `deploy.yml`, `deploy.sh` | backup first; migrate before switching; failure aborts, old stack untouched |
| S10 Rollback | `rollback.yml`, `rollback.sh` | restore previous tag, then verify health |
| S11 Monitoring | `verify.sh`, `/metrics`, Prometheus + Grafana | health + smoke test after every deploy |

## One-time GitHub setup (about 15 minutes)

1. **Create the repository** (private is fine) and push this folder.
2. **Branch protection** (Settings → Branches → add rule for `main`, repeat for `develop`): require a pull request, require 1 approval, require review from Code Owners, require status checks (`S1 Source control policy`, `S2 Code quality (lint, types, build)`, `S3 Automated tests…`, `S4 Security scanning`), block force-push. Edit `.github/CODEOWNERS` with your username first.
3. **Environments** (Settings → Environments): create `dev`, `staging`, `production`. On `production` enable **Required reviewers** and add yourself. That is the manual approval gate.
4. **Optional secrets** for SonarQube: `SONAR_TOKEN` (repo secret), `SONAR_HOST_URL` (variable, default sonarcloud.io), and set `sonar.organization` in `sonar-project.properties`.
5. **Optional real servers:** per environment add secrets `DEPLOY_HOST`, `DEPLOY_USER`, `DEPLOY_PATH`, `DEPLOY_SSH_KEY`, `DEPLOY_KNOWN_HOSTS` and variable `ENV_URL`. Without them the pipeline deploys a **real ephemeral stack on the runner** (PostgreSQL, migrations, Nginx, the pushed images), runs the health check, smoke test and ZAP against it, then discards it.
6. **Live dashboard:** set `GITHUB_REPOSITORY=owner/repo` (and `GITHUB_TOKEN` for private repos) in the backend `.env`. The pipeline view belongs to the **Maintainer** role only (create one in User administration, role `maintainer`); Admin and Compliance cannot open it.

Git flow: `feature/*` or `fix/*` → pull request into `develop` → merge → Dev. Release PR `develop → main` → Dev → Staging → approval → Production.

## Demo for evaluators: "a secret blocks the release"

```bash
git checkout -b feature/oops
echo "AWS_ACCESS_KEY_ID=AKIA$(printf 'IOSFODNN7REALKEY')" > backend/app/oops.py   # fake key assembled at run time, so this doc itself stays clean
git add -A && git commit -m "oops" && git push -u origin feature/oops   # open a PR
```
S4 turns red, S5-S7 never start, the **Pipeline** page in the app shows "Stage S4 failed. Deployment is blocked". Delete the file and push again: it still fails, because the secret is in history. Use `git reset --hard HEAD~1 && git push --force` on that throwaway branch, or close the PR.
Similarly, make a test fail, or drop coverage below 70%, and S3 blocks.

## Honest notes

* The workflows were validated with **actionlint** (0 findings) and the Dockerfiles with **hadolint**, but a first real run happens on GitHub, where a step may need small tuning (e.g. ZAP findings on the very first scan, SonarCloud organization key).
* OWASP Dependency-Check is wired but opt-in (`ENABLE_DEPCHECK=true`) because it downloads the NVD database (slow without an `NVD_API_KEY`); pip-audit, npm audit and Trivy already gate by default.
