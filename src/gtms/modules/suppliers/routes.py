import uuid
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from gtms.auth.deps import require_owner, verify_csrf
from gtms.auth.models import User
from gtms.db import get_db
from gtms.modules.catalogue.models import Product
from gtms.modules.catalogue.service import product_choices
from gtms.modules.enquiries.models import Enquiry, EnquiryItem
from gtms.modules.suppliers import service
from gtms.modules.suppliers.models import (
    ProductSupplier,
    Supplier,
    SupplierQuotation,
    SupplierQuotationStatus,
    SupplierStatus,
)
from gtms.modules.suppliers.schemas import (
    ProductLinkForm,
    QuotationStatusForm,
    SupplierForm,
    SupplierQuotationForm,
    SupplierQuoteItemForm,
)
from gtms.web.forms import FormError, errors_from, form_values, parse_form, rows, validate
from gtms.web.pages import flash, paginate, redirect, render

router = APIRouter(prefix="/admin/suppliers", dependencies=[Depends(require_owner)])
SECTION = "suppliers"

STATUS_OPTIONS = [(s.value, s.value.replace("_", " ").capitalize()) for s in SupplierStatus]
QUOTE_STATUS_OPTIONS = [(s.value, s.value.capitalize()) for s in SupplierQuotationStatus]
ITEM_FIELDS = [
    "product_id",
    "enquiry_item_id",
    "description",
    "quantity",
    "unit",
    "unit_price",
    "moq",
    "available_quantity",
    "lead_time_days",
]


def get_supplier(db: Session, supplier_id: uuid.UUID) -> Supplier:
    supplier = db.get(Supplier, supplier_id)
    if supplier is None:
        raise HTTPException(status_code=404)
    return supplier


def get_quotation(db: Session, quotation_id: uuid.UUID) -> SupplierQuotation:
    quotation = db.get(SupplierQuotation, quotation_id)
    if quotation is None:
        raise HTTPException(status_code=404)
    return quotation


@router.get("", response_class=HTMLResponse)
def supplier_list(
    request: Request,
    q: str | None = None,
    status: str | None = None,
    archived: bool = False,
    page: int = 1,
    user: User = Depends(require_owner),
    db: Session = Depends(get_db),
):
    if status not in {s.value for s in SupplierStatus}:
        status = None
    result = paginate(db, service.search_suppliers(q, status, archived), page)
    return render(
        request,
        "suppliers/list.html",
        user,
        SECTION,
        page=result,
        status_options=STATUS_OPTIONS,
        archived=archived,
    )


def form_page(request, user, values, errors, supplier=None, status_code=200):
    return render(
        request,
        "suppliers/form.html",
        user,
        SECTION,
        status_code=status_code,
        supplier=supplier,
        values=values,
        errors=errors,
        status_options=STATUS_OPTIONS,
    )


@router.get("/new", response_class=HTMLResponse)
def supplier_new(request: Request, user: User = Depends(require_owner)):
    return form_page(request, user, {"country": "India", "status": "prospect"}, {})


async def _submit(request, user, db, supplier=None):
    model, errors, values = await parse_form(request, SupplierForm)
    if model:
        try:
            saved = service.save_supplier(db, model, user.id, supplier)
            db.commit()
            flash(request, f"Saved {saved.company_name}.")
            return redirect(f"/admin/suppliers/{saved.id}")
        except FormError as exc:
            db.rollback()
            errors[exc.field] = exc.message
    return form_page(request, user, values, errors, supplier, status_code=422)


@router.post("", dependencies=[Depends(verify_csrf)])
async def supplier_create(
    request: Request, user: User = Depends(require_owner), db: Session = Depends(get_db)
):
    return await _submit(request, user, db)


@router.get("/compare", response_class=HTMLResponse)
def compare(
    request: Request,
    product: str | None = None,
    user: User = Depends(require_owner),
    db: Session = Depends(get_db),
):
    selected = None
    offers = {}
    if product:
        try:
            selected = db.get(Product, uuid.UUID(product))
        except ValueError:
            selected = None
        if selected:
            offers = service.offers_for_product(db, selected.id)
    return render(
        request,
        "suppliers/compare.html",
        user,
        SECTION,
        product=selected,
        offers=offers,
        product_options=product_choices(db),
    )


