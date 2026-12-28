import base64
import hashlib
import json
import secrets
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import parse_qs, urlparse

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

import app.database as database
from app.database import get_db
from app.main import app
from app.models import AuditLog, Base
from app.ratelimit import reset_rate_limits
from app.security import create_oauth_access_token

# File DB (not StaticPool) so concurrent requests get separate connections,
# mirroring production PostgreSQL session isolation.
engine = create_engine(
    "sqlite:////tmp/job-tracker-phase4-test.db",
    connect_args={"check_same_thread": False, "timeout": 30},
)
TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)
REDIRECT = "http://localhost:8765/callback"
RESOURCE = "https://job-tracker-api-n9h5.onrender.com/mcp"


def override_get_db():
    db = TestingSession()
    try:
        yield db
    finally:
        db.close()


@pytest.fixture()
def client():
    reset_rate_limits()
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    app.dependency_overrides[get_db] = override_get_db
    previous = database.SessionLocal
    database.SessionLocal = TestingSession
    with TestClient(app, raise_server_exceptions=False) as test_client:
        yield test_client
    database.SessionLocal = previous
    app.dependency_overrides.clear()


def register(client, email):
    r = client.post("/auth/register", json={"email": email, "password": "password123"})
    assert r.status_code == 201, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}, r.json()["access_token"]


def pkce():
    verifier = secrets.token_urlsafe(48)
    challenge = base64.urlsafe_b64encode(
        hashlib.sha256(verifier.encode()).digest()
    ).rstrip(b"=").decode()
    return verifier, challenge


def register_client(client, scopes="tracker:read tracker:write"):
    r = client.post("/oauth/register", json={
        "client_name": "Test AI Host",
        "redirect_uris": [REDIRECT],
        "grant_types": ["authorization_code", "refresh_token"],
        "response_types": ["code"],
        "scope": scopes,
        "token_endpoint_auth_method": "none",
    })
    assert r.status_code == 201, r.text
    return r.json()["client_id"]


def authorize_code(client, headers, client_id, scopes="tracker:read tracker:write"):
    verifier, challenge = pkce()
    r = client.get("/oauth/authorize", params={
        "response_type": "code", "client_id": client_id,
        "redirect_uri": REDIRECT, "scope": scopes, "state": "state-1",
        "code_challenge": challenge, "code_challenge_method": "S256",
        "resource": RESOURCE,
    }, follow_redirects=False)
    assert r.status_code == 302, r.text
    consent = urlparse(r.headers["location"])
    assert consent.path == "/oauth/consent"
    request_id = parse_qs(consent.query)["request_id"][0]
    detail = client.get(f"/oauth/authorize-requests/{request_id}", headers=headers)
    assert detail.status_code == 200, detail.text
    assert detail.json()["client_name"] == "Test AI Host"
    assert detail.json()["redirect_uri"] == REDIRECT
    approved = client.post(
        f"/oauth/authorize-requests/{request_id}/approve", headers=headers
    )
    assert approved.status_code == 200, approved.text
    redirect = urlparse(approved.json()["redirect_url"])
    params = parse_qs(redirect.query)
    assert params["state"] == ["state-1"]
    return params["code"][0], verifier


def exchange(client, client_id, code, verifier):
    return client.post("/oauth/token", data={
        "grant_type": "authorization_code", "client_id": client_id,
        "code": code, "redirect_uri": REDIRECT,
        "code_verifier": verifier, "resource": RESOURCE,
    })


def oauth_tokens(client, headers, scopes="tracker:read tracker:write"):
    client_id = register_client(client, scopes)
    code, verifier = authorize_code(client, headers, client_id, scopes)
    r = exchange(client, client_id, code, verifier)
    assert r.status_code == 200, r.text
    return client_id, r.json()


def mcp_call(client, token, name, arguments=None):
    return client.post("/mcp", json={
        "jsonrpc": "2.0", "id": 1, "method": "tools/call",
        "params": {"name": name, "arguments": arguments or {}},
    }, headers={
        "Authorization": f"Bearer {token}",
        "Accept": "application/json, text/event-stream",
        "MCP-Protocol-Version": "2025-06-18",
    })


def tool_result(response):
    assert response.status_code == 200, response.text
    payload = response.json()
    result = payload["result"]
    assert not result.get("isError"), result
    if result.get("structuredContent"):
        return result["structuredContent"]
    return json.loads(result["content"][0]["text"])


