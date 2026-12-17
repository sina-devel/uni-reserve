"""INV-3: well-formed bookings (UTC, 15-minute alignment, half-open [start, end))."""

from datetime import UTC, datetime, timedelta

from services.platform.errors import DomainError

SLOT_MINUTES = 15
MAX_LENGTH = timedelta(days=14)


def to_utc(t: datetime) -> datetime:
    if t.tzinfo is None:
        raise DomainError("INVALID_INTERVAL", 422, "Timestamps must include a UTC offset")
    return t.astimezone(UTC)


def is_aligned(t: datetime) -> bool:
    t = t.astimezone(UTC)
    return t.minute % SLOT_MINUTES == 0 and t.second == 0 and t.microsecond == 0


def check_interval(start: datetime, end: datetime) -> None:
    if start >= end:
        raise DomainError("INVALID_INTERVAL", 422, "start must be before end")
    if not (is_aligned(start) and is_aligned(end)):
        raise DomainError("INVALID_INTERVAL", 422, "start and end must be aligned to 15 minutes")
    if end - start > MAX_LENGTH:
        raise DomainError("INVALID_INTERVAL", 422, "A booking may last at most 14 days")


def check_quantity(quantity: int, capacity: int) -> None:
    if not 1 <= quantity <= capacity:
        raise DomainError(
            "INVALID_QUANTITY", 422, f"quantity must be 1–{capacity}", {"capacity": capacity}
        )
