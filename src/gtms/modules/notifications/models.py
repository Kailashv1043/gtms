import uuid
from datetime import datetime

from sqlalchemy import DateTime, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from gtms.db import Base, Timestamps, UUIDPk, fk


class Notification(UUIDPk, Timestamps, Base):
    """An alert for the action queue: unanswered RFQ, expiring quote, overdue
    payment and so on (blueprint §10)."""

    __tablename__ = "notifications"

    user_id: Mapped[uuid.UUID | None] = fk("users.id", ondelete="CASCADE")
    kind: Mapped[str] = mapped_column(String(60), index=True)
    title: Mapped[str] = mapped_column(String(200))
    body: Mapped[str | None] = mapped_column(Text)
    entity_type: Mapped[str | None] = mapped_column(String(40))
    entity_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
