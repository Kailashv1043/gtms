import uuid
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse, Response
from pydantic import ValidationError
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from gtms.auth.deps import require_owner, verify_csrf
from gtms.auth.models import User
from gtms.db import get_db
from gtms.modules.buyers.models import Buyer, BuyerContact
from gtms.modules.buyers.service import buyer_choices
from gtms.modules.catalogue.service import product_choices
from gtms.modules.enquiries.models import Enquiry
from gtms.modules.orders import service as orders
from gtms.modules.orders.schemas import AcceptForm
from gtms.modules.quotations import service
from gtms.modules.quotations.costing import COMPONENTS
from gtms.modules.quotations.models import Quotation, QuotationStatus
from gtms.modules.quotations.pdf import QuotationDocument, build_pdf
from gtms.modules.quotations.schemas import (
    LINE_FIELDS,
    QuotationHeaderForm,
    QuoteLineForm,
    RejectForm,
)
from gtms.modules.settings.models import Incoterm
from gtms.modules.settings.service import get_company, missing_details
from gtms.modules.suppliers.models import Supplier, SupplierQuotation, SupplierQuotationItem
from gtms.web.forms import FormError, errors_from, form_values, parse_form, rows, validate
from gtms.web.pages import flash, paginate, redirect, render

router = APIRouter(prefix="/admin/quotations", dependencies=[Depends(require_owner)])
SECTION = "quotations"
STATUS_FILTERS = ["draft", "sent", "expired", "accepted", "rejected", "superseded"]


def get_quotation(db: Session, quotation_id: uuid.UUID) -> Quotation:
    quotation = db.get(Quotation, quotation_id)
    if quotation is None:
        raise HTTPException(status_code=404)
    return quotation


@router.get("", response_class=HTMLResponse)
def quotation_list(
    request: Request,
    q: str | None = None,
    status: str | None = None,
    archived: bool = False,
    page: int = 1,
    user: User = Depends(require_owner),
    db: Session = Depends(get_db),
):
    if status not in STATUS_FILTERS:
        status = None
    result = paginate(db, service.search_quotations(q, status, archived), page)
    buyer_ids = [x.buyer_id for x in result.items]
    balance = {
        key: db.scalar(
            select(func.count()).select_from(service.search_quotations(None, key, False).subquery())
        )
        or 0
        for key in ("draft", "sent", "expired", "accepted")
    }
    return render(
        request,
        "quotations/list.html",
        user,
        SECTION,
        page=result,
        buyers={b.id: b for b in db.scalars(select(Buyer).where(Buyer.id.in_(buyer_ids)))},
        status_filters=STATUS_FILTERS,
        current_status=status,
        balance=balance,
        archived=archived,
        label=service.label,
        display_status=service.display_status,
    )


# --- Costing sheet -----------------------------------------------------------------------


def offer_options(db: Session, enquiry_id, lines: list[dict]) -> list[tuple[str, str]]:
    """Supplier offer lines relevant to this quotation: those recorded against the
    enquiry, plus any for the products on its lines. Labelled for the picker."""
    product_ids = {line.get("product_id") for line in lines if line.get("product_id")}
    conditions = []
    if enquiry_id:
        conditions.append(SupplierQuotation.enquiry_id == enquiry_id)
    if product_ids:
        conditions.append(SupplierQuotationItem.product_id.in_(product_ids))
    if not conditions:
        return []
    found = db.execute(
        select(SupplierQuotationItem, SupplierQuotation, Supplier)
        .join(
            SupplierQuotation, SupplierQuotation.id == SupplierQuotationItem.supplier_quotation_id
        )
        .join(Supplier, Supplier.id == SupplierQuotation.supplier_id)
        .where(SupplierQuotation.archived_at.is_(None), or_(*conditions))
        .order_by(SupplierQuotationItem.description, SupplierQuotationItem.unit_price)
    ).all()
    today = date.today()
    options = []
    for item, offer, supplier in found:
        expired = offer.valid_until is not None and offer.valid_until < today
        options.append(
            (
                str(item.id),
                f"{item.description} · {supplier.company_name} · {offer.currency} "
                f"{item.unit_price:,.2f}/{item.unit}" + (" · expired" if expired else ""),
            )
        )
    return options


