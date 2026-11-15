import enum
import uuid

from sqlalchemy import CHAR, BigInteger, CheckConstraint, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from gtms.db import Base, SoftDelete, Timestamps, UUIDPk, enum_column, fk


class DocumentType(enum.StrEnum):
    BUYER_PO = "buyer_po"
    QUOTATION = "quotation"
    PROFORMA_INVOICE = "proforma_invoice"
    TAX_INVOICE = "tax_invoice"
    COMMERCIAL_INVOICE = "commercial_invoice"
    PACKING_LIST = "packing_list"
    PURCHASE_ORDER = "purchase_order"
    SUPPLIER_QUOTATION = "supplier_quotation"
    SUPPLIER_INVOICE = "supplier_invoice"
    SHIPPING_BILL = "shipping_bill"
    BILL_OF_LADING = "bill_of_lading"
    AIR_WAYBILL = "air_waybill"
    LORRY_RECEIPT = "lorry_receipt"
    CERTIFICATE_OF_ORIGIN = "certificate_of_origin"
    INSURANCE_CERTIFICATE = "insurance_certificate"
    INSPECTION_CERTIFICATE = "inspection_certificate"
    LAB_REPORT = "lab_report"
    PAYMENT_ADVICE = "payment_advice"
    RECEIPT = "receipt"
    PHOTO = "photo"
    OTHER = "other"


class Document(UUIDPk, Timestamps, SoftDelete, Base):
    """A file in private storage. `storage_key` is internal and must never be
    sent to a browser; downloads go through short-lived authorized links."""

    __tablename__ = "documents"

    document_type: Mapped[DocumentType] = enum_column(DocumentType, index=True)
    document_number: Mapped[str | None] = mapped_column(String(60))
    title: Mapped[str] = mapped_column(String(200))
    filename: Mapped[str] = mapped_column(String(255))
    storage_key: Mapped[str] = mapped_column(String(500), unique=True)
    mime_type: Mapped[str] = mapped_column(String(120))
    size_bytes: Mapped[int] = mapped_column(BigInteger)
    sha256: Mapped[str] = mapped_column(CHAR(64))
    version: Mapped[int] = mapped_column(Integer, default=1)
    previous_version_id: Mapped[uuid.UUID | None] = fk("documents.id")
    uploaded_by_id: Mapped[uuid.UUID | None] = fk("users.id", ondelete="SET NULL")


class DocumentLink(UUIDPk, Timestamps, Base):
    """Attaches a document to exactly one business record. Typed foreign keys
    (not a generic entity_id) keep referential integrity (blueprint §5)."""

    __tablename__ = "document_links"
    __table_args__ = (
        CheckConstraint(
            "num_nonnulls(buyer_id, supplier_id, product_id, enquiry_id, quotation_id, "
            "sales_order_id, purchase_order_id, shipment_id, payment_id, expense_id) = 1",
            name="one_target",
        ),
    )

    document_id: Mapped[uuid.UUID] = fk("documents.id", ondelete="CASCADE")
    buyer_id: Mapped[uuid.UUID | None] = fk("buyers.id")
    supplier_id: Mapped[uuid.UUID | None] = fk("suppliers.id")
    product_id: Mapped[uuid.UUID | None] = fk("products.id")
    enquiry_id: Mapped[uuid.UUID | None] = fk("enquiries.id")
    quotation_id: Mapped[uuid.UUID | None] = fk("quotations.id")
    sales_order_id: Mapped[uuid.UUID | None] = fk("sales_orders.id")
    purchase_order_id: Mapped[uuid.UUID | None] = fk("purchase_orders.id")
    shipment_id: Mapped[uuid.UUID | None] = fk("shipments.id")
    payment_id: Mapped[uuid.UUID | None] = fk("payments.id")
    expense_id: Mapped[uuid.UUID | None] = fk("expenses.id")
