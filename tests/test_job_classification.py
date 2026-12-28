"""V4 (issue #20): industry / job_function are nullable, user-supplied only.

Existing/unclassified rows stay NULL (UI: "Not specified"); nothing is
inferred from company names or titles.
"""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import get_db
from app.main import app
from app.models import Base
from app.ratelimit import reset_rate_limits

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
    reset_rate_limits()
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def register(client):
    response = client.post(
        "/auth/register",
        json={"email": "classification@example.com", "password": "password123"},
    )
    assert response.status_code == 201, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def test_industry_and_function_default_null_and_round_trip(client):
    headers = register(client)
    plain = client.post("/jobs", json={"title": "Engineer"}, headers=headers)
    assert plain.status_code == 201, plain.text
    assert plain.json()["industry"] is None
    assert plain.json()["job_function"] is None

    classified = client.post(
        "/jobs",
        json={
            "title": "Engineer",
            "industry": "  Software  ",
            "job_function": " Engineering ",
        },
        headers=headers,
    )
    assert classified.status_code == 201, classified.text
    assert classified.json()["industry"] == "Software"
    assert classified.json()["job_function"] == "Engineering"

    # Blank input is honestly unclassified, not an empty-string facet.
    blank = client.post(
        "/jobs",
        json={"title": "Analyst", "industry": "   ", "job_function": ""},
        headers=headers,
    )
    assert blank.status_code == 201, blank.text
    assert blank.json()["industry"] is None
    assert blank.json()["job_function"] is None


def test_patch_can_set_and_clear_classification(client):
    headers = register(client)
    job = client.post("/jobs", json={"title": "Engineer"}, headers=headers).json()
    patched = client.patch(
        f"/jobs/{job['id']}",
        json={"industry": "Fintech", "job_function": "Backend"},
        headers=headers,
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["industry"] == "Fintech"
    assert patched.json()["job_function"] == "Backend"

    cleared = client.patch(
        f"/jobs/{job['id']}",
        json={"industry": None, "job_function": "  "},
        headers=headers,
    )
    assert cleared.status_code == 200, cleared.text
    assert cleared.json()["industry"] is None
    assert cleared.json()["job_function"] is None


def test_list_filter_exact_and_not_specified(client):
    headers = register(client)
    client.post(
        "/jobs",
        json={"title": "A", "industry": "Software", "job_function": "QA"},
        headers=headers,
    )
    client.post("/jobs", json={"title": "B"}, headers=headers)

    assert client.get("/jobs?industry=Software", headers=headers).json()["total"] == 1
    assert client.get("/jobs?job_function=QA", headers=headers).json()["total"] == 1
    assert client.get("/jobs?industry=__none__", headers=headers).json()["total"] == 1
    assert client.get("/jobs?job_function=__none__", headers=headers).json()["total"] == 1


def test_quick_add_carries_classification(client):
    headers = register(client)
    response = client.post(
        "/jobs/quick-add",
        json={
            "role_title": "Engineer",
            "company_name": "Example Co",
            "industry": "Software",
            "job_function": "Engineering",
        },
        headers=headers,
    )
    assert response.status_code == 201, response.text
    job_id = response.json()["job_id"]
    job = client.get(f"/jobs/{job_id}", headers=headers).json()
    assert job["industry"] == "Software"
    assert job["job_function"] == "Engineering"