def test_metadata_and_unauthenticated_challenge(client):
    prm = client.get("/.well-known/oauth-protected-resource/mcp")
    assert prm.status_code == 200
    assert prm.json()["resource"] == RESOURCE
    assert prm.json()["scopes_supported"] == ["tracker:read", "tracker:write"]
    asm = client.get("/.well-known/oauth-authorization-server")
    assert asm.json()["code_challenge_methods_supported"] == ["S256"]
    r = client.post("/mcp", json={
        "jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {},
    }, headers={"Accept": "application/json, text/event-stream"})
    assert r.status_code == 401
    assert "oauth-protected-resource/mcp" in r.headers["www-authenticate"]


def test_pkce_required_and_wrong_verifier_rejected(client):
    headers, _ = register(client, "pkce@example.com")
    client_id = register_client(client)
    # Missing PKCE -> error redirect, no consent request.
    r = client.get("/oauth/authorize", params={
        "response_type": "code", "client_id": client_id,
        "redirect_uri": REDIRECT, "scope": "tracker:read",
    }, follow_redirects=False)
    assert r.status_code == 302
    assert "error=invalid_request" in r.headers["location"]
    # Wrong verifier -> invalid_grant; correct verifier then succeeds once.
    code, verifier = authorize_code(client, headers, client_id, "tracker:read")
    assert exchange(client, client_id, code, "x" * 50).status_code == 400
    assert exchange(client, client_id, code, "").status_code == 400
    ok = exchange(client, client_id, code, verifier)
    assert ok.status_code == 200, ok.text
    # Code reuse rejected.
    assert exchange(client, client_id, code, verifier).status_code == 400


def test_remote_tools_write_and_audit(client):
    headers, _ = register(client, "remote@example.com")
    _, tokens = oauth_tokens(client, headers)
    access = tokens["access_token"]
    identity = tool_result(mcp_call(client, access, "get_tracker_identity"))
    assert identity["email"] == "remote@example.com"
    assert identity["auth_type"] == "mcp_oauth"
    created = tool_result(mcp_call(client, access, "quick_add_application", {
        "role_title": "Backend Engineer", "company_name": "Example Co",
        "stage": "applied", "idempotency_key": "remote-1",
    }))
    assert created["status"] == "created"
    summary = tool_result(mcp_call(client, access, "get_pipeline_summary"))
    assert summary["total_jobs"] == 1 and summary["total_applications"] == 1
    details = tool_result(mcp_call(
        client, access, "get_application_details",
        {"application_id": created["application_id"]},
    ))
    assert details["stage"] == "applied"
    db = TestingSession()
    audits = db.scalars(select(AuditLog)).all()
    db.close()
    assert audits and all(a.actor_type == "mcp_oauth" for a in audits)
    assert all(a.oauth_client_id for a in audits)
    assert all(a.oauth_token_id for a in audits)


def test_read_scope_write_403_with_rejected_audit(client):
    headers, _ = register(client, "readonly@example.com")
    _, tokens = oauth_tokens(client, headers, "tracker:read")
    r = mcp_call(client, tokens["access_token"], "quick_add_application", {
        "role_title": "X", "company_name": "Y",
    })
    assert r.status_code == 403, r.text
    db = TestingSession()
    rejected = db.scalars(
        select(AuditLog).where(AuditLog.outcome == "rejected")
    ).all()
    db.close()
    assert len(rejected) == 1
    assert rejected[0].actor_type == "mcp_oauth"
    assert rejected[0].action == "quick_add_application"


def test_pat_and_web_jwt_rejected_at_mcp_and_audience_mismatch(client):
    headers, web_jwt = register(client, "passthrough@example.com")
    pat = client.post("/auth/tokens", json={
        "label": "local", "scopes": ["tracker:read", "tracker:write"],
    }, headers=headers).json()["token"]
    for bad in (pat, web_jwt):
        r = mcp_call(client, bad, "get_pipeline_summary")
        assert r.status_code == 401, r.text
    # Correctly signed but issued for a different resource audience.
    foreign, _ = create_oauth_access_token(
        user_id=1, client_id="jt_client_x", scopes=["tracker:read"],
        resource="https://other.example/mcp",
        issuer="https://job-tracker-api-n9h5.onrender.com",
        jti="foreign-jti", expires_minutes=30,
    )
    assert mcp_call(client, foreign, "get_pipeline_summary").status_code == 401
    # OAuth token must not work as a web session on REST either.
    _, tokens = oauth_tokens(client, headers)
    r = client.get("/stats", headers={
        "Authorization": f"Bearer {tokens['access_token']}"
    })
    assert r.status_code == 401


