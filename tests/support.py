"""Test support: a local signing key that plays the university SSO, and DB helpers.

Importing this module configures the API (via environment variables) to trust the test
key through a static JWKS file, so tests never need Keycloak.
"""

import json
import os
import tempfile
import time
import uuid
from pathlib import Path
from typing import Any

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa

ROOT = Path(__file__).resolve().parent.parent
ISSUER = "https://sso.test/realms/unireserve"
AUDIENCE = "unireserve-api"
KID = "test-key-1"

_private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
_jwk = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(_private_key.public_key()))
_jwk.update({"kid": KID, "use": "sig", "alg": "RS256"})
JWKS_FILE = Path(tempfile.mkdtemp(prefix="unireserve-test-")) / "jwks.json"
JWKS_FILE.write_text(json.dumps({"keys": [_jwk]}))

TEST_DATABASE_URL = os.environ.setdefault(
    "UNIRESERVE_DATABASE_URL",
    "postgresql+psycopg://unireserve:unireserve@localhost:5432/unireserve_test",
)
os.environ["UNIRESERVE_OIDC_ISSUER"] = ISSUER
os.environ["UNIRESERVE_OIDC_AUDIENCE"] = AUDIENCE
os.environ["UNIRESERVE_OIDC_JWKS_FILE"] = str(JWKS_FILE)
os.environ.pop("UNIRESERVE_OIDC_JWKS_URL", None)


def make_token(
    sub: str,
    *,
    department: str = "CS",
    base_role: str = "STUDENT",
    email: str | None = None,
    name: str | None = None,
    audience: str = AUDIENCE,
    issuer: str = ISSUER,
    expires_in: int = 3600,
    key: Any = None,
) -> str:
    now = int(time.time())
    claims = {
        "sub": sub,
        "iss": issuer,
        "aud": audience,
        "iat": now,
        "exp": now + expires_in,
        "email": email or f"{sub[:8]}@uni.example",
        "name": name or f"User {sub[:8]}",
        "department": department,
        "base_role": base_role,
    }
    return jwt.encode(claims, key or _private_key, algorithm="RS256", headers={"kid": KID})


def auth(sub: str, **kwargs: Any) -> dict[str, str]:
    return {"Authorization": f"Bearer {make_token(sub, **kwargs)}"}


def idem() -> dict[str, str]:
    return {"Idempotency-Key": str(uuid.uuid4())}


def migrate_fresh_database() -> None:
    """Drop and recreate the schema, then run all migrations (tests the migrations too)."""
    from alembic import command
    from alembic.config import Config
    from sqlalchemy import create_engine, text

    engine = create_engine(TEST_DATABASE_URL)
    with engine.begin() as conn:
        conn.execute(text("DROP SCHEMA IF EXISTS public CASCADE"))
        conn.execute(text("CREATE SCHEMA public"))
    engine.dispose()
    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(ROOT / "migrations"))
    command.upgrade(cfg, "head")


def reset_data() -> None:
    """Empty every table (TRUNCATE bypasses the row-level append-only trigger) and reseed."""
    from sqlalchemy import text

    from scripts.seed import seed
    from services.platform.db import Base, session_factory

    tables = ", ".join(t.name for t in Base.metadata.sorted_tables)
    with session_factory()() as session:
        session.execute(text(f"TRUNCATE {tables} CASCADE"))
        session.commit()
        seed(session)
