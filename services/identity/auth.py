"""OIDC bearer-token validation and the current-user dependency (FR-AUTH-1, FR-AUTH-2).

The API never issues tokens. It validates the SSO's JWT (signature via cached JWKS,
iss, aud, exp) and refreshes the user's profile from the claims.
"""

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

import jwt
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from services.identity.authz import BASE_ROLES, CurrentUser
from services.identity.models import Department, ScopedRole, User
from services.platform.config import Settings, get_settings
from services.platform.db import get_session
from services.platform.errors import DomainError, forbidden

_bearer = HTTPBearer(auto_error=False)


def _unauthenticated(detail: str) -> DomainError:
    return DomainError("UNAUTHENTICATED", 401, detail, headers={"WWW-Authenticate": "Bearer"})


class TokenVerifier:
    def __init__(self, settings: Settings) -> None:
        self._issuer = settings.oidc_issuer
        self._audience = settings.oidc_audience
        self._client: jwt.PyJWKClient | None = None
        self._keys: dict[str, Any] = {}
        if settings.oidc_jwks_file:
            jwks = jwt.PyJWKSet.from_dict(json.loads(Path(settings.oidc_jwks_file).read_text()))
            self._keys = {k.key_id: k.key for k in jwks.keys}
        elif settings.oidc_jwks_url:
            self._client = jwt.PyJWKClient(settings.oidc_jwks_url, cache_keys=True, lifespan=300)
        else:
            raise RuntimeError("Set UNIRESERVE_OIDC_JWKS_URL or UNIRESERVE_OIDC_JWKS_FILE")

    def _signing_key(self, token: str) -> Any:
        if self._client is not None:
            return self._client.get_signing_key_from_jwt(token).key
        kid = jwt.get_unverified_header(token).get("kid")
        if kid not in self._keys:
            raise jwt.InvalidKeyError("unknown key id")
        return self._keys[kid]

    def verify(self, token: str) -> dict[str, Any]:
        try:
            return jwt.decode(
                token,
                self._signing_key(token),
                algorithms=["RS256"],
                audience=self._audience,
                issuer=self._issuer,
                leeway=30,
                options={"require": ["exp", "iss", "sub"]},
            )
        except jwt.PyJWTError as exc:
            raise _unauthenticated(f"Invalid token: {exc}") from exc


@lru_cache
def get_token_verifier() -> TokenVerifier:
    return TokenVerifier(get_settings())


def _profile_from_claims(claims: dict[str, Any]) -> dict[str, Any]:
    department = claims.get("department")
    base_role = claims.get("base_role")
    if not department or base_role not in BASE_ROLES:
        raise forbidden("Token lacks a department or a valid base_role claim")
    return {
        "id": claims["sub"],
        "email": claims.get("email") or f"{claims['sub']}@invalid",
        "display_name": claims.get("name") or claims.get("preferred_username") or claims["sub"],
        "department_code": department,
        "base_role": base_role,
    }


def _department_id(session: Session, code: str) -> Any:
    dept_id = session.scalar(select(Department.id).where(Department.code == code))
    if dept_id is None:
        session.execute(insert(Department).values(code=code, name=code).on_conflict_do_nothing())
        dept_id = session.scalar(select(Department.id).where(Department.code == code))
    return dept_id


def sync_user(session: Session, claims: dict[str, Any]) -> CurrentUser:
    """Refresh the local user row from SSO claims (writes only when something changed)."""
    profile = _profile_from_claims(claims)
    values = {
        "id": profile["id"],
        "email": profile["email"],
        "display_name": profile["display_name"],
        "department_id": _department_id(session, profile["department_code"]),
        "base_role": profile["base_role"],
    }
    user = session.get(User, values["id"])
    if user is None or any(getattr(user, k) != v for k, v in values.items()):
        stmt = insert(User).values(**values)
        session.execute(
            stmt.on_conflict_do_update(
                index_elements=[User.id],
                set_={k: stmt.excluded[k] for k in values if k != "id"},
            )
        )
        session.expire_all()
        user = session.get(User, values["id"])
    assert user is not None
    roles = session.execute(
        select(ScopedRole.role, ScopedRole.department_id).where(ScopedRole.user_id == user.id)
    ).all()
    session.commit()
    return CurrentUser(
        id=user.id,
        email=user.email,
        display_name=user.display_name,
        department_id=user.department_id,
        base_role=user.base_role,
        scoped_roles=frozenset((r, d) for r, d in roles),
        suspended_until=user.suspended_until,
    )


def current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    session: Session = Depends(get_session),
    verifier: TokenVerifier = Depends(get_token_verifier),
) -> CurrentUser:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise _unauthenticated("Missing bearer token")
    return sync_user(session, verifier.verify(credentials.credentials))
