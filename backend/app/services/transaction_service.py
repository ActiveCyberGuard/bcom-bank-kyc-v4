"""Deposits, withdrawals and transfers on DEMO accounts.

Policy: a withdrawal or transfer of BDT 50 lakh (5,000,000) or more is allowed only if the account holder is NOT on the
sanctions or PEP list. The holder is screened against the CURRENT lists at the moment of the request (a customer who was
clean at onboarding can be listed later). A hit, confirmed or potential, blocks the operation: no money moves, the attempt
is stored for Compliance and audited. Smaller amounts and deposits are not screened.
"""

import secrets
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.application import Account, Applicant
from app.models.transaction import Transaction, TxStatus, TxType
from app.models.user import Role, User
from app.services import application_service, audit_service, screening_service

HIGH_VALUE_TYPES = (TxType.WITHDRAWAL, TxType.TRANSFER)
HIT_STATUSES = (screening_service.FLAGGED, screening_service.POTENTIAL)


class TxError(Exception):
    def __init__(self, message: str, status_code: int = 422):
        super().__init__(message)
        self.message, self.status_code = message, status_code


def _reference(db: Session) -> str:
    while True:
        ref = f"TXN-{datetime.now(UTC).year}-{secrets.token_hex(3).upper()}"
        if not db.scalar(select(Transaction.id).where(Transaction.reference == ref)):
            return ref


def _mask_name(name: str) -> str:
    return " ".join(w[:2] + "***" for w in name.split()) if name else "—"


def account_summary(db: Session, number: str) -> dict:
    acct = db.scalar(select(Account).where(Account.account_number == number))
    if not acct:
        raise TxError("Account not found", 404)
    holder = (
        application_service.get_pii(db.get(Applicant, acct.applicant_id)).get(
            "full_name"
        )
        or ""
    )
    return {
        "account_number": acct.account_number,
        "account_type": acct.account_type,
        "balance": acct.balance,
        "holder": _mask_name(holder),
        "demo": acct.is_demo,
    }


def _fail(
    db: Session,
    actor: User,
    message: str,
    code: int,
    ip: str | None,
    tx_type: str,
    amount: int,
) -> None:
    audit_service.record(
        db,
        action="TRANSACTION_REJECTED",
        result="FAILURE",
        actor=actor,
        ip=ip,
        details={"tx_type": tx_type, "amount": amount, "reason": message},
    )
    raise TxError(message, code)


