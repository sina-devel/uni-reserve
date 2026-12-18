"""Worker jobs: expiry of pending requests and outbox delivery (FR-APR-3, ASR-6, QAS-6, QAS-11)."""

from datetime import timedelta

from sqlalchemy import select

from scripts import seed
from services.audit.models import AuditEntry
from services.booking.api import expire_pending
from services.booking.models import Booking
from services.notification.api import deliver_due
from services.notification.models import OutboxMessage
from services.platform.db import session_factory
from services.policy.models import Certification
from tests.integration.helpers import A100_01, ALICE, book


class FakeSender:
    def __init__(self, fail: bool = False) -> None:
        self.fail = fail
        self.sent: list[str] = []

    def send(self, *, message_id: str, recipient: str, subject: str, body: str) -> None:
        if self.fail:
            raise ConnectionRefusedError("SMTP down")
        self.sent.append(message_id)


def _pending_booking(client, session) -> str:
    session.add(
        Certification(
            user_id=seed.ALICE, certification_type_id=seed.A100_ONBOARDING, granted_by=seed.MARIA
        )
    )
    session.commit()
    r = book(
        client,
        ALICE,
        resource=A100_01,
        start="2026-12-12T10:00:00Z",
        end="2026-12-12T12:00:00Z",
    )
    assert r.json()["state"] == "PENDING"
    return r.json()["id"]


def test_pending_booking_expires_after_48_hours(client, session, clock):
    booking_id = _pending_booking(client, session)
    factory = session_factory()
    assert expire_pending(factory, clock.now() + timedelta(hours=47)) == 0
    assert expire_pending(factory, clock.now() + timedelta(hours=48)) == 1
    assert expire_pending(factory, clock.now() + timedelta(hours=49)) == 0  # exactly once
    session.expire_all()
    b = session.get(Booking, booking_id)
    assert b.state == "EXPIRED"
    audit = session.scalars(
        select(AuditEntry).where(AuditEntry.booking_id == b.id).order_by(AuditEntry.at)
    ).all()
    assert [(a.to_state, a.actor_id) for a in audit][-1] == ("EXPIRED", "system")


def test_outbox_delivery_and_retry_with_backoff(client, clock):
    book(client, ALICE)
    factory = session_factory()
    down = FakeSender(fail=True)
    assert deliver_due(factory, down, clock.now()) == 0
    with factory() as s:
        m = s.scalars(select(OutboxMessage)).one()
        assert m.attempts == 1
        assert m.sent_at is None
        assert m.next_attempt_at == clock.now() + timedelta(seconds=2)
    up = FakeSender()
    assert deliver_due(factory, up, clock.now()) == 0  # not due yet
    assert deliver_due(factory, up, clock.now() + timedelta(seconds=2)) == 1
    assert deliver_due(factory, up, clock.now() + timedelta(minutes=5)) == 0  # sent once
    assert len(up.sent) == 1


def test_mail_outage_does_not_affect_bookings(client):
    """QAS-6 / FR-NOT-4: booking never touches SMTP; the outbox absorbs the outage."""
    r = book(client, ALICE)
    assert r.status_code == 201
