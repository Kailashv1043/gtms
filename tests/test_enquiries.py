import uuid
from datetime import date, timedelta

import pytest
from sqlalchemy import select

from gtms.modules.buyers.models import Buyer
from gtms.modules.enquiries.models import Enquiry, EnquiryItem
from tests.conftest import location_id, post_form

ITEM_FIELDS = [
    "product_id",
    "description",
    "quantity",
    "unit",
    "target_price",
    "target_currency",
    "spec_notes",
]


def enquiry_data(**overrides):
    data = {
        "new_buyer_company": "Malabar Exports",
        "new_buyer_country": "India",
        "new_buyer_type": "domestic_exporter",
        "source": "email",
        "delivery_point": "Kochi warehouse",
    }
    rows = overrides.pop(
        "rows", [{"description": "Turmeric fingers", "quantity": "5", "unit": "MT"}]
    )
    for field in ITEM_FIELDS:
        data[f"item_{field}"] = [row.get(field, "") for row in rows]
    data.update(overrides)
    return data


@pytest.fixture
def enquiry_id(signed_in):
    return location_id(post_form(signed_in, "/admin/enquiries", enquiry_data()))


def status(client, enquiry_id, to, reason=""):
    return post_form(
        client, f"/admin/enquiries/{enquiry_id}/status", {"status": to, "lost_reason": reason}
    )


def test_create_enquiry_with_new_buyer(signed_in, db, enquiry_id):
    enquiry = db.get(Enquiry, uuid.UUID(enquiry_id))
    assert enquiry.enquiry_number.startswith("ENQ-")
    assert enquiry.status == "new"
    assert (
        db.scalar(select(Buyer.company_name).where(Buyer.id == enquiry.buyer_id))
        == "Malabar Exports"
    )
    item = db.scalar(select(EnquiryItem))
    assert (item.description, str(item.quantity), item.unit) == ("Turmeric fingers", "5.000", "MT")


def test_enquiry_needs_a_buyer_and_an_item(signed_in):
    no_buyer = post_form(signed_in, "/admin/enquiries", enquiry_data(new_buyer_company=""))
    assert no_buyer.status_code == 422 and "Choose a buyer" in no_buyer.text
    no_items = post_form(signed_in, "/admin/enquiries", enquiry_data(rows=[]))
    assert no_items.status_code == 422 and "at least one requested item" in no_items.text
    bad_item = post_form(signed_in, "/admin/enquiries", enquiry_data(rows=[{"quantity": "5"}]))
    assert bad_item.status_code == 422 and "describe the item" in bad_item.text


def test_status_follows_the_pipeline(signed_in, db, enquiry_id):
    assert status(signed_in, enquiry_id, "quotation_sent").status_code == 422  # skips steps
    assert status(signed_in, enquiry_id, "under_review").status_code == 303
    assert status(signed_in, enquiry_id, "supplier_sourcing").status_code == 303
    db.expire_all()
    assert db.get(Enquiry, uuid.UUID(enquiry_id)).status == "supplier_sourcing"


def test_converted_cannot_be_set_by_hand(signed_in, enquiry_id):
    response = status(signed_in, enquiry_id, "converted")
    assert response.status_code == 422
    assert "sales order" in response.text


def test_lost_needs_a_reason_and_can_be_reopened(signed_in, db, enquiry_id):
    assert status(signed_in, enquiry_id, "lost").status_code == 422
    assert status(signed_in, enquiry_id, "lost", "Price too high").status_code == 303
    db.expire_all()
    assert db.get(Enquiry, uuid.UUID(enquiry_id)).lost_reason == "Price too high"
    assert status(signed_in, enquiry_id, "under_review").status_code == 303
    db.expire_all()
    assert db.get(Enquiry, uuid.UUID(enquiry_id)).lost_reason is None


def test_last_item_cannot_be_removed(signed_in, db, enquiry_id):
    item = db.scalar(select(EnquiryItem))
    post_form(signed_in, f"/admin/enquiries/{enquiry_id}/items/{item.id}/remove", {})
    assert db.scalar(select(EnquiryItem.id)) == item.id


def test_add_and_remove_items(signed_in, db, enquiry_id):
    response = post_form(
        signed_in,
        f"/admin/enquiries/{enquiry_id}/items",
        {"description": "Coriander", "quantity": "2", "unit": "MT"},
    )
    assert response.status_code == 303
    first = db.scalar(select(EnquiryItem).where(EnquiryItem.description == "Turmeric fingers"))
    post_form(signed_in, f"/admin/enquiries/{enquiry_id}/items/{first.id}/remove", {})
    assert db.scalars(select(EnquiryItem.description)).all() == ["Coriander"]


def test_quoted_item_cannot_be_removed(signed_in, db, enquiry_id):
    post_form(signed_in, f"/admin/enquiries/{enquiry_id}/items", {"description": "Coriander"})
    item = db.scalar(select(EnquiryItem).where(EnquiryItem.description == "Turmeric fingers"))
    supplier = location_id(
        post_form(
            signed_in,
            "/admin/suppliers",
            {"company_name": "Erode Traders", "status": "active", "country": "India"},
        )
    )
    offer = post_form(
        signed_in,
        f"/admin/suppliers/{supplier}/offers",
        {
            "enquiry_id": enquiry_id,
            "received_on": date.today().isoformat(),
            "currency": "INR",
            "item_product_id": [""],
            "item_enquiry_item_id": [str(item.id)],
            "item_description": ["Turmeric, Erode grade"],
            "item_quantity": ["5"],
            "item_unit": ["MT"],
            "item_unit_price": ["150000"],
            "item_moq": [""],
            "item_available_quantity": [""],
            "item_lead_time_days": [""],
        },
    )
    assert offer.status_code == 303
    post_form(signed_in, f"/admin/enquiries/{enquiry_id}/items/{item.id}/remove", {})
    assert db.get(EnquiryItem, item.id) is not None
    page = signed_in.get(f"/admin/enquiries/{enquiry_id}").text
    assert "Erode Traders" in page and "INR 150,000.00" in page  # sourcing panel


def test_follow_up_date_tracks_the_next_open_follow_up(signed_in, db, enquiry_id):
    soon, later = date.today() + timedelta(days=2), date.today() + timedelta(days=9)
    post_form(signed_in, f"/admin/enquiries/{enquiry_id}/follow-ups", {"due_on": later.isoformat()})
    post_form(
        signed_in,
        f"/admin/enquiries/{enquiry_id}/follow-ups",
        {"due_on": soon.isoformat(), "notes": "Call"},
    )
    db.expire_all()
    enquiry = db.get(Enquiry, uuid.UUID(enquiry_id))
    assert enquiry.follow_up_on == soon

    from gtms.modules.enquiries.models import FollowUp

    first = db.scalar(select(FollowUp).where(FollowUp.due_on == soon))
    post_form(signed_in, f"/admin/enquiries/{enquiry_id}/follow-ups/{first.id}/done", {})
    db.expire_all()
    assert db.get(Enquiry, uuid.UUID(enquiry_id)).follow_up_on == later


def test_list_shows_counts_and_filters(signed_in, enquiry_id):
    page = signed_in.get("/admin/enquiries").text
    assert "Malabar Exports" in page
    assert "Malabar Exports" not in signed_in.get("/admin/enquiries?status=lost").text
    assert "Malabar Exports" in signed_in.get("/admin/enquiries?status=open").text
