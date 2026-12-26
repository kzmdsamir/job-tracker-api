"""Runtime configuration for Phase 4 remote MCP / OAuth.

Values are read from the environment on each call so tests and deploys can
override them without import-order surprises. No secrets live here.
"""

from __future__ import annotations

import os

DEFAULT_PUBLIC_BASE_URL = "https://job-tracker-api-n9h5.onrender.com"
DEFAULT_FRONTEND_BASE_URL = "https://job-tracker-api-two.vercel.app"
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
