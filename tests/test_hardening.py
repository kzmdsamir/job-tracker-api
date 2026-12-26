"""P0/P1 hardening sprint regression tests (issue #11)."""

import ast
import asyncio
import json
import re
import sys
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx
import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

import app.database as database
from app.config import validate_jwt_secret
from app.database import get_db
from app.deps import reset_pat_rate_limits
from app.main import app
from app.mcp_remote import READ_TOOLS, WRITE_TOOLS, reset_mcp_rate_limits
from app.models import (
    ApplicationEvent, AuditLog, Base, OAuthAuthorizationCode, OAuthClient,
    OAuthRefreshToken, User,
)
from app.oauth import _claim_authorization_code, _claim_refresh_token
from app.ratelimit import reset_rate_limits
from app.security import (
    JWT_SECRET, create_access_token, create_oauth_access_token,
    decode_access_token, decode_oauth_access_token, hash_password,
)
from app.services.tracker_service import error_envelope

ROOT = Path(__file__).resolve().parents[1]
engine = create_engine(
    "sqlite:////tmp/job-tracker-hardening-test.db",
    connect_args={"check_same_thread": False, "timeout": 30},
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
    reset_rate_limits()
    reset_pat_rate_limits()
    reset_mcp_rate_limits()
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    app.dependency_overrides[get_db] = override_get_db
    previous = database.SessionLocal
    database.SessionLocal = TestingSession
    with TestClient(app, raise_server_exceptions=False) as test_client:
        yield test_client
    database.SessionLocal = previous
    app.dependency_overrides.clear()
    reset_mcp_rate_limits()


def register(client, email="hardening@example.com"):
    r = client.post("/auth/register",
                    json={"email": email, "password": "password123"})
    assert r.status_code == 201, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def make_pat(client, headers, scopes=("tracker:read", "tracker:write")):
    r = client.post("/auth/tokens", headers=headers,
                    json={"label": "hardening", "scopes": list(scopes)})
    assert r.status_code == 201, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}


# --------------------------------------------------------------- item 1
@pytest.mark.parametrize("secret", ["", "dev-only-change-me", "short"])
def test_jwt_secret_fails_closed_outside_dev(secret):
    with pytest.raises(RuntimeError, match="Refusing to start"):
        validate_jwt_secret(secret, environment="production")
    with pytest.raises(RuntimeError, match="Refusing to start"):
        validate_jwt_secret(secret, environment="")
    # Explicit development/test may omit it (ephemeral secret is used).
    assert validate_jwt_secret(secret, environment="development") == ""
    assert validate_jwt_secret(secret, environment="test") == ""


def test_jwt_secret_strong_accepted_and_token_purposes_separated():
    strong = "x" * 40
    assert validate_jwt_secret(strong, environment="production") == strong

    web = create_access_token(7, "a@example.com")
    web_payload = jwt.decode(web, JWT_SECRET, algorithms=["HS256"])
    assert web_payload["typ"] == "web_jwt"
    assert decode_access_token(web)["sub"] == "7"

    oauth, _ = create_oauth_access_token(
        user_id=7, client_id="client-1", scopes=["tracker:read"],
        resource="https://example.test/mcp", issuer="https://example.test",
        jti="jti-1", expires_minutes=30,
    )
    oauth_payload = jwt.decode(
        oauth, JWT_SECRET, algorithms=["HS256"],
        audience="https://example.test/mcp", issuer="https://example.test",
    )
    assert oauth_payload["typ"] == "mcp_oauth_access"
    assert decode_access_token(oauth) is None
    assert decode_oauth_access_token(
        web, issuer="https://example.test",
        resource="https://example.test/mcp",
    ) is None


# --------------------------------------------------------------- item 3
def test_schema_sql_matches_all_models():
    sql = (ROOT / "schema.sql").read_text()
    blocks = re.findall(
        r"CREATE TABLE IF NOT EXISTS (\w+) \((.*?)\n\);", sql, re.S
    )
    schema = {}
    for table, body in blocks:
        columns = set()
        for line in body.splitlines():
            stripped = line.strip().rstrip(",")
            match = re.match(
                r"^([a-z_][a-z0-9_]*)\s+"
                r"(BIGINT|VARCHAR|TEXT|INTEGER|DATE|TIMESTAMPTZ|JSONB)\b",
                stripped,
            )
            if match:
                columns.add(match.group(1))
        schema[table] = columns
    assert len(schema) == 15
    assert set(schema) == set(Base.metadata.tables)
    for table_name, table in Base.metadata.tables.items():
        assert schema[table_name] == set(table.columns.keys()), table_name


