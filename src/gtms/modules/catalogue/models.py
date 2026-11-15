import uuid
from decimal import Decimal
from typing import Any

from sqlalchemy import Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from gtms.db import Base, SoftDelete, Timestamps, UUIDPk, fk
from gtms.money import QUANTITY


class Category(UUIDPk, Timestamps, SoftDelete, Base):
    __tablename__ = "categories"

    name: Mapped[str] = mapped_column(String(120))
    slug: Mapped[str] = mapped_column(String(140), unique=True)
    description: Mapped[str | None] = mapped_column(Text)
    parent_id: Mapped[uuid.UUID | None] = fk("categories.id")
    is_active: Mapped[bool] = mapped_column(default=True)


class Product(UUIDPk, Timestamps, SoftDelete, Base):
    __tablename__ = "products"

    category_id: Mapped[uuid.UUID] = fk("categories.id")
    sku: Mapped[str] = mapped_column(String(40), unique=True)
    name: Mapped[str] = mapped_column(String(200))
    slug: Mapped[str] = mapped_column(String(220), unique=True)
    description: Mapped[str | None] = mapped_column(Text)
    # Leave empty until verified on the DGFT or ICEGATE tariff.
    hs_code: Mapped[str | None] = mapped_column(String(12))
    unit: Mapped[str] = mapped_column(String(20))
    moq: Mapped[Decimal | None] = mapped_column(QUANTITY)
    origin: Mapped[str | None] = mapped_column(String(120))
    specifications: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    is_published: Mapped[bool] = mapped_column(default=False)
    is_active: Mapped[bool] = mapped_column(default=True)


class ProductImage(UUIDPk, Timestamps, Base):
    __tablename__ = "product_images"

    product_id: Mapped[uuid.UUID] = fk("products.id", ondelete="CASCADE")
    storage_key: Mapped[str] = mapped_column(String(500))
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    alt_text: Mapped[str] = mapped_column(String(300))
