import enum
import uuid
from datetime import date
from decimal import Decimal

from sqlalchemy import Date, Index, Integer, String, Text, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column

from gtms.db import Base, SoftDelete, Timestamps, UUIDPk, enum_column, fk
from gtms.money import MONEY, QUANTITY, currency


class SupplierStatus(enum.StrEnum):
    PROSPECT = "prospect"
    ACTIVE = "active"
    ON_HOLD = "on_hold"
    INACTIVE = "inactive"


class SupplierQuotationStatus(enum.StrEnum):
    RECEIVED = "received"
    ACCEPTED = "accepted"
    REJECTED = "rejected"
    EXPIRED = "expired"


class Supplier(UUIDPk, Timestamps, SoftDelete, Base):
    __tablename__ = "suppliers"

    company_name: Mapped[str] = mapped_column(String(200), index=True)
    contact_name: Mapped[str | None] = mapped_column(String(120))
    email: Mapped[str | None] = mapped_column(String(320))
    phone: Mapped[str | None] = mapped_column(String(40))
    whatsapp: Mapped[str | None] = mapped_column(String(40))
    address_line1: Mapped[str | None] = mapped_column(String(200))
    address_line2: Mapped[str | None] = mapped_column(String(200))
    city: Mapped[str | None] = mapped_column(String(100))
    state: Mapped[str | None] = mapped_column(String(100))
    postal_code: Mapped[str | None] = mapped_column(String(20))
    country: Mapped[str] = mapped_column(String(80), default="India")
    gstin: Mapped[str | None] = mapped_column(String(15))
    iec: Mapped[str | None] = mapped_column(String(10))
    payment_terms: Mapped[str | None] = mapped_column(String(300))
    performance_notes: Mapped[str | None] = mapped_column(Text)
    notes: Mapped[str | None] = mapped_column(Text)
    status: Mapped[SupplierStatus] = enum_column(SupplierStatus, default=SupplierStatus.PROSPECT)


class ProductSupplier(UUIDPk, Timestamps, Base):
    """The current known terms for a product from a supplier. Price history is kept
    in supplier_quotations, so this row may be updated without losing evidence."""

    __tablename__ = "product_suppliers"
    __table_args__ = (
        UniqueConstraint("product_id", "supplier_id"),
        # At most one preferred supplier per product.
        Index(
            "uq_product_suppliers_one_preferred",
            "product_id",
            unique=True,
            postgresql_where=text("is_preferred"),
        ),
    )

    product_id: Mapped[uuid.UUID] = fk("products.id")
    supplier_id: Mapped[uuid.UUID] = fk("suppliers.id")
    supplier_sku: Mapped[str | None] = mapped_column(String(60))
    purchase_price: Mapped[Decimal | None] = mapped_column(MONEY)
    currency: Mapped[str] = currency(default="INR")
    moq: Mapped[Decimal | None] = mapped_column(QUANTITY)
    lead_time_days: Mapped[int | None] = mapped_column(Integer)
    valid_until: Mapped[date | None] = mapped_column(Date)
    is_preferred: Mapped[bool] = mapped_column(default=False)
    quality_notes: Mapped[str | None] = mapped_column(Text)


class SupplierQuotation(UUIDPk, Timestamps, SoftDelete, Base):
    """A price offer as received from a supplier. Never edited in place once
    recorded; a new offer is a new row (blueprint §5, recommended addition)."""

    __tablename__ = "supplier_quotations"

    supplier_id: Mapped[uuid.UUID] = fk("suppliers.id")
    enquiry_id: Mapped[uuid.UUID | None] = fk("enquiries.id")
    supplier_reference: Mapped[str | None] = mapped_column(String(60))
    received_on: Mapped[date] = mapped_column(Date)
    valid_until: Mapped[date | None] = mapped_column(Date, index=True)
    currency: Mapped[str] = currency(default="INR")
    payment_terms: Mapped[str | None] = mapped_column(String(300))
    notes: Mapped[str | None] = mapped_column(Text)
    status: Mapped[SupplierQuotationStatus] = enum_column(
        SupplierQuotationStatus, default=SupplierQuotationStatus.RECEIVED, index=True
    )


class SupplierQuotationItem(UUIDPk, Base):
    __tablename__ = "supplier_quotation_items"

    supplier_quotation_id: Mapped[uuid.UUID] = fk("supplier_quotations.id", ondelete="CASCADE")
    product_id: Mapped[uuid.UUID | None] = fk("products.id")
    enquiry_item_id: Mapped[uuid.UUID | None] = fk("enquiry_items.id")
    description: Mapped[str] = mapped_column(String(500))
    quantity: Mapped[Decimal | None] = mapped_column(QUANTITY)
    unit: Mapped[str] = mapped_column(String(20))
    unit_price: Mapped[Decimal] = mapped_column(MONEY)
    moq: Mapped[Decimal | None] = mapped_column(QUANTITY)
    available_quantity: Mapped[Decimal | None] = mapped_column(QUANTITY)
    lead_time_days: Mapped[int | None] = mapped_column(Integer)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
