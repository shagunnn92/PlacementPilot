from fastapi.testclient import TestClient
from sqlalchemy.exc import SQLAlchemyError

from app.database import get_session
from app.main import app


class FakeSession:
    def execute(self, statement):
        return 1


class BrokenSession:
    def execute(self, statement):
        raise SQLAlchemyError("database is down")


def test_health_returns_ok_when_database_responds():
    app.dependency_overrides[get_session] = lambda: FakeSession()
    try:
        response = TestClient(app).get("/health")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "ok"}


def test_health_returns_503_when_database_fails():
    app.dependency_overrides[get_session] = lambda: BrokenSession()
    try:
        response = TestClient(app).get("/health")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 503
    assert response.json() == {"detail": "Database unavailable"}
