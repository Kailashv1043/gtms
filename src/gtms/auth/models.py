import uuid
from datetime import datetime

from sqlalchemy import DateTime, String
from sqlalchemy.orm import Mapped, mapped_column

from gtms.db import Base, Timestamps, UUIDPk, fk

OWNER_ROLE = "owner"


class User(UUIDPk, Timestamps, Base):
    __tablename__ = "users"

    name: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(320), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    is_active: Mapped[bool] = mapped_column(default=True)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Role(UUIDPk, Timestamps, Base):
    """RBAC foundation. Only the owner role is used in v1 (blueprint §3.12)."""

    __tablename__ = "roles"

    name: Mapped[str] = mapped_column(String(50), unique=True)
    description: Mapped[str | None] = mapped_column(String(255))


class UserRole(Base):
    __tablename__ = "user_roles"

    user_id: Mapped[uuid.UUID] = fk("users.id", ondelete="CASCADE", primary_key=True)
    role_id: Mapped[uuid.UUID] = fk("roles.id", ondelete="CASCADE", primary_key=True)
