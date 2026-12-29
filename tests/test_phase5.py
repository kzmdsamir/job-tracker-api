import base64
import hashlib
import json
import secrets
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, urlparse
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

import app.database as database
from app.database import get_db
from app.main import app
from app.deps import reset_pat_rate_limits
from app.models import ApplicationEvent, AuditLog, Base
from app.ratelimit import reset_rate_limits

engine = create_engine(
    "sqlite:////tmp/job-tracker-phase5-test.db",
    connect_args={"check_same_thread": False, "timeout": 30},
)
TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)
REDIRECT = "http://localhost:8765/callback"
RESOURCE = "https://job-tracker-api-n9h5.onrender.com/mcp"
TODAY = datetime.now(ZoneInfo("Asia/Dhaka")).date()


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
    r = client.post("/auth/register",
                    json={"email": email, "password": "password123"})
    assert r.status_code == 201, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def quick_add(client, headers, title, *, stage="applied", applied_days_ago=None,
              work_mode=None, tags=None, follow_up_days=None, deadline_days=None):
    payload = {"role_title": title, "company_name": f"{title} Co",
               "stage": stage}
    if applied_days_ago is not None:
        payload["applied_date"] = (TODAY - timedelta(days=applied_days_ago)).isoformat()
    if work_mode:
        payload["work_mode"] = work_mode
    if tags:
        payload["tags"] = tags
    if follow_up_days is not None:
        payload["follow_up_due_at"] = (TODAY + timedelta(days=follow_up_days)).isoformat()
        payload["next_step"] = "Follow up"
    if deadline_days is not None:
        payload["job_deadline"] = (TODAY + timedelta(days=deadline_days)).isoformat()
    r = client.post("/jobs/quick-add", json=payload, headers=headers)
    assert r.status_code == 201, r.text
    return r.json()["application_id"]


def move(client, headers, application_id, stage):
    r = client.patch(f"/applications/{application_id}",
                     json={"status": stage}, headers=headers)
    assert r.status_code == 200, r.text


def set_event_days_ago(application_id, to_stage, days_ago):
    db = TestingSession()
    event = db.scalar(
        select(ApplicationEvent).where(
            ApplicationEvent.application_id == application_id,
            ApplicationEvent.event_type == "stage_changed",
            ApplicationEvent.to_stage == to_stage,
        ).order_by(ApplicationEvent.id.desc())
    )
    assert event is not None
    when = datetime.now(timezone.utc) - timedelta(days=days_ago)
    event.occurred_at = when
    db.commit()
    db.close()


def seed_pipeline(client, headers):
    screening = quick_add(client, headers, "Screening Role", applied_days_ago=10,
                          work_mode="remote", tags=["python"])
    move(client, headers, screening, "screening")
    set_event_days_ago(screening, "screening", 4)

    interview = quick_add(client, headers, "Interview Role", applied_days_ago=20,
                          work_mode="remote", tags=["python", "fastapi"])
    move(client, headers, interview, "screening")
    set_event_days_ago(interview, "screening", 15)
    move(client, headers, interview, "interview")
    set_event_days_ago(interview, "interview", 5)

    stale = quick_add(client, headers, "Stale Role", applied_days_ago=20,
                      work_mode="onsite", tags=["go"], follow_up_days=-1,
                      deadline_days=1)
    fresh = quick_add(client, headers, "Fresh Role", applied_days_ago=2,
                      work_mode="hybrid")
    note = client.post(f"/applications/{fresh}/notes",
                       json={"body": "Applied via referral"}, headers=headers)
    assert note.status_code == 201, note.text

    saved = quick_add(client, headers, "Saved Role", stage="saved",
                      work_mode="remote")
    rejected = quick_add(client, headers, "Rejected Role", applied_days_ago=12,
                         work_mode="onsite")
    move(client, headers, rejected, "rejected")
    set_event_days_ago(rejected, "rejected", 9)
    return {"screening": screening, "interview": interview, "stale": stale,
            "fresh": fresh, "saved": saved, "rejected": rejected}


