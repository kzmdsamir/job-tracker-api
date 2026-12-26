import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.services import tracker_service as routes
from app.database import get_db
from app.main import app
from app.models import Application, ApplicationEvent, AuditLog, Base, Company, Job

engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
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
    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app, raise_server_exceptions=False) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def register(client, email):
    r = client.post("/auth/register", json={"email": email, "password": "password123"})
    assert r.status_code == 201, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def make_pat(client, headers, scopes, label="test agent"):
    r = client.post("/auth/tokens", json={"label": label, "scopes": scopes}, headers=headers)
    assert r.status_code == 201, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}


PAYLOAD = {
    "role_title": "Backend Engineer",
    "company_name": "Example Co",
    "stage": "applied",
    "work_mode": "remote",
    "tags": ["Python"],
    "salary_min": 50000,
    "job_url": "https://example.com/job/1",
    "initial_note": "Referred",
    "next_step": "Wait",
}


def counts():
    db = TestingSession()
    try:
        return {
            "companies": db.scalar(select(func.count()).select_from(Company)),
            "jobs": db.scalar(select(func.count()).select_from(Job)),
            "applications": db.scalar(select(func.count()).select_from(Application)),
            "events": db.scalar(select(func.count()).select_from(ApplicationEvent)),
            "audits": db.scalar(select(func.count()).select_from(AuditLog)),
        }
    finally:
        db.close()


def test_quick_add_idempotency_duplicates_events_audit(client):
    headers = register(client, "p3@example.com")
    pat = make_pat(client, headers, ["tracker:read", "tracker:write"], "Cursor laptop")
    first = client.post("/jobs/quick-add", json=PAYLOAD, headers={**pat, "Idempotency-Key": "key-1"})
    assert first.status_code == 201, first.text
    body = first.json()
    assert body["possible_duplicates"] == []
    assert body["applied_date"] is not None
    assert body["note_id"] is not None

    replay = client.post("/jobs/quick-add", json=PAYLOAD, headers={**pat, "Idempotency-Key": "key-1"})
    assert replay.status_code == 201
    assert replay.json()["application_id"] == body["application_id"]
    assert replay.json()["idempotent_replay"] is True
    assert counts()["jobs"] == 1

    conflict = client.post(
        "/jobs/quick-add", json={**PAYLOAD, "role_title": "Other"},
        headers={**pat, "Idempotency-Key": "key-1"},
    )
    assert conflict.status_code == 409
    assert "idempotency_key_reused_with_different_payload" in conflict.text

    # Repeat/reposted job succeeds with a warning, company reused.
    repeat = client.post("/jobs/quick-add", json=PAYLOAD, headers={**pat, "Idempotency-Key": "key-2"})
    assert repeat.status_code == 201, repeat.text
    assert repeat.json()["company_id"] == body["company_id"]
    assert repeat.json()["possible_duplicates"]
    assert repeat.json()["possible_duplicates"][0]["match_reason"] == "same_url"
    assert counts()["jobs"] == 2
    assert counts()["companies"] == 1

    events = client.get(f"/applications/{body['application_id']}/events", headers=pat)
    assert events.status_code == 200
    # Initial note is now part of complete event history (newest first).
    assert [e["event_type"] for e in events.json()["items"]] == [
        "note_added", "created",
    ]

    db = TestingSession()
    audits = db.scalars(select(AuditLog)).all()
    db.close()
    assert audits and all(a.actor_type == "mcp_pat" for a in audits)
    assert all(a.token_label == "Cursor laptop" for a in audits)
    assert all(a.token_id is not None for a in audits)


def test_read_pat_403_and_pat_requires_idempotency_key(client):
    headers = register(client, "ro@example.com")
    read_pat = make_pat(client, headers, ["tracker:read"])
    write_pat = make_pat(client, headers, ["tracker:read", "tracker:write"])
    assert client.post("/jobs/quick-add", json=PAYLOAD, headers={**read_pat, "Idempotency-Key": "k"}).status_code == 403
    assert client.post("/jobs/quick-add", json=PAYLOAD, headers=write_pat).status_code == 400
    created = client.post("/jobs/quick-add", json=PAYLOAD, headers={**write_pat, "Idempotency-Key": "k2"}).json()
    app_id, job_id = created["application_id"], created["job_id"]
    assert client.patch(f"/applications/{app_id}", json={"status": "screening"}, headers=read_pat).status_code == 403
    assert client.patch(f"/jobs/{job_id}", json={"title": "X"}, headers=read_pat).status_code == 403
    assert client.post(f"/applications/{app_id}/notes", json={"body": "hi"}, headers=read_pat).status_code == 403


def test_atomic_rollback_no_orphans(client, monkeypatch):
    headers = register(client, "rollback@example.com")

    def boom(*args, **kwargs):
        raise RuntimeError("forced failure")

    monkeypatch.setattr(routes, "record_audit", boom)
    r = client.post("/jobs/quick-add", json=PAYLOAD, headers={**headers, "Idempotency-Key": "boom"})
    assert r.status_code == 500
    assert counts() == {"companies": 0, "jobs": 0, "applications": 0, "events": 0, "audits": 0}


def test_user_isolation_and_write_events(client):
    a = register(client, "a@example.com")
    b = register(client, "b@example.com")
    created = client.post("/jobs/quick-add", json=PAYLOAD, headers={**a, "Idempotency-Key": "a1"}).json()
    app_id, job_id = created["application_id"], created["job_id"]
    assert client.patch(f"/applications/{app_id}", json={"status": "offer"}, headers=b).status_code == 404
    assert client.patch(f"/jobs/{job_id}", json={"title": "Hijack"}, headers=b).status_code == 404
    assert client.post(f"/applications/{app_id}/notes", json={"body": "x"}, headers=b).status_code == 404
    assert client.get(f"/applications/{app_id}/events", headers=b).status_code == 404

    moved = client.patch(f"/applications/{app_id}", json={"status": "screening", "reason": "Recruiter replied"}, headers=a)
    assert moved.status_code == 200
    follow = client.patch(f"/applications/{app_id}", json={"next_step": "Send follow-up", "follow_up_due_at": "2027-01-05"}, headers=a)
    assert follow.status_code == 200
    note = client.post(f"/applications/{app_id}/notes", json={"body": "Call scheduled"}, headers=a)
    assert note.status_code == 201
    job_patch = client.patch(f"/jobs/{job_id}", json={"work_mode": "hybrid"}, headers=a)
    assert job_patch.status_code == 200

    events = client.get(f"/applications/{app_id}/events?limit=10", headers=a).json()
    types = [e["event_type"] for e in events["items"]]
    assert types[0] == "application_updated"  # job-details edit, newest
    assert "note_added" in types
    assert "follow_up_set" in types and "stage_changed" in types and "created" in types
    stage_event = next(e for e in events["items"] if e["event_type"] == "stage_changed")
    assert stage_event["from_stage"] == "applied" and stage_event["to_stage"] == "screening"
    assert "Recruiter replied" in stage_event["summary"]

    db = TestingSession()
    actions = [row.action for row in db.scalars(select(AuditLog).order_by(AuditLog.id)).all()]
    actors = {row.actor_type for row in db.scalars(select(AuditLog)).all()}
    db.close()
    assert actors == {"web_jwt"}
    for expected in ["quick_add_application", "move_application_stage", "set_follow_up", "add_application_note", "update_job_details"]:
        assert expected in actions
