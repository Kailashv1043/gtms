import uuid
from datetime import date
from decimal import Decimal

from pydantic import BaseModel, EmailStr, Field, field_validator, model_validator

from gtms.modules.buyers.schemas import upper_currency
from gtms.modules.suppliers.models import SupplierQuotationStatus, SupplierStatus

Money = Field(ge=0, max_digits=18, decimal_places=4)
Qty = Field(default=None, gt=0, max_digits=18, decimal_places=3)


class SupplierForm(BaseModel):
    company_name: str = Field(min_length=2, max_length=200)
    status: SupplierStatus = SupplierStatus.PROSPECT
    contact_name: str | None = Field(default=None, max_length=120)
    email: EmailStr | None = None
    phone: str | None = Field(default=None, max_length=40)
    whatsapp: str | None = Field(default=None, max_length=40)
    address_line1: str | None = Field(default=None, max_length=200)
    address_line2: str | None = Field(default=None, max_length=200)
    city: str | None = Field(default=None, max_length=100)
    state: str | None = Field(default=None, max_length=100)
    postal_code: str | None = Field(default=None, max_length=20)
    country: str = Field(default="India", min_length=2, max_length=80)
    gstin: str | None = Field(default=None, pattern=r"^[0-9A-Z]{15}$")
    iec: str | None = Field(default=None, pattern=r"^[0-9A-Z]{10}$")
    payment_terms: str | None = Field(default=None, max_length=300)
    performance_notes: str | None = Field(default=None, max_length=5000)
    notes: str | None = Field(default=None, max_length=5000)

    @field_validator("gstin", "iec", mode="before")
    @classmethod
    def upper(cls, value):
        return value.upper() if isinstance(value, str) else value


class ProductLinkForm(BaseModel):
    product_id: uuid.UUID
    supplier_sku: str | None = Field(default=None, max_length=60)
    purchase_price: Decimal | None = Field(default=None, ge=0, max_digits=18, decimal_places=4)
    currency: str = Field(default="INR", pattern=r"^[A-Z]{3}$")
    moq: Decimal | None = Qty
    lead_time_days: int | None = Field(default=None, ge=0, le=3650)
    valid_until: date | None = None
    is_preferred: bool = False
    quality_notes: str | None = Field(default=None, max_length=2000)

    _currency = field_validator("currency", mode="before")(upper_currency)


class SupplierQuotationForm(BaseModel):
    enquiry_id: uuid.UUID | None = None
    supplier_reference: str | None = Field(default=None, max_length=60)
    received_on: date
    valid_until: date | None = None
    currency: str = Field(default="INR", pattern=r"^[A-Z]{3}$")
    payment_terms: str | None = Field(default=None, max_length=300)
    notes: str | None = Field(default=None, max_length=5000)

    _currency = field_validator("currency", mode="before")(upper_currency)

    @model_validator(mode="after")
    def validity_after_receipt(self):
        if self.valid_until and self.valid_until < self.received_on:
            raise ValueError("Valid-until can't be before the date received.")
        return self


class SupplierQuoteItemForm(BaseModel):
    product_id: uuid.UUID | None = None
    enquiry_item_id: uuid.UUID | None = None
    description: str | None = Field(default=None, max_length=500)
    quantity: Decimal | None = Qty
    unit: str = Field(min_length=1, max_length=20)
    unit_price: Decimal = Money
    moq: Decimal | None = Qty
    available_quantity: Decimal | None = Qty
    lead_time_days: int | None = Field(default=None, ge=0, le=3650)

    @model_validator(mode="after")
    def needs_something_to_describe(self):
        if not self.description and not self.product_id:
            raise ValueError("Choose a product or describe the item.")
        return self


class QuotationStatusForm(BaseModel):
    status: SupplierQuotationStatus
    notes: str | None = Field(default=None, max_length=5000)
