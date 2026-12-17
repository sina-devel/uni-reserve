import uuid
from datetime import timedelta

from fastapi import APIRouter, Body, Depends, Header, Query
from fastapi.responses import JSONResponse
from pydantic import AwareDatetime
from sqlalchemy import select
from sqlalchemy.orm import Session

from services.audit import api as audit
from services.booking import service
from services.booking.availability import Load, peak_load, timeline
from services.booking.interval import to_utc
from services.booking.models import Booking, MaintenanceBlock
from services.booking.schemas import (
    ApproveBody,
    AuditEntryOut,
    AvailabilityOut,
    AvailabilitySlot,
    BookingOut,
    BookingRequest,
    CancelBody,
    RejectBody,
    SearchHit,
)
from services.booking.state_machine import ACTIVE, PENDING
from services.catalog import api as catalog
from services.identity import api as identity
from services.identity.api import RESOURCE_MANAGER, CurrentUser, current_user
from services.platform.clock import Clock, get_clock
from services.platform.db import get_session
from services.platform.errors import DomainError, not_found
from services.platform.schemas import Page, decode_cursor, next_cursor

router = APIRouter()

MAX_AVAILABILITY_RANGE = timedelta(days=31)  # FR-AVL-1


def _loads(session: Session, resource_id: uuid.UUID, start, end) -> list[Load]:
    rows = session.execute(
        select(Booking.start_at, Booking.end_at, Booking.quantity).where(
            Booking.resource_id == resource_id,
            Booking.state.in_(ACTIVE),
            Booking.start_at < end,
            Booking.end_at > start,
        )
    ).all()
    return [Load(s, e, q) for s, e, q in rows]


def _maintenance(session: Session, resource_id: uuid.UUID, start, end):
    return [
        (s, e)
        for s, e in session.execute(
            select(MaintenanceBlock.start_at, MaintenanceBlock.end_at).where(
                MaintenanceBlock.resource_id == resource_id,
                MaintenanceBlock.start_at < end,
                MaintenanceBlock.end_at > start,
            )
        )
    ]


def _range(start, end):
    start, end = to_utc(start), to_utc(end)
    if start >= end:
        raise DomainError("INVALID_INTERVAL", 422, "from must be before to")
    return start, end


@router.get(
    "/resources/{resource_id}/availability",
    response_model=AvailabilityOut,
    tags=["availability"],
    operation_id="getResourceAvailability",
)
def get_availability(
    resource_id: uuid.UUID,
    from_: AwareDatetime = Query(alias="from"),
    to: AwareDatetime = Query(),
    _: CurrentUser = Depends(current_user),
    session: Session = Depends(get_session),
) -> AvailabilityOut:
    start, end = _range(from_, to)
    if end - start > MAX_AVAILABILITY_RANGE:
        raise DomainError("RANGE_TOO_LARGE", 422, "The range may span at most 31 days")
    resource = catalog.get_resource(session, resource_id)
    if resource is None:
        raise not_found("Resource")
    slots = timeline(
        resource.capacity,
        _loads(session, resource_id, start, end),
        _maintenance(session, resource_id, start, end),
        start,
        end,
    )
    # FR-AVL-3: only counts are returned, never who booked
    return AvailabilityOut(
        resource_id=resource_id,
        capacity=resource.capacity,
        intervals=[
            AvailabilitySlot(
                start=s.start,
                end=s.end,
                remaining_capacity=s.remaining_capacity,
                maintenance=s.maintenance,
            )
            for s in slots
        ],
    )


@router.get(
    "/availability/search",
    response_model=list[SearchHit],
    tags=["availability"],
    operation_id="searchAvailability",
)
def search_availability(
    category: str,
    start: AwareDatetime,
    end: AwareDatetime,
    quantity: int = Query(1, ge=1),
    department_id: uuid.UUID | None = Query(None, alias="departmentId"),
    limit: int = Query(20, ge=1, le=100),
    _: CurrentUser = Depends(current_user),
    session: Session = Depends(get_session),
) -> list[SearchHit]:
    s, e = _range(start, end)
    hits = []
    for resource in catalog.list_resources(session, category=category, department_id=department_id):
        if _maintenance(session, resource.id, s, e):
            continue
        remaining = resource.capacity - peak_load(_loads(session, resource.id, s, e), s, e)
        if remaining >= quantity:
            hits.append(
                SearchHit(resource=catalog.to_resource_out(resource), remaining_capacity=remaining)
            )
        if len(hits) == limit:
            break
    return hits


