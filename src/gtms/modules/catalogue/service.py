import uuid
from datetime import UTC, datetime

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from gtms.audit.models import record
from gtms.modules.catalogue.models import Category, Product
from gtms.modules.catalogue.schemas import CategoryForm, ProductForm, SpecRow
from gtms.web.forms import FormError, slugify

# Product.specifications is stored as {"specs": [{"label": ..., "value": ...}]}.
# A list (not a dict) because JSONB does not keep key order.
SPECS_KEY = "specs"


def active_categories(db: Session) -> list[Category]:
    return list(
        db.scalars(select(Category).where(Category.archived_at.is_(None)).order_by(Category.name))
    )


def category_choices(db: Session, exclude: uuid.UUID | None = None) -> list[tuple[str, str]]:
    cats = active_categories(db)
    by_id = {c.id: c for c in cats}

    def path(c: Category) -> str:
        parts, seen = [c.name], {c.id}
        while c.parent_id and c.parent_id in by_id and c.parent_id not in seen:
            c = by_id[c.parent_id]
            seen.add(c.id)
            parts.append(c.name)
        return " › ".join(reversed(parts))

    return sorted(((str(c.id), path(c)) for c in cats if c.id != exclude), key=lambda x: x[1])


def product_choices(db: Session) -> list[tuple[str, str]]:
    products = db.scalars(
        select(Product).where(Product.archived_at.is_(None)).order_by(Product.name)
    )
    return [(str(p.id), f"{p.name} ({p.sku})") for p in products]


def _unique_slug(db: Session, model, slug: str, exclude: uuid.UUID | None) -> None:
    stmt = select(model.id).where(model.slug == slug)
    if exclude:
        stmt = stmt.where(model.id != exclude)
    if db.scalar(stmt):
        raise FormError("slug", "Another record already uses this slug.")


def _check_parent(db: Session, category: Category | None, parent_id: uuid.UUID | None) -> None:
    if parent_id is None:
        return
    parent = db.get(Category, parent_id)
    if parent is None or parent.archived_at is not None:
        raise FormError("parent_id", "Choose an existing category.")
    if category is None:
        return
    seen = set()
    node = parent
    while node is not None and node.id not in seen:
        if node.id == category.id:
            raise FormError("parent_id", "A category can't sit inside itself.")
        seen.add(node.id)
        node = db.get(Category, node.parent_id) if node.parent_id else None


def save_category(
    db: Session, form: CategoryForm, actor_id: uuid.UUID, category: Category | None = None
) -> Category:
    slug = slugify(form.slug or form.name)
    if not slug:
        raise FormError("slug", "Use letters or numbers.")
    _unique_slug(db, Category, slug, category.id if category else None)
    _check_parent(db, category, form.parent_id)
    created = category is None
    category = category or Category()
    category.name = form.name
    category.slug = slug
    category.description = form.description
    category.parent_id = form.parent_id
    category.is_active = form.is_active
    db.add(category)
    db.flush()
    record(
        db,
        "category.created" if created else "category.updated",
        actor_id=actor_id,
        entity_type="category",
        entity_id=category.id,
    )
    return category


def archive_category(db: Session, category: Category, actor_id: uuid.UUID) -> None:
    in_use = db.scalar(
        select(func.count())
        .select_from(Product)
        .where(Product.category_id == category.id, Product.archived_at.is_(None))
    )
    children = db.scalar(
        select(func.count())
        .select_from(Category)
        .where(Category.parent_id == category.id, Category.archived_at.is_(None))
    )
    if in_use or children:
        raise FormError("", "Move or archive its products and subcategories first.")
    category.archived_at = datetime.now(UTC)
    record(
        db, "category.archived", actor_id=actor_id, entity_type="category", entity_id=category.id
    )


def save_product(
    db: Session,
    form: ProductForm,
    specs: list[SpecRow],
    actor_id: uuid.UUID,
    product: Product | None = None,
) -> Product:
    category = db.get(Category, form.category_id)
    if category is None or category.archived_at is not None:
        raise FormError("category_id", "Choose an existing category.")
    sku = form.sku.strip().upper()
    stmt = select(Product.id).where(func.upper(Product.sku) == sku)
    if product:
        stmt = stmt.where(Product.id != product.id)
    if db.scalar(stmt):
        raise FormError("sku", "Another product already uses this SKU.")
    slug = slugify(form.slug or form.name)
    if not slug:
        raise FormError("slug", "Use letters or numbers.")
    _unique_slug(db, Product, slug, product.id if product else None)

    created = product is None
    product = product or Product()
    for field in ("category_id", "name", "unit", "description", "hs_code", "moq", "origin"):
        setattr(product, field, getattr(form, field))
    product.sku = sku
    product.slug = slug
    product.is_published = form.is_published
    product.is_active = form.is_active
    product.specifications = {SPECS_KEY: [s.model_dump() for s in specs]}
    db.add(product)
    db.flush()
    record(
        db,
        "product.created" if created else "product.updated",
        actor_id=actor_id,
        entity_type="product",
        entity_id=product.id,
    )
    return product


def archive_product(db: Session, product: Product, actor_id: uuid.UUID) -> None:
    product.archived_at = datetime.now(UTC)
    product.is_published = False
    record(db, "product.archived", actor_id=actor_id, entity_type="product", entity_id=product.id)


def product_specs(product: Product) -> list[dict]:
    return list((product.specifications or {}).get(SPECS_KEY, []))


def search_products(q: str | None, category_id: uuid.UUID | None, archived: bool):
    stmt = select(Product).order_by(Product.name)
    stmt = stmt.where(
        Product.archived_at.is_not(None) if archived else Product.archived_at.is_(None)
    )
    if q:
        like = f"%{q}%"
        stmt = stmt.where(or_(Product.name.ilike(like), Product.sku.ilike(like)))
    if category_id:
        stmt = stmt.where(Product.category_id == category_id)
    return stmt
