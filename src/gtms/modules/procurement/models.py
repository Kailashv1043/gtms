import enum
import uuid
from datetime import date
from decimal import Decimal

from sqlalchemy import Date, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from gtms.db import Base, SoftDelete, Timestamps, UUIDPk, enum_column, fk
from gtms.money import MONEY, QUANTITY, RATE, currency


class PurchaseOrderStatus(enum.StrEnum):
    DRAFT = "draft"
    SENT = "sent"
    CONFIRMED = "confirmed"
    IN_PRODUCTION = "in_production"
    READY = "ready"
    DISPATCHED = "dispatched"
    RECEIVED = "received"
    CANCELLED = "cancelled"


class QualityCheckStatus(enum.StrEnum):
    NOT_REQUIRED = "not_required"
    PENDING = "pending"
    PASSED = "passed"
    FAILED = "failed"


class PurchaseOrder(UUIDPk, Timestamps, SoftDelete, Base):
    """One sales order can be sourced through several purchase orders, one per
    supplier (blueprint §3.7)."""

    __tablename__ = "purchase_orders"

    po_number: Mapped[str] = mapped_column(String(30), unique=True)
    sales_order_id: Mapped[uuid.UUID | None] = fk("sales_orders.id")
    supplier_id: Mapped[uuid.UUID] = fk("suppliers.id")
    supplier_quotation_id: Mapped[uuid.UUID | None] = fk("supplier_quotations.id")
    order_date: Mapped[date] = mapped_column(Date)
    currency: Mapped[str] = currency(default="INR")
    fx_rate: Mapped[Decimal | None] = mapped_column(RATE)
    fx_rate_date: Mapped[date | None] = mapped_column(Date)
    total: Mapped[Decimal] = mapped_column(MONEY)
    payment_terms: Mapped[str | None] = mapped_column(String(300))
    expected_delivery_on: Mapped[date | None] = mapped_column(Date, index=True)
    status: Mapped[PurchaseOrderStatus] = enum_column(
        PurchaseOrderStatus, default=PurchaseOrderStatus.DRAFT, index=True
    )
    quality_check: Mapped[QualityCheckStatus] = enum_column(
        QualityCheckStatus, default=QualityCheckStatus.PENDING
    )
    notes: Mapped[str | None] = mapped_column(Text)


class PurchaseOrderItem(UUIDPk, Base):
    __tablename__ = "purchase_order_items"

    purchase_order_id: Mapped[uuid.UUID] = fk("purchase_orders.id", ondelete="CASCADE")
    product_id: Mapped[uuid.UUID | None] = fk("products.id")
    sales_order_item_id: Mapped[uuid.UUID | None] = fk("sales_order_items.id")
    description: Mapped[str] = mapped_column(String(500))
    quantity: Mapped[Decimal] = mapped_column(QUANTITY)
    unit: Mapped[str] = mapped_column(String(20))
    unit_cost: Mapped[Decimal] = mapped_column(MONEY)
    line_total: Mapped[Decimal] = mapped_column(MONEY)
    received_quantity: Mapped[Decimal] = mapped_column(QUANTITY, default=Decimal(0))
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
