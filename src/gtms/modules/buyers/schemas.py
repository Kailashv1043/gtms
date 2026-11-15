from pydantic import BaseModel, EmailStr, Field, field_validator

from gtms.modules.buyers.models import BuyerStatus, BuyerType


def upper_currency(value: str | None) -> str | None:
    return value.upper() if isinstance(value, str) else value


class BuyerForm(BaseModel):
    company_name: str = Field(min_length=2, max_length=200)
    buyer_type: BuyerType
    country: str = Field(min_length=2, max_length=80)
    status: BuyerStatus = BuyerStatus.PROSPECT
    preferred_currency: str = Field(default="INR", pattern=r"^[A-Z]{3}$")
    email: EmailStr | None = None
    phone: str | None = Field(default=None, max_length=40)
    website: str | None = Field(default=None, max_length=200)
    billing_address: str | None = Field(default=None, max_length=1000)
    shipping_address: str | None = Field(default=None, max_length=1000)
    payment_terms: str | None = Field(default=None, max_length=300)
    tax_registration: str | None = Field(default=None, max_length=60)
    notes: str | None = Field(default=None, max_length=5000)

    _currency = field_validator("preferred_currency", mode="before")(upper_currency)


class ContactForm(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    role: str | None = Field(default=None, max_length=120)
    email: EmailStr | None = None
    phone: str | None = Field(default=None, max_length=40)
    whatsapp: str | None = Field(default=None, max_length=40)
    is_primary: bool = False
