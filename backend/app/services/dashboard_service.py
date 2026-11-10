from collections import Counter
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.application import Applicant, AppStatus
from app.models.base import as_utc, utcnow
from app.models.user import User
from app.services.application_service import serialize, visible_to


def stats(db: Session, user: User) -> dict:
    # Aggregated in Python: fine at demo scale; move to SQL GROUP BY for large volumes.
    rows = db.scalars(select(Applicant).where(visible_to(user))).all()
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
        "total": len(rows),
        "pending": by_status[AppStatus.PENDING_REVIEW]
        + by_status[AppStatus.PENDING_COMPLIANCE],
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
