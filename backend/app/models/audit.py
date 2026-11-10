import uuid
from datetime import datetime

from sqlalchemy import (
    JSON,
    BigInteger,
    DateTime,
    Integer,
    String,
    UniqueConstraint,
    Uuid,
    event,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, utcnow

GENESIS_HASH = "0" * 64


class AuditLog(Base):
    """Append-only, hash-chained audit record.

    entry_hash = SHA256(prev_hash || canonical_json(entry fields)).
    UNIQUE(prev_hash) forbids forking the chain.
    """

    __tablename__ = "audit_logs"
    __table_args__ = (UniqueConstraint("prev_hash", name="uq_audit_prev_hash"),)

    id: Mapped[int] = mapped_column(
        BigInteger().with_variant(Integer, "sqlite"),
        primary_key=True,
        autoincrement=True,
    )
    timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, index=True
    )
    user_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, nullable=True, index=True)
    username: Mapped[str] = mapped_column(String(64))
    user_role: Mapped[str] = mapped_column(String(20))
    action: Mapped[str] = mapped_column(String(64), index=True)
    application_id: Mapped[str | None] = mapped_column(
        String(64), nullable=True, index=True
    )
    result: Mapped[str] = mapped_column(String(16), index=True)
    ip_address: Mapped[str | None] = mapped_column(String(45), nullable=True)
    details: Mapped[dict] = mapped_column(JSON, default=dict)
    prev_hash: Mapped[str] = mapped_column(String(64))
    entry_hash: Mapped[str] = mapped_column(String(64))


@event.listens_for(AuditLog, "before_update")
def _block_update(*_a):
    raise PermissionError("audit_logs is append-only: UPDATE is forbidden")


@event.listens_for(AuditLog, "before_delete")
def _block_delete(*_a):
    raise PermissionError("audit_logs is append-only: DELETE is forbidden")
