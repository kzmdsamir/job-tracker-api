import hmac
import json
import os
import time
from collections import defaultdict, deque
from dataclasses import dataclass
from datetime import datetime, timezone

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import ApiToken, AuditLog, User
from app.security import PAT_PREFIX, decode_access_token, hash_personal_access_token

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/token")

_PAT_LIMIT = int(os.getenv("PAT_RATE_LIMIT", "120"))
_PAT_WINDOW = int(os.getenv("PAT_RATE_WINDOW_SECONDS", "60"))
_pat_hits: dict[int, deque] = defaultdict(deque)


@dataclass
class AuthContext:
    user: User
    auth_type: str  # "jwt" or "pat"
    scopes: list[str]
    token_id: int | None = None
    token_label: str | None = None
    oauth_client_id: str | None = None
    oauth_token_id: int | None = None


def reset_pat_rate_limits() -> None:
    _pat_hits.clear()


def _unauthorized(detail: str = "Invalid or expired token") -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=detail,
        headers={"WWW-Authenticate": "Bearer"},
    )


def _check_pat_rate_limit(token_id: int) -> None:
    now = time.monotonic()
    queue = _pat_hits[token_id]
    while queue and queue[0] <= now - _PAT_WINDOW:
        queue.popleft()
    if len(queue) >= _PAT_LIMIT:
        raise HTTPException(
            status_code=429,
            detail="Personal access token rate limit exceeded",
            headers={"Retry-After": str(_PAT_WINDOW)},
        )
    queue.append(now)


_HARD_DELETE_RESOURCES = {
    "companies": "company",
    "jobs": "job",
    "applications": "application",
    "notes": "note",
}


def _hard_delete_target(path: str) -> tuple[str, str | None] | None:
    parts = [part for part in path.split("/") if part]
    if len(parts) == 2 and parts[0] in _HARD_DELETE_RESOURCES:
        return _HARD_DELETE_RESOURCES[parts[0]], parts[1]
    return None


def _parse_scopes(raw: str) -> list[str]:
    try:
        value = json.loads(raw or "[]")
    except (TypeError, ValueError):
        return []
    return [str(item) for item in value] if isinstance(value, list) else []


def get_auth_context(
    request: Request,
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
) -> AuthContext:
    if token.startswith(PAT_PREFIX):
        token_hash = hash_personal_access_token(token)
        record = db.scalar(
            select(ApiToken).where(ApiToken.token_prefix == token[:12])
        )
        # Prefix narrows lookup; constant-time compare decides validity. If
        # several tokens share a prefix, check each candidate.
        if record is None or not hmac.compare_digest(record.token_hash, token_hash):
            candidates = db.scalars(
                select(ApiToken).where(ApiToken.token_prefix == token[:12])
            ).all()
            record = next(
                (
                    item
                    for item in candidates
                    if hmac.compare_digest(item.token_hash, token_hash)
                ),
                None,
            )
        if record is None:
            raise _unauthorized()
        now = datetime.now(timezone.utc)
        expires_at = record.expires_at
        if expires_at is not None and expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=timezone.utc)
        if record.revoked_at is not None or (
            expires_at is not None and expires_at <= now
        ):
            raise _unauthorized("Personal access token expired or revoked")
        scopes = _parse_scopes(record.scopes)
        # PATs can never manage tokens, even with tracker:write.
        if request.url.path.startswith("/auth/tokens") or request.url.path.startswith("/oauth/clients") or "/oauth/authorize-requests" in request.url.path:
            raise HTTPException(403, "Personal access tokens cannot manage tokens")
        required = (
            "tracker:read"
            if request.method in {"GET", "HEAD", "OPTIONS"}
            else "tracker:write"
        )
        if required not in scopes:
            raise HTTPException(403, f"Missing required scope: {required}")
        _check_pat_rate_limit(record.id)
        user = db.get(User, record.user_id)
        if user is None:
            raise _unauthorized("User not found")
        # Hard deletion is JWT-only. tracker:write (and every MCP PAT)
        # may soft-archive, but can never destroy records through REST.
        if request.method == "DELETE":
            target = _hard_delete_target(request.url.path)
            if target is not None:
                resource_type, resource_id = target
                db.add(AuditLog(
                    user_id=user.id, actor_type="mcp_pat",
                    token_id=record.id, token_label=record.label,
                    action=f"delete_{resource_type}",
                    resource_type=resource_type, resource_id=resource_id,
                    outcome="rejected",
                ))
                record.last_used_at = now
                db.commit()
                raise HTTPException(
                    403,
                    "Personal access tokens cannot hard-delete records; "
                    "use a login session or soft-archive instead",
                )
        record.last_used_at = now
        db.commit()
        return AuthContext(user=user, auth_type="pat", scopes=scopes, token_id=record.id, token_label=record.label)

    payload = decode_access_token(token)
    if not payload or not payload.get("sub"):
        raise _unauthorized()
    try:
        user_id = int(payload["sub"])
    except (TypeError, ValueError):
        raise _unauthorized()
    user = db.get(User, user_id)
    if user is None:
        raise _unauthorized("User not found")
    return AuthContext(
        user=user,
        auth_type="jwt",
        scopes=["tracker:read", "tracker:write"],
    )


def get_current_user(context: AuthContext = Depends(get_auth_context)) -> User:
    return context.user


def get_jwt_user(context: AuthContext = Depends(get_auth_context)) -> User:
    if context.auth_type != "jwt":
        raise HTTPException(403, "Login session required")
    return context.user
