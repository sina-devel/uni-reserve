import itertools

import pytest

from services.booking import state_machine as sm
from services.platform.errors import DomainError

EVENTS = sorted({event for _, event in sm.TRANSITIONS})
STATES = sorted(sm.ACTIVE | sm.TERMINAL)


def test_initial_state_depends_on_approval():
    assert sm.initial_state(requires_approval=True) == sm.PENDING
    assert sm.initial_state(requires_approval=False) == sm.CONFIRMED


@pytest.mark.parametrize(
    ("state", "event", "expected"),
    [
        (sm.PENDING, "approve", sm.CONFIRMED),
        (sm.PENDING, "reject", sm.REJECTED),
        (sm.PENDING, "expire", sm.EXPIRED),
        (sm.PENDING, "cancel", sm.CANCELLED),
        (sm.CONFIRMED, "cancel", sm.CANCELLED),
        (sm.CONFIRMED, "check_in", sm.CHECKED_IN),
        (sm.CONFIRMED, "mark_no_show", sm.NO_SHOW),
        (sm.CHECKED_IN, "check_out", sm.COMPLETED),
        (sm.CHECKED_IN, "auto_complete", sm.COMPLETED),
    ],
)
def test_legal_transitions(state, event, expected):
    assert sm.next_state(state, event) == expected


@pytest.mark.parametrize(("state", "event"), itertools.product(sorted(sm.TERMINAL), EVENTS))
def test_terminal_states_never_change(state, event):
    with pytest.raises(DomainError) as exc:
        sm.next_state(state, event)
    assert exc.value.code == "INVALID_STATE_TRANSITION"
    assert exc.value.status == 409


def test_every_other_pair_is_rejected():
    for state, event in itertools.product(STATES, EVENTS):
        if (state, event) in sm.TRANSITIONS:
            continue
        with pytest.raises(DomainError):
            sm.next_state(state, event)
