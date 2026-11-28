"""Hand-entered club events and the append-only activity log.

Event times are stored as naive UTC; the API converts to and from the club's
local timezone (`club_timezone`).
"""

from datetime import datetime

from sqlalchemy import DateTime, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class Event(Base):
    __tablename__ = "events"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    starts_at: Mapped[datetime] = mapped_column(DateTime, index=True)
    ends_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    # draft | confirmed | cancelled — enforced by the API, stored as a plain string.
    status: Mapped[str] = mapped_column(String(16), default="draft")
    expected_attendance: Mapped[int | None] = mapped_column(Integer, nullable=True)
    line_up: Mapped[str | None] = mapped_column(String(2000), nullable=True)
    promoter_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    promoter_phone: Mapped[str | None] = mapped_column(String(40), nullable=True)
    promoter_email: Mapped[str | None] = mapped_column(String(254), nullable=True)
    description: Mapped[str | None] = mapped_column(String(5000), nullable=True)
    internal_notes: Mapped[str | None] = mapped_column(String(5000), nullable=True)


class ActivityLog(Base):
    """Who changed which record, and when. Rows are only ever inserted."""

    __tablename__ = "activity_log"
    __table_args__ = (Index("ix_activity_log_record", "record_type", "record_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(32))
    action: Mapped[str] = mapped_column(String(32))
    record_type: Mapped[str] = mapped_column(String(32))
    record_id: Mapped[int] = mapped_column(Integer)
    occurred_at: Mapped[datetime] = mapped_column(DateTime)
    # JSON array of the changed API field names, sorted; null on create.
    changed_fields: Mapped[str | None] = mapped_column(Text, nullable=True)
