import hashlib
import json
from datetime import datetime

from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.models.audit import GENESIS_HASH, AuditLog
from app.models.base import as_utc, utcnow
from app.models.user import User

# Any detail key containing one of these fragments is redacted, so PII and
# credentials can never land in the audit trail.
_SENSITIVE = (
    "password",
    "nid",
    "national",
    "phone",
    "email",
    "address",
    "name",
    "dob",
    "birth",
    "token",
    "secret",
    "income",
    "photo",
)


def sanitize(details: dict | None) -> dict:
    def clean(value):
        if isinstance(value, dict):
            return {
                k: (
                    "[REDACTED]"
                    if any(f in str(k).lower() for f in _SENSITIVE)
                    else clean(v)
                )
                for k, v in value.items()
            }
        if isinstance(value, list):
            return [clean(v) for v in value]
        return value

    return clean(details or {})


def _canonical(prev_hash: str, e: AuditLog) -> str:
    ts = as_utc(e.timestamp)
    body = {
        "timestamp": ts.isoformat() if ts else None,
        "user_id": str(e.user_id) if e.user_id else None,
        "username": e.username,
        "user_role": e.user_role,
        "action": e.action,
        "application_id": e.application_id,
        "result": e.result,
        "ip_address": e.ip_address,
        "details": e.details,
    }
    payload = prev_hash + json.dumps(body, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode()).hexdigest()


def record(
    db: Session,
    *,
    action: str,
    result: str,
    actor: User | None = None,
    username: str | None = None,
    application_id: str | None = None,
    details: dict | None = None,
    ip: str | None = None,
    commit: bool = True,
) -> AuditLog:
    last = db.scalar(
        select(AuditLog).order_by(desc(AuditLog.id)).limit(1).with_for_update()
    )
    entry = AuditLog(
        timestamp=utcnow(),
        user_id=actor.id if actor else None,
        username=(actor.username if actor else (username or "anonymous"))[:64],
        user_role=actor.role if actor else "none",
        action=action,
        application_id=application_id,
        result=result,
        ip_address=ip,
        details=sanitize(details),
        prev_hash=last.entry_hash if last else GENESIS_HASH,
    )
    entry.entry_hash = _canonical(entry.prev_hash, entry)
    db.add(entry)
    db.commit() if commit else db.flush()
    return entry


def verify_chain(db: Session) -> dict:
    """Recompute every hash in order. Reports the first broken link, if any."""
    prev = GENESIS_HASH
    checked = 0
    for e in db.scalars(select(AuditLog).order_by(AuditLog.id)):
        if e.prev_hash != prev or e.entry_hash != _canonical(prev, e):
            return {"valid": False, "checked": checked, "first_invalid_id": e.id}
        prev = e.entry_hash
        checked += 1
    return {"valid": True, "checked": checked, "first_invalid_id": None}


def query(
    db: Session,
    *,
    q: str | None = None,
    action: str | None = None,
    result: str | None = None,
    user_id=None,
    application_id: str | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    page: int = 1,
    page_size: int = 25,
):
    from sqlalchemy import func, or_

    stmt = select(AuditLog)
    if q:
        like = f"%{q.lower()}%"
        stmt = stmt.where(
            or_(
                func.lower(AuditLog.username).like(like),
                func.lower(AuditLog.action).like(like),
                func.lower(AuditLog.application_id).like(like),
            )
        )
    if action:
        stmt = stmt.where(AuditLog.action == action)
    if result:
        stmt = stmt.where(AuditLog.result == result)
    if user_id:
        stmt = stmt.where(AuditLog.user_id == user_id)
    if application_id:
        stmt = stmt.where(AuditLog.application_id == application_id)
    if date_from:
        stmt = stmt.where(AuditLog.timestamp >= date_from)
    if date_to:
        stmt = stmt.where(AuditLog.timestamp <= date_to)
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    rows = db.scalars(
        stmt.order_by(desc(AuditLog.id)).offset((page - 1) * page_size).limit(page_size)
    ).all()
    return rows, total or 0
