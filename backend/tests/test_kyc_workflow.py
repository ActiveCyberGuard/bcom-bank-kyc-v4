from sqlalchemy import select, text

from app.models.application import Account, Applicant
from app.models.audit import AuditLog
from tests.helpers import GOOD, PDF, PNG, decide, make_app, submit, watchlist


def detail(client, h, ref, reveal=False):
    return client.get(
        f"/api/v1/applications/{ref}?reveal={'true' if reveal else 'false'}", headers=h
    ).json()


# ---------- registration, encryption, masking ----------
def test_only_officer_can_create(client, auth):
    for role in ("reviewer", "compliance", "admin"):
        assert (
            client.post(
                "/api/v1/applications", headers=auth(role), json=GOOD
            ).status_code
            == 403
        )


def test_pii_encrypted_at_rest_and_masked_in_responses(client, auth, db):
    ref = make_app(client, auth("officer"))
    raw = db.execute(text("SELECT pii_enc, nid_index FROM applicants")).one()
    assert (
        "Test Applicant" not in raw[0]
        and GOOD["national_id"] not in raw[0]
        and GOOD["national_id"] not in raw[1]
    )
    d = detail(client, auth("officer"), ref)
    assert (
        d["national_id"] == "*********0001"
        and d["phone"].startswith("0171")
        and "*" in d["phone"]
    )
    assert d["email"].startswith("t***@") and d["present_address"].endswith("***")
    assert (
        detail(client, auth("officer"), ref, reveal=True)["national_id"]
        == GOOD["national_id"]
    )


def test_input_validation(client, auth):
    h = auth("officer")
    for bad in (
        {"phone": "12345"},
        {"postal_code": "ABCD"},
        {"email": "nope"},
        {"national_id": "12ab"},
        {"full_name": "<script>alert(1)</script>"},
        {"monthly_income": -5},
        {"gender": "x"},
        {"account_type": "platinum"},
    ):
        assert (
            client.post("/api/v1/applications", headers=h, json=bad).status_code == 422
        ), bad


def test_draft_update_and_visibility(client, auth, db):
    h = auth("officer")
    ref = make_app(client, h, docs=False)
    r = client.put(
        f"/api/v1/applications/{ref}", headers=h, json={"occupation": "Doctor"}
    )
    assert r.status_code == 200 and r.json()["occupation"] == "Doctor"
    # other roles must not see someone else's draft
    assert (
        client.get(f"/api/v1/applications/{ref}", headers=auth("reviewer")).status_code
        == 404
    )
    assert (
        client.get("/api/v1/applications", headers=auth("reviewer")).json()["total"]
        == 0
    )
    assert (
        client.put(
            f"/api/v1/applications/{ref}", headers=auth("reviewer"), json={}
        ).status_code
        == 403
    )


# ---------- documents ----------
def test_document_upload_security(client, auth, db):
    h = auth("officer")
    ref = make_app(client, h, docs=False)
    url = f"/api/v1/applications/{ref}/documents"

    def up(t, name, data):
        return client.post(
            url, headers=h, data={"doc_type": t}, files={"file": (name, data)}
        )

    assert (
        up("photo", "evil.png", b"MZ\x90\x00 not an image").status_code == 422
    )  # wrong magic bytes
    assert up("photo", "x.png", PDF).status_code == 422  # PDF not allowed as photo
    assert up("passport", "x.png", PNG).status_code == 422  # unknown type
    assert up("photo", "x.png", b"").status_code == 422  # empty
    assert (
        up("photo", "x.png", PNG + b"0" * (5 * 1024 * 1024)).status_code == 422
    )  # too large
    ok = up("photo", "../../etc/passwd.png", PNG)
    assert ok.status_code == 201 and ok.json()["name"] == "passwd.png"  # path stripped
    import pathlib

    from app.core.config import get_settings

    stored = list(pathlib.Path(get_settings().upload_dir).iterdir())
    assert stored and all(
        PNG[:8] not in f.read_bytes() for f in stored
    )  # encrypted on disk


