"""Live DevSecOps pipeline status, read from the GitHub Actions API (read-only)."""

import json
import re
import time
import urllib.request

GH_API = "https://api.github.com"  # fixed host: no user-controlled URLs (no SSRF)
REPO_RE = re.compile(r"^[A-Za-z0-9_.-]{1,100}/[A-Za-z0-9_.-]{1,100}$")
TAG_RE = re.compile(r"\bS(\d{1,2})\b")
WORKFLOW_FILE = "pipeline.yml"

STAGES = [
    (1, "Source control", "Feature branches, pull requests, protected main"),
    (2, "Code quality", "Ruff, type-check, SonarQube quality gate"),
    (3, "Automated testing", "Pytest on PostgreSQL, 70% coverage gate"),
    (4, "Security scanning", "Gitleaks, pip-audit, npm audit, Bandit, Trivy"),
    (5, "Build", "Reproducible Docker builds + image scan"),
    (6, "Artifact management", "Versioned images in private registry"),
    (7, "Deployment", "Dev, Staging (auto) and Production (manual approval)"),
    (8, "Dynamic security testing", "OWASP ZAP baseline against staging"),
    (9, "Database migration", "Alembic with backup and failure handling"),
    (10, "Rollback", "Automatic restore of previous image on failed health check"),
    (11, "Monitoring", "Post-deploy health verification, Prometheus metrics"),
]
_cache: dict = {"at": 0.0, "key": None, "value": None}


def _fetch(path: str, token: str) -> dict:
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "bcom-digital-kyc",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(GH_API + path, headers=headers)  # noqa: S310 - fixed https host
    with urllib.request.urlopen(req, timeout=8) as r:  # nosec B310
        return json.loads(r.read())


def _state(item: dict) -> str:
    if item.get("status") != "completed":
        return "running" if item.get("status") == "in_progress" else "queued"
    return {"success": "success", "skipped": "skipped"}.get(
        item.get("conclusion"), "failed"
    )


def _aggregate(states: list[str]) -> str:
    if not states:
        return "not_run"
    if "failed" in states:
        return "failed"
    if "running" in states or "queued" in states:
        return "running"
    if "success" in states:
        return "success"
    return "skipped"


def build_stages(jobs: list[dict]) -> list[dict]:
    """A job or a step whose name contains 'S<n>' belongs to stage n."""
    per: dict[int, list[dict]] = {n: [] for n, _, _ in STAGES}
    for job in jobs:
        for m in TAG_RE.finditer(job.get("name", "")):
            per.setdefault(int(m.group(1)), []).append(
                {"name": job["name"], "state": _state(job)}
            )
        for step in job.get("steps", []) or []:
            for m in TAG_RE.finditer(step.get("name", "")):
                per.setdefault(int(m.group(1)), []).append(
                    {"name": step["name"], "state": _state(step)}
                )
    return [
        {
            "id": n,
            "name": name,
            "description": desc,
            "status": _aggregate([j["state"] for j in per[n]]),
            "jobs": per[n],
        }
        for n, name, desc in STAGES
    ]


def pipeline_status(repo: str, token: str = "") -> dict:
    if not repo:
        stages = build_stages([])
        for s in stages:
            s["status"] = "not_configured"
        return {"configured": False, "run": None, "stages": stages, "error": None}
    if not REPO_RE.match(repo):
        return {
            "configured": False,
            "run": None,
            "stages": build_stages([]),
            "error": "Invalid GITHUB_REPOSITORY",
        }
    if _cache["key"] == repo and time.time() - _cache["at"] < 30:
        return _cache["value"]
    try:
        runs = _fetch(
            f"/repos/{repo}/actions/workflows/{WORKFLOW_FILE}/runs?per_page=1",
            token,
        ).get("workflow_runs", [])
        if not runs:
            out = {
                "configured": True,
                "run": None,
                "stages": build_stages([]),
                "error": None,
            }
        else:
            r = runs[0]
            jobs = _fetch(
                f"/repos/{repo}/actions/runs/{r['id']}/jobs?per_page=100",
                token,
            ).get("jobs", [])
            out = {
                "configured": True,
                "error": None,
                "stages": build_stages(jobs),
                "run": {
                    "number": r["run_number"],
                    "branch": r["head_branch"],
                    "sha": r["head_sha"][:7],
                    "event": r["event"],
                    "status": _state(r),
                    "url": r["html_url"],
                    "started_at": r["run_started_at"],
                },
            }
    except Exception as e:  # network/API errors must not break the admin UI
        out = {
            "configured": True,
            "run": None,
            "stages": build_stages([]),
            "error": f"GitHub API unavailable: {type(e).__name__}",
        }
    _cache.update(at=time.time(), key=repo, value=out)
    return out
