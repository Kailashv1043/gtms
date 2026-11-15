import uuid

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from gtms.auth.deps import require_owner, verify_csrf
from gtms.auth.models import User
from gtms.db import get_db
from gtms.modules.buyers import service
from gtms.modules.buyers.models import Buyer, BuyerContact, BuyerStatus, BuyerType
from gtms.modules.buyers.schemas import BuyerForm, ContactForm
from gtms.modules.enquiries.models import Enquiry
from gtms.modules.orders.models import SalesOrder
from gtms.modules.quotations.models import Quotation
from gtms.modules.quotations.service import display_status
from gtms.modules.quotations.service import label as quotation_label
from gtms.web.forms import FormError, parse_form
from gtms.web.pages import flash, paginate, redirect, render

router = APIRouter(prefix="/admin/buyers", dependencies=[Depends(require_owner)])
SECTION = "buyers"

TYPE_OPTIONS = [(t.value, t.value.replace("_", " ").capitalize()) for t in BuyerType]
STATUS_OPTIONS = [(s.value, s.value.capitalize()) for s in BuyerStatus]


def get_buyer(db: Session, buyer_id: uuid.UUID) -> Buyer:
    buyer = db.get(Buyer, buyer_id)
    if buyer is None:
        raise HTTPException(status_code=404)
    return buyer


@router.get("", response_class=HTMLResponse)
def buyer_list(
    request: Request,
    q: str | None = None,
    status: str | None = None,
    archived: bool = False,
    page: int = 1,
    user: User = Depends(require_owner),
    db: Session = Depends(get_db),
):
    if status not in {s.value for s in BuyerStatus}:
        status = None
    result = paginate(db, service.search_buyers(q, status, archived), page)
    return render(
        request,
        "buyers/list.html",
        user,
        SECTION,
        page=result,
        status_options=STATUS_OPTIONS,
        archived=archived,
    )


def form_page(request, user, values, errors, buyer=None, status_code=200):
    return render(
        request,
        "buyers/form.html",
        user,
        SECTION,
        status_code=status_code,
        buyer=buyer,
        values=values,
        errors=errors,
        type_options=TYPE_OPTIONS,
        status_options=STATUS_OPTIONS,
    )


@router.get("/new", response_class=HTMLResponse)
def buyer_new(request: Request, user: User = Depends(require_owner)):
    values = {"preferred_currency": "INR", "status": "prospect", "buyer_type": "domestic_exporter"}
    return form_page(request, user, values, {})


async def _submit(request, user, db, buyer=None):
    model, errors, values = await parse_form(request, BuyerForm)
    if model:
        try:
            saved = service.save_buyer(db, model, user.id, buyer)
            db.commit()
            flash(request, f"Saved {saved.company_name}.")
            return redirect(f"/admin/buyers/{saved.id}")
        except FormError as exc:
            db.rollback()
            errors[exc.field] = exc.message
    return form_page(request, user, values, errors, buyer, status_code=422)


@router.post("", dependencies=[Depends(verify_csrf)])
async def buyer_create(
    request: Request, user: User = Depends(require_owner), db: Session = Depends(get_db)
):
    return await _submit(request, user, db)


@router.get("/{buyer_id}", response_class=HTMLResponse)
def buyer_detail(
    buyer_id: uuid.UUID,
    request: Request,
    user: User = Depends(require_owner),
    db: Session = Depends(get_db),
):
    return detail_page(request, user, db, get_buyer(db, buyer_id))