def test_document_download_roundtrip_and_access(client, auth):
    h = auth("officer")
    ref = make_app(client, h)
    doc = detail(client, h, ref)["documents"][0]
    r = client.get(f"/api/v1/applications/{ref}/documents/{doc['id']}", headers=h)
    assert r.status_code == 200 and (r.content.startswith(PNG[:8]) or r.content == PDF)
    assert (
        client.get(
            f"/api/v1/applications/{ref}/documents/{doc['id']}", headers=auth("admin")
        ).status_code
        == 404
    )  # draft hidden


# ---------- screening + risk ----------
def test_clean_application_routes_to_reviewer(client, auth):
    h = auth("officer")
    ref = make_app(client, h)
    d = submit(client, h, ref).json()
    assert (
        d["status"] == "PENDING_REVIEW"
        and d["risk_level"] == "low"
        and d["risk_score"] == 0
    )
    assert d["screening"]["overall"] == "PASSED"
    assert [x["to"] for x in d["history"]] == [
        "DRAFT",
        "SUBMITTED",
        "KYC_SCREENING",
        "PENDING_REVIEW",
    ]


def test_sanctions_match_is_critical_and_goes_to_compliance(client, auth, db):
    watchlist(db)
    h = auth("officer")
    ref = make_app(
        client,
        h,
        full_name="Bad Actor Example",
        date_of_birth="1970-01-01",
        national_id="1970010100099",
    )
    d = submit(client, h, ref).json()
    assert (
        d["status"] == "PENDING_COMPLIANCE"
        and d["risk_critical"]
        and d["risk_level"] == "high"
    )
    assert {c["check"]: c["status"] for c in d["screening"]["checks"]}[
        "sanctions"
    ] == "FLAGGED"


def test_fuzzy_name_potential_match_and_pep(client, auth, db):
    watchlist(db)
    h = auth("officer")
    ref = make_app(
        client,
        h,
        full_name="Pep Persn Example",
        national_id="1990050500002",
        date_of_birth="1990-01-01",
    )
    d = submit(client, h, ref).json()
    checks = {c["check"]: c["status"] for c in d["screening"]["checks"]}
    assert checks["pep"] == "POTENTIAL_MATCH" and d["status"] == "PENDING_COMPLIANCE"
    ref2 = make_app(
        client,
        h,
        full_name="Pep Person Example",
        date_of_birth="1965-02-02",
        national_id="1965020200003",
    )
    d2 = submit(client, h, ref2).json()
    assert {c["check"]: c["status"] for c in d2["screening"]["checks"]}[
        "pep"
    ] == "FLAGGED"
    assert "pep_match" in [f["key"] for f in d2["risk_factors"]]


def test_duplicate_invalid_nid_underage_missing_and_funds(client, auth):
    h = auth("officer")
    make_app(client, h)
    dup = submit(client, h, make_app(client, h, full_name="Someone Else")).json()
    assert "duplicate_applicant" in [f["key"] for f in dup["risk_factors"]]
    bad = submit(client, h, make_app(client, h, national_id="12345")).json()
    assert "invalid_nid" in [f["key"] for f in bad["risk_factors"]]
    kid = submit(
        client,
        h,
        make_app(client, h, date_of_birth="2015-01-01", national_id="2015010100001"),
    ).json()
    assert (
        "underage" in [f["key"] for f in kid["risk_factors"]]
        and kid["status"] == "PENDING_COMPLIANCE"
    )
    miss = submit(
        client, h, make_app(client, h, docs=False, national_id="1990050500077")
    ).json()
    assert "missing_info" in [f["key"] for f in miss["risk_factors"]]
    fund = submit(
        client,
        h,
        make_app(
            client, h, national_id="1990050500078", source_of_funds="other_unverified"
        ),
    ).json()
    assert "suspicious_funds" in [f["key"] for f in fund["risk_factors"]]
    stud = submit(
        client,
        h,
        make_app(
            client,
            h,
            national_id="1990050500079",
            occupation="Student",
            monthly_income=500000,
        ),
    ).json()
    assert "suspicious_funds" in [f["key"] for f in stud["risk_factors"]]


def test_submit_rules(client, auth):
    h = auth("officer")
    ref = make_app(client, h)
    assert client.post("/api/v1/applications", headers=h, json={}).status_code == 201
    empty = client.post(
        "/api/v1/applications", headers=h, json={"occupation": "x"}
    ).json()["ref"]
    assert submit(client, h, empty).status_code == 422  # name + NID required
    assert submit(client, auth("reviewer"), ref).status_code == 403
    assert submit(client, h, ref).status_code == 200
    assert submit(client, h, ref).status_code == 409  # not a draft any more
    assert (
        client.put(
            f"/api/v1/applications/{ref}", headers=h, json={"occupation": "y"}
        ).status_code
        == 409
    )


