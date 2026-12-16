"""Role-aware dashboard numbers. Every role sees counts that mean something for its own job:

officer     the applications I created
reviewer    my review queue + decisions I made + cases I escalated
compliance  every case that reached Compliance + decisions I made
admin       bank-wide, submitted applications (drafts are private to their officer)
"""

from collections import Counter
from datetime import timedelta

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.models.application import Applicant, AppStatus, StatusHistory
from app.models.base import as_utc, utcnow
from app.models.transaction import Transaction, TxStatus
from app.models.user import Role, User
from app.services.application_service import serialize, visible_to

PENDING = (
    AppStatus.SUBMITTED,
    AppStatus.KYC_SCREENING,
    AppStatus.PENDING_REVIEW,
    AppStatus.PENDING_COMPLIANCE,
)
DOC_FLAGS = {"doc_mismatch", "doc_unverified"}


def _escalated_ids(user: User):
    return select(StatusHistory.applicant_id).where(
        StatusHistory.actor_username == user.username,
        StatusHistory.from_status == AppStatus.PENDING_REVIEW,
        StatusHistory.to_status == AppStatus.PENDING_COMPLIANCE,
    )


def _scope(db: Session, user: User) -> tuple[list[Applicant], str]:
    if user.role == Role.OFFICER.value:
        cond, note = Applicant.created_by == user.id, "Your applications"
    elif user.role == Role.REVIEWER.value:
        cond = or_(
            Applicant.status == AppStatus.PENDING_REVIEW,
            Applicant.decided_by == user.id,
            Applicant.id.in_(_escalated_ids(user)),
        )
        note = "The review queue, your decisions and cases you escalated"
    elif user.role == Role.COMPLIANCE.value:
        cond = Applicant.id.in_(
            select(StatusHistory.applicant_id).where(
                StatusHistory.to_status == AppStatus.PENDING_COMPLIANCE
            )
        )
        note = "Every case that reached Compliance"
    else:
        cond, note = visible_to(user), "Bank-wide, all submitted applications"
    return list(db.scalars(select(Applicant).where(cond))), note


def _k(key: str, label: str, value: int, hint: str, link: str) -> dict:
    return {"key": key, "label": label, "value": value, "hint": hint, "link": link}


def _kpis(db: Session, user: User, rows: list[Applicant]) -> list[dict]:
    n = lambda pred: sum(1 for r in rows if pred(r))  # noqa: E731
    mine = lambda r: r.decided_by == user.id  # noqa: E731
    if user.role == Role.OFFICER.value:
        return [
            _k(
                "total",
                "My applications",
                len(rows),
                "Everything you created",
                "/applications",
            ),
            _k(
                "drafts",
                "Drafts",
                n(lambda r: r.status == AppStatus.DRAFT),
                "Not yet submitted",
                "/applications?status=DRAFT",
            ),
            _k(
                "pending",
                "In progress",
                n(lambda r: r.status in PENDING),
                "Waiting for review or compliance",
                "/applications?status=PENDING_REVIEW,PENDING_COMPLIANCE",
            ),
            _k(
                "approved",
                "Approved",
                n(lambda r: r.status == AppStatus.APPROVED),
                "Accounts opened",
                "/applications?status=APPROVED",
            ),
            _k(
                "rejected",
                "Rejected",
                n(lambda r: r.status == AppStatus.REJECTED),
                "Declined",
                "/applications?status=REJECTED",
            ),
            _k(
                "high_risk",
                "High risk",
                n(lambda r: r.risk_level == "high"),
                "Routed to Compliance",
                "/applications?risk_level=high",
            ),
        ]
    if user.role == Role.REVIEWER.value:
        esc = len(set(db.scalars(_escalated_ids(user))))
        approved = n(lambda r: r.status == AppStatus.APPROVED and mine(r))
        rejected = n(lambda r: r.status == AppStatus.REJECTED and mine(r))
        return [
            _k(
                "awaiting",
                "Awaiting my review",
                n(lambda r: r.status == AppStatus.PENDING_REVIEW),
                "Your queue",
                "/review",
            ),
            _k(
                "approved_me",
                "Approved by me",
                approved,
                "Your approvals",
                "/applications?status=APPROVED&decided=me",
            ),
            _k(
                "rejected_me",
                "Rejected by me",
                rejected,
                "Your rejections",
                "/applications?status=REJECTED&decided=me",
            ),
            _k(
                "escalated_me",
                "Escalated by me",
                esc,
                "Sent to Compliance",
                "/applications?escalated=me",
            ),
            _k(
                "medium_queue",
                "Medium risk in queue",
                n(
                    lambda r: r.status == AppStatus.PENDING_REVIEW
                    and r.risk_level == "medium"
                ),
                "Needs closer look",
                "/applications?status=PENDING_REVIEW&risk_level=medium",
            ),
            _k(
                "handled",
                "Handled by me",
                approved + rejected + esc,
                "Approved, rejected or escalated",
                "/applications?decided=me",
            ),
        ]
    if user.role == Role.COMPLIANCE.value:
        pc = lambda r: r.status == AppStatus.PENDING_COMPLIANCE  # noqa: E731
        return [
            _k("awaiting", "Awaiting compliance", n(pc), "Your queue", "/compliance"),
            _k(
                "critical",
                "Critical pending",
                n(lambda r: pc(r) and r.risk_critical),
                "Sanctions match or ineligible",
                "/compliance",
            ),
            _k(
                "doc_flags",
                "Document checks",
                n(
                    lambda r: pc(r)
                    and any(f["key"] in DOC_FLAGS for f in (r.risk_factors or []))
                ),
                "OCR mismatch or unreadable NID copy",
                "/compliance",
            ),
            _k(
                "approved_me",
                "Approved by me",
                n(lambda r: r.status == AppStatus.APPROVED and mine(r)),
                "Your approvals",
                "/applications?status=APPROVED&decided=me",
            ),
            _k(
                "rejected_me",
                "Rejected by me",
                n(lambda r: r.status == AppStatus.REJECTED and mine(r)),
                "Your rejections",
                "/applications?status=REJECTED&decided=me",
            ),
            _k(
                "blocked_tx",
                "Blocked transactions",
                db.scalar(
                    select(func.count())
                    .select_from(Transaction)
                    .where(Transaction.status == TxStatus.BLOCKED)
                )
                or 0,
                "Sanctions or PEP stops on BDT 50 lakh+",
                "/transactions?status=BLOCKED",
            ),
        ]
    return [
        _k("total", "Submitted applications", len(rows), "Bank-wide", "/applications"),
        _k(
            "pending",
            "Pending",
            n(lambda r: r.status in PENDING),
            "Review and compliance queues",
            "/applications?status=PENDING_REVIEW,PENDING_COMPLIANCE",
        ),
        _k(
            "approved",
            "Approved",
            n(lambda r: r.status == AppStatus.APPROVED),
            "Accounts opened",
            "/applications?status=APPROVED",
        ),
        _k(
            "rejected",
            "Rejected",
            n(lambda r: r.status == AppStatus.REJECTED),
            "Declined",
            "/applications?status=REJECTED",
        ),
        _k(
            "high_risk",
            "High risk",
            n(lambda r: r.risk_level == "high"),
            "All high-risk cases",
            "/applications?risk_level=high",
        ),
        _k(
            "awaiting_compliance",
            "Awaiting compliance",
            n(lambda r: r.status == AppStatus.PENDING_COMPLIANCE),
            "Open compliance cases",
            "/applications?status=PENDING_COMPLIANCE",
        ),
    ]


