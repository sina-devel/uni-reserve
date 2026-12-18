"""Development seed data, idempotent. Mirrors the Gherkin background (acceptance-criteria.md)
in the GPU scope. User ids equal the Keycloak user ids in the realm import, so a login maps
onto these rows. Run: python -m scripts.seed
"""

import uuid

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from services.catalog.models import CertificationType, Resource
from services.identity.models import Department, ScopedRole, User
from services.platform.db import session_factory
from services.policy.models import QuotaRule

CS = uuid.UUID("6f1c0000-0000-4000-8000-0000000000c5")
PHY = uuid.UUID("6f1c0000-0000-4000-8000-000000000f15")
A100_ONBOARDING = uuid.UUID("a1000000-0000-4000-8000-000000000001")

ALICE = "11111111-1111-4111-8111-111111111111"
BOB = "22222222-2222-4222-8222-222222222222"
MARIA = "33333333-3333-4333-8333-333333333333"
CARL = "44444444-4444-4444-8444-444444444444"

DEPARTMENTS = [
    {"id": CS, "code": "CS", "name": "Computer Science"},
    {"id": PHY, "code": "PHY", "name": "Physics"},
]
USERS = [
    {
        "id": ALICE,
        "email": "alice@uni.example",
        "display_name": "Alice Student",
        "department_id": CS,
        "base_role": "STUDENT",
    },  # noqa: E501
    {
        "id": BOB,
        "email": "bob@uni.example",
        "display_name": "Bob Student",
        "department_id": CS,
        "base_role": "STUDENT",
    },  # noqa: E501
    {
        "id": MARIA,
        "email": "maria@uni.example",
        "display_name": "Maria Manager",
        "department_id": CS,
        "base_role": "STAFF",
    },  # noqa: E501
    {
        "id": CARL,
        "email": "carl@uni.example",
        "display_name": "Carl Operator",
        "department_id": CS,
        "base_role": "STAFF",
    },  # noqa: E501
]
ROLES = [
    {"user_id": MARIA, "role": "RESOURCE_MANAGER", "department_id": CS},
    {"user_id": CARL, "role": "TECHNICIAN", "department_id": CS},
]
CERTIFICATION_TYPES = [
    {"id": A100_ONBOARDING, "code": "A100-FAIR-USE", "name": "A100 fair-use training"},
]
_POLICY = {
    "min_duration_minutes": 15,
    "max_duration_minutes": 240,
    "booking_window_days": 30,
    "min_lead_time_minutes": 0,
    "requires_approval": False,
    "max_quantity_per_booking": None,
    "cancellation_cutoff_minutes": 120,
    "allowed_department_ids": [],
    "required_certification_type_id": None,
}
RESOURCES = [
    {
        **_POLICY,
        "id": uuid.UUID("9e000000-0000-4000-8000-000000000001"),
        "department_id": CS,
        "name": "GPU-01",
        "type": "COMPUTE",
        "category": "gpu-rtx",
        "description": "8x RTX 4090 workstation node for coursework and theses",
        "location": "DC-1 / rack 3",
        "capacity": 8,
        "gpu_model": "NVIDIA RTX 4090",
        "gpu_memory_gb": 24,
    },
    {
        **_POLICY,
        "id": uuid.UUID("9e000000-0000-4000-8000-000000000002"),
        "department_id": CS,
        "name": "GPU-02",
        "type": "COMPUTE",
        "category": "gpu-rtx",
        "description": "4x RTX 4090 node",
        "location": "DC-1 / rack 3",
        "capacity": 4,
        "gpu_model": "NVIDIA RTX 4090",
        "gpu_memory_gb": 24,
    },
    {
        **_POLICY,
        "id": uuid.UUID("9e000000-0000-4000-8000-000000000003"),
        "department_id": CS,
        "name": "A100-01",
        "type": "COMPUTE",
        "category": "gpu-a100",
        "description": "4x A100 80 GB; approval and onboarding required",
        "location": "DC-1 / rack 7",
        "capacity": 4,
        "gpu_model": "NVIDIA A100",
        "gpu_memory_gb": 80,
        "requires_approval": True,
        "max_duration_minutes": 480,
        "required_certification_type_id": A100_ONBOARDING,
    },
]
QUOTAS = [
    {"department_id": CS, "category": "gpu-rtx", "role": "STUDENT", "gpu_hours_per_week": 40},
    {"department_id": CS, "category": "gpu-rtx", "role": "STAFF", "gpu_hours_per_week": 80},
    {"department_id": CS, "category": "gpu-a100", "role": "STUDENT", "gpu_hours_per_week": 16},
    {"department_id": CS, "category": "gpu-a100", "role": "STAFF", "gpu_hours_per_week": 40},
]


def seed(session: Session) -> None:
    for model, rows in (
        (Department, DEPARTMENTS),
        (User, USERS),
        (ScopedRole, ROLES),
        (CertificationType, CERTIFICATION_TYPES),
        (Resource, RESOURCES),
        (QuotaRule, QUOTAS),
    ):
        for row in rows:
            session.execute(insert(model).values(**row).on_conflict_do_nothing())
    session.commit()


if __name__ == "__main__":
    with session_factory()() as s:
        seed(s)
    print("seed data loaded")