def test_risk_rules_are_configurable(client, auth):
    h = auth("officer")
    admin = auth("admin")
    make_app(client, h)
    assert (
        client.put(
            "/api/v1/risk-rules/duplicate_applicant", headers=admin, json={"points": 90}
        ).status_code
        == 200
    )
    d = submit(client, h, make_app(client, h, full_name="Dup Person")).json()
    assert d["risk_level"] == "high" and d["status"] == "PENDING_COMPLIANCE"
    client.put(
        "/api/v1/risk-rules/duplicate_applicant", headers=admin, json={"enabled": False}
    )
    d2 = submit(client, h, make_app(client, h, full_name="Dup Two")).json()
    assert "duplicate_applicant" not in [f["key"] for f in d2["risk_factors"]]
    assert (
        client.put(
            "/api/v1/risk-rules/duplicate_applicant", headers=h, json={"points": 1}
        ).status_code
        == 403
    )
    assert (
        client.put(
            "/api/v1/risk-rules/nonsense", headers=admin, json={"points": 1}
        ).status_code
        == 404
    )
    assert any(
        r["key"] == "sanctions_match"
        for r in client.get("/api/v1/risk-rules", headers=auth("compliance")).json()
    )


# ---------- maker-checker ----------
def test_reviewer_approval_creates_demo_account(client, auth, db):
    ref = make_app(client, auth("officer"))
    submit(client, auth("officer"), ref)
    assert decide(client, auth("officer"), ref, "approve").status_code == 403
    assert (
        decide(client, auth("compliance"), ref, "approve").status_code == 403
    )  # not their queue
    r = decide(client, auth("reviewer"), ref, "approve", "KYC verified")
    assert r.status_code == 200 and r.json()["status"] == "APPROVED"
    acct = client.get(
        f"/api/v1/applications/{ref}/account", headers=auth("reviewer")
    ).json()
    assert (
        acct["account_number"].startswith("99")
        and len(acct["account_number"]) == 12
        and acct["demo"]
    )
    assert "DEMO" in acct["notice"]
    assert (
        decide(client, auth("reviewer"), ref, "approve").status_code == 409
    )  # already decided
    assert db.scalar(select(Account.id)) is not None


def test_rejection_requires_reason_and_final(client, auth):
    ref = make_app(client, auth("officer"))
    submit(client, auth("officer"), ref)
    rv = auth("reviewer")
    assert decide(client, rv, ref, "reject").status_code == 422
    assert decide(client, rv, ref, "reject", "no").status_code == 422
    assert (
        decide(client, rv, ref, "reject", "Documents unreadable").json()["status"]
        == "REJECTED"
    )
    assert decide(client, rv, ref, "approve").status_code == 409


def test_maker_cannot_decide_own_application(client, auth, db, users):
    ref = make_app(client, auth("officer"))
    submit(client, auth("officer"), ref)
    app = db.scalar(select(Applicant).where(Applicant.ref == ref))
    app.created_by = users["reviewer"].id  # reviewer is now the maker
    db.commit()
    r = decide(client, auth("reviewer"), ref, "approve")
    assert r.status_code == 403 and "own application" in r.json()["detail"]


def test_compliance_flow_and_escalation(client, auth, db):
    watchlist(db)
    o = auth("officer")
    sanc = make_app(
        client,
        o,
        full_name="Bad Actor Example",
        date_of_birth="1970-01-01",
        national_id="1970010100099",
    )
    submit(client, o, sanc)
    assert (
        decide(client, auth("reviewer"), sanc, "approve", "x" * 20).status_code == 403
    )  # reviewer can't touch high risk
    assert (
        decide(client, auth("compliance"), sanc, "approve", "ok").status_code == 422
    )  # critical needs justification
    assert (
        decide(
            client, auth("compliance"), sanc, "reject", "Confirmed mock sanctions hit"
        ).json()["status"]
        == "REJECTED"
    )
    # reviewer escalation
    ref = make_app(client, o, national_id="1990050500555")
    submit(client, o, ref)
    assert decide(client, auth("reviewer"), ref, "escalate").status_code == 422
    assert (
        decide(
            client, auth("reviewer"), ref, "escalate", "Unusual deposit pattern"
        ).json()["status"]
        == "PENDING_COMPLIANCE"
    )
    assert (
        decide(
            client, auth("compliance"), ref, "approve", "Cleared after review"
        ).json()["status"]
        == "APPROVED"
    )
    # underage can never be approved
    kid = make_app(client, o, date_of_birth="2015-01-01", national_id="2015010100002")
    submit(client, o, kid)
    assert (
        decide(
            client, auth("compliance"), kid, "approve", "override attempt long enough"
        ).status_code
        == 422
    )