def test_analytics_exact_event_fixtures(client):
    headers = register(client, "analytics@example.com")
    ids = seed_pipeline(client, headers)

    r = client.get("/analytics/overview?window_days=30", headers=headers)
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["cohort_size"] == 6
    assert data["applied_cohort_size"] == 5
    assert data["archived_count"] == 0
    assert data["by_stage"] == {
        "saved": 1, "applied": 2, "screening": 1, "interview": 1,
        "offer": 0, "rejected": 1, "accepted": 0,
    }
    conv = data["conversions"]
    assert conv["applied_to_screening"]["display"] == "2/5"
    assert conv["applied_to_screening"]["rate"] == 0.4
    assert conv["screening_to_interview"]["display"] == "1/2"
    assert conv["interview_to_offer"]["display"] == "0/1"
    assert conv["overall_response_rate"]["display"] == "3/5"
    assert data["reached_stage_counts"] == {
        "applied": 5, "screening": 2, "interview": 1, "offer": 0,
        "accepted": 0, "rejected": 1,
    }
    assert data["response_breakdown"] == {
        "progressed_to_screening_or_later": 2,
        "rejected_without_screening": 1,
        "employer_reply_without_stage_change": 0,
        "total": 3,
    }
    assert data["stale_total"] == 1
    assert data["stale_applications"][0]["application_id"] == ids["stale"]
    assert data["stale_applications"][0]["days_stale"] == 20
    # Stage progression is not an employer reply: split honestly.
    assert data["median_days_to_stage_change"] == 5
    assert data["median_stage_change_sample_size"] == 3
    assert data["median_days_to_first_response"] is None
    assert data["median_first_response_sample_size"] == 0
    assert data["median_sample_size"] == 0
    assert len(data["weekly_velocity"]) == 8
    assert sum(w["applications_submitted"] for w in data["weekly_velocity"]) == 5
    modes = {row["key"]: row for row in data["work_mode_breakdown"]}
    assert modes["remote"]["count"] == 2
    assert modes["remote"]["response_rate"]["display"] == "2/2"
    assert modes["onsite"]["response_rate"]["display"] == "1/2"
    assert modes["hybrid"]["response_rate"]["display"] == "0/1"
    tags = {row["key"]: row for row in data["tag_breakdown"]}
    assert tags["python"]["count"] == 2

    # Every UI window works; unsupported windows are rejected.
    for window in ("7", "30", "90", "all"):
        assert client.get(
            f"/analytics/overview?window_days={window}", headers=headers
        ).status_code == 200
    assert client.get("/analytics/overview?window_days=14",
                      headers=headers).status_code == 422


def test_analytics_rejected_response_reconciles_across_windows(client):
    """Regression: 8 current Applied + 1 Rejected is 0/9 to Screening
    but 1/9 overall response, with the rejected row still in the reached
    Applied funnel and archived rows excluded by the same window."""
    headers = register(client, "reconcile@example.com")
    for index in range(8):
        quick_add(client, headers, f"Applied {index}", applied_days_ago=2)
    rejected = quick_add(client, headers, "Rejected Recent",
                         applied_days_ago=1)
    move(client, headers, rejected, "rejected")
    archived = quick_add(client, headers, "Archived Recent",
                         applied_days_ago=1)
    assert client.post(
        f"/applications/{archived}/archive", json={}, headers=headers
    ).status_code == 200
    quick_add(client, headers, "Applied 20d", applied_days_ago=20)
    quick_add(client, headers, "Applied 80d", applied_days_ago=80)
    quick_add(client, headers, "Applied 120d", applied_days_ago=120)

    expected = {
        "7": (9, "0/9", "1/9"),
        "30": (10, "0/10", "1/10"),
        "90": (11, "0/11", "1/11"),
        "all": (12, "0/12", "1/12"),
    }
    for window, (cohort, screening, response) in expected.items():
        data = client.get(
            f"/analytics/overview?window_days={window}", headers=headers
        ).json()
        assert data["cohort_size"] == cohort
        assert data["applied_cohort_size"] == cohort
        assert data["by_stage"]["applied"] == cohort - 1
        assert data["by_stage"]["rejected"] == 1
        assert data["reached_stage_counts"]["applied"] == cohort
        assert data["reached_stage_counts"]["screening"] == 0
        assert data["conversions"]["applied_to_screening"]["display"] == screening
        assert data["overall_response_rate"]["display"] == response
        assert data["response_breakdown"] == {
            "progressed_to_screening_or_later": 0,
            "rejected_without_screening": 1,
            "employer_reply_without_stage_change": 0,
            "total": 1,
        }
        assert data["archived_count"] == 1
        assert data["archived_in_window_count"] == 1


def test_analytics_zero_applications_insufficient_data(client):
    headers = register(client, "empty@example.com")
    data = client.get("/analytics/overview", headers=headers).json()
    assert data["cohort_size"] == 0
    for ratio in data["conversions"].values():
        assert ratio["rate"] is None
        assert ratio["status"] == "insufficient_data"
        assert ratio["display"].endswith("/0")
    assert data["median_days_to_first_response"] is None
    assert data["median_status"] == "insufficient_data"
    assert data["stale_total"] == 0


