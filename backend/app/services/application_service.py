import secrets
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.application import (
    Account,
    Applicant,
    ApplicationDocument,
    AppStatus,
    StatusHistory,
)
from app.models.base import utcnow
from app.models.user import Role, User
from app.security.crypto import blind_index, decrypt_json, encrypt_json
from app.services import (
    audit_service,
    document_service,
    risk_service,
    screening_service,
)
from app.utils import masking

PII_FIELDS = [
    "full_name",
    "date_of_birth",
    "national_id",
    "email",
    "phone",
    "present_address",
    "permanent_address",
    "nominee_name",
    "nominee_contact",
]
PLAIN_FIELDS = [
    "gender",
    "nationality",
    "district",
    "postal_code",
    "account_type",
    "occupation",
    "source_of_funds",
    "monthly_income",
    "employer",
    "nominee_relationship",
]
MASKERS = {
    "national_id": masking.mask_nid,
    "phone": masking.mask_phone,
    "email": masking.mask_email,
    "present_address": masking.mask_address,
    "permanent_address": masking.mask_address,
    "date_of_birth": masking.mask_dob,
    "nominee_contact": masking.mask_generic,
}


class WorkflowError(Exception):
    def __init__(self, message: str, status_code: int = 409):
        super().__init__(message)
        self.message, self.status_code = message, status_code


def get_pii(app: Applicant) -> dict:
    return decrypt_json(app.pii_enc, aad=str(app.id).encode())


def _store_pii(app: Applicant, pii: dict) -> None:
    app.pii_enc = encrypt_json(pii, aad=str(app.id).encode())
    app.nid_index = (
        blind_index(pii["national_id"], "nid") if pii.get("national_id") else None
    )


def apply_data(app: Applicant, data: dict) -> None:
    pii = get_pii(app)
    for k in PII_FIELDS:
        if k in data:
            v = data[k]
            pii[k] = v.isoformat() if hasattr(v, "isoformat") else v
    _store_pii(app, pii)
    for k in PLAIN_FIELDS:
        if k in data:
            setattr(app, k, data[k])


def create_draft(db: Session, actor: User, data: dict) -> Applicant:
    app = Applicant(
        ref=f"APP-{datetime.now(UTC).year}-{secrets.token_hex(3).upper()}",
        created_by=actor.id,
        status=AppStatus.DRAFT,
        pii_enc="",
    )
    db.add(app)
    db.flush()
    _store_pii(app, {})
    apply_data(app, data)
    _history(db, app, None, AppStatus.DRAFT, actor)
    return app


def _history(
    db: Session,
    app: Applicant,
    old: str | None,
    new: str,
    actor: User,
    reason: str | None = None,
):
    db.add(
        StatusHistory(
            applicant_id=app.id,
            from_status=old,
            to_status=new,
            actor_username=actor.username,
            actor_role=actor.role,
            reason=reason,
        )
    )


def _move(
    db: Session, app: Applicant, new: str, actor: User, reason: str | None = None
):
    _history(db, app, app.status, new, actor, reason)
    app.status = new


def submit(db: Session, actor: User, app: Applicant) -> Applicant:
    if app.created_by != actor.id:
        raise WorkflowError(
            "Only the officer who created this application can submit it", 403
        )
    if app.status != AppStatus.DRAFT:
        raise WorkflowError("Only drafts can be submitted")
    pii = get_pii(app)
    if not pii.get("full_name") or not pii.get("national_id"):
        raise WorkflowError(
            "Full name and national ID are required before submission", 422
        )
    _move(db, app, AppStatus.SUBMITTED, actor)
    app.submitted_at = utcnow()
    _move(db, app, AppStatus.KYC_SCREENING, actor)

    docs = {
        d.doc_type
        for d in db.scalars(
            select(ApplicationDocument).where(
                ApplicationDocument.applicant_id == app.id
            )
        )
    }
    full = {**pii, **{k: getattr(app, k) for k in PLAIN_FIELDS}}
    ocr = document_service.nid_check(db, app, pii)
    screening = screening_service.run_screening(db, app, full, docs, ocr)
    risk = risk_service.assess(db, screening)
    app.screening = screening
    app.risk_score, app.risk_level = risk["score"], risk["level"]
    app.risk_critical, app.risk_factors = risk["critical"], risk["factors"]
    app.recommended_path = risk["recommended_path"]
    target = (
        AppStatus.PENDING_COMPLIANCE
        if risk["route"] == "compliance"
        else AppStatus.PENDING_REVIEW
    )
    _move(
        db,
        app,
        target,
        actor,
        f"Risk {risk['level'].upper()} ({risk['score']}) - {risk['recommended_path']}",
    )
    db.commit()
    audit_service.record(
        db,
        action="APPLICATION_SUBMIT",
        result="SUCCESS",
        actor=actor,
        application_id=app.ref,
        details={
            "status": app.status,
            "risk_level": app.risk_level,
            "risk_score": app.risk_score,
        },
    )
    return app


def _new_account_number(db: Session) -> str:
    while True:
        number = "99" + "".join(
            str(secrets.randbelow(10)) for _ in range(10)
        )  # 99 = demo prefix
        if not db.scalar(select(Account.id).where(Account.account_number == number)):
            return number


