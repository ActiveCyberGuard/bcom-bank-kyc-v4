"""Dashboard numbers must move logically, per role, as an application travels through the workflow."""

from app.models.user import Role
from tests.conftest import login, make_user
from tests.helpers import decide, make_app, submit, watchlist


def kpis(client, h):
    return {
        k["key"]: k["value"]
        for k in client.get("/api/v1/dashboard/stats", headers=h).json()["kpis"]
    }


def hdr(client, name):
    return {"Authorization": f"Bearer {login(client, name).json()['access_token']}"}


def test_counts_follow_each_role_through_the_workflow(client, auth, db):
    watchlist(db)
    make_user(db, "officer2", Role.OFFICER)
    o1, o2, rv, co, ad = (
        auth("officer"),
        hdr(client, "officer2"),
        auth("reviewer"),
        auth("compliance"),
        auth("admin"),
    )

    a = make_app(client, o1, national_id="1990050500101")  # low risk, stays in review
    b = make_app(client, o1, national_id="1990050500102")  # will be approved
    c = make_app(client, o1, national_id="1990050500103")  # will be rejected
    d = make_app(
        client,
        o1,
        full_name="Bad Actor Example",
        date_of_birth="1970-01-01",
        national_id="1970010100099",
    )
    make_app(client, o1, docs=False, national_id="1990050500104")  # stays a draft
    f = make_app(
        client, o2, national_id="1990050500106"
    )  # another officer's application
    for ref, h in ((a, o1), (b, o1), (c, o1), (d, o1), (f, o2)):
        assert submit(client, h, ref).status_code == 200
    assert decide(client, rv, b, "approve", "ok").status_code == 200
    assert decide(client, rv, c, "reject", "Documents unreadable").status_code == 200

    # ---- after submissions and the reviewer's two decisions
    assert kpis(client, o1) == {
        "total": 5,
        "drafts": 1,
        "pending": 2,
        "approved": 1,
        "rejected": 1,
        "high_risk": 1,
    }
    assert kpis(client, o2) == {
        "total": 1,
        "drafts": 0,
        "pending": 1,
        "approved": 0,
        "rejected": 0,
        "high_risk": 0,
    }  # isolation
    assert kpis(client, rv) == {
        "awaiting": 2,
        "approved_me": 1,
        "rejected_me": 1,
        "escalated_me": 0,
        "medium_queue": 0,
        "handled": 2,
    }
    assert kpis(client, co) == {
        "awaiting": 1,
        "critical": 1,
        "doc_flags": 0,
        "approved_me": 0,
        "rejected_me": 0,
        "blocked_tx": 0,
    }
    assert kpis(client, ad) == {
        "total": 5,
        "pending": 3,
        "approved": 1,
        "rejected": 1,
        "high_risk": 1,
        "awaiting_compliance": 1,
    }

    # ---- reviewer escalates A to Compliance: only queue-related numbers move
    assert (
        decide(client, rv, a, "escalate", "Unusual deposit pattern").status_code == 200
    )
    assert (
        kpis(client, rv)["awaiting"] == 1
        and kpis(client, rv)["escalated_me"] == 1
        and kpis(client, rv)["handled"] == 3
    )
    assert kpis(client, co)["awaiting"] == 2
    assert (
        kpis(client, o1)["pending"] == 2 and kpis(client, o1)["total"] == 5
    )  # officer's view is unchanged
    assert (
        kpis(client, ad)["awaiting_compliance"] == 2
        and kpis(client, ad)["pending"] == 3
    )

    # ---- Compliance rejects the sanctions case
    assert (
        decide(client, co, d, "reject", "Confirmed mock sanctions hit").status_code
        == 200
    )
    assert kpis(client, co) == {
        "awaiting": 1,
        "critical": 0,
        "doc_flags": 0,
        "approved_me": 0,
        "rejected_me": 1,
        "blocked_tx": 0,
    }
    assert kpis(client, o1)["rejected"] == 2 and kpis(client, o1)["pending"] == 1
    assert kpis(client, ad)["rejected"] == 2 and kpis(client, ad)["pending"] == 2
    assert kpis(client, rv)["rejected_me"] == 1  # not credited to the reviewer

    # ---- every KPI link opens a list whose size equals the card (cards and lists never disagree)
    cards = {
        "officer": (o1, "o1"),
        "reviewer": (rv, "rv"),
        "compliance": (co, "co"),
        "admin": (ad, "ad"),
    }
    for _, (h, _) in cards.items():
        for k in client.get("/api/v1/dashboard/stats", headers=h).json()["kpis"]:
            if (
                k["key"]
                in (
                    "handled",
                    "critical",
                    "doc_flags",
                    "medium_queue",
                    "high_risk",
                )
                or "?" not in k["link"]
                and k["link"] in ("/review", "/compliance")
            ):
                continue
            path = (
                k["link"]
                .replace("/review", "/applications?status=PENDING_REVIEW")
                .replace("/compliance", "/applications?status=PENDING_COMPLIANCE")
            )
            got = client.get(f"/api/v1{path}", headers=h).json()["total"]
            assert got == k["value"], (k["key"], got, k["value"])


def test_list_filters_decided_escalated_and_multi_status(client, auth):
    o, rv, co = auth("officer"), auth("reviewer"), auth("compliance")
    a, b = (
        make_app(client, o, national_id="1990050500201"),
        make_app(client, o, national_id="1990050500202"),
    )
    submit(client, o, a), submit(client, o, b)
    decide(client, rv, a, "escalate", "Needs compliance eyes")
    decide(client, rv, b, "approve", "ok")
    assert (
        client.get("/api/v1/applications?decided=me", headers=rv).json()["total"] == 1
    )
    assert (
        client.get("/api/v1/applications?escalated=me", headers=rv).json()["total"] == 1
    )
    assert (
        client.get("/api/v1/applications?decided=me", headers=co).json()["total"] == 0
    )
    assert (
        client.get(
            "/api/v1/applications?status=PENDING_REVIEW,PENDING_COMPLIANCE", headers=o
        ).json()["total"]
        == 1
    )
    assert (
        client.get("/api/v1/applications?status=APPROVED,REJECTED", headers=o).json()[
            "total"
        ]
        == 1
    )


def test_compliance_sees_document_flags_card(client, auth):
    o, co = auth("officer"), auth("compliance")
    submit(client, o, make_app(client, o, ocr={"dob": "1991-05-05"}))
    submit(client, o, make_app(client, o, national_id="1990050500302", ocr=""))
    k = kpis(client, co)
    assert k["doc_flags"] == 2 and k["awaiting"] == 2


def test_scope_note_and_maintainer_only_pipeline(client, auth):
    notes = {
        r: client.get("/api/v1/dashboard/stats", headers=auth(r)).json()["scope_note"]
        for r in ("officer", "reviewer", "compliance", "admin")
    }
    assert len(set(notes.values())) == 4 and "Bank-wide" in notes["admin"]
    for role in ("officer", "reviewer", "compliance", "admin"):
        assert (
            client.get("/api/v1/system/pipeline", headers=auth(role)).status_code == 403
        )
    assert (
        client.get("/api/v1/system/pipeline", headers=auth("maintainer")).status_code
        == 200
    )
    assert (
        client.get("/api/v1/dashboard/stats", headers=auth("maintainer")).status_code
        == 403
    )  # no business data
