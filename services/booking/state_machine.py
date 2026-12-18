"""Booking state machine (business-rules.md §1). The only code that decides `state` (INV-5)."""

from services.platform.errors import DomainError

PENDING = "PENDING"
CONFIRMED = "CONFIRMED"
CHECKED_IN = "CHECKED_IN"
COMPLETED = "COMPLETED"
REJECTED = "REJECTED"
CANCELLED = "CANCELLED"
EXPIRED = "EXPIRED"
NO_SHOW = "NO_SHOW"

ACTIVE = frozenset({PENDING, CONFIRMED, CHECKED_IN})
TERMINAL = frozenset({COMPLETED, REJECTED, CANCELLED, EXPIRED, NO_SHOW})

TRANSITIONS: dict[tuple[str, str], str] = {
    (PENDING, "approve"): CONFIRMED,
    (PENDING, "reject"): REJECTED,
    (PENDING, "expire"): EXPIRED,
    (PENDING, "cancel"): CANCELLED,
    (CONFIRMED, "cancel"): CANCELLED,
    (CONFIRMED, "check_in"): CHECKED_IN,
    (CONFIRMED, "mark_no_show"): NO_SHOW,
    (CHECKED_IN, "check_out"): COMPLETED,
    (CHECKED_IN, "auto_complete"): COMPLETED,
}


def initial_state(requires_approval: bool) -> str:
    return PENDING if requires_approval else CONFIRMED


def next_state(current: str, event: str) -> str:
    try:
        return TRANSITIONS[(current, event)]
    except KeyError:
        raise DomainError(
            "INVALID_STATE_TRANSITION",
            409,
            f"Cannot {event.replace('_', '-')} a {current} booking",
            {"state": current, "event": event},
        ) from None
