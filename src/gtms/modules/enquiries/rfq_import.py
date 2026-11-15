"""Import quote requests from the public website (D:\\Laxman\\laxman-and-co).

The site's API exposes `GET /v1/admin/rfq` behind an API key. Requests are
fetched first and only then written, so a network or auth failure changes
nothing. Each request is matched by its reference ID, so re-running never
creates duplicates.
"""

from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any

import httpx
from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from gtms.config import settings
from gtms.modules.buyers.models import Buyer, BuyerContact, BuyerType
from gtms.modules.buyers.schemas import BuyerForm, ContactForm
from gtms.modules.buyers.service import add_contact, find_buyer_by_email, save_buyer
from gtms.modules.catalogue.models import Product
from gtms.modules.enquiries.models import Enquiry, EnquirySource
from gtms.modules.enquiries.schemas import EnquiryForm, EnquiryItemForm
from gtms.modules.enquiries.service import create_enquiry
from gtms.web.forms import FormError

PAGE_SIZE = 100


class RfqImportError(Exception):
    """The website could not be reached or refused the request. Nothing was imported."""


@dataclass
class ImportResult:
    created: list[str] = field(default_factory=list)  # new enquiry numbers
    already_imported: int = 0
    new_buyers: int = 0
    failed: list[str] = field(default_factory=list)  # "<reference>: <reason>"


def website_client() -> httpx.Client:
    if not settings.website_api_url or not settings.website_api_key:
        raise RfqImportError(
            "Website import isn't set up. Add WEBSITE_API_URL and WEBSITE_API_KEY to .env "
            "(the key must match ADMIN_API_KEY on the website's API)."
        )
    return httpx.Client(
        base_url=settings.website_api_url.rstrip("/"),
        headers={"X-API-Key": settings.website_api_key},
        timeout=15,
    )


def fetch_rfqs(client: httpx.Client) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    after_id = 0
    while True:
        try:
            response = client.get(
                "/v1/admin/rfq", params={"after_id": after_id, "limit": PAGE_SIZE}
            )
        except httpx.HTTPError as exc:
            raise RfqImportError(f"Couldn't reach the website API ({exc}).") from exc
        if response.status_code in (401, 403):
            raise RfqImportError("The website API rejected the key. Check WEBSITE_API_KEY.")
        if response.status_code == 503:
            raise RfqImportError(
                "The website's admin API is switched off. Set ADMIN_API_KEY on the website's API."
            )
        if response.status_code != 200:
            raise RfqImportError(f"The website API answered {response.status_code}.")
        try:
            page = response.json()["items"]
        except (ValueError, KeyError, TypeError) as exc:
            raise RfqImportError("The website API sent an unexpected response.") from exc
        results.extend(page)
        if len(page) < PAGE_SIZE:
            return results
        after_id = page[-1]["id"]


def _parse_datetime(value: str | None) -> datetime | None:
    if not value:
        return None
    parsed = datetime.fromisoformat(value)
    # The site stores naive UTC timestamps when it runs on SQLite.
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)


def _buyer_for(db: Session, rfq: dict[str, Any], result: ImportResult) -> Buyer:
    email = rfq["email"].strip().lower()
    buyer = find_buyer_by_email(db, email)
    if buyer is None:
        buyer = db.scalar(
            select(Buyer).where(
                func.lower(Buyer.company_name) == rfq["company"].strip().lower(),
                func.lower(Buyer.country) == rfq["country"].strip().lower(),
                Buyer.archived_at.is_(None),
            )
        )
    if buyer is None:
        # The website form doesn't say what kind of buyer this is; the owner sets it.
        buyer = save_buyer(
            db,
            BuyerForm(
                company_name=rfq["company"], buyer_type=BuyerType.OTHER, country=rfq["country"]
            ),
            actor_id=None,
        )
        result.new_buyers += 1
    known = db.scalar(
        select(BuyerContact.id).where(
            BuyerContact.buyer_id == buyer.id, func.lower(BuyerContact.email) == email
        )
    )
    if not known:
        phone = rfq.get("phone_whatsapp")
        add_contact(
            db,
            buyer,
            ContactForm(name=rfq["name"], email=email, phone=phone, whatsapp=phone),
            actor_id=None,
        )
    return buyer


def _items(db: Session, rfq: dict[str, Any]) -> list[EnquiryItemForm]:
    products = {p.slug: p for p in db.scalars(select(Product).where(Product.archived_at.is_(None)))}
    items = []
    for raw in rfq.get("items") or []:
        slug = str(raw.get("slug", "")).strip()
        product = products.get(slug)
        try:
            quantity = Decimal(str(raw["quantity"])) if raw.get("quantity") is not None else None
        except InvalidOperation:
            quantity = None
        items.append(
            EnquiryItemForm(
                product_id=product.id if product else None,
                # Keep the slug as text when it doesn't match a GTMS product.
                description=None if product else f"Website product: {slug or 'unspecified'}",
                quantity=quantity,
                unit=raw.get("unit"),
            )
        )
    return items


def import_rfqs(db: Session, client: httpx.Client, actor_id=None) -> ImportResult:
    """Fetch every request, then add the new ones. The caller commits."""
    rfqs = fetch_rfqs(client)
    result = ImportResult()
    existing = set(
        db.scalars(
            select(Enquiry.external_reference).where(Enquiry.external_reference.is_not(None))
        )
    )
    for rfq in sorted(rfqs, key=lambda r: r["id"]):
        reference = rfq.get("reference_id")
        if not reference:
            result.failed.append(f"#{rfq.get('id')}: no reference ID")
            continue
        if reference in existing:
            result.already_imported += 1
            continue
        savepoint = db.begin_nested()
        try:
            buyer = _buyer_for(db, rfq, result)
            needed_by = rfq.get("needed_by")
            enquiry = create_enquiry(
                db,
                EnquiryForm(
                    buyer_id=buyer.id,
                    source=EnquirySource.WEBSITE,
                    delivery_point=rfq.get("delivery_point"),
                    needed_by=date.fromisoformat(needed_by) if needed_by else None,
                    notes=rfq.get("spec_notes"),
                ),
                _items(db, rfq),
                actor_id,
                external_reference=reference,
                received_at=_parse_datetime(rfq.get("created_at")),
            )
            savepoint.commit()
            existing.add(reference)
            result.created.append(enquiry.enquiry_number)
        except (FormError, ValidationError, KeyError, ValueError) as exc:
            savepoint.rollback()
            result.failed.append(f"{reference}: {exc}")
    return result
