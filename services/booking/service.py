"""Booking use cases. Every state change writes its audit entry and outbox message in the
same transaction (ASR-4). Creation follows ADR-002: lock-free validation and fast-fail
pre-check, then user lock -> node lock, re-check, write, commit.
"""

import hashlib
import json
import logging
import time
import uuid
from datetime import datetime, timedelta
from typing import Any

from prometheus_client import Counter, Histogram
from sqlalchemy import exists, select
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import Session, sessionmaker

from services.audit import api as audit
from services.audit.api import SYSTEM_ACTOR
from services.booking.availability import Load, peak_load
from services.booking.interval import check_interval, check_quantity, to_utc
from services.booking.models import Booking, IdempotencyKey, MaintenanceBlock
from services.booking.schemas import BookingOut, BookingRequest
from services.booking.state_machine import (
    ACTIVE,
    CONFIRMED,
    PENDING,
    initial_state,
    next_state,
)
from services.booking.usage_reader import BookingUsageReader
from services.catalog import api as catalog
from services.identity import api as identity
from services.identity.api import CurrentUser
from services.notification import api as notification
from services.platform.config import get_settings
from services.platform.db import set_local_timeouts
from services.platform.errors import DomainError, forbidden, not_found
from services.policy import api as policy

log = logging.getLogger(__name__)

PENDING_TTL = timedelta(hours=48)  # FR-APR-3
IDEMPOTENCY_TTL = timedelta(hours=24)  # FR-BKG-4

DECISIONS = Counter(
    "unireserve_booking_decisions_total",
    "Outcome of booking creation requests",
    ["outcome", "phase"],
)
LOCK_WAIT = Histogram(
    "unireserve_booking_lock_wait_seconds",
    "Time spent acquiring the user and node locks",
    buckets=(0.001, 0.005, 0.01, 0.05, 0.1, 0.25, 0.5, 1, 2),
)

_usage = BookingUsageReader()

# PostgreSQL SQLSTATEs (ADR-002)
_LOCK_NOT_AVAILABLE = "55P03"
_QUERY_CANCELED = "57014"
_EXCLUSION_VIOLATION = "23P01"
_UNIQUE_VIOLATION = "23505"


def to_out(b: Booking) -> BookingOut:
    return BookingOut(
        id=b.id,
        resource_id=b.resource_id,
        user_id=b.user_id,
        start=b.start_at,
        end=b.end_at,
        quantity=b.quantity,
        purpose=b.purpose,
        state=b.state,
        cancel_reason=b.cancel_reason,
        late_cancellation=b.late_cancellation,
        decision_comment=b.decision_comment,
        expires_at=b.expires_at,
        created_at=b.created_at,
        updated_at=b.updated_at,
        version=b.version,
    )


def _fmt(t: datetime) -> str:
    return t.strftime("%Y-%m-%d %H:%M UTC")


def _notify(session: Session, b: Booking, resource_name: str, what: str, now: datetime) -> None:
    booker = identity.get_user_info(session, b.user_id)
    if booker is None:
        return
    notification.enqueue(
        session,
        recipient=booker.email,
        subject=f"Booking {what}: {resource_name}, {_fmt(b.start_at)}",
        body=(
            f"Hello {booker.display_name},\n\n"
            f"your booking of {b.quantity} GPU(s) on {resource_name} "
            f"from {_fmt(b.start_at)} to {_fmt(b.end_at)} is {what}.\n"
            f"Booking ID: {b.id}\n"
        ),
        now=now,
    )


# ---------------------------------------------------------------- create (ADR-002)


def _request_hash(req: BookingRequest) -> str:
    canonical = json.dumps(req.model_dump(mode="json", by_alias=True), sort_keys=True)
    return hashlib.sha256(canonical.encode()).hexdigest()


def _replay(
    session: Session, user_id: str, key: str, req_hash: str, now: datetime
) -> dict[str, Any] | None:
    row = session.get(IdempotencyKey, (user_id, key), populate_existing=True)
    if row is None:
        return None
    if row.created_at < now - IDEMPOTENCY_TTL:
        session.delete(row)
        session.flush()
        return None
    if row.request_hash != req_hash:
        raise DomainError(
            "IDEMPOTENCY_KEY_REUSED", 422, "Idempotency-Key was used with a different request"
        )
    return row.response_body


