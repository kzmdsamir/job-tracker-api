import app.database as db
from app.database import classify_db_error

SECRET = "postgresql://postgres:TopSecret123@db.example.supabase.co:5432/postgres"


def test_categories():
    cases = [
        (Exception(f'password authentication failed for user "postgres" {SECRET}'), "auth_failed"),
        (Exception("FATAL: Tenant or user not found"), "tenant_not_found"),
        (Exception("could not translate host name \"db.example\" to address"), "host_not_found"),
        (Exception("Name or service not known"), "host_not_found"),
        (TimeoutError("connection timed out"), "timeout"),
        (Exception("SSL error: certificate verify failed"), "ssl_error"),
        (Exception("connection refused"), "connection_refused"),
        (Exception("something else entirely"), "unknown_error"),
    ]
    for exc, expected in cases:
        assert classify_db_error(exc) == expected


def test_sqlstate_auth():
    class PgError(Exception):
        sqlstate = "28P01"

    assert classify_db_error(PgError("no message detail")) == "auth_failed"


def test_check_database_returns_category_only(monkeypatch):
    class FakeEngine:
        def connect(self):
            raise Exception(f"password authentication failed {SECRET}")

    monkeypatch.setattr(db, "DATABASE_URL", SECRET)
    monkeypatch.setattr(db, "engine", FakeEngine())
    result = db.check_database()
    assert result == {"database": "error", "detail": "auth_failed"}
    assert "TopSecret123" not in str(result)
    assert "supabase.co" not in str(result)