# --------------------------------------------------------------- item 2
def test_write_pat_cannot_hard_delete_but_can_archive(client):
    headers = register(client)
    created = client.post("/jobs/quick-add", headers=headers, json={
        "role_title": "Backend Engineer", "company_name": "Example Co",
        "stage": "applied", "initial_note": "hello",
    })
    assert created.status_code == 201, created.text
    ids = created.json()
    pat = make_pat(client, headers)

    targets = [
        f"/companies/{ids['company_id']}",
        f"/jobs/{ids['job_id']}",
        f"/applications/{ids['application_id']}",
        f"/notes/{ids['note_id']}",
    ]
    for path in targets:
        r = client.delete(path, headers=pat)
        assert r.status_code == 403, (path, r.text)
        assert "cannot hard-delete" in r.json()["detail"]

    # Nothing was destroyed; every rejection was audited.
    assert client.get(f"/jobs/{ids['job_id']}", headers=headers).status_code == 200
    db = TestingSession()
    rejected = db.scalars(select(AuditLog).where(
        AuditLog.outcome == "rejected",
        AuditLog.actor_type == "mcp_pat",
    )).all()
    assert len(rejected) == 4
    assert {row.action for row in rejected} == {
        "delete_company", "delete_job", "delete_application", "delete_note",
    }
    db.close()

    archived = client.post(
        f"/applications/{ids['application_id']}/archive",
        headers=pat, json={"reason": "stale"},
    )
    assert archived.status_code == 200, archived.text
    assert archived.json()["archived_at"] is not None

    # JWT hard delete still works.
    assert client.delete(
        f"/notes/{ids['note_id']}", headers=headers
    ).status_code == 204


# --------------------------------------------------------------- item 4
def test_web_crud_events_and_analytics_honesty(client):
    headers = register(client)
    company = client.post("/companies", headers=headers,
                          json={"name": "Example Co", "location": "Dhaka"})
    assert company.status_code == 201, company.text
    job = client.post("/jobs", headers=headers, json={
        "title": "Backend Engineer", "company_id": company.json()["id"],
    })
    assert job.status_code == 201, job.text
    applied = (datetime.now(timezone.utc).date() - timedelta(days=20))
    application = client.post("/applications", headers=headers, json={
        "job_id": job.json()["id"], "status": "applied",
        "applied_at": applied.isoformat(),
    })
    assert application.status_code == 201, application.text
    app_id = application.json()["id"]

    note = client.post(f"/applications/{app_id}/notes", headers=headers,
                       json={"body": "user note today"})
    assert note.status_code == 201, note.text
    patched = client.patch(f"/notes/{note.json()['id']}", headers=headers,
                           json={"body": "edited user note"})
    assert patched.status_code == 200, patched.text

    events = client.get(f"/applications/{app_id}/events", headers=headers)
    assert events.status_code == 200
    assert {e["event_type"] for e in events.json()["items"]} >= {
        "created", "note_added", "note_updated",
    }

    # A user note today must not reset the employer-response stale clock,
    # and stage edits must not masquerade as a first employer response.
    analytics = client.get("/analytics/overview?window_days=all",
                           headers=headers).json()
    assert analytics["stale_total"] == 1
    stale = analytics["stale_applications"][0]
    # Applied date is UTC-based; analytics uses user timezone (Asia/Dhaka),
    # so the day count can be 21 shortly after Dhaka midnight.
    assert stale["days_since_employer_activity"] in (20, 21)
    assert stale["days_since_last_user_activity"] == 0
    assert analytics["median_days_to_first_response"] is None
    assert analytics["median_first_response_sample_size"] == 0
    assert analytics["median_days_to_stage_change"] is None

    # Explicit employer signal is the first-response evidence.
    recorded = client.post(f"/applications/{app_id}/events", headers=headers,
                           json={"event_type": "recruiter_replied",
                                 "summary": "Recruiter replied"})
    assert recorded.status_code == 201, recorded.text
    analytics = client.get("/analytics/overview?window_days=all",
                           headers=headers).json()
    assert analytics["stale_total"] == 0
    assert analytics["median_days_to_first_response"] in (20, 21)  # UTC applied date vs Asia/Dhaka analytics date
    assert analytics["median_first_response_sample_size"] == 1
    assert analytics["median_days_to_stage_change"] is None


# --------------------------------------------------------------- item 5
def _seed_oauth_rows():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    db = TestingSession()
    user = User(email="race@example.com",
                password_hash=hash_password("password123"))
    client_row = OAuthClient(
        client_id="race-client", client_name="Race",
        redirect_uris=["http://localhost/callback"],
        grant_types=["authorization_code", "refresh_token"],
        response_types=["code"], scopes='["tracker:read"]',
    )
    db.add_all([user, client_row])
    db.flush()
    now = datetime.now(timezone.utc)
    code = OAuthAuthorizationCode(
        code_hash="a" * 64, client_id="race-client", user_id=user.id,
        redirect_uri="http://localhost/callback", scopes='["tracker:read"]',
        code_challenge="challenge", resource="https://example.test/mcp",
        expires_at=now + timedelta(minutes=10),
    )
    refresh = OAuthRefreshToken(
        token_hash="b" * 64, family_id="family-1", client_id="race-client",
        user_id=user.id, scopes='["tracker:read"]',
        resource="https://example.test/mcp",
        expires_at=now + timedelta(days=1),
    )
    db.add_all([code, refresh])
    db.commit()
    ids = (code.id, refresh.id)
    db.close()
    return ids


