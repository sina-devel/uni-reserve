"""Runtime configuration, read from environment variables prefixed with UNIRESERVE_."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="UNIRESERVE_")

    database_url: str = "postgresql+psycopg://unireserve:unireserve@localhost:5432/unireserve"
    db_pool_size: int = 20
    db_max_overflow: int = 10

    # OIDC (university SSO; Keycloak locally). The issuer is what the browser sees,
    # the JWKS URL is what the API container can reach.
    oidc_issuer: str = "http://localhost:8081/realms/unireserve"
    oidc_audience: str = "unireserve-api"
    oidc_jwks_url: str | None = (
        "http://localhost:8081/realms/unireserve/protocol/openid-connect/certs"
    )
    oidc_jwks_file: str | None = None  # tests: static JWKS instead of a URL

    # ADR-002: bounded waiting for the per-node lock
    lock_timeout_ms: int = 2000
    statement_timeout_ms: int = 5000

    smtp_host: str = "localhost"
    smtp_port: int = 1025
    mail_from: str = "unireserve@localhost"

    worker_interval_seconds: float = 5.0
    log_level: str = "INFO"


@lru_cache
def get_settings() -> Settings:
    return Settings()
