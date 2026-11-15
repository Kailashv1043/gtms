import enum
import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import CHAR, Date, DateTime, Integer, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from gtms.db import Base, SoftDelete, Timestamps, UUIDPk, enum_column, fk
from gtms.money import MONEY, PERCENT, QUANTITY, RATE, currency


class QuotationStatus(enum.StrEnum):
    DRAFT = "draft"
    SENT = "sent"
    ACCEPTED = "accepted"
    REJECTED = "rejected"
    EXPIRED = "expired"
    SUPERSEDED = "superseded"


class Quotation(UUIDPk, Timestamps, SoftDelete, Base):
    """One revision of a buyer quotation. A new revision is a new row with the
    same quote_number; earlier revisions are never modified (blueprint §9.8).

    Prices are in `currency`. Internal cost and margin are in the company base
    currency and must never appear in buyer-facing output."""

    __tablename__ = "quotations"
    __table_args__ = (UniqueConstraint("quote_number", "revision"),)

    quote_number: Mapped[str] = mapped_column(String(30), index=True)
    revision: Mapped[int] = mapped_column(Integer, default=1)
    supersedes_id: Mapped[uuid.UUID | None] = fk("quotations.id")
    enquiry_id: Mapped[uuid.UUID | None] = fk("enquiries.id")
    buyer_id: Mapped[uuid.UUID] = fk("buyers.id")

    issue_date: Mapped[date | None] = mapped_column(Date)
    valid_until: Mapped[date | None] = mapped_column(Date, index=True)
    currency: Mapped[str] = currency()
    # Base-currency units per 1 unit of `currency`, as recorded when costing.
    fx_rate: Mapped[Decimal | None] = mapped_column(RATE)
    fx_rate_date: Mapped[date | None] = mapped_column(Date)

    # Optional: domestic sales are quoted ex-warehouse or delivered, without an Incoterm.
    incoterm: Mapped[str | None] = mapped_column(CHAR(3))
    named_place: Mapped[str | None] = mapped_column(String(160))
    payment_terms: Mapped[str | None] = mapped_column(String(300))
    lead_time: Mapped[str | None] = mapped_column(String(120))
    terms: Mapped[str | None] = mapped_column(Text)

    subtotal: Mapped[Decimal] = mapped_column(MONEY, default=Decimal(0))
    charges: Mapped[Decimal] = mapped_column(MONEY, default=Decimal(0))
    discount: Mapped[Decimal] = mapped_column(MONEY, default=Decimal(0))
    total: Mapped[Decimal] = mapped_column(MONEY, default=Decimal(0))
    internal_cost_base: Mapped[Decimal | None] = mapped_column(MONEY)
    internal_margin_base: Mapped[Decimal | None] = mapped_column(MONEY)

    status: Mapped[QuotationStatus] = enum_column(
        QuotationStatus, default=QuotationStatus.DRAFT, index=True
    )
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    pdf_document_id: Mapped[uuid.UUID | None] = fk("documents.id", index=False)


class QuotationItem(UUIDPk, Base):
    """Description, quantity, price and cost are snapshots taken when the line was
    priced, so later catalogue or supplier changes do not alter this revision."""

    __tablename__ = "quotation_items"

    quotation_id: Mapped[uuid.UUID] = fk("quotations.id", ondelete="CASCADE")
    product_id: Mapped[uuid.UUID | None] = fk("products.id")
    enquiry_item_id: Mapped[uuid.UUID | None] = fk("enquiry_items.id")
    description: Mapped[str] = mapped_column(String(500))
    quantity: Mapped[Decimal] = mapped_column(QUANTITY)
    unit: Mapped[str] = mapped_column(String(20))
    unit_price: Mapped[Decimal] = mapped_column(MONEY)
    line_total: Mapped[Decimal] = mapped_column(MONEY)
    # Internal only: landed cost per unit in base currency and its build-up
    # (purchase, packaging, inland transport, inspection, freight, insurance, ...).
    unit_cost_base: Mapped[Decimal | None] = mapped_column(MONEY)
    cost_breakdown: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    margin_percent: Mapped[Decimal | None] = mapped_column(PERCENT)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
