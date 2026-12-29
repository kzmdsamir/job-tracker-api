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

def test_cors_allows_exact_configured_origins_only():
    for origin in ("http://localhost:3000", "https://job-tracker-api-two.vercel.app"):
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

def test_access_token_lifetime_is_seven_days():
    import jwt
    from app.security import ACCESS_TOKEN_EXPIRE_MINUTES, JWT_SECRET, create_access_token
    assert ACCESS_TOKEN_EXPIRE_MINUTES == 10080
    payload = jwt.decode(create_access_token(1, "a@example.com"), JWT_SECRET, algorithms=["HS256"])
    assert payload["exp"] - payload["iat"] == 7 * 24 * 3600


def test_cors_rejects_unlisted_vercel_origin():
    response = client.options(
        "/jobs",
        headers={
            "Origin": "https://some-random-preview.vercel.app",
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": "authorization",
        },
    )
    assert response.status_code == 400

PREVIEW_ORIGIN = "https://job-tracker-api-git-ui-ux-kazisamirs-projects.vercel.app"


def test_cors_allows_own_vercel_preview_origin():
    response = client.options(
        "/auth/login",
        headers={
            "Origin": PREVIEW_ORIGIN,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type",
        },
    )
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == PREVIEW_ORIGIN


def test_origin_guard_allows_own_preview_but_rejects_unrelated():
    # Guard passes for preview origin (any non-403: validation/DB answers).
    allowed = client.post("/auth/login", json={}, headers={"Origin": PREVIEW_ORIGIN})
    assert allowed.status_code != 403
    rejected = client.post(
        "/auth/login",
        json={},
        headers={"Origin": "https://job-tracker-api-evil.vercel.app"},
    )
    assert rejected.status_code == 403
