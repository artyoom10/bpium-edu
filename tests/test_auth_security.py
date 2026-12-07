from fastapi.testclient import TestClient

from bpium_edu.api.app import create_app
from bpium_edu.core.config import Settings


def test_no_database_no_fabricated_login():
    with TestClient(create_app(Settings(_env_file=None, database_url=None, api_token=""))) as c:
        response = c.post(
            "/api/v1/auth/login", json={"username": "student", "password": "valid-length-secret"}
        )
        assert response.status_code == 503
        assert "access_token" not in response.json()


def test_validation_never_echoes_password_and_body_is_bounded():
    with TestClient(create_app(Settings(_env_file=None, database_url=None, api_token=""))) as c:
        response = c.post("/api/v1/auth/login", json={"username": "student", "password": "short"})
        assert response.status_code == 422
        assert '"short"' not in response.text
        assert all("input" not in error for error in response.json()["detail"])
        response = c.post("/api/v1/auth/login", content=b"x" * 17000)
        assert response.status_code == 413


def test_auth_rate_limit():
    with TestClient(create_app(Settings(_env_file=None, database_url=None, api_token=""))) as c:
        for _ in range(20):
            c.post(
                "/api/v1/auth/login",
                json={"username": "student", "password": "valid-length-secret"},
            )
        response = c.post(
            "/api/v1/auth/login", json={"username": "student", "password": "valid-length-secret"}
        )
        assert response.status_code == 429
        assert response.headers["Retry-After"] == "60"
