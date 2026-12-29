from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app import config
from app.database import check_database
from app.mcp_remote import McpWriteScopeGuard, build_remote_mcp, remote_mcp_asgi_app
from app.oauth import oauth_router, well_known_router
from app.ratelimit import AuthRateLimitMiddleware
from app.routes import (
    analytics_router,
    applications_router,
    auth_router,
    companies_router,
    jobs_router,
    notes_router,
    stats_router,
)

VERSION = "0.13.3"  # x-release-please-version

class _RemoteMcpMount:
    """Delegating mount: a fresh MCP/session-manager per app lifespan.

    The SDK session manager can only run once per instance, so each server
    start (and each test lifespan) builds a new one. No user/session state
    is carried across lifespans.
    """

    def __init__(self):
        self.current = None
        self.rebuild()

    def rebuild(self):
        self.mcp = build_remote_mcp()
        self.current = McpWriteScopeGuard(remote_mcp_asgi_app(self.mcp))
        return self.mcp

    async def __call__(self, scope, receive, send):
        await self.current(scope, receive, send)


remote_mcp_mount = _RemoteMcpMount()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    mcp = remote_mcp_mount.rebuild()
    async with mcp.session_manager.run():
        yield


app = FastAPI(
    title="Job Tracker API",
    version=VERSION,
    description=(
        "FastAPI + PostgreSQL job application tracker. Register/login for a "
        "JWT, then use companies/jobs/applications/notes CRUD, search, "
        "pagination, stats. Remote MCP (OAuth 2.1) is mounted at /mcp; "
        "local stdio MCP uses scoped PATs."
    ),
    lifespan=lifespan,
)


@app.middleware("http")
async def strict_origin_guard(request: Request, call_next):
    """Reject disallowed browser Origins on MCP/auth routes.

    Non-browser MCP hosts send no Origin and are unaffected. Exact
    configured origins plus this project's scoped Vercel preview pattern;
    no wildcard on credentialed routes.
    """
    origin = request.headers.get("origin")
    path = request.url.path
    guarded = (
        path == "/mcp" or path.startswith("/mcp/")
        or path.startswith("/oauth/") or path.startswith("/auth/")
        or path.startswith("/.well-known/")
    )
    if guarded and origin and not config.is_allowed_origin(origin):
        return JSONResponse(
            {"error": "origin_not_allowed",
             "error_description": "Origin is not in the allowlist"},
            status_code=403,
        )
    return await call_next(request)


app.add_middleware(AuthRateLimitMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=config.allowed_origins(),
    allow_origin_regex=config.allowed_origin_regex(),
    allow_credentials=False,
    allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=[
        "Authorization", "Content-Type", "Idempotency-Key",
        "Mcp-Session-Id", "MCP-Protocol-Version", "Last-Event-ID",
    ],
    expose_headers=["Mcp-Session-Id", "WWW-Authenticate"],
)

app.include_router(well_known_router)
app.include_router(oauth_router)
app.include_router(auth_router)
app.include_router(companies_router)
app.include_router(jobs_router)
app.include_router(applications_router)
app.include_router(notes_router)
app.include_router(stats_router)
app.include_router(analytics_router)


@app.get("/health", tags=["health"])
def health():
    return {"status": "ok", "service": "job-tracker-api", "version": VERSION}


@app.get("/health/db", tags=["health"])
def health_db():
    result = check_database()
    return {"status": "ok" if result["database"] == "ok" else "degraded", **result}


@app.get("/", tags=["health"])
def root():
    return {
        "message": "Job Tracker API",
        "version": VERSION,
        "docs": "/docs",
        "health": "/health",
        "db_health": "/health/db",
        "mcp": "/mcp",
        "oauth_protected_resource": "/.well-known/oauth-protected-resource/mcp",
        "oauth_authorization_server": "/.well-known/oauth-authorization-server",
    }

# Mounted last so every REST route wins; only /mcp is served by it.
app.mount("/", remote_mcp_mount)
