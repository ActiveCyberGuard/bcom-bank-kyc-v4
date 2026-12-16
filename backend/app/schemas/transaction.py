from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.application import Text


class TransactionIn(BaseModel):
    tx_type: Literal["deposit", "withdrawal", "transfer"]
    from_account: str = Field(
        pattern=r"^\d{12}$"
    )  # the account being debited (credited for a deposit)
    to_account: str | None = Field(default=None, pattern=r"^\d{12}$")
    amount: int = Field(gt=0, le=1_000_000_000)  # whole BDT, at most 100 crore
    note: Text | None = Field(default=None, max_length=140)
