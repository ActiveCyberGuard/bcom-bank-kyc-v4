import re
from datetime import date
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, EmailStr, Field


def _clean(v: str | None) -> str | None:
    if v is None:
        return None
    v = v.strip()
    if re.search(r"[<>\x00-\x08\x0b\x0c\x0e-\x1f]", v):
        raise ValueError("Contains characters that are not allowed")
    return v or None


Text = Annotated[str, AfterValidator(_clean)]
Phone = Annotated[str, Field(pattern=r"^(\+8801|01)[3-9]\d{8}$")]


class ApplicantInput(BaseModel):
    """All fields optional so drafts can be saved incrementally; completeness is a screening check."""

    full_name: Text | None = Field(default=None, max_length=120)
    date_of_birth: date | None = None
    gender: Literal["male", "female", "other"] | None = None
    nationality: Text | None = Field(default=None, max_length=60)
    national_id: Annotated[str, Field(pattern=r"^[0-9]{1,20}$")] | None = None
    email: EmailStr | None = None
    phone: Phone | None = None
    present_address: Text | None = Field(default=None, max_length=250)
    permanent_address: Text | None = Field(default=None, max_length=250)
    district: Text | None = Field(default=None, max_length=60)
    postal_code: Annotated[str, Field(pattern=r"^\d{4}$")] | None = None
    account_type: Literal["savings", "current", "student", "salary"] | None = None
    occupation: Text | None = Field(default=None, max_length=80)
    source_of_funds: (
        Literal[
            "salary",
            "business",
            "remittance",
            "savings",
            "investment",
            "pension",
            "other_unverified",
        ]
        | None
    ) = None
    monthly_income: int | None = Field(default=None, ge=0, le=100_000_000)
    employer: Text | None = Field(default=None, max_length=120)
    nominee_name: Text | None = Field(default=None, max_length=120)
    nominee_relationship: Text | None = Field(default=None, max_length=40)
    nominee_contact: Text | None = Field(default=None, max_length=60)


class DecisionRequest(BaseModel):
    action: Literal["approve", "reject", "escalate"]
    reason: str | None = Field(default=None, max_length=500)


class RiskRuleUpdate(BaseModel):
    points: int | None = Field(default=None, ge=0, le=100)
    enabled: bool | None = None
