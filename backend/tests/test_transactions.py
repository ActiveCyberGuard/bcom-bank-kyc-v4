"""50 lakh rule: withdrawals/transfers of BDT 5,000,000 or more need a clean sanctions + PEP screen of the account holder."""

import json

from sqlalchemy import select

from app.core.config import get_settings
from app.models.application import Account, Applicant
from app.models.audit import AuditLog
from app.models.screening import WatchlistEntry
from app.models.user import Role
from app.services.application_service import visible_to
from tests.conftest import login, make_user
from tests.helpers import GOOD, decide, make_app, submit

LAKH50 = 5_000_000


def customer(client, auth, nid="1990050500001", **over):
    """Onboard a clean customer through the real workflow and return the demo account number."""
    o, rv = auth("officer"), auth("reviewer")
    ref = make_app(client, o, national_id=nid, **over)
    assert submit(client, o, ref).json()["status"] == "PENDING_REVIEW"
    assert decide(client, rv, ref, "approve", "KYC verified").status_code == 200
    return client.get(f"/api/v1/applications/{ref}/account", headers=rv).json()[
        "account_number"
    ], ref


def fund(db, number, amount):
    acct = db.scalar(select(Account).where(Account.account_number == number))
    acct.balance = amount
    db.commit()


def balance(client, h, number):
    return client.get(f"/api/v1/transactions/account/{number}", headers=h).json()[
        "balance"
    ]


def tx(client, h, kind, src, amount, dst=None, note=None):
    body = {"tx_type": kind, "from_account": src, "amount": amount}
    if dst:
        body["to_account"] = dst
    if note:
        body["note"] = note
    return client.post("/api/v1/transactions", headers=h, json=body)


def list_pep_later(db, name=GOOD["full_name"], dob=GOOD["date_of_birth"], kind="pep"):
    """The customer was clean at onboarding and is added to a list afterwards."""
    db.add(
        WatchlistEntry(
            list_type=kind,
            name=name,
            date_of_birth=dob,
            national_id=None,
            note=f"MOCK {kind} (listed later)",
        )
    )
    db.commit()


# ------------------------------------------------------------------ normal money movement
def test_deposit_withdraw_and_transfer_move_the_right_money(client, auth, db):
    o = auth("officer")
    a, _ = customer(client, auth, "1990050500001")
    b, _ = customer(client, auth, "1990050500002", full_name="Second Customer")
    assert tx(client, o, "deposit", a, 1_000_000).status_code == 201
    assert tx(client, o, "transfer", a, 400_000, b).status_code == 201
    assert tx(client, o, "withdrawal", b, 100_000).status_code == 201
    assert (balance(client, o, a), balance(client, o, b)) == (600_000, 300_000)


def test_clean_customer_may_move_50_lakh_or_more_and_it_is_screened(client, auth, db):
    o = auth("officer")
    a, _ = customer(client, auth)
    b, _ = customer(client, auth, "1990050500002", full_name="Second Customer")
    fund(db, a, 20_000_000)
    r = tx(client, o, "transfer", a, LAKH50, b)
    assert (
        r.status_code == 201
        and r.json()["screened"] is True
        and r.json()["status"] == "COMPLETED"
    )
    assert tx(client, o, "withdrawal", a, 7_500_000).json()["screened"] is True
    assert balance(client, o, a) == 20_000_000 - LAKH50 - 7_500_000


def test_amounts_below_50_lakh_are_not_screened(client, auth, db):
    o = auth("officer")
    a, _ = customer(client, auth)
    fund(db, a, 20_000_000)
    list_pep_later(db)  # holder IS on the PEP list now
    r = tx(client, o, "withdrawal", a, LAKH50 - 1)  # 49,99,999: one taka under the line
    assert r.status_code == 201 and r.json()["screened"] is False


# ------------------------------------------------------------------ the block
def test_pep_holder_is_blocked_at_exactly_50_lakh_and_nothing_moves(client, auth, db):
    o = auth("officer")
    a, _ = customer(client, auth)
    b, _ = customer(client, auth, "1990050500002", full_name="Second Customer")
    fund(db, a, 20_000_000)
    list_pep_later(db)
    for kind, dst in (("withdrawal", None), ("transfer", b)):
        r = tx(client, o, kind, a, LAKH50, dst)
        assert (
            r.status_code == 403
            and "PEP" in r.json()["detail"]
            and "matches" in r.json()["detail"]
        ), r.text
    assert (
        balance(client, o, a) == 20_000_000 and balance(client, o, b) == 0
    )  # no money moved at all


