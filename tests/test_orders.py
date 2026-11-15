import threading
import time
import uuid

import pytest
from sqlalchemy import func, select

from gtms.db import get_session
from gtms.modules.orders.models import SalesOrder
from gtms.modules.orders.schemas import AcceptForm
from gtms.modules.orders.service import convert_quotation
from gtms.web.forms import FormError
from tests.conftest import location_id, post_form
from tests.test_quotations import create, setup  # noqa: F401  (fixture)


@pytest.fixture
def sent_quotation(signed_in, setup):  # noqa: F811
    qid = create(signed_in, setup)
    post_form(signed_in, f"/admin/quotations/{qid}/send", {})
    return uuid.UUID(qid)


def test_concurrent_accepts_create_one_order(db, owner, sent_quotation):
    """The first accept holds a row lock; the second waits, then sees 'accepted'."""
    first = get_session()
    convert_quotation(first, sent_quotation, AcceptForm(), owner.id)  # lock held, not committed
    outcome = {}

    def second_accept():
        with get_session() as second:
            try:
                convert_quotation(second, sent_quotation, AcceptForm(), owner.id)
                second.commit()
                outcome["result"] = "created"
            except FormError as exc:
                second.rollback()
                outcome["result"] = str(exc)

    thread = threading.Thread(target=second_accept)
    thread.start()
    time.sleep(0.5)
    assert thread.is_alive(), "second accept should be waiting on the row lock"
    first.commit()
    first.close()
    thread.join(timeout=10)
    assert "already been converted" in outcome["result"]
    assert db.scalar(select(func.count()).select_from(SalesOrder)) == 1


def accept(client, qid):
    return location_id(post_form(client, f"/admin/quotations/{qid}/accept", {}))


def test_order_details_can_be_edited(signed_in, db, sent_quotation):
    oid = accept(signed_in, sent_quotation)
    response = post_form(
        signed_in,
        f"/admin/sales-orders/{oid}",
        {"buyer_po_reference": "PO-9", "expected_delivery_on": "2026-12-20", "notes": "Call first"},
    )
    assert response.status_code == 303
    order = db.get(SalesOrder, uuid.UUID(oid))
    assert (order.buyer_po_reference, str(order.expected_delivery_on)) == ("PO-9", "2026-12-20")


def test_cancel_needs_a_reason(signed_in, db, sent_quotation):
    oid = accept(signed_in, sent_quotation)
    post_form(signed_in, f"/admin/sales-orders/{oid}/cancel", {"reason": ""})
    assert db.get(SalesOrder, uuid.UUID(oid)).fulfillment_status == "open"
    post_form(signed_in, f"/admin/sales-orders/{oid}/cancel", {"reason": "Buyer withdrew"})
    db.expire_all()
    order = db.get(SalesOrder, uuid.UUID(oid))
    assert order.fulfillment_status == "cancelled" and "Buyer withdrew" in order.notes
    # A cancelled order can't be edited.
    post_form(signed_in, f"/admin/sales-orders/{oid}", {"buyer_po_reference": "X"})
    db.expire_all()
    assert db.get(SalesOrder, uuid.UUID(oid)).buyer_po_reference is None


def test_order_pages_render(signed_in, sent_quotation):
    oid = accept(signed_in, sent_quotation)
    assert "SO-" in signed_in.get("/admin/sales-orders").text
    page = signed_in.get(f"/admin/sales-orders/{oid}").text
    assert "Turmeric, whole fingers" in page and "INR 875,000.00" in page
