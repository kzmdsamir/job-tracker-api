"""OAuth 2.1 authorization server for remote MCP (Phase 4).

Authorization Code + PKCE (S256) only. Access tokens are short-lived,
audience-bound JWTs recorded by jti so revocation is immediate. Refresh
tokens rotate on every use; reuse of a rotated token revokes its family.
Only hashes of authorization codes, refresh tokens, and client secrets are
stored. A web-login JWT or a PAT is never accepted here or at ``/mcp``.
"""

from __future__ import annotations

import base64
import hmac
import json
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode, urlsplit

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse, RedirectResponse
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app import config
from app.database import get_db
from app.deps import get_jwt_user
from app.models import (
    OAuthAccessToken,
    OAuthAuthorizationCode,
    OAuthAuthorizationRequest,
    OAuthClient,
    OAuthGrant,
    OAuthRefreshToken,
    User,
)
from app.security import (
    create_oauth_access_token,
    decode_oauth_access_token,
    sha256_hex,
    verify_pkce_s256,
)

oauth_router = APIRouter(tags=["oauth"])
well_known_router = APIRouter(tags=["oauth"])

CODE_TTL_MINUTES = 10
CONSENT_TTL_MINUTES = 15


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _aware(value: datetime | None) -> datetime | None:
    if value is not None and value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value


def _scopes(raw: str | None) -> list[str]:
    try:
        value = json.loads(raw or "[]")
    except ValueError:
        return []
    return [str(item) for item in value] if isinstance(value, list) else []


def _parse_scope_param(raw: str | None) -> list[str]:
    if not raw:
        return ["tracker:read"]
    scopes = list(dict.fromkeys(raw.replace(",", " ").split()))
    if not scopes or not set(scopes).issubset(set(config.OAUTH_SCOPES)):
        raise HTTPException(400, "invalid_scope")
    return scopes


def _valid_redirect_uri(uri: str) -> bool:
    parts = urlsplit(uri or "")
    if parts.fragment or not parts.netloc:
        return False
    if parts.scheme == "https":
        return True
    # Loopback HTTP is the OAuth native/localhost exception (RFC 8252).
    return parts.scheme == "http" and parts.hostname in {"localhost", "127.0.0.1", "::1"}


def _resource_matches(resource: str | None) -> bool:
    if not resource:
        return True
    return resource.rstrip("/") == config.mcp_resource_url().rstrip("/")


def _oauth_error(error: str, status_code: int = 400) -> JSONResponse:
    return JSONResponse(
        {"error": error, "error_description": error.replace("_", " ")},
        status_code=status_code,
        headers={"Cache-Control": "no-store", "Pragma": "no-cache"},
    )


# --------------------------------------------------------------- metadata
def _protected_resource_metadata() -> dict:
    return {
        "resource": config.mcp_resource_url(),
        "authorization_servers": [config.issuer_url()],
        "scopes_supported": list(config.OAUTH_SCOPES),
        "bearer_methods_supported": ["header"],
        "resource_name": "Job Tracker MCP",
    }


@well_known_router.get("/.well-known/oauth-protected-resource")
@well_known_router.get("/.well-known/oauth-protected-resource/mcp")
def protected_resource_metadata():
    return _protected_resource_metadata()


@well_known_router.get("/.well-known/oauth-authorization-server")
def authorization_server_metadata():
    issuer = config.issuer_url()
    return {
        "issuer": issuer,
        "authorization_endpoint": f"{issuer}/oauth/authorize",
        "token_endpoint": f"{issuer}/oauth/token",
        "registration_endpoint": f"{issuer}/oauth/register",
        "revocation_endpoint": f"{issuer}/oauth/revoke",
        "scopes_supported": list(config.OAUTH_SCOPES),
        "response_types_supported": ["code"],
        "grant_types_supported": ["authorization_code", "refresh_token"],
        "code_challenge_methods_supported": ["S256"],
        "token_endpoint_auth_methods_supported": [
            "none", "client_secret_basic", "client_secret_post",
        ],
        "revocation_endpoint_auth_methods_supported": [
            "none", "client_secret_basic", "client_secret_post",
        ],
    }


