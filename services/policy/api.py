"""Public interface of the policy module. Other modules import only this file."""

import uuid
from datetime import UTC, datetime, timedelta
from typing import Protocol

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from services.catalog.api import ResourceInfo
from services.platform.errors import DomainError
from services.policy.models import Certification, QuotaRule
from services.policy.ports import UsageReader, get_usage_reader, set_usage_reader
from services.policy.validators import RuleContext, Violation, run_approval_chain, run_chain

__all__ = [
    "UsageReader",
    "get_usage_reader",
    "set_usage_reader",
    "Violation",
    "check_approval",
    "evaluate_booking",
    "raise_first",
    "week_bounds",
]


class UserLike(Protocol):
    id: str
    department_id: uuid.UUID
    base_role: str
    suspended_until: datetime | None


def week_bounds(t: datetime) -> tuple[datetime, datetime]:
    """ISO week (Monday 00:00 UTC to next Monday) containing t."""
    day = t.astimezone(UTC).date()
    monday = day - timedelta(days=day.weekday())
    start = datetime(monday.year, monday.month, monday.day, tzinfo=UTC)
    return start, start + timedelta(days=7)


def has_valid_certification(
    session: Session, user_id: str, certification_type_id: uuid.UUID, now: datetime
) -> bool:
    found = session.scalar(
        select(Certification.id).where(
            Certification.user_id == user_id,
            Certification.certification_type_id == certification_type_id,
            Certification.revoked_at.is_(None),
            or_(Certification.valid_until.is_(None), Certification.valid_until >= now.date()),
        )
    )
    return found is not None


def quota_limit(
    session: Session, department_id: uuid.UUID, category: str, role: str
) -> float | None:
    return session.scalar(
        select(QuotaRule.gpu_hours_per_week).where(
            QuotaRule.department_id == department_id,
            QuotaRule.category == category,
            QuotaRule.role == role,
        )
    )


def _context(
    session: Session,
    user: UserLike,
    resource: ResourceInfo,
    start: datetime,
    end: datetime,
    quantity: int,
    now: datetime,
    override: bool,
    usage: UsageReader | None,
) -> RuleContext:
    required = resource.policy.required_certification_type_id
    limit = None
    used = 0.0
    if usage is not None:
        limit = quota_limit(session, resource.department_id, resource.category, user.base_role)
        if limit is not None:
            ws, we = week_bounds(start)
            used = usage.gpu_hours(session, user.id, resource.category, ws, we)
    return RuleContext(
        user_department_id=user.department_id,
        user_suspended_until=user.suspended_until,
        resource=resource,
        start=start,
        end=end,
        quantity=quantity,
        now=now,
        has_valid_certification=(
            required is None or has_valid_certification(session, user.id, required, now)
        ),
        quota_limit_gpu_hours=limit,
        used_gpu_hours=used,
        override=override,
    )


def evaluate_booking(
    session: Session,
    *,
    user: UserLike,
    resource: ResourceInfo,
    start: datetime,
    end: datetime,
    quantity: int,
    now: datetime,
    usage: UsageReader,
    override: bool = False,
) -> list[Violation]:
    """All BR-* violations of a booking request, in the specified order."""
    ctx = _context(session, user, resource, start, end, quantity, now, override, usage)
    return run_chain(ctx)


def check_approval(
    session: Session,
    *,
    user: UserLike,
    resource: ResourceInfo,
    start: datetime,
    end: datetime,
    quantity: int,
    now: datetime,
) -> list[Violation]:
    ctx = _context(session, user, resource, start, end, quantity, now, False, None)
    return run_approval_chain(ctx)


def raise_first(violations: list[Violation]) -> None:
    if violations:
        v = violations[0]
        raise DomainError(v.code, v.status, v.detail, {"rule": v.rule, **v.details})