def _check_invariants(
    session: Session,
    user_id: str,
    resource: catalog.ResourceInfo,
    start: datetime,
    end: datetime,
    quantity: int,
) -> None:
    """INV-4 -> INV-2 -> INV-1 on committed data (READ COMMITTED: each query sees the latest)."""
    overlaps = Booking.start_at < end, Booking.end_at > start
    own = session.scalar(
        select(
            exists().where(
                Booking.user_id == user_id,
                Booking.resource_id == resource.id,
                Booking.state.in_(ACTIVE),
                *overlaps,
            )
        )
    )
    if own:
        raise DomainError(
            "OVERLAPPING_OWN_BOOKING", 409, "You already hold an overlapping booking on this node"
        )
    blocked = session.scalar(
        select(
            exists().where(
                MaintenanceBlock.resource_id == resource.id,
                MaintenanceBlock.start_at < end,
                MaintenanceBlock.end_at > start,
            )
        )
    )
    if blocked:
        raise DomainError("RESOURCE_UNDER_MAINTENANCE", 409, "The node is under maintenance")
    rows = session.execute(
        select(Booking.start_at, Booking.end_at, Booking.quantity).where(
            Booking.resource_id == resource.id, Booking.state.in_(ACTIVE), *overlaps
        )
    ).all()
    peak = peak_load([Load(s, e, q) for s, e, q in rows], start, end)
    if peak + quantity > resource.capacity:
        raise DomainError(
            "CAPACITY_EXCEEDED",
            409,
            "Not enough free GPUs on this node for the whole interval",
            {"remainingCapacity": max(0, resource.capacity - peak)},
        )


def _validate(
    session: Session,
    user: Any,
    resource: catalog.ResourceInfo,
    req: BookingRequest,
    start: datetime,
    end: datetime,
    now: datetime,
) -> None:
    """Specified order: INV-3 -> BR-7..BR-5 (policy) -> INV-4 -> INV-2 -> INV-1."""
    check_quantity(req.quantity, resource.capacity)
    policy.raise_first(
        policy.evaluate_booking(
            session,
            user=user,
            resource=resource,
            start=start,
            end=end,
            quantity=req.quantity,
            now=now,
            usage=_usage,
            override=req.override,
        )
    )
    _check_invariants(session, user.id, resource, start, end, req.quantity)