# ------------------------------------------------------- client registration
@oauth_router.post("/oauth/register", status_code=201)
async def register_client(request: Request, db: Session = Depends(get_db)):
    try:
        payload = await request.json()
    except ValueError:
        return _oauth_error("invalid_client_metadata")
    if not isinstance(payload, dict):
        return _oauth_error("invalid_client_metadata")
    redirect_uris = payload.get("redirect_uris") or []
    if (
        not isinstance(redirect_uris, list) or not redirect_uris
        or len(redirect_uris) > 10
        or not all(isinstance(uri, str) and _valid_redirect_uri(uri) for uri in redirect_uris)
    ):
        return _oauth_error("invalid_redirect_uri")
    grant_types = payload.get("grant_types") or ["authorization_code", "refresh_token"]
    if not set(grant_types).issubset({"authorization_code", "refresh_token"}):
        return _oauth_error("invalid_client_metadata")
    response_types = payload.get("response_types") or ["code"]
    if response_types != ["code"]:
        return _oauth_error("invalid_client_metadata")
    auth_method = payload.get("token_endpoint_auth_method") or "none"
    if auth_method not in {"none", "client_secret_basic", "client_secret_post"}:
        return _oauth_error("invalid_client_metadata")
    try:
        scopes = _parse_scope_param(payload.get("scope"))
    except HTTPException:
        return _oauth_error("invalid_scope")
    client_name = str(payload.get("client_name") or "AI client").strip()[:255] or "AI client"
    client_id = f"jt_client_{secrets.token_urlsafe(24)}"
    client_secret = None
    secret_hash = None
    if auth_method != "none":
        client_secret = secrets.token_urlsafe(32)
        secret_hash = sha256_hex(client_secret)
    client = OAuthClient(
        client_id=client_id, client_name=client_name,
        redirect_uris=redirect_uris, grant_types=grant_types,
        response_types=response_types, scopes=json.dumps(scopes),
        token_endpoint_auth_method=auth_method, client_secret_hash=secret_hash,
    )
    db.add(client)
    db.commit()
    body = {
        "client_id": client_id, "client_name": client_name,
        "redirect_uris": redirect_uris, "grant_types": grant_types,
        "response_types": response_types, "scope": " ".join(scopes),
        "token_endpoint_auth_method": auth_method,
    }
    if client_secret:
        body["client_secret"] = client_secret
    return JSONResponse(body, status_code=201, headers={"Cache-Control": "no-store"})


def _get_client(db: Session, client_id: str | None) -> OAuthClient | None:
    if not client_id:
        return None
    return db.scalar(select(OAuthClient).where(OAuthClient.client_id == client_id))


def _client_authenticated(client: OAuthClient, form: dict, request: Request) -> bool:
    if client.token_endpoint_auth_method == "none":
        return True
    secret = None
    auth = request.headers.get("authorization", "")
    if auth.lower().startswith("basic "):
        try:
            decoded = base64.b64decode(auth[6:]).decode()
            basic_id, _, secret = decoded.partition(":")
            if basic_id != client.client_id:
                return False
        except (ValueError, UnicodeDecodeError):
            return False
    if secret is None:
        secret = form.get("client_secret")
    if not secret or not client.client_secret_hash:
        return False
    return hmac.compare_digest(sha256_hex(str(secret)), client.client_secret_hash)


