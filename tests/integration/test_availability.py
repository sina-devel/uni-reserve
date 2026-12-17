"""Availability timeline and search (FR-AVL-1..3, AC-2.x)."""

from tests.integration.helpers import ALICE, BOB, GPU_01, book, code

API = "/api/v1"


def test_ac_2_1_remaining_capacity_is_shown(client):
    assert book(client, BOB, quantity=5).status_code == 201  # 10:00-12:00
    r = client.get(
        f"{API}/resources/{GPU_01}/availability",
        params={"from": "2026-12-08T08:00:00Z", "to": "2026-12-08T14:00:00Z"},
        headers=ALICE,
    )
    assert r.status_code == 200
    assert [(i["start"], i["end"], i["remainingCapacity"]) for i in r.json()["intervals"]] == [
        ("2026-12-08T08:00:00Z", "2026-12-08T10:00:00Z", 8),
        ("2026-12-08T10:00:00Z", "2026-12-08T12:00:00Z", 3),
        ("2026-12-08T12:00:00Z", "2026-12-08T14:00:00Z", 8),
    ]


def test_ac_2_2_other_bookers_are_anonymous(client):
    bob = book(client, BOB).json()
    r = client.get(
        f"{API}/resources/{GPU_01}/availability",
        params={"from": "2026-12-08T00:00:00Z", "to": "2026-12-09T00:00:00Z"},
        headers=ALICE,
    )
    assert bob["userId"] not in r.text
    assert "Bob" not in r.text


def test_ac_2_3_range_limit(client):
    r = client.get(
        f"{API}/resources/{GPU_01}/availability",
        params={"from": "2026-12-08T00:00:00Z", "to": "2027-01-09T00:00:00Z"},
        headers=ALICE,
    )
    assert r.status_code == 422
    assert code(r) == "RANGE_TOO_LARGE"


def test_search_finds_nodes_with_enough_free_gpus(client):
    book(client, BOB, quantity=6)  # GPU-01 has 2 left 10-12, GPU-02 has 4
    params = {
        "category": "gpu-rtx",
        "start": "2026-12-08T10:00:00Z",
        "end": "2026-12-08T12:00:00Z",
        "quantity": 3,
    }
    hits = client.get(f"{API}/availability/search", params=params, headers=ALICE).json()
    assert [(h["resource"]["name"], h["remainingCapacity"]) for h in hits] == [("GPU-02", 4)]