def decide(
    db: Session, actor: User, app: Applicant, action: str, reason: str | None
) -> Applicant:
    reason = (reason or "").strip()
    if app.created_by == actor.id:
        raise WorkflowError(
            "Maker-checker violation: you cannot decide your own application", 403
        )
    if app.status == AppStatus.PENDING_REVIEW:
        if actor.role != Role.REVIEWER.value:
            raise WorkflowError(
                "Only a Reviewer can decide applications pending review", 403
            )
    elif app.status == AppStatus.PENDING_COMPLIANCE:
        if actor.role != Role.COMPLIANCE.value:
            raise WorkflowError(
                "Only a Compliance Officer can decide high-risk applications", 403
            )
    else:
        raise WorkflowError(f"Application is {app.status}; no decision is possible")

    if action == "escalate":
        if app.status != AppStatus.PENDING_REVIEW:
            raise WorkflowError("Only applications pending review can be escalated")
        if len(reason) < 5:
            raise WorkflowError("A reason is required to escalate", 422)
        _move(db, app, AppStatus.PENDING_COMPLIANCE, actor, reason)
    elif action == "reject":
        if len(reason) < 5:
            raise WorkflowError("A reason is required to reject an application", 422)
        _move(db, app, AppStatus.REJECTED, actor, reason)
        app.decided_by, app.decision_reason, app.decided_at = actor.id, reason, utcnow()
    elif action == "approve":
        if app.risk_factors and any(f["key"] == "underage" for f in app.risk_factors):
            raise WorkflowError(
                "Applicant is below the minimum age and cannot be approved", 422
            )
        if app.risk_critical and len(reason) < 10:
            raise WorkflowError(
                "Critical-risk approvals need a justification (10+ characters)", 422
            )
        _move(db, app, AppStatus.APPROVED, actor, reason or "Approved")
        app.decided_by, app.decision_reason, app.decided_at = (
            actor.id,
            reason or None,
            utcnow(),
        )
        db.add(
            Account(
                applicant_id=app.id,
                account_number=_new_account_number(db),
                account_type=app.account_type or "savings",
            )
        )
    else:
        raise WorkflowError("Unknown action", 422)
    db.commit()
    audit_service.record(
        db,
        action=f"APPLICATION_{action.upper()}",
        result="SUCCESS",
        actor=actor,
        application_id=app.ref,
        details={"status": app.status},
    )
    return app


def visible_to(user: User):
    """SQL filter: which applications a given role may see."""
    from sqlalchemy import and_, false, or_

    if user.role == Role.MAINTAINER.value:
        return false()  # maintainers never see customer applications
    if user.role == Role.OFFICER.value:
        return Applicant.created_by == user.id
    if user.role == Role.REVIEWER.value:
        return and_(Applicant.status != AppStatus.DRAFT)
    if user.role == Role.COMPLIANCE.value:
        return Applicant.status != AppStatus.DRAFT
    return or_(Applicant.status != AppStatus.DRAFT, Applicant.created_by == user.id)


def serialize(
    db: Session, app: Applicant, reveal: bool = False, detail: bool = True
) -> dict:
    pii = get_pii(app)
    shown = (
        dict(pii)
        if reveal
        else {k: (MASKERS[k](v) if k in MASKERS else v) for k, v in pii.items()}
    )
    out = {
        "id": str(app.id),
        "ref": app.ref,
        "status": app.status,
        "full_name": pii.get("full_name"),
        "national_id": shown.get("national_id"),
        "account_type": app.account_type,
        "risk_level": app.risk_level,
        "risk_score": app.risk_score,
        "risk_critical": app.risk_critical,
        "created_at": app.created_at,
        "submitted_at": app.submitted_at,
        "revealed": reveal,
    }
    if not detail:
        return out
    from sqlalchemy import select as sel

    out |= {
        k: shown.get(k) for k in PII_FIELDS if k not in ("full_name", "national_id")
    }
    out |= {k: getattr(app, k) for k in PLAIN_FIELDS if k != "account_type"}
    out |= {
        "screening": app.screening,
        "risk_factors": app.risk_factors,
        "recommended_path": app.recommended_path,
        "decision_reason": app.decision_reason,
        "decided_at": app.decided_at,
        "documents": [
            {
                "id": str(d.id),
                "doc_type": d.doc_type,
                "name": d.original_name,
                "content_type": d.content_type,
                "size": d.size,
            }
            for d in db.scalars(
                sel(ApplicationDocument).where(
                    ApplicationDocument.applicant_id == app.id
                )
            )
        ],
        "history": [
            {
                "from": h.from_status,
                "to": h.to_status,
                "by": h.actor_username,
                "role": h.actor_role,
                "reason": h.reason,
                "at": h.created_at,
            }
            for h in db.scalars(
                sel(StatusHistory)
                .where(StatusHistory.applicant_id == app.id)
                .order_by(StatusHistory.id)
            )
        ],
    }
    acct = db.scalar(sel(Account).where(Account.applicant_id == app.id))
    out["account"] = (
        {
            "account_number": acct.account_number,
            "account_type": acct.account_type,
            "opened_at": acct.opened_at,
            "demo": acct.is_demo,
        }
        if acct
        else None
    )
    return out
