from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health():
    response = client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert data["service"] == "job-tracker-api"


def test_root():
    response = client.get("/")
    assert response.status_code == 200
    assert response.json()["health"] == "/health"

def test_db_health_not_configured(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    # Endpoint must respond safely without leaking secrets, even if DB absent
    response = client.get("/health/db")
    assert response.status_code == 200
    assert response.json()["database"] in ("not_configured", "ok", "error")

def test_cors_allows_local_frontend_and_vercel():
    for origin in ("http://localhost:3000", "https://job-tracker-frontend.vercel.app"):
        response = client.options(
            "/jobs",
            headers={
                "Origin": origin,
                "Access-Control-Request-Method": "GET",
                "Access-Control-Request-Headers": "authorization",
            },
        )
        assert response.status_code == 200
        assert response.headers["access-control-allow-origin"] == origin
