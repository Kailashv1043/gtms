"""Data for the Overview: the balance line and the two work queues."""

from dataclasses import dataclass
from datetime import date, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from gtms.modules.buyers.models import Buyer
from gtms.modules.enquiries.models import Enquiry, FollowUp, FollowUpStatus
from gtms.modules.enquiries.service import OPEN_STATUSES
from gtms.modules.orders.models import FulfillmentStatus, SalesOrder
from gtms.modules.quotations.models import Quotation, QuotationStatus

QUEUE_DAYS = 7
QUEUE_LIMIT = 8


@dataclass
class FollowUpRow:
    follow_up: FollowUp
    enquiry: Enquiry
    buyer: Buyer
    urgency: str  # "overdue", "today" or "soon"


def counts(db: Session, today: date) -> dict[str, int]:
    open_enquiries = db.scalar(
        select(func.count())
        .select_from(Enquiry)
        .where(Enquiry.archived_at.is_(None), Enquiry.status.in_(OPEN_STATUSES))
    )
    overdue = db.scalar(
        select(func.count())
        .select_from(Enquiry)
        .where(
            Enquiry.archived_at.is_(None),
            Enquiry.status.in_(OPEN_STATUSES),
            Enquiry.follow_up_on < today,
        )
    )
    awaiting = db.scalar(
        select(func.count())
        .select_from(Quotation)
        .where(
            Quotation.archived_at.is_(None),
            Quotation.status == QuotationStatus.SENT,
            Quotation.valid_until >= today,
        )
    )
    open_orders = db.scalar(
        select(func.count())
        .select_from(SalesOrder)
        .where(
            SalesOrder.archived_at.is_(None),
            SalesOrder.fulfillment_status.not_in(
                [FulfillmentStatus.DELIVERED, FulfillmentStatus.CANCELLED]
            ),
        )
    )
    return {
        "open_enquiries": open_enquiries or 0,
        "overdue_follow_ups": overdue or 0,
        "awaiting_answer": awaiting or 0,
        "open_orders": open_orders or 0,
    }


def follow_ups_due(db: Session, today: date) -> list[FollowUpRow]:
    rows = db.execute(
        select(FollowUp, Enquiry, Buyer)
        .join(Enquiry, Enquiry.id == FollowUp.entity_id)
        .join(Buyer, Buyer.id == Enquiry.buyer_id)
        .where(
            FollowUp.entity_type == "enquiry",
            FollowUp.status == FollowUpStatus.OPEN,
            FollowUp.due_on <= today + timedelta(days=QUEUE_DAYS),
            Enquiry.archived_at.is_(None),
        )
        .order_by(FollowUp.due_on, Enquiry.enquiry_number)
        .limit(QUEUE_LIMIT)
    ).all()
    result = []
    for follow_up, enquiry, buyer in rows:
        if follow_up.due_on < today:
            urgency = "overdue"
        elif follow_up.due_on == today:
            urgency = "today"
        else:
            urgency = "soon"
        result.append(FollowUpRow(follow_up, enquiry, buyer, urgency))
    return result


def quotations_awaiting(db: Session, today: date) -> list[tuple[Quotation, Buyer]]:
    return list(
        db.execute(
            select(Quotation, Buyer)
            .join(Buyer, Buyer.id == Quotation.buyer_id)
            .where(
                Quotation.archived_at.is_(None),
                Quotation.status == QuotationStatus.SENT,
                Quotation.valid_until >= today,
            )
            .order_by(Quotation.valid_until, Quotation.quote_number)
            .limit(QUEUE_LIMIT)
        ).all()
    )
