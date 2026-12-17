"""Integration tests run the real app against a real PostgreSQL (UNIRESERVE_DATABASE_URL).

Every test starts from the seed data (scripts/seed.py) and a fixed clock:
Monday 2026-12-07 09:00 UTC, as in the Gherkin background.
"""

from collections.abc import Iterator
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient

from tests import support

NOW = datetime(2026, 12, 7, 9, 0, tzinfo=UTC)


@pytest.fixture(scope="session", autouse=True)
def _database() -> None:
    support.migrate_fresh_database()


@pytest.fixture(autouse=True)
def _clean_data() -> None:
    support.reset_data()


@pytest.fixture
def clock():
    from services.platform.clock import FixedClock

    return FixedClock(NOW)


@pytest.fixture
def app(clock):
    from app.main import app as fastapi_app
    from services.platform.clock import get_clock

    fastapi_app.dependency_overrides[get_clock] = lambda: clock
    yield fastapi_app
    fastapi_app.dependency_overrides.clear()


@pytest.fixture
def client(app) -> Iterator[TestClient]:
    with TestClient(app) as c:
        yield c


@pytest.fixture
def session():
    from services.platform.db import session_factory

    with session_factory()() as s:
        yield s
