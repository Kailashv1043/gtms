import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import Decimal

from sqlalchemy import and_, func, or_, select, update
from sqlalchemy.orm import Session

from gtms.audit.models import record
from gtms.modules.buyers.models import Buyer
from gtms.modules.enquiries.models import Enquiry, EnquiryItem
from gtms.modules.enquiries.service import advance_to_quotation_sent
from gtms.modules.quotations import costing
from gtms.modules.quotations.models import Quotation, QuotationItem, QuotationStatus
from gtms.modules.quotations.schemas import (
    COMPONENT_FIELDS,
    QuotationHeaderForm,
    QuoteLineForm,
)
from gtms.modules.suppliers.models import SupplierQuotation, SupplierQuotationItem
from gtms.modules.suppliers.service import offers_for_enquiry
from gtms.numbering import ReferenceKind, next_reference
from gtms.web.forms import FormError

ENTITY = "quotation"
Q = QuotationStatus


def label(q: Quotation) -> str:
    return q.quote_number if q.revision == 1 else f"{q.quote_number} rev {q.revision}"


def is_expired(q: Quotation, today: date | None = None) -> bool:
    today = today or date.today()
    return q.status == Q.EXPIRED or (
        q.status == Q.SENT and q.valid_until is not None and q.valid_until < today
    )


def display_status(q: Quotation, today: date | None = None) -> str:
    return "expired" if is_expired(q, today) else str(q.status)


def awaiting_answer(today: date):
    """SQL condition for 'sent and still open to acceptance'. A quote with no
    validity date never expires, so it is awaiting too. Mirrors is_expired."""
    return and_(
        Quotation.status == Q.SENT,
        or_(Quotation.valid_until.is_(None), Quotation.valid_until >= today),
    )


def expired_unanswered(today: date):
    return and_(Quotation.status == Q.SENT, Quotation.valid_until < today)


def margin_percent(q: Quotation):
    """Quoted margin as % of revenue in base currency, or None when unknown."""
    if q.internal_cost_base is None or q.internal_margin_base is None:
        return None
    revenue = q.internal_cost_base + q.internal_margin_base
    return q.internal_margin_base / revenue * 100 if revenue else None


def balance_counts(db: Session, today: date) -> dict[str, int]:
    """The quotation list's balance figures in one query."""
    live = Quotation.archived_at.is_(None)
    row = db.execute(
        select(
            func.count().filter(Quotation.status == Q.DRAFT),
            func.count().filter(awaiting_answer(today)),
            func.count().filter(expired_unanswered(today)),
            func.count().filter(Quotation.status == Q.ACCEPTED),
        ).where(live)
    ).one()
    return dict(zip(("draft", "sent", "expired", "accepted"), row, strict=True))


def search_quotations(q: str | None, status: str | None, archived: bool):
    stmt = (
        select(Quotation)
        .join(Buyer, Buyer.id == Quotation.buyer_id)
        .order_by(Quotation.created_at.desc())
    )
    stmt = stmt.where(
        Quotation.archived_at.is_not(None) if archived else Quotation.archived_at.is_(None)
    )
    if q:
        like = f"%{q}%"
        stmt = stmt.where(or_(Quotation.quote_number.ilike(like), Buyer.company_name.ilike(like)))
    if status == "expired":
        stmt = stmt.where(expired_unanswered(date.today()))
    elif status == "sent":
        # "Sent" means still awaiting an answer; past-validity quotes show under "expired".
        stmt = stmt.where(awaiting_answer(date.today()))
    elif status:
        stmt = stmt.where(Quotation.status == status)
    return stmt


def items(db: Session, quotation_id: uuid.UUID) -> list[QuotationItem]:
    return list(
        db.scalars(
            select(QuotationItem)
            .where(QuotationItem.quotation_id == quotation_id)
            .order_by(QuotationItem.sort_order)
        )
    )


def revisions(db: Session, quote_number: str) -> list[Quotation]:
    return list(
        db.scalars(
            select(Quotation)
            .where(Quotation.quote_number == quote_number)
            .order_by(Quotation.revision.desc())
        )
    )


def latest_revision(db: Session, quote_number: str) -> Quotation:
    """The newest revision still in use (a discarded draft doesn't count)."""
    return next(q for q in revisions(db, quote_number) if q.archived_at is None)


# --- Line costing ----------------------------------------------------------------------


@dataclass
class PricedLine:
    form: QuoteLineForm
    cost: costing.LineCost
    unit_cost_base: Decimal
    unit_price: Decimal
    margin_percent: Decimal | None


def _line_cost(db: Session, line: QuoteLineForm) -> costing.LineCost:
    purchase_price = line.purchase_price
    purchase_currency = line.purchase_currency
    if line.source_offer_item_id:
        offer = db.get(SupplierQuotationItem, line.source_offer_item_id)
        if offer is None:
            raise FormError("", "A line refers to a supplier offer that doesn't exist.")
        if purchase_price is None:
            # Take the price as offered unless the owner typed a different one.
            purchase_price = offer.unit_price
            purchase_currency = db.get(SupplierQuotation, offer.supplier_quotation_id).currency
    return costing.LineCost(
        purchase_price=purchase_price,
        purchase_currency=purchase_currency,
        purchase_fx_rate=line.purchase_fx_rate,
        components={
            k: getattr(line, f"comp_{k}")
            for k in COMPONENT_FIELDS
            if getattr(line, f"comp_{k}") is not None
        },
        source_offer_item_id=str(line.source_offer_item_id) if line.source_offer_item_id else None,
    )


