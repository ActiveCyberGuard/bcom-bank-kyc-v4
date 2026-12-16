import uuid
from datetime import datetime

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, utcnow


class AppStatus:
    DRAFT = "DRAFT"
    SUBMITTED = "SUBMITTED"
    KYC_SCREENING = "KYC_SCREENING"
    PENDING_REVIEW = "PENDING_REVIEW"
    PENDING_COMPLIANCE = "PENDING_COMPLIANCE"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"


class Applicant(Base):
    """One KYC / account-opening application. PII lives only in `pii_enc` (AES-GCM)."""

    __tablename__ = "applicants"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    ref: Mapped[str] = mapped_column(String(24), unique=True, index=True)
    status: Mapped[str] = mapped_column(String(24), index=True, default=AppStatus.DRAFT)
    created_by: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id"), index=True
    )
    pii_enc: Mapped[str] = mapped_column(Text)
    nid_index: Mapped[str | None] = mapped_column(String(64), index=True, nullable=True)
    # non-sensitive attributes (kept in clear so they can be filtered / charted)
    gender: Mapped[str | None] = mapped_column(String(10), nullable=True)
    nationality: Mapped[str | None] = mapped_column(String(60), nullable=True)
    district: Mapped[str | None] = mapped_column(String(60), nullable=True)
    postal_code: Mapped[str | None] = mapped_column(String(10), nullable=True)
    account_type: Mapped[str | None] = mapped_column(String(20), nullable=True)
    occupation: Mapped[str | None] = mapped_column(String(80), nullable=True)
    source_of_funds: Mapped[str | None] = mapped_column(String(30), nullable=True)
    monthly_income: Mapped[int | None] = mapped_column(Integer, nullable=True)
    employer: Mapped[str | None] = mapped_column(String(120), nullable=True)
    nominee_relationship: Mapped[str | None] = mapped_column(String(40), nullable=True)
    # screening / risk output
    screening: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    risk_score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    risk_level: Mapped[str | None] = mapped_column(
        String(10), index=True, nullable=True
    )
    risk_critical: Mapped[bool] = mapped_column(Boolean, default=False)
    risk_factors: Mapped[list | None] = mapped_column(JSON, nullable=True)
    recommended_path: Mapped[str | None] = mapped_column(String(160), nullable=True)
    decided_by: Mapped[uuid.UUID | None] = mapped_column(Uuid, nullable=True)
    decision_reason: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )
    submitted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    decided_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class ApplicationDocument(Base):
    __tablename__ = "application_documents"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    applicant_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("applicants.id"), index=True
    )
    doc_type: Mapped[str] = mapped_column(String(20))
    original_name: Mapped[str] = mapped_column(String(120))
    stored_name: Mapped[str] = mapped_column(String(64), unique=True)
    content_type: Mapped[str] = mapped_column(String(40))
    size: Mapped[int] = mapped_column(Integer)
    sha256: Mapped[str] = mapped_column(String(64))
    uploaded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow
    )
    # OCR of the national ID copy. ocr_enc holds the extracted NID/DOB, AES-GCM encrypted (it is PII).
    ocr_status: Mapped[str | None] = mapped_column(String(12), nullable=True)
    ocr_enc: Mapped[str | None] = mapped_column(Text, nullable=True)


class StatusHistory(Base):
    __tablename__ = "status_history"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    applicant_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("applicants.id"), index=True
    )
    from_status: Mapped[str | None] = mapped_column(String(24), nullable=True)
    to_status: Mapped[str] = mapped_column(String(24))
    actor_username: Mapped[str] = mapped_column(String(64))
    actor_role: Mapped[str] = mapped_column(String(20))
    reason: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow
    )


class Account(Base):
    __tablename__ = "accounts"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    applicant_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("applicants.id"), unique=True
    )
    account_number: Mapped[str] = mapped_column(String(24), unique=True)
    account_type: Mapped[str] = mapped_column(String(20))
    is_demo: Mapped[bool] = mapped_column(Boolean, default=True)
    balance: Mapped[int] = mapped_column(
        BigInteger, default=0, server_default="0"
    )  # whole BDT (taka)
    opened_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
