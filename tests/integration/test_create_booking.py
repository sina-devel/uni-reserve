"""POST /bookings: rules, invariants, idempotency, validation order (FR-BKG-1..4, INV-1..6)."""

import uuid

import pytest
from sqlalchemy import func, select

from scripts import seed
from services.audit.models import AuditEntry
from services.booking.models import Booking
from services.notification.models import OutboxMessage
from tests.integration.helpers import A100_01, ALICE, BOB, GPU_01, GPU_02, MARIA, book, code
from tests.support import auth


def test_booking_without_approval_is_confirmed_with_audit_and_outbox(client, session):
    r = book(client, ALICE, quantity=2, purpose="ResNet baseline")
    assert r.status_code == 201, r.json()
    b = r.json()
    assert b["state"] == "CONFIRMED"
    assert b["start"] == "2026-12-08T10:00:00Z"
    assert r.headers["Location"] == f"/api/v1/bookings/{b['id']}"
    entries = session.scalars(select(AuditEntry).where(AuditEntry.booking_id == b["id"])).all()
    assert [(e.from_state, e.to_state, e.actor_id) for e in entries] == [
        (None, "CONFIRMED", seed.ALICE)
    ]
    mail = session.scalars(select(OutboxMessage)).one()
    assert mail.recipient == "alice@uni.example"
    assert "confirmed" in mail.subject


def test_booking_on_restricted_node_is_pending_and_holds_capacity(client, session):
    from services.policy.models import Certification

    session.add(
        Certification(
            user_id=seed.ALICE, certification_type_id=seed.A100_ONBOARDING, granted_by=seed.MARIA
        )
    )
    session.commit()
    r = book(client, ALICE, resource=A100_01, quantity=4)
    assert r.status_code == 201, r.json()
    assert r.json()["state"] == "PENDING"
    assert r.json()["expiresAt"] == "2026-12-08T10:00:00Z"  # min(now + 48 h, start)
    # OQ-1: a PENDING booking holds its GPUs
    assert code(book(client, BOB, resource=A100_01)) == "CERTIFICATION_REQUIRED"
    session.add(
        Certification(
            user_id=seed.BOB, certification_type_id=seed.A100_ONBOARDING, granted_by=seed.MARIA
        )
    )
    session.commit()
    assert code(book(client, BOB, resource=A100_01)) == "CAPACITY_EXCEEDED"


def test_inv1_capacity_exceeded_reports_remaining(client):
    assert book(client, BOB, quantity=5).status_code == 201
    r = book(client, ALICE, start="2026-12-08T11:00:00Z", end="2026-12-08T13:00:00Z", quantity=4)
    assert r.status_code == 409
    assert code(r) == "CAPACITY_EXCEEDED"
    assert r.json()["details"]["remainingCapacity"] == 3
    assert r.json()["correlationId"]


def test_half_open_intervals_allow_adjacent_bookings(client):
    assert book(client, BOB, quantity=8).status_code == 201
    r = book(client, ALICE, start="2026-12-08T12:00:00Z", end="2026-12-08T13:00:00Z", quantity=8)
    assert r.status_code == 201


def test_inv4_no_self_overlap(client):
    assert book(client, ALICE).status_code == 201
    r = book(client, ALICE, start="2026-12-08T11:00:00Z", end="2026-12-08T11:30:00Z")
    assert r.status_code == 409
    assert code(r) == "OVERLAPPING_OWN_BOOKING"
    # Another node is fine
    assert book(client, ALICE, resource=GPU_02).status_code == 201


@pytest.mark.parametrize(
    ("start", "end", "quantity", "expected"),
    [
        ("2026-12-08T12:00:00Z", "2026-12-08T10:00:00Z", 1, "INVALID_INTERVAL"),
        ("2026-12-08T10:05:00Z", "2026-12-08T11:00:00Z", 1, "INVALID_INTERVAL"),
        ("2026-12-08T10:00:00Z", "2026-12-08T11:00:00Z", 9, "INVALID_QUANTITY"),
        ("2026-12-08T10:00:00Z", "2026-12-08T15:00:00Z", 1, "DURATION_OUT_OF_RANGE"),
        ("2026-12-07T08:00:00Z", "2026-12-07T09:00:00Z", 1, "OUTSIDE_BOOKING_WINDOW"),
        ("2027-01-07T10:00:00Z", "2027-01-07T11:00:00Z", 1, "OUTSIDE_BOOKING_WINDOW"),
    ],
)
def test_rule_violations_are_422(client, start, end, quantity, expected):
    r = book(client, ALICE, start=start, end=end, quantity=quantity)
    assert r.status_code == 422
    assert code(r) == expected


