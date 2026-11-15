import enum
import uuid

from sqlalchemy import Index, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from gtms.db import Base, SoftDelete, Timestamps, UUIDPk, enum_column, fk
from gtms.money import currency


class BuyerType(enum.StrEnum):
    """Laxman & Co sells to Indian merchant exporters today (indirect export) and
    may sell to overseas importers later; both are first-class."""

    DOMESTIC_EXPORTER = "domestic_exporter"
    OVERSEAS_IMPORTER = "overseas_importer"
    OTHER = "other"


class BuyerStatus(enum.StrEnum):
    PROSPECT = "prospect"
    ACTIVE = "active"
    INACTIVE = "inactive"


class Buyer(UUIDPk, Timestamps, SoftDelete, Base):
    __tablename__ = "buyers"

    company_name: Mapped[str] = mapped_column(String(200), index=True)
    buyer_type: Mapped[BuyerType] = enum_column(BuyerType)
    country: Mapped[str] = mapped_column(String(80), index=True)
    website: Mapped[str | None] = mapped_column(String(200))
    email: Mapped[str | None] = mapped_column(String(320))
    phone: Mapped[str | None] = mapped_column(String(40))
    billing_address: Mapped[str | None] = mapped_column(Text)
    shipping_address: Mapped[str | None] = mapped_column(Text)
    preferred_currency: Mapped[str] = currency(default="INR")
    payment_terms: Mapped[str | None] = mapped_column(String(300))
    # GSTIN for Indian buyers, or the buyer's own tax/registration ID abroad.
    tax_registration: Mapped[str | None] = mapped_column(String(60))
    notes: Mapped[str | None] = mapped_column(Text)
    status: Mapped[BuyerStatus] = enum_column(BuyerStatus, default=BuyerStatus.PROSPECT)


class BuyerContact(UUIDPk, Timestamps, Base):
    __tablename__ = "buyer_contacts"
    __table_args__ = (
        # At most one primary contact per buyer.
        Index(
            "uq_buyer_contacts_one_primary",
            "buyer_id",
            unique=True,
            postgresql_where=text("is_primary"),
        ),
    )

    buyer_id: Mapped[uuid.UUID] = fk("buyers.id", ondelete="CASCADE")
    name: Mapped[str] = mapped_column(String(120))
    role: Mapped[str | None] = mapped_column(String(120))
    email: Mapped[str | None] = mapped_column(String(320))
    phone: Mapped[str | None] = mapped_column(String(40))
    whatsapp: Mapped[str | None] = mapped_column(String(40))
    is_primary: Mapped[bool] = mapped_column(default=False)
