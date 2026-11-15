import enum
import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import Date, DateTime, Integer, String, Text, Uuid, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from gtms.db import Base, SoftDelete, Timestamps, UUIDPk, enum_column, fk
from gtms.money import MONEY, QUANTITY, currency


class EnquiryStatus(enum.StrEnum):
    """RFQ pipeline (blueprint §3.2)."""

    NEW = "new"
    UNDER_REVIEW = "under_review"
    SUPPLIER_SOURCING = "supplier_sourcing"
    QUOTATION_SENT = "quotation_sent"
    NEGOTIATION = "negotiation"
    CONVERTED = "converted"
    LOST = "lost"


class EnquirySource(enum.StrEnum):
    WEBSITE = "website"
    EMAIL = "email"
    WHATSAPP = "whatsapp"
    PHONE = "phone"
    REFERRAL = "referral"
    MARKETPLACE = "marketplace"
    OTHER = "other"


class FollowUpStatus(enum.StrEnum):
    OPEN = "open"
    DONE = "done"
    CANCELLED = "cancelled"


class Enquiry(UUIDPk, Timestamps, SoftDelete, Base):
    __tablename__ = "enquiries"

    enquiry_number: Mapped[str] = mapped_column(String(30), unique=True)
    buyer_id: Mapped[uuid.UUID] = fk("buyers.id")
    source: Mapped[EnquirySource] = enum_column(EnquirySource)
    # Reference ID from the public site's rfq_requests table, for imported RFQs.
    external_reference: Mapped[str | None] = mapped_column(String(40), unique=True)
    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    destination_country: Mapped[str | None] = mapped_column(String(80))
    # A port, city or the buyer's warehouse, depending on the deal.
    delivery_point: Mapped[str | None] = mapped_column(String(160))
    needed_by: Mapped[date | None] = mapped_column(Date)
    status: Mapped[EnquiryStatus] = enum_column(
        EnquiryStatus, default=EnquiryStatus.NEW, index=True
    )
    follow_up_on: Mapped[date | None] = mapped_column(Date, index=True)
    lost_reason: Mapped[str | None] = mapped_column(String(300))
    notes: Mapped[str | None] = mapped_column(Text)


class EnquiryItem(UUIDPk, Base):
    """A requested line. `product_id` is optional because buyers ask for items
    that are not in the catalogue yet (blueprint §3.2)."""

    __tablename__ = "enquiry_items"

    enquiry_id: Mapped[uuid.UUID] = fk("enquiries.id", ondelete="CASCADE")
    product_id: Mapped[uuid.UUID | None] = fk("products.id")
    description: Mapped[str] = mapped_column(String(500))
    quantity: Mapped[Decimal | None] = mapped_column(QUANTITY)
    unit: Mapped[str | None] = mapped_column(String(20))
    specifications: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    target_price: Mapped[Decimal | None] = mapped_column(MONEY)
    target_currency: Mapped[str | None] = currency()
    sort_order: Mapped[int] = mapped_column(Integer, default=0)


class FollowUp(UUIDPk, Timestamps, Base):
    """A dated reminder on any record. `entity_type` + `entity_id` point at the
    record, e.g. ("enquiry", <id>)."""

    __tablename__ = "follow_ups"

    entity_type: Mapped[str] = mapped_column(String(40), index=True)
    entity_id: Mapped[uuid.UUID] = mapped_column(Uuid, index=True)
    owner_id: Mapped[uuid.UUID | None] = fk("users.id", ondelete="SET NULL")
    due_on: Mapped[date] = mapped_column(Date, index=True)
    status: Mapped[FollowUpStatus] = enum_column(
        FollowUpStatus, default=FollowUpStatus.OPEN, index=True
    )
    notes: Mapped[str | None] = mapped_column(Text)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
