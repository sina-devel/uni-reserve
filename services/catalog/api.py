"""Public interface of the catalog module. Other modules import only this file."""

import uuid
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from services.catalog.models import CertificationType, Resource
from services.catalog.schemas import BookingPolicy, ResourceOut

__all__ = [
    "PolicyInfo",
    "ResourceInfo",
    "ResourceOut",
    "certification_type_names",
    "get_resource",
    "list_resources",
    "lock_resource",
    "resource_ids",
    "to_resource_out",
]


@dataclass(frozen=True)
class PolicyInfo:
    min_duration_minutes: int
    max_duration_minutes: int
    booking_window_days: int
    min_lead_time_minutes: int
    requires_approval: bool
    max_quantity_per_booking: int | None
    cancellation_cutoff_minutes: int
    allowed_department_ids: tuple[uuid.UUID, ...]
    required_certification_type_id: uuid.UUID | None


@dataclass(frozen=True)
class ResourceInfo:
    id: uuid.UUID
    department_id: uuid.UUID
    name: str
    type: str
    category: str
    description: str | None
    location: str | None
    capacity: int
    gpu_model: str | None
    gpu_memory_gb: int | None
    status: str
    version: int
    policy: PolicyInfo

    @property
    def retired(self) -> bool:
        return self.status == "RETIRED"


def _info(r: Resource) -> ResourceInfo:
    return ResourceInfo(
        id=r.id,
        department_id=r.department_id,
        name=r.name,
        type=r.type,
        category=r.category,
        description=r.description,
        location=r.location,
        capacity=r.capacity,
        gpu_model=r.gpu_model,
        gpu_memory_gb=r.gpu_memory_gb,
        status=r.status,
        version=r.version,
        policy=PolicyInfo(
            min_duration_minutes=r.min_duration_minutes,
            max_duration_minutes=r.max_duration_minutes,
            booking_window_days=r.booking_window_days,
            min_lead_time_minutes=r.min_lead_time_minutes,
            requires_approval=r.requires_approval,
            max_quantity_per_booking=r.max_quantity_per_booking,
            cancellation_cutoff_minutes=r.cancellation_cutoff_minutes,
            allowed_department_ids=tuple(r.allowed_department_ids or ()),
            required_certification_type_id=r.required_certification_type_id,
        ),
    )


def get_resource(session: Session, resource_id: uuid.UUID) -> ResourceInfo | None:
    r = session.get(Resource, resource_id)
    return _info(r) if r else None


def lock_resource(session: Session, resource_id: uuid.UUID) -> ResourceInfo | None:
    """Per-node row lock (ADR-002). Serialises every write that can change commitments."""
    r = session.scalar(
        select(Resource)
        .where(Resource.id == resource_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    return _info(r) if r else None


def resource_ids(
    session: Session,
    *,
    category: str | None = None,
    department_ids: set[uuid.UUID] | None = None,
) -> list[uuid.UUID]:
    stmt = select(Resource.id)
    if category is not None:
        stmt = stmt.where(Resource.category == category)
    if department_ids is not None:
        stmt = stmt.where(Resource.department_id.in_(department_ids))
    return list(session.scalars(stmt))


def list_resources(
    session: Session,
    *,
    category: str,
    department_id: uuid.UUID | None = None,
    active_only: bool = True,
) -> list[ResourceInfo]:
    stmt = select(Resource).where(Resource.category == category).order_by(Resource.name)
    if department_id is not None:
        stmt = stmt.where(Resource.department_id == department_id)
    if active_only:
        stmt = stmt.where(Resource.status == "ACTIVE")
    return [_info(r) for r in session.scalars(stmt)]


def certification_type_names(session: Session, ids: set[uuid.UUID]) -> dict[uuid.UUID, str]:
    if not ids:
        return {}
    rows = session.execute(
        select(CertificationType.id, CertificationType.name).where(CertificationType.id.in_(ids))
    )
    return {i: n for i, n in rows}


def to_resource_out(info: ResourceInfo) -> ResourceOut:
    p = info.policy
    return ResourceOut(
        id=info.id,
        department_id=info.department_id,
        name=info.name,
        type=info.type,
        category=info.category,
        description=info.description,
        location=info.location,
        capacity=info.capacity,
        gpu_model=info.gpu_model,
        gpu_memory_gb=info.gpu_memory_gb,
        status=info.status,
        version=info.version,
        policy=BookingPolicy(
            min_duration_minutes=p.min_duration_minutes,
            max_duration_minutes=p.max_duration_minutes,
            booking_window_days=p.booking_window_days,
            min_lead_time_minutes=p.min_lead_time_minutes,
            requires_approval=p.requires_approval,
            max_quantity_per_booking=p.max_quantity_per_booking,
            cancellation_cutoff_minutes=p.cancellation_cutoff_minutes,
            allowed_department_ids=list(p.allowed_department_ids),
            required_certification_type_id=p.required_certification_type_id,
        ),
    )