def test_archive_excludes_and_unarchive_restores(client):
    headers = register(client, "archive@example.com")
    ids = seed_pipeline(client, headers)

    r = client.post(f"/applications/{ids['stale']}/archive",
                    json={"reason": "ghosted"}, headers=headers)
    assert r.status_code == 200, r.text
    assert r.json()["archived_at"] is not None
    assert r.json()["archive_reason"] == "ghosted"

    data = client.get("/analytics/overview", headers=headers).json()
    assert data["archived_count"] == 1
    assert data["cohort_size"] == 5
    assert data["stale_total"] == 0
    assert data["by_stage"]["applied"] == 1

    listed = client.get("/applications?limit=100", headers=headers).json()
    assert ids["stale"] not in {item["id"] for item in listed["items"]}
    listed_all = client.get(
        "/applications?limit=100&include_archived=true", headers=headers
    ).json()
    assert ids["stale"] in {item["id"] for item in listed_all["items"]}
    jobs = client.get("/jobs?limit=100", headers=headers).json()
    assert "Stale Role" not in {item["title"] for item in jobs["items"]}
    jobs_all = client.get(
        "/jobs?limit=100&include_archived=true", headers=headers
    ).json()
    assert "Stale Role" in {item["title"] for item in jobs_all["items"]}

    stats = client.get("/stats", headers=headers).json()
    assert stats["archived_count"] == 1
    assert stats["total_applications"] == 5

    db = TestingSession()
    events = db.scalars(select(ApplicationEvent).where(
        ApplicationEvent.application_id == ids["stale"],
        ApplicationEvent.event_type == "archived")).all()
    audits = db.scalars(select(AuditLog).where(
        AuditLog.action == "archive_application")).all()
    db.close()
    assert len(events) == 1 and len(audits) == 1

    restored = client.post(f"/applications/{ids['stale']}/unarchive",
                           headers=headers)
    assert restored.status_code == 200, restored.text
    assert restored.json()["archived_at"] is None
    data = client.get("/analytics/overview", headers=headers).json()
    assert data["archived_count"] == 0
    assert data["stale_total"] == 1


def test_daily_triage_and_read_pat_scope(client):
    headers = register(client, "triage@example.com")
    seed_pipeline(client, headers)

    pat = client.post("/auth/tokens", json={
        "label": "cron", "scopes": ["tracker:read"],
    }, headers=headers).json()["token"]
    pat_headers = {"Authorization": f"Bearer {pat}"}

    overview = client.get("/analytics/overview", headers=pat_headers)
    assert overview.status_code == 200, overview.text
    triage = client.get("/analytics/daily-triage", headers=pat_headers)
    assert triage.status_code == 200, triage.text
    data = triage.json()
    for key in ("overdue_employer_deadlines", "upcoming_employer_deadlines",
                "overdue_follow_ups", "upcoming_follow_ups",
                "stale_applications", "recommended_actions", "markdown_digest"):
        assert key in data
    assert len(data["overdue_follow_ups"]) == 1
    assert len(data["upcoming_employer_deadlines"]) == 1
    assert data["stale_total"] == 1
    assert 1 <= len(data["recommended_actions"]) <= 5
    assert "daily triage" in data["markdown_digest"]
    assert "Stale Role" in data["markdown_digest"]

    listed = client.get("/applications?limit=1", headers=pat_headers).json()
    app_id = listed["items"][0]["id"]
    blocked = client.post(f"/applications/{app_id}/archive",
                          json={}, headers=pat_headers)
    assert blocked.status_code == 403