# --- Supplier offers (quotations) -------------------------------------------------


@router.get("/offers/{quotation_id}", response_class=HTMLResponse)
def offer_detail(
    quotation_id: uuid.UUID,
    request: Request,
    user: User = Depends(require_owner),
    db: Session = Depends(get_db),
):
    quotation = get_quotation(db, quotation_id)
    return render(
        request,
        "suppliers/offer_detail.html",
        user,
        SECTION,
        quotation=quotation,
        supplier=db.get(Supplier, quotation.supplier_id),
        enquiry=db.get(Enquiry, quotation.enquiry_id) if quotation.enquiry_id else None,
        items=service.quotation_items(db, quotation.id),
        products={p.id: p for p in db.scalars(select(Product))},
        status_options=QUOTE_STATUS_OPTIONS,
        today=date.today(),
    )


@router.post("/offers/{quotation_id}/status", dependencies=[Depends(verify_csrf)])
async def offer_status(
    quotation_id: uuid.UUID,
    request: Request,
    user: User = Depends(require_owner),
    db: Session = Depends(get_db),
):
    quotation = get_quotation(db, quotation_id)
    model, errors, _ = await parse_form(request, QuotationStatusForm)
    if model:
        service.update_quotation_status(db, quotation, model, user.id)
        db.commit()
        flash(request, "Offer updated.")
    else:
        flash(request, next(iter(errors.values())), "error")
    return redirect(f"/admin/suppliers/offers/{quotation.id}")


def enquiry_choices(db: Session) -> list[tuple[str, str]]:
    open_statuses = ("new", "under_review", "supplier_sourcing", "quotation_sent", "negotiation")
    enquiries = db.scalars(
        select(Enquiry)
        .where(Enquiry.archived_at.is_(None), Enquiry.status.in_(open_statuses))
        .order_by(Enquiry.received_at.desc())
    )
    return [(str(e.id), e.enquiry_number) for e in enquiries]


def offer_form_page(request, user, db, supplier, values, errors, lines, status_code=200):
    enquiry_items = []
    if values.get("enquiry_id"):
        enquiry_items = list(
            db.scalars(
                select(EnquiryItem)
                .where(EnquiryItem.enquiry_id == values["enquiry_id"])
                .order_by(EnquiryItem.sort_order)
            )
        )
    return render(
        request,
        "suppliers/offer_form.html",
        user,
        SECTION,
        status_code=status_code,
        supplier=supplier,
        values=values,
        errors=errors,
        lines=lines,
        product_options=product_choices(db),
        enquiry_options=enquiry_choices(db),
        enquiry_item_options=[(str(i.id), i.description) for i in enquiry_items],
    )


@router.get("/{supplier_id}/offers/new", response_class=HTMLResponse)
def offer_new(
    supplier_id: uuid.UUID,
    request: Request,
    enquiry: str | None = None,
    user: User = Depends(require_owner),
    db: Session = Depends(get_db),
):
    supplier = get_supplier(db, supplier_id)
    values = {"received_on": date.today().isoformat(), "currency": "INR"}
    lines = [{}]
    if enquiry:
        try:
            enquiry_obj = db.get(Enquiry, uuid.UUID(enquiry))
        except ValueError:
            enquiry_obj = None
        if enquiry_obj:
            values["enquiry_id"] = str(enquiry_obj.id)
            lines = [
                {
                    "product_id": str(i.product_id) if i.product_id else None,
                    "enquiry_item_id": str(i.id),
                    "description": i.description,
                    "quantity": i.quantity,
                    "unit": i.unit,
                }
                for i in db.scalars(
                    select(EnquiryItem)
                    .where(EnquiryItem.enquiry_id == enquiry_obj.id)
                    .order_by(EnquiryItem.sort_order)
                )
            ] or [{}]
    return offer_form_page(request, user, db, supplier, values, {}, lines)


