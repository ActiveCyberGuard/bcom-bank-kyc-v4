from fastapi import APIRouter, Depends, HTTPException, Path, Query, Request
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.models.user import Role, User
from app.schemas.transaction import TransactionIn
from app.security.deps import require_roles
from app.security.ratelimit import client_ip
from app.services import transaction_service as svc

router = APIRouter(prefix="/api/v1/transactions", tags=["Transactions"])
teller = require_roles(Role.OFFICER)  # only officers operate accounts
viewer = require_roles(
    Role.OFFICER, Role.COMPLIANCE, Role.ADMIN
)  # compliance/admin can review, never operate


def _wrap(fn, *a, **kw):
    try:
        return fn(*a, **kw)
    except svc.TxError as e:
        raise HTTPException(e.status_code, e.message) from None


@router.get("/config")
def config(_: User = Depends(viewer)):
    return {
        "currency": "BDT",
        "high_value_threshold": get_settings().high_value_threshold,
    }


@router.get("/account/{number}")
def lookup(
    number: str = Path(pattern=r"^\d{12}$"),
    _: User = Depends(teller),
    db: Session = Depends(get_db),
):
    return _wrap(svc.account_summary, db, number)


@router.post("", status_code=201)
def create(
    body: TransactionIn,
    request: Request,
    user: User = Depends(teller),
    db: Session = Depends(get_db),
):
    tx = _wrap(
        svc.execute,
        db,
        user,
        tx_type=body.tx_type,
        from_number=body.from_account,
        to_number=body.to_account,
        amount=body.amount,
        note=body.note,
        ip=client_ip(request),
    )
    return {
        "reference": tx.reference,
        "status": tx.status,
        "tx_type": tx.tx_type,
        "amount": tx.amount,
        "screened": bool(tx.screening and tx.screening.get("checked")),
        "created_at": tx.created_at,
    }


@router.get("")
def list_all(
    status: str | None = None,
    tx_type: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(15, ge=1, le=100),
    user: User = Depends(viewer),
    db: Session = Depends(get_db),
):
    items, total = svc.list_transactions(
        db, user, status=status, tx_type=tx_type, page=page, size=page_size
    )
    return {"items": items, "total": total, "page": page, "page_size": page_size}
