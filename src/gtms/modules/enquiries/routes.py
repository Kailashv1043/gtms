import uuid
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse
from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from gtms.auth.deps import require_owner, verify_csrf
from gtms.auth.models import User
from gtms.config import settings
from gtms.db import get_db
from gtms.modules.buyers.models import Buyer, BuyerType
from gtms.modules.buyers.service import buyer_choices
from gtms.modules.catalogue.models import Product
from gtms.modules.catalogue.service import product_choices
from gtms.modules.enquiries import service
from gtms.modules.enquiries.models import (
    Enquiry,
    EnquiryItem,
    EnquirySource,
    EnquiryStatus,
    FollowUp,
)
from gtms.modules.enquiries.rfq_import import RfqImportError, import_rfqs, website_client
from gtms.modules.enquiries.schemas import (
    EnquiryForm,
    EnquiryItemForm,
    EnquiryUpdateForm,
    FollowUpForm,
    StatusChangeForm,
)
from gtms.modules.quotations.models import Quotation
from gtms.modules.quotations.service import display_status
from gtms.modules.quotations.service import label as quotation_label
from gtms.modules.suppliers.service import offers_for_enquiry, supplier_choices
from gtms.web.forms import FormError, errors_from, form_values, parse_form, rows, validate
from gtms.web.pages import flash, paginate, redirect, render

router = APIRouter(prefix="/admin/enquiries", dependencies=[Depends(require_owner)])
SECTION = "enquiries"

SOURCE_OPTIONS = [(s.value, s.value.capitalize()) for s in EnquirySource]
TYPE_OPTIONS = [(t.value, t.value.replace("_", " ").capitalize()) for t in BuyerType]
ITEM_FIELDS = [
    "product_id",
    "description",
    "quantity",
    "unit",
    "target_price",
    "target_currency",
    "spec_notes",
]


def get_enquiry(db: Session, enquiry_id: uuid.UUID) -> Enquiry:
    enquiry = db.get(Enquiry, enquiry_id)
    if enquiry is None:
        raise HTTPException(status_code=404)
    return enquiry


@router.get("", response_class=HTMLResponse)
def enquiry_list(
    request: Request,
    q: str | None = None,
    status: str | None = None,
    followup: str | None = None,
    archived: bool = False,
    page: int = 1,
    user: User = Depends(require_owner),
    db: Session = Depends(get_db),
):
    if status not in {s.value for s in EnquiryStatus} | {"open"}:
        status = None
    today = date.today()
    overdue = followup == "overdue"
    result = paginate(
        db,
        service.search_enquiries(q, status, archived, overdue_on=today if overdue else None),
        page,
    )
    buyer_ids = [e.buyer_id for e in result.items]
    buyers = {b.id: b for b in db.scalars(select(Buyer).where(Buyer.id.in_(buyer_ids)))}
    counts = service.status_counts(db)
    overdue_count = db.scalar(
        select(func.count()).select_from(
            service.search_enquiries(None, None, False, overdue_on=today).subquery()
        )
    )
    return render(
        request,
        "enquiries/list.html",
        user,
        SECTION,
        page=result,
        buyers=buyers,
        counts=counts,
        open_count=sum(counts.get(s.value, 0) for s in service.OPEN_STATUSES),
        statuses=list(EnquiryStatus),
        current_status=status,
        overdue_filter=overdue,
        overdue_count=overdue_count or 0,
        archived=archived,
        import_configured=bool(settings.website_api_url and settings.website_api_key),
        today=today,
    )


@router.post("/import", dependencies=[Depends(verify_csrf)])
def import_from_website(
    request: Request, user: User = Depends(require_owner), db: Session = Depends(get_db)
):
    try:
        with website_client() as client:
            result = import_rfqs(db, client, actor_id=user.id)
        db.commit()
    except RfqImportError as exc:
        db.rollback()
        flash(request, str(exc), "error")
        return redirect("/admin/enquiries")
    if result.created:
        flash(
            request,
            f"Imported {len(result.created)} new request(s) from the website: "
            f"{', '.join(result.created)}.",
        )
    else:
        flash(request, "No new requests on the website.")
    for failure in result.failed:
        flash(request, f"Skipped {failure}", "error")
    return redirect("/admin/enquiries")


def form_page(request, user, db, values, errors, lines, status_code=200):
    return render(
        request,
        "enquiries/form.html",
        user,
        SECTION,
        status_code=status_code,
        values=values,
        errors=errors,
        lines=lines,
        buyer_options=buyer_choices(db),
        source_options=SOURCE_OPTIONS,
        type_options=TYPE_OPTIONS,
        product_options=product_choices(db),
    )


