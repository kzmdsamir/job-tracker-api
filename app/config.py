"""Runtime configuration for Phase 4 remote MCP / OAuth.

Values are read from the environment on each call so tests and deploys can
override them without import-order surprises. No secrets live here.
"""

from __future__ import annotations

import os
import re

DEFAULT_PUBLIC_BASE_URL = "https://job-tracker-api-n9h5.onrender.com"
DEFAULT_FRONTEND_BASE_URL = "https://job-tracker-api-two.vercel.app"
# Only this project's own Vercel preview deployments (branch and hash URLs
# under the team slug). Unrelated *.vercel.app origins stay rejected.
DEFAULT_PREVIEW_ORIGIN_REGEX = (
    r"https://job-tracker-api(-[a-z0-9-]+)?-kazisamirs-projects\.vercel\.app"
)
OAUTH_SCOPES = ("tracker:read", "tracker:write")
SCOPE_DESCRIPTIONS = {
    "tracker:read": "Read your job pipeline",
    "tracker:write": "Add & edit applications/notes",
}


def _clean_url(value: str) -> str:
    return value.strip().rstrip("/")


def public_base_url() -> str:
    return _clean_url(os.getenv("PUBLIC_BASE_URL", DEFAULT_PUBLIC_BASE_URL))


def frontend_base_url() -> str:
    return _clean_url(os.getenv("FRONTEND_BASE_URL", DEFAULT_FRONTEND_BASE_URL))


def issuer_url() -> str:
    return _clean_url(os.getenv("OAUTH_ISSUER_URL", public_base_url()))


def mcp_resource_url() -> str:
    """Canonical RFC 8707 resource identifier for the remote MCP endpoint."""
    configured = os.getenv("MCP_RESOURCE_URL", "").strip()
    if configured:
        return _clean_url(configured)
    return f"{public_base_url()}/mcp"


def protected_resource_metadata_url() -> str:
    # RFC 9728: /.well-known/oauth-protected-resource + resource path (/mcp).
    return f"{public_base_url()}/.well-known/oauth-protected-resource/mcp"


def allowed_origins() -> list[str]:
    """Exact origins only. Never a wildcard on credentialed routes."""
    raw = os.getenv("MCP_ALLOWED_ORIGINS", "").strip()
    if raw:
        return [o.strip().rstrip("/") for o in raw.split(",") if o.strip()]
    cors = os.getenv("CORS_ORIGINS", "").strip()
    origins = [o.strip().rstrip("/") for o in cors.split(",") if o.strip()]
    for origin in (
        frontend_base_url(),
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ):
        if origin not in origins:
            origins.append(origin)
    return origins


def allowed_origin_regex() -> str | None:
    """Scoped preview-origin pattern; CORS_ORIGIN_REGEX overrides it.

    Set CORS_ORIGIN_REGEX to an empty string to disable preview origins.
    """
    if "CORS_ORIGIN_REGEX" in os.environ:
        return os.environ["CORS_ORIGIN_REGEX"].strip() or None
    return DEFAULT_PREVIEW_ORIGIN_REGEX


def is_allowed_origin(origin: str | None) -> bool:
    if not origin:
        return False
    cleaned = origin.strip().rstrip("/")
    if cleaned in allowed_origins():
        return True
    pattern = allowed_origin_regex()
    return bool(pattern) and re.fullmatch(pattern, cleaned) is not None


def allowed_hosts() -> list[str]:
    from urllib.parse import urlsplit

    hosts: list[str] = []
    for url in (public_base_url(), frontend_base_url(), mcp_resource_url()):
        host = urlsplit(url).netloc
        if host and host not in hosts:
            hosts.append(host)
    for host in ("localhost", "127.0.0.1", "testserver"):
        if host not in hosts:
            hosts.append(host)
    extra = os.getenv("MCP_ALLOWED_HOSTS", "")
    for host in extra.split(","):
        host = host.strip()
        if host and host not in hosts:
            hosts.append(host)
    return hosts


def oauth_access_token_minutes() -> int:
    try:
        value = int(os.getenv("OAUTH_ACCESS_TOKEN_MINUTES", "30"))
    except ValueError:
        value = 30
    return max(5, min(value, 60))


def oauth_refresh_token_days() -> int:
    try:
        value = int(os.getenv("OAUTH_REFRESH_TOKEN_DAYS", "30"))
    except ValueError:
        value = 30
    return max(1, min(value, 90))


# ------------------------------------------------------------- hardening
DEV_ENVIRONMENTS = {"development", "dev", "test", "testing", "local"}
KNOWN_JWT_PLACEHOLDERS = {
    "dev-only-change-me",
    "change-me",
    "changeme",
    "replace-me",
    "replace-with-a-long-random-secret",
    "local_dev_only_change_me",
    "secret",
    "jwt-secret",
    "your-secret",
    "your-jwt-secret",
}


def app_environment() -> str:
    """Explicit environment; unset is treated as production (fail closed)."""
    return (
        os.getenv("APP_ENV") or os.getenv("ENVIRONMENT") or ""
    ).strip().lower()


def is_dev_environment(environment: str | None = None) -> bool:
    env = app_environment() if environment is None else environment.strip().lower()
    return env in DEV_ENVIRONMENTS


def jwt_secret_problem(secret: str | None) -> str | None:
    value = (secret or "").strip()
    if not value:
        return "JWT_SECRET is missing or empty"
    if value.lower() in KNOWN_JWT_PLACEHOLDERS:
        return "JWT_SECRET is a known development placeholder"
    if len(value) < 32:
        return "JWT_SECRET must be at least 32 characters"
    return None


def validate_jwt_secret(
    secret: str | None = None, environment: str | None = None
) -> str:
    """Return a usable secret or raise in non-development environments.

    Development/test may omit the secret; the caller substitutes an
    ephemeral per-process secret in that case (never a known fallback).
    """
    value = os.getenv("JWT_SECRET", "") if secret is None else secret
    problem = jwt_secret_problem(value)
    if problem is None:
        return value.strip()
    if is_dev_environment(environment):
        return ""
    env = app_environment() if environment is None else environment
    raise RuntimeError(
        f"Refusing to start: {problem}. Set a long random JWT_SECRET "
        f"(APP_ENV/ENVIRONMENT={env or 'unset/production'})."
    )


def _bounded_env_int(name: str, default: int, minimum: int, maximum: int) -> int:
    try:
        value = int(os.getenv(name, str(default)))
    except ValueError:
        value = default
    return max(minimum, min(value, maximum))


def mcp_max_body_bytes() -> int:
    return _bounded_env_int("MCP_MAX_BODY_BYTES", 256 * 1024, 1024, 10 * 1024 * 1024)


def mcp_rate_limit() -> int:
    return _bounded_env_int("MCP_RATE_LIMIT", 120, 1, 100_000)


def mcp_rate_window_seconds() -> int:
    return _bounded_env_int("MCP_RATE_WINDOW_SECONDS", 60, 1, 3600)
