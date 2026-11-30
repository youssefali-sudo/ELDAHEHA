import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db import Base, get_db
from app.main import app


@pytest.fixture()
def client(monkeypatch):
    monkeypatch.setenv("JWT_SECRET_KEY", "test-only-secret-key-that-is-long-enough-32-bytes")
    from app.core.config import get_settings
    get_settings.cache_clear()

    test_engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    TestingSession = sessionmaker(bind=test_engine, autoflush=False, autocommit=False)
    Base.metadata.create_all(bind=test_engine)

    def override_get_db():
        db = TestingSession()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=test_engine)
    test_engine.dispose()
    get_settings.cache_clear()


def test_register_login_and_me(client):
    response = client.post("/api/v1/auth/register", json={
        "email": "Student@Example.com",
        "password": "correct-horse-battery",
    })
    assert response.status_code == 201
    assert response.json()["email"] == "student@example.com"
    assert response.json()["role"] == "student"
    assert "password_hash" not in response.json()

    login = client.post("/api/v1/auth/login", json={
        "email": "STUDENT@example.com",
        "password": "correct-horse-battery",
    })
    assert login.status_code == 200
    token = login.json()["access_token"]
    profile = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert profile.status_code == 200
    assert profile.json()["role"] == "student"


def test_registration_cannot_assign_privileged_role(client):
    response = client.post("/api/v1/auth/register", json={
        "email": "attacker@example.com",
        "password": "correct-horse-battery",
        "role": "admin",
    })
    assert response.status_code == 422


def test_duplicate_email_is_rejected(client):
    payload = {"email": "same@example.com", "password": "correct-horse-battery"}
    assert client.post("/api/v1/auth/register", json=payload).status_code == 201
    assert client.post("/api/v1/auth/register", json=payload).status_code == 409


def test_login_error_is_generic(client):
    response = client.post("/api/v1/auth/login", json={
        "email": "missing@example.com",
        "password": "incorrect-password",
    })
    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid email or password"


def test_profile_requires_valid_bearer_token(client):
    assert client.get("/api/v1/auth/me").status_code == 401
    assert client.get("/api/v1/auth/me", headers={"Authorization": "Bearer invalid"}).status_code == 401
