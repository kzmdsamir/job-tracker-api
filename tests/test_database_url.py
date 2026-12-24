from app.database import normalize_url


def test_plain_postgresql_gets_psycopg_driver_and_ssl():
    url = "postgresql://postgres:secret@db.example.supabase.co:5432/postgres"
    assert normalize_url(url) == (
        "postgresql+psycopg://postgres:secret@db.example.supabase.co:5432/postgres"
        "?sslmode=require"
    )


def test_postgres_scheme_gets_psycopg_driver_and_ssl():
    url = "postgres://postgres:secret@host:5432/postgres"
    assert normalize_url(url) == (
        "postgresql+psycopg://postgres:secret@host:5432/postgres?sslmode=require"
    )


def test_existing_psycopg_scheme_kept_ssl_added():
    url = "postgresql+psycopg://postgres:secret@host:5432/postgres"
    assert normalize_url(url) == (
        "postgresql+psycopg://postgres:secret@host:5432/postgres?sslmode=require"
    )


def test_existing_sslmode_not_overwritten():
    url = "postgresql://postgres:secret@host:5432/postgres?sslmode=disable"
    assert normalize_url(url) == (
        "postgresql+psycopg://postgres:secret@host:5432/postgres?sslmode=disable"
    )


def test_other_query_params_preserved():
    url = "postgresql://postgres:secret@host:5432/postgres?connect_timeout=10"
    result = normalize_url(url)
    assert "connect_timeout=10" in result
    assert "sslmode=require" in result
    assert result.startswith("postgresql+psycopg://")


def test_pooler_url():
    url = (
        "postgresql://postgres.abc123:secret"
        "@aws-0-ap-southeast-1.pooler.supabase.com:5432/postgres"
    )
    result = normalize_url(url)
    assert result.startswith("postgresql+psycopg://postgres.abc123:")
    assert result.endswith("?sslmode=require")


def test_non_postgres_and_empty_untouched():
    assert normalize_url("sqlite:///./test.db") == "sqlite:///./test.db"
    assert normalize_url("") == ""
    assert normalize_url("  postgresql://u:p@h/db  ").startswith(
        "postgresql+psycopg://u:p@h/db"
    )
