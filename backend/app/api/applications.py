import uuid

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    Request,
    UploadFile,
)
from fastapi.responses import Response
from sqlalchemy import func, or_, select
from app.models.application import StatusHistory
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.models.application import Account, Applicant, ApplicationDocument, AppStatus
from app.models.user import Role, User
from app.schemas.application import ApplicantInput, DecisionRequest
from app.security.crypto import DecryptionError
from app.security.deps import get_current_user, require_roles
from app.security.ratelimit import client_ip
from app.services import application_service as svc
from app.services import audit_service, document_service, ocr_service
from app.services.document_service import UploadError

router = APIRouter(prefix="/api/v1/applications", tags=["Applications"])
maker = require_roles(Role.OFFICER)


def _load(db: Session, user: User, ref: str) -> Applicant:
    app = db.scalar(select(Applicant).where(Applicant.ref == ref, svc.visible_to(user)))
    if not app:
        raise HTTPException(404, "Application not found")
    return app


def _wf(fn, *a):
    try:
        return fn(*a)
    except svc.WorkflowError as e:
        raise HTTPException(e.status_code, e.message) from None


@router.post("", status_code=201)
def create(
    body: ApplicantInput,
    request: Request,
    user: User = Depends(maker),
    db: Session = Depends(get_db),
):
    app = svc.create_draft(db, user, body.model_dump(exclude_unset=True))
    db.commit()
    audit_service.record(
        db,
        action="APPLICATION_CREATE",
        result="SUCCESS",
        actor=user,
        application_id=app.ref,
        ip=client_ip(request),
    )
    return svc.serialize(db, app, reveal=True)


