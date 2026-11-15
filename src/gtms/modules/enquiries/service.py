import uuid
from datetime import UTC, date, datetime

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from gtms.audit.models import record
from gtms.modules.buyers.models import Buyer, BuyerType
from gtms.modules.buyers.schemas import BuyerForm
from gtms.modules.buyers.service import save_buyer
from gtms.modules.catalogue.models import Product
from gtms.modules.enquiries.models import (
    Enquiry,
    EnquiryItem,
    EnquiryStatus,
    FollowUp,
    FollowUpStatus,
)
from gtms.modules.enquiries.schemas import (
    EnquiryForm,
    EnquiryItemForm,
    EnquiryUpdateForm,
    FollowUpForm,
    StatusChangeForm,
)
from gtms.modules.suppliers.models import SupplierQuotationItem
from gtms.numbering import ReferenceKind, next_reference
from gtms.web.forms import FormError

ENTITY = "enquiry"

S = EnquiryStatus
OPEN_STATUSES = (S.NEW, S.UNDER_REVIEW, S.SUPPLIER_SOURCING, S.QUOTATION_SENT, S.NEGOTIATION)

# Allowed manual moves (blueprint §3.2). CONVERTED is set only when a sales
# order is created from an accepted quotation (week 4). LOST can be reopened.
TRANSITIONS: dict[EnquiryStatus, set[EnquiryStatus]] = {
    S.NEW: {S.UNDER_REVIEW, S.LOST},
    S.UNDER_REVIEW: {S.SUPPLIER_SOURCING, S.LOST},
    S.SUPPLIER_SOURCING: {S.UNDER_REVIEW, S.QUOTATION_SENT, S.LOST},
    S.QUOTATION_SENT: {S.NEGOTIATION, S.SUPPLIER_SOURCING, S.LOST},
    S.NEGOTIATION: {S.QUOTATION_SENT, S.LOST},
    S.LOST: {S.UNDER_REVIEW},
    S.CONVERTED: set(),
}


def allowed_next(status: EnquiryStatus) -> list[EnquiryStatus]:
    order = list(EnquiryStatus)
    return sorted(TRANSITIONS[status], key=order.index)


def is_open(enquiry: Enquiry) -> bool:
    return enquiry.status in OPEN_STATUSES


def search_enquiries(
    q: str | None, status: str | None, archived: bool, overdue_on: date | None = None
):
    stmt = (
        select(Enquiry)
        .join(Buyer, Buyer.id == Enquiry.buyer_id)
        .order_by(Enquiry.received_at.desc())
    )
    stmt = stmt.where(
        Enquiry.archived_at.is_not(None) if archived else Enquiry.archived_at.is_(None)
    )
    if q:
        like = f"%{q}%"
        stmt = stmt.where(
            or_(
                Enquiry.enquiry_number.ilike(like),
                Enquiry.external_reference.ilike(like),
                Buyer.company_name.ilike(like),
            )
        )
    if overdue_on is not None:
        # Open enquiries whose next follow-up date has passed.
        stmt = stmt.where(Enquiry.status.in_(OPEN_STATUSES), Enquiry.follow_up_on < overdue_on)
    if status == "open":
        stmt = stmt.where(Enquiry.status.in_(OPEN_STATUSES))
    elif status:
        stmt = stmt.where(Enquiry.status == status)
    return stmt


def status_counts(db: Session) -> dict[str, int]:
    rows = db.execute(
        select(Enquiry.status, func.count())
        .where(Enquiry.archived_at.is_(None))
        .group_by(Enquiry.status)
    ).all()
    return {str(status): count for status, count in rows}


def _item(enquiry_id: uuid.UUID, form: EnquiryItemForm, sort_order: int, db: Session):
    description = form.description
    unit = form.unit
    if form.product_id:
        product = db.get(Product, form.product_id)
        if product is None:
            raise FormError("", "One of the lines refers to a product that doesn't exist.")
        description = description or product.name
        unit = unit or product.unit
    return EnquiryItem(
        enquiry_id=enquiry_id,
        product_id=form.product_id,
        description=description,
        quantity=form.quantity,
        unit=unit,
        target_price=form.target_price,
        target_currency=form.target_currency,
        specifications={"notes": form.spec_notes} if form.spec_notes else {},
        sort_order=sort_order,
    )


