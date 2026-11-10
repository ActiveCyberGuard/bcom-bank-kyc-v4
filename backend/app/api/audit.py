import csv
import io
import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.user import Role, User
from app.schemas.audit import AuditOut, AuditPage
from app.security.deps import require_roles
from app.security.ratelimit import client_ip
from app.services import audit_service

router = APIRouter(prefix="/api/v1/audit", tags=["Audit Trail"])
audit_reader = require_roles(Role.ADMIN, Role.COMPLIANCE)


def _filters(
    q: str | None = None,
    action: str | None = None,
    result: str | None = None,
    user_id: uuid.UUID | None = None,
    application_id: str | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
) -> dict:
    return dict(
        q=q,
        action=action,
        result=result,
        user_id=user_id,
        application_id=application_id,
        date_from=date_from,
        date_to=date_to,
    )


@router.get("", response_model=AuditPage)
def list_audit(
    filters: dict = Depends(_filters),
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    _: User = Depends(audit_reader),
    db: Session = Depends(get_db),
):
    rows, total = audit_service.query(db, **filters, page=page, page_size=page_size)
    return AuditPage(
        items=[AuditOut.model_validate(r) for r in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/verify")
def verify(
    request: Request, user: User = Depends(audit_reader), db: Session = Depends(get_db)
):
    outcome = audit_service.verify_chain(db)
    audit_service.record(
        db,
        action="AUDIT_VERIFY",
        result="SUCCESS" if outcome["valid"] else "FAILURE",
        actor=user,
        ip=client_ip(request),
        details=outcome,
    )
    return outcome


def _csv_safe(value) -> str:
    text = "" if value is None else str(value)
    return (
        "'" + text if text[:1] in ("=", "+", "-", "@", "\t", "\r") else text
    )  # CSV-injection guard


@router.get("/export")
def export(
    request: Request,
    filters: dict = Depends(_filters),
    user: User = Depends(audit_reader),
    db: Session = Depends(get_db),
):
    rows, total = audit_service.query(db, **filters, page=1, page_size=10000)
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(
        [
            "id",
            "timestamp",
            "username",
            "role",
            "action",
            "application_id",
            "result",
            "ip_address",
            "entry_hash",
        ]
    )
    for r in rows:
        w.writerow(
            [
                _csv_safe(v)
                for v in (
                    r.id,
                    r.timestamp.isoformat(),
                    r.username,
                    r.user_role,
                    r.action,
                    r.application_id,
                    r.result,
                    r.ip_address,
                    r.entry_hash,
                )
            ]
        )
    audit_service.record(
        db,
        action="AUDIT_EXPORT",
        result="SUCCESS",
        actor=user,
        ip=client_ip(request),
        details={"rows": len(rows), "total": total},
    )
    return Response(
        buf.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="audit_report.csv"'},
    )
