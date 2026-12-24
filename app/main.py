from fastapi import FastAPI

from app.database import check_database
from app.routes import (
    applications_router,
    auth_router,
    companies_router,
    jobs_router,
    notes_router,
    stats_router,
)

app = FastAPI(
    title="Job Tracker API",
    version="0.4.0",
    description=(
        "FastAPI + PostgreSQL job application tracker. "
        "Register/login for a JWT, click Authorize in Swagger, then use "
        "companies/jobs/applications/notes CRUD, search, pagination, stats."
    ),
)

app.include_router(auth_router)
app.include_router(companies_router)
app.include_router(jobs_router)
app.include_router(applications_router)
app.include_router(notes_router)
app.include_router(stats_router)


@app.get("/health", tags=["health"])
def health():
    return {"status": "ok", "service": "job-tracker-api", "version": "0.4.0"}


@app.get("/health/db", tags=["health"])
def health_db():
    result = check_database()
    return {"status": "ok" if result["database"] == "ok" else "degraded", **result}


@app.get("/", tags=["health"])
def root():
    return {
        "message": "Job Tracker API",
        "docs": "/docs",
        "health": "/health",
        "db_health": "/health/db",
    }
