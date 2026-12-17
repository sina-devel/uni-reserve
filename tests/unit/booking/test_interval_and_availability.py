from datetime import UTC, datetime, timedelta, timezone

import pytest

from services.booking.availability import Load, Slot, peak_load, timeline
from services.booking.interval import check_interval, check_quantity, is_aligned, to_utc
from services.platform.errors import DomainError


def t(hour: int, minute: int = 0) -> datetime:
    return datetime(2026, 12, 8, hour, minute, tzinfo=UTC)


def test_to_utc_rejects_naive_and_converts_offsets():
    with pytest.raises(DomainError):
        to_utc(datetime(2026, 12, 8, 10))
    tehran = timezone(timedelta(hours=3, minutes=30))
    assert to_utc(datetime(2026, 12, 8, 13, 30, tzinfo=tehran)) == t(10)


def test_alignment_is_checked_in_utc():
    assert is_aligned(t(10, 15))
    assert not is_aligned(t(10, 5))
    nepal = timezone(timedelta(hours=5, minutes=45))
    assert is_aligned(datetime(2026, 12, 8, 15, 45, tzinfo=nepal))  # = 10:00 UTC


@pytest.mark.parametrize(
    ("start", "end"),
    [
        (t(12), t(10)),
        (t(10), t(10)),
        (t(10, 7), t(11)),
        (t(10), t(10) + timedelta(days=14, minutes=15)),
    ],
)
def test_invalid_intervals(start, end):
    with pytest.raises(DomainError) as exc:
        check_interval(start, end)
    assert exc.value.code == "INVALID_INTERVAL"


def test_fourteen_days_is_the_limit():
    check_interval(t(10), t(10) + timedelta(days=14))


def test_quantity_bounds():
    check_quantity(8, 8)
    for q in (0, 9):
        with pytest.raises(DomainError):
            check_quantity(q, 8)


def test_peak_load_overlapping_and_adjacent():
    loads = [Load(t(10), t(12), 5), Load(t(11), t(13), 3), Load(t(13), t(14), 8)]
    assert peak_load(loads, t(10), t(14)) == 8
    assert peak_load(loads, t(10), t(11)) == 5
    assert peak_load(loads, t(11), t(12)) == 8
    # Half-open: a booking ending at 13:00 and one starting at 13:00 never overlap
    assert peak_load(loads, t(12), t(14)) == 8
    assert peak_load([Load(t(10), t(12), 5), Load(t(12), t(13), 5)], t(10), t(13)) == 5


def test_timeline_matches_ac_2_1():
    slots = timeline(8, [Load(t(10), t(12), 5)], [], t(8), t(14))
    assert slots == [Slot(t(8), t(10), 8), Slot(t(10), t(12), 3), Slot(t(12), t(14), 8)]


def test_timeline_merges_equal_neighbours_and_marks_maintenance():
    loads = [Load(t(9), t(10), 2), Load(t(10), t(11), 2)]
    slots = timeline(8, loads, [(t(12), t(13))], t(8), t(14))
    assert slots == [
        Slot(t(8), t(9), 8),
        Slot(t(9), t(11), 6),
        Slot(t(11), t(12), 8),
        Slot(t(12), t(13), 0, maintenance=True),
        Slot(t(13), t(14), 8),
    ]
