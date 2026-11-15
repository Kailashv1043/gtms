import uuid
from collections import defaultdict
from dataclasses import dataclass
from datetime import UTC, date, datetime

from sqlalchemy import func, or_, select, update
from sqlalchemy.orm import Session

from gtms.audit.models import record
from gtms.modules.catalogue.models import Product
from gtms.modules.enquiries.models import Enquiry, EnquiryItem
from gtms.modules.suppliers.models import (
    ProductSupplier,
    Supplier,
    SupplierQuotation,
    SupplierQuotationItem,
    SupplierQuotationStatus,
)
from gtms.modules.suppliers.schemas import (
    ProductLinkForm,
    QuotationStatusForm,
    SupplierForm,
    SupplierQuotationForm,
    SupplierQuoteItemForm,
)
from gtms.web.forms import FormError

# --- Suppliers ------------------------------------------------------------------


def search_suppliers(q: str | None, status: str | None, archived: bool):
    stmt = select(Supplier).order_by(Supplier.company_name)
    stmt = stmt.where(
        Supplier.archived_at.is_not(None) if archived else Supplier.archived_at.is_(None)
    )
    if q:
        like = f"%{q}%"
        stmt = stmt.where(
            or_(
                Supplier.company_name.ilike(like),
                Supplier.contact_name.ilike(like),
                Supplier.city.ilike(like),
                Supplier.gstin.ilike(like),
            )
        )
    if status:
        stmt = stmt.where(Supplier.status == status)
    return stmt


def supplier_choices(db: Session) -> list[tuple[str, str]]:
    suppliers = db.scalars(
        select(Supplier).where(Supplier.archived_at.is_(None)).order_by(Supplier.company_name)
    )
    return [(str(s.id), s.company_name + (f" ({s.city})" if s.city else "")) for s in suppliers]


def save_supplier(
    db: Session, form: SupplierForm, actor_id: uuid.UUID, supplier: Supplier | None = None
) -> Supplier:
    if form.gstin:
        dup = select(Supplier.id).where(Supplier.gstin == form.gstin)
        if supplier:
            dup = dup.where(Supplier.id != supplier.id)
        if db.scalar(dup):
            raise FormError("gstin", "Another supplier already has this GSTIN.")
    created = supplier is None
    supplier = supplier or Supplier()
    for field, value in form.model_dump().items():
        setattr(supplier, field, value)
    if supplier.email:
        supplier.email = supplier.email.lower()
    db.add(supplier)
    db.flush()
    record(
        db,
        "supplier.created" if created else "supplier.updated",
        actor_id=actor_id,
        entity_type="supplier",
        entity_id=supplier.id,
    )
    return supplier


def archive_supplier(db: Session, supplier: Supplier, actor_id: uuid.UUID) -> None:
    supplier.archived_at = datetime.now(UTC)
    record(
        db, "supplier.archived", actor_id=actor_id, entity_type="supplier", entity_id=supplier.id
    )


# --- Product links ----------------------------------------------------------------


def save_product_link(
    db: Session, supplier: Supplier, form: ProductLinkForm, actor_id: uuid.UUID
) -> ProductSupplier:
    """Create or update the supplier's current terms for a product. Marking it
    preferred un-prefers other suppliers of that product."""
    product = db.get(Product, form.product_id)
    if product is None or product.archived_at is not None:
        raise FormError("product_id", "Choose an existing product.")
    link = db.scalar(
        select(ProductSupplier).where(
            ProductSupplier.product_id == form.product_id,
            ProductSupplier.supplier_id == supplier.id,
        )
    )
    if form.is_preferred:
        db.execute(
            update(ProductSupplier)
            .where(
                ProductSupplier.product_id == form.product_id,
                ProductSupplier.is_preferred.is_(True),
            )
            .values(is_preferred=False)
        )
        db.flush()
    created = link is None
    link = link or ProductSupplier(product_id=form.product_id, supplier_id=supplier.id)
    for field, value in form.model_dump(exclude={"product_id"}).items():
        setattr(link, field, value)
    db.add(link)
    db.flush()
    record(
        db,
        "supplier.product_linked" if created else "supplier.product_link_updated",
        actor_id=actor_id,
        entity_type="supplier",
        entity_id=supplier.id,
        details={"product_id": str(form.product_id)},
    )
    return link


def remove_product_link(db: Session, link: ProductSupplier, actor_id: uuid.UUID) -> None:
    db.delete(link)
    record(
        db,
        "supplier.product_unlinked",
        actor_id=actor_id,
        entity_type="supplier",
        entity_id=link.supplier_id,
        details={"product_id": str(link.product_id)},
    )


def product_links_for_supplier(db: Session, supplier_id: uuid.UUID):
    return db.execute(
        select(ProductSupplier, Product)
        .join(Product, Product.id == ProductSupplier.product_id)
        .where(ProductSupplier.supplier_id == supplier_id)
        .order_by(Product.name)
    ).all()


def supplier_links_for_product(db: Session, product_id: uuid.UUID):
    return db.execute(
        select(ProductSupplier, Supplier)
        .join(Supplier, Supplier.id == ProductSupplier.supplier_id)
        .where(ProductSupplier.product_id == product_id, Supplier.archived_at.is_(None))
        .order_by(ProductSupplier.is_preferred.desc(), Supplier.company_name)
    ).all()


# --- Supplier quotations -------------------------------------------------------------


