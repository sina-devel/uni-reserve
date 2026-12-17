"""Tables owned by the booking module. Constraints mirror architecture.md §7.1."""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    Uuid,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, ExcludeConstraint
from sqlalchemy.orm import Mapped, mapped_column

from services.platform.db import Base

_PERIOD = func.tstzrange(text("start_at"), text("end_at"), text("'[)'"))
_ACTIVE = "state IN ('PENDING', 'CONFIRMED', 'CHECKED_IN')"


class Booking(Base):
    __tablename__ = "bookings"
    __table_args__ = (
        # INV-3: well-formed interval and quantity (quantity <= capacity is checked under lock)
        CheckConstraint("start_at < end_at", name="start_before_end"),
        CheckConstraint(
            "mod(extract(epoch FROM start_at)::bigint, 900) = 0"
            " AND mod(extract(epoch FROM end_at)::bigint, 900) = 0",
            name="aligned_15_min",
        ),
        CheckConstraint("end_at - start_at <= interval '14 days'", name="max_14_days"),
        CheckConstraint("quantity >= 1", name="quantity_positive"),
        CheckConstraint(
            "state IN ('PENDING', 'CONFIRMED', 'CHECKED_IN', 'COMPLETED',"
            " 'REJECTED', 'CANCELLED', 'EXPIRED', 'NO_SHOW')",
            name="state_values",
        ),
        # INV-4: no self-overlap among active bookings
        ExcludeConstraint(
            (text("user_id"), "="),
            (text("resource_id"), "="),
            (_PERIOD, "&&"),
            name="ex_bookings_no_self_overlap",
            using="gist",
            where=text(_ACTIVE),
        ),
        Index("ix_bookings_resource_period", text("resource_id"), _PERIOD, postgresql_using="gist"),
        Index("ix_bookings_state_start", "state", "start_at"),
        Index("ix_bookings_user_start", "user_id", "start_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    resource_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("resources.id"))
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    start_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    end_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    quantity: Mapped[int] = mapped_column(Integer)
    purpose: Mapped[str | None] = mapped_column(String(500))
    state: Mapped[str] = mapped_column(String(20))
    cancel_reason: Mapped[str | None] = mapped_column(String(20))
    late_cancellation: Mapped[bool] = mapped_column(Boolean, default=False)
    decision_comment: Mapped[str | None] = mapped_column(Text)
    override: Mapped[bool] = mapped_column(Boolean, default=False)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    version: Mapped[int] = mapped_column(Integer, default=1)


class MaintenanceBlock(Base):
    __tablename__ = "maintenance_blocks"
    __table_args__ = (
        CheckConstraint("start_at < end_at", name="start_before_end"),
        Index(
            "ix_maintenance_resource_period", text("resource_id"), _PERIOD, postgresql_using="gist"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    resource_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("resources.id"))
    start_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    end_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    reason: Mapped[str] = mapped_column(String(500))
    created_by: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class IdempotencyKey(Base):
    """INV-6: one key per user maps to at most one booking; the response is replayed."""

    __tablename__ = "idempotency_keys"

    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), primary_key=True)
    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    request_hash: Mapped[str] = mapped_column(String(64))
    booking_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("bookings.id"))
    status_code: Mapped[int] = mapped_column(Integer)
    response_body: Mapped[dict[str, Any]] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
