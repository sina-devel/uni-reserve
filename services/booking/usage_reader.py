"""Implements policy's UsageReader port: GPU-hours booked per user, GPU class and week (BR-5)."""

from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from services.booking.models import Booking
from services.booking.state_machine import CHECKED_IN, COMPLETED, CONFIRMED, NO_SHOW, PENDING
from services.catalog.api import resource_ids

# Hours count against the quota while held or once consumed. A no-show still counts:
# the GPUs were blocked for others. Cancelled, rejected and expired bookings do not.
COUNTED_STATES = (PENDING, CONFIRMED, CHECKED_IN, COMPLETED, NO_SHOW)


class BookingUsageReader:
    def gpu_hours(
        self,
        session: Session,
        user_id: str,
        category: str,
        week_start: datetime,
        week_end: datetime,
    ) -> float:
        ids = resource_ids(session, category=category)
        if not ids:
            return 0.0
        hours = Booking.quantity * func.extract("epoch", Booking.end_at - Booking.start_at) / 3600
        total = session.scalar(
            select(func.coalesce(func.sum(hours), 0)).where(
                Booking.user_id == user_id,
                Booking.resource_id.in_(ids),
                Booking.state.in_(COUNTED_STATES),
                Booking.start_at >= week_start,
                Booking.start_at < week_end,
            )
        )
        return float(total or 0)
