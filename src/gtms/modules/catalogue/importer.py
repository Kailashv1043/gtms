"""Seed products from the public site's `web/content/products/*.json`.

Only values the site actually states are copied. Anything the site leaves null
(MOQ, origin, spec values) stays empty here too. Re-running adds new products
but never overwrites a product that already exists, so edits made in GTMS win.
"""

import json
from dataclasses import dataclass, field
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from gtms.audit.models import record
from gtms.modules.catalogue.models import Category, Product
from gtms.modules.catalogue.service import SPECS_KEY
from gtms.web.forms import slugify

# The site sells by weight; RFQ quantities arrive in kg, quintal or MT.
DEFAULT_UNIT = "kg"


@dataclass
class ImportResult:
    created: list[str] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


def _category(db: Session, name: str) -> Category:
    slug = slugify(name)
    category = db.scalar(select(Category).where(Category.slug == slug))
    if category is None:
        category = Category(name=name.replace("-", " ").capitalize(), slug=slug)
        db.add(category)
        db.flush()
    return category


def import_products(db: Session, folder: Path, actor_id=None) -> ImportResult:
    result = ImportResult()
    for path in sorted(folder.glob("*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            slug = data["slug"]
            name = data["name"]
        except (OSError, ValueError, KeyError) as exc:
            result.errors.append(f"{path.name}: {exc}")
            continue

        if db.scalar(select(Product.id).where(Product.slug == slug)):
            result.skipped.append(slug)
            continue

        category = _category(db, data.get("category") or "uncategorised")
        description = "\n\n".join(p for p in (data.get("form"), data.get("summary")) if p)
        specs = [
            {"label": s["label"], "value": s.get("value")}
            for s in data.get("specs", [])
            if s.get("label")
        ]
        product = Product(
            category_id=category.id,
            sku=slug.upper(),
            name=name,
            slug=slug,
            description=description or None,
            unit=DEFAULT_UNIT,
            moq=None,  # the site's "moq" is free text and currently null
            origin=data.get("origin"),
            specifications={SPECS_KEY: specs},
            is_published=bool(data.get("launch")),
        )
        db.add(product)
        db.flush()
        record(
            db,
            "product.imported",
            actor_id=actor_id,
            entity_type="product",
            entity_id=product.id,
            details={"source": path.name},
        )
        result.created.append(slug)
    return result
