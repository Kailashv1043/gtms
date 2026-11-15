"""Quotation costing (blueprint §3.5). Pure functions, Decimal only.

All costs are per unit, in the company base currency (INR). `fx_rate` values
are base-currency units per one unit of the foreign currency, e.g. 84.50 for
USD when 1 USD = 84.50 INR.

Margin is margin on the selling price: a 20% margin means profit is 20% of
the price, so price = cost / (1 - 0.20).
"""

from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal

BASE_CURRENCY = "INR"
CENT = Decimal("0.01")
STORED = Decimal("0.0001")
HUNDRED = Decimal(100)

# Per-unit cost components, in the order the costing sheet shows them.
COMPONENTS = [
    ("packaging", "Packaging"),
    ("inland_transport", "Inland transport"),
    ("inspection", "Inspection and testing"),
    ("freight", "Freight"),
    ("insurance", "Insurance"),
    ("bank_charges", "Bank charges"),
    ("other", "Other"),
]
COMPONENT_KEYS = [key for key, _ in COMPONENTS]


class CostingError(ValueError):
    pass


def money(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def stored(value: Decimal) -> Decimal:
    return value.quantize(STORED, rounding=ROUND_HALF_UP)


def to_base(amount: Decimal, currency: str, fx_rate: Decimal | None) -> Decimal:
    if currency == BASE_CURRENCY:
        return amount
    if not fx_rate or fx_rate <= 0:
        raise CostingError(f"Enter the {currency} to {BASE_CURRENCY} exchange rate.")
    return amount * fx_rate


@dataclass
class LineCost:
    """The inputs behind one line's landed cost."""

    purchase_price: Decimal | None = None  # per unit, in purchase_currency
    purchase_currency: str = BASE_CURRENCY
    purchase_fx_rate: Decimal | None = None
    components: dict[str, Decimal] = field(default_factory=dict)  # per unit, base currency
    source_offer_item_id: str | None = None

    def unit_cost_base(self) -> Decimal:
        total = Decimal(0)
        if self.purchase_price is not None:
            total += to_base(self.purchase_price, self.purchase_currency, self.purchase_fx_rate)
        for key in COMPONENT_KEYS:
            total += self.components.get(key) or Decimal(0)
        return stored(total)

    def breakdown(self) -> dict:
        """JSON-safe snapshot. Amounts are strings so no float ever creeps in."""

        def s(value):
            return None if value is None else str(value)

        return {
            "source_offer_item_id": self.source_offer_item_id,
            "purchase": {
                "price": s(self.purchase_price),
                "currency": self.purchase_currency,
                "fx_rate": s(self.purchase_fx_rate),
            },
            "components": {k: s(self.components.get(k)) for k in COMPONENT_KEYS},
        }

    @classmethod
    def from_breakdown(cls, data: dict | None) -> "LineCost":
        data = data or {}
        purchase = data.get("purchase") or {}

        def d(value):
            return None if value in (None, "") else Decimal(value)

        return cls(
            purchase_price=d(purchase.get("price")),
            purchase_currency=purchase.get("currency") or BASE_CURRENCY,
            purchase_fx_rate=d(purchase.get("fx_rate")),
            components={
                k: d(v) for k, v in (data.get("components") or {}).items() if d(v) is not None
            },
            source_offer_item_id=data.get("source_offer_item_id"),
        )


def suggested_price(
    unit_cost_base: Decimal, margin_percent: Decimal, currency: str, fx_rate: Decimal | None
) -> Decimal:
    """Selling price per unit in the quotation currency for a target margin."""
    if margin_percent >= HUNDRED:
        raise CostingError("A margin must be below 100%.")
    if margin_percent < 0:
        raise CostingError("A margin can't be negative. Enter the price directly instead.")
    price_base = unit_cost_base / (1 - margin_percent / HUNDRED)
    if currency == BASE_CURRENCY:
        return money(price_base)
    if not fx_rate or fx_rate <= 0:
        raise CostingError(f"Enter the {currency} to {BASE_CURRENCY} exchange rate.")
    return money(price_base / fx_rate)


def actual_margin(
    unit_price: Decimal, unit_cost_base: Decimal, currency: str, fx_rate: Decimal | None
) -> Decimal | None:
    """Margin % on the selling price actually charged. None when the price is 0."""
    price_base = to_base(unit_price, currency, fx_rate)
    if price_base == 0:
        return None
    return stored((price_base - unit_cost_base) / price_base * HUNDRED)


@dataclass
class Totals:
    subtotal: Decimal
    total: Decimal
    cost_base: Decimal
    margin_base: Decimal  # profit in base currency before charges/discount effects
    margin_percent: Decimal | None


def totals(
    lines: list[tuple[Decimal, Decimal, Decimal | None]],
    charges: Decimal,
    discount: Decimal,
    currency: str,
    fx_rate: Decimal | None,
) -> Totals:
    """`lines` are (quantity, unit_price, unit_cost_base). Charges are passed on
    to the buyer at cost, so only the discount reduces the margin."""
    subtotal = sum((money(q * p) for q, p, _ in lines), Decimal(0))
    total = subtotal + charges - discount
    if total < 0:
        raise CostingError("The discount can't exceed the subtotal plus charges.")
    cost_base = sum((q * (c or Decimal(0)) for q, _, c in lines), Decimal(0))
    revenue_base = to_base(subtotal - discount, currency, fx_rate)
    margin_base = revenue_base - cost_base
    margin_percent = stored(margin_base / revenue_base * HUNDRED) if revenue_base else None
    return Totals(
        subtotal=money(subtotal),
        total=money(total),
        cost_base=stored(cost_base),
        margin_base=stored(margin_base),
        margin_percent=margin_percent,
    )
