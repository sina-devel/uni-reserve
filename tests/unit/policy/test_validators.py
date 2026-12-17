"""Validator chain BR-1…BR-8 as pure functions (no database)."""

import uuid
from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest

from services.catalog.api import PolicyInfo, ResourceInfo
from services.policy.validators import (
    CHAIN,
    RuleContext,
    br1_duration,
    br2_booking_window,
    br3_certification,
    br4_department_allowed,
    br5_quota,
    br6_not_suspended,
    br7_not_retired,
    br8_quantity,
    run_approval_chain,
    run_chain,
)

NOW = datetime(2026, 12, 7, 9, 0, tzinfo=UTC)
CS = uuid.uuid4()
PHY = uuid.uuid4()
POLICY = PolicyInfo(
    min_duration_minutes=15,
    max_duration_minutes=240,
    booking_window_days=30,
    min_lead_time_minutes=0,
    requires_approval=False,
    max_quantity_per_booking=None,
    cancellation_cutoff_minutes=120,
    allowed_department_ids=(),
    required_certification_type_id=None,
)
NODE = ResourceInfo(
    id=uuid.uuid4(),
    department_id=CS,
    name="GPU-01",
    type="COMPUTE",
    category="gpu-rtx",
    description=None,
    location=None,
    capacity=8,
    gpu_model=None,
    gpu_memory_gb=None,
    status="ACTIVE",
    version=1,
    policy=POLICY,
)


def ctx(**overrides) -> RuleContext:
    base = RuleContext(
        user_department_id=CS,
        user_suspended_until=None,
        resource=NODE,
        start=NOW + timedelta(days=1),
        end=NOW + timedelta(days=1, hours=2),
        quantity=2,
        now=NOW,
        has_valid_certification=True,
        quota_limit_gpu_hours=None,
        used_gpu_hours=0.0,
    )
    return replace(base, **overrides)


def node(**policy_overrides) -> ResourceInfo:
    return replace(NODE, policy=replace(POLICY, **policy_overrides))


def test_valid_request_has_no_violations():
    assert run_chain(ctx()) == []


def test_br7_retired():
    assert br7_not_retired(ctx(resource=replace(NODE, status="RETIRED"))).code == "RESOURCE_RETIRED"


def test_br6_suspension_ends():
    until = NOW + timedelta(days=3)
    assert br6_not_suspended(ctx(user_suspended_until=until)).status == 403
    assert br6_not_suspended(ctx(user_suspended_until=until, now=until)) is None


def test_br4_empty_list_means_all_departments():
    assert br4_department_allowed(ctx()) is None
    restricted = node(allowed_department_ids=(PHY,))
    assert br4_department_allowed(ctx(resource=restricted)).code == "DEPARTMENT_NOT_ALLOWED"
    assert br4_department_allowed(ctx(resource=restricted, user_department_id=PHY)) is None


def test_br3_only_when_required():
    assert br3_certification(ctx(has_valid_certification=False)) is None
    required = node(required_certification_type_id=uuid.uuid4())
    v = br3_certification(ctx(resource=required, has_valid_certification=False))
    assert (v.code, v.status) == ("CERTIFICATION_REQUIRED", 403)


@pytest.mark.parametrize(("minutes", "ok"), [(15, True), (240, True), (255, False)])
def test_br1_duration_bounds(minutes, ok):
    start = NOW + timedelta(days=1)
    v = br1_duration(ctx(start=start, end=start + timedelta(minutes=minutes)))
    assert (v is None) is ok


def test_br2_booking_window_bounds():
    assert br2_booking_window(ctx(start=NOW)) is None
    assert br2_booking_window(ctx(start=NOW - timedelta(minutes=15))) is not None
    assert br2_booking_window(ctx(start=NOW + timedelta(days=30))) is None
    assert br2_booking_window(ctx(start=NOW + timedelta(days=30, minutes=15))) is not None
    lead = node(min_lead_time_minutes=60)
    assert br2_booking_window(ctx(resource=lead, start=NOW + timedelta(minutes=45))) is not None


def test_br8_defaults_to_capacity():
    assert br8_quantity(ctx(quantity=8)) is None
    limited = node(max_quantity_per_booking=4)
    assert br8_quantity(ctx(resource=limited, quantity=5)).code == "QUANTITY_TOO_LARGE"


def test_br5_counts_gpu_hours_not_hours():
    # 2 GPUs x 2 h = 4 GPU-hours
    assert br5_quota(ctx(quota_limit_gpu_hours=10, used_gpu_hours=6)) is None
    v = br5_quota(ctx(quota_limit_gpu_hours=10, used_gpu_hours=6.25))
    assert v.code == "QUOTA_EXCEEDED"
    assert v.details["requestedGpuHours"] == 4
    assert br5_quota(ctx(quota_limit_gpu_hours=None, used_gpu_hours=1e6)) is None


def test_chain_order_matches_business_rules():
    order = [rule.__name__.split("_")[0] for rule, _ in CHAIN]
    assert order == ["br7", "br6", "br4", "br3", "br1", "br2", "br8", "br5"]


def test_first_violation_follows_order():
    bad = ctx(
        resource=replace(node(max_quantity_per_booking=1), status="RETIRED"),
        quantity=4,
        end=NOW + timedelta(days=1, hours=9),
    )
    assert [v.rule for v in run_chain(bad)] == ["BR-7", "BR-1", "BR-8"]


def test_override_skips_only_overridable_rules():
    bad = ctx(
        user_suspended_until=NOW + timedelta(days=1),
        end=NOW + timedelta(days=1, hours=9),
        quota_limit_gpu_hours=1,
        override=True,
    )
    assert [v.rule for v in run_chain(bad)] == ["BR-6"]


def test_approval_chain_reports_conflicts():
    required = node(required_certification_type_id=uuid.uuid4())
    found = run_approval_chain(ctx(resource=required, has_valid_certification=False))
    assert [(v.code, v.status) for v in found] == [("CERTIFICATION_REQUIRED", 409)]
