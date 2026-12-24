import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import get_db
from app.main import app
from app.models import Base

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


def register(client, email="kz@example.com", password="password123"):
    response = client.post(
        "/auth/register",
        json={"email": email, "password": password, "full_name": "Kazi Samir"},
    )
    assert response.status_code == 201, response.text
    return response.json()


def auth_headers(token):
    return {"Authorization": f"Bearer {token}"}


def test_register_login_me_and_duplicate(client):
    data = register(client)
    assert data["token_type"] == "bearer"
    assert data["user"]["email"] == "kz@example.com"
    assert "password" not in str(data)

    duplicate = client.post(
        "/auth/register",
        json={"email": "kz@example.com", "password": "password123"},
    )
    assert duplicate.status_code == 409

    bad = client.post(
        "/auth/login",
        json={"email": "kz@example.com", "password": "wrong-password"},
    )
    assert bad.status_code == 401

    login = client.post(
        "/auth/login",
        json={"email": "kz@example.com", "password": "password123"},
    )
    assert login.status_code == 200
    token = login.json()["access_token"]

    me = client.get("/auth/me", headers=auth_headers(token))
    assert me.status_code == 200
    assert me.json()["full_name"] == "Kazi Samir"

    form = client.post(
        "/auth/token",
        data={"username": "kz@example.com", "password": "password123"},
    )
    assert form.status_code == 200
    assert form.json()["access_token"]


def test_protected_routes_require_token(client):
    assert client.get("/jobs").status_code == 401
    assert client.get("/stats").status_code == 401
    assert (
        client.get("/jobs", headers=auth_headers("not-a-token")).status_code
        == 401
    )


def test_full_crud_search_pagination_stats(client):
    token = register(client)["access_token"]
    headers = auth_headers(token)

    company = client.post(
        "/companies",
        json={"name": "Cloud Gen", "location": "Dhaka"},
        headers=headers,
    )
    assert company.status_code == 201, company.text
    company_id = company.json()["id"]

    job_ids = []
    for title in ("Backend Developer", "Frontend Developer", "Data Analyst"):
        job = client.post(
            "/jobs",
            json={
                "title": title,
                "company_id": company_id,
                "location": "Dhaka",
                "salary_min": 30000,
                "salary_max": 50000,
            },
            headers=headers,
        )
        assert job.status_code == 201, job.text
        assert job.json()["company"]["name"] == "Cloud Gen"
        job_ids.append(job.json()["id"])

    bad_salary = client.post(
        "/jobs",
        json={"title": "X", "salary_min": 50000, "salary_max": 1000},
        headers=headers,
    )
    assert bad_salary.status_code == 422

    search = client.get("/jobs?q=backend", headers=headers)
    assert search.json()["total"] == 1
    assert search.json()["items"][0]["title"] == "Backend Developer"

    page = client.get("/jobs?skip=0&limit=2", headers=headers)
    assert page.json()["total"] == 3
    assert len(page.json()["items"]) == 2

    patched = client.patch(
        f"/jobs/{job_ids[0]}",
        json={"location": "Uttara"},
        headers=headers,
    )
    assert patched.json()["location"] == "Uttara"

    application = client.post(
        "/applications",
        json={"job_id": job_ids[0], "status": "applied"},
        headers=headers,
    )
    assert application.status_code == 201, application.text
    application_id = application.json()["id"]

    duplicate_app = client.post(
        "/applications",
        json={"job_id": job_ids[0]},
        headers=headers,
    )
    assert duplicate_app.status_code == 409

    moved = client.patch(
        f"/applications/{application_id}",
        json={"status": "interview", "next_step": "Prepare FastAPI"},
        headers=headers,
    )
    assert moved.json()["status"] == "interview"

    by_status = client.get("/applications?status=interview", headers=headers)
    assert by_status.json()["total"] == 1
    jobs_by_status = client.get("/jobs?status=interview", headers=headers)
    assert jobs_by_status.json()["total"] == 1

    note = client.post(
        f"/applications/{application_id}/notes",
        json={"body": "Recruiter called"},
        headers=headers,
    )
    assert note.status_code == 201
    note_id = note.json()["id"]
    notes = client.get(
        f"/applications/{application_id}/notes", headers=headers
    )
    assert notes.json()["total"] == 1

    edited = client.patch(
        f"/notes/{note_id}", json={"body": "Interview Friday"}, headers=headers
    )
    assert edited.json()["body"] == "Interview Friday"

    stats = client.get("/stats", headers=headers)
    assert stats.status_code == 200
    assert stats.json()["total_jobs"] == 3
    assert stats.json()["total_applications"] == 1
    assert stats.json()["by_status"]["interview"] == 1
    assert stats.json()["by_status"]["offer"] == 0

    assert client.delete(f"/notes/{note_id}", headers=headers).status_code == 204
    assert (
        client.delete(f"/applications/{application_id}", headers=headers).status_code
        == 204
    )
    assert client.delete(f"/jobs/{job_ids[1]}", headers=headers).status_code == 204
    assert client.get("/jobs", headers=headers).json()["total"] == 2


def test_user_isolation(client):
    token_a = register(client, "a@example.com")["access_token"]
    token_b = register(client, "b@example.com")["access_token"]

    job = client.post(
        "/jobs", json={"title": "Private Job"}, headers=auth_headers(token_a)
    )
    job_id = job.json()["id"]

    assert (
        client.get(f"/jobs/{job_id}", headers=auth_headers(token_b)).status_code
        == 404
    )
    assert client.get("/jobs", headers=auth_headers(token_b)).json()["total"] == 0
    assert (
        client.post(
            "/applications",
            json={"job_id": job_id},
            headers=auth_headers(token_b),
        ).status_code
        == 404
    )

def test_company_isolation_and_same_name_allowed(client):
    a=auth_headers(register(client,"ca@example.com")["access_token"]); b=auth_headers(register(client,"cb@example.com")["access_token"])
    c=client.post("/companies",json={"name":"Cloud Gen","location":"Dhaka"},headers=a); assert c.status_code==201; cid=c.json()["id"]
    assert client.get("/companies",headers=b).json()["total"]==0
    assert client.get(f"/companies/{cid}",headers=b).status_code==404
    assert client.patch(f"/companies/{cid}",json={"location":"X"},headers=b).status_code==404
    assert client.delete(f"/companies/{cid}",headers=b).status_code==404
    assert client.post("/jobs",json={"title":"T","company_id":cid},headers=b).status_code==404
    assert client.post("/companies",json={"name":"Cloud Gen","location":"Dhaka"},headers=b).status_code==201
    assert client.get("/stats",headers=a).json()["total_companies"]==1

def test_auth_rate_limit(client,monkeypatch):
    import app.ratelimit as rl
    rl.reset_rate_limits(); monkeypatch.setattr(rl,"LIMIT",2)
    for _ in range(2): assert client.post("/auth/login",json={"email":"x@example.com","password":"wrong123"}).status_code==401
    assert client.post("/auth/login",json={"email":"x@example.com","password":"wrong123"}).status_code==429
    rl.reset_rate_limits()
