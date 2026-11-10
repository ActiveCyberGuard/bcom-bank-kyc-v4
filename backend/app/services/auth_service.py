from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.base import as_utc, utcnow
from app.models.user import User
from app.security.passwords import (
    burn_verify,
    hash_password,
    needs_rehash,
    verify_password,
)
from app.services import audit_service


class InvalidCredentials(Exception):
    pass


class AccountLocked(Exception):
    pass


def authenticate(db: Session, username: str, password: str, ip: str | None) -> User:
    s = get_settings()
    uname = username.strip().lower()
    user = db.scalar(select(User).where(User.username == uname))

    if user is None:
        burn_verify()
        audit_service.record(
            db,
            action="LOGIN",
            result="FAILURE",
            username=uname[:64],
            ip=ip,
            details={"reason": "invalid_credentials"},
        )
        raise InvalidCredentials

    locked_until = as_utc(user.locked_until)
    if locked_until and locked_until > utcnow():
        audit_service.record(
            db,
            action="LOGIN",
            result="BLOCKED",
            actor=user,
            ip=ip,
            details={"reason": "account_locked"},
        )
        raise AccountLocked

    if not user.is_active or not verify_password(password, user.password_hash):
        user.failed_attempts += 1
        details = {"reason": "invalid_credentials", "attempt": user.failed_attempts}
        if user.failed_attempts >= s.max_failed_logins:
            user.locked_until = utcnow() + timedelta(minutes=s.lockout_minutes)
            user.failed_attempts = 0
            details["locked"] = True
        db.commit()
        audit_service.record(
            db, action="LOGIN", result="FAILURE", actor=user, ip=ip, details=details
        )
        raise InvalidCredentials

    user.failed_attempts = 0
    user.locked_until = None
    user.last_login_at = utcnow()
    if needs_rehash(user.password_hash):
        user.password_hash = hash_password(password)
    db.commit()
    audit_service.record(db, action="LOGIN", result="SUCCESS", actor=user, ip=ip)
    return user
