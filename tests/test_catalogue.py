import json
import uuid

import pytest
from sqlalchemy import select

from gtms.modules.catalogue.importer import import_products
from gtms.modules.catalogue.models import Category, Product
from gtms.modules.catalogue.schemas import CategoryForm
from gtms.modules.catalogue.service import save_category
from gtms.web.forms import FormError
from tests.conftest import location_id, post_form


@pytest.fixture
def category(db, owner):
    cat = save_category(db, CategoryForm(name="Seed spices"), owner.id)
    db.commit()
    return cat


def product_data(category, **overrides):
    return {
        "category_id": str(category.id),
        "name": "Coriander seed",
        "sku": "cor-001",
        "unit": "kg",
        "is_active": "1",
        "spec_label": ["Moisture (max)", "Admixture"],
        "spec_value": ["10%", ""],
        **overrides,
    }


def test_create_product_with_specs(signed_in, db, category):
    response = post_form(signed_in, "/admin/products", product_data(category))
    product = db.get(Product, uuid.UUID(location_id(response)))
    assert product.sku == "COR-001"  # stored in capitals
    assert product.slug == "coriander-seed"
    assert product.specifications == {
        "specs": [
            {"label": "Moisture (max)", "value": "10%"},
            {"label": "Admixture", "value": None},
        ]
    }
    page = signed_in.get(f"/admin/products/{product.id}").text
    assert "Coriander seed" in page and "[TBC]" in page  # blank spec value and MOQ


def test_product_validation_errors_rerender_the_form(signed_in, category):
    response = post_form(signed_in, "/admin/products", product_data(category, name=""))
    assert response.status_code == 422
    assert "Check the highlighted fields." in response.text
    assert 'value="cor-001"' in response.text  # other input is kept


def test_duplicate_sku_is_rejected(signed_in, category):
    assert post_form(signed_in, "/admin/products", product_data(category)).status_code == 303
    again = post_form(
        signed_in, "/admin/products", product_data(category, name="Other", sku="COR-001")
    )
    assert again.status_code == 422
    assert "Another product already uses this SKU." in again.text


def test_category_cannot_be_its_own_ancestor(db, owner, category):
    child = save_category(db, CategoryForm(name="Whole", parent_id=category.id), owner.id)
    db.commit()
    with pytest.raises(FormError, match="inside itself"):
        save_category(db, CategoryForm(name=category.name, parent_id=child.id), owner.id, category)


def test_category_with_products_cannot_be_archived(signed_in, db, category):
    post_form(signed_in, "/admin/products", product_data(category))
    response = post_form(signed_in, f"/admin/products/categories/{category.id}/archive", {})
    assert response.status_code == 303
    db.refresh(category)
    assert category.archived_at is None


def test_archived_product_leaves_the_list(signed_in, db, category):
    product_id = location_id(post_form(signed_in, "/admin/products", product_data(category)))
    post_form(signed_in, f"/admin/products/{product_id}/archive", {})
    assert ">Coriander seed</a>" not in signed_in.get("/admin/products").text
    assert ">Coriander seed</a>" in signed_in.get("/admin/products?archived=1").text


def write_site_product(folder, slug, **extra):
    data = {
        "slug": slug,
        "name": slug.split("-")[0].capitalize(),
        "category": "rhizome",
        "form": "Whole fingers, cleaned",
        "summary": "Cleaned and bagged.",
        "origin": None,
        "specs": [{"label": "Moisture (max)", "value": None, "method": None}],
        "moq": None,
        "launch": False,
        **extra,
    }
    (folder / f"{slug}.json").write_text(json.dumps(data), encoding="utf-8")


def test_import_products_copies_only_known_values(db, tmp_path):
    write_site_product(tmp_path, "turmeric-whole")
    result = import_products(db, tmp_path)
    db.commit()
    assert result.created == ["turmeric-whole"]
    product = db.scalar(select(Product).where(Product.slug == "turmeric-whole"))
    assert product.sku == "TURMERIC-WHOLE"
    assert product.moq is None and product.origin is None
    assert product.specifications["specs"] == [{"label": "Moisture (max)", "value": None}]
    assert product.is_published is False
    assert db.scalar(select(Category.slug).where(Category.id == product.category_id)) == "rhizome"


def test_import_products_is_idempotent_and_keeps_edits(db, tmp_path):
    write_site_product(tmp_path, "turmeric-whole")
    import_products(db, tmp_path)
    db.commit()
    product = db.scalar(select(Product).where(Product.slug == "turmeric-whole"))
    product.name = "Turmeric, edited in GTMS"
    db.commit()

    write_site_product(tmp_path, "coriander-seed-whole", category="seed")
    result = import_products(db, tmp_path)
    db.commit()
    assert result.created == ["coriander-seed-whole"]
    assert result.skipped == ["turmeric-whole"]
    db.refresh(product)
    assert product.name == "Turmeric, edited in GTMS"


def test_import_products_reports_bad_files(db, tmp_path):
    (tmp_path / "broken.json").write_text("{not json", encoding="utf-8")
    result = import_products(db, tmp_path)
    assert result.created == [] and len(result.errors) == 1