# -------------------------------------------------------------- authorize
@oauth_router.get("/oauth/authorize")
def authorize(
    response_type: str = "",
    client_id: str = "",
    redirect_uri: str = "",
    scope: str | None = None,
    state: str | None = None,
    code_challenge: str = "",
    code_challenge_method: str = "",
    resource: str | None = None,
    db: Session = Depends(get_db),
):
    client = _get_client(db, client_id)
    if client is None:
        raise HTTPException(400, "invalid_client")
    if redirect_uri not in (client.redirect_uris or []):
        # Never redirect to an unregistered URI.
        raise HTTPException(400, "invalid_redirect_uri")

    def fail(error: str) -> RedirectResponse:
        params = {"error": error}
        if state:
            params["state"] = state
        sep = "&" if "?" in redirect_uri else "?"
        return RedirectResponse(f"{redirect_uri}{sep}{urlencode(params)}", status_code=302)

    if response_type != "code":
        return fail("unsupported_response_type")
    if not code_challenge or code_challenge_method != "S256":
        return fail("invalid_request")  # PKCE S256 is required
    if not _resource_matches(resource):
        return fail("invalid_target")
    try:
        scopes = _parse_scope_param(scope)
    except HTTPException:
        return fail("invalid_scope")
    if not set(scopes).issubset(set(_scopes(client.scopes))):
        return fail("invalid_scope")

    request_id = secrets.token_urlsafe(32)
    pending = OAuthAuthorizationRequest(
        request_id=request_id, client_id=client.client_id,
        redirect_uri=redirect_uri, scopes=json.dumps(scopes), state=state,
        code_challenge=code_challenge, code_challenge_method="S256",
        resource=config.mcp_resource_url(),
        expires_at=_now() + timedelta(minutes=CONSENT_TTL_MINUTES),
    )
    db.add(pending)
    db.commit()
    consent_url = (
        f"{config.frontend_base_url()}/oauth/consent?"
        f"{urlencode({'request_id': request_id})}"
    )
    return RedirectResponse(consent_url, status_code=302)


def _pending_request(db: Session, request_id: str) -> OAuthAuthorizationRequest:
    pending = db.scalar(
        select(OAuthAuthorizationRequest).where(
            OAuthAuthorizationRequest.request_id == request_id
        )
    )
    if pending is None or pending.decided_at is not None:
        raise HTTPException(404, "Authorization request not found or already decided")
    if _aware(pending.expires_at) <= _now():
        raise HTTPException(410, "Authorization request expired")
    return pending


@oauth_router.get("/oauth/authorize-requests/{request_id}")
def get_authorize_request(
    request_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_jwt_user),
):
    pending = _pending_request(db, request_id)
    scopes = _scopes(pending.scopes)
    return {
        "request_id": pending.request_id,
        "client_id": pending.client_id,
        "client_name": pending.client.client_name if pending.client else pending.client_id,
        "redirect_uri": pending.redirect_uri,
        "scopes": scopes,
        "scope_descriptions": {
            scope: config.SCOPE_DESCRIPTIONS.get(scope, scope) for scope in scopes
        },
        "resource": pending.resource,
        "expires_at": _aware(pending.expires_at).isoformat(),
    }


@oauth_router.post("/oauth/authorize-requests/{request_id}/approve")
def approve_authorize_request(
    request_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_jwt_user),
):
    pending = _pending_request(db, request_id)
    scopes = _scopes(pending.scopes)
    grant = db.scalar(select(OAuthGrant).where(
        OAuthGrant.user_id == user.id,
        OAuthGrant.client_id == pending.client_id,
        OAuthGrant.resource == pending.resource,
    ))
    if grant is None:
        grant = OAuthGrant(
            user_id=user.id, client_id=pending.client_id,
            scopes=json.dumps(scopes), resource=pending.resource,
        )
        db.add(grant)
    else:
        grant.scopes = json.dumps(scopes)
        grant.revoked_at = None
    raw_code = secrets.token_urlsafe(32)
    db.add(OAuthAuthorizationCode(
        code_hash=sha256_hex(raw_code), client_id=pending.client_id,
        user_id=user.id, redirect_uri=pending.redirect_uri,
        scopes=json.dumps(scopes), code_challenge=pending.code_challenge,
        code_challenge_method="S256", resource=pending.resource,
        expires_at=_now() + timedelta(minutes=CODE_TTL_MINUTES),
    ))
    pending.decided_at = _now()
    db.commit()
    params = {"code": raw_code}
    if pending.state:
        params["state"] = pending.state
    sep = "&" if "?" in pending.redirect_uri else "?"
    return {"redirect_url": f"{pending.redirect_uri}{sep}{urlencode(params)}"}


