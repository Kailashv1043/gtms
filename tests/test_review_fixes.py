"""Regressions from the redesign code review: balance figures must agree with
the lists they link to."""

import uuid
from datetime import date, timedelta

from gtms.modules.enquiries.models import Enquiry, FollowUp
from gtms.modules.orders.models import SalesOrder
from gtms.modules.orders.service import balance_counts as order_counts
from gtms.modules.quotations.models import Quotation
from gtms.modules.quotations.service import balance_counts as quote_counts
from gtms.web import overview
from tests.conftest import location_id, post_form
from tests.test_quotations import create, setup  # noqa: F401  (fixture)

TODAY = date.today()


def test_follow_up_queue_skips_closed_enquiries(db, owner, setup):  # noqa: F811
    enquiry = setup["enquiry"]
    db.add(FollowUp(entity_type="enquiry", entity_id=enquiry.id, due_on=TODAY - timedelta(days=1)))
    db.commit()
    assert len(overview.follow_ups_due(db, TODAY)) == 1
    db.get(Enquiry, enquiry.id).status = "lost"
    db.commit()
    assert overview.follow_ups_due(db, TODAY) == []


def test_awaiting_and_expired_never_double_count(signed_in, db, setup):  # noqa: F811
    live = create(signed_in, setup)
    post_form(signed_in, f"/admin/quotations/{live}/send", {})
    stale = create(signed_in, setup)
    post_form(signed_in, f"/admin/quotations/{stale}/send", {})
    db.get(Quotation, uuid.UUID(stale)).valid_until = TODAY - timedelta(days=1)
    db.commit()
    assert {k: v for k, v in quote_counts(db, TODAY).items() if k in ("sent", "expired")} == {
        "sent": 1,
        "expired": 1,
    }
    assert overview.counts(db, TODAY)["awaiting_answer"] == 1


def test_sent_quote_without_validity_is_awaiting(signed_in, db, setup):  # noqa: F811
    qid = create(signed_in, setup)
    post_form(signed_in, f"/admin/quotations/{qid}/send", {})
    db.get(Quotation, uuid.UUID(qid)).valid_until = None
    db.commit()
    assert overview.counts(db, TODAY)["awaiting_answer"] == 1
    assert len(overview.quotations_awaiting(db, TODAY)) == 1


def test_cancelled_orders_are_not_unpaid(signed_in, db, setup):  # noqa: F811
    qid = create(signed_in, setup)
    post_form(signed_in, f"/admin/quotations/{qid}/send", {})
    oid = location_id(post_form(signed_in, f"/admin/quotations/{qid}/accept", {}))
    assert order_counts(db)["unpaid"] == 1
    post_form(signed_in, f"/admin/sales-orders/{oid}/cancel", {"reason": "Buyer withdrew"})
    db.expire_all()
    assert db.get(SalesOrder, uuid.UUID(oid)).fulfillment_status == "cancelled"
    counts = order_counts(db)
    assert (counts["unpaid"], counts["active"]) == (0, 0)
    page = signed_in.get("/admin/sales-orders?payment=unpaid").text
    assert "No sales orders match." in page


def test_accepted_quote_does_not_say_expired(signed_in, db, setup):  # noqa: F811
    qid = create(signed_in, setup)
    post_form(signed_in, f"/admin/quotations/{qid}/send", {})
    post_form(signed_in, f"/admin/quotations/{qid}/accept", {})
    db.get(Quotation, uuid.UUID(qid)).valid_until = TODAY - timedelta(days=10)
    db.commit()
    page = signed_in.get(f"/admin/quotations/{qid}").text
    balance = page.split('aria-label="Balance"')[1].split("</div>")[0]
    assert "expired" not in balance and "Accepted" in balance
