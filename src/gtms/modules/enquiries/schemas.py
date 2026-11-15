import uuid
from datetime import date
from decimal import Decimal

from pydantic import BaseModel, Field, field_validator, model_validator

from gtms.modules.buyers.models import BuyerType
from gtms.modules.buyers.schemas import upper_currency
from gtms.modules.enquiries.models import EnquirySource, EnquiryStatus


class EnquiryForm(BaseModel):
    buyer_id: uuid.UUID | None = None
    # Quick-create a buyer when the enquiry comes from someone new.
    new_buyer_company: str | None = Field(default=None, min_length=2, max_length=200)
    new_buyer_country: str | None = Field(default=None, min_length=2, max_length=80)
    new_buyer_type: BuyerType | None = None
    source: EnquirySource
    destination_country: str | None = Field(default=None, max_length=80)
    delivery_point: str | None = Field(default=None, max_length=160)
    needed_by: date | None = None
    notes: str | None = Field(default=None, max_length=5000)

    @model_validator(mode="after")
    def buyer_given(self):
        if self.buyer_id is None:
            if not self.new_buyer_company:
                raise ValueError("Choose a buyer, or enter a new buyer's company name.")
            if not self.new_buyer_country:
                raise ValueError("Enter the new buyer's country.")
        return self


class EnquiryUpdateForm(BaseModel):
    source: EnquirySource
    destination_country: str | None = Field(default=None, max_length=80)
    delivery_point: str | None = Field(default=None, max_length=160)
    needed_by: date | None = None
    notes: str | None = Field(default=None, max_length=5000)


class EnquiryItemForm(BaseModel):
    product_id: uuid.UUID | None = None
    description: str | None = Field(default=None, max_length=500)
    quantity: Decimal | None = Field(default=None, gt=0, max_digits=18, decimal_places=3)
    unit: str | None = Field(default=None, max_length=20)
    target_price: Decimal | None = Field(default=None, ge=0, max_digits=18, decimal_places=4)
    target_currency: str | None = Field(default=None, pattern=r"^[A-Z]{3}$")
    spec_notes: str | None = Field(default=None, max_length=2000)

    _currency = field_validator("target_currency", mode="before")(upper_currency)

    @model_validator(mode="after")
    def check(self):
        if not self.description and not self.product_id:
            raise ValueError("Choose a product or describe the item.")
        if self.target_price is not None and not self.target_currency:
            raise ValueError("Give the currency of the target price.")
        return self


class StatusChangeForm(BaseModel):
    status: EnquiryStatus
    lost_reason: str | None = Field(default=None, max_length=300)


class FollowUpForm(BaseModel):
    due_on: date
    notes: str | None = Field(default=None, max_length=2000)
