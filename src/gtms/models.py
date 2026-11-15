"""Imports every model so `Base.metadata` is complete (used by Alembic and tests)."""

from gtms.audit.models import AuditLog
from gtms.auth.models import Role, User, UserRole
from gtms.db import Base
from gtms.modules.buyers.models import Buyer, BuyerContact
from gtms.modules.catalogue.models import Category, Product, ProductImage
from gtms.modules.documents.models import Document, DocumentLink
from gtms.modules.enquiries.models import Enquiry, EnquiryItem, FollowUp
from gtms.modules.finance.models import (
    ExchangeRate,
    Expense,
    ExpenseAllocation,
    ExpenseCategory,
    Payment,
    PaymentAllocation,
    SalesInvoice,
    SupplierInvoice,
)
from gtms.modules.notifications.models import Notification
from gtms.modules.orders.models import SalesOrder, SalesOrderItem
from gtms.modules.procurement.models import PurchaseOrder, PurchaseOrderItem
from gtms.modules.quotations.models import Quotation, QuotationItem
from gtms.modules.settings.models import CompanySettings, Incoterm, PaymentTerm
from gtms.modules.shipments.models import Shipment, ShipmentItem, ShipmentPurchaseOrder
from gtms.modules.suppliers.models import (
    ProductSupplier,
    Supplier,
    SupplierQuotation,
    SupplierQuotationItem,
)
from gtms.numbering import NumberSequence

__all__ = [
    "AuditLog",
    "Base",
    "Buyer",
    "BuyerContact",
    "Category",
    "CompanySettings",
    "Document",
    "DocumentLink",
    "Enquiry",
    "EnquiryItem",
    "ExchangeRate",
    "Expense",
    "ExpenseAllocation",
    "ExpenseCategory",
    "FollowUp",
    "Incoterm",
    "Notification",
    "NumberSequence",
    "Payment",
    "PaymentAllocation",
    "PaymentTerm",
    "Product",
    "ProductImage",
    "ProductSupplier",
    "PurchaseOrder",
    "PurchaseOrderItem",
    "Quotation",
    "QuotationItem",
    "Role",
    "SalesInvoice",
    "SalesOrder",
    "SalesOrderItem",
    "Shipment",
    "ShipmentItem",
    "ShipmentPurchaseOrder",
    "Supplier",
    "SupplierInvoice",
    "SupplierQuotation",
    "SupplierQuotationItem",
    "User",
    "UserRole",
]
