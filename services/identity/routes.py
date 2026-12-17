import uuid

from fastapi import APIRouter, Depends

from services.identity.auth import current_user
from services.identity.authz import CurrentUser
from services.platform.schemas import ApiModel, UtcDateTime

router = APIRouter(tags=["users"])


class ScopedRoleOut(ApiModel):
    role: str
    department_id: uuid.UUID | None


class UserOut(ApiModel):
    id: str
    email: str
    display_name: str
    department_id: uuid.UUID
    base_role: str
    scoped_roles: list[ScopedRoleOut]
    suspended_until: UtcDateTime | None


@router.get("/users/me", response_model=UserOut, operation_id="getCurrentUser")
def get_current_user(user: CurrentUser = Depends(current_user)) -> UserOut:
    return UserOut(
        id=user.id,
        email=user.email,
        display_name=user.display_name,
        department_id=user.department_id,
        base_role=user.base_role,
        scoped_roles=[
            ScopedRoleOut(role=r, department_id=d)
            for r, d in sorted(user.scoped_roles, key=lambda x: (x[0], str(x[1])))
        ],
        suspended_until=user.suspended_until,
    )
