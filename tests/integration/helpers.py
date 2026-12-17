"""Shortcuts for the seeded users and nodes (scripts/seed.py)."""

from typing import Any

from fastapi.testclient import TestClient

from scripts import seed
from tests.support import auth, idem

ALICE = auth(seed.ALICE, base_role="STUDENT", email="alice@uni.example", name="Alice Student")
BOB = auth(seed.BOB, base_role="STUDENT", email="bob@uni.example", name="Bob Student")
MARIA = auth(seed.MARIA, base_role="STAFF", email="maria@uni.example", name="Maria Manager")
CARL = auth(seed.CARL, base_role="STAFF", email="carl@uni.example", name="Carl Operator")

GPU_01 = str(seed.RESOURCES[0]["id"])  # capacity 8, no approval, gpu-rtx
GPU_02 = str(seed.RESOURCES[1]["id"])  # capacity 4, gpu-rtx
A100_01 = str(seed.RESOURCES[2]["id"])  # capacity 4, approval + certification, gpu-a100


def book(
    client: TestClient,
    who: dict[str, str],
    resource: str = GPU_01,
    start: str = "2026-12-08T10:00:00Z",
    end: str = "2026-12-08T12:00:00Z",
    quantity: int = 1,
    headers: dict[str, str] | None = None,
    **extra: Any,
):
    body = {"resourceId": resource, "start": start, "end": end, "quantity": quantity, **extra}
    return client.post("/api/v1/bookings", json=body, headers={**who, **(headers or idem())})


def code(response) -> str:
    return response.json().get("code")
