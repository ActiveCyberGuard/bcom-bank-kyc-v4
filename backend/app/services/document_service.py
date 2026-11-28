import hashlib
import re
import uuid
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.application import Applicant, ApplicationDocument
from app.security.crypto import decrypt_bytes, decrypt_json, encrypt_bytes, encrypt_json
from app.services import ocr_service

MAGIC = {
    b"%PDF-": "application/pdf",
    b"\x89PNG\r\n\x1a\n": "image/png",
    b"\xff\xd8\xff": "image/jpeg",
}
ALLOWED = {
    "nid_copy": {"application/pdf", "image/png", "image/jpeg"},
    "photo": {"image/png", "image/jpeg"},
    "address_proof": {"application/pdf", "image/png", "image/jpeg"},
}


class UploadError(Exception):
    pass


def sniff(data: bytes) -> str | None:
    return next((mime for sig, mime in MAGIC.items() if data.startswith(sig)), None)


def _root() -> Path:
    p = Path(get_settings().upload_dir).resolve()
    p.mkdir(parents=True, exist_ok=True)
    return p


def safe_display_name(name: str | None) -> str:
    base = (name or "file").replace("\\", "/").split("/")[-1]
    return re.sub(r"[^A-Za-z0-9._ -]", "_", base)[:100] or "file"


def save_document(
    db: Session, app: Applicant, doc_type: str, filename: str | None, data: bytes
) -> ApplicationDocument:
    if doc_type not in ALLOWED:
        raise UploadError("Unknown document type")
    if not data:
        raise UploadError("File is empty")
    if len(data) > get_settings().max_upload_bytes:
        raise UploadError("File exceeds the 5 MB limit")
    mime = sniff(data)  # trust content, never the client-supplied type or extension
    if mime not in ALLOWED[doc_type]:
        raise UploadError(
            "File content must be "
            + ", ".join(sorted(m.split("/")[1].upper() for m in ALLOWED[doc_type]))
        )
    old = db.scalar(
        select(ApplicationDocument).where(
            ApplicationDocument.applicant_id == app.id,
            ApplicationDocument.doc_type == doc_type,
        )
    )
    if old:
        (_root() / old.stored_name).unlink(missing_ok=True)
        db.delete(old)
        db.flush()
    stored = uuid.uuid4().hex
    (_root() / stored).write_bytes(encrypt_bytes(data, aad=str(app.id).encode()))
    doc = ApplicationDocument(
        applicant_id=app.id,
        doc_type=doc_type,
        original_name=safe_display_name(filename),
        stored_name=stored,
        content_type=mime,
        size=len(data),
        sha256=hashlib.sha256(data).hexdigest(),
    )
    db.add(doc)
    db.flush()
    if doc_type == "nid_copy":
        _store_ocr(app, doc, data)
    return doc


def _store_ocr(app: Applicant, doc: ApplicationDocument, data: bytes) -> None:
    info = ocr_service.extract_identity(data, doc.content_type)
    doc.ocr_status = info["status"]
    doc.ocr_enc = encrypt_json(
        {"nids": info["nids"], "dobs": info["dobs"]}, aad=str(app.id).encode()
    )


def nid_check(db: Session, app: Applicant, pii: dict) -> dict:
    """Compare what OCR read from the NID copy with the entered NID/DOB. Flags only, never the values."""
    doc = db.scalar(
        select(ApplicationDocument).where(
            ApplicationDocument.applicant_id == app.id,
            ApplicationDocument.doc_type == "nid_copy",
        )
    )
    if not doc:
        return ocr_service.compare(None, None, None)
    if doc.ocr_enc is None:  # uploaded before OCR existed
        _store_ocr(app, doc, read_document(app, doc))
        db.flush()
    info = decrypt_json(doc.ocr_enc, aad=str(app.id).encode())
    info["status"] = doc.ocr_status
    return ocr_service.compare(info, pii.get("national_id"), pii.get("date_of_birth"))


def read_document(app: Applicant, doc: ApplicationDocument) -> bytes:
    return decrypt_bytes(
        (_root() / doc.stored_name).read_bytes(), aad=str(app.id).encode()
    )
