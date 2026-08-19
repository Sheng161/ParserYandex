from __future__ import annotations

import hmac
import secrets

from fastapi import Header, HTTPException, status

from .config import get_settings


def generate_api_key() -> str:
    return f"lp_live_{secrets.token_urlsafe(32)}"


def require_api_key(x_api_key: str | None = Header(default=None)) -> str:
    expected = get_settings().parser_api_key
    if not expected:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="PARSER_API_KEY is not configured",
        )
    if not x_api_key or not hmac.compare_digest(x_api_key, expected):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid API key",
        )
    return x_api_key

