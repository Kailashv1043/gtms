"""Money in and out (blueprint §3.9).

Every amount keeps its original currency. `fx_rate` is base-currency units per
one unit of `currency` on `fx_rate_date`, and `base_amount` is the converted
figure recorded at the time, so later market moves never change history.
Issuing an invoice is not receiving cash: receipts are `payments`.
"""

import enum
import uuid
from datetime import date
from decimal import Decimal

from sqlalchemy import CheckConstraint, Date, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from gtms.db import Base, SoftDelete, Timestamps, UUIDPk, enum_column, fk
from gtms.money import MONEY, RATE, currency


class PaymentDirection(enum.StrEnum):
    RECEIVED = "received"
    PAID = "paid"


class PaymentMethod(enum.StrEnum):
    BANK_TRANSFER = "bank_transfer"
    SWIFT = "swift"
    UPI = "upi"
    CHEQUE = "cheque"
    CASH = "cash"
    LETTER_OF_CREDIT = "letter_of_credit"
    OTHER = "other"


class PaymentRecordStatus(enum.StrEnum):
    PENDING = "pending"
    CLEARED = "cleared"
    FAILED = "failed"
    REFUNDED = "refunded"


class SalesInvoiceKind(enum.StrEnum):
    PROFORMA = "proforma"
    TAX = "tax"
    COMMERCIAL = "commercial"


class InvoiceStatus(enum.StrEnum):
    DRAFT = "draft"
    ISSUED = "issued"
    CANCELLED = "cancelled"


class SupplierInvoiceStatus(enum.StrEnum):
    RECEIVED = "received"
    APPROVED = "approved"
    DISPUTED = "disputed"
    CANCELLED = "cancelled"


class ExpenseStatus(enum.StrEnum):
    ESTIMATED = "estimated"
    ACTUAL = "actual"


class ExchangeRate(UUIDPk, Timestamps, Base):
    __tablename__ = "exchange_rates"
    __table_args__ = (UniqueConstraint("base_currency", "quote_currency", "observed_on", "source"),)

    base_currency: Mapped[str] = currency()
    quote_currency: Mapped[str] = currency()
    # Units of base_currency per one unit of quote_currency.
    rate: Mapped[Decimal] = mapped_column(RATE)
    observed_on: Mapped[date] = mapped_column(Date, index=True)
    source: Mapped[str] = mapped_column(String(80))


class SalesInvoice(UUIDPk, Timestamps, SoftDelete, Base):
    __tablename__ = "sales_invoices"

    invoice_number: Mapped[str] = mapped_column(String(30), unique=True)
    kind: Mapped[SalesInvoiceKind] = enum_column(SalesInvoiceKind)
    sales_order_id: Mapped[uuid.UUID] = fk("sales_orders.id")
    buyer_id: Mapped[uuid.UUID] = fk("buyers.id")
    issue_date: Mapped[date | None] = mapped_column(Date)
    due_date: Mapped[date | None] = mapped_column(Date, index=True)
    currency: Mapped[str] = currency()
    fx_rate: Mapped[Decimal | None] = mapped_column(RATE)
    fx_rate_date: Mapped[date | None] = mapped_column(Date)
    subtotal: Mapped[Decimal] = mapped_column(MONEY)
    tax_total: Mapped[Decimal] = mapped_column(MONEY, default=Decimal(0))
    total: Mapped[Decimal] = mapped_column(MONEY)
    base_total: Mapped[Decimal | None] = mapped_column(MONEY)
    status: Mapped[InvoiceStatus] = enum_column(
        InvoiceStatus, default=InvoiceStatus.DRAFT, index=True
    )
    document_id: Mapped[uuid.UUID | None] = fk("documents.id", index=False)


class SupplierInvoice(UUIDPk, Timestamps, SoftDelete, Base):
    __tablename__ = "supplier_invoices"
    __table_args__ = (UniqueConstraint("supplier_id", "supplier_invoice_number"),)

    supplier_id: Mapped[uuid.UUID] = fk("suppliers.id")
    purchase_order_id: Mapped[uuid.UUID | None] = fk("purchase_orders.id")
    supplier_invoice_number: Mapped[str] = mapped_column(String(60))
    invoice_date: Mapped[date] = mapped_column(Date)
    due_date: Mapped[date | None] = mapped_column(Date, index=True)
    currency: Mapped[str] = currency(default="INR")
    fx_rate: Mapped[Decimal | None] = mapped_column(RATE)
    fx_rate_date: Mapped[date | None] = mapped_column(Date)
    subtotal: Mapped[Decimal] = mapped_column(MONEY)
    tax_total: Mapped[Decimal] = mapped_column(MONEY, default=Decimal(0))
    total: Mapped[Decimal] = mapped_column(MONEY)
    base_total: Mapped[Decimal | None] = mapped_column(MONEY)
    status: Mapped[SupplierInvoiceStatus] = enum_column(
        SupplierInvoiceStatus, default=SupplierInvoiceStatus.RECEIVED, index=True
    )
    document_id: Mapped[uuid.UUID | None] = fk("documents.id", index=False)


