import uuid
from datetime import UTC, datetime

from sqlalchemy import func, or_, select, update
from sqlalchemy.orm import Session

from gtms.audit.models import record
from gtms.modules.buyers.models import Buyer, BuyerContact
from gtms.modules.buyers.schemas import BuyerForm, ContactForm
from gtms.web.forms import FormError


def search_buyers(q: str | None, status: str | None, archived: bool):
    stmt = select(Buyer).order_by(Buyer.company_name)
    stmt = stmt.where(Buyer.archived_at.is_not(None) if archived else Buyer.archived_at.is_(None))
    if q:
        like = f"%{q}%"
        contact_match = select(BuyerContact.buyer_id).where(
            or_(BuyerContact.name.ilike(like), BuyerContact.email.ilike(like))
        )
        stmt = stmt.where(
            or_(
                Buyer.company_name.ilike(like),
                Buyer.email.ilike(like),
                Buyer.country.ilike(like),
                Buyer.id.in_(contact_match),
            )
        )
    if status:
        stmt = stmt.where(Buyer.status == status)
    return stmt


def buyer_choices(db: Session) -> list[tuple[str, str]]:
    buyers = db.scalars(
        select(Buyer).where(Buyer.archived_at.is_(None)).order_by(Buyer.company_name)
    )
    return [(str(b.id), f"{b.company_name} ({b.country})") for b in buyers]


def save_buyer(
    db: Session, form: BuyerForm, actor_id: uuid.UUID | None, buyer: Buyer | None = None
) -> Buyer:
    name = form.company_name.strip()
    duplicate = select(Buyer.id).where(
        func.lower(Buyer.company_name) == name.lower(),
        func.lower(Buyer.country) == form.country.strip().lower(),
        Buyer.archived_at.is_(None),
    )
    if buyer:
        duplicate = duplicate.where(Buyer.id != buyer.id)
    if db.scalar(duplicate):
        raise FormError("company_name", "A buyer with this name in this country already exists.")
    created = buyer is None
    buyer = buyer or Buyer()
    for field, value in form.model_dump().items():
        setattr(buyer, field, value.strip() if isinstance(value, str) else value)
    if buyer.email:
        buyer.email = buyer.email.lower()
    db.add(buyer)
    db.flush()
    record(
        db,
        "buyer.created" if created else "buyer.updated",
        actor_id=actor_id,
        entity_type="buyer",
        entity_id=buyer.id,
    )
    return buyer


def archive_buyer(db: Session, buyer: Buyer, actor_id: uuid.UUID) -> None:
    buyer.archived_at = datetime.now(UTC)
    record(db, "buyer.archived", actor_id=actor_id, entity_type="buyer", entity_id=buyer.id)


def contacts(db: Session, buyer_id: uuid.UUID) -> list[BuyerContact]:
    return list(
        db.scalars(
            select(BuyerContact)
            .where(BuyerContact.buyer_id == buyer_id)
            .order_by(BuyerContact.is_primary.desc(), BuyerContact.name)
        )
    )


def _clear_primary(db: Session, buyer_id: uuid.UUID) -> None:
    db.execute(
        update(BuyerContact)
        .where(BuyerContact.buyer_id == buyer_id, BuyerContact.is_primary.is_(True))
        .values(is_primary=False)
    )


def add_contact(
    db: Session, buyer: Buyer, form: ContactForm, actor_id: uuid.UUID | None
) -> BuyerContact:
    """The first contact becomes primary automatically; at most one is primary
    (also enforced by a partial unique index)."""
    has_contacts = db.scalar(
        select(func.count()).select_from(BuyerContact).where(BuyerContact.buyer_id == buyer.id)
    )
    primary = form.is_primary or not has_contacts
    if primary:
        _clear_primary(db, buyer.id)
    contact = BuyerContact(buyer_id=buyer.id, **form.model_dump(exclude={"is_primary"}))
    contact.is_primary = primary
    if contact.email:
        contact.email = contact.email.lower()
    db.add(contact)
    db.flush()
    record(
        db,
        "buyer.contact_added",
        actor_id=actor_id,
        entity_type="buyer",
        entity_id=buyer.id,
        details={"contact_id": str(contact.id)},
    )
    return contact


def make_primary(db: Session, contact: BuyerContact, actor_id: uuid.UUID) -> None:
    _clear_primary(db, contact.buyer_id)
    db.flush()
    contact.is_primary = True
    record(
        db,
        "buyer.primary_contact_changed",
        actor_id=actor_id,
        entity_type="buyer",
        entity_id=contact.buyer_id,
        details={"contact_id": str(contact.id)},
    )


def remove_contact(db: Session, contact: BuyerContact, actor_id: uuid.UUID) -> None:
    buyer_id = contact.buyer_id
    was_primary = contact.is_primary
    db.delete(contact)
    db.flush()
    if was_primary:
        successor = db.scalar(
            select(BuyerContact)
            .where(BuyerContact.buyer_id == buyer_id)
            .order_by(BuyerContact.created_at)
            .limit(1)
        )
        if successor:
            successor.is_primary = True
    record(
        db,
        "buyer.contact_removed",
        actor_id=actor_id,
        entity_type="buyer",
        entity_id=buyer_id,
        details={"contact_id": str(contact.id)},
    )


def find_buyer_by_email(db: Session, email: str) -> Buyer | None:
    email = email.strip().lower()
    via_contact = select(BuyerContact.buyer_id).where(func.lower(BuyerContact.email) == email)
    return db.scalar(
        select(Buyer)
        .where(
            Buyer.archived_at.is_(None),
            or_(func.lower(Buyer.email) == email, Buyer.id.in_(via_contact)),
        )
        .order_by(Buyer.created_at)
        .limit(1)
    )