def test_deposits_are_never_blocked(client, auth, db):
    a, _ = customer(client, auth)
    list_pep_later(db)
    assert tx(client, auth("officer"), "deposit", a, 9_000_000).status_code == 201


def test_sanctions_listing_after_onboarding_blocks_too(client, auth, db):
    a, _ = customer(client, auth)
    fund(db, a, 20_000_000)
    list_pep_later(
        db, kind="sanctions"
    )  # lists change: screening uses the CURRENT list
    r = tx(client, auth("officer"), "withdrawal", a, 6_000_000)
    assert r.status_code == 403 and "sanctions" in r.json()["detail"]


def test_potential_match_is_blocked_for_compliance_review(client, auth, db):
    a, _ = customer(client, auth)
    fund(db, a, 20_000_000)
    list_pep_later(
        db, dob="1971-01-01"
    )  # same name, different birth date: cannot be cleared automatically
    r = tx(client, auth("officer"), "withdrawal", a, LAKH50)
    assert (
        r.status_code == 403
        and "potential match" in r.json()["detail"]
        and "Compliance review" in r.json()["detail"]
    )


def test_both_lists_are_named_when_both_hit(client, auth, db):
    a, _ = customer(client, auth)
    fund(db, a, 20_000_000)
    list_pep_later(db)
    list_pep_later(db, kind="sanctions")
    d = tx(client, auth("officer"), "withdrawal", a, LAKH50).json()["detail"]
    assert "sanctions" in d and "PEP" in d


def test_blocked_attempt_is_stored_for_compliance_and_audited_without_personal_data(
    client, auth, db
):
    o = auth("officer")
    a, ref = customer(client, auth)
    fund(db, a, 20_000_000)
    list_pep_later(db)
    tx(client, o, "withdrawal", a, 6_000_000, note="Cash for property")
    blocked = client.get(
        "/api/v1/transactions?status=BLOCKED", headers=auth("compliance")
    ).json()
    assert blocked["total"] == 1
    item = blocked["items"][0]
    assert (
        item["status"] == "BLOCKED"
        and item["amount"] == 6_000_000
        and item["by"] == "officer1"
    )
    assert (
        item["screening"]["checked"] is True
        and "Compliance review" in item["block_reason"]
    )
    row = db.scalar(select(AuditLog).where(AuditLog.action == "TRANSACTION_BLOCKED"))
    assert (
        row
        and row.result == "DENIED"
        and row.application_id == ref
        and row.details["amount"] == 6_000_000
    )
    blob = json.dumps([r.details for r in db.scalars(select(AuditLog))]) + " ".join(
        r.username + r.action for r in db.scalars(select(AuditLog))
    )
    for secret in (a, GOOD["full_name"], GOOD["national_id"]):
        assert secret not in blob  # no account number, name or NID in the audit trail
    assert client.get("/api/v1/dashboard/stats", headers=auth("compliance")).json()[
        "kpis"
    ][-1] == {
        "key": "blocked_tx",
        "label": "Blocked transactions",
        "value": 1,
        "hint": "Sanctions or PEP stops on BDT 50 lakh+",
        "link": "/transactions?status=BLOCKED",
    }


def test_threshold_is_configuration_not_code(client, auth, db, monkeypatch):
    a, _ = customer(client, auth)
    fund(db, a, 5_000_000)
    list_pep_later(db)
    assert (
        tx(client, auth("officer"), "withdrawal", a, 2_000_000).status_code == 201
    )  # under 50 lakh: allowed
    monkeypatch.setattr(
        get_settings(), "high_value_threshold", 1_000
    )  # bank lowers the limit to BDT 1,000
    assert tx(client, auth("officer"), "withdrawal", a, 1_000).status_code == 403


# ------------------------------------------------------------------ validation
def test_input_validation_and_failures_are_audited(client, auth, db):
    o = auth("officer")
    a, _ = customer(client, auth)
    b, _ = customer(client, auth, "1990050500002", full_name="Second Customer")
    fund(db, a, 1_000)
    assert (
        tx(client, o, "withdrawal", a, 5_000).json()["detail"] == "Insufficient balance"
    )
    assert tx(client, o, "transfer", a, 10, "999999999999").status_code == 404
    assert tx(client, o, "withdrawal", "999999999999", 10).status_code == 404
    assert tx(client, o, "transfer", a, 10, a).status_code == 422
    assert (
        tx(client, o, "transfer", a, 10).status_code == 422
    )  # transfer without destination
    assert (
        tx(client, o, "withdrawal", a, 10, b).status_code == 422
    )  # withdrawal with destination
    for bad in (0, -5, 1_000_000_001):
        assert tx(client, o, "deposit", a, bad).status_code == 422
    assert (
        client.post(
            "/api/v1/transactions",
            headers=o,
            json={"tx_type": "deposit", "from_account": a, "amount": "lots"},
        ).status_code
        == 422
    )
    assert tx(client, o, "deposit", "123", 10).status_code == 422
    assert tx(client, o, "deposit", a, 10, note="<script>x</script>").status_code == 422
    assert client.get("/api/v1/transactions/account/abc", headers=o).status_code == 422
    assert (
        db.scalar(select(AuditLog).where(AuditLog.action == "TRANSACTION_REJECTED"))
        is not None
    )
    assert balance(client, o, a) == 1_000  # nothing leaked through


