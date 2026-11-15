import uuid

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from gtms.auth.deps import require_owner, verify_csrf
from gtms.auth.models import User
from gtms.db import get_db
from gtms.modules.catalogue import service
from gtms.modules.catalogue.models import Category, Product
from gtms.modules.catalogue.schemas import CategoryForm, ProductForm, SpecRow
from gtms.modules.suppliers.service import offers_for_product, supplier_links_for_product
from gtms.web.forms import FormError, errors_from, form_values, rows, validate
from gtms.web.pages import flash, paginate, redirect, render

router = APIRouter(prefix="/admin/products", dependencies=[Depends(require_owner)])
SECTION = "products"


def get_product(db: Session, product_id: uuid.UUID) -> Product:
    product = db.get(Product, product_id)
    if product is None:
        raise HTTPException(status_code=404)
    return product


def get_category(db: Session, category_id: uuid.UUID) -> Category:
    category = db.get(Category, category_id)
    if category is None:
        raise HTTPException(status_code=404)
    return category


# --- Products -----------------------------------------------------------------


@router.get("", response_class=HTMLResponse)
def product_list(
    request: Request,
    q: str | None = None,
    category: str | None = None,
    archived: bool = False,
    page: int = 1,
    user: User = Depends(require_owner),
    db: Session = Depends(get_db),
):
    category_id = uuid.UUID(category) if category else None
    result = paginate(db, service.search_products(q, category_id, archived), page)
    categories = {c.id: c for c in db.scalars(select(Category))}
    return render(
        request,
        "catalogue/product_list.html",
        user,
        SECTION,
        page=result,
        categories=categories,
        category_options=service.category_choices(db),
        archived=archived,
    )


def product_form_page(request, user, db, values, errors, specs, product=None, status_code=200):
    return render(
        request,
        "catalogue/product_form.html",
        user,
        SECTION,
        status_code=status_code,
        product=product,
        values=values,
        errors=errors,
        specs=specs,
        category_options=service.category_choices(db),
    )


@router.get("/new", response_class=HTMLResponse)
def product_new(
    request: Request, user: User = Depends(require_owner), db: Session = Depends(get_db)
):
    values = {"unit": "kg", "is_active": True}
    return product_form_page(request, user, db, values, {}, [{"label": "", "value": ""}])


async def _submit_product(request, user, db, product=None):
    form = await request.form()
    values = form_values(form, ProductForm)
    model, errors = validate(ProductForm, values)
    spec_rows = rows(form, "spec", ["label", "value"])
    specs = []
    for i, row in enumerate(spec_rows):
        try:
            specs.append(SpecRow.model_validate(row))
        except ValidationError as exc:
            errors.update(errors_from(exc, prefix=f"spec{i}."))
    if model and not errors:
        try:
            saved = service.save_product(db, model, specs, user.id, product)
            db.commit()
            flash(request, f"Saved {saved.name}.")
            return redirect(f"/admin/products/{saved.id}")
        except FormError as exc:
            db.rollback()
            errors[exc.field] = exc.message
    return product_form_page(
        request, user, db, values, errors, spec_rows or [{}], product, status_code=422
    )


@router.post("", dependencies=[Depends(verify_csrf)])
async def product_create(
    request: Request, user: User = Depends(require_owner), db: Session = Depends(get_db)
):
    return await _submit_product(request, user, db)


@router.get("/categories", response_class=HTMLResponse)
def category_list(
    request: Request, user: User = Depends(require_owner), db: Session = Depends(get_db)
):
    return render(
        request,
        "catalogue/category_list.html",
        user,
        SECTION,
        choices=service.category_choices(db),
        categories={str(c.id): c for c in service.active_categories(db)},
    )


def category_form_page(request, user, db, values, errors, category=None, status_code=200):
    return render(
        request,
        "catalogue/category_form.html",
        user,
        SECTION,
        status_code=status_code,
        category=category,
        values=values,
        errors=errors,
        parent_options=service.category_choices(db, exclude=category.id if category else None),
    )