def test_per_request_isolation_concurrent_users(client):
    headers_a, _ = register(client, "a4@example.com")
    headers_b, _ = register(client, "b4@example.com")
    _, tokens_a = oauth_tokens(client, headers_a)
    _, tokens_b = oauth_tokens(client, headers_b)
    tool_result(mcp_call(client, tokens_a["access_token"], "quick_add_application", {
        "role_title": "A Role", "company_name": "A Co",
        "idempotency_key": "a-1",
    }))

    def identity(token):
        return tool_result(mcp_call(client, token, "get_tracker_identity"))["email"]

    def total(token):
        return tool_result(mcp_call(client, token, "get_pipeline_summary"))["total_jobs"]

    with ThreadPoolExecutor(max_workers=4) as pool:
        emails = list(pool.map(
            identity,
            [tokens_a["access_token"], tokens_b["access_token"]] * 4,
        ))
        totals = list(pool.map(
            total, [tokens_a["access_token"], tokens_b["access_token"]] * 4
        ))
    assert emails == ["a4@example.com", "b4@example.com"] * 4
    assert totals == [1, 0] * 4


def test_refresh_rotation_reuse_and_client_revocation(client):
    headers, _ = register(client, "revoke@example.com")
    client_id, tokens = oauth_tokens(client, headers)
    refreshed = client.post("/oauth/token", data={
        "grant_type": "refresh_token", "client_id": client_id,
        "refresh_token": tokens["refresh_token"], "resource": RESOURCE,
    })
    assert refreshed.status_code == 200, refreshed.text
    new_tokens = refreshed.json()
    assert new_tokens["refresh_token"] != tokens["refresh_token"]
    # Reusing the rotated-out refresh token revokes the family.
    reuse = client.post("/oauth/token", data={
        "grant_type": "refresh_token", "client_id": client_id,
        "refresh_token": tokens["refresh_token"], "resource": RESOURCE,
    })
    assert reuse.status_code == 400
    family_dead = client.post("/oauth/token", data={
        "grant_type": "refresh_token", "client_id": client_id,
        "refresh_token": new_tokens["refresh_token"], "resource": RESOURCE,
    })
    assert family_dead.status_code == 400

    # Fresh grant, then revoke the connected client: access dies at once.
    code, verifier = authorize_code(client, headers, client_id)
    fresh = exchange(client, client_id, code, verifier).json()
    assert mcp_call(client, fresh["access_token"], "get_pipeline_summary").status_code == 200
    clients = client.get("/oauth/clients", headers=headers)
    assert clients.status_code == 200 and len(clients.json()) == 1
    assert client.delete(f"/oauth/clients/{client_id}", headers=headers).status_code == 204
    assert mcp_call(client, fresh["access_token"], "get_pipeline_summary").status_code == 401
    dead_refresh = client.post("/oauth/token", data={
        "grant_type": "refresh_token", "client_id": client_id,
        "refresh_token": fresh["refresh_token"], "resource": RESOURCE,
    })
    assert dead_refresh.status_code == 400


def test_origin_guard_and_no_delete_tools(client):
    headers, _ = register(client, "origin@example.com")
    _, tokens = oauth_tokens(client, headers)
    r = client.post("/mcp", json={
        "jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {},
    }, headers={
        "Authorization": f"Bearer {tokens['access_token']}",
        "Accept": "application/json, text/event-stream",
        "Origin": "https://evil.example",
    })
    assert r.status_code == 403
    listed = client.post("/mcp", json={
        "jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {},
    }, headers={
        "Authorization": f"Bearer {tokens['access_token']}",
        "Accept": "application/json, text/event-stream",
        "MCP-Protocol-Version": "2025-06-18",
    })
    assert listed.status_code == 200, listed.text
    names = {tool["name"] for tool in listed.json()["result"]["tools"]}
    # Phase 5 added get_pipeline_analytics + archive_application (12 total).
    assert len(names) == 12
    assert not any("delete" in name for name in names)
