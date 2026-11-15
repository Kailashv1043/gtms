from decimal import Decimal

import httpx
import pytest
from sqlalchemy import func, select

from gtms.modules.buyers.models import Buyer, BuyerContact
from gtms.modules.catalogue.models import Category, Product
from gtms.modules.enquiries.models import Enquiry, EnquiryItem
from gtms.modules.enquiries.rfq_import import RfqImportError, import_rfqs


def rfq(id, reference, email="asha@malabar.example", company="Malabar Exports", items=None):
    return {
        "id": id,
        "reference_id": reference,
        "name": "Asha Rao",
        "company": company,
        "country": "India",
        "email": email,
        "phone_whatsapp": "+91 98450 00000",
        "items": items or [{"slug": "turmeric-whole", "quantity": 5, "unit": "MT"}],
        "delivery_point": "Kochi",
        "needed_by": "2026-12-20",
        "spec_notes": "Curcumin 3%+ if possible",
        "status": "new",
        "created_at": "2026-11-14T08:30:00",
    }


def client_for(pages, status=200, calls=None):
    def handler(request):
        if calls is not None:
            calls.append(dict(request.url.params))
        assert request.headers["X-API-Key"] == "test-key"
        if status != 200:
            return httpx.Response(status)
        after = int(request.url.params["after_id"])
        return httpx.Response(200, json={"items": [r for r in pages if r["id"] > after][:100]})

    return httpx.Client(
        base_url="http://site.test",
        headers={"X-API-Key": "test-key"},
        transport=httpx.MockTransport(handler),
    )


@pytest.fixture
def turmeric(db):
    category = Category(name="Rhizome", slug="rhizome")
    db.add(category)
    db.flush()
    product = Product(
        category_id=category.id,
        sku="TURMERIC-WHOLE",
        name="Turmeric",
        slug="turmeric-whole",
        unit="kg",
    )
    db.add(product)
    db.commit()
    return product


def test_import_creates_buyer_contact_and_enquiry(db, turmeric):
    result = import_rfqs(db, client_for([rfq(1, "ABC123")]))
    db.commit()
    assert len(result.created) == 1 and result.new_buyers == 1
    enquiry = db.scalar(select(Enquiry))
    assert enquiry.source == "website" and enquiry.external_reference == "ABC123"
    assert enquiry.notes == "Curcumin 3%+ if possible"
    assert enquiry.received_at.isoformat().startswith("2026-11-14T")
    buyer = db.get(Buyer, enquiry.buyer_id)
    assert (buyer.company_name, buyer.buyer_type, buyer.status) == (
        "Malabar Exports",
        "other",
        "prospect",
    )
    contact = db.scalar(select(BuyerContact))
    assert (contact.email, contact.is_primary) == ("asha@malabar.example", True)
    item = db.scalar(select(EnquiryItem))
    assert (
        item.product_id == turmeric.id and item.quantity == Decimal("5.000") and item.unit == "MT"
    )


def test_rerun_imports_nothing_new(db, turmeric):
    import_rfqs(db, client_for([rfq(1, "ABC123")]))
    db.commit()
    result = import_rfqs(db, client_for([rfq(1, "ABC123"), rfq(2, "DEF456")]))
    db.commit()
    assert len(result.created) == 1 and result.already_imported == 1
    assert db.scalar(select(func.count()).select_from(Enquiry)) == 2
    assert db.scalar(select(func.count()).select_from(Buyer)) == 1  # matched by contact email


def test_unknown_slug_is_kept_as_text(db):
    result = import_rfqs(
        db,
        client_for([rfq(1, "ABC123", items=[{"slug": "dry-ginger", "quantity": 1, "unit": "kg"}])]),
    )
    db.commit()
    assert len(result.created) == 1
    item = db.scalar(select(EnquiryItem))
    assert item.product_id is None and item.description == "Website product: dry-ginger"


def test_auth_failure_changes_nothing(db):
    with pytest.raises(RfqImportError, match="rejected the key"):
        import_rfqs(db, client_for([rfq(1, "ABC123")], status=401))
    assert db.scalar(select(func.count()).select_from(Enquiry)) == 0


def test_disabled_admin_api_is_explained(db):
    with pytest.raises(RfqImportError, match="switched off"):
        import_rfqs(db, client_for([], status=503))


def test_pages_through_large_backlogs(db):
    calls = []
    backlog = [
        rfq(i, f"REF{i:04d}", email=f"b{i}@x.example", company=f"Buyer {i}") for i in range(1, 151)
    ]
    result = import_rfqs(db, client_for(backlog, calls=calls))
    db.commit()
    assert len(result.created) == 150
    assert [c["after_id"] for c in calls] == ["0", "100"]


def test_one_bad_request_does_not_block_the_rest(db):
    bad = rfq(1, "BAD001", email="not-an-email")
    result = import_rfqs(db, client_for([bad, rfq(2, "GOOD02")]))
    db.commit()
    assert len(result.created) == 1 and result.failed and result.failed[0].startswith("BAD001")
    assert db.scalar(select(Enquiry.external_reference)) == "GOOD02"


def test_import_button_without_configuration(signed_in):
    from tests.conftest import post_form

    response = post_form(signed_in, "/admin/enquiries/import", {})
    assert response.status_code == 303
    assert "isn&#39;t set up" in signed_in.get("/admin/enquiries").text