@router.get("/categories/new", response_class=HTMLResponse)
def category_new(
    request: Request, user: User = Depends(require_owner), db: Session = Depends(get_db)
):
    return category_form_page(request, user, db, {"is_active": True}, {})


async def _submit_category(request, user, db, category=None):
    values = form_values(await request.form(), CategoryForm)
    model, errors = validate(CategoryForm, values)
    if model:
        try:
            saved = service.save_category(db, model, user.id, category)
            db.commit()
            flash(request, f"Saved category {saved.name}.")
            return redirect("/admin/products/categories")
        except FormError as exc:
            db.rollback()
            errors[exc.field] = exc.message
    return category_form_page(request, user, db, values, errors, category, status_code=422)


@router.post("/categories", dependencies=[Depends(verify_csrf)])
async def category_create(
    request: Request, user: User = Depends(require_owner), db: Session = Depends(get_db)
):
    return await _submit_category(request, user, db)


@router.get("/categories/{category_id}/edit", response_class=HTMLResponse)
def category_edit(
    category_id: uuid.UUID,
    request: Request,
    user: User = Depends(require_owner),
    db: Session = Depends(get_db),
):
    category = get_category(db, category_id)
    values = {
        "name": category.name,
        "slug": category.slug,
        "description": category.description,
        "parent_id": category.parent_id,
        "is_active": category.is_active,
    }
    return category_form_page(request, user, db, values, {}, category)


@router.post("/categories/{category_id}", dependencies=[Depends(verify_csrf)])
async def category_update(
    category_id: uuid.UUID,
    request: Request,
    user: User = Depends(require_owner),
    db: Session = Depends(get_db),
):
    return await _submit_category(request, user, db, get_category(db, category_id))


@router.post("/categories/{category_id}/archive", dependencies=[Depends(verify_csrf)])
def category_archive(
    category_id: uuid.UUID,
    request: Request,
    user: User = Depends(require_owner),
    db: Session = Depends(get_db),
):
    category = get_category(db, category_id)
    try:
        service.archive_category(db, category, user.id)
        db.commit()
        flash(request, f"Archived category {category.name}.")
    except FormError as exc:
        db.rollback()
        flash(request, exc.message, "error")
    return redirect("/admin/products/categories")


@router.get("/{product_id}", response_class=HTMLResponse)
def product_detail(
    product_id: uuid.UUID,
    request: Request,
    user: User = Depends(require_owner),
    db: Session = Depends(get_db),
):
    product = get_product(db, product_id)
    return render(
        request,
        "catalogue/product_detail.html",
        user,
        SECTION,
        product=product,
        category=db.get(Category, product.category_id),
        specs=service.product_specs(product),
        links=supplier_links_for_product(db, product.id),
        offers=offers_for_product(db, product.id),
    )


@router.get("/{product_id}/edit", response_class=HTMLResponse)
def product_edit(
    product_id: uuid.UUID,
    request: Request,
    user: User = Depends(require_owner),
    db: Session = Depends(get_db),
):
    product = get_product(db, product_id)
    values = {f: getattr(product, f) for f in ProductForm.model_fields if hasattr(product, f)}
    specs = service.product_specs(product) or [{}]
    return product_form_page(request, user, db, values, {}, specs, product)


@router.post("/{product_id}", dependencies=[Depends(verify_csrf)])
async def product_update(
    product_id: uuid.UUID,
    request: Request,
    user: User = Depends(require_owner),
    db: Session = Depends(get_db),
):
    return await _submit_product(request, user, db, get_product(db, product_id))


@router.post("/{product_id}/archive", dependencies=[Depends(verify_csrf)])
def product_archive(
    product_id: uuid.UUID,
    request: Request,
    user: User = Depends(require_owner),
    db: Session = Depends(get_db),
):
    product = get_product(db, product_id)
    service.archive_product(db, product, user.id)
    db.commit()
    flash(request, f"Archived {product.name}.")
    return redirect("/admin/products")
