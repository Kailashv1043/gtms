import uuid
from datetime import date
from decimal import Decimal

from pydantic import BaseModel, Field, field_validator, model_validator

from gtms.modules.buyers.schemas import upper_currency

Amount = Field(default=None, ge=0, max_digits=18, decimal_places=4)

# Per-unit cost components; must match costing.COMPONENT_KEYS.
COMPONENT_FIELDS = [
    "packaging",
    "inland_transport",
    "inspection",
    "freight",
    "insurance",
    "bank_charges",
    "other",
]


class QuotationHeaderForm(BaseModel):
    currency: str = Field(default="INR", pattern=r"^[A-Z]{3}$")
    fx_rate: Decimal | None = Field(default=None, gt=0, max_digits=18, decimal_places=8)
    fx_rate_date: date | None = None
    valid_until: date | None = None
    incoterm: str | None = Field(default=None, pattern=r"^[A-Z]{3}$")
    named_place: str | None = Field(default=None, max_length=160)
    payment_terms: str | None = Field(default=None, max_length=300)
    lead_time: str | None = Field(default=None, max_length=120)
    terms: str | None = Field(default=None, max_length=5000)
    charges: Decimal = Field(default=Decimal(0), ge=0, max_digits=18, decimal_places=4)
    discount: Decimal = Field(default=Decimal(0), ge=0, max_digits=18, decimal_places=4)

    _currency = field_validator("currency", "incoterm", mode="before")(upper_currency)

    @field_validator("charges", "discount", mode="before")
    @classmethod
    def blank_is_zero(cls, value):
        return value if value not in (None, "") else Decimal(0)

    @model_validator(mode="after")
    def rate_for_foreign_currency(self):
        if self.currency != "INR" and not self.fx_rate:
            raise ValueError(
                f"Enter the {self.currency} to INR exchange rate (INR per 1 {self.currency})."
            )
        if self.incoterm and not self.named_place:
            raise ValueError("An Incoterm needs a named place, e.g. FOB Nhava Sheva.")
        return self


class QuoteLineForm(BaseModel):
    product_id: uuid.UUID | None = None
    enquiry_item_id: uuid.UUID | None = None
    source_offer_item_id: uuid.UUID | None = None
    description: str = Field(min_length=1, max_length=500)
    quantity: Decimal = Field(gt=0, max_digits=18, decimal_places=3)
    unit: str = Field(min_length=1, max_length=20)
    purchase_price: Decimal | None = Amount
    purchase_currency: str = Field(default="INR", pattern=r"^[A-Z]{3}$")
    purchase_fx_rate: Decimal | None = Field(default=None, gt=0, max_digits=18, decimal_places=8)
    comp_packaging: Decimal | None = Amount
    comp_inland_transport: Decimal | None = Amount
    comp_inspection: Decimal | None = Amount
    comp_freight: Decimal | None = Amount
    comp_insurance: Decimal | None = Amount
    comp_bank_charges: Decimal | None = Amount
    comp_other: Decimal | None = Amount
    target_margin: Decimal | None = Field(
        default=None, ge=0, lt=100, max_digits=7, decimal_places=4
    )
    unit_price: Decimal | None = Amount

    _currency = field_validator("purchase_currency", mode="before")(upper_currency)

    @field_validator("purchase_currency", mode="before")
    @classmethod
    def default_inr(cls, value):
        return value or "INR"

    @model_validator(mode="after")
    def price_or_margin(self):
        if self.unit_price is None and self.target_margin is None:
            raise ValueError("Enter a selling price or a target margin.")
        if (
            self.unit_price is None
            and self.purchase_price is None
            and self.source_offer_item_id is None
            and not any(getattr(self, f"comp_{k}") for k in COMPONENT_FIELDS)
        ):
            raise ValueError("A target margin needs a cost to work from.")
        if (
            self.purchase_currency != "INR"
            and self.purchase_price is not None
            and not self.purchase_fx_rate
        ):
            raise ValueError(
                f"Enter the {self.purchase_currency} to INR rate for the purchase price."
            )
        return self


LINE_FIELDS = list(QuoteLineForm.model_fields)


class RejectForm(BaseModel):
    reason: str | None = Field(default=None, max_length=300)
