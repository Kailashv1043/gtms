import io
import uuid
from datetime import date, timedelta
from decimal import Decimal as D

import pytest
from pypdf import PdfReader
from sqlalchemy import func, select

from gtms.modules.buyers.models import Buyer
from gtms.modules.catalogue.models import Category, Product
from gtms.modules.enquiries.models import Enquiry, EnquiryItem
from gtms.modules.orders.models import SalesOrder, SalesOrderItem
from gtms.modules.quotations.models import Quotation, QuotationItem
from gtms.modules.settings.models import CompanySettings
from gtms.modules.suppliers.models import Supplier, SupplierQuotation, SupplierQuotationItem
from gtms.numbering import ReferenceKind, next_reference
from tests.conftest import location_id, post_form

TODAY = date.today()
LINE_KEYS = [
    "product_id", "enquiry_item_id", "source_offer_item_id", "description", "quantity", "unit",
    "purchase_price", "purchase_currency", "purchase_fx_rate", "comp_packaging",
    "comp_inland_transport", "comp_inspection", "comp_freight", "comp_insurance",
    "comp_bank_charges", "comp_other", "target_margin", "unit_price",
]  # fmt: skip


@pytest.fixture
def setup(db):
    """A buyer, an enquiry for 5,000 kg turmeric, and two supplier offers."""
    cat = Category(name="Rhizome", slug="rhizome")
    db.add(cat)
    db.flush()
    product = Product(category_id=cat.id, sku="TUR", name="Turmeric", slug="turmeric", unit="kg")
    buyer = Buyer(company_name="Malabar Exports", buyer_type="domestic_exporter", country="India")
    db.add_all([product, buyer])
    db.flush()
    enquiry = Enquiry(
        enquiry_number=next_reference(db, ReferenceKind.ENQUIRY), buyer_id=buyer.id,
        source="email", status="supplier_sourcing", delivery_point="Kochi warehouse",
    )  # fmt: skip
    db.add(enquiry)
    db.flush()
    item = EnquiryItem(enquiry_id=enquiry.id, product_id=product.id, description="Turmeric fingers",
                       quantity=D("5000"), unit="kg")  # fmt: skip
    db.add(item)
    offers = {}
    for name, price in (("Erode Traders", "142.50"), ("Salem Mills", "138.00")):
        supplier = Supplier(company_name=name)
        db.add(supplier)
        db.flush()
        sq = SupplierQuotation(supplier_id=supplier.id, enquiry_id=enquiry.id, received_on=TODAY,
                               valid_until=TODAY + timedelta(days=20), currency="INR")  # fmt: skip
        db.add(sq)
        db.flush()
        offer = SupplierQuotationItem(
            supplier_quotation_id=sq.id,
            product_id=product.id,
            description="Turmeric",
            unit="kg",
            unit_price=D(price),
        )
        db.add(offer)
        db.flush()
        offers[name] = offer
    db.commit()
    return {"buyer": buyer, "enquiry": enquiry, "item": item, "product": product, "offers": offers}


def sheet(setup, *, lines=None, **header):
    data = {
        "enquiry_id": str(setup["enquiry"].id),
        "currency": "INR",
        "valid_until": (TODAY + timedelta(days=14)).isoformat(),
        "payment_terms": "30% advance, balance before dispatch",
        **header,
    }
    lines = lines or [
        {
            "enquiry_item_id": str(setup["item"].id),
            "product_id": str(setup["product"].id),
            "source_offer_item_id": str(setup["offers"]["Salem Mills"].id),
            "description": "Turmeric, whole fingers",
            "quantity": "5000",
            "unit": "kg",
            "comp_packaging": "2",
            "target_margin": "20",
        }
    ]
    for key in LINE_KEYS:
        data[f"line_{key}"] = [line.get(key, "") for line in lines]
    return data


def create(client, setup, **kw):
    return location_id(post_form(client, "/admin/quotations", sheet(setup, **kw)))