def create_enquiry(
    db: Session,
    form: EnquiryForm,
    items: list[EnquiryItemForm],
    actor_id: uuid.UUID | None,
    *,
    external_reference: str | None = None,
    received_at: datetime | None = None,
    on: date | None = None,
) -> Enquiry:
    if not items:
        raise FormError("", "Add at least one requested item.")
    if form.buyer_id:
        buyer = db.get(Buyer, form.buyer_id)
        if buyer is None or buyer.archived_at is not None:
            raise FormError("buyer_id", "Choose an existing buyer.")
    else:
        buyer = save_buyer(
            db,
            BuyerForm(
                company_name=form.new_buyer_company,
                country=form.new_buyer_country,
                buyer_type=form.new_buyer_type or BuyerType.OTHER,
            ),
            actor_id,
        )

    enquiry = Enquiry(
        enquiry_number=next_reference(db, ReferenceKind.ENQUIRY, on),
        buyer_id=buyer.id,
        source=form.source,
        external_reference=external_reference,
        destination_country=form.destination_country,
        delivery_point=form.delivery_point,
        needed_by=form.needed_by,
        notes=form.notes,
    )
    if received_at:
        enquiry.received_at = received_at
    db.add(enquiry)
    db.flush()
    for i, item in enumerate(items):
        db.add(_item(enquiry.id, item, i, db))
    record(
        db,
        "enquiry.created",
        actor_id=actor_id,
        entity_type=ENTITY,
        entity_id=enquiry.id,
        details={"number": enquiry.enquiry_number, "source": str(form.source)},
    )
    return enquiry


def update_enquiry(
    db: Session, enquiry: Enquiry, form: EnquiryUpdateForm, actor_id: uuid.UUID
) -> None:
    for field, value in form.model_dump().items():
        setattr(enquiry, field, value)
    record(db, "enquiry.updated", actor_id=actor_id, entity_type=ENTITY, entity_id=enquiry.id)


def items(db: Session, enquiry_id: uuid.UUID) -> list[EnquiryItem]:
    return list(
        db.scalars(
            select(EnquiryItem)
            .where(EnquiryItem.enquiry_id == enquiry_id)
            .order_by(EnquiryItem.sort_order)
        )
    )


def add_item(
    db: Session, enquiry: Enquiry, form: EnquiryItemForm, actor_id: uuid.UUID
) -> EnquiryItem:
    if not is_open(enquiry):
        raise FormError("", "Reopen the enquiry before changing its items.")
    next_order = db.scalar(
        select(func.coalesce(func.max(EnquiryItem.sort_order), -1) + 1).where(
            EnquiryItem.enquiry_id == enquiry.id
        )
    )
    item = _item(enquiry.id, form, next_order, db)
    db.add(item)
    db.flush()
    record(
        db,
        "enquiry.item_added",
        actor_id=actor_id,
        entity_type=ENTITY,
        entity_id=enquiry.id,
        details={"item_id": str(item.id)},
    )
    return item


def remove_item(db: Session, enquiry: Enquiry, item: EnquiryItem, actor_id: uuid.UUID) -> None:
    if not is_open(enquiry):
        raise FormError("", "Reopen the enquiry before changing its items.")
    quoted = db.scalar(
        select(func.count())
        .select_from(SupplierQuotationItem)
        .where(SupplierQuotationItem.enquiry_item_id == item.id)
    )
    if quoted:
        raise FormError("", "A supplier offer refers to this line, so it can't be removed.")
    remaining = db.scalar(
        select(func.count()).select_from(EnquiryItem).where(EnquiryItem.enquiry_id == enquiry.id)
    )
    if remaining <= 1:
        raise FormError("", "An enquiry needs at least one item.")
    db.delete(item)
    record(
        db,
        "enquiry.item_removed",
        actor_id=actor_id,
        entity_type=ENTITY,
        entity_id=enquiry.id,
        details={"item_id": str(item.id), "description": item.description},
    )