class Payment(UUIDPk, Timestamps, SoftDelete, Base):
    """Cash actually received from a buyer or paid to a supplier. Partial
    payments are separate rows; allocations tie them to invoices."""

    __tablename__ = "payments"

    payment_number: Mapped[str] = mapped_column(String(30), unique=True)
    direction: Mapped[PaymentDirection] = enum_column(PaymentDirection, index=True)
    buyer_id: Mapped[uuid.UUID | None] = fk("buyers.id")
    supplier_id: Mapped[uuid.UUID | None] = fk("suppliers.id")
    sales_order_id: Mapped[uuid.UUID | None] = fk("sales_orders.id")
    purchase_order_id: Mapped[uuid.UUID | None] = fk("purchase_orders.id")
    amount: Mapped[Decimal] = mapped_column(MONEY)
    currency: Mapped[str] = currency()
    fx_rate: Mapped[Decimal | None] = mapped_column(RATE)
    fx_rate_date: Mapped[date | None] = mapped_column(Date)
    base_amount: Mapped[Decimal | None] = mapped_column(MONEY)
    bank_charges: Mapped[Decimal] = mapped_column(MONEY, default=Decimal(0))
    paid_on: Mapped[date] = mapped_column(Date, index=True)
    method: Mapped[PaymentMethod] = enum_column(PaymentMethod)
    transaction_reference: Mapped[str | None] = mapped_column(String(120))
    status: Mapped[PaymentRecordStatus] = enum_column(
        PaymentRecordStatus, default=PaymentRecordStatus.PENDING, index=True
    )
    notes: Mapped[str | None] = mapped_column(Text)


class PaymentAllocation(UUIDPk, Timestamps, Base):
    """Applies part of a payment to exactly one invoice. `currency` must equal
    the payment's currency; the service layer enforces that."""

    __tablename__ = "payment_allocations"
    __table_args__ = (
        CheckConstraint(
            "num_nonnulls(sales_invoice_id, supplier_invoice_id) = 1", name="one_invoice"
        ),
    )

    payment_id: Mapped[uuid.UUID] = fk("payments.id", ondelete="CASCADE")
    sales_invoice_id: Mapped[uuid.UUID | None] = fk("sales_invoices.id")
    supplier_invoice_id: Mapped[uuid.UUID | None] = fk("supplier_invoices.id")
    amount: Mapped[Decimal] = mapped_column(MONEY)
    currency: Mapped[str] = currency()


class ExpenseCategory(UUIDPk, Timestamps, Base):
    __tablename__ = "expense_categories"

    code: Mapped[str] = mapped_column(String(40), unique=True)
    label: Mapped[str] = mapped_column(String(120))
    is_active: Mapped[bool] = mapped_column(default=True)


class Expense(UUIDPk, Timestamps, SoftDelete, Base):
    __tablename__ = "expenses"

    expense_category_id: Mapped[uuid.UUID] = fk("expense_categories.id")
    sales_order_id: Mapped[uuid.UUID | None] = fk("sales_orders.id")
    purchase_order_id: Mapped[uuid.UUID | None] = fk("purchase_orders.id")
    shipment_id: Mapped[uuid.UUID | None] = fk("shipments.id")
    description: Mapped[str] = mapped_column(String(300))
    vendor: Mapped[str | None] = mapped_column(String(160))
    amount: Mapped[Decimal] = mapped_column(MONEY)
    currency: Mapped[str] = currency(default="INR")
    fx_rate: Mapped[Decimal | None] = mapped_column(RATE)
    fx_rate_date: Mapped[date | None] = mapped_column(Date)
    base_amount: Mapped[Decimal | None] = mapped_column(MONEY)
    incurred_on: Mapped[date] = mapped_column(Date, index=True)
    # Estimates feed expected profit; only actuals feed realized profit.
    status: Mapped[ExpenseStatus] = enum_column(ExpenseStatus, default=ExpenseStatus.ACTUAL)


class ExpenseAllocation(UUIDPk, Timestamps, Base):
    """Splits a shared expense (e.g. one freight bill) across sales orders."""

    __tablename__ = "expense_allocations"

    expense_id: Mapped[uuid.UUID] = fk("expenses.id", ondelete="CASCADE")
    sales_order_id: Mapped[uuid.UUID] = fk("sales_orders.id")
    amount: Mapped[Decimal] = mapped_column(MONEY)
    currency: Mapped[str] = currency()
    basis: Mapped[str | None] = mapped_column(String(120))
