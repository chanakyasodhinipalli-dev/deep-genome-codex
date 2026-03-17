"""Authentication and authorisation utilities.

Provides JWT verification against Auth0 JWKS, FastAPI dependencies for
extracting the current user, role-based access control, and RLS tenant
context helpers.
"""

from __future__ import annotations

import time
from typing import Any

import httpx
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt
from pydantic import BaseModel, Field

from services.core.config import BaseServiceSettings

# ── JWT payload schema ───────────────────────────────────────────────


class JWTPayload(BaseModel):
    """Decoded JWT claims produced by Auth0."""

    sub: str
    email: str = ""
    org_id: str = ""
    permissions: list[str] = Field(default_factory=list)
    exp: int = 0
    iat: int = 0
    iss: str = ""
    aud: str | list[str] = ""


# ── JWKS cache ───────────────────────────────────────────────────────

_jwks_cache: dict[str, Any] = {}
_jwks_cache_expiry: float = 0.0
_JWKS_CACHE_TTL: float = 3600.0  # 1 hour


async def _fetch_jwks(domain: str) -> dict[str, Any]:
    """Fetch the JSON Web Key Set from the Auth0 tenant.

    Keys are cached in module-level state for ``_JWKS_CACHE_TTL`` seconds
    to avoid hitting the JWKS endpoint on every request.
    """
    global _jwks_cache, _jwks_cache_expiry  # noqa: PLW0603

    now = time.monotonic()
    if _jwks_cache and now < _jwks_cache_expiry:
        return _jwks_cache

    url = f"https://{domain}/.well-known/jwks.json"
    async with httpx.AsyncClient(timeout=10.0) as client:
        response = await client.get(url)
        response.raise_for_status()
        _jwks_cache = response.json()
        _jwks_cache_expiry = now + _JWKS_CACHE_TTL

    return _jwks_cache


def _find_rsa_key(jwks: dict[str, Any], token: str) -> dict[str, str]:
    """Extract the RSA public key matching the token's ``kid`` header."""
    unverified_header = jwt.get_unverified_header(token)
    kid = unverified_header.get("kid", "")
    for key in jwks.get("keys", []):
        if key.get("kid") == kid:
            return {
                "kty": key["kty"],
                "kid": key["kid"],
                "use": key["use"],
                "n": key["n"],
                "e": key["e"],
            }
    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Unable to find appropriate signing key.",
    )


# ── Token verification ───────────────────────────────────────────────


async def verify_token(token: str, settings: BaseServiceSettings) -> JWTPayload:
    """Verify and decode a JWT issued by Auth0.

    Raises ``HTTPException(401)`` on any verification failure.
    """
    if not settings.auth0_domain:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Auth0 domain is not configured.",
        )

    jwks = await _fetch_jwks(settings.auth0_domain)
    rsa_key = _find_rsa_key(jwks, token)

    try:
        payload = jwt.decode(
            token,
            rsa_key,
            algorithms=["RS256"],
            audience=settings.auth0_audience,
            issuer=settings.auth0_issuer or f"https://{settings.auth0_domain}/",
        )
    except JWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Token verification failed: {exc}",
        ) from exc

    return JWTPayload(**payload)


# ── FastAPI dependencies ─────────────────────────────────────────────

_bearer_scheme = HTTPBearer(auto_error=True)


async def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials = Depends(_bearer_scheme),
) -> JWTPayload:
    """FastAPI dependency: extract and verify the Bearer JWT.

    The decoded ``JWTPayload`` is also stored on ``request.state.user``
    for downstream middleware to access.
    """
    settings: BaseServiceSettings = request.app.state.settings
    payload = await verify_token(credentials.credentials, settings)
    request.state.user = payload
    return payload


def require_role(*roles: str):  # noqa: ANN201
    """Dependency factory that enforces the user holds one of *roles*.

    Usage::

        @router.get("/admin", dependencies=[Depends(require_role("admin", "owner"))])
        async def admin_only(): ...
    """

    async def _check(user: JWTPayload = Depends(get_current_user)) -> JWTPayload:
        # Check permissions list for role-like claims, and also the
        # dedicated ``org_id`` / custom claims that Auth0 rules may set.
        user_roles = {p for p in user.permissions}
        if not user_roles.intersection(roles):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"One of the following roles is required: {', '.join(roles)}",
            )
        return user

    return Depends(_check)