@router.get("")
def list_applications(
    status: str | None = None,
    risk_level: str | None = None,
    q: str | None = None,
    decided: str | None = None,
    escalated: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = select(Applicant).where(svc.visible_to(user))
    if status:
        stmt = stmt.where(Applicant.status.in_([x for x in status.split(",") if x]))
    if decided == "me":
        stmt = stmt.where(Applicant.decided_by == user.id)
    if escalated == "me":
        stmt = stmt.where(
            Applicant.id.in_(
                select(StatusHistory.applicant_id).where(
                    StatusHistory.actor_username == user.username,
                    StatusHistory.from_status == AppStatus.PENDING_REVIEW,
                    StatusHistory.to_status == AppStatus.PENDING_COMPLIANCE,
                )
            )
        )
    if risk_level:
        stmt = stmt.where(Applicant.risk_level == risk_level)
    if q:
        stmt = stmt.where(
            or_(
                func.lower(Applicant.ref).like(f"%{q.lower()}%"),
                func.lower(Applicant.district).like(f"%{q.lower()}%"),
            )
        )
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    rows = db.scalars(
        stmt.order_by(Applicant.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    items = [svc.serialize(db, r, detail=False) for r in rows]
    return {"items": items, "total": total or 0, "page": page, "page_size": page_size}


@router.get("/{ref}")
def get_application(
    ref: str,
    request: Request,
    reveal: bool = False,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    app = _load(db, user, ref)
    allowed = (
        user.role in (Role.REVIEWER.value, Role.COMPLIANCE.value)
        or app.created_by == user.id
    )
    if reveal and not allowed:
        audit_service.record(
            db,
            action="PII_REVEAL",
            result="DENIED",
            actor=user,
            application_id=ref,
            ip=client_ip(request),
        )
        raise HTTPException(403, "You are not permitted to view unmasked personal data")
    if reveal:
        audit_service.record(
            db,
            action="PII_REVEAL",
            result="SUCCESS",
            actor=user,
            application_id=ref,
            ip=client_ip(request),
        )
    try:
        return svc.serialize(db, app, reveal=reveal)
    except DecryptionError:
        raise HTTPException(500, "Stored data failed integrity verification") from None


@router.put("/{ref}")
def update_draft(
    ref: str,
    body: ApplicantInput,
    request: Request,
    user: User = Depends(maker),
    db: Session = Depends(get_db),
):
    app = _load(db, user, ref)
    if app.status != AppStatus.DRAFT:
        raise HTTPException(409, "Only drafts can be edited")
    svc.apply_data(app, body.model_dump(exclude_unset=True))
    db.commit()
    audit_service.record(
        db,
        action="APPLICATION_UPDATE",
        result="SUCCESS",
        actor=user,
        application_id=app.ref,
        ip=client_ip(request),
    )
    return svc.serialize(db, app, reveal=True)


@router.post("/{ref}/documents", status_code=201)
def upload(
    ref: str,
    request: Request,
    doc_type: str = Form(...),
    file: UploadFile = File(...),
    user: User = Depends(maker),
    db: Session = Depends(get_db),
):
    app = _load(db, user, ref)
    if app.status != AppStatus.DRAFT:
        raise HTTPException(
            409, "Documents can only be changed while the application is a draft"
        )
    data = file.file.read(
        get_settings().max_upload_bytes + 1
    )  # never read more than limit + 1 byte
    try:
        doc = document_service.save_document(db, app, doc_type, file.filename, data)
    except UploadError as e:
        audit_service.record(
            db,
            action="DOCUMENT_UPLOAD",
            result="FAILURE",
            actor=user,
            application_id=ref,
            details={"doc_type": doc_type, "reason": str(e)},
        )
        raise HTTPException(422, str(e)) from None
    db.commit()
    audit_service.record(
        db,
        action="DOCUMENT_UPLOAD",
        result="SUCCESS",
        actor=user,
        application_id=ref,
        ip=client_ip(request),
        details={"doc_type": doc_type, "size": doc.size},
    )
    out = {
        "id": str(doc.id),
        "doc_type": doc.doc_type,
        "name": doc.original_name,
        "size": doc.size,
        "content_type": doc.content_type,
    }
    if (
        doc.doc_type == "nid_copy"
    ):  # instant feedback for the officer: flags only, never the values
        check = document_service.nid_check(db, app, svc.get_pii(app))
        out["ocr"] = {**check, **ocr_service.verdict(check)}
    return out


@router.get("/{ref}/documents/{doc_id}")
def download(
    ref: str,
    doc_id: uuid.UUID,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    app = _load(db, user, ref)
    if (
        user.role not in (Role.REVIEWER.value, Role.COMPLIANCE.value)
        and app.created_by != user.id
    ):
        raise HTTPException(403, "You are not permitted to view documents")
    doc = db.get(ApplicationDocument, doc_id)
    if not doc or doc.applicant_id != app.id:
        raise HTTPException(404, "Document not found")
    audit_service.record(
        db,
        action="DOCUMENT_VIEW",
        result="SUCCESS",
        actor=user,
        application_id=ref,
        ip=client_ip(request),
        details={"doc_type": doc.doc_type},
    )
    try:
        body = document_service.read_document(app, doc)
    except (DecryptionError, FileNotFoundError):
        raise HTTPException(500, "Document failed integrity verification") from None
    return Response(
        body, media_type=doc.content_type, headers={"Content-Disposition": "inline"}
    )


@router.get("/{ref}/document-check")
def document_check(
    ref: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    """OCR cross-check of the NID copy against the entered NID/DOB (flags only, no personal values)."""
    app = _load(db, user, ref)
    if (
        user.role not in (Role.REVIEWER.value, Role.COMPLIANCE.value)
        and app.created_by != user.id
    ):
        raise HTTPException(403, "You are not permitted to view document checks")
    c = document_service.nid_check(db, app, svc.get_pii(app))
    db.commit()
    return {**c, **ocr_service.verdict(c)}


@router.post("/{ref}/submit")
def submit(ref: str, user: User = Depends(maker), db: Session = Depends(get_db)):
    app = _load(db, user, ref)
    _wf(svc.submit, db, user, app)
    return svc.serialize(db, app, reveal=True)


@router.post("/{ref}/decision")
def decision(
    ref: str,
    body: DecisionRequest,
    user: User = Depends(require_roles(Role.REVIEWER, Role.COMPLIANCE)),
    db: Session = Depends(get_db),
):
    app = _load(db, user, ref)
    _wf(svc.decide, db, user, app, body.action, body.reason)
    return svc.serialize(db, app)


@router.get("/{ref}/account")
def account(
    ref: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    app = _load(db, user, ref)
    acct = db.scalar(select(Account).where(Account.applicant_id == app.id))
    if not acct:
        raise HTTPException(404, "No account has been opened for this application")
    return {
        "account_number": acct.account_number,
        "account_type": acct.account_type,
        "opened_at": acct.opened_at,
        "application_ref": app.ref,
        "holder": svc.get_pii(app).get("full_name"),
        "demo": True,
        "notice": "DEMO / NON-PRODUCTION account. Not a real bank account.",
    }
