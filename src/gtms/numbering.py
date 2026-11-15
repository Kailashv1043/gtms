"""Human-readable, immutable reference numbers (blueprint §5, rule 6).

Numbers restart each Indian financial year (April to March), the usual practice
for invoices, e.g. ``ENQ-2627-0001`` for the first enquiry of FY 2026-27.
"""

import enum
from datetime import date

from sqlalchemy import Integer, String, UniqueConstraint, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Mapped, Session, mapped_column

from gtms.db import Base, Timestamps, UUIDPk, enum_column


class ReferenceKind(enum.StrEnum):
    ENQUIRY = "enquiry"
    QUOTATION = "quotation"
    SALES_ORDER = "sales_order"
    PURCHASE_ORDER = "purchase_order"
    SHIPMENT = "shipment"
    SALES_INVOICE = "sales_invoice"
    PAYMENT = "payment"


DEFAULT_PREFIXES = {
    ReferenceKind.ENQUIRY: "ENQ",
    ReferenceKind.QUOTATION: "QT",
    ReferenceKind.SALES_ORDER: "SO",
    ReferenceKind.PURCHASE_ORDER: "PO",
    ReferenceKind.SHIPMENT: "SH",
    ReferenceKind.SALES_INVOICE: "INV",
    ReferenceKind.PAYMENT: "PAY",
}


class NumberSequence(UUIDPk, Timestamps, Base):
    __tablename__ = "number_sequences"
    __table_args__ = (UniqueConstraint("kind", "financial_year"),)

    kind: Mapped[ReferenceKind] = enum_column(ReferenceKind)
    financial_year: Mapped[str] = mapped_column(String(4))  # "2627" for FY 2026-27
    prefix: Mapped[str] = mapped_column(String(10))
    next_value: Mapped[int] = mapped_column(Integer, default=1)


def financial_year(on: date) -> str:
    start = on.year if on.month >= 4 else on.year - 1
    return f"{start % 100:02d}{(start + 1) % 100:02d}"


def next_reference(db: Session, kind: ReferenceKind, on: date | None = None) -> str:
    """Allocate the next number for `kind`. Locks the sequence row until the
    caller's transaction ends, so concurrent requests never get the same number.
    The caller must commit (or roll back, which releases the number unused)."""
    fy = financial_year(on or date.today())
    db.execute(
        insert(NumberSequence)
        .values(kind=kind, financial_year=fy, prefix=DEFAULT_PREFIXES[kind], next_value=1)
        .on_conflict_do_nothing(index_elements=["kind", "financial_year"])
    )
    seq = db.execute(
        select(NumberSequence)
        .where(NumberSequence.kind == kind, NumberSequence.financial_year == fy)
        .with_for_update()
    ).scalar_one()
    value = seq.next_value
    seq.next_value = value + 1
    return f"{seq.prefix}-{fy}-{value:04d}"