@oauth_router.post("/oauth/authorize-requests/{request_id}/deny")
def deny_authorize_request(
    request_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_jwt_user),
):
    pending = _pending_request(db, request_id)
    pending.decided_at = _now()
    db.commit()
    params = {"error": "access_denied"}
    if pending.state:
        params["state"] = pending.state
    sep = "&" if "?" in pending.redirect_uri else "?"
    return {"redirect_url": f"{pending.redirect_uri}{sep}{urlencode(params)}"}


# ------------------------------------------------------------------- token
def _issue_tokens(
    db: Session, *, user_id: int, client_id: str, scopes: list[str],
    resource: str, family_id: str | None = None,
) -> dict:
    jti = str(uuid.uuid4())
    access_token, expires_at = create_oauth_access_token(
        user_id=user_id, client_id=client_id, scopes=scopes, resource=resource,
        issuer=config.issuer_url(), jti=jti,
        expires_minutes=config.oauth_access_token_minutes(),
    )
    db.add(OAuthAccessToken(
        jti=jti, client_id=client_id, user_id=user_id,
        scopes=json.dumps(scopes), resource=resource, expires_at=expires_at,
    ))
    raw_refresh = "jt_refresh_" + secrets.token_urlsafe(32)
    refresh = OAuthRefreshToken(
        token_hash=sha256_hex(raw_refresh),
        family_id=family_id or str(uuid.uuid4()),
        client_id=client_id, user_id=user_id, scopes=json.dumps(scopes),
        resource=resource,
        expires_at=_now() + timedelta(days=config.oauth_refresh_token_days()),
    )
    db.add(refresh)
    db.flush()
    grant = db.scalar(select(OAuthGrant).where(
        OAuthGrant.user_id == user_id, OAuthGrant.client_id == client_id,
        OAuthGrant.resource == resource,
    ))
    if grant is not None:
        grant.last_used_at = _now()
    return {
        "access_token": access_token, "token_type": "Bearer",
        "expires_in": config.oauth_access_token_minutes() * 60,
        "refresh_token": raw_refresh, "scope": " ".join(scopes),
        "_refresh_id": refresh.id,
    }


def _revoke_family(db: Session, family_id: str) -> None:
    db.execute(
        update(OAuthRefreshToken)
        .where(OAuthRefreshToken.family_id == family_id,
               OAuthRefreshToken.revoked_at.is_(None))
        .values(revoked_at=_now())
    )


def _claim_authorization_code(db: Session, record_id: int, now: datetime) -> bool:
    """Atomically consume a code exactly once (conditional UPDATE)."""
    result = db.execute(
        update(OAuthAuthorizationCode)
        .where(
            OAuthAuthorizationCode.id == record_id,
            OAuthAuthorizationCode.used_at.is_(None),
            OAuthAuthorizationCode.expires_at > now,
        )
        .values(used_at=now)
        .execution_options(synchronize_session=False)
    )
    return result.rowcount == 1


def _claim_refresh_token(
    db: Session, record_id: int, now: datetime, replaced_by_id: int
) -> bool:
    """Atomically rotate a refresh token exactly once."""
    result = db.execute(
        update(OAuthRefreshToken)
        .where(
            OAuthRefreshToken.id == record_id,
            OAuthRefreshToken.revoked_at.is_(None),
            OAuthRefreshToken.expires_at > now,
        )
        .values(
            revoked_at=now, last_used_at=now,
            replaced_by_id=replaced_by_id,
        )
        .execution_options(synchronize_session=False)
    )
    return result.rowcount == 1


