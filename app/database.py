import os
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

DATABASE_URL = os.getenv("DATABASE_URL", "").strip()

_POSTGRES_SCHEMES = {"postgres", "postgresql", "postgresql+psycopg"}


def normalize_url(url: str) -> str:
    """Accept a plain Supabase/Postgres URL and make it SQLAlchemy-ready.

    - ``postgresql://`` / ``postgres://`` -> ``postgresql+psycopg://``
      (psycopg3 driver, as installed in requirements.txt)
    - adds ``sslmode=require`` when the URL does not set sslmode
      (Supabase requires SSL; harmless for other hosted Postgres)
    - leaves non-Postgres URLs (e.g. sqlite://) untouched
    """
    url = (url or "").strip()
    if not url:
        return url

    parts = urlsplit(url)
    if parts.scheme not in _POSTGRES_SCHEMES:
        return url

    query = dict(parse_qsl(parts.query, keep_blank_values=True))
    query.setdefault("sslmode", "require")

    return urlunsplit(
        (
            "postgresql+psycopg",
            parts.netloc,
            parts.path,
            urlencode(query),
            parts.fragment,
        )
    )


engine = None
SessionLocal = None
_engine_error = None
if DATABASE_URL:
    try:
        engine = create_engine(normalize_url(DATABASE_URL), pool_pre_ping=True)
        SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    except Exception as exc:  # bad URL must not crash the whole app at import
        _engine_error = type(exc).__name__


def check_database() -> dict:
    if not DATABASE_URL:
        return {"database": "not_configured", "detail": "DATABASE_URL env is empty"}
    if engine is None:
        return {"database": "error", "detail": _engine_error or "EngineError"}
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return {"database": "ok"}
    except Exception as exc:  # never return connection string/secrets
        return {"database": "error", "detail": type(exc).__name__}
