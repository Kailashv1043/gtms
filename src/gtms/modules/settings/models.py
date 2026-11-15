from sqlalchemy import CHAR, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from gtms.db import Base, Timestamps, UUIDPk
from gtms.money import currency


class CompanySettings(UUIDPk, Timestamps, Base):
    """Single row describing the business.

    Compliance and legal fields stay NULL until the owners supply verified
    values. They are never pre-filled or guessed (see CLAUDE.md, honesty rules).
    """

    __tablename__ = "company_settings"

    display_name: Mapped[str] = mapped_column(String(160))
    legal_name: Mapped[str | None] = mapped_column(String(200))  # MCA-approved name, unconfirmed
    constitution: Mapped[str | None] = mapped_column(String(60))  # e.g. LLP, once registered

    address_line1: Mapped[str | None] = mapped_column(String(200))
    address_line2: Mapped[str | None] = mapped_column(String(200))
    city: Mapped[str | None] = mapped_column(String(100))
    state: Mapped[str | None] = mapped_column(String(100))
    postal_code: Mapped[str | None] = mapped_column(String(20))
    country: Mapped[str | None] = mapped_column(String(80))
    phone: Mapped[str | None] = mapped_column(String(40))
    email: Mapped[str | None] = mapped_column(String(320))
    website: Mapped[str | None] = mapped_column(String(200))

    gstin: Mapped[str | None] = mapped_column(String(15))
    iec: Mapped[str | None] = mapped_column(String(10))
    ad_code: Mapped[str | None] = mapped_column(String(20))
    udyam_number: Mapped[str | None] = mapped_column(String(30))
    fssai_licence: Mapped[str | None] = mapped_column(String(20))

    bank_name: Mapped[str | None] = mapped_column(String(120))
    bank_account_name: Mapped[str | None] = mapped_column(String(160))
    bank_ifsc: Mapped[str | None] = mapped_column(String(11))
    bank_swift: Mapped[str | None] = mapped_column(String(11))

    base_currency: Mapped[str] = currency(default="INR")
    timezone: Mapped[str] = mapped_column(String(64), default="Asia/Kolkata")
    notes: Mapped[str | None] = mapped_column(Text)


class Incoterm(UUIDPk, Base):
    __tablename__ = "incoterms"

    code: Mapped[str] = mapped_column(CHAR(3), unique=True)
    name: Mapped[str] = mapped_column(String(80))
    edition: Mapped[str] = mapped_column(String(10))
    is_active: Mapped[bool] = mapped_column(default=True)


class PaymentTerm(UUIDPk, Timestamps, Base):
    """Reusable payment-term templates. Milestones are set per deal; there is no
    assumed default split (blueprint §4.3)."""

    __tablename__ = "payment_terms"

    code: Mapped[str] = mapped_column(String(40), unique=True)
    label: Mapped[str] = mapped_column(String(160))
    description: Mapped[str | None] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(default=True)
