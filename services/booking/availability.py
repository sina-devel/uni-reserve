"""Pure capacity arithmetic over half-open intervals (INV-1, FR-AVL-1)."""

from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class Load:
    start: datetime
    end: datetime
    quantity: int


@dataclass(frozen=True)
class Slot:
    start: datetime
    end: datetime
    remaining_capacity: int
    maintenance: bool = False


def peak_load(loads: list[Load], start: datetime, end: datetime) -> int:
    """Maximum number of GPUs held at any instant of [start, end)."""
    events: list[tuple[datetime, int]] = []
    for load in loads:
        s, e = max(load.start, start), min(load.end, end)
        if s < e:
            events.append((s, load.quantity))
            events.append((e, -load.quantity))
    # Half-open intervals: at the same instant, releases happen before acquisitions.
    events.sort(key=lambda ev: (ev[0], ev[1]))
    current = peak = 0
    for _, delta in events:
        current += delta
        peak = max(peak, current)
    return peak


def timeline(
    capacity: int,
    loads: list[Load],
    maintenance: list[tuple[datetime, datetime]],
    start: datetime,
    end: datetime,
) -> list[Slot]:
    """Contiguous slots covering [start, end) with the remaining GPUs in each."""
    points = {start, end}
    for load in loads:
        points.update(p for p in (load.start, load.end) if start < p < end)
    for ms, me in maintenance:
        points.update(p for p in (ms, me) if start < p < end)
    ordered = sorted(points)
    slots: list[Slot] = []
    for a, b in zip(ordered, ordered[1:], strict=False):
        used = sum(load.quantity for load in loads if load.start < b and load.end > a)
        blocked = any(ms < b and me > a for ms, me in maintenance)
        remaining = 0 if blocked else max(0, capacity - used)
        prev = slots[-1] if slots else None
        if prev and prev.remaining_capacity == remaining and prev.maintenance == blocked:
            slots[-1] = Slot(prev.start, b, remaining, blocked)
        else:
            slots.append(Slot(a, b, remaining, blocked))
    return slots
