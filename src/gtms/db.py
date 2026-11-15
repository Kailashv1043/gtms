import enum
import uuid
from collections.abc import Iterator
from datetime import datetime
from functools import cache

from sqlalchemy import DateTime, Engine, ForeignKey, MetaData, create_engine, func
from sqlalchemy import Enum as SAEnum
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column

from gtms.config import settings

# Deterministic constraint names, so Alembic migrations can drop and alter them.
NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)


class UUIDPk:
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)


class Timestamps:
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class SoftDelete:
    """Business records are archived, never hard-deleted (blueprint §5, rule 8)."""

    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


def fk(target: str, *, ondelete: str = "RESTRICT", index: bool = True, **kwargs):
    """Foreign key with an explicit delete rule. RESTRICT unless the child is owned
    by the parent (line items, contacts), in which case pass ondelete="CASCADE"."""
    return mapped_column(ForeignKey(target, ondelete=ondelete), index=index, **kwargs)


def enum_column(enum_cls: type[enum.StrEnum], **kwargs):
    """A StrEnum stored as VARCHAR with a CHECK constraint listing the allowed values.
    Transitions between values are validated in each module's service layer."""
    return mapped_column(
        SAEnum(
            enum_cls,
            native_enum=False,
            create_constraint=True,
            length=32,
            validate_strings=True,
            values_callable=lambda e: [m.value for m in e],
            name=_snake(enum_cls.__name__),
        ),
        **kwargs,
    )


def _snake(name: str) -> str:
    return "".join(f"_{c.lower()}" if c.isupper() else c for c in name).lstrip("_")


@cache
def get_engine() -> Engine:
    # Register every model before any session flushes; otherwise a foreign key to
    # a module nobody imported yet (e.g. documents) can't be resolved.
    import gtms.models  # noqa: F401

    return create_engine(settings.database_url, pool_pre_ping=True)


def get_session() -> Session:
    return Session(get_engine(), expire_on_commit=False)


def get_db() -> Iterator[Session]:
    with get_session() as session:
        yield session
