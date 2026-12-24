from fastapi import FastAPI

app = FastAPI(title="Job Tracker API", version="0.1.0")


@app.get("/health")
def health():
    return {"status": "ok", "service": "job-tracker-api", "version": "0.1.0"}


@app.get("/")
def root():
    return {"message": "Job Tracker API", "docs": "/docs", "health": "/health"}
