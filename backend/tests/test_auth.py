import pytest
from fastapi.testclient import TestClient

from app.database import get_session
from app.main import app
from app.models import User
from app.rate_limit import limiter


class FakeQuery:
    def __init__(self, users):
        self.users = users
        self.filters = {}

    def filter_by(self, **filters):
        self.filters = filters
        return self

    def first(self):
        return next(
            (user for user in self.users if all(getattr(user, key) == value for key, value in self.filters.items())),
            None,
        )


class FakeSession:
    def __init__(self):
        self.users = []

    def query(self, model):
        assert model is User
        return FakeQuery(self.users)

    def add(self, user):
        user.id = len(self.users) + 1
        self.users.append(user)

    def commit(self):
        pass

    def refresh(self, user):
        pass

    def rollback(self):
        pass

    def get(self, model, user_id):
        assert model is User
        return next((user for user in self.users if user.id == user_id), None)


@pytest.fixture
def client(monkeypatch):
    database = FakeSession()
    monkeypatch.setenv("JWT_SECRET_KEY", "test-only-secret-key-that-is-long-enough-123456")
    limiter.reset()
    app.dependency_overrides[get_session] = lambda: database
    yield TestClient(app)
    app.dependency_overrides.clear()
    limiter.reset()


def test_registration_hashes_password_and_login_token_opens_protected_route(client):
    credentials = {"email": "Student@example.com", "password": "correctHorse!42"}

    registered = client.post("/auth/register", json=credentials)
    assert registered.status_code == 201
    assert registered.json() == {"id": 1, "email": "student@example.com"}

    stored_user = app.dependency_overrides[get_session]().users[0]
    assert stored_user.password_hash != credentials["password"]
    assert stored_user.password_hash.startswith("$argon2id$")

    login = client.post("/auth/login", json=credentials)
    assert login.status_code == 200
    token = login.json()["access_token"]
    assert login.json()["token_type"] == "bearer"

    current_user = client.get("/auth/me", headers={"Authorization": "Bearer " + token})
    assert current_user.status_code == 200
    assert current_user.json() == {"id": 1, "email": "student@example.com"}


def test_duplicate_registration_and_bad_password_are_rejected(client):
    credentials = {"email": "student@example.com", "password": "correctHorse!42"}
    assert client.post("/auth/register", json=credentials).status_code == 201
    assert client.post("/auth/register", json=credentials).status_code == 409
    assert client.post("/auth/login", json={**credentials, "password": "incorrectPassword"}).status_code == 401


def test_protected_route_rejects_missing_or_invalid_token(client):
    assert client.get("/auth/me").status_code == 401
    assert client.get("/auth/me", headers={"Authorization": "Bearer not-a-jwt"}).status_code == 401


def test_registration_is_limited_to_five_requests_per_minute_per_ip(client):
    for number in range(5):
        response = client.post(
            "/auth/register",
            json={"email": "student{}@example.com".format(number), "password": "correctHorse!42"},
        )
        assert response.status_code == 201

    blocked = client.post(
        "/auth/register",
        json={"email": "student6@example.com", "password": "correctHorse!42"},
    )
    assert blocked.status_code == 429

