from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from zoneinfo import ZoneInfo

from fastapi.templating import Jinja2Templates

from gtms.auth.deps import csrf_token
from gtms.config import settings
from gtms.modules.enquiries.service import OPEN_STATUSES
from gtms.modules.orders.service import CLOSED_FULFILLMENT
from gtms.modules.quotations.service import margin_percent

WEB_DIR = Path(__file__).parent
FLASH_KEY = "flash"

templates = Jinja2Templates(directory=WEB_DIR / "templates")


def pop_flashes(request) -> list[dict[str, str]]:
    return request.session.pop(FLASH_KEY, [])


def fmt_number(value: Decimal | int | float | None, places: int | None = None) -> str:
    """Thousands separators; trailing zeros dropped unless `places` is given."""
    if value is None:
        return ""
    value = Decimal(value)
    if places is not None:
        return f"{value:,.{places}f}"
    text = f"{value:,f}"
    return text.rstrip("0").rstrip(".") if "." in text else text


def fmt_money(value: Decimal | None, currency: str | None = None) -> str:
    if value is None:
        return ""
    amount = fmt_number(value, 2)
    return f"{currency} {amount}" if currency else amount


def fmt_date(value: date | datetime | None) -> str:
    if value is None:
        return ""
    if isinstance(value, datetime):
        value = value.astimezone(ZoneInfo(settings.timezone))
        return value.strftime("%d %b %Y, %H:%M")
    return value.strftime("%d %b %Y")


def label(value: str | None) -> str:
    """'supplier_sourcing' -> 'Supplier sourcing'."""
    return (value or "").replace("_", " ").capitalize()


templates.env.globals.update(
    csrf_token=csrf_token,
    pop_flashes=pop_flashes,
    today=date.today,
    # Shared status sets, so templates never hardcode their own copies.
    open_enquiry_statuses=[s.value for s in OPEN_STATUSES],
    closed_fulfillment=[s.value for s in CLOSED_FULFILLMENT],
    quote_margin=margin_percent,
)
templates.env.filters.update(number=fmt_number, money=fmt_money, date=fmt_date, label=label)
