import uuid

import jwt
from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.token import RevokedToken
from app.models.user import Role, User
from app.security.ratelimit import client_ip
from app.security.tokens import decode_access_token
from app.services import audit_service

bearer = HTTPBearer(auto_error=False)
_UNAUTH = HTTPException(
    401, "Not authenticated", headers={"WWW-Authenticate": "Bearer"}
)


def get_token_claims(
    creds: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
) -> dict:
    if creds is None:
        raise _UNAUTH
    try:
        claims = decode_access_token(creds.credentials)
    except jwt.PyJWTError:
        raise _UNAUTH from None
    if db.get(RevokedToken, claims["jti"]):
        raise _UNAUTH
    return claims


def get_current_user(
    claims: dict = Depends(get_token_claims), db: Session = Depends(get_db)
) -> User:
    try:
        user = db.get(User, uuid.UUID(claims["sub"]))
    except ValueError:
        raise _UNAUTH from None
    if user is None or not user.is_active:
        raise _UNAUTH
    return user


def require_roles(*roles: Role):
    """Dependency factory: only the listed roles may call the endpoint."""
    allowed = {r.value for r in roles}

    def checker(
        request: Request,
        user: User = Depends(get_current_user),
        db: Session = Depends(get_db),
    ) -> User:
        if user.role not in allowed:
            audit_service.record(
                db,
                action="ACCESS_DENIED",
                result="DENIED",
                actor=user,
                ip=client_ip(request),
                details={"path": request.url.path, "method": request.method},
            )
            raise HTTPException(
                403, "You do not have permission to perform this action"
            )
        return user

    return checker


# Everyone who works with customer applications. System maintainers are deliberately NOT included.
staff = require_roles(Role.OFFICER, Role.REVIEWER, Role.COMPLIANCE, Role.ADMIN)