def stats(db: Session, user: User) -> dict:
    # Aggregated in Python: fine at demo scale; move to SQL GROUP BY for large volumes.
    rows, scope_note = _scope(db, user)
    by_status = Counter(r.status for r in rows)
    now = utcnow()

    weeks = []
    for i in range(7, -1, -1):
        start = (now - timedelta(days=now.weekday())).replace(
            hour=0, minute=0, second=0, microsecond=0
        ) - timedelta(weeks=i)
        end = start + timedelta(weeks=1)
        weeks.append(
            {
                "label": start.strftime("%d %b"),
                "count": sum(1 for r in rows if start <= as_utc(r.created_at) < end),
            }
        )
    months = []
    for i in range(5, -1, -1):
        y, m = now.year, now.month - i
        while m <= 0:
            y, m = y - 1, m + 12
        months.append(
            {
                "label": f"{y}-{m:02d}",
                "count": sum(
                    1
                    for r in rows
                    if (as_utc(r.created_at).year, as_utc(r.created_at).month) == (y, m)
                ),
            }
        )

    decided = [r for r in rows if r.decided_at and r.submitted_at]
    avg_hours = (
        (
            sum(
                (as_utc(r.decided_at) - as_utc(r.submitted_at)).total_seconds()
                for r in decided
            )
            / len(decided)
            / 3600
        )
        if decided
        else None
    )
    screened = [r for r in rows if r.risk_level]
    recent = sorted(rows, key=lambda r: as_utc(r.created_at), reverse=True)[:6]
    return {
        "scope_note": scope_note,
        "kpis": _kpis(db, user, rows),
        "total": len(rows),
        "pending": sum(by_status[s] for s in PENDING),
        "approved": by_status[AppStatus.APPROVED],
        "rejected": by_status[AppStatus.REJECTED],
        "drafts": by_status[AppStatus.DRAFT],
        "high_risk": sum(1 for r in screened if r.risk_level == "high"),
        "awaiting_compliance": by_status[AppStatus.PENDING_COMPLIANCE],
        "by_status": dict(by_status),
        "risk_distribution": {
            lvl: sum(1 for r in screened if r.risk_level == lvl)
            for lvl in ("low", "medium", "high")
        },
        "weekly": weeks,
        "monthly": months,
        "processing": {
            "decided": len(decided),
            "avg_hours_to_decision": round(avg_hours, 2)
            if avg_hours is not None
            else None,
            "approval_rate": round(
                by_status[AppStatus.APPROVED] / len(decided) * 100, 1
            )
            if decided
            else None,
        },
        "recent_applications": [serialize(db, r, detail=False) for r in recent],
    }
