from fastapi import FastAPI
from app.database import check_database

app = FastAPI(title="Job Tracker API", version="0.2.0")

@app.get("/health")
def health():
    return {"status": "ok", "service": "job-tracker-api", "version": "0.2.0"}

@app.get("/health/db")
def health_db():
    result = check_database()
    return {"status": "ok" if result["database"] == "ok" else "degraded", **result}

@app.get("/")
def root():
    return {"message": "Job Tracker API", "docs": "/docs", "health": "/health", "db_health": "/health/db"}