def test_br3_certification_required(client):
    r = book(client, ALICE, resource=A100_01)
    assert r.status_code == 403
    assert code(r) == "CERTIFICATION_REQUIRED"


def test_br4_department_restriction(client, session):
    from services.catalog.models import Resource

    session.get(Resource, uuid.UUID(GPU_01)).allowed_department_ids = [seed.PHY]
    session.commit()
    assert code(book(client, ALICE)) == "DEPARTMENT_NOT_ALLOWED"


def test_br5_quota_in_gpu_hours(client):
    # Students: 40 GPU-hours per week on gpu-rtx. 8 GPUs x 4 h = 32, then 4 x 4 h = 16 > 8 left.
    assert book(client, ALICE, quantity=8, end="2026-12-08T14:00:00Z").status_code == 201
    r = book(
        client,
        ALICE,
        resource=GPU_02,
        start="2026-12-09T10:00:00Z",
        end="2026-12-09T14:00:00Z",
        quantity=4,
    )
    assert r.status_code == 422
    assert code(r) == "QUOTA_EXCEEDED"
    assert r.json()["details"]["usedGpuHours"] == 32


def test_br6_suspended_user(client, session):
    from datetime import UTC, datetime

    from services.identity.models import User

    session.get(User, seed.ALICE).suspended_until = datetime(2026, 12, 20, tzinfo=UTC)
    session.commit()
    r = book(client, ALICE)
    assert r.status_code == 403
    assert code(r) == "USER_SUSPENDED"


def test_validation_order_is_deterministic(client, session):
    """Retired node AND bad duration AND too many GPUs: BR-7 is reported (business-rules §3)."""
    from services.catalog.models import Resource

    session.get(Resource, uuid.UUID(GPU_01)).status = "RETIRED"
    session.commit()
    r = book(client, ALICE, end="2026-12-08T20:00:00Z", quantity=8)
    assert code(r) == "RESOURCE_RETIRED"
    assert r.status_code == 409


def test_unknown_resource_is_404(client):
    assert book(client, ALICE, resource=str(uuid.uuid4())).status_code == 404


def test_inv6_idempotent_replay_and_key_reuse(client, session):
    key = {"Idempotency-Key": "key-for-alice-001"}
    first = book(client, ALICE, headers=key)
    again = book(client, ALICE, headers=key)
    assert first.status_code == again.status_code == 201
    assert first.json() == again.json()
    assert session.scalar(select(func.count()).select_from(Booking)) == 1
    different = book(client, ALICE, headers=key, quantity=2)
    assert different.status_code == 422
    assert code(different) == "IDEMPOTENCY_KEY_REUSED"
    # Keys are per user: Bob may use the same key
    assert book(client, BOB, headers=key).status_code == 201


def test_idempotency_key_is_required(client):
    r = client.post(
        "/api/v1/bookings",
        json={"resourceId": GPU_01, "start": "2026-12-08T10:00:00Z", "end": "2026-12-08T11:00:00Z"},
        headers=ALICE,
    )
    assert r.status_code == 400
    assert code(r) == "IDEMPOTENCY_KEY_REQUIRED"


def test_manager_override_bypasses_quota_but_not_invariants(client):
    long = {"end": "2026-12-08T16:00:00Z"}  # 6 h > maxDuration 4 h
    assert code(book(client, MARIA, **long)) == "DURATION_OUT_OF_RANGE"
    assert code(book(client, MARIA, override=True, **long)) == "REASON_REQUIRED"
    r = book(client, MARIA, override=True, overrideReason="Visitor workshop", **long)
    assert r.status_code == 201, r.json()
    # Students cannot override
    assert book(client, ALICE, override=True, overrideReason="please").status_code == 403
    # Override never bypasses capacity (INV-1)
    assert book(client, BOB, resource=GPU_02, quantity=4).status_code == 201
    r = book(client, MARIA, resource=GPU_02, override=True, overrideReason="Visitor", **long)
    assert code(r) == "CAPACITY_EXCEEDED"


def test_unknown_user_on_first_request_can_book(client):
    assert book(client, auth(str(uuid.uuid4()), base_role="STAFF")).status_code == 201


def test_timestamps_need_an_offset(client):
    r = book(client, ALICE, start="2026-12-08T10:00:00", end="2026-12-08T11:00:00")
    assert r.status_code == 422