def test_new_quotation_prefills_cheapest_offer(signed_in, setup):
    page = signed_in.get(f"/admin/quotations/new?enquiry={setup['enquiry'].id}").text
    cheapest = str(setup["offers"]["Salem Mills"].id)
    assert f'value="{cheapest}" selected' in page
    assert 'value="138.0000"' in page


def test_draft_is_priced_from_offer_and_margin(signed_in, db, setup):
    qid = create(signed_in, setup)
    quotation = db.get(Quotation, uuid.UUID(qid))
    item = db.scalar(select(QuotationItem))
    # cost 138 + 2 packaging = 140; 20% margin -> 175.00
    assert item.unit_cost_base == D("140.0000")
    assert item.unit_price == D("175.0000")
    assert item.margin_percent == D("20.0000")
    assert item.cost_breakdown["purchase"]["price"] == "138.0000"
    assert quotation.total == D("875000.0000")
    assert quotation.internal_margin_base == D("175000.0000")
    assert quotation.quote_number.startswith("QT-") and quotation.status == "draft"


def test_usd_quote_requires_rate(signed_in, setup):
    response = post_form(signed_in, "/admin/quotations", sheet(setup, currency="USD"))
    assert response.status_code == 422
    assert "exchange rate" in response.text


def test_send_freezes_and_advances_enquiry(signed_in, db, setup):
    qid = create(signed_in, setup)
    post_form(signed_in, f"/admin/quotations/{qid}/send", {})
    db.expire_all()
    quotation = db.get(Quotation, uuid.UUID(qid))
    assert quotation.status == "sent" and quotation.issue_date == TODAY
    assert db.get(Enquiry, setup["enquiry"].id).status == "quotation_sent"
    # A sent revision can't be edited.
    response = post_form(signed_in, f"/admin/quotations/{qid}", sheet(setup))
    assert response.status_code == 422 and "Only a draft can be edited" in response.text


def test_send_needs_validity(signed_in, db, setup):
    qid = create(signed_in, setup, valid_until="")
    post_form(signed_in, f"/admin/quotations/{qid}/send", {})
    db.expire_all()
    assert db.get(Quotation, uuid.UUID(qid)).status == "draft"


def test_revision_supersedes_without_changing_the_original(signed_in, db, setup):
    qid = create(signed_in, setup)
    post_form(signed_in, f"/admin/quotations/{qid}/send", {})
    original_total = db.get(Quotation, uuid.UUID(qid)).total

    response = post_form(signed_in, f"/admin/quotations/{qid}/revise", {})
    rev2 = response.headers["location"].split("/")[-2]
    lines = [{"description": "Turmeric, whole fingers", "quantity": "5000", "unit": "kg",
              "unit_price": "170"}]  # fmt: skip
    assert (
        post_form(signed_in, f"/admin/quotations/{rev2}", sheet(setup, lines=lines)).status_code
        == 303
    )
    post_form(signed_in, f"/admin/quotations/{rev2}/send", {})

    db.expire_all()
    first, second = db.get(Quotation, uuid.UUID(qid)), db.get(Quotation, uuid.UUID(rev2))
    assert (first.status, second.status, second.revision) == ("superseded", "sent", 2)
    assert first.total == original_total and second.total == D("850000.0000")
    assert first.quote_number == second.quote_number
    assert db.scalar(select(func.count()).where(QuotationItem.quotation_id == first.id)) == 1