def create_quotation(
    db: Session,
    supplier: Supplier,
    form: SupplierQuotationForm,
    items: list[SupplierQuoteItemForm],
    actor_id: uuid.UUID,
) -> SupplierQuotation:
    """Record an offer exactly as received. Lines are never edited afterwards."""
    if not items:
        raise FormError("", "Add at least one line.")
    enquiry_item_ids = set()
    if form.enquiry_id:
        enquiry = db.get(Enquiry, form.enquiry_id)
        if enquiry is None or enquiry.archived_at is not None:
            raise FormError("enquiry_id", "Choose an existing enquiry.")
        enquiry_item_ids = set(
            db.scalars(select(EnquiryItem.id).where(EnquiryItem.enquiry_id == enquiry.id))
        )
    products = {}
    for item in items:
        if item.product_id:
            product = db.get(Product, item.product_id)
            if product is None:
                raise FormError("", "One of the lines refers to a product that doesn't exist.")
            products[item.product_id] = product
        if item.enquiry_item_id and item.enquiry_item_id not in enquiry_item_ids:
            raise FormError("", "A line is linked to an item from a different enquiry.")

    quotation = SupplierQuotation(supplier_id=supplier.id, **form.model_dump())
    db.add(quotation)
    db.flush()
    for i, item in enumerate(items):
        description = item.description or products[item.product_id].name
        db.add(
            SupplierQuotationItem(
                supplier_quotation_id=quotation.id,
                sort_order=i,
                **item.model_dump(exclude={"description"}),
                description=description,
            )
        )
    record(
        db,
        "supplier_quotation.recorded",
        actor_id=actor_id,
        entity_type="supplier_quotation",
        entity_id=quotation.id,
        details={"supplier_id": str(supplier.id), "lines": len(items)},
    )
    return quotation


def update_quotation_status(
    db: Session, quotation: SupplierQuotation, form: QuotationStatusForm, actor_id: uuid.UUID
) -> None:
    """Only status and notes change after recording; prices stay as offered."""
    old = quotation.status
    quotation.status = form.status
    quotation.notes = form.notes
    record(
        db,
        "supplier_quotation.updated",
        actor_id=actor_id,
        entity_type="supplier_quotation",
        entity_id=quotation.id,
        details={"from": str(old), "to": str(form.status)},
    )


def quotation_items(db: Session, quotation_id: uuid.UUID) -> list[SupplierQuotationItem]:
    return list(
        db.scalars(
            select(SupplierQuotationItem)
            .where(SupplierQuotationItem.supplier_quotation_id == quotation_id)
            .order_by(SupplierQuotationItem.sort_order)
        )
    )


def quotations_for_supplier(db: Session, supplier_id: uuid.UUID) -> list[SupplierQuotation]:
    return list(
        db.scalars(
            select(SupplierQuotation)
            .where(
                SupplierQuotation.supplier_id == supplier_id,
                SupplierQuotation.archived_at.is_(None),
            )
            .order_by(SupplierQuotation.received_on.desc())
        )
    )


# --- Comparison -----------------------------------------------------------------------


@dataclass
class OfferLine:
    item: SupplierQuotationItem
    quotation: SupplierQuotation
    supplier: Supplier
    expired: bool

    @property
    def stale(self) -> bool:
        """Expired, rejected or past its validity date."""
        return self.expired or self.quotation.status in (
            SupplierQuotationStatus.REJECTED,
            SupplierQuotationStatus.EXPIRED,
        )


def _is_expired(quotation: SupplierQuotation, today: date) -> bool:
    return quotation.status == SupplierQuotationStatus.EXPIRED or (
        quotation.valid_until is not None and quotation.valid_until < today
    )


def group_offers(lines: list[OfferLine]) -> dict[str, list[OfferLine]]:
    """Current offers first, cheapest first, within each currency. Prices in
    different currencies are not compared until FX rates exist (week 5)."""
    groups: dict[str, list[OfferLine]] = defaultdict(list)
    for line in lines:
        groups[line.quotation.currency].append(line)
    for currency_lines in groups.values():
        currency_lines.sort(key=lambda o: (o.stale, o.item.unit_price, o.supplier.company_name))
    return dict(sorted(groups.items()))


def _offer_query():
    return (
        select(SupplierQuotationItem, SupplierQuotation, Supplier)
        .join(
            SupplierQuotation, SupplierQuotation.id == SupplierQuotationItem.supplier_quotation_id
        )
        .join(Supplier, Supplier.id == SupplierQuotation.supplier_id)
        .where(SupplierQuotation.archived_at.is_(None))
    )


def offers_for_product(
    db: Session, product_id: uuid.UUID, today: date | None = None
) -> dict[str, list[OfferLine]]:
    today = today or date.today()
    rows = db.execute(_offer_query().where(SupplierQuotationItem.product_id == product_id)).all()
    return group_offers([OfferLine(i, q, s, _is_expired(q, today)) for i, q, s in rows])


def offers_for_enquiry(db: Session, enquiry_id: uuid.UUID, today: date | None = None):
    """For each enquiry line: offers linked to that line, plus offers for the
    same catalogue product. Returns [(enquiry_item, {currency: [OfferLine]})]."""
    today = today or date.today()
    items = list(
        db.scalars(
            select(EnquiryItem)
            .where(EnquiryItem.enquiry_id == enquiry_id)
            .order_by(EnquiryItem.sort_order)
        )
    )
    result = []
    for item in items:
        match = SupplierQuotationItem.enquiry_item_id == item.id
        if item.product_id:
            match = or_(match, SupplierQuotationItem.product_id == item.product_id)
        rows = db.execute(_offer_query().where(match)).all()
        result.append(
            (item, group_offers([OfferLine(i, q, s, _is_expired(q, today)) for i, q, s in rows]))
        )
    return result


def offer_count(db: Session, product_id: uuid.UUID) -> int:
    return db.scalar(
        select(func.count())
        .select_from(SupplierQuotationItem)
        .where(SupplierQuotationItem.product_id == product_id)
    )