def parse_items(form, errors) -> tuple[list[dict], list[EnquiryItemForm]]:
    lines = rows(form, "item", ITEM_FIELDS)
    items = []
    for i, line in enumerate(lines):
        try:
            items.append(EnquiryItemForm.model_validate(line))
        except ValidationError as exc:
            errors[f"item{i}"] = next(iter(errors_from(exc).values()))
    return lines, items


@router.get("/new", response_class=HTMLResponse)
def enquiry_new(
    request: Request,
    buyer: str | None = None,
    user: User = Depends(require_owner),
    db: Session = Depends(get_db),
):
    values = {"source": "email", "buyer_id": buyer, "new_buyer_type": "domestic_exporter"}
    return form_page(request, user, db, values, {}, [{}])


@router.post("", dependencies=[Depends(verify_csrf)])
async def enquiry_create(
    request: Request, user: User = Depends(require_owner), db: Session = Depends(get_db)
):
    form = await request.form()
    values = form_values(form, EnquiryForm)
    model, errors = validate(EnquiryForm, values)
    lines, items = parse_items(form, errors)
    if not lines:
        errors[""] = "Add at least one requested item."
    if model and not errors:
        try:
            enquiry = service.create_enquiry(db, model, items, user.id)
            db.commit()
            flash(request, f"Created {enquiry.enquiry_number}.")
            return redirect(f"/admin/enquiries/{enquiry.id}")
        except FormError as exc:
            db.rollback()
            errors[exc.field] = exc.message
    return form_page(request, user, db, values, errors, lines or [{}], status_code=422)


def detail_page(request, user, db, enquiry, *, errors=None, item_values=None, status_code=200):
    return render(
        request,
        "enquiries/detail.html",
        user,
        SECTION,
        status_code=status_code,
        enquiry=enquiry,
        buyer=db.get(Buyer, enquiry.buyer_id),
        items=service.items(db, enquiry.id),
        products={p.id: p for p in db.scalars(select(Product))},
        follow_ups=service.follow_ups(db, enquiry.id),
        sourcing=offers_for_enquiry(db, enquiry.id),
        next_statuses=[
            (s.value, s.value.replace("_", " ").capitalize())
            for s in service.allowed_next(EnquiryStatus(enquiry.status))
        ],
        is_open=service.is_open(enquiry),
        supplier_options=supplier_choices(db),
        product_options=product_choices(db),
        errors=errors or {},
        item_values=item_values or {},
        today=date.today(),
        quotations=db.scalars(
            select(Quotation)
            .where(Quotation.enquiry_id == enquiry.id, Quotation.archived_at.is_(None))
            .order_by(Quotation.quote_number, Quotation.revision.desc())
        ).all(),
        quote_label=quotation_label,
        quote_status=display_status,
    )


@router.get("/{enquiry_id}", response_class=HTMLResponse)
def enquiry_detail(
    enquiry_id: uuid.UUID,
    request: Request,
    user: User = Depends(require_owner),
    db: Session = Depends(get_db),
):
    return detail_page(request, user, db, get_enquiry(db, enquiry_id))


@router.get("/{enquiry_id}/record-offer")
def record_offer(enquiry_id: uuid.UUID, supplier: uuid.UUID, db: Session = Depends(get_db)):
    """The sourcing panel's supplier picker submits here (a GET form can't put the
    supplier into the path), and we forward to that supplier's offer form."""
    enquiry = get_enquiry(db, enquiry_id)
    return redirect(f"/admin/suppliers/{supplier}/offers/new?enquiry={enquiry.id}")


@router.get("/{enquiry_id}/edit", response_class=HTMLResponse)
def enquiry_edit(
    enquiry_id: uuid.UUID,
    request: Request,
    user: User = Depends(require_owner),
    db: Session = Depends(get_db),
):
    enquiry = get_enquiry(db, enquiry_id)
    values = {f: getattr(enquiry, f) for f in EnquiryUpdateForm.model_fields}
    return render(
        request,
        "enquiries/edit.html",
        user,
        SECTION,
        enquiry=enquiry,
        values=values,
        errors={},
        source_options=SOURCE_OPTIONS,
    )


@router.post("/{enquiry_id}", dependencies=[Depends(verify_csrf)])
async def enquiry_update(
    enquiry_id: uuid.UUID,
    request: Request,
    user: User = Depends(require_owner),
    db: Session = Depends(get_db),
):
    enquiry = get_enquiry(db, enquiry_id)
    model, errors, values = await parse_form(request, EnquiryUpdateForm)
    if model:
        service.update_enquiry(db, enquiry, model, user.id)
        db.commit()
        flash(request, "Enquiry updated.")
        return redirect(f"/admin/enquiries/{enquiry.id}")
    return render(
        request,
        "enquiries/edit.html",
        user,
        SECTION,
        status_code=422,
        enquiry=enquiry,
        values=values,
        errors=errors,
        source_options=SOURCE_OPTIONS,
    )