def form_page(
    request,
    user,
    db,
    *,
    values,
    lines,
    errors,
    quotation=None,
    buyer=None,
    enquiry=None,
    status_code=200,
):
    incoterms = db.scalars(select(Incoterm).where(Incoterm.is_active).order_by(Incoterm.code))
    return render(
        request,
        "quotations/form.html",
        user,
        SECTION,
        status_code=status_code,
        quotation=quotation,
        buyer=buyer,
        enquiry=enquiry,
        values=values,
        lines=lines,
        errors=errors,
        label=service.label,
        components=COMPONENTS,
        product_options=product_choices(db),
        offer_options=offer_options(db, enquiry.id if enquiry else None, lines),
        incoterm_options=[(t.code, f"{t.code} – {t.name}") for t in incoterms],
        buyer_options=buyer_choices(db) if quotation is None and buyer is None else [],
    )


@router.get("/new", response_class=HTMLResponse)
def quotation_new(
    request: Request,
    enquiry: str | None = None,
    buyer: str | None = None,
    user: User = Depends(require_owner),
    db: Session = Depends(get_db),
):
    enquiry_obj = db.get(Enquiry, uuid.UUID(enquiry)) if enquiry else None
    buyer_obj = None
    if enquiry_obj:
        buyer_obj = db.get(Buyer, enquiry_obj.buyer_id)
        lines = service.lines_from_enquiry(db, enquiry_obj)
    else:
        buyer_obj = db.get(Buyer, uuid.UUID(buyer)) if buyer else None
        lines = [{}]
    values = {"currency": buyer_obj.preferred_currency if buyer_obj else "INR"}
    return form_page(
        request,
        user,
        db,
        values=values,
        lines=lines or [{}],
        errors={},
        buyer=buyer_obj,
        enquiry=enquiry_obj,
    )


def parse_sheet(form) -> tuple[dict, list[dict], dict, QuotationHeaderForm | None, list]:
    values = form_values(form, QuotationHeaderForm)
    header, errors = validate(QuotationHeaderForm, values)
    lines = rows(form, "line", LINE_FIELDS)
    parsed = []
    for i, line in enumerate(lines):
        try:
            parsed.append(QuoteLineForm.model_validate(line))
        except ValidationError as exc:
            errors[f"line{i}"] = next(iter(errors_from(exc).values()))
    if not lines:
        errors[""] = "Add at least one line."
    return values, lines, errors, header, parsed


@router.post("", dependencies=[Depends(verify_csrf)])
async def quotation_create(
    request: Request, user: User = Depends(require_owner), db: Session = Depends(get_db)
):
    form = await request.form()
    values, lines, errors, header, parsed = parse_sheet(form)
    enquiry_id = form.get("enquiry_id") or None
    buyer_id = form.get("buyer_id") or None
    enquiry = db.get(Enquiry, uuid.UUID(enquiry_id)) if enquiry_id else None
    if enquiry:
        buyer_id = str(enquiry.buyer_id)
    buyer = db.get(Buyer, uuid.UUID(buyer_id)) if buyer_id else None
    if buyer is None:
        errors["buyer_id"] = "Choose a buyer."
    if header and not errors:
        try:
            quotation = service.save_draft(
                db,
                header,
                parsed,
                user.id,
                buyer_id=buyer.id,
                enquiry_id=enquiry.id if enquiry else None,
            )
            db.commit()
            flash(request, f"Draft {service.label(quotation)} saved.")
            return redirect(f"/admin/quotations/{quotation.id}")
        except FormError as exc:
            db.rollback()
            errors[exc.field] = exc.message
    return form_page(
        request,
        user,
        db,
        values=values,
        lines=lines or [{}],
        errors=errors,
        buyer=buyer,
        enquiry=enquiry,
        status_code=422,
    )