@router.post("/{supplier_id}/offers", dependencies=[Depends(verify_csrf)])
async def offer_create(
    supplier_id: uuid.UUID,
    request: Request,
    user: User = Depends(require_owner),
    db: Session = Depends(get_db),
):
    supplier = get_supplier(db, supplier_id)
    form = await request.form()
    values = form_values(form, SupplierQuotationForm)
    model, errors = validate(SupplierQuotationForm, values)
    lines = rows(form, "item", ITEM_FIELDS)
    items = []
    for i, line in enumerate(lines):
        try:
            items.append(SupplierQuoteItemForm.model_validate(line))
        except ValidationError as exc:
            errors.update(errors_from(exc, prefix=f"item{i}."))
            errors.setdefault(f"item{i}", next(iter(errors_from(exc).values())))
    if not lines:
        errors[""] = "Add at least one line."
    if model and not errors:
        try:
            quotation = service.create_quotation(db, supplier, model, items, user.id)
            db.commit()
            flash(request, "Offer recorded.")
            return redirect(f"/admin/suppliers/offers/{quotation.id}")
        except FormError as exc:
            db.rollback()
            errors[exc.field] = exc.message
    return offer_form_page(
        request, user, db, supplier, values, errors, lines or [{}], status_code=422
    )


# --- Supplier detail ----------------------------------------------------------------


def detail_page(request, user, db, supplier, link_values=None, link_errors=None):
    return render(
        request,
        "suppliers/detail.html",
        user,
        SECTION,
        status_code=422 if link_errors else 200,
        supplier=supplier,
        links=service.product_links_for_supplier(db, supplier.id),
        quotations=service.quotations_for_supplier(db, supplier.id),
        product_options=product_choices(db),
        link_values=link_values or {"currency": "INR"},
        link_errors=link_errors or {},
        today=date.today(),
    )


@router.get("/{supplier_id}", response_class=HTMLResponse)
def supplier_detail(
    supplier_id: uuid.UUID,
    request: Request,
    user: User = Depends(require_owner),
    db: Session = Depends(get_db),
):
    return detail_page(request, user, db, get_supplier(db, supplier_id))


@router.get("/{supplier_id}/edit", response_class=HTMLResponse)
def supplier_edit(
    supplier_id: uuid.UUID,
    request: Request,
    user: User = Depends(require_owner),
    db: Session = Depends(get_db),
):
    supplier = get_supplier(db, supplier_id)
    values = {f: getattr(supplier, f) for f in SupplierForm.model_fields}
    return form_page(request, user, values, {}, supplier)


@router.post("/{supplier_id}", dependencies=[Depends(verify_csrf)])
async def supplier_update(
    supplier_id: uuid.UUID,
    request: Request,
    user: User = Depends(require_owner),
    db: Session = Depends(get_db),
):
    return await _submit(request, user, db, get_supplier(db, supplier_id))


@router.post("/{supplier_id}/archive", dependencies=[Depends(verify_csrf)])
def supplier_archive(
    supplier_id: uuid.UUID,
    request: Request,
    user: User = Depends(require_owner),
    db: Session = Depends(get_db),
):
    supplier = get_supplier(db, supplier_id)
    service.archive_supplier(db, supplier, user.id)
    db.commit()
    flash(request, f"Archived {supplier.company_name}.")
    return redirect("/admin/suppliers")


@router.post("/{supplier_id}/products", dependencies=[Depends(verify_csrf)])
async def link_save(
    supplier_id: uuid.UUID,
    request: Request,
    user: User = Depends(require_owner),
    db: Session = Depends(get_db),
):
    supplier = get_supplier(db, supplier_id)
    model, errors, values = await parse_form(request, ProductLinkForm)
    if model:
        try:
            service.save_product_link(db, supplier, model, user.id)
            db.commit()
            flash(request, "Product terms saved.")
            return redirect(f"/admin/suppliers/{supplier.id}#products")
        except FormError as exc:
            db.rollback()
            errors[exc.field] = exc.message
    return detail_page(request, user, db, supplier, values, errors)


@router.post("/{supplier_id}/products/{link_id}/remove", dependencies=[Depends(verify_csrf)])
def link_remove(
    supplier_id: uuid.UUID,
    link_id: uuid.UUID,
    request: Request,
    user: User = Depends(require_owner),
    db: Session = Depends(get_db),
):
    link = db.get(ProductSupplier, link_id)
    if link is None or link.supplier_id != supplier_id:
        raise HTTPException(status_code=404)
    service.remove_product_link(db, link, user.id)
    db.commit()
    flash(request, "Product removed from this supplier.")
    return redirect(f"/admin/suppliers/{supplier_id}#products")
