"""Token validation and the authorisation policy (FR-AUTH-1/2/4, ASR-8)."""

import uuid

import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

from services.identity.auth import TokenVerifier, _profile_from_claims
from services.identity.authz import (
    RESOURCE_MANAGER,
    SYSTEM_ADMIN,
    TECHNICIAN,
    CurrentUser,
    authorize,
    can,
)
from services.platform.config import Settings
from services.platform.errors import DomainError
from tests import support

CS = uuid.uuid4()
PHY = uuid.uuid4()


def verifier() -> TokenVerifier:
    return TokenVerifier(
        Settings(
            oidc_issuer=support.ISSUER,
            oidc_audience=support.AUDIENCE,
            oidc_jwks_url=None,
            oidc_jwks_file=str(support.JWKS_FILE),
        )
    )


def test_valid_token_is_accepted():
    claims = verifier().verify(support.make_token("alice-sub"))
    assert claims["sub"] == "alice-sub"
    assert claims["department"] == "CS"


@pytest.mark.parametrize(
    "token_kwargs",
    [
        {"audience": "another-api"},
        {"issuer": "https://evil.example"},
        {"expires_in": -300},
        {"key": rsa.generate_private_key(public_exponent=65537, key_size=2048)},
    ],
)
def test_invalid_tokens_are_rejected(token_kwargs):
    with pytest.raises(DomainError) as exc:
        verifier().verify(support.make_token("alice-sub", **token_kwargs))
    assert exc.value.status == 401


def test_profile_requires_department_and_base_role():
    claims = {"sub": "x", "department": "CS", "base_role": "STUDENT"}
    assert _profile_from_claims(claims)["department_code"] == "CS"
    for broken in ({**claims, "department": None}, {**claims, "base_role": "ADMIN"}):
        with pytest.raises(DomainError) as exc:
            _profile_from_claims(broken)
        assert exc.value.status == 403


def user(*roles: tuple[str, uuid.UUID | None]) -> CurrentUser:
    return CurrentUser(
        id="u",
        email="u@x",
        display_name="U",
        department_id=CS,
        base_role="STAFF",
        scoped_roles=frozenset(roles),
    )


def test_deny_by_default():
    assert not can(user(), "booking.approve", CS)
    assert not can(user((RESOURCE_MANAGER, CS)), "unknown.action", CS)


def test_roles_are_department_scoped():
    manager = user((RESOURCE_MANAGER, CS))
    assert can(manager, "booking.approve", CS)
    assert not can(manager, "booking.approve", PHY)
    with pytest.raises(DomainError) as exc:
        authorize(manager, "booking.approve", PHY)
    assert exc.value.status == 403


def test_technician_views_but_does_not_approve():
    tech = user((TECHNICIAN, CS))
    assert can(tech, "booking.view_department", CS)
    assert not can(tech, "booking.approve", CS)


def test_admin_views_everything_but_does_not_approve():
    admin = user((SYSTEM_ADMIN, None))
    assert can(admin, "booking.view_department", PHY)
    assert not can(admin, "booking.approve", PHY)
