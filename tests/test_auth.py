import os

os.environ.setdefault("DATABASE_URL", "sqlite:///./test_app.db")
os.environ.setdefault("JWT_SECRET", "test-secret")

from fastapi.testclient import TestClient

from app.main import app


def test_health() -> None:
    with TestClient(app) as client:
        assert client.get("/api/health").json() == {"status": "ok"}


def test_register_login_and_conversation_isolation() -> None:
    with TestClient(app) as client:
        username = "tester_auth"
        response = client.post("/api/auth/register", json={"username": username, "password": "password123"})
        assert response.status_code in (201, 409)
        login = client.post("/api/auth/login", json={"username": username, "password": "password123"})
        assert login.status_code == 200
        token = login.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}
        created = client.post("/api/conversations", json={}, headers=headers)
        assert created.status_code == 201
        assert client.get("/api/conversations", headers=headers).json()
        assert client.get("/api/conversations").status_code == 401
