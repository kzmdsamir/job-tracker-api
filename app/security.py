import base64
import hashlib
import hmac
import logging
import os
import secrets
from datetime import datetime, timedelta, timezone

import jwt

logger = logging.getLogger(__name__)

# Dev-only fallback so local runs/tests work without setup. Production
# (Render) MUST set a real JWT_SECRET env var; tokens signed with the
# fallback are forgeable by anyone who reads this public repo.
_DEV_FALLBACK_SECRET = "dev-only-change-me"
JWT_SECRET = os.getenv("JWT_SECRET", "")
if not JWT_SECRET:
    JWT_SECRET = _DEV_FALLBACK_SECRET
    logger.warning(
        "JWT_SECRET env not set; using dev-only fallback secret. "
        "Set JWT_SECRET in production."
    )
JWT_ALGORITHM = "HS256"
# 7 days by default: personal tracker, avoids daily re-login.
ACCESS_TOKEN_EXPIRE_MINUTES = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "10080"))

_PBKDF2_ITERATIONS = 600_000


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode(), salt, _PBKDF2_ITERATIONS
    )
    return "pbkdf2_sha256${}${}${}".format(
        _PBKDF2_ITERATIONS,
        base64.b64encode(salt).decode(),
        base64.b64encode(digest).decode(),
    )


def verify_password(password: str, stored: str) -> bool:
    try:
        scheme, iterations, salt_b64, digest_b64 = stored.split("$", 3)
        if scheme != "pbkdf2_sha256":
            return False
        salt = base64.b64decode(salt_b64)
        expected = base64.b64decode(digest_b64)
        digest = hashlib.pbkdf2_hmac(
            "sha256", password.encode(), salt, int(iterations)
        )
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(digest, expected)


def create_access_token(user_id: int, email: str) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user_id),
        "email": email,
        "iat": now,
        "exp": now + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES),
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)


def decode_access_token(token: str) -> dict | None:
    try:
        payload = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
    except jwt.PyJWTError:
        return None
    # OAuth MCP access tokens are audience-bound and must never work as a
    # web-login session on the REST API.
    if payload.get("token_use") or payload.get("aud") or payload.get("client_id"):
        return None
    return payload


PAT_PREFIX = "jt_pat_"
PAT_SCOPES = {"tracker:read", "tracker:write"}


def create_personal_access_token() -> str:
    return PAT_PREFIX + secrets.token_urlsafe(32)


def hash_personal_access_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


# ------------------------------------------------------------- OAuth 2.1
def sha256_hex(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def create_oauth_access_token(
    *, user_id: int, client_id: str, scopes: list[str], resource: str,
    issuer: str, jti: str, expires_minutes: int,
) -> tuple[str, datetime]:
    """Short-lived MCP access token bound to one resource audience.

    Distinct claims (iss/aud/client_id/scope/token_use) mean a web-login JWT
    or a PAT can never be replayed at /mcp, and vice versa.
    """
    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(minutes=expires_minutes)
    payload = {
        "iss": issuer,
        "aud": resource,
        "sub": str(user_id),
        "client_id": client_id,
        "scope": " ".join(scopes),
        "token_use": "mcp_oauth_access",
        "jti": jti,
        "iat": now,
        "exp": expires_at,
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM), expires_at


def decode_oauth_access_token(token: str, *, issuer: str, resource: str) -> dict | None:
    try:
        payload = jwt.decode(
            token,
            JWT_SECRET,
            algorithms=[JWT_ALGORITHM],
            issuer=issuer,
            audience=resource,
            options={"require": ["exp", "iat", "iss", "aud", "sub", "client_id", "jti"]},
        )
    except jwt.PyJWTError:
        return None
    if payload.get("token_use") != "mcp_oauth_access":
        return None
    return payload


def verify_pkce_s256(code_verifier: str, code_challenge: str) -> bool:
    if not code_verifier or not (43 <= len(code_verifier) <= 128):
        return False
    digest = hashlib.sha256(code_verifier.encode("ascii", "ignore")).digest()
    computed = base64.urlsafe_b64encode(digest).rstrip(b"=").decode()
    return hmac.compare_digest(computed, code_challenge)
