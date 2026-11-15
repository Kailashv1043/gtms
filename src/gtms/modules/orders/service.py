import uuid
from datetime import UTC, date, datetime

from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from gtms.audit.models import record
from gtms.modules.buyers.models import Buyer
from gtms.modules.enquiries.models import Enquiry
from gtms.modules.enquiries.service import mark_converted
from gtms.modules.orders.models import (
    FulfillmentStatus,
    PaymentStatus,
    SalesOrder,
    SalesOrderItem,
)
from gtms.modules.orders.schemas import AcceptForm, CancelForm, OrderUpdateForm
from gtms.modules.quotations import service as quotations
from gtms.modules.quotations.models import Quotation, QuotationStatus
from gtms.numbering import ReferenceKind, next_reference
from gtms.web.forms import FormError

ENTITY = "sales_order"
F = FulfillmentStatus
CANCELLABLE = (F.OPEN, F.IN_PROCUREMENT)
# Orders still in progress: everything except delivered and cancelled.
CLOSED_FULFILLMENT = (F.DELIVERED, F.CANCELLED)
ACTIVE = "active"  # pseudo fulfillment filter: not delivered or cancelled


def balance_counts(db: Session) -> dict[str, int]:
    """The order list's balance figures in one query. A cancelled order owes
    nothing, so it never counts as unpaid."""
    row = db.execute(
        select(
            func.count().filter(SalesOrder.fulfillment_status == F.OPEN),
            func.count().filter(SalesOrder.fulfillment_status == F.IN_PROCUREMENT),
            func.count().filter(
                SalesOrder.payment_status == PaymentStatus.UNPAID,
                SalesOrder.fulfillment_status != F.CANCELLED,
            ),
            func.count().filter(SalesOrder.fulfillment_status == F.DELIVERED),
            func.count().filter(SalesOrder.fulfillment_status.not_in(CLOSED_FULFILLMENT)),
        ).where(SalesOrder.archived_at.is_(None))
    ).one()
    return dict(zip(("open", "in_procurement", "unpaid", "delivered", "active"), row, strict=True))


def search_orders(q: str | None, fulfillment: str | None, payment: str | None, archived: bool):
    stmt = (
        select(SalesOrder)
        .join(Buyer, Buyer.id == SalesOrder.buyer_id)
        .order_by(SalesOrder.order_date.desc(), SalesOrder.created_at.desc())
    )
    stmt = stmt.where(
        SalesOrder.archived_at.is_not(None) if archived else SalesOrder.archived_at.is_(None)
    )
    if q:
        like = f"%{q}%"
        stmt = stmt.where(
            or_(
                SalesOrder.order_number.ilike(like),
                SalesOrder.buyer_po_reference.ilike(like),
                Buyer.company_name.ilike(like),
            )
        )
    if fulfillment == ACTIVE:
        stmt = stmt.where(SalesOrder.fulfillment_status.not_in(CLOSED_FULFILLMENT))
    elif fulfillment:
        stmt = stmt.where(SalesOrder.fulfillment_status == fulfillment)
    if payment:
        # Payment filters are about money owed; cancelled orders owe nothing.
        stmt = stmt.where(
            SalesOrder.payment_status == payment, SalesOrder.fulfillment_status != F.CANCELLED
        )
    return stmt


def items(db: Session, order_id: uuid.UUID) -> list[SalesOrderItem]:
    return list(
        db.scalars(
            select(SalesOrderItem)
            .where(SalesOrderItem.sales_order_id == order_id)
            .order_by(SalesOrderItem.sort_order)
        )
    )


def order_for_quotation(db: Session, quotation_id: uuid.UUID) -> SalesOrder | None:
    return db.scalar(select(SalesOrder).where(SalesOrder.quotation_id == quotation_id))


def convert_quotation(
    db: Session,
    quotation_id: uuid.UUID,
    form: AcceptForm,
    actor_id: uuid.UUID,
    today: date | None = None,
) -> SalesOrder:
    """Accept a sent quotation and create its sales order, in one transaction.

    The quotation row is locked, so two simultaneous accepts serialise; the
    second then sees status 'accepted' and stops. The unique constraint on
    sales_orders.quotation_id is the last line of defence."""
    today = today or date.today()
    quotation = db.scalar(select(Quotation).where(Quotation.id == quotation_id).with_for_update())
    if quotation is None:
        raise FormError("", "That quotation doesn't exist.")
    if order_for_quotation(db, quotation.id) or quotation.status == QuotationStatus.ACCEPTED:
        raise FormError("", "This quotation has already been converted to a sales order.")
    if quotation.status != QuotationStatus.SENT:
        raise FormError("", "Only a sent quotation can be accepted.")
    if quotations.is_expired(quotation, today):
        raise FormError("", "This quotation has expired. Revise it with a new validity date first.")

    order = SalesOrder(
        order_number=next_reference(db, ReferenceKind.SALES_ORDER, today),
        buyer_id=quotation.buyer_id,
        quotation_id=quotation.id,
        buyer_po_reference=form.buyer_po_reference,
        order_date=form.order_date or today,
        currency=quotation.currency,
        fx_rate=quotation.fx_rate,
        fx_rate_date=quotation.fx_rate_date,
        incoterm=quotation.incoterm,
        named_place=quotation.named_place,
        payment_terms=quotation.payment_terms,
        terms=quotation.terms,
        total=quotation.total,
    )
    db.add(order)
    try:
        db.flush()
    except IntegrityError as exc:
        raise FormError("", "This quotation has already been converted to a sales order.") from exc
    for item in quotations.items(db, quotation.id):
        db.add(
            SalesOrderItem(
                sales_order_id=order.id,
                product_id=item.product_id,
                quotation_item_id=item.id,
                description=item.description,
                quantity=item.quantity,
                unit=item.unit,
                unit_price=item.unit_price,
                line_total=item.line_total,
                sort_order=item.sort_order,
            )
        )
    quotation.status = QuotationStatus.ACCEPTED
    quotation.decided_at = datetime.now(UTC)
    if quotation.enquiry_id:
        enquiry = db.get(Enquiry, quotation.enquiry_id)
        if enquiry is not None:
            mark_converted(db, enquiry, actor_id)
    record(
        db,
        "quotation.accepted",
        actor_id=actor_id,
        entity_type="quotation",
        entity_id=quotation.id,
        details={"sales_order": order.order_number},
    )
    record(
        db,
        "sales_order.created",
        actor_id=actor_id,
        entity_type=ENTITY,
        entity_id=order.id,
        details={"number": order.order_number, "quotation": quotations.label(quotation)},
    )
    return order


def update_order(db: Session, order: SalesOrder, form: OrderUpdateForm, actor_id: uuid.UUID):
    if order.fulfillment_status == F.CANCELLED:
        raise FormError("", "A cancelled order can't be edited.")
    for field, value in form.model_dump().items():
        setattr(order, field, value)
    record(db, "sales_order.updated", actor_id=actor_id, entity_type=ENTITY, entity_id=order.id)


def cancel_order(db: Session, order: SalesOrder, form: CancelForm, actor_id: uuid.UUID) -> None:
    if order.fulfillment_status not in CANCELLABLE:
        raise FormError("", "Only orders that haven't shipped can be cancelled.")
    order.fulfillment_status = F.CANCELLED
    note = f"Cancelled {date.today():%d %b %Y}: {form.reason}"
    order.notes = f"{order.notes}\n\n{note}" if order.notes else note
    record(
        db,
        "sales_order.cancelled",
        actor_id=actor_id,
        entity_type=ENTITY,
        entity_id=order.id,
        details={"reason": form.reason},
    )