def test_history_and_reveal_permissions(client, auth):
    o = auth("officer")
    ref = make_app(client, o)
    submit(client, o, ref)
    decide(client, auth("reviewer"), ref, "approve", "good")
    hist = detail(client, auth("reviewer"), ref)["history"]
    assert (
        hist[-1]["to"] == "APPROVED"
        and hist[-1]["by"] == "reviewer1"
        and hist[-1]["reason"] == "good"
    )
    assert (
        client.get(
            f"/api/v1/applications/{ref}?reveal=true", headers=auth("admin")
        ).status_code
        == 403
    )
    assert (
        client.get(
            f"/api/v1/applications/{ref}?reveal=true", headers=auth("reviewer")
        ).status_code
        == 200
    )


def test_list_filters_and_scoping(client, auth):
    o = auth("officer")
    r1 = make_app(client, o)
    submit(client, o, r1)
    make_app(client, o, national_id="1990050500088")
    assert (
        client.get("/api/v1/applications?status=DRAFT", headers=o).json()["total"] == 1
    )
    assert (
        client.get("/api/v1/applications?risk_level=low", headers=o).json()["total"]
        == 1
    )
    assert (
        client.get(f"/api/v1/applications?q={r1[:8].lower()}", headers=o).json()[
            "total"
        ]
        >= 1
    )
    assert (
        client.get("/api/v1/applications", headers=auth("reviewer")).json()["total"]
        == 1
    )  # no drafts
    assert (
        client.get("/api/v1/applications/APP-0000-NOPE", headers=o).status_code == 404
    )


# ---------- audit + dashboards ----------
def test_audit_contains_no_pii(client, auth, db):
    o = auth("officer")
    ref = make_app(client, o)
    submit(client, o, ref)
    client.get(f"/api/v1/applications/{ref}?reveal=true", headers=o)
    decide(client, auth("reviewer"), ref, "approve", "fine")
    blob = " ".join(
        f"{r.username}{r.action}{r.details}{r.application_id}"
        for r in db.scalars(select(AuditLog))
    )
    for secret in (
        GOOD["full_name"],
        GOOD["national_id"],
        GOOD["phone"],
        GOOD["email"],
        "Gulshan",
    ):
        assert secret not in blob
    actions = {r.action for r in db.scalars(select(AuditLog))}
    assert {
        "APPLICATION_CREATE",
        "DOCUMENT_UPLOAD",
        "APPLICATION_SUBMIT",
        "APPLICATION_APPROVE",
        "PII_REVEAL",
    } <= actions


def test_dashboard_and_system_health(client, auth):
    o = auth("officer")
    submit(client, o, make_app(client, o))
    r2 = make_app(client, o, national_id="1990050500099")
    submit(client, o, r2)
    decide(client, auth("reviewer"), r2, "approve", "ok")
    s = client.get("/api/v1/dashboard/stats", headers=auth("admin")).json()
    assert (
        s["total"] == 2
        and s["approved"] == 1
        and s["pending"] == 1
        and len(s["weekly"]) == 8
        and len(s["monthly"]) == 6
    )
    assert s["risk_distribution"]["low"] == 2 and "recent_audit" in s
    assert "recent_audit" not in client.get("/api/v1/dashboard/stats", headers=o).json()
    h = client.get("/api/v1/system/health", headers=auth("admin")).json()
    assert (
        h["status"] == "healthy"
        and h["audit_chain"]["valid"]
        and h["counts"]["applications"] == 2
    )
    assert client.get("/api/v1/system/health", headers=o).status_code == 403