def price_lines(
    db: Session, header: QuotationHeaderForm, lines: list[QuoteLineForm]
) -> list[PricedLine]:
    priced = []
    for i, line in enumerate(lines, start=1):
        try:
            cost = _line_cost(db, line)
            unit_cost = cost.unit_cost_base()
            if line.unit_price is not None:
                price = costing.money(line.unit_price)
            else:
                price = costing.suggested_price(
                    unit_cost, line.target_margin, header.currency, header.fx_rate
                )
            margin = costing.actual_margin(price, unit_cost, header.currency, header.fx_rate)
        except costing.CostingError as exc:
            raise FormError("", f"Line {i}: {exc}") from exc
        priced.append(PricedLine(line, cost, unit_cost, price, margin))
    return priced


# --- Drafts ------------------------------------------------------------------------------


def save_draft(
    db: Session,
    header: QuotationHeaderForm,
    lines: list[QuoteLineForm],
    actor_id: uuid.UUID,
    *,
    quotation: Quotation | None = None,
    buyer_id: uuid.UUID | None = None,
    enquiry_id: uuid.UUID | None = None,
) -> Quotation:
    if quotation is not None and quotation.status != Q.DRAFT:
        raise FormError("", "Only a draft can be edited. Revise the quotation instead.")
    if not lines:
        raise FormError("", "Add at least one line.")
    priced = price_lines(db, header, lines)
    try:
        sums = costing.totals(
            [(p.form.quantity, p.unit_price, p.unit_cost_base) for p in priced],
            header.charges,
            header.discount,
            header.currency,
            header.fx_rate,
        )
    except costing.CostingError as exc:
        raise FormError("discount", str(exc)) from exc

    created = quotation is None
    if created:
        buyer = db.get(Buyer, buyer_id) if buyer_id else None
        if buyer is None or buyer.archived_at is not None:
            raise FormError("", "Choose an existing buyer.")
        quotation = Quotation(
            quote_number=next_reference(db, ReferenceKind.QUOTATION),
            revision=1,
            buyer_id=buyer.id,
            enquiry_id=enquiry_id,
        )
        db.add(quotation)

    for field, value in header.model_dump().items():
        setattr(quotation, field, value)
    if quotation.currency == costing.BASE_CURRENCY:
        quotation.fx_rate = None
        quotation.fx_rate_date = None
    quotation.subtotal = sums.subtotal
    quotation.total = sums.total
    quotation.internal_cost_base = sums.cost_base
    quotation.internal_margin_base = sums.margin_base
    db.flush()

    for old in items(db, quotation.id):
        db.delete(old)
    db.flush()
    for i, p in enumerate(priced):
        db.add(
            QuotationItem(
                quotation_id=quotation.id,
                product_id=p.form.product_id,
                enquiry_item_id=p.form.enquiry_item_id,
                description=p.form.description,
                quantity=p.form.quantity,
                unit=p.form.unit,
                unit_price=p.unit_price,
                line_total=costing.money(p.form.quantity * p.unit_price),
                unit_cost_base=p.unit_cost_base,
                cost_breakdown=p.cost.breakdown(),
                margin_percent=p.margin_percent,
                sort_order=i,
            )
        )
    record(
        db,
        "quotation.created" if created else "quotation.updated",
        actor_id=actor_id,
        entity_type=ENTITY,
        entity_id=quotation.id,
        details={"number": label(quotation)},
    )
    return quotation


def lines_from_enquiry(db: Session, enquiry: Enquiry) -> list[dict]:
    """Prefill one line per enquiry item, choosing the cheapest current INR
    offer when there is one (other currencies need a rate, so the owner picks)."""
    rows = []
    for item, offers in offers_for_enquiry(db, enquiry.id):
        best = next((o for o in offers.get("INR", []) if not o.stale), None)
        rows.append(
            {
                "product_id": item.product_id,
                "enquiry_item_id": item.id,
                "source_offer_item_id": best.item.id if best else None,
                "description": item.description,
                "quantity": item.quantity,
                "unit": best.item.unit if best else item.unit,
                "purchase_price": best.item.unit_price if best else None,
                "purchase_currency": "INR",
                "target_margin": None,
            }
        )
    return rows


def lines_from_quotation(db: Session, quotation: Quotation) -> list[dict]:
    """Form values for editing or revising, rebuilt from the stored snapshot."""
    rows = []
    for item in items(db, quotation.id):
        cost = costing.LineCost.from_breakdown(item.cost_breakdown)
        row = {
            "product_id": item.product_id,
            "enquiry_item_id": item.enquiry_item_id,
            "source_offer_item_id": cost.source_offer_item_id,
            "description": item.description,
            "quantity": item.quantity,
            "unit": item.unit,
            "purchase_price": cost.purchase_price,
            "purchase_currency": cost.purchase_currency,
            "purchase_fx_rate": cost.purchase_fx_rate,
            "unit_price": item.unit_price,
        }
        for key in COMPONENT_FIELDS:
            row[f"comp_{key}"] = cost.components.get(key)
        rows.append(row)
    return rows