def test_accept_creates_exactly_one_order(signed_in, db, setup):
    qid = create(signed_in, setup)
    post_form(signed_in, f"/admin/quotations/{qid}/send", {})
    response = post_form(
        signed_in, f"/admin/quotations/{qid}/accept", {"buyer_po_reference": "PO-778"}
    )
    order = db.get(SalesOrder, uuid.UUID(location_id(response)))
    assert order.order_number.startswith("SO-") and order.buyer_po_reference == "PO-778"
    assert order.total == D("875000.0000") and order.currency == "INR"
    item = db.scalar(select(SalesOrderItem))
    assert (item.quantity, item.unit_price) == (D("5000.000"), D("175.0000"))
    db.expire_all()
    assert db.get(Quotation, uuid.UUID(qid)).status == "accepted"
    assert db.get(Enquiry, setup["enquiry"].id).status == "converted"

    again = post_form(signed_in, f"/admin/quotations/{qid}/accept", {})
    assert again.headers["location"] == f"/admin/quotations/{qid}"
    assert db.scalar(select(func.count()).select_from(SalesOrder)) == 1


def test_expired_quotation_cannot_be_accepted(signed_in, db, setup):
    qid = create(signed_in, setup)
    post_form(signed_in, f"/admin/quotations/{qid}/send", {})
    quotation = db.get(Quotation, uuid.UUID(qid))
    quotation.valid_until = TODAY - timedelta(days=1)
    db.commit()
    post_form(signed_in, f"/admin/quotations/{qid}/accept", {})
    assert db.scalar(select(func.count()).select_from(SalesOrder)) == 0
    assert "expired" in signed_in.get(f"/admin/quotations/{qid}").text


def test_draft_cannot_be_accepted(signed_in, db, setup):
    qid = create(signed_in, setup)
    post_form(signed_in, f"/admin/quotations/{qid}/accept", {})
    assert db.scalar(select(func.count()).select_from(SalesOrder)) == 0


def pdf_text(client, qid) -> str:
    response = client.get(f"/admin/quotations/{qid}/pdf")
    assert response.headers["content-type"] == "application/pdf"
    return "\n".join(page.extract_text() for page in PdfReader(io.BytesIO(response.content)).pages)


def test_pdf_shows_prices_but_never_costs_or_suppliers(signed_in, setup):
    qid = create(signed_in, setup)
    post_form(signed_in, f"/admin/quotations/{qid}/send", {})
    text = pdf_text(signed_in, qid)
    assert "175.00" in text and "875,000.00" in text and "Malabar Exports" in text
    assert "Delivered to Kochi warehouse" in text
    for secret in ("138", "140.00", "Salem", "Erode", "margin", "Margin", "cost", "Cost"):
        assert secret not in text, secret


def test_pdf_has_draft_mark_until_company_details_complete(signed_in, db, setup):
    qid = create(signed_in, setup)
    assert "DRAFT" in pdf_text(signed_in, qid)  # unsent draft
    post_form(signed_in, f"/admin/quotations/{qid}/send", {})
    text = pdf_text(signed_in, qid)
    assert "company details not confirmed" in text and "[TBC]" in text

    db.add(CompanySettings(display_name="Laxman & Co", legal_name="Laxman & Co LLP",
                           address_line1="1 Market Road", city="Bengaluru", country="India",
                           email="sales@laxman.example"))  # fmt: skip
    db.commit()
    text = pdf_text(signed_in, qid)
    assert "DRAFT" not in text and "Laxman & Co LLP" in text


def test_quotation_list_and_enquiry_links(signed_in, setup):
    qid = create(signed_in, setup)
    assert "QT-" in signed_in.get("/admin/quotations").text
    page = signed_in.get(f"/admin/enquiries/{setup['enquiry'].id}").text
    assert f"/admin/quotations/{qid}" in page


def test_settings_validation(signed_in, db):
    bad = post_form(signed_in, "/admin/settings/company", {"display_name": "Laxman & Co",
                    "base_currency": "INR", "gstin": "12ABC"})  # fmt: skip
    assert bad.status_code == 422
    good = post_form(signed_in, "/admin/settings/company", {"display_name": "Laxman & Co",
                     "base_currency": "inr", "bank_ifsc": "hdfc0001234"})  # fmt: skip
    assert good.status_code == 303
    company = db.scalar(select(CompanySettings))
    assert company.bank_ifsc == "HDFC0001234" and company.legal_name is None