def execute(
    db: Session,
    actor: User,
    *,
    tx_type: str,
    from_number: str,
    to_number: str | None,
    amount: int,
    note: str | None,
    ip: str | None,
) -> Transaction:
    threshold = get_settings().high_value_threshold
    if tx_type == TxType.TRANSFER and not to_number:
        _fail(
            db,
            actor,
            "A transfer needs a destination account",
            422,
            ip,
            tx_type,
            amount,
        )
    if tx_type != TxType.TRANSFER and to_number:
        _fail(
            db,
            actor,
            "Only transfers have a destination account",
            422,
            ip,
            tx_type,
            amount,
        )
    if to_number and to_number == from_number:
        _fail(
            db,
            actor,
            "Source and destination accounts must differ",
            422,
            ip,
            tx_type,
            amount,
        )

    # Lock the account rows in a fixed order: no double-spend under concurrency, no deadlocks.
    locked = {
        n: db.scalar(
            select(Account).where(Account.account_number == n).with_for_update()
        )
        for n in sorted({from_number, to_number} - {None})
    }
    src, dst = locked[from_number], (locked[to_number] if to_number else None)
    if src is None or (to_number and dst is None):
        _fail(db, actor, "Account not found", 404, ip, tx_type, amount)

    screening: dict = {"checked": False}
    if tx_type in HIGH_VALUE_TYPES and amount >= threshold:
        holder = db.get(Applicant, src.applicant_id)
        result = screening_service.screen_watchlists(
            db, application_service.get_pii(holder)
        )
        screening = {
            "checked": True,
            "threshold": threshold,
            "sanctions": result["sanctions"]["status"],
            "pep": result["pep"]["status"],
        }
        hits = [
            name
            for name in ("sanctions", "pep")
            if result[name]["status"] in HIT_STATUSES
        ]
        if hits:
            confirmed = any(
                result[name]["status"] == screening_service.FLAGGED for name in hits
            )
            reason = (
                f"Blocked: the account holder {'matches' if confirmed else 'is a potential match on'} the "
                f"{' and '.join(n.upper() if n == 'pep' else n for n in hits)} list. Withdrawals and transfers of "
                f"BDT {threshold:,} or more are not allowed. Compliance review required."
            )
            tx = Transaction(
                reference=_reference(db),
                tx_type=tx_type,
                status=TxStatus.BLOCKED,
                amount=amount,
                from_account_id=src.id,
                to_account_id=dst.id if dst else None,
                created_by=actor.id,
                screening=screening,
                block_reason=reason,
                note=note,
            )
            db.add(tx)
            db.commit()
            audit_service.record(
                db,
                action="TRANSACTION_BLOCKED",
                result="DENIED",
                actor=actor,
                ip=ip,
                application_id=holder.ref,
                details={
                    "reference": tx.reference,
                    "tx_type": tx_type,
                    "amount": amount,
                    "sanctions": screening["sanctions"],
                    "pep": screening["pep"],
                },
            )
            raise TxError(f"{reason} Reference {tx.reference}.", 403)

    if tx_type in HIGH_VALUE_TYPES and src.balance < amount:
        _fail(db, actor, "Insufficient balance", 422, ip, tx_type, amount)

    if tx_type == TxType.DEPOSIT:
        src.balance += amount
    else:
        src.balance -= amount
        if dst is not None:
            dst.balance += amount
    tx = Transaction(
        reference=_reference(db),
        tx_type=tx_type,
        status=TxStatus.COMPLETED,
        amount=amount,
        from_account_id=src.id,
        to_account_id=dst.id if dst else None,
        created_by=actor.id,
        screening=screening,
        note=note,
    )
    db.add(tx)
    db.commit()
    audit_service.record(
        db,
        action="TRANSACTION_COMPLETED",
        result="SUCCESS",
        actor=actor,
        ip=ip,
        details={
            "reference": tx.reference,
            "tx_type": tx_type,
            "amount": amount,
            "screened": screening["checked"],
        },
    )
    return tx


def list_transactions(
    db: Session,
    user: User,
    *,
    status: str | None,
    tx_type: str | None,
    page: int,
    size: int,
):
    from sqlalchemy import func

    stmt = select(Transaction)
    if user.role == Role.OFFICER.value:
        stmt = stmt.where(
            Transaction.created_by == user.id
        )  # officers see only what they did
    if status:
        stmt = stmt.where(Transaction.status == status)
    if tx_type:
        stmt = stmt.where(Transaction.tx_type == tx_type)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(
        stmt.order_by(Transaction.created_at.desc())
        .offset((page - 1) * size)
        .limit(size)
    ).all()
    ids = {
        i
        for r in rows
        for i in (
            r.from_account_id,
            r.to_account_id,
        )
        if i
    }
    numbers = (
        {
            a.id: a.account_number
            for a in db.scalars(select(Account).where(Account.id.in_(ids)))
        }
        if ids
        else {}
    )
    users = (
        {
            u.id: u.username
            for u in db.scalars(
                select(User).where(User.id.in_({r.created_by for r in rows}))
            )
        }
        if rows
        else {}
    )
    items = [
        {
            "reference": r.reference,
            "tx_type": r.tx_type,
            "status": r.status,
            "amount": r.amount,
            "from_account": numbers.get(r.from_account_id),
            "to_account": numbers.get(r.to_account_id),
            "by": users.get(r.created_by),
            "screening": r.screening,
            "block_reason": r.block_reason,
            "note": r.note,
            "created_at": r.created_at,
        }
        for r in rows
    ]
    return items, total
