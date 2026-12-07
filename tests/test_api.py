import pytest
from fastapi.testclient import TestClient

from bpium_edu.api.app import create_app
from bpium_edu.core.config import Settings


@pytest.fixture
def client():
    with TestClient(create_app(Settings(_env_file=None, environment="test", api_token=""))) as c:
        yield c


def test_health_does_not_claim_readiness(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["service"] == "bpium-edu-api"
    assert response.headers["X-Request-ID"]
    assert client.get("/ready").status_code == 503
    status = client.get("/api/v1/status").json()
    assert status["storage"] == "not_configured"
    assert status["ml"] == "not_configured"
    assert status["learning_available"] is False


def test_openapi_and_docs(client):
    assert client.get("/docs").status_code == 200
    assert "/health" in client.get("/openapi.json").json()["paths"]


def test_token_enforced_and_health_public():
    with TestClient(create_app(Settings(_env_file=None, api_token="test-only-key"))) as c:
        assert c.get("/health").status_code == 200
        assert c.get("/api/v1/status").status_code == 401
        assert c.get("/ready").status_code == 401
        assert c.get("/api/v1/status", headers={"X-API-Key": "wrong"}).status_code == 401
        assert c.get("/api/v1/status", headers={"X-API-Key": "test-only-key"}).status_code == 200


def test_cors_denies_unknown_origin(client):
    headers = {"Origin": "https://untrusted.invalid", "Access-Control-Request-Method": "GET"}
    response = client.options("/api/v1/status", headers=headers)
    assert response.status_code == 400
    assert "access-control-allow-origin" not in response.headers
    headers["Origin"] = "http://localhost:8501"
    assert client.options("/api/v1/status", headers=headers).status_code == 200


def test_docs_can_be_disabled():
    with TestClient(create_app(Settings(_env_file=None, docs_enabled=False))) as c:
        assert c.get("/docs").status_code == 404
        assert c.get("/openapi.json").status_code == 404
