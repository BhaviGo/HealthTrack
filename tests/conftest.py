"""Shared fixtures: temporary database, controllable clock, TestClient."""

from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from app.main import create_app

NOW = datetime(2026, 12, 5, 13, 0, 0, tzinfo=UTC)


class FakeClock:
    """Callable clock; tests set .now directly or call .tick() for distinct timestamps."""

    def __init__(self, now: datetime) -> None:
        self.now = now

    def __call__(self) -> datetime:
        return self.now

    def tick(self, seconds: int = 1) -> None:
        self.now += timedelta(seconds=seconds)


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock(NOW)


@pytest.fixture
def db_path(tmp_path):
    return tmp_path / "test.db"


@pytest.fixture
def app(db_path, clock):
    return create_app(db_path=db_path, clock=clock)


@pytest.fixture
def client(app):
    with TestClient(app) as test_client:  # context manager runs the lifespan (DB init)
        yield test_client


@pytest.fixture
def insert_raw(app, client):
    """Insert a row directly with an exact timestamp string (bypasses the clock)."""
    from app.database import get_connection
    from app.repositories import symptom_repository as repo

    def _insert(patient_id: str, severity: int, created_at: str, description: str = "test"):
        with get_connection(app.state.db_path) as conn:
            return repo.insert_symptom(conn, patient_id, description, severity, created_at)

    return _insert