def create_booking(
    session: Session,
    user: CurrentUser,
    req: BookingRequest,
    idempotency_key: str | None,
    now: datetime,
) -> tuple[dict[str, Any], bool]:
    """Returns (response body, replayed). Raises DomainError for every rejection."""
    if not idempotency_key or not 8 <= len(idempotency_key) <= 64:
        raise DomainError(
            "IDEMPOTENCY_KEY_REQUIRED", 400, "Idempotency-Key header (8–64 chars) is required"
        )
    if req.on_behalf_of_user_id is not None:
        raise DomainError("VALIDATION_ERROR", 422, "onBehalfOfUserId is not supported yet")
    req_hash = _request_hash(req)
    phase = "precheck"
    try:
        stored = _replay(session, user.id, idempotency_key, req_hash, now)
        if stored is not None:
            return stored, True

        resource = catalog.get_resource(session, req.resource_id)
        if resource is None:
            raise not_found("Resource")
        if req.override:
            identity.authorize(user, "booking.override", resource.department_id)
            if not req.override_reason or len(req.override_reason.strip()) < 3:
                raise DomainError("REASON_REQUIRED", 422, "override requires overrideReason")
        start, end = to_utc(req.start), to_utc(req.end)
        check_interval(start, end)

        # Phases 3-4: lock-free validation and fast-fail pre-check (QAS-10)
        _validate(session, user, resource, req, start, end, now)

        # Phase 5: locks, always user -> node (no deadlocks, quota across nodes: QAS-12)
        phase = "locked"
        settings = get_settings()
        set_local_timeouts(session, settings.lock_timeout_ms, settings.statement_timeout_ms)
        t0 = time.perf_counter()
        locked_user = identity.lock_user(session, user.id)
        stored = _replay(session, user.id, idempotency_key, req_hash, now)
        if stored is not None:
            session.rollback()
            return stored, True
        locked = catalog.lock_resource(session, resource.id)
        LOCK_WAIT.observe(time.perf_counter() - t0)
        assert locked is not None

        # Phase 6: authoritative re-check under lock
        _validate(session, locked_user, locked, req, start, end, now)

        # Phase 7: all writes in one transaction
        state = initial_state(locked.policy.requires_approval)
        booking = Booking(
            id=uuid.uuid4(),
            resource_id=locked.id,
            user_id=user.id,
            start_at=start,
            end_at=end,
            quantity=req.quantity,
            purpose=req.purpose,
            state=state,
            override=req.override,
            expires_at=min(now + PENDING_TTL, start) if state == PENDING else None,
            created_at=now,
            updated_at=now,
            version=1,
        )
        session.add(booking)
        session.flush()
        audit.record(
            session,
            booking_id=booking.id,
            actor_id=user.id,
            at=now,
            from_state=None,
            to_state=state,
            reason=req.override_reason if req.override else None,
            override=req.override,
        )
        if state == CONFIRMED:
            _notify(session, booking, locked.name, "confirmed", now)
        body = to_out(booking).model_dump(mode="json", by_alias=True)
        session.add(
            IdempotencyKey(
                user_id=user.id,
                key=idempotency_key,
                request_hash=req_hash,
                booking_id=booking.id,
                status_code=201,
                response_body=body,
                created_at=now,
            )
        )
        session.commit()
        DECISIONS.labels(state, phase).inc()
        return body, False
    except DomainError as exc:
        session.rollback()
        DECISIONS.labels(exc.code, phase).inc()
        raise
    except OperationalError as exc:
        session.rollback()
        sqlstate = getattr(exc.orig, "sqlstate", None)
        if sqlstate in (_LOCK_NOT_AVAILABLE, _QUERY_CANCELED):
            DECISIONS.labels("LOCK_TIMEOUT", phase).inc()
            raise DomainError(
                "TEMPORARILY_UNAVAILABLE",
                503,
                "The node is busy; retry shortly",
                headers={"Retry-After": "1"},
            ) from exc
        raise
    except IntegrityError as exc:
        session.rollback()
        sqlstate = getattr(exc.orig, "sqlstate", None)
        if sqlstate == _EXCLUSION_VIOLATION:  # INV-4 backstop in the database
            raise DomainError(
                "OVERLAPPING_OWN_BOOKING", 409, "You already hold an overlapping booking"
            ) from exc
        if sqlstate == _UNIQUE_VIOLATION:  # same key raced past the user lock
            stored = _replay(session, user.id, idempotency_key, req_hash, now)
            if stored is not None:
                return stored, True
        raise


# ---------------------------------------------------------------- visibility


def _load(session: Session, booking_id: uuid.UUID, lock: bool = False) -> Booking | None:
    stmt = select(Booking).where(Booking.id == booking_id)
    if lock:
        stmt = stmt.with_for_update().execution_options(populate_existing=True)
    return session.scalar(stmt)


def _department_of(session: Session, b: Booking) -> catalog.ResourceInfo:
    resource = catalog.get_resource(session, b.resource_id)
    assert resource is not None
    return resource


def can_view(user: CurrentUser, b: Booking, department_id: uuid.UUID) -> bool:
    return b.user_id == user.id or identity.can(user, "booking.view_department", department_id)


def get_visible(session: Session, user: CurrentUser, booking_id: uuid.UUID) -> Booking:
    """404 instead of 403 for bookings the caller may not see (privacy, AC-15.3)."""
    b = _load(session, booking_id)
    if b is None or not can_view(user, b, _department_of(session, b).department_id):
        raise not_found("Booking")
    return b


