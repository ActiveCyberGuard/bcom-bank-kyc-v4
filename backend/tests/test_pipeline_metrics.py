import pytest

from app.services import pipeline_service as ps


def job(name, status="completed", conclusion="success", steps=None):
    return {
        "name": name,
        "status": status,
        "conclusion": conclusion,
        "steps": steps or [],
    }


def test_stage_aggregation_from_jobs_and_steps():
    stages = {
        s["id"]: s
        for s in ps.build_stages(
            [
                job("S2 Code quality"),
                job("S3 Tests", conclusion="failure"),
                job("S4 Security", status="in_progress", conclusion=None),
                job(
                    "Deploy staging",
                    steps=[
                        job("S7 Deploy stack"),
                        job("S9 Run migrations"),
                        job("S10 Auto-rollback", conclusion="skipped"),
                    ],
                ),
            ]
        )
    }
    assert (
        stages[2]["status"] == "success"
        and stages[3]["status"] == "failed"
        and stages[4]["status"] == "running"
    )
    assert stages[7]["status"] == "success" and stages[9]["status"] == "success"
    assert stages[10]["status"] == "skipped"  # rollback on standby
    assert stages[8]["status"] == "not_run" and len(stages) == 11


def test_not_configured_and_invalid_repo():
    assert ps.pipeline_status("")["configured"] is False
    bad = ps.pipeline_status("evil/../../x; rm -rf")
    assert bad["error"] == "Invalid GITHUB_REPOSITORY"


def test_live_status_with_mocked_github(monkeypatch):
    ps._cache.update(at=0.0, key=None, value=None)

    def fake(path, token):
        if "/runs?" in path:
            return {
                "workflow_runs": [
                    {
                        "id": 9,
                        "run_number": 7,
                        "head_branch": "main",
                        "head_sha": "abcdef123456",
                        "event": "push",
                        "status": "completed",
                        "conclusion": "success",
                        "html_url": "https://github.com/o/r/actions/runs/9",
                        "run_started_at": "2026-01-01T00:00:00Z",
                    }
                ]
            }
        return {"jobs": [job("S2 Code quality"), job("S3 Tests")]}

    monkeypatch.setattr(ps, "_fetch", fake)
    out = ps.pipeline_status("owner/repo")
    assert (
        out["run"]["number"] == 7
        and out["run"]["sha"] == "abcdef1"
        and out["stages"][1]["status"] == "success"
    )
    ps._cache.update(at=0.0, key=None, value=None)


def test_github_failure_is_contained(monkeypatch):
    ps._cache.update(at=0.0, key=None, value=None)
    monkeypatch.setattr(ps, "_fetch", lambda *a: (_ for _ in ()).throw(TimeoutError()))
    out = ps.pipeline_status("owner/repo")
    assert "TimeoutError" in out["error"] and out["run"] is None
    ps._cache.update(at=0.0, key=None, value=None)


def test_pipeline_endpoint_rbac_and_shape(client, auth, monkeypatch):
    monkeypatch.delenv("GITHUB_REPOSITORY", raising=False)
    ps._cache.update(at=0.0, key=None, value=None)
    orig = ps.pipeline_status
    monkeypatch.setattr(
        ps, "pipeline_status", lambda repo="", token="": orig("", token)
    )

    assert (
        client.get("/api/v1/system/pipeline", headers=auth("officer")).status_code
        == 403
    )
    r = client.get("/api/v1/system/pipeline", headers=auth("admin")).json()
    assert r["configured"] is False and len(r["stages"]) == 11


def test_metrics_endpoint_counts_requests(client):
    client.get("/health/live")
    body = client.get("/metrics").text
    assert (
        'bcom_http_requests_total{method="GET",route="/health/live",status="200"}'
        in body
    )
    assert "bcom_http_request_seconds_bucket" in body
    assert "/metrics" not in client.get("/openapi.json").text  # hidden from API docs


@pytest.mark.parametrize("path", ["/metrics"])
def test_metrics_has_no_pii(client, path):
    assert "applicant" not in client.get(path).text.lower()
