import os
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

DATABASE_URL = os.getenv("DATABASE_URL", "").strip()

def normalize_url(url: str) -> str:
    # Supabase gives postgresql:// ; SQLAlchemy + psycopg3 needs postgresql+psycopg://
    if url.startswith("postgresql://"):
        return "postgresql+psycopg://" + url[len("postgresql://"):]
    if url.startswith("postgres://"):
        return "postgresql+psycopg://" + url[len("postgres://"):]
    return url

engine = None
SessionLocal = None
if DATABASE_URL:
    engine = create_engine(normalize_url(DATABASE_URL), pool_pre_ping=True)
    SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)

def check_database() -> dict:
    if not DATABASE_URL:
        return {"database": "not_configured", "detail": "DATABASE_URL env is empty"}
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return {"database": "ok"}
    except Exception as exc:  # never return connection string/secrets
        return {"database": "error", "detail": type(exc).__name__}
