from decimal import Decimal as D

import pytest

from gtms.modules.quotations.costing import (
    CostingError,
    LineCost,
    actual_margin,
    suggested_price,
    totals,
)


def test_unit_cost_adds_purchase_and_components():
    cost = LineCost(
        purchase_price=D("142.50"),
        components={"packaging": D("3.20"), "inland_transport": D("1.80")},
    )
    assert cost.unit_cost_base() == D("147.5000")


def test_foreign_purchase_is_converted_at_its_rate():
    cost = LineCost(purchase_price=D("1.75"), purchase_currency="USD", purchase_fx_rate=D("84.5"))
    assert cost.unit_cost_base() == D("147.8750")


def test_foreign_purchase_without_rate_is_rejected():
    with pytest.raises(CostingError, match="exchange rate"):
        LineCost(purchase_price=D("1.75"), purchase_currency="USD").unit_cost_base()


def test_margin_is_on_the_selling_price():
    # 20% margin on a cost of 80 gives a price of 100, not 96 (that would be markup).
    assert suggested_price(D("80"), D("20"), "INR", None) == D("100.00")
    assert actual_margin(D("100"), D("80"), "INR", None) == D("20.0000")


def test_price_in_foreign_currency():
    # cost 147.50 INR, 20% margin -> 184.375 INR -> / 84.50 = 2.1820 -> 2.18 USD
    assert suggested_price(D("147.50"), D("20"), "USD", D("84.50")) == D("2.18")


def test_rounding_is_half_up():
    assert suggested_price(D("0.995"), D("0"), "INR", None) == D("1.00")


def test_margin_of_100_or_more_is_rejected():
    with pytest.raises(CostingError, match="below 100%"):
        suggested_price(D("80"), D("100"), "INR", None)


def test_quoting_in_usd_needs_a_rate():
    with pytest.raises(CostingError, match="exchange rate"):
        suggested_price(D("80"), D("20"), "USD", None)


def test_overridden_price_recomputes_the_margin():
    # Sold at 2.10 USD with cost 147.50 INR at 84.50: revenue 177.45, margin 16.88%.
    assert actual_margin(D("2.10"), D("147.50"), "USD", D("84.50")) == D("16.8780")


def test_totals_charges_pass_through_and_discount_cuts_margin():
    result = totals(
        [(D("1000"), D("100"), D("80")), (D("10"), D("55.555"), D("50"))],
        charges=D("500"),
        discount=D("100"),
        currency="INR",
        fx_rate=None,
    )
    assert result.subtotal == D("100555.55")
    assert result.total == D("100955.55")
    assert result.cost_base == D("80500.0000")
    assert result.margin_base == D("19955.5500")  # (subtotal - discount) - cost


def test_discount_larger_than_total_is_rejected():
    with pytest.raises(CostingError):
        totals([(D("1"), D("10"), D("5"))], D("0"), D("11"), "INR", None)


def test_breakdown_round_trips_without_floats():
    cost = LineCost(
        purchase_price=D("1.75"),
        purchase_currency="USD",
        purchase_fx_rate=D("84.5"),
        components={"freight": D("2.25")},
        source_offer_item_id="abc",
    )
    data = cost.breakdown()
    assert data["purchase"]["price"] == "1.75" and data["components"]["freight"] == "2.25"
    assert LineCost.from_breakdown(data).unit_cost_base() == cost.unit_cost_base()
