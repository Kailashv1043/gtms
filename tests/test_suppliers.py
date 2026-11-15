import uuid
from datetime import date, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import select

from gtms.modules.catalogue.models import Category, Product
from gtms.modules.suppliers.models import ProductSupplier, SupplierQuotation, SupplierQuotationItem
from gtms.modules.suppliers.service import offers_for_product
from tests.conftest import location_id, post_form

TODAY = date.today()


@pytest.fixture
def product(db):
    category = Category(name="Seed spices", slug="seed-spices")
    db.add(category)
    db.flush()
    product = Product(
        category_id=category.id, sku="COR", name="Coriander", slug="coriander", unit="kg"
    )
    db.add(product)
    db.commit()
    return product


def new_supplier(client, name="Erode Traders"):
    return location_id(
        post_form(
            client,
            "/admin/suppliers",
            {"company_name": name, "status": "active", "country": "India"},
        )
    )


def record_offer(client, supplier_id, product, price, currency="INR", valid_until=None, **extra):
    data = {
        "received_on": TODAY.isoformat(),
        "currency": currency,
        "item_product_id": [str(product.id)],
        "item_enquiry_item_id": [""],
        "item_description": [""],
        "item_quantity": ["1000"],
        "item_unit": ["kg"],
        "item_unit_price": [str(price)],
        "item_moq": [""],
        "item_available_quantity": [""],
        "item_lead_time_days": ["10"],
        **extra,
    }
    if valid_until:
        data["valid_until"] = valid_until.isoformat()
    return post_form(client, f"/admin/suppliers/{supplier_id}/offers", data)


def test_create_supplier_validates_gstin(signed_in):
    response = post_form(
        signed_in,
        "/admin/suppliers",
        {"company_name": "Erode Traders", "status": "active", "country": "India", "gstin": "123"},
    )
    assert response.status_code == 422
    assert "GSTIN" in response.text


def test_record_offer_uses_product_name_and_is_read_only(signed_in, db, product):
    supplier_id = new_supplier(signed_in)
    offer_id = location_id(record_offer(signed_in, supplier_id, product, "182.50"))
    item = db.scalar(select(SupplierQuotationItem))
    assert item.description == "Coriander"
    assert item.unit_price == Decimal("182.5000")

    # Only status and notes can change; there is no route that edits prices.
    post_form(
        signed_in,
        f"/admin/suppliers/offers/{offer_id}/status",
        {"status": "accepted", "notes": "Agreed"},
    )
    db.expire_all()
    quotation = db.get(SupplierQuotation, uuid.UUID(offer_id))
    assert quotation.status == "accepted" and quotation.notes == "Agreed"
    assert db.scalar(select(SupplierQuotationItem.unit_price)) == Decimal("182.5000")


def test_offer_needs_a_line_and_valid_dates(signed_in, product):
    supplier_id = new_supplier(signed_in)
    empty = post_form(
        signed_in,
        f"/admin/suppliers/{supplier_id}/offers",
        {"received_on": TODAY.isoformat(), "currency": "INR"},
    )
    assert empty.status_code == 422 and "Add at least one line." in empty.text
    backwards = record_offer(
        signed_in, supplier_id, product, "10", valid_until=TODAY - timedelta(days=1)
    )
    assert backwards.status_code == 422 and "be before the date received" in backwards.text


def test_comparison_orders_by_price_within_currency(signed_in, db, product):
    cheap = new_supplier(signed_in, "Cheap Co")
    dear = new_supplier(signed_in, "Dear Co")
    expired = new_supplier(signed_in, "Expired Co")
    abroad = new_supplier(signed_in, "Abroad Co")
    record_offer(signed_in, dear, product, "200")
    record_offer(signed_in, cheap, product, "150")
    record_offer(
        signed_in,
        expired,
        product,
        "100",
        **{"received_on": (TODAY - timedelta(days=30)).isoformat()},
        valid_until=TODAY - timedelta(days=1),
    )
    record_offer(signed_in, abroad, product, "2.10", currency="USD")

    offers = offers_for_product(db, product.id)
    assert list(offers) == ["INR", "USD"]
    assert [o.supplier.company_name for o in offers["INR"]] == ["Cheap Co", "Dear Co", "Expired Co"]
    assert offers["INR"][-1].expired is True

    page = signed_in.get(f"/admin/suppliers/compare?product={product.id}").text
    assert "Cheap Co" in page and "Prices in USD" in page and "(expired)" in page


def test_only_one_preferred_supplier_per_product(signed_in, db, product):
    first = new_supplier(signed_in, "First Co")
    second = new_supplier(signed_in, "Second Co")
    for supplier_id in (first, second):
        response = post_form(
            signed_in,
            f"/admin/suppliers/{supplier_id}/products",
            {
                "product_id": str(product.id),
                "currency": "INR",
                "purchase_price": "150",
                "is_preferred": "1",
            },
        )
        assert response.status_code == 303
    preferred = db.scalars(
        select(ProductSupplier.supplier_id).where(ProductSupplier.is_preferred.is_(True))
    ).all()
    assert preferred == [uuid.UUID(second)]


def test_product_page_lists_suppliers_and_offers(signed_in, product):
    supplier_id = new_supplier(signed_in)
    post_form(
        signed_in,
        f"/admin/suppliers/{supplier_id}/products",
        {"product_id": str(product.id), "currency": "INR", "purchase_price": "150"},
    )
    record_offer(signed_in, supplier_id, product, "149")
    page = signed_in.get(f"/admin/products/{product.id}").text
    assert "Erode Traders" in page and "INR 150.00" in page and "INR 149.00" in page
