import enum
import uuid
from datetime import date
from decimal import Decimal

from sqlalchemy import CHAR, Date, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from gtms.db import Base, SoftDelete, Timestamps, UUIDPk, enum_column, fk
from gtms.money import MONEY, QUANTITY, RATE, currency


class FulfillmentStatus(enum.StrEnum):
    OPEN = "open"
    IN_PROCUREMENT = "in_procurement"
    PARTIALLY_SHIPPED = "partially_shipped"
    SHIPPED = "shipped"
    DELIVERED = "delivered"
    CANCELLED = "cancelled"


class PaymentStatus(enum.StrEnum):
    UNPAID = "unpaid"
    PARTIALLY_PAID = "partially_paid"
    PAID = "paid"


class SalesOrder(UUIDPk, Timestamps, SoftDelete, Base):
    """Fulfillment and payment are tracked separately: a shipped order can still
    be unpaid (blueprint §4.3, §9.9)."""

    __tablename__ = "sales_orders"

    order_number: Mapped[str] = mapped_column(String(30), unique=True)
    buyer_id: Mapped[uuid.UUID] = fk("buyers.id")
    # Unique, so one accepted quotation can never be converted twice (blueprint §9.10).
    quotation_id: Mapped[uuid.UUID | None] = fk("quotations.id", index=False, unique=True)
    buyer_po_reference: Mapped[str | None] = mapped_column(String(60))
    order_date: Mapped[date] = mapped_column(Date)
    currency: Mapped[str] = currency()
    fx_rate: Mapped[Decimal | None] = mapped_column(RATE)
    fx_rate_date: Mapped[date | None] = mapped_column(Date)
    incoterm: Mapped[str | None] = mapped_column(CHAR(3))
    named_place: Mapped[str | None] = mapped_column(String(160))
    payment_terms: Mapped[str | None] = mapped_column(String(300))
    terms: Mapped[str | None] = mapped_column(Text)
    total: Mapped[Decimal] = mapped_column(MONEY)
    fulfillment_status: Mapped[FulfillmentStatus] = enum_column(
        FulfillmentStatus, default=FulfillmentStatus.OPEN, index=True
    )
    payment_status: Mapped[PaymentStatus] = enum_column(
        PaymentStatus, default=PaymentStatus.UNPAID, index=True
    )
    expected_delivery_on: Mapped[date | None] = mapped_column(Date, index=True)
    delivered_on: Mapped[date | None] = mapped_column(Date)
    notes: Mapped[str | None] = mapped_column(Text)


class SalesOrderItem(UUIDPk, Base):
    __tablename__ = "sales_order_items"

    sales_order_id: Mapped[uuid.UUID] = fk("sales_orders.id", ondelete="CASCADE")
    product_id: Mapped[uuid.UUID | None] = fk("products.id")
    quotation_item_id: Mapped[uuid.UUID | None] = fk("quotation_items.id")
    description: Mapped[str] = mapped_column(String(500))
    quantity: Mapped[Decimal] = mapped_column(QUANTITY)
    unit: Mapped[str] = mapped_column(String(20))
    unit_price: Mapped[Decimal] = mapped_column(MONEY)
    line_total: Mapped[Decimal] = mapped_column(MONEY)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
