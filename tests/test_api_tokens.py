from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import get_db
from app.deps import reset_pat_rate_limits
from app.main import app
from app.models import ApiToken, Base
from app.ratelimit import reset_rate_limits

engine = create_engine(
    "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
)
TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)


def override_get_db():
    db = TestingSession()
    try:
        yield db
    finally:
        db.close()


@pytest.fixture()
def client():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    reset_rate_limits()
    reset_pat_rate_limits()
    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def register(client, email):
    response = client.post(
        "/auth/register", json={"email": email, "password": "password123"}
    )
    assert response.status_code == 201, response.text
    return response.json()["access_token"]


def headers(token):
    return {"Authorization": f"Bearer {token}"}


def create_pat(client, jwt, scopes=None, expires_at=None):
    payload = {"label": "Test laptop", "scopes": scopes or ["tracker:read"]}
    if expires_at:
        payload["expires_at"] = expires_at.isoformat()
    response = client.post("/auth/tokens", json=payload, headers=headers(jwt))
    assert response.status_code == 201, response.text
    return response.json()


def seed_job(client, jwt, title="Backend Developer"):
    company = client.post(
        "/companies", json={"name": "Example Co"}, headers=headers(jwt)
    ).json()
    job = client.post(
        "/jobs",
        json={"title": title, "company_id": company["id"]},
        headers=headers(jwt),
    ).json()
    application = client.post(
        "/applications", json={"job_id": job["id"]}, headers=headers(jwt)
    ).json()
    note = client.post(
        f"/applications/{application['id']}/notes",
        json={"body": "Private note"},
        headers=headers(jwt),
    ).json()
    return company, job, application, note


def test_pat_create_list_authenticate_revoke_no_secret_leakage(client):
    jwt = register(client, "a@example.com")
    created = create_pat(client, jwt)
    raw = created["token"]
    assert raw.startswith("jt_pat_")
    assert created["token_prefix"] == raw[:12]
    assert "token_hash" not in created

    listed = client.get("/auth/tokens", headers=headers(jwt))
    assert listed.status_code == 200
    assert raw not in listed.text
    assert "token_hash" not in listed.text
    assert listed.json()[0]["scopes"] == ["tracker:read"]

    me = client.get("/auth/me", headers=headers(raw))
    assert me.status_code == 200
    assert me.json()["auth_type"] == "pat"
    assert me.json()["scopes"] == ["tracker:read"]

    with TestingSession() as db:
        record = db.scalar(select(ApiToken))
        assert record.token_hash != raw
        assert len(record.token_hash) == 64
        assert record.last_used_at is not None

    # PAT cannot mint/list/revoke tokens.
    assert client.get("/auth/tokens", headers=headers(raw)).status_code == 403
    assert client.post(
        "/auth/tokens", json={"label": "x"}, headers=headers(raw)
    ).status_code == 403

    revoked = client.delete(
        f"/auth/tokens/{created['id']}", headers=headers(jwt)
    )
    assert revoked.status_code == 204
    assert client.get("/auth/me", headers=headers(raw)).status_code == 401


def test_pat_user_isolation_and_read_only_scope(client):
    jwt_a = register(client, "a@example.com")
    jwt_b = register(client, "b@example.com")
    company_b, job_b, application_b, note_b = seed_job(client, jwt_b)
    pat_a = create_pat(client, jwt_a)["token"]

    assert client.get("/jobs", headers=headers(pat_a)).json()["total"] == 0
    assert client.get("/companies", headers=headers(pat_a)).json()["total"] == 0
    assert client.get("/applications", headers=headers(pat_a)).json()["total"] == 0
    assert client.get(f"/jobs/{job_b['id']}", headers=headers(pat_a)).status_code == 404
    assert client.get(
        f"/companies/{company_b['id']}", headers=headers(pat_a)
    ).status_code == 404
    assert client.get(
        f"/applications/{application_b['id']}", headers=headers(pat_a)
    ).status_code == 404
    assert client.get(
        f"/applications/{application_b['id']}/notes", headers=headers(pat_a)
    ).status_code == 404

    # Read-only PAT cannot mutate anything.
    assert client.post(
        "/companies", json={"name": "Nope"}, headers=headers(pat_a)
    ).status_code == 403
    assert client.patch(
        f"/jobs/{job_b['id']}", json={"title": "Nope"}, headers=headers(pat_a)
    ).status_code == 403
    assert client.delete(
        f"/notes/{note_b['id']}", headers=headers(pat_a)
    ).status_code == 403


def test_expired_pat_rejected_and_write_scope(client):
    jwt = register(client, "a@example.com")
    expiring = create_pat(
        client,
        jwt,
        expires_at=datetime.now(timezone.utc) + timedelta(minutes=5),
    )
    with TestingSession() as db:
        record = db.get(ApiToken, expiring["id"])
        record.expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
        db.commit()
    assert client.get(
        "/auth/me", headers=headers(expiring["token"])
    ).status_code == 401

    write_pat = create_pat(
        client, jwt, scopes=["tracker:read", "tracker:write"]
    )["token"]
    response = client.post(
        "/companies", json={"name": "Write Co"}, headers=headers(write_pat)
    )
    assert response.status_code == 201
