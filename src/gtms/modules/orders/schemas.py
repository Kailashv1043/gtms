from datetime import date

from pydantic import BaseModel, Field


class AcceptForm(BaseModel):
    buyer_po_reference: str | None = Field(default=None, max_length=60)
    order_date: date | None = None


class OrderUpdateForm(BaseModel):
    buyer_po_reference: str | None = Field(default=None, max_length=60)
    expected_delivery_on: date | None = None
    notes: str | None = Field(default=None, max_length=5000)


class CancelForm(BaseModel):
    reason: str = Field(min_length=3, max_length=300)