def test_account_lookup_masks_the_holder_name(client, auth):
    a, _ = customer(client, auth)
    r = client.get(f"/api/v1/transactions/account/{a}", headers=auth("officer")).json()
    assert (
        r["holder"] == "Te*** Ap*** On***"
        and GOOD["full_name"] not in json.dumps(r)
        and r["demo"] is True
    )


# ------------------------------------------------------------------ who may do what
def test_only_officers_operate_accounts(client, auth, db):
    a, _ = customer(client, auth)
    for role in ("reviewer", "compliance", "admin", "maintainer"):
        assert tx(client, auth(role), "deposit", a, 100).status_code == 403
        assert (
            client.get(
                f"/api/v1/transactions/account/{a}", headers=auth(role)
            ).status_code
            == 403
        )
    assert client.post("/api/v1/transactions", json={}).status_code == 401


def test_who_can_read_the_transaction_list(client, auth, db):
    a, _ = customer(client, auth)
    tx(client, auth("officer"), "deposit", a, 500)
    make_user(db, "officer2", Role.OFFICER)
    other = {
        "Authorization": f"Bearer {login(client, 'officer2').json()['access_token']}"
    }
    assert (
        client.get("/api/v1/transactions", headers=auth("officer")).json()["total"] == 1
    )
    assert (
        client.get("/api/v1/transactions", headers=other).json()["total"] == 0
    )  # officers see only their own
    assert (
        tx(client, other, "deposit", a, 700).status_code == 201
    )  # any teller can serve any customer
    for role in ("compliance", "admin"):
        assert (
            client.get("/api/v1/transactions", headers=auth(role)).json()["total"] == 2
        )
    for role in ("reviewer", "maintainer"):
        assert client.get("/api/v1/transactions", headers=auth(role)).status_code == 403
    assert client.get(
        "/api/v1/transactions/config", headers=auth("compliance")
    ).json() == {"currency": "BDT", "high_value_threshold": LAKH50}


# ------------------------------------------------------------------ the new maintainer role
def test_maintainer_sees_the_pipeline_and_health_but_no_customer_data(client, auth, db):
    customer(client, auth)
    m = auth("maintainer")
    assert client.get("/api/v1/system/pipeline", headers=m).status_code == 200
    assert client.get("/api/v1/system/health", headers=m).status_code == 200
    for path in (
        "/api/v1/applications",
        "/api/v1/dashboard/stats",
        "/api/v1/audit",
        "/api/v1/users",
        "/api/v1/risk-rules",
        "/api/v1/transactions",
    ):
        assert client.get(path, headers=m).status_code == 403, path
    assert (
        client.get("/api/v1/system/health", headers=auth("admin")).status_code == 200
    )  # admin keeps system health
    assert (
        client.get("/api/v1/system/pipeline", headers=auth("admin")).status_code == 403
    )  # but NOT the pipeline


def test_maintainer_is_blocked_by_the_query_layer_too(db, users):
    """Defense in depth: even if a route forgot its role check, the visibility filter returns nothing."""
    from app.services.application_service import create_draft

    create_draft(db, users["officer"], {"full_name": "Someone"})
    db.commit()
    assert (
        db.scalars(select(Applicant).where(visible_to(users["maintainer"]))).all() == []
    )


def test_admin_can_create_a_maintainer_account(client, auth):
    body = {
        "username": "ops.one",
        "email": "ops.one@demo.example.com",
        "full_name": "Ops One",
        "role": "maintainer",
        "password": "Str0ng!Passw0rd#",
    }
    r = client.post("/api/v1/users", headers=auth("admin"), json=body)
    assert r.status_code == 201 and r.json()["role"] == "maintainer"
    assert (
        client.post(
            "/api/v1/auth/login",
            json={"username": "ops.one", "password": body["password"]},
        ).status_code
        == 200
    )
