"""Validator chain BR-1…BR-8 (business-rules.md §3).

Validators are pure functions of a RuleContext, so each rule is unit-testable without a
database. A new rule is a new function added to CHAIN, with no change to `booking`
(QAS-8). The order of CHAIN is the specified validation order for the BR-* part:
BR-7 → BR-6 → BR-4 → BR-3 → BR-1 → BR-2 → BR-8 → BR-5.
"""

import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

from services.catalog.api import ResourceInfo


@dataclass(frozen=True)
class Violation:
    rule: str
    code: str
    status: int
    detail: str
    details: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class RuleContext:
    user_department_id: uuid.UUID
    user_suspended_until: datetime | None
    resource: ResourceInfo
    start: datetime
    end: datetime
    quantity: int
    now: datetime
    has_valid_certification: bool
    quota_limit_gpu_hours: float | None  # None = no quota rule for this class and role
    used_gpu_hours: float
    override: bool = False

    @property
    def duration_minutes(self) -> int:
        return int((self.end - self.start).total_seconds() // 60)

    @property
    def requested_gpu_hours(self) -> float:
        return self.quantity * (self.end - self.start).total_seconds() / 3600


Rule = Callable[[RuleContext], Violation | None]


def br7_not_retired(ctx: RuleContext) -> Violation | None:
    if ctx.resource.retired:
        return Violation("BR-7", "RESOURCE_RETIRED", 409, "The GPU node is retired")
    return None


def br6_not_suspended(ctx: RuleContext) -> Violation | None:
    until = ctx.user_suspended_until
    if until is not None and ctx.now < until:
        return Violation(
            "BR-6", "USER_SUSPENDED", 403, "User is suspended", {"suspendedUntil": until}
        )
    return None


def br4_department_allowed(ctx: RuleContext) -> Violation | None:
    allowed = ctx.resource.policy.allowed_department_ids
    if allowed and ctx.user_department_id not in allowed:
        return Violation(
            "BR-4", "DEPARTMENT_NOT_ALLOWED", 403, "Node is restricted to other departments"
        )
    return None


def br3_certification(ctx: RuleContext) -> Violation | None:
    required = ctx.resource.policy.required_certification_type_id
    if required is not None and not ctx.has_valid_certification:
        return Violation(
            "BR-3",
            "CERTIFICATION_REQUIRED",
            403,
            "A valid onboarding certification is required",
            {"certificationTypeId": required},
        )
    return None


def br1_duration(ctx: RuleContext) -> Violation | None:
    p = ctx.resource.policy
    if not p.min_duration_minutes <= ctx.duration_minutes <= p.max_duration_minutes:
        return Violation(
            "BR-1",
            "DURATION_OUT_OF_RANGE",
            422,
            f"Duration must be {p.min_duration_minutes}–{p.max_duration_minutes} minutes",
            {"minMinutes": p.min_duration_minutes, "maxMinutes": p.max_duration_minutes},
        )
    return None


def br2_booking_window(ctx: RuleContext) -> Violation | None:
    p = ctx.resource.policy
    earliest = ctx.now + timedelta(minutes=p.min_lead_time_minutes)
    latest = ctx.now + timedelta(days=p.booking_window_days)
    if not earliest <= ctx.start <= latest:
        return Violation(
            "BR-2",
            "OUTSIDE_BOOKING_WINDOW",
            422,
            "Start is outside the booking window",
            {"earliestStart": earliest, "latestStart": latest},
        )
    return None


def br8_quantity(ctx: RuleContext) -> Violation | None:
    limit = ctx.resource.policy.max_quantity_per_booking or ctx.resource.capacity
    if ctx.quantity > limit:
        return Violation(
            "BR-8",
            "QUANTITY_TOO_LARGE",
            422,
            f"At most {limit} GPUs per booking",
            {"maxQuantityPerBooking": limit},
        )
    return None


def br5_quota(ctx: RuleContext) -> Violation | None:
    limit = ctx.quota_limit_gpu_hours
    if limit is None:
        return None
    if ctx.used_gpu_hours + ctx.requested_gpu_hours > limit + 1e-9:
        return Violation(
            "BR-5",
            "QUOTA_EXCEEDED",
            422,
            "Weekly GPU-hour quota exceeded",
            {
                "limitGpuHours": limit,
                "usedGpuHours": ctx.used_gpu_hours,
                "requestedGpuHours": ctx.requested_gpu_hours,
            },
        )
    return None


# (rule, manager may override it) — OQ-8: only BR-1, BR-2, BR-5, BR-8 are overridable.
CHAIN: list[tuple[Rule, bool]] = [
    (br7_not_retired, False),
    (br6_not_suspended, False),
    (br4_department_allowed, False),
    (br3_certification, False),
    (br1_duration, True),
    (br2_booking_window, True),
    (br8_quantity, True),
    (br5_quota, True),
]

# Eligibility re-checked when a manager approves a PENDING booking (FR-APR-4).
APPROVAL_CHAIN: list[Rule] = [br7_not_retired, br4_department_allowed, br3_certification]


def run_chain(ctx: RuleContext) -> list[Violation]:
    violations = []
    for rule, overridable in CHAIN:
        if ctx.override and overridable:
            continue
        v = rule(ctx)
        if v is not None:
            violations.append(v)
    return violations


def run_approval_chain(ctx: RuleContext) -> list[Violation]:
    # At approval time every lost eligibility is a conflict with the current state (409).
    found = (rule(ctx) for rule in APPROVAL_CHAIN)
    return [Violation(v.rule, v.code, 409, v.detail, v.details) for v in found if v is not None]
