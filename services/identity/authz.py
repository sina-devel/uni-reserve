"""Central, deny-by-default authorisation policy (ASR-8, FR-AUTH-4)."""

import uuid
from dataclasses import dataclass
from datetime import datetime

from services.platform.errors import forbidden

STUDENT = "STUDENT"
STAFF = "STAFF"
RESOURCE_MANAGER = "RESOURCE_MANAGER"
TECHNICIAN = "TECHNICIAN"
SYSTEM_ADMIN = "SYSTEM_ADMIN"
BASE_ROLES = frozenset({STUDENT, STAFF})


@dataclass(frozen=True)
class CurrentUser:
    id: str
    email: str
    display_name: str
    department_id: uuid.UUID
    base_role: str
    scoped_roles: frozenset[tuple[str, uuid.UUID | None]]
    suspended_until: datetime | None = None

    @property
    def is_admin(self) -> bool:
        return (SYSTEM_ADMIN, None) in self.scoped_roles

    def departments_with(self, *roles: str) -> set[uuid.UUID]:
        return {d for r, d in self.scoped_roles if r in roles and d is not None}


# action -> scoped roles that may perform it on a department's resources
_ACTIONS: dict[str, tuple[str, ...]] = {
    "resource.create": (RESOURCE_MANAGER,),
    "booking.approve": (RESOURCE_MANAGER,),
    "booking.override": (RESOURCE_MANAGER,),
    "booking.cancel_any": (RESOURCE_MANAGER,),
    "booking.view_department": (RESOURCE_MANAGER, TECHNICIAN),
    "certification.manage": (RESOURCE_MANAGER,),
    "quota.manage": (RESOURCE_MANAGER,),
}
_ADMIN_ACTIONS = frozenset({"booking.view_department"})


def can(user: CurrentUser, action: str, department_id: uuid.UUID | None = None) -> bool:
    """department_id=None means "in any department" (e.g. certification types are global)."""
    roles = _ACTIONS.get(action)
    if roles is None:
        return False
    if user.is_admin and action in _ADMIN_ACTIONS:
        return True
    if department_id is None:
        return bool(user.departments_with(*roles))
    return department_id in user.departments_with(*roles)


def authorize(user: CurrentUser, action: str, department_id: uuid.UUID | None = None) -> None:
    if not can(user, action, department_id):
        raise forbidden(f"Not allowed: {action}")
