from pydantic import BaseModel, EmailStr, Field, field_validator

from gtms.modules.buyers.schemas import upper_currency


class CompanyForm(BaseModel):
    display_name: str = Field(min_length=2, max_length=160)
    legal_name: str | None = Field(default=None, max_length=200)
    constitution: str | None = Field(default=None, max_length=60)
    address_line1: str | None = Field(default=None, max_length=200)
    address_line2: str | None = Field(default=None, max_length=200)
    city: str | None = Field(default=None, max_length=100)
    state: str | None = Field(default=None, max_length=100)
    postal_code: str | None = Field(default=None, max_length=20)
    country: str | None = Field(default=None, max_length=80)
    phone: str | None = Field(default=None, max_length=40)
    email: EmailStr | None = None
    website: str | None = Field(default=None, max_length=200)
    gstin: str | None = Field(default=None, pattern=r"^[0-9]{2}[0-9A-Z]{13}$")
    iec: str | None = Field(default=None, pattern=r"^[0-9A-Z]{10}$")
    ad_code: str | None = Field(default=None, max_length=20)
    udyam_number: str | None = Field(default=None, pattern=r"^UDYAM-[A-Z]{2}-\d{2}-\d{7}$")
    fssai_licence: str | None = Field(default=None, pattern=r"^\d{14}$")
    bank_name: str | None = Field(default=None, max_length=120)
    bank_account_name: str | None = Field(default=None, max_length=160)
    bank_ifsc: str | None = Field(default=None, pattern=r"^[A-Z]{4}0[A-Z0-9]{6}$")
    bank_swift: str | None = Field(default=None, pattern=r"^[A-Z]{6}[A-Z0-9]{2}([A-Z0-9]{3})?$")
    base_currency: str = Field(default="INR", pattern=r"^[A-Z]{3}$")
    notes: str | None = Field(default=None, max_length=5000)

    @field_validator(
        "gstin", "iec", "udyam_number", "bank_ifsc", "bank_swift", "base_currency", mode="before"
    )
    @classmethod
    def upper(cls, value):
        return upper_currency(value)
