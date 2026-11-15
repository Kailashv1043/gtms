import uuid
from decimal import Decimal

from pydantic import BaseModel, Field


class CategoryForm(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    slug: str | None = Field(default=None, max_length=140)
    description: str | None = Field(default=None, max_length=2000)
    parent_id: uuid.UUID | None = None
    is_active: bool = True


class ProductForm(BaseModel):
    category_id: uuid.UUID
    name: str = Field(min_length=2, max_length=200)
    sku: str = Field(min_length=2, max_length=40)
    slug: str | None = Field(default=None, max_length=220)
    unit: str = Field(min_length=1, max_length=20)
    description: str | None = Field(default=None, max_length=5000)
    hs_code: str | None = Field(default=None, max_length=12, pattern=r"^[0-9.]+$")
    moq: Decimal | None = Field(default=None, ge=0, max_digits=18, decimal_places=3)
    origin: str | None = Field(default=None, max_length=120)
    is_published: bool = False
    is_active: bool = True


class SpecRow(BaseModel):
    label: str = Field(min_length=1, max_length=120)
    value: str | None = Field(default=None, max_length=300)
