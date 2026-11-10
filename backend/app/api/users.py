import uuid

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.user import Role, User
from app.schemas.auth import UserOut
from app.schemas.user import UserCreate, UserUpdate
from app.security.deps import require_roles
from app.security.passwords import hash_password
from app.security.ratelimit import client_ip
from app.services import audit_service

router = APIRouter(prefix="/api/v1/users", tags=["User Administration"])
admin_only = require_roles(Role.ADMIN)


def _get(db: Session, user_id: uuid.UUID) -> User:
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(404, "User not found")
    return user


@router.get("", response_model=list[UserOut])
def list_users(_: User = Depends(admin_only), db: Session = Depends(get_db)):
    return db.scalars(select(User).order_by(User.created_at)).all()


@router.post("", response_model=UserOut, status_code=201)
def create_user(
    body: UserCreate,
    request: Request,
    admin: User = Depends(admin_only),
    db: Session = Depends(get_db),
):
    exists = db.scalar(
        select(User).where(
            (User.username == body.username) | (User.email == body.email)
        )
    )
    if exists:
        raise HTTPException(409, "Username or email already in use")
    user = User(
        username=body.username,
        email=body.email,
        full_name=body.full_name,
        role=body.role.value,
        password_hash=hash_password(body.password),
    )
    db.add(user)
    db.commit()
    audit_service.record(
        db,
        action="USER_CREATE",
        result="SUCCESS",
        actor=admin,
        ip=client_ip(request),
        details={"target_user": str(user.id), "role": user.role},
    )
    return user


@router.patch("/{user_id}", response_model=UserOut)
def update_user(
    user_id: uuid.UUID,
    body: UserUpdate,
    request: Request,
    admin: User = Depends(admin_only),
    db: Session = Depends(get_db),
):
    user = _get(db, user_id)
    if user.id == admin.id and (
        body.role not in (None, Role.ADMIN) or body.is_active is False
    ):
        raise HTTPException(
            400, "Administrators cannot demote or deactivate themselves"
        )
    changes = {}
    if body.full_name is not None:
        user.full_name = body.full_name
    if body.role is not None and body.role.value != user.role:
        changes["role"] = {"from": user.role, "to": body.role.value}
        user.role = body.role.value
    if body.is_active is not None and body.is_active != user.is_active:
        changes["is_active"] = body.is_active
        user.is_active = body.is_active
    db.commit()
    audit_service.record(
        db,
        action="USER_UPDATE",
        result="SUCCESS",
        actor=admin,
        ip=client_ip(request),
        details={"target_user": str(user.id), "changes": changes},
    )
    return user


@router.post("/{user_id}/unlock", response_model=UserOut)
def unlock_user(
    user_id: uuid.UUID,
    request: Request,
    admin: User = Depends(admin_only),
    db: Session = Depends(get_db),
):
    user = _get(db, user_id)
    user.locked_until = None
    user.failed_attempts = 0
    db.commit()
    audit_service.record(
        db,
        action="USER_UNLOCK",
        result="SUCCESS",
        actor=admin,
        ip=client_ip(request),
        details={"target_user": str(user.id)},
    )
    return user