def change_status(
    db: Session, enquiry: Enquiry, form: StatusChangeForm, actor_id: uuid.UUID
) -> None:
    current = EnquiryStatus(enquiry.status)
    target = form.status
    if target == S.CONVERTED:
        raise FormError("status", "An enquiry becomes converted when a sales order is created.")
    if target not in TRANSITIONS[current]:
        raise FormError(
            "status",
            f"Can't move from {current.value.replace('_', ' ')} to "
            f"{target.value.replace('_', ' ')}.",
        )
    if target == S.LOST:
        if not form.lost_reason:
            raise FormError("lost_reason", "Say why it was lost.")
        enquiry.lost_reason = form.lost_reason
    elif current == S.LOST:
        enquiry.lost_reason = None
    enquiry.status = target
    record(
        db,
        "enquiry.status_changed",
        actor_id=actor_id,
        entity_type=ENTITY,
        entity_id=enquiry.id,
        details={"from": current.value, "to": target.value},
    )


def archive_enquiry(db: Session, enquiry: Enquiry, actor_id: uuid.UUID) -> None:
    enquiry.archived_at = datetime.now(UTC)
    record(db, "enquiry.archived", actor_id=actor_id, entity_type=ENTITY, entity_id=enquiry.id)


# --- Follow-ups ----------------------------------------------------------------------


def follow_ups(db: Session, enquiry_id: uuid.UUID) -> list[FollowUp]:
    return list(
        db.scalars(
            select(FollowUp)
            .where(FollowUp.entity_type == ENTITY, FollowUp.entity_id == enquiry_id)
            .order_by(FollowUp.status != FollowUpStatus.OPEN, FollowUp.due_on)
        )
    )


def _sync_follow_up_date(db: Session, enquiry: Enquiry) -> None:
    db.flush()
    enquiry.follow_up_on = db.scalar(
        select(func.min(FollowUp.due_on)).where(
            FollowUp.entity_type == ENTITY,
            FollowUp.entity_id == enquiry.id,
            FollowUp.status == FollowUpStatus.OPEN,
        )
    )


def add_follow_up(
    db: Session, enquiry: Enquiry, form: FollowUpForm, actor_id: uuid.UUID
) -> FollowUp:
    follow_up = FollowUp(
        entity_type=ENTITY,
        entity_id=enquiry.id,
        owner_id=actor_id,
        due_on=form.due_on,
        notes=form.notes,
    )
    db.add(follow_up)
    _sync_follow_up_date(db, enquiry)
    record(
        db,
        "enquiry.follow_up_added",
        actor_id=actor_id,
        entity_type=ENTITY,
        entity_id=enquiry.id,
        details={"due_on": form.due_on.isoformat()},
    )
    return follow_up


def close_follow_up(
    db: Session, enquiry: Enquiry, follow_up: FollowUp, done: bool, actor_id: uuid.UUID
) -> None:
    follow_up.status = FollowUpStatus.DONE if done else FollowUpStatus.CANCELLED
    follow_up.completed_at = datetime.now(UTC)
    _sync_follow_up_date(db, enquiry)
    record(
        db,
        "enquiry.follow_up_closed",
        actor_id=actor_id,
        entity_type=ENTITY,
        entity_id=enquiry.id,
        details={"follow_up_id": str(follow_up.id), "status": str(follow_up.status)},
    )


# --- Status changes driven by other modules -------------------------------------------


def advance_to_quotation_sent(db: Session, enquiry: Enquiry, actor_id: uuid.UUID) -> None:
    """Sending a quotation moves an earlier-stage enquiry to quotation_sent.
    Later stages (negotiation, lost, converted) are left alone."""
    current = EnquiryStatus(enquiry.status)
    if current in (S.NEW, S.UNDER_REVIEW, S.SUPPLIER_SOURCING):
        enquiry.status = S.QUOTATION_SENT
        record(
            db,
            "enquiry.status_changed",
            actor_id=actor_id,
            entity_type=ENTITY,
            entity_id=enquiry.id,
            details={"from": current.value, "to": S.QUOTATION_SENT.value, "by": "quotation"},
        )


def mark_converted(db: Session, enquiry: Enquiry, actor_id: uuid.UUID) -> None:
    """The only way an enquiry becomes converted: a sales order was created from
    one of its quotations."""
    current = EnquiryStatus(enquiry.status)
    if current == S.CONVERTED:
        return
    enquiry.status = S.CONVERTED
    enquiry.lost_reason = None
    record(
        db,
        "enquiry.status_changed",
        actor_id=actor_id,
        entity_type=ENTITY,
        entity_id=enquiry.id,
        details={"from": current.value, "to": S.CONVERTED.value, "by": "sales_order"},
    )
