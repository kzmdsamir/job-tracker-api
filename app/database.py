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


def classify_db_error(exc: BaseException) -> str:
    """Map a DB exception to a safe category. Never returns message text,
    so no URL, host credentials, or password can leak via /health/db."""
    messages = []
    sqlstates = set()
    seen = set()
    current = exc
    while current is not None and id(current) not in seen:
        seen.add(id(current))
        messages.append(str(current).lower())
        for attr in ("sqlstate", "pgcode"):
            code = getattr(current, attr, None)
            if code:
                sqlstates.add(str(code))
        orig = getattr(current, "orig", None)
        if orig is not None and id(orig) not in seen:
            messages.append(str(orig).lower())
            for attr in ("sqlstate", "pgcode"):
                code = getattr(orig, attr, None)
                if code:
                    sqlstates.add(str(code))
        current = current.__cause__ or current.__context__

    msg = " | ".join(messages)
    type_name = type(exc).__name__.lower()

    # Tenant first: Supavisor "tenant or user not found" also contains
    # "user not found", which must not be reported as plain auth failure.
    if "tenant" in msg and ("not found" in msg or "no such" in msg):
        return "tenant_not_found"
    if sqlstates & {"28P01", "28000"} or any(
        s in msg
        for s in (
            "password authentication failed",
            "authentication failed",
            "invalid password",
            "no pg_hba.conf entry",
        )
    ) or ("role" in msg and "does not exist" in msg):
        return "auth_failed"
    if any(
        s in msg
        for s in (
            "could not translate host name",
            "name or service not known",
            "nodename nor servname",
            "temporary failure in name resolution",
            "getaddrinfo failed",
            "unknown host",
            "no such host",
            "host not found",
        )
    ):
        return "host_not_found"
    if "timeout" in type_name or any(
        s in msg for s in ("timed out", "timeout expired", "connection timeout")
    ):
        return "timeout"
    if any(s in msg for s in ("ssl", "certificate", "tls handshake")):
        return "ssl_error"
    if "connection refused" in msg:
        return "connection_refused"
    if "3D000" in sqlstates or "database" in msg and "does not exist" in msg:
        return "database_not_found"
    if "could not parse" in msg or "invalid url" in msg or "argumenterror" in type_name:
        return "invalid_url"
    return "unknown_error"


engine = None
SessionLocal = None
_engine_error = None
if DATABASE_URL:
    try:
        engine = create_engine(normalize_url(DATABASE_URL), pool_pre_ping=True)
        SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    except Exception as exc:  # bad URL must not crash the whole app at import
        _engine_error = classify_db_error(exc)


def get_db():
    """FastAPI dependency: one SQLAlchemy session per request."""
    if SessionLocal is None:
        from fastapi import HTTPException

        raise HTTPException(status_code=503, detail="Database not configured")
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def check_database() -> dict:
    if not DATABASE_URL:
        return {"database": "not_configured", "detail": "DATABASE_URL env is empty"}
    if engine is None:
        return {"database": "error", "detail": _engine_error or "invalid_url"}
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return {"database": "ok"}
    except Exception as exc:  # category only; never URL/password/message
        return {"database": "error", "detail": classify_db_error(exc)}


def open_session():
    """New session for non-FastAPI callers (remote MCP tools/verifier).

    Reads the module-level SessionLocal dynamically so tests can point it at
    their test engine. Returns None when no database is configured.
    """
    if SessionLocal is None:
        return None
    return SessionLocal()
