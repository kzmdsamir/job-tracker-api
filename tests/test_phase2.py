from datetime import date, datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import get_db
from app.main import app
from app.models import Base, User
from app.routes import today_for_user

engine = create_engine(
    "sqlite://",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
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
    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def register(client, email="phase2@example.com", **extra):
    response = client.post(
        "/auth/register",
        json={"email": email, "password": "password123", **extra},
    )
    assert response.status_code == 201, response.text
    data = response.json()
    return data, {"Authorization": f"Bearer {data['access_token']}"}


def test_typed_job_fields_create_patch_filter(client):
    _, headers = register(client)
    created = client.post(
        "/jobs",
        json={
            "title": "Backend Engineer",
            "salary_min": 50000,
            "work_mode": "remote",
            "tags": [" Python ", "FastAPI", "python"],
            "description": " Build APIs ",
        },
        headers=headers,
    )
    assert created.status_code == 201, created.text
    job = created.json()
    assert job["work_mode"] == "remote"
    assert job["tags"] == ["python", "fastapi"]
    assert job["currency"] == "BDT"  # default when salary exists
    assert job["description"] == "Build APIs"

    other = client.post(
        "/jobs",
        json={"title": "Designer", "work_mode": "onsite", "tags": ["figma"]},
        headers=headers,
    )
    assert other.status_code == 201
    assert other.json()["currency"] is None

    assert client.get("/jobs?work_mode=remote", headers=headers).json()["total"] == 1
    assert client.get("/jobs?tag=FASTAPI", headers=headers).json()["total"] == 1
    assert client.get("/jobs?tag=figma", headers=headers).json()["total"] == 1

    patched = client.patch(
        f"/jobs/{job['id']}",
        json={"work_mode": "hybrid", "tags": ["Go"], "currency": "usd"},
        headers=headers,
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["work_mode"] == "hybrid"
    assert patched.json()["tags"] == ["go"]
    assert patched.json()["currency"] == "USD"

    assert (
        client.post(
            "/jobs",
            json={"title": "Bad", "work_mode": "anywhere"},
            headers=headers,
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/jobs",
            json={"title": "Bad", "currency": "TAKA"},
            headers=headers,
        ).status_code
        == 422
    )


def test_timezone_profile_and_validation(client):
    data, headers = register(client)
    assert data["user"]["timezone"] == "Asia/Dhaka"
    me = client.get("/auth/me", headers=headers)
    assert me.json()["timezone"] == "Asia/Dhaka"

    patched = client.patch(
        "/auth/me", json={"timezone": "Europe/Berlin"}, headers=headers
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["timezone"] == "Europe/Berlin"

    bad = client.patch(
        "/auth/me", json={"timezone": "Mars/Olympus"}, headers=headers
    )
    assert bad.status_code == 422

    _, other_headers = register(client, "tz2@example.com", timezone="UTC")
    assert client.get("/auth/me", headers=other_headers).json()["timezone"] == "UTC"


def test_today_for_user_dhaka_early_morning_boundary():
    user = User(email="x@example.com", password_hash="x", timezone="Asia/Dhaka")
    # 2026-12-25 19:30 UTC is already 2026-12-26 01:30 in Dhaka (UTC+6).
    instant = datetime(2026, 12, 25, 19, 30, tzinfo=timezone.utc)
    assert today_for_user(user, instant) == date(2026, 12, 26)
    utc_user = User(email="y@example.com", password_hash="x", timezone="UTC")
    assert today_for_user(utc_user, instant) == date(2026, 12, 25)


def test_applied_date_defaults_only_entering_applied(client):
    _, headers = register(client)
    job = client.post("/jobs", json={"title": "Role"}, headers=headers).json()
    saved = client.post(
        "/applications",
        json={"job_id": job["id"], "status": "saved"},
        headers=headers,
    )
    assert saved.status_code == 201
    assert saved.json()["applied_at"] is None

    moved = client.patch(
        f"/applications/{saved.json()['id']}",
        json={"status": "applied"},
        headers=headers,
    )
    assert moved.json()["applied_at"] == today_for_user(
        User(timezone="Asia/Dhaka")
    ).isoformat()

    # Explicit backdated entry is preserved.
    job2 = client.post("/jobs", json={"title": "Old role"}, headers=headers).json()
    backdated = client.post(
        "/applications",
        json={
            "job_id": job2["id"],
            "status": "applied",
            "applied_at": "2026-01-15",
        },
        headers=headers,
    )
    assert backdated.json()["applied_at"] == "2026-01-15"


def test_deadline_vs_follow_up_stats_and_filters(client):
    _, headers = register(client)
    today = today_for_user(User(timezone="Asia/Dhaka"))
    job = client.post(
        "/jobs",
        json={
            "title": "Soon deadline",
            "deadline": (today + timedelta(days=3)).isoformat(),
            "work_mode": "remote",
            "tags": ["python"],
        },
        headers=headers,
    ).json()
    application = client.post(
        "/applications",
        json={
            "job_id": job["id"],
            "status": "applied",
            "follow_up_due_at": (today - timedelta(days=1)).isoformat(),
            "next_step": "Send follow-up",
        },
        headers=headers,
    )
    assert application.status_code == 201, application.text
    assert application.json()["follow_up_due_at"] == (
        today - timedelta(days=1)
    ).isoformat()
    assert application.json()["job"]["deadline"] == (
        today + timedelta(days=3)
    ).isoformat()

    stats = client.get("/stats", headers=headers).json()
    assert stats["employer_deadlines_due_soon"] == 1
    assert stats["employer_deadlines_overdue"] == 0
    assert stats["follow_ups_due_soon"] == 0
    assert stats["follow_ups_overdue"] == 1
    assert stats["timezone"] == "Asia/Dhaka"

    filtered = client.get(
        "/applications?work_mode=remote&tag=python", headers=headers
    )
    assert filtered.json()["total"] == 1
    follow = client.get(
        f"/applications?follow_up_to={(today - timedelta(days=1)).isoformat()}"
        "&sort=follow_up",
        headers=headers,
    )
    assert follow.json()["total"] == 1
