import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict


class AuditOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    timestamp: datetime
    user_id: uuid.UUID | None
    username: str
    user_role: str
    action: str
    application_id: str | None
    result: str
    ip_address: str | None
    details: dict
    entry_hash: str


class AuditPage(BaseModel):
    items: list[AuditOut]
    total: int
    page: int
    page_size: int