@oauth_router.post("/oauth/token")
async def token(request: Request, db: Session = Depends(get_db)):
    form = dict(await request.form())
    grant_type = form.get("grant_type")
    client = _get_client(db, form.get("client_id"))
    if client is None:
        # client_secret_basic carries the id in the Authorization header.
        auth = request.headers.get("authorization", "")
        if auth.lower().startswith("basic "):
            try:
                basic_id = base64.b64decode(auth[6:]).decode().partition(":")[0]
                client = _get_client(db, basic_id)
            except (ValueError, UnicodeDecodeError):
                client = None
    if client is None or not _client_authenticated(client, form, request):
        return _oauth_error("invalid_client", 401)
    if not _resource_matches(form.get("resource")):
        return _oauth_error("invalid_target")

    if grant_type == "authorization_code":
        raw_code = form.get("code") or ""
        record = db.scalar(select(OAuthAuthorizationCode).where(
            OAuthAuthorizationCode.code_hash == sha256_hex(str(raw_code))
        ))
        if (
            record is None or record.client_id != client.client_id
            or record.used_at is not None
            or _aware(record.expires_at) <= _now()
            or form.get("redirect_uri") != record.redirect_uri
        ):
            return _oauth_error("invalid_grant")
        verifier = form.get("code_verifier") or ""
        if not verify_pkce_s256(str(verifier), record.code_challenge):
            return _oauth_error("invalid_grant")
        # Claim before issuing: concurrent redemption yields one winner.
        # Wrong PKCE above does not consume the code.
        if not _claim_authorization_code(db, record.id, _now()):
            db.rollback()
            return _oauth_error("invalid_grant")
        body = _issue_tokens(
            db, user_id=record.user_id, client_id=client.client_id,
            scopes=_scopes(record.scopes), resource=record.resource,
        )
        db.commit()
        body.pop("_refresh_id", None)
        return JSONResponse(body, headers={"Cache-Control": "no-store", "Pragma": "no-cache"})

    if grant_type == "refresh_token":
        raw_refresh = str(form.get("refresh_token") or "")
        record = db.scalar(select(OAuthRefreshToken).where(
            OAuthRefreshToken.token_hash == sha256_hex(raw_refresh)
        ))
        if record is None or record.client_id != client.client_id:
            return _oauth_error("invalid_grant")
        if record.revoked_at is not None:
            # Reuse of a rotated/revoked refresh token: kill the family.
            _revoke_family(db, record.family_id)
            db.commit()
            return _oauth_error("invalid_grant")
        if _aware(record.expires_at) <= _now():
            return _oauth_error("invalid_grant")
        grant = db.scalar(select(OAuthGrant).where(
            OAuthGrant.user_id == record.user_id,
            OAuthGrant.client_id == record.client_id,
            OAuthGrant.resource == record.resource,
        ))
        if grant is None or grant.revoked_at is not None:
            return _oauth_error("invalid_grant")
        scopes = _scopes(record.scopes)
        if form.get("scope"):
            try:
                requested = _parse_scope_param(form.get("scope"))
            except HTTPException:
                return _oauth_error("invalid_scope")
            if not set(requested).issubset(set(scopes)):
                return _oauth_error("invalid_scope")
            scopes = requested
        body = _issue_tokens(
            db, user_id=record.user_id, client_id=client.client_id,
            scopes=scopes, resource=record.resource, family_id=record.family_id,
        )
        replaced_by_id = body.pop("_refresh_id")
        if not _claim_refresh_token(db, record.id, _now(), replaced_by_id):
            # Concurrent rotation won; roll back this loser's new tokens
            # without revoking the winner's family.
            db.rollback()
            return _oauth_error("invalid_grant")
        db.commit()
        return JSONResponse(body, headers={"Cache-Control": "no-store", "Pragma": "no-cache"})

    return _oauth_error("unsupported_grant_type")


@oauth_router.post("/oauth/revoke")
async def revoke(request: Request, db: Session = Depends(get_db)):
    form = dict(await request.form())
    raw = str(form.get("token") or "")
    if raw:
        refresh = db.scalar(select(OAuthRefreshToken).where(
            OAuthRefreshToken.token_hash == sha256_hex(raw)
        ))
        if refresh is not None:
            _revoke_family(db, refresh.family_id)
        payload = decode_oauth_access_token(
            raw, issuer=config.issuer_url(), resource=config.mcp_resource_url()
        )
        if payload and payload.get("jti"):
            db.execute(
                update(OAuthAccessToken)
                .where(OAuthAccessToken.jti == payload["jti"],
                       OAuthAccessToken.revoked_at.is_(None))
                .values(revoked_at=_now())
            )
        db.commit()
    # RFC 7009: always 200, even for unknown tokens.
    return JSONResponse({}, headers={"Cache-Control": "no-store"})


