import time

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.models.application import Applicant
from app.models.audit import AuditLog
from app.models.base import utcnow
from app.models.screening import RiskRule
from app.models.user import Role, User
from app.schemas.application import RiskRuleUpdate
from app.security.deps import require_roles, staff
from app.services import (
    audit_service,
    dashboard_service,
    pipeline_service,
    risk_service,
)

router = APIRouter(prefix="/api/v1", tags=["Dashboard & Administration"])
_STARTED = time.time()


@router.get("/dashboard/stats")
def dashboard(user: User = Depends(staff), db: Session = Depends(get_db)):
    data = dashboard_service.stats(db, user)
    if user.role in (Role.ADMIN.value, Role.COMPLIANCE.value):
        rows, _ = audit_service.query(db, page=1, page_size=6)
        data["recent_audit"] = [
            {
                "id": r.id,
                "timestamp": r.timestamp,
                "username": r.username,
                "action": r.action,
                "result": r.result,
                "application_id": r.application_id,
            }
            for r in rows
        ]
    return data


@router.get("/risk-rules")
def list_rules(
    _: User = Depends(require_roles(Role.ADMIN, Role.COMPLIANCE)),
    db: Session = Depends(get_db),
):
    rules = risk_service.load_rules(db)
    return [
        {
            "key": k,
            "label": label,
            "points": pts,
            "enabled": en,
            "description": risk_service.DEFAULT_RULES[k][2]
            if k in risk_service.DEFAULT_RULES
            else "",
        }
        for k, (pts, en, label) in rules.items()
    ]


@router.put("/risk-rules/{key}")
def update_rule(
    key: str,
    body: RiskRuleUpdate,
    admin: User = Depends(require_roles(Role.ADMIN)),
    db: Session = Depends(get_db),
):
    if key not in risk_service.DEFAULT_RULES:
        raise HTTPException(404, "Unknown rule")
    rule = db.get(RiskRule, key)
    if not rule:
        label, pts, desc = risk_service.DEFAULT_RULES[key]
        rule = RiskRule(
            key=key, label=label, points=pts, enabled=True, description=desc
        )
        db.add(rule)
    before = {"points": rule.points, "enabled": rule.enabled}
    if body.points is not None:
        rule.points = body.points
    if body.enabled is not None:
        rule.enabled = body.enabled
    db.commit()
    audit_service.record(
        db,
        action="RISK_RULE_UPDATE",
        result="SUCCESS",
        actor=admin,
        details={
            "rule": key,
            "before": before,
            "after": {"points": rule.points, "enabled": rule.enabled},
        },
    )
    return {
        "key": key,
        "label": rule.label,
        "points": rule.points,
        "enabled": rule.enabled,
    }


@router.get("/system/health")
def system_health(
    _: User = Depends(require_roles(Role.ADMIN, Role.MAINTAINER)),
    db: Session = Depends(get_db),
):
    since = utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    recent = db.scalars(
        select(AuditLog)
        .where(
            AuditLog.action.in_(
                ["LOGIN", "ACCESS_DENIED", "PII_REVEAL", "DOCUMENT_UPLOAD"]
            ),
            AuditLog.result.in_(["FAILURE", "DENIED", "BLOCKED"]),
        )
        .order_by(AuditLog.id.desc())
        .limit(8)
    ).all()

    def count(action, result):
        return (
            db.scalar(
                select(func.count())
                .select_from(AuditLog)
                .where(
                    AuditLog.action == action,
                    AuditLog.result == result,
                    AuditLog.timestamp >= since,
                )
            )
            or 0
        )

    return {
        "status": "healthy",
        "uptime_seconds": int(time.time() - _STARTED),
        "database": "ok",
        "counts": {
            "users": db.scalar(select(func.count()).select_from(User)),
            "applications": db.scalar(select(func.count()).select_from(Applicant)),
            "audit_records": db.scalar(select(func.count()).select_from(AuditLog)),
        },
        "audit_chain": audit_service.verify_chain(db),
        "security_today": {
            "failed_logins": count("LOGIN", "FAILURE"),
            "blocked_logins": count("LOGIN", "BLOCKED"),
            "access_denied": count("ACCESS_DENIED", "DENIED"),
        },
        "recent_security_events": [
            {
                "id": r.id,
                "timestamp": r.timestamp,
                "username": r.username,
                "action": r.action,
                "result": r.result,
                "ip_address": r.ip_address,
            }
            for r in recent
        ],
    }


@router.get("/system/pipeline")
def pipeline(
    _: User = Depends(require_roles(Role.MAINTAINER)),
):  # Admin and Compliance are deliberately excluded
    s = get_settings()
    return pipeline_service.pipeline_status(s.github_repository, s.github_token)
