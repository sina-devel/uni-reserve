"""Ports that policy needs from other modules, implemented by them (dependency inversion).

`policy` never imports `booking` (ADR-001 rule 3). Booking implements UsageReader and
passes it in when it asks policy to validate a request.
"""

from datetime import datetime
from typing import Protocol

from sqlalchemy.orm import Session


class UsageReader(Protocol):
    def gpu_hours(
        self,
        session: Session,
        user_id: str,
        category: str,
        week_start: datetime,
        week_end: datetime,
    ) -> float:
        """GPU-hours (quantity x duration) the user has booked in the week for a GPU class."""
        ...


_usage_reader: UsageReader | None = None


def set_usage_reader(reader: UsageReader) -> None:
    """Called once by the composition root (app/main.py)."""
    global _usage_reader
    _usage_reader = reader


def get_usage_reader() -> UsageReader:
    if _usage_reader is None:
        raise RuntimeError("UsageReader not wired; call set_usage_reader() at startup")
    return _usage_reader