# ------------------------------------------------------- connected clients
@oauth_router.get("/oauth/clients")
def list_clients(db: Session = Depends(get_db), user: User = Depends(get_jwt_user)):
    grants = db.scalars(
        select(OAuthGrant).where(OAuthGrant.user_id == user.id)
        .order_by(OAuthGrant.id.desc())
    ).all()
    return [
        {
            "client_id": grant.client_id,
            "client_name": grant.client.client_name if grant.client else grant.client_id,
            "redirect_uris": grant.client.redirect_uris if grant.client else [],
            "scopes": _scopes(grant.scopes),
            "resource": grant.resource,
            "created_at": _aware(grant.created_at).isoformat(),
            "last_used_at": _aware(grant.last_used_at).isoformat() if grant.last_used_at else None,
            "revoked_at": _aware(grant.revoked_at).isoformat() if grant.revoked_at else None,
        }
        for grant in grants
    ]


@oauth_router.delete("/oauth/clients/{client_id}", status_code=204)
def revoke_client(
    client_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_jwt_user),
):
    grant = db.scalar(select(OAuthGrant).where(
        OAuthGrant.user_id == user.id, OAuthGrant.client_id == client_id
    ))
    if grant is None:
        raise HTTPException(404, "Connected client not found")
    now = _now()
    grant.revoked_at = now
    db.execute(
        update(OAuthAccessToken)
        .where(OAuthAccessToken.user_id == user.id,
               OAuthAccessToken.client_id == client_id,
               OAuthAccessToken.revoked_at.is_(None))
        .values(revoked_at=now)
    )
    db.execute(
        update(OAuthRefreshToken)
        .where(OAuthRefreshToken.user_id == user.id,
               OAuthRefreshToken.client_id == client_id,
               OAuthRefreshToken.revoked_at.is_(None))
        .values(revoked_at=now)
    )
    db.commit()


# ---------------------------------------------------- access-token verifier
class Principal:
    """Verified OAuth principal derived from one request's token."""

    def __init__(self, *, user: User, client_id: str, client_name: str,
                 scopes: list[str], access_token_id: int):
        self.user = user
        self.client_id = client_id
        self.client_name = client_name
        self.scopes = scopes
        self.access_token_id = access_token_id


def verify_mcp_access_token(db: Session, token: str) -> Principal | None:
    """Validate an MCP OAuth access token against audience + DB revocation.

    PATs and web-login JWTs fail here: PATs are not JWTs, and web JWTs have
    no iss/aud/client_id/token_use claims for this resource.
    """
    if not token or token.startswith("jt_pat_"):
        return None
    payload = decode_oauth_access_token(
        token, issuer=config.issuer_url(), resource=config.mcp_resource_url()
    )
    if payload is None:
        return None
    record = db.scalar(
        select(OAuthAccessToken).where(OAuthAccessToken.jti == payload["jti"])
    )
    if record is None or record.revoked_at is not None:
        return None
    if _aware(record.expires_at) <= _now():
        return None
    if (
        str(record.user_id) != str(payload.get("sub"))
        or record.client_id != payload.get("client_id")
        or record.resource.rstrip("/") != config.mcp_resource_url().rstrip("/")
    ):
        return None
    grant = db.scalar(select(OAuthGrant).where(
        OAuthGrant.user_id == record.user_id,
        OAuthGrant.client_id == record.client_id,
        OAuthGrant.resource == record.resource,
    ))
    if grant is None or grant.revoked_at is not None:
        return None
    user = db.get(User, record.user_id)
    if user is None:
        return None
    client = _get_client(db, record.client_id)
    # Throttled last-used bookkeeping; identity never depends on it.
    last = _aware(record.last_used_at)
    if last is None or (_now() - last) > timedelta(minutes=5):
        record.last_used_at = _now()
        grant.last_used_at = _now()
        db.commit()
    return Principal(
        user=user, client_id=record.client_id,
        client_name=client.client_name if client else record.client_id,
        scopes=_scopes(record.scopes), access_token_id=record.id,
    )
