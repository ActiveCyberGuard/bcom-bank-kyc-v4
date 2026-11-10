import pytest
from sqlalchemy import text

from app.models.audit import GENESIS_HASH, AuditLog
from app.services import audit_service
from tests.conftest import login


def test_chain_links_and_verifies(db):
    for i in range(5):
        audit_service.record(
            db, action="TEST", result="SUCCESS", username="u", details={"i": i}
        )
    rows = db.query(AuditLog).order_by(AuditLog.id).all()
    assert rows[0].prev_hash == GENESIS_HASH
    assert all(rows[i].prev_hash == rows[i - 1].entry_hash for i in range(1, 5))
    assert audit_service.verify_chain(db) == {
        "valid": True,
        "checked": 5,
        "first_invalid_id": None,
    }


def test_empty_chain_is_valid(db):
    assert audit_service.verify_chain(db)["valid"] is True


def test_tampering_is_detected(db):
    for i in range(4):
        audit_service.record(
            db, action="TEST", result="SUCCESS", username="u", details={"i": i}
        )
    # Simulate an attacker with raw DB access (bypasses the ORM guard).
    db.execute(text("UPDATE audit_logs SET result='FAILURE' WHERE id=2"))
    db.commit()
    out = audit_service.verify_chain(db)
    assert out["valid"] is False and out["first_invalid_id"] == 2


def test_deleted_row_is_detected(db):
    for _ in range(4):
        audit_service.record(db, action="TEST", result="SUCCESS", username="u")
    db.execute(text("DELETE FROM audit_logs WHERE id=2"))
    db.commit()
    assert audit_service.verify_chain(db)["valid"] is False


def test_orm_blocks_update_and_delete(db):
    e = audit_service.record(db, action="TEST", result="SUCCESS", username="u")
    e.result = "FAILURE"
    with pytest.raises(PermissionError):
        db.commit()
    db.rollback()
    db.delete(e)
    with pytest.raises(PermissionError):
        db.commit()


def test_sensitive_details_are_redacted(db):
    e = audit_service.record(
        db,
        action="TEST",
        result="SUCCESS",
        username="u",
        details={
            "national_id": "1234567890",
            "phone": "01700000000",
            "password": "x",
            "nested": {"home_address": "somewhere", "ok": 1},
            "list": [{"email": "a@b.c"}],
            "status": "fine",
        },
    )
    d = e.details
    assert d["national_id"] == d["phone"] == d["password"] == "[REDACTED]"
    assert d["nested"] == {"home_address": "[REDACTED]", "ok": 1}
    assert d["list"] == [{"email": "[REDACTED]"}] and d["status"] == "fine"


def test_login_events_are_audited_without_password(client, users, db):
    login(client, "officer1", "bad-password-1A!")
    login(client, "officer1")
    rows = db.query(AuditLog).filter_by(action="LOGIN").order_by(AuditLog.id).all()
    assert [r.result for r in rows] == ["FAILURE", "SUCCESS"]
    assert "bad-password" not in str([r.details for r in rows])


def test_audit_api_rbac(client, auth):
    assert client.get("/api/v1/audit", headers=auth("officer")).status_code == 403
    assert client.get("/api/v1/audit", headers=auth("reviewer")).status_code == 403
    assert client.get("/api/v1/audit", headers=auth("compliance")).status_code == 200
    assert client.get("/api/v1/audit", headers=auth("admin")).status_code == 200


def test_audit_filter_search_paginate(client, auth, db):
    for i in range(30):
        audit_service.record(
            db,
            action="APP_SUBMIT" if i % 2 else "APP_VIEW",
            result="SUCCESS",
            username="maker",
            application_id=f"APP-{i:04d}",
        )
    h = auth("admin")
    page = client.get(
        "/api/v1/audit?page_size=10&page=2&action=APP_SUBMIT", headers=h
    ).json()
    assert page["total"] == 15 and len(page["items"]) == 5
    assert (
        client.get("/api/v1/audit?application_id=APP-0003", headers=h).json()["total"]
        == 1
    )
    assert client.get("/api/v1/audit?q=maker", headers=h).json()["total"] == 30
    assert (
        client.get("/api/v1/audit?date_from=2999-01-01T00:00:00Z", headers=h).json()[
            "total"
        ]
        == 0
    )
    assert client.get("/api/v1/audit?page_size=5000", headers=h).status_code == 422


def test_verify_endpoint(client, auth, db):
    h = auth("compliance")
    assert client.get("/api/v1/audit/verify", headers=h).json()["valid"] is True
    db.execute(text("UPDATE audit_logs SET username='evil' WHERE id=1"))
    db.commit()
    assert client.get("/api/v1/audit/verify", headers=h).json()["valid"] is False


def test_export_csv_with_injection_guard(client, auth, db):
    audit_service.record(
        db, action='=HYPERLINK("http://evil")', result="SUCCESS", username="u"
    )
    r = client.get("/api/v1/audit/export", headers=auth("admin"))
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    assert "attachment" in r.headers["content-disposition"]
    assert "'=HYPERLINK" in r.text and ",=HYPERLINK" not in r.text
