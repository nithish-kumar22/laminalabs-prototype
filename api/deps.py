"""Authentication dependencies.

Three trust levels mirror the plan:
- Creator/dashboard/SDK calls authenticate with the account API key.
- The internal artifact webhook authenticates with a shared secret.
- Viewer calls are unauthenticated but scoped to a session token.
"""

from __future__ import annotations

from fastapi import Header, HTTPException, status

from api.config import get_settings

settings = get_settings()


def require_api_key(
    x_api_key: str | None = Header(default=None),
    authorization: str | None = Header(default=None),
) -> str:
    """Accept either `x-api-key` or `Authorization: Bearer <key>`."""
    key = x_api_key
    if not key and authorization and authorization.lower().startswith("bearer "):
        key = authorization[7:]
    if key != settings.api_key:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid API key"
        )
    return key


def require_internal_secret(
    x_internal_secret: str | None = Header(default=None),
) -> str:
    if x_internal_secret != settings.internal_webhook_secret:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid internal secret"
        )
    return x_internal_secret