@router.get(
    "/bookings", response_model=Page[BookingOut], tags=["bookings"], operation_id="listBookings"
)
def list_bookings(
    state: str | None = Query(None, description="Comma-separated BookingState values"),
    resource_id: uuid.UUID | None = Query(None, alias="resourceId"),
    from_: AwareDatetime | None = Query(None, alias="from"),
    to: AwareDatetime | None = None,
    cursor: str | None = None,
    limit: int = Query(20, ge=1, le=100),
    user: CurrentUser = Depends(current_user),
    session: Session = Depends(get_session),
) -> Page[BookingOut]:
    stmt = select(Booking).order_by(Booking.start_at, Booking.id)
    resource = catalog.get_resource(session, resource_id) if resource_id else None
    if resource and identity.can(user, "booking.view_department", resource.department_id):
        stmt = stmt.where(Booking.resource_id == resource.id)
    else:  # NFR-PRIV-1: everybody else sees only their own bookings
        stmt = stmt.where(Booking.user_id == user.id)
        if resource_id:
            stmt = stmt.where(Booking.resource_id == resource_id)
    if state:
        stmt = stmt.where(Booking.state.in_([s.strip().upper() for s in state.split(",")]))
    if from_:
        stmt = stmt.where(Booking.end_at > from_)
    if to:
        stmt = stmt.where(Booking.start_at < to)
    offset = decode_cursor(cursor)
    rows = list(session.scalars(stmt.offset(offset).limit(limit)))
    return Page(
        items=[service.to_out(b) for b in rows],
        next_cursor=next_cursor(offset, limit, len(rows)),
    )


@router.post(
    "/bookings",
    response_model=BookingOut,
    status_code=201,
    tags=["bookings"],
    operation_id="createBooking",
)
def create_booking(
    body: BookingRequest,
    idempotency_key: str | None = Header(None, alias="Idempotency-Key"),
    user: CurrentUser = Depends(current_user),
    session: Session = Depends(get_session),
    clock: Clock = Depends(get_clock),
) -> JSONResponse:
    result, _replayed = service.create_booking(session, user, body, idempotency_key, clock.now())
    return JSONResponse(
        result, status_code=201, headers={"Location": f"/api/v1/bookings/{result['id']}"}
    )


@router.get(
    "/bookings/{booking_id}",
    response_model=BookingOut,
    tags=["bookings"],
    operation_id="getBooking",
)
def get_booking(
    booking_id: uuid.UUID,
    user: CurrentUser = Depends(current_user),
    session: Session = Depends(get_session),
) -> BookingOut:
    return service.to_out(service.get_visible(session, user, booking_id))


@router.post(
    "/bookings/{booking_id}/cancel",
    response_model=BookingOut,
    tags=["bookings"],
    operation_id="cancelBooking",
)
def cancel_booking(
    booking_id: uuid.UUID,
    body: CancelBody | None = Body(None),
    user: CurrentUser = Depends(current_user),
    session: Session = Depends(get_session),
    clock: Clock = Depends(get_clock),
) -> BookingOut:
    reason = body.reason if body else None
    return service.cancel_booking(session, user, booking_id, reason, clock.now())


@router.post(
    "/bookings/{booking_id}/approve",
    response_model=BookingOut,
    tags=["approvals"],
    operation_id="approveBooking",
)
def approve_booking(
    booking_id: uuid.UUID,
    body: ApproveBody | None = Body(None),
    user: CurrentUser = Depends(current_user),
    session: Session = Depends(get_session),
    clock: Clock = Depends(get_clock),
) -> BookingOut:
    body = body or ApproveBody()
    return service.approve_booking(
        session, user, booking_id, body.comment, body.override, clock.now()
    )


@router.post(
    "/bookings/{booking_id}/reject",
    response_model=BookingOut,
    tags=["approvals"],
    operation_id="rejectBooking",
)
def reject_booking(
    booking_id: uuid.UUID,
    body: RejectBody | None = Body(None),
    user: CurrentUser = Depends(current_user),
    session: Session = Depends(get_session),
    clock: Clock = Depends(get_clock),
) -> BookingOut:
    reason = body.reason if body else None
    return service.reject_booking(session, user, booking_id, reason, clock.now())


@router.get(
    "/bookings/{booking_id}/audit",
    response_model=list[AuditEntryOut],
    tags=["bookings"],
    operation_id="getBookingAudit",
)
def get_booking_audit(
    booking_id: uuid.UUID,
    user: CurrentUser = Depends(current_user),
    session: Session = Depends(get_session),
) -> list[AuditEntryOut]:
    b = service.get_visible(session, user, booking_id)
    return [
        AuditEntryOut(
            id=e.id,
            booking_id=e.booking_id,
            actor_id=e.actor_id,
            at=e.at,
            from_state=e.from_state,
            to_state=e.to_state,
            reason=e.reason,
            override=e.override,
        )
        for e in audit.list_for_booking(session, b.id)
    ]


@router.get(
    "/approval-queue",
    response_model=Page[BookingOut],
    tags=["approvals"],
    operation_id="getApprovalQueue",
)
def get_approval_queue(
    cursor: str | None = None,
    limit: int = Query(20, ge=1, le=100),
    user: CurrentUser = Depends(current_user),
    session: Session = Depends(get_session),
) -> Page[BookingOut]:
    departments = user.departments_with(RESOURCE_MANAGER)
    if not departments:
        raise DomainError("FORBIDDEN", 403, "Only Resource Managers have an approval queue")
    ids = catalog.resource_ids(session, department_ids=departments)
    offset = decode_cursor(cursor)
    rows = list(
        session.scalars(
            select(Booking)
            .where(Booking.state == PENDING, Booking.resource_id.in_(ids))
            .order_by(Booking.created_at, Booking.id)
            .offset(offset)
            .limit(limit)
        )
    )
    return Page(
        items=[service.to_out(b) for b in rows],
        next_cursor=next_cursor(offset, limit, len(rows)),
    )
