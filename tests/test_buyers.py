import uuid

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from gtms.modules.buyers.models import Buyer, BuyerContact
from tests.conftest import location_id, post_form

BUYER = {
    "company_name": "Spice Exports Pvt Ltd",
    "buyer_type": "domestic_exporter",
    "country": "India",
    "status": "prospect",
    "preferred_currency": "inr",
}


@pytest.fixture
def buyer_id(signed_in):
    return location_id(post_form(signed_in, "/admin/buyers", BUYER))


def contacts(db, buyer_id):
    return {
        c.name: c.is_primary
        for c in db.scalars(
            select(BuyerContact).where(BuyerContact.buyer_id == uuid.UUID(buyer_id))
        )
    }


def test_create_buyer(signed_in, db, buyer_id):
    buyer = db.get(Buyer, uuid.UUID(buyer_id))
    assert buyer.preferred_currency == "INR"  # normalised to upper case
    assert "Spice Exports Pvt Ltd" in signed_in.get("/admin/buyers").text


def test_buyer_requires_valid_fields(signed_in):
    response = post_form(signed_in, "/admin/buyers", {**BUYER, "country": "", "email": "nope"})
    assert response.status_code == 422
    assert "Required." in response.text
    assert "valid email" in response.text


def test_duplicate_buyer_in_same_country_is_rejected(signed_in, buyer_id):
    again = post_form(
        signed_in, "/admin/buyers", {**BUYER, "company_name": "spice exports pvt ltd"}
    )
    assert again.status_code == 422
    assert "already exists" in again.text


def test_first_contact_becomes_primary(signed_in, db, buyer_id):
    post_form(signed_in, f"/admin/buyers/{buyer_id}/contacts", {"name": "Asha Rao"})
    post_form(signed_in, f"/admin/buyers/{buyer_id}/contacts", {"name": "Vikram Shah"})
    assert contacts(db, buyer_id) == {"Asha Rao": True, "Vikram Shah": False}


def test_only_one_primary_contact(signed_in, db, buyer_id):
    post_form(signed_in, f"/admin/buyers/{buyer_id}/contacts", {"name": "Asha Rao"})
    post_form(
        signed_in, f"/admin/buyers/{buyer_id}/contacts", {"name": "Vikram Shah", "is_primary": "1"}
    )
    assert contacts(db, buyer_id) == {"Asha Rao": False, "Vikram Shah": True}

    asha = db.scalar(select(BuyerContact).where(BuyerContact.name == "Asha Rao"))
    post_form(signed_in, f"/admin/buyers/{buyer_id}/contacts/{asha.id}/primary", {})
    db.expire_all()
    assert contacts(db, buyer_id) == {"Asha Rao": True, "Vikram Shah": False}


def test_database_rejects_two_primary_contacts(db, signed_in, buyer_id):
    db.add_all(
        [
            BuyerContact(buyer_id=uuid.UUID(buyer_id), name="A", is_primary=True),
            BuyerContact(buyer_id=uuid.UUID(buyer_id), name="B", is_primary=True),
        ]
    )
    with pytest.raises(IntegrityError, match="uq_buyer_contacts_one_primary"):
        db.commit()


def test_removing_primary_promotes_another(signed_in, db, buyer_id):
    post_form(signed_in, f"/admin/buyers/{buyer_id}/contacts", {"name": "Asha Rao"})
    post_form(signed_in, f"/admin/buyers/{buyer_id}/contacts", {"name": "Vikram Shah"})
    asha = db.scalar(select(BuyerContact).where(BuyerContact.name == "Asha Rao"))
    post_form(signed_in, f"/admin/buyers/{buyer_id}/contacts/{asha.id}/remove", {})
    db.expire_all()
    assert contacts(db, buyer_id) == {"Vikram Shah": True}


def test_search_finds_buyer_by_contact_email(signed_in, buyer_id):
    post_form(
        signed_in,
        f"/admin/buyers/{buyer_id}/contacts",
        {"name": "Asha Rao", "email": "asha@spice.example"},
    )
    assert "Spice Exports" in signed_in.get("/admin/buyers?q=asha@spice").text
    assert "Spice Exports" not in signed_in.get("/admin/buyers?q=nobody").text