def _transition(
    session: Session,
    b: Booking,
    event: str,
    actor_id: str,
    now: datetime,
    reason: str | None = None,
    override: bool = False,
) -> str:
    from_state = b.state
    b.state = next_state(from_state, event)
    b.updated_at = max(now, b.updated_at)
    b.version += 1
    audit.record(
        session,
        booking_id=b.id,
        actor_id=actor_id,
        at=now,
        from_state=from_state,
        to_state=b.state,
        reason=reason,
        override=override,
    )
    return b.state


# ---------------------------------------------------------------- cancel / approve / reject


def cancel_booking(
    session: Session,
    user: CurrentUser,
    booking_id: uuid.UUID,
    reason: str | None,
    now: datetime,
) -> BookingOut:
    b = _load(session, booking_id, lock=True)
    if b is None:
        raise not_found("Booking")
    resource = _department_of(session, b)
    is_owner = b.user_id == user.id
    if not is_owner and not identity.can(user, "booking.cancel_any", resource.department_id):
        if can_view(user, b, resource.department_id):
            raise forbidden("Only the booker or a Resource Manager may cancel")
        raise not_found("Booking")
    cutoff = timedelta(minutes=resource.policy.cancellation_cutoff_minutes)
    _transition(session, b, "cancel", user.id, now, reason)
    b.cancel_reason = "USER" if is_owner else "MANAGER"
    b.late_cancellation = now > b.start_at - cutoff  # BR-9: flag only
    if not is_owner:
        _notify(session, b, resource.name, "cancelled by a Resource Manager", now)
    session.commit()
    return to_out(b)


def _decide(
    session: Session, user: CurrentUser, booking_id: uuid.UUID
) -> tuple[Booking, catalog.ResourceInfo]:
    b = _load(session, booking_id, lock=True)
    if b is None:
        raise not_found("Booking")
    resource = _department_of(session, b)
    if not identity.can(user, "booking.approve", resource.department_id):
        if can_view(user, b, resource.department_id):
            raise forbidden("Only a Resource Manager of the node's department may decide")
        raise not_found("Booking")
    return b, resource


def approve_booking(
    session: Session,
    user: CurrentUser,
    booking_id: uuid.UUID,
    comment: str | None,
    override: bool,
    now: datetime,
) -> BookingOut:
    b, resource = _decide(session, user, booking_id)
    if override and (not comment or len(comment.strip()) < 3):
        raise DomainError("REASON_REQUIRED", 422, "override requires a comment")
    next_state(b.state, "approve")  # 409 before eligibility checks if not PENDING
    booker = identity.get_user_info(session, b.user_id)
    assert booker is not None
    policy.raise_first(
        policy.check_approval(
            session,
            user=booker,
            resource=resource,
            start=b.start_at,
            end=b.end_at,
            quantity=b.quantity,
            now=now,
        )
    )
    _transition(session, b, "approve", user.id, now, comment, override)
    b.decision_comment = comment
    b.expires_at = None
    _notify(session, b, resource.name, "confirmed", now)
    session.commit()
    return to_out(b)


def reject_booking(
    session: Session,
    user: CurrentUser,
    booking_id: uuid.UUID,
    reason: str | None,
    now: datetime,
) -> BookingOut:
    b, resource = _decide(session, user, booking_id)
    if not reason or len(reason.strip()) < 3:
        raise DomainError("REASON_REQUIRED", 422, "A rejection needs a reason")
    _transition(session, b, "reject", user.id, now, reason)
    b.decision_comment = reason
    b.expires_at = None
    _notify(session, b, resource.name, "rejected", now)
    session.commit()
    return to_out(b)


# ---------------------------------------------------------------- worker jobs


def expire_pending(factory: sessionmaker[Session], now: datetime, limit: int = 100) -> int:
    """FR-APR-3. Safe with several workers: rows are claimed with SKIP LOCKED (QAS-11)."""
    with factory() as session:
        due = session.scalars(
            select(Booking)
            .where(Booking.state == PENDING, Booking.expires_at <= now)
            .order_by(Booking.expires_at)
            .limit(limit)
            .with_for_update(skip_locked=True)
        ).all()
        for b in due:
            _transition(session, b, "expire", SYSTEM_ACTOR, now, "Not decided in time")
            b.expires_at = None
            _notify(session, b, _department_of(session, b).name, "expired", now)
        session.commit()
        return len(due)
