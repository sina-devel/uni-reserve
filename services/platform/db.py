"""Database engine, declarative base and per-request sessions (shared kernel)."""

import threading
from collections.abc import Iterator

from sqlalchemy import Engine, MetaData, create_engine, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from services.platform.config import get_settings

NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    """One metadata for the whole monolith; each module declares only its own tables."""

    metadata = MetaData(naming_convention=NAMING_CONVENTION)


_engine: Engine | None = None
_factory: sessionmaker[Session] | None = None
# Request handlers run in a thread pool: without this lock, the first burst of concurrent
# requests could create several engines, each with its own connection pool.
_init_lock = threading.Lock()


def get_engine() -> Engine:
    global _engine
    if _engine is None:
        with _init_lock:
            if _engine is None:
                settings = get_settings()
                _engine = create_engine(
                    settings.database_url,
                    pool_size=settings.db_pool_size,
                    max_overflow=settings.db_max_overflow,
                    pool_pre_ping=True,
                )
    return _engine


def session_factory() -> sessionmaker[Session]:
    global _factory
    if _factory is None:
        engine = get_engine()
        with _init_lock:
            if _factory is None:
                _factory = sessionmaker(bind=engine, expire_on_commit=False)
    return _factory


def get_session() -> Iterator[Session]:
    """FastAPI dependency: one session per request; uncommitted work is rolled back."""
    with session_factory()() as session:
        yield session


def set_local_timeouts(session: Session, lock_timeout_ms: int, statement_timeout_ms: int) -> None:
    """Bound lock waits and statements for the current transaction only (ADR-002)."""
    session.execute(text(f"SET LOCAL lock_timeout = {int(lock_timeout_ms)}"))
    session.execute(text(f"SET LOCAL statement_timeout = {int(statement_timeout_ms)}"))
