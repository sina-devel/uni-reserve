from datetime import UTC, datetime, timedelta, timezone

from services.platform.clock import FixedClock, SystemClock
from services.platform.schemas import ApiModel, UtcDateTime, decode_cursor, next_cursor
from services.policy.api import week_bounds


def test_fixed_clock_is_controllable():
    clock = FixedClock(datetime(2026, 12, 7, 9, tzinfo=UTC))
    clock.advance(timedelta(minutes=30))
    assert clock.now() == datetime(2026, 12, 7, 9, 30, tzinfo=UTC)
    assert SystemClock().now().tzinfo is UTC


class Sample(ApiModel):
    created_at: UtcDateTime


def test_json_is_camel_case_with_utc_z():
    plus_one = timezone(timedelta(hours=1))
    dumped = Sample(created_at=datetime(2026, 12, 8, 11, tzinfo=plus_one)).model_dump(
        mode="json", by_alias=True
    )
    assert dumped == {"createdAt": "2026-12-08T10:00:00Z"}


def test_cursor_round_trip():
    assert decode_cursor(None) == 0
    assert decode_cursor("garbage") == 0
    assert next_cursor(0, 20, 20) == "20"
    assert next_cursor(20, 20, 3) is None


def test_iso_week_bounds_start_on_monday_utc():
    start, end = week_bounds(datetime(2026, 12, 10, 23, tzinfo=UTC))  # Thursday
    assert start == datetime(2026, 12, 7, tzinfo=UTC)
    assert end - start == timedelta(days=7)
