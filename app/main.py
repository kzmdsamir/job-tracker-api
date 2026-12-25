import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.database import check_database
from app.ratelimit import AuthRateLimitMiddleware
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
    version="0.10.0",
    description=(
        "FastAPI + PostgreSQL job application tracker. "
        "Register/login for a JWT, click Authorize in Swagger, then use "
        "companies/jobs/applications/notes CRUD, search, pagination, stats."
    ),
)

_cors_origins = [o.strip() for o in os.getenv(
    "CORS_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000"
).split(",") if o.strip()]
app.add_middleware(AuthRateLimitMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_origin_regex=r"https://.*\.vercel\.app",
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router)
app.include_router(companies_router)
app.include_router(jobs_router)
app.include_router(applications_router)
app.include_router(notes_router)
app.include_router(stats_router)


@app.get("/health", tags=["health"])
def health():
    return {"status": "ok", "service": "job-tracker-api", "version": "0.10.0"}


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