# --- Detail and lifecycle ----------------------------------------------------------------


def document_for(db: Session, quotation: Quotation) -> QuotationDocument:
    company = get_company(db)
    missing = missing_details(company)
    draft_reason = None
    if quotation.status == QuotationStatus.DRAFT:
        draft_reason = "not yet sent; prices may change"
    elif missing:
        draft_reason = "company details not confirmed (" + ", ".join(missing) + ")"
    enquiry = db.get(Enquiry, quotation.enquiry_id) if quotation.enquiry_id else None
    contact = db.scalar(
        select(BuyerContact)
        .where(BuyerContact.buyer_id == quotation.buyer_id)
        .order_by(BuyerContact.is_primary.desc(), BuyerContact.created_at)
        .limit(1)
    )
    return QuotationDocument(
        quotation=quotation,
        label=service.label(quotation),
        items=service.items(db, quotation.id),
        buyer=db.get(Buyer, quotation.buyer_id),
        contact=contact,
        company=company,
        delivery_point=enquiry.delivery_point if enquiry else None,
        draft_reason=draft_reason,
    )


@router.get("/{quotation_id}", response_class=HTMLResponse)
def quotation_detail(
    quotation_id: uuid.UUID,
    request: Request,
    user: User = Depends(require_owner),
    db: Session = Depends(get_db),
):
    return detail_page(request, user, db, get_quotation(db, quotation_id))


def detail_page(request, user, db, quotation, errors=None, status_code=200):
    latest = (
        service.latest_revision(db, quotation.quote_number) if not quotation.archived_at else None
    )
    return render(
        request,
        "quotations/detail.html",
        user,
        SECTION,
        status_code=status_code,
        quotation=quotation,
        label=service.label,
        status=service.display_status(quotation),
        is_latest=latest is not None and latest.id == quotation.id,
        items=service.items(db, quotation.id),
        buyer=db.get(Buyer, quotation.buyer_id),
        enquiry=db.get(Enquiry, quotation.enquiry_id) if quotation.enquiry_id else None,
        revisions=service.revisions(db, quotation.quote_number),
        order=orders.order_for_quotation(db, quotation.id),
        missing=missing_details(get_company(db)),
        errors=errors or {},
        today=date.today(),
    )


@router.get("/{quotation_id}/edit", response_class=HTMLResponse)
def quotation_edit(
    quotation_id: uuid.UUID,
    request: Request,
    user: User = Depends(require_owner),
    db: Session = Depends(get_db),
):
    quotation = get_quotation(db, quotation_id)
    if quotation.status != QuotationStatus.DRAFT:
        flash(request, "Only drafts can be edited. Revise the quotation instead.", "error")
        return redirect(f"/admin/quotations/{quotation.id}")
    return form_page(
        request,
        user,
        db,
        values=service.header_values(quotation),
        lines=service.lines_from_quotation(db, quotation) or [{}],
        errors={},
        quotation=quotation,
        buyer=db.get(Buyer, quotation.buyer_id),
        enquiry=db.get(Enquiry, quotation.enquiry_id) if quotation.enquiry_id else None,
    )


@router.post("/{quotation_id}", dependencies=[Depends(verify_csrf)])
async def quotation_update(
    quotation_id: uuid.UUID,
    request: Request,
    user: User = Depends(require_owner),
    db: Session = Depends(get_db),
):
    quotation = get_quotation(db, quotation_id)
    values, lines, errors, header, parsed = parse_sheet(await request.form())
    if header and not errors:
        try:
            service.save_draft(db, header, parsed, user.id, quotation=quotation)
            db.commit()
            flash(request, "Draft saved and recalculated.")
            return redirect(f"/admin/quotations/{quotation.id}")
        except FormError as exc:
            db.rollback()
            errors[exc.field] = exc.message
    return form_page(
        request,
        user,
        db,
        values=values,
        lines=lines or [{}],
        errors=errors,
        quotation=quotation,
        buyer=db.get(Buyer, quotation.buyer_id),
        enquiry=db.get(Enquiry, quotation.enquiry_id) if quotation.enquiry_id else None,
        status_code=422,
    )