@router.post("/{enquiry_id}/status", dependencies=[Depends(verify_csrf)])
async def enquiry_status(
    enquiry_id: uuid.UUID,
    request: Request,
    user: User = Depends(require_owner),
    db: Session = Depends(get_db),
):
    enquiry = get_enquiry(db, enquiry_id)
    model, errors, _ = await parse_form(request, StatusChangeForm)
    if model:
        try:
            service.change_status(db, enquiry, model, user.id)
            db.commit()
            flash(request, f"Status changed to {model.status.value.replace('_', ' ')}.")
            return redirect(f"/admin/enquiries/{enquiry.id}")
        except FormError as exc:
            db.rollback()
            errors[exc.field] = exc.message
    return detail_page(request, user, db, enquiry, errors=errors, status_code=422)


@router.post("/{enquiry_id}/items", dependencies=[Depends(verify_csrf)])
async def item_add(
    enquiry_id: uuid.UUID,
    request: Request,
    user: User = Depends(require_owner),
    db: Session = Depends(get_db),
):
    enquiry = get_enquiry(db, enquiry_id)
    model, errors, values = await parse_form(request, EnquiryItemForm)
    if model:
        try:
            service.add_item(db, enquiry, model, user.id)
            db.commit()
            flash(request, "Item added.")
            return redirect(f"/admin/enquiries/{enquiry.id}#items")
        except FormError as exc:
            db.rollback()
            errors[exc.field or "item"] = exc.message
    errors.setdefault("item", next(iter(errors.values())))
    return detail_page(
        request, user, db, enquiry, errors=errors, item_values=values, status_code=422
    )


@router.post("/{enquiry_id}/items/{item_id}/remove", dependencies=[Depends(verify_csrf)])
def item_remove(
    enquiry_id: uuid.UUID,
    item_id: uuid.UUID,
    request: Request,
    user: User = Depends(require_owner),
    db: Session = Depends(get_db),
):
    enquiry = get_enquiry(db, enquiry_id)
    item = db.get(EnquiryItem, item_id)
    if item is None or item.enquiry_id != enquiry.id:
        raise HTTPException(status_code=404)
    try:
        service.remove_item(db, enquiry, item, user.id)
        db.commit()
        flash(request, "Item removed.")
    except FormError as exc:
        db.rollback()
        flash(request, exc.message, "error")
    return redirect(f"/admin/enquiries/{enquiry.id}#items")


@router.post("/{enquiry_id}/follow-ups", dependencies=[Depends(verify_csrf)])
async def follow_up_add(
    enquiry_id: uuid.UUID,
    request: Request,
    user: User = Depends(require_owner),
    db: Session = Depends(get_db),
):
    enquiry = get_enquiry(db, enquiry_id)
    model, errors, _ = await parse_form(request, FollowUpForm)
    if model:
        service.add_follow_up(db, enquiry, model, user.id)
        db.commit()
        flash(request, f"Follow-up set for {model.due_on:%d %b %Y}.")
    else:
        flash(request, "Choose a date for the follow-up.", "error")
    return redirect(f"/admin/enquiries/{enquiry.id}#follow-ups")


@router.post(
    "/{enquiry_id}/follow-ups/{follow_up_id}/{action}", dependencies=[Depends(verify_csrf)]
)
def follow_up_close(
    enquiry_id: uuid.UUID,
    follow_up_id: uuid.UUID,
    action: str,
    request: Request,
    user: User = Depends(require_owner),
    db: Session = Depends(get_db),
):
    if action not in ("done", "cancel"):
        raise HTTPException(status_code=404)
    enquiry = get_enquiry(db, enquiry_id)
    follow_up = db.get(FollowUp, follow_up_id)
    if follow_up is None or follow_up.entity_id != enquiry.id:
        raise HTTPException(status_code=404)
    service.close_follow_up(db, enquiry, follow_up, action == "done", user.id)
    db.commit()
    flash(request, "Follow-up marked done." if action == "done" else "Follow-up cancelled.")
    return redirect(f"/admin/enquiries/{enquiry.id}#follow-ups")


@router.post("/{enquiry_id}/archive", dependencies=[Depends(verify_csrf)])
def enquiry_archive(
    enquiry_id: uuid.UUID,
    request: Request,
    user: User = Depends(require_owner),
    db: Session = Depends(get_db),
):
    enquiry = get_enquiry(db, enquiry_id)
    service.archive_enquiry(db, enquiry, user.id)
    db.commit()
    flash(request, f"Archived {enquiry.enquiry_number}.")
    return redirect("/admin/enquiries")
