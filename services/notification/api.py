"""Public interface of the notification module. Other modules import only this file."""

import logging
import uuid
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from services.notification.models import OutboxMessage
from services.notification.sender import Sender, SmtpSender

__all__ = ["Sender", "SmtpSender", "deliver_due", "enqueue"]

log = logging.getLogger(__name__)

MAX_BACKOFF = timedelta(minutes=1)  # QAS-6: delivered <= 5 min after the mail server recovers


def enqueue(session: Session, *, recipient: str, subject: str, body: str, now: datetime) -> None:
    """Add a message to the outbox in the CALLER's transaction (ADR-001 rule 5, FR-NOT-4).

    Never sends and never commits, so a mail problem can never fail or delay a booking.
    """
    message_uuid = uuid.uuid4()
    session.add(
        OutboxMessage(
            id=message_uuid,
            message_id=f"<{message_uuid}@unireserve>",
            recipient=recipient,
            subject=subject,
            body=body,
            created_at=now,
            next_attempt_at=now,
            attempts=0,
        )
    )


def _backoff(attempts: int) -> timedelta:
    return min(timedelta(seconds=2**attempts), MAX_BACKOFF)


def deliver_due(
    factory: sessionmaker[Session], sender: Sender, now: datetime, limit: int = 50
) -> int:
    """Send due messages. Several workers can run this: rows are claimed with SKIP LOCKED.

    Delivery is at-least-once: a crash after sending and before commit re-sends the message.
    """
    sent = 0
    with factory() as session:
        messages = session.scalars(
            select(OutboxMessage)
            .where(OutboxMessage.sent_at.is_(None), OutboxMessage.next_attempt_at <= now)
            .order_by(OutboxMessage.next_attempt_at)
            .limit(limit)
            .with_for_update(skip_locked=True)
        ).all()
        for m in messages:
            try:
                sender.send(
                    message_id=m.message_id, recipient=m.recipient, subject=m.subject, body=m.body
                )
            except Exception as exc:  # noqa: BLE001 - any delivery failure is retried
                m.attempts += 1
                m.next_attempt_at = now + _backoff(m.attempts)
                m.last_error = str(exc)[:1000]
                log.warning("outbox delivery failed", extra={"fields": {"messageId": m.message_id}})
            else:
                m.sent_at = now
                sent += 1
        session.commit()
    return sent