def header_values(quotation: Quotation) -> dict:
    return {f: getattr(quotation, f) for f in QuotationHeaderForm.model_fields}


# --- Lifecycle ---------------------------------------------------------------------------


def send(db: Session, quotation: Quotation, actor_id: uuid.UUID, today: date | None = None):
    today = today or date.today()
    if quotation.status != Q.DRAFT:
        raise FormError("", "Only a draft can be sent.")
    if not quotation.valid_until:
        raise FormError("", "Set a valid-until date before sending.")
    if quotation.valid_until < today:
        raise FormError("", "The valid-until date has already passed.")
    if not items(db, quotation.id):
        raise FormError("", "Add at least one line.")

    # Earlier sent revisions are superseded. Their content is left untouched.
    db.execute(
        update(Quotation)
        .where(
            Quotation.quote_number == quotation.quote_number,
            Quotation.id != quotation.id,
            Quotation.status == Q.SENT,
        )
        .values(status=Q.SUPERSEDED)
    )
    quotation.status = Q.SENT
    quotation.issue_date = today
    quotation.sent_at = datetime.now(UTC)
    if quotation.enquiry_id:
        enquiry = db.get(Enquiry, quotation.enquiry_id)
        if enquiry is not None:
            advance_to_quotation_sent(db, enquiry, actor_id)
    record(
        db,
        "quotation.sent",
        actor_id=actor_id,
        entity_type=ENTITY,
        entity_id=quotation.id,
        details={"number": label(quotation), "total": str(quotation.total)},
    )


def revise(db: Session, quotation: Quotation, actor_id: uuid.UUID) -> Quotation:
    """Start a new draft revision from this one. Only the latest revision can be
    revised, and not once it has been accepted."""
    latest = latest_revision(db, quotation.quote_number)
    if latest.id != quotation.id:
        raise FormError("", f"Revise the latest revision ({label(latest)}) instead.")
    if quotation.status in (Q.DRAFT, Q.ACCEPTED):
        raise FormError("", "Drafts are edited directly, and accepted quotations can't be revised.")
    # Numbers of discarded drafts are not reused, so take the highest + 1.
    next_revision = max(q.revision for q in revisions(db, quotation.quote_number)) + 1
    new = Quotation(
        quote_number=quotation.quote_number,
        revision=next_revision,
        supersedes_id=quotation.id,
        enquiry_id=quotation.enquiry_id,
        buyer_id=quotation.buyer_id,
        **{f: getattr(quotation, f) for f in QuotationHeaderForm.model_fields},
        subtotal=quotation.subtotal,
        total=quotation.total,
        internal_cost_base=quotation.internal_cost_base,
        internal_margin_base=quotation.internal_margin_base,
        status=Q.DRAFT,
    )
    db.add(new)
    db.flush()
    for item in items(db, quotation.id):
        db.add(
            QuotationItem(
                quotation_id=new.id,
                **{
                    c: getattr(item, c)
                    for c in (
                        "product_id",
                        "enquiry_item_id",
                        "description",
                        "quantity",
                        "unit",
                        "unit_price",
                        "line_total",
                        "unit_cost_base",
                        "cost_breakdown",
                        "margin_percent",
                        "sort_order",
                    )
                },
            )
        )
    record(
        db,
        "quotation.revised",
        actor_id=actor_id,
        entity_type=ENTITY,
        entity_id=new.id,
        details={"from": label(quotation), "to": label(new)},
    )
    return new


def reject(db: Session, quotation: Quotation, reason: str | None, actor_id: uuid.UUID) -> None:
    if quotation.status != Q.SENT:
        raise FormError("", "Only a sent quotation can be marked rejected.")
    quotation.status = Q.REJECTED
    quotation.decided_at = datetime.now(UTC)
    record(
        db,
        "quotation.rejected",
        actor_id=actor_id,
        entity_type=ENTITY,
        entity_id=quotation.id,
        details={"reason": reason} if reason else {},
    )


def delete_draft(db: Session, quotation: Quotation, actor_id: uuid.UUID) -> None:
    """Drafts were never shown to the buyer, so they can be discarded (archived)."""
    if quotation.status != Q.DRAFT:
        raise FormError("", "Only drafts can be discarded.")
    quotation.archived_at = datetime.now(UTC)
    record(db, "quotation.discarded", actor_id=actor_id, entity_type=ENTITY, entity_id=quotation.id)


def enquiry_items_for(db: Session, enquiry_id: uuid.UUID | None) -> list[EnquiryItem]:
    if not enquiry_id:
        return []
    return list(
        db.scalars(
            select(EnquiryItem)
            .where(EnquiryItem.enquiry_id == enquiry_id)
            .order_by(EnquiryItem.sort_order)
        )
    )