def _race_claim(claim):
    barrier = threading.Barrier(2)
    results = []

    def worker():
        db = TestingSession()
        try:
            barrier.wait(timeout=10)
            won = claim(db)
            if won:
                db.commit()
            else:
                db.rollback()
            results.append(won)
        finally:
            db.close()

    threads = [threading.Thread(target=worker) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=20)
    return sorted(results)


def test_oauth_code_and_refresh_claims_are_atomic():
    code_id, refresh_id = _seed_oauth_rows()
    now = datetime.now(timezone.utc)
    assert _race_claim(
        lambda db: _claim_authorization_code(db, code_id, now)
    ) == [False, True]
    assert _race_claim(
        lambda db: _claim_refresh_token(db, refresh_id, now, 999)
    ) == [False, True]


# --------------------------------------------------------------- item 6
def test_mcp_body_cap_and_rate_limit(client, monkeypatch):
    monkeypatch.setenv("MCP_MAX_BODY_BYTES", "1024")
    too_big = client.post(
        "/mcp", content=b"x" * 2048,
        headers={"Content-Type": "application/json"},
    )
    assert too_big.status_code == 413
    assert too_big.json()["error"]["code"] == "payload_too_large"

    monkeypatch.setenv("MCP_MAX_BODY_BYTES", "262144")
    monkeypatch.setenv("MCP_RATE_LIMIT", "2")
    monkeypatch.setenv("MCP_RATE_WINDOW_SECONDS", "60")
    reset_mcp_rate_limits()
    payload = {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
    statuses = [
        client.post("/mcp", json=payload).status_code for _ in range(3)
    ]
    assert statuses[:2] != [429, 429]
    limited = client.post("/mcp", json=payload)
    assert limited.status_code == 429
    assert limited.headers.get("retry-after")
    assert limited.json()["error"]["code"] == "rate_limited"


# --------------------------------------------------------------- item 7
def test_stdio_remote_tool_and_contract_parity():
    tree = ast.parse((ROOT / "mcp_server" / "server.py").read_text())
    local_tools = {
        node.name for node in tree.body
        if isinstance(node, ast.AsyncFunctionDef)
        and any(isinstance(d, ast.Call) and getattr(d.func, "attr", "") == "tool"
                for d in node.decorator_list)
    }
    assert local_tools == READ_TOOLS | WRITE_TOOLS
    assert len(local_tools) == 12

    sys.path.insert(0, str(ROOT / "mcp_server"))
    from client import JobTrackerClient, TrackerError, error_envelope as local_error

    assert local_error(403, "nope") == error_envelope(403, "nope")

    summary = {
        "total_jobs": 1, "total_companies": 1, "total_applications": 1,
        "by_status": {"applied": 1}, "by_stage": {"applied": 1},
        "upcoming_deadlines_7d": 0, "overdue_deadlines": 0,
        "employer_deadlines_due_soon": 0, "employer_deadlines_overdue": 0,
        "follow_ups_due_soon": 0, "follow_ups_overdue": 0,
        "timezone": "Asia/Dhaka", "active_applications": 1,
        "closed_applications": 0, "archived_count": 0,
        "total_applications_including_archived": 1,
    }
    deadlines = {
        "today": "2026-12-26", "timezone": "Asia/Dhaka", "days_ahead": 7,
        "employer_deadlines": [], "follow_ups": [],
        "employer_deadlines_total": 0, "follow_ups_total": 0,
        "overdue_total": 0, "upcoming_total": 0, "limit": 20,
        "has_more": False, "follow_up_due_at_persisted": True,
        "note": "separate",
    }

    def handler(request):
        if request.url.path == "/stats":
            return httpx.Response(200, json=summary)
        if request.url.path == "/deadlines":
            return httpx.Response(200, json=deadlines)
        return httpx.Response(403, json={"detail": "Missing required scope"})

    local = JobTrackerClient(
        "https://api.example.test", "jt_pat_test",
        transport=httpx.MockTransport(handler),
    )
    local_summary = asyncio.run(local.get_pipeline_summary())
    assert set(summary).issubset(local_summary)
    assert asyncio.run(local.get_upcoming_deadlines()) == deadlines
    with pytest.raises(TrackerError) as exc:
        asyncio.run(local.get_tracker_identity())
    assert exc.value.envelope == error_envelope(403, "Missing required scope")
    assert json.loads(json.dumps(exc.value.envelope))["error"]["status"] == 403
