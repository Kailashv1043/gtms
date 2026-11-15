import uuid

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from gtms.auth.deps import require_owner, verify_csrf
from gtms.auth.models import User
from gtms.db import get_db
from gtms.modules.buyers.models import Buyer
from gtms.modules.enquiries.models import Enquiry
from gtms.modules.orders import service
from gtms.modules.orders.models import FulfillmentStatus, PaymentStatus, SalesOrder
from gtms.modules.orders.schemas import CancelForm, OrderUpdateForm
from gtms.modules.quotations import service as quotations
from gtms.modules.quotations.models import Quotation
from gtms.web.forms import FormError, parse_form
from gtms.web.pages import flash, paginate, redirect, render

router = APIRouter(prefix="/admin/sales-orders", dependencies=[Depends(require_owner)])
SECTION = "sales-orders"


def get_order(db: Session, order_id: uuid.UUID) -> SalesOrder:
    order = db.get(SalesOrder, order_id)
    if order is None:
        raise HTTPException(status_code=404)
    return order


@router.get("", response_class=HTMLResponse)
def order_list(
    request: Request,
    q: str | None = None,
    fulfillment: str | None = None,
    payment: str | None = None,
    archived: bool = False,
    page: int = 1,
    user: User = Depends(require_owner),
    db: Session = Depends(get_db),
):
    if fulfillment not in {s.value for s in FulfillmentStatus}:
        fulfillment = None
    if payment not in {s.value for s in PaymentStatus}:
        payment = None
    result = paginate(db, service.search_orders(q, fulfillment, payment, archived), page)
    buyer_ids = [o.buyer_id for o in result.items]

    def count(fulfillment_status=None, payment_status=None):
        stmt = service.search_orders(None, fulfillment_status, payment_status, False)
        return db.scalar(select(func.count()).select_from(stmt.subquery())) or 0

    balance = {
        "open": count("open"),
        "in_procurement": count("in_procurement"),
        "unpaid": count(payment_status="unpaid"),
        "delivered": count("delivered"),
    }
    return render(
        request,
        "orders/list.html",
        user,
        SECTION,
        page=result,
        buyers={b.id: b for b in db.scalars(select(Buyer).where(Buyer.id.in_(buyer_ids)))},
        fulfillment_options=[
            (s.value, s.value.replace("_", " ").capitalize()) for s in FulfillmentStatus
        ],
        payment_options=[(s.value, s.value.replace("_", " ").capitalize()) for s in PaymentStatus],
        archived=archived,
        balance=balance,
        current_fulfillment=fulfillment,
        current_payment=payment,
    )


def detail_page(request, user, db, order, *, edit_values=None, errors=None, status_code=200):
    quotation = db.get(Quotation, order.quotation_id) if order.quotation_id else None
    enquiry = db.get(Enquiry, quotation.enquiry_id) if quotation and quotation.enquiry_id else None
    return render(
        request,
        "orders/detail.html",
        user,
        SECTION,
        status_code=status_code,
        order=order,
        items=service.items(db, order.id),
        buyer=db.get(Buyer, order.buyer_id),
        quotation=quotation,
        quotation_label=quotations.label(quotation) if quotation else None,
        enquiry=enquiry,
        cancellable=order.fulfillment_status in service.CANCELLABLE,
        edit_values=edit_values or {f: getattr(order, f) for f in OrderUpdateForm.model_fields},
        errors=errors or {},
    )


@router.get("/{order_id}", response_class=HTMLResponse)
def order_detail(
    order_id: uuid.UUID,
    request: Request,
    user: User = Depends(require_owner),
    db: Session = Depends(get_db),
):
    return detail_page(request, user, db, get_order(db, order_id))


@router.post("/{order_id}", dependencies=[Depends(verify_csrf)])
async def order_update(
    order_id: uuid.UUID,
    request: Request,
    user: User = Depends(require_owner),
    db: Session = Depends(get_db),
):
    order = get_order(db, order_id)
    model, errors, values = await parse_form(request, OrderUpdateForm)
    if model:
        try:
            service.update_order(db, order, model, user.id)
            db.commit()
            flash(request, "Order updated.")
            return redirect(f"/admin/sales-orders/{order.id}")
        except FormError as exc:
            db.rollback()
            errors[exc.field] = exc.message
    return detail_page(request, user, db, order, edit_values=values, errors=errors, status_code=422)


@router.post("/{order_id}/cancel", dependencies=[Depends(verify_csrf)])
async def order_cancel(
    order_id: uuid.UUID,
    request: Request,
    user: User = Depends(require_owner),
    db: Session = Depends(get_db),
):
    order = get_order(db, order_id)
    model, errors, _ = await parse_form(request, CancelForm)
    if model is None:
        flash(request, "Give a reason for cancelling (at least 3 characters).", "error")
        return redirect(f"/admin/sales-orders/{order.id}")
    try:
        service.cancel_order(db, order, model, user.id)
        db.commit()
        flash(request, f"{order.order_number} cancelled.")
    except FormError as exc:
        db.rollback()
        flash(request, exc.message, "error")
    return redirect(f"/admin/sales-orders/{order.id}")
