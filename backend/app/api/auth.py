from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.base import utcnow
from app.models.token import RevokedToken
from app.models.user import User
from app.schemas.auth import ChangePasswordRequest, LoginRequest, TokenResponse, UserOut
from app.security.deps import get_current_user, get_token_claims
from app.security.passwords import hash_password, verify_password
from app.security.ratelimit import client_ip, login_rate_limit
from app.security.tokens import create_access_token
from app.services import audit_service
from app.services.auth_service import AccountLocked, InvalidCredentials, authenticate

router = APIRouter(prefix="/api/v1/auth", tags=["Authentication"])


@router.post(
    "/login", response_model=TokenResponse, dependencies=[Depends(login_rate_limit)]
)
def login(body: LoginRequest, request: Request, db: Session = Depends(get_db)):
    try:
        user = authenticate(db, body.username, body.password, client_ip(request))
    except AccountLocked:
        raise HTTPException(
            423, "Account temporarily locked. Try again later."
        ) from None
    except InvalidCredentials:
        raise HTTPException(401, "Invalid username or password") from None
    token, expires_in = create_access_token(str(user.id), user.role)
    return TokenResponse(
        access_token=token, expires_in=expires_in, user=UserOut.model_validate(user)
    )


@router.post("/logout", status_code=204)
def logout(
    request: Request,
    claims: dict = Depends(get_token_claims),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    db.merge(
        RevokedToken(
            jti=claims["jti"],
            expires_at=datetime.fromtimestamp(claims["exp"], UTC),
            revoked_at=utcnow(),
        )
    )
    db.commit()
    audit_service.record(
        db, action="LOGOUT", result="SUCCESS", actor=user, ip=client_ip(request)
    )


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    return user


@router.post("/change-password", status_code=204)
def change_password(
    body: ChangePasswordRequest,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not verify_password(body.current_password, user.password_hash):
        audit_service.record(
            db,
            action="PASSWORD_CHANGE",
            result="FAILURE",
            actor=user,
            ip=client_ip(request),
        )
        raise HTTPException(400, "Current password is incorrect")
    user.password_hash = hash_password(body.new_password)
    db.commit()
    audit_service.record(
        db,
        action="PASSWORD_CHANGE",
        result="SUCCESS",
        actor=user,
        ip=client_ip(request),
    )