def _action(request, db, quotation, fn, success: str):
    try:
        result = fn()
        db.commit()
        flash(request, success)
        return result
    except FormError as exc:
        db.rollback()
        flash(request, exc.message, "error")
        return None


@router.post("/{quotation_id}/send", dependencies=[Depends(verify_csrf)])
def quotation_send(
    quotation_id: uuid.UUID,
    request: Request,
    user: User = Depends(require_owner),
    db: Session = Depends(get_db),
):
    quotation = get_quotation(db, quotation_id)
    _action(
        request,
        db,
        quotation,
        lambda: service.send(db, quotation, user.id),
        f"{service.label(quotation)} marked as sent. Download the PDF to send it to the buyer.",
    )
    return redirect(f"/admin/quotations/{quotation.id}")


@router.post("/{quotation_id}/revise", dependencies=[Depends(verify_csrf)])
def quotation_revise(
    quotation_id: uuid.UUID,
    request: Request,
    user: User = Depends(require_owner),
    db: Session = Depends(get_db),
):
    quotation = get_quotation(db, quotation_id)
    new = _action(
        request,
        db,
        quotation,
        lambda: service.revise(db, quotation, user.id),
        "New draft revision created.",
    )
    return redirect(
        f"/admin/quotations/{new.id}/edit" if new else f"/admin/quotations/{quotation.id}"
    )


@router.post("/{quotation_id}/reject", dependencies=[Depends(verify_csrf)])
async def quotation_reject(
    quotation_id: uuid.UUID,
    request: Request,
    user: User = Depends(require_owner),
    db: Session = Depends(get_db),
):
    quotation = get_quotation(db, quotation_id)
    form, _, _ = await parse_form(request, RejectForm)
    reason = form.reason if form else None
    _action(
        request,
        db,
        quotation,
        lambda: service.reject(db, quotation, reason, user.id),
        "Marked as rejected by the buyer.",
    )
    return redirect(f"/admin/quotations/{quotation.id}")


@router.post("/{quotation_id}/discard", dependencies=[Depends(verify_csrf)])
def quotation_discard(
    quotation_id: uuid.UUID,
    request: Request,
    user: User = Depends(require_owner),
    db: Session = Depends(get_db),
):
    quotation = get_quotation(db, quotation_id)
    done = _action(
        request,
        db,
        quotation,
        lambda: service.delete_draft(db, quotation, user.id) or True,
        "Draft discarded.",
    )
    if done and quotation.supersedes_id:
        return redirect(f"/admin/quotations/{quotation.supersedes_id}")
    return redirect("/admin/quotations" if done else f"/admin/quotations/{quotation.id}")


@router.post("/{quotation_id}/accept", dependencies=[Depends(verify_csrf)])
async def quotation_accept(
    quotation_id: uuid.UUID,
    request: Request,
    user: User = Depends(require_owner),
    db: Session = Depends(get_db),
):
    model, errors, _ = await parse_form(request, AcceptForm)
    if model is None:
        flash(request, next(iter(errors.values())), "error")
        return redirect(f"/admin/quotations/{quotation_id}")
    try:
        order = orders.convert_quotation(db, quotation_id, model, user.id)
        db.commit()
    except FormError as exc:
        db.rollback()
        flash(request, exc.message, "error")
        return redirect(f"/admin/quotations/{quotation_id}")
    flash(request, f"Accepted. Sales order {order.order_number} created.")
    return redirect(f"/admin/sales-orders/{order.id}")


@router.get("/{quotation_id}/pdf")
def quotation_pdf(
    quotation_id: uuid.UUID,
    user: User = Depends(require_owner),
    db: Session = Depends(get_db),
):
    quotation = get_quotation(db, quotation_id)
    data = build_pdf(document_for(db, quotation))
    name = service.label(quotation).replace(" ", "-")
    return Response(
        data,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="Quotation-{name}.pdf"'},
    )