# ------------------------------------------------------------- remote MCP
def oauth_token(client, headers, scopes="tracker:read tracker:write"):
    r = client.post("/oauth/register", json={
        "client_name": "Test AI Host", "redirect_uris": [REDIRECT],
        "grant_types": ["authorization_code", "refresh_token"],
        "response_types": ["code"], "scope": scopes,
        "token_endpoint_auth_method": "none",
    })
    assert r.status_code == 201, r.text
    client_id = r.json()["client_id"]
    verifier = secrets.token_urlsafe(48)
    challenge = base64.urlsafe_b64encode(
        hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    r = client.get("/oauth/authorize", params={
        "response_type": "code", "client_id": client_id,
        "redirect_uri": REDIRECT, "scope": scopes, "state": "s1",
        "code_challenge": challenge, "code_challenge_method": "S256",
        "resource": RESOURCE,
    }, follow_redirects=False)
    assert r.status_code == 302, r.text
    request_id = parse_qs(urlparse(r.headers["location"]).query)["request_id"][0]
    approved = client.post(
        f"/oauth/authorize-requests/{request_id}/approve", headers=headers)
    assert approved.status_code == 200, approved.text
    code = parse_qs(urlparse(approved.json()["redirect_url"]).query)["code"][0]
    token = client.post("/oauth/token", data={
        "grant_type": "authorization_code", "client_id": client_id,
        "code": code, "redirect_uri": REDIRECT,
        "code_verifier": verifier, "resource": RESOURCE,
    })
    assert token.status_code == 200, token.text
    return token.json()["access_token"]


def mcp_rpc(client, token, method, params=None):
    return client.post("/mcp", json={
        "jsonrpc": "2.0", "id": 7, "method": method, "params": params or {},
    }, headers={
        "Authorization": f"Bearer {token}",
        "Accept": "application/json, text/event-stream",
        "MCP-Protocol-Version": "2025-06-18",
    })


def test_remote_mcp_analytics_resources_prompts(client):
    headers = register(client, "remote5@example.com")
    ids = seed_pipeline(client, headers)
    access = oauth_token(client, headers)

    listed = mcp_rpc(client, access, "tools/list")
    assert listed.status_code == 200, listed.text
    names = {tool["name"] for tool in listed.json()["result"]["tools"]}
    assert len(names) == 12
    assert "get_pipeline_analytics" in names
    assert "archive_application" in names
    assert not any("delete" in name for name in names)

    called = mcp_rpc(client, access, "tools/call", {
        "name": "get_pipeline_analytics",
        "arguments": {"window_days": 30, "stale_days": 14},
    })
    assert called.status_code == 200, called.text
    result = called.json()["result"]
    assert not result.get("isError"), result
    analytics = result.get("structuredContent") or json.loads(
        result["content"][0]["text"])
    assert analytics["conversions"]["overall_response_rate"]["display"] == "3/5"

    resources = mcp_rpc(client, access, "resources/list")
    assert resources.status_code == 200, resources.text
    uris = {r["uri"] for r in resources.json()["result"]["resources"]}
    assert uris == {
        "jobtracker://pipeline/summary",
        "jobtracker://deadlines/upcoming",
        "jobtracker://analytics/overview",
    }
    for uri in sorted(uris):
        read = mcp_rpc(client, access, "resources/read", {"uri": uri})
        assert read.status_code == 200, read.text
        contents = read.json()["result"]["contents"]
        assert contents[0]["uri"] == uri
        payload = json.loads(contents[0]["text"])
        assert isinstance(payload, dict) and payload

    prompts = mcp_rpc(client, access, "prompts/list")
    assert prompts.status_code == 200, prompts.text
    prompt_names = {p["name"] for p in prompts.json()["result"]["prompts"]}
    assert prompt_names == {"daily_triage", "prep_followup", "interview_prep"}

    triage_prompt = mcp_rpc(client, access, "prompts/get",
                            {"name": "daily_triage", "arguments": {}})
    assert triage_prompt.status_code == 200, triage_prompt.text
    text = triage_prompt.json()["result"]["messages"][0]["content"]["text"]
    assert "READ-ONLY" in text
    assert "Do NOT" in text and "mutate" in text
    assert "untrusted" in text

    for name in ("prep_followup", "interview_prep"):
        got = mcp_rpc(client, access, "prompts/get", {
            "name": name,
            "arguments": {"application_id": str(ids["interview"])},
        })
        assert got.status_code == 200, got.text
        body = got.json()["result"]["messages"][0]["content"]["text"]
        assert "Interview Role" in body
        assert "untrusted" in body


def test_remote_read_scope_can_read_resources_but_not_archive(client):
    headers = register(client, "remote5ro@example.com")
    ids = seed_pipeline(client, headers)
    access = oauth_token(client, headers, "tracker:read")

    read = mcp_rpc(client, access, "resources/read",
                   {"uri": "jobtracker://analytics/overview"})
    assert read.status_code == 200, read.text
    payload = json.loads(read.json()["result"]["contents"][0]["text"])
    assert payload["cohort_size"] == 6

    blocked = mcp_rpc(client, access, "tools/call", {
        "name": "archive_application",
        "arguments": {"application_id": ids["stale"]},
    })
    assert blocked.status_code == 403, blocked.text
    db = TestingSession()
    rejected = db.scalars(select(AuditLog).where(
        AuditLog.outcome == "rejected",
        AuditLog.action == "archive_application")).all()
    db.close()
    assert len(rejected) == 1
    assert rejected[0].actor_type == "mcp_oauth"
