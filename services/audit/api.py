"""Public interface of the audit module. Other modules import only this file."""

import uuid
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from services.audit.models import AuditEntry

__all__ = ["AuditRecord", "list_for_booking", "record"]

SYSTEM_ACTOR = "system"


@dataclass(frozen=True)
class AuditRecord:
    id: uuid.UUID
    booking_id: uuid.UUID
    actor_id: str
    at: datetime
    from_state: str | None
    to_state: str
    reason: str | None
    override: bool


def record(
    session: Session,
    *,
    booking_id: uuid.UUID,
    actor_id: str,
    at: datetime,
    from_state: str | None,
    to_state: str,
    reason: str | None = None,
    override: bool = False,
) -> None:
    """Write one audit entry in the CALLER's transaction (ADR-001 rule 5, INV-7).

    Never commits: the entry exists if and only if the state change commits.
    """
    session.add(
        AuditEntry(
            booking_id=booking_id,
            actor_id=actor_id,
            at=at,
            from_state=from_state,
            to_state=to_state,
            reason=reason,
            override=override,
        )
    )


def list_for_booking(session: Session, booking_id: uuid.UUID) -> list[AuditRecord]:
    rows = session.scalars(
        select(AuditEntry).where(AuditEntry.booking_id == booking_id).order_by(AuditEntry.at)
    )
    return [
        AuditRecord(
            id=r.id,
            booking_id=r.booking_id,
            actor_id=r.actor_id,
            at=r.at,
            from_state=r.from_state,
            to_state=r.to_state,
            reason=r.reason,
            override=r.override,
        )
        for r in rows
    ]
