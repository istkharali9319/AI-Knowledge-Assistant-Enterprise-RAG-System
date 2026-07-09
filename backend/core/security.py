"""
JWT token creation, verification, and password hashing utilities.

Design decisions:
- bcrypt (via passlib) for password hashing; work factor 12 is the current
  industry recommendation balancing security and latency (~250ms per hash).
- Separate access and refresh tokens with different expiry windows.
- Token payload includes `type` claim so access tokens can't be replayed as
  refresh tokens and vice-versa.
- JWTError is re-raised as HTTPException at the dependency level (Step 2),
  not here; this layer stays framework-agnostic.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from jose import JWTError, jwt
from passlib.context import CryptContext

from core.config import get_settings

settings = get_settings()

_pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto", bcrypt__rounds=12)


# ── Password ──────────────────────────────────────────────────────────────────

def hash_password(plain: str) -> str:
    """Return a bcrypt hash of the plaintext password."""
    return _pwd_context.hash(plain)


def verify_password(plain: str, hashed: str) -> bool:
    """Return True if *plain* matches the stored *hashed* value."""
    return _pwd_context.verify(plain, hashed)


# ── Tokens ────────────────────────────────────────────────────────────────────

def _encode_token(claims: dict[str, Any], expires_delta: timedelta) -> str:
    payload = {
        **claims,
        "iat": datetime.now(UTC),
        "exp": datetime.now(UTC) + expires_delta,
    }
    return jwt.encode(
        payload,
        settings.jwt.secret_key,
        algorithm=settings.jwt.algorithm,
    )


def create_access_token(user_id: str, role: str) -> str:
    """Mint a short-lived access token."""
    return _encode_token(
        {"sub": user_id, "role": role, "type": "access"},
        timedelta(minutes=settings.jwt.access_token_expire_minutes),
    )


def create_refresh_token(user_id: str) -> str:
    """Mint a long-lived refresh token."""
    return _encode_token(
        {"sub": user_id, "type": "refresh"},
        timedelta(days=settings.jwt.refresh_token_expire_days),
    )


def decode_token(token: str) -> dict[str, Any]:
    """
    Decode and validate a JWT.

    Raises:
        jose.JWTError: if the token is expired, malformed, or has an invalid
                       signature.
    """
    return jwt.decode(
        token,
        settings.jwt.secret_key,
        algorithms=[settings.jwt.algorithm],
    )


def decode_access_token(token: str) -> dict[str, Any]:
    """Decode a token and assert it is an access token."""
    payload = decode_token(token)
    if payload.get("type") != "access":
        raise JWTError("Not an access token")
    return payload


def decode_refresh_token(token: str) -> dict[str, Any]:
    """Decode a token and assert it is a refresh token."""
    payload = decode_token(token)
    if payload.get("type") != "refresh":
        raise JWTError("Not a refresh token")
    return payload