def detail_page(request, user, db, buyer, contact_values=None, contact_errors=None):
    enquiries = db.scalars(
        select(Enquiry)
        .where(Enquiry.buyer_id == buyer.id, Enquiry.archived_at.is_(None))
        .order_by(Enquiry.received_at.desc())
    ).all()
    return render(
        request,
        "buyers/detail.html",
        user,
        SECTION,
        status_code=422 if contact_errors else 200,
        buyer=buyer,
        contacts=service.contacts(db, buyer.id),
        enquiries=enquiries,
        quotations=db.scalars(
            select(Quotation)
            .where(Quotation.buyer_id == buyer.id, Quotation.archived_at.is_(None))
            .order_by(Quotation.created_at.desc())
        ).all(),
        orders=db.scalars(
            select(SalesOrder)
            .where(SalesOrder.buyer_id == buyer.id, SalesOrder.archived_at.is_(None))
            .order_by(SalesOrder.order_date.desc())
        ).all(),
        quote_label=quotation_label,
        quote_status=display_status,
        contact_values=contact_values or {},
        contact_errors=contact_errors or {},
    )


@router.get("/{buyer_id}/edit", response_class=HTMLResponse)
def buyer_edit(
    buyer_id: uuid.UUID,
    request: Request,
    user: User = Depends(require_owner),
    db: Session = Depends(get_db),
):
    buyer = get_buyer(db, buyer_id)
    values = {f: getattr(buyer, f) for f in BuyerForm.model_fields}
    return form_page(request, user, values, {}, buyer)


@router.post("/{buyer_id}", dependencies=[Depends(verify_csrf)])
async def buyer_update(
    buyer_id: uuid.UUID,
    request: Request,
    user: User = Depends(require_owner),
    db: Session = Depends(get_db),
):
    return await _submit(request, user, db, get_buyer(db, buyer_id))


@router.post("/{buyer_id}/archive", dependencies=[Depends(verify_csrf)])
def buyer_archive(
    buyer_id: uuid.UUID,
    request: Request,
    user: User = Depends(require_owner),
    db: Session = Depends(get_db),
):
    buyer = get_buyer(db, buyer_id)
    service.archive_buyer(db, buyer, user.id)
    db.commit()
    flash(request, f"Archived {buyer.company_name}.")
    return redirect("/admin/buyers")


@router.post("/{buyer_id}/contacts", dependencies=[Depends(verify_csrf)])
async def contact_add(
    buyer_id: uuid.UUID,
    request: Request,
    user: User = Depends(require_owner),
    db: Session = Depends(get_db),
):
    buyer = get_buyer(db, buyer_id)
    model, errors, values = await parse_form(request, ContactForm)
    if model:
        service.add_contact(db, buyer, model, user.id)
        db.commit()
        flash(request, f"Added {model.name}.")
        return redirect(f"/admin/buyers/{buyer.id}#contacts")
    return detail_page(request, user, db, buyer, values, errors)


def get_contact(db: Session, buyer_id: uuid.UUID, contact_id: uuid.UUID) -> BuyerContact:
    contact = db.get(BuyerContact, contact_id)
    if contact is None or contact.buyer_id != buyer_id:
        raise HTTPException(status_code=404)
    return contact


@router.post("/{buyer_id}/contacts/{contact_id}/primary", dependencies=[Depends(verify_csrf)])
def contact_primary(
    buyer_id: uuid.UUID,
    contact_id: uuid.UUID,
    request: Request,
    user: User = Depends(require_owner),
    db: Session = Depends(get_db),
):
    contact = get_contact(db, buyer_id, contact_id)
    service.make_primary(db, contact, user.id)
    db.commit()
    flash(request, f"{contact.name} is now the primary contact.")
    return redirect(f"/admin/buyers/{buyer_id}#contacts")


@router.post("/{buyer_id}/contacts/{contact_id}/remove", dependencies=[Depends(verify_csrf)])
def contact_remove(
    buyer_id: uuid.UUID,
    contact_id: uuid.UUID,
    request: Request,
    user: User = Depends(require_owner),
    db: Session = Depends(get_db),
):
    contact = get_contact(db, buyer_id, contact_id)
    name = contact.name
    service.remove_contact(db, contact, user.id)
    db.commit()
    flash(request, f"Removed {name}.")
    return redirect(f"/admin/buyers/{buyer_id}#contacts")
