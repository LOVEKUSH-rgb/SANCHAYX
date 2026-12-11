"""Shared administrative key verification failing closed unless explicitly configured."""

import hmac
import os
from typing import Optional

from fastapi import Header, HTTPException

from app.database import get_mongodb_uri

_DEV_TEST_FALLBACK_KEY = "sanchay_admin_secret_key_2026"
_MIN_ADMIN_KEY_LENGTH = 16
_DISALLOWED_PROD_KEYS = {
    _DEV_TEST_FALLBACK_KEY,
    "changeme",
    "change-me",
    "admin",
    "secret",
    "password",
}
_PROD_ENV_VALUES = {"production", "prod", "staging", "live"}
_TRUTHY_VALUES = {"1", "true", "yes"}


def is_strict_admin_environment() -> bool:
    """Return True when deployment/cloud environment markers explicitly indicate production/staging."""
    for var in ("ENVIRONMENT", "APP_ENV", "FASTAPI_ENV", "NODE_ENV"):
        if (os.getenv(var) or "").strip().lower() in _PROD_ENV_VALUES:
            return True
    for marker in ("RENDER", "RENDER_SERVICE_ID", "VERCEL", "RAILWAY_ENVIRONMENT", "FLY_APP_NAME"):
        val = (os.getenv(marker) or "").strip().lower()
        if val and val not in {"false", "0", "no"}:
            return True
    if (os.getenv("REQUIRE_STRICT_ADMIN_KEY") or "").strip().lower() in _TRUTHY_VALUES:
        return True
    mongo_uri = get_mongodb_uri() or ""
    if mongo_uri.lower().startswith("mongodb+srv://"):
        return True
    return False


def verify_admin_key(x_admin_key: Optional[str] = Header(None)) -> bool:
    """
    Validate X-Admin-Key header with constant-time comparison.
    Fails closed by default:
    - Production/staging never accepts dev placeholder keys and rejects keys < 16 chars.
    - Non-production requires explicit ADMIN_API_KEY (>= 16 chars) or explicit opt-in ALLOW_DEV_ADMIN_KEY=true.
    """
    configured_key = (os.getenv("ADMIN_API_KEY") or "").strip()
    strict_mode = is_strict_admin_environment()

    if configured_key:
        if len(configured_key) < _MIN_ADMIN_KEY_LENGTH:
            raise HTTPException(
                status_code=403,
                detail="Unauthorized: Admin authentication is not securely configured.",
            )
        if strict_mode and configured_key.lower() in _DISALLOWED_PROD_KEYS:
            raise HTTPException(
                status_code=403,
                detail="Unauthorized: Admin authentication is not securely configured.",
            )
        expected_key = configured_key
    else:
        allow_dev_opt_in = (os.getenv("ALLOW_DEV_ADMIN_KEY") or "false").strip().lower() in _TRUTHY_VALUES
        if strict_mode or not allow_dev_opt_in:
            raise HTTPException(
                status_code=403,
                detail="Unauthorized: Valid X-Admin-Key header required for admin operations.",
            )
        expected_key = _DEV_TEST_FALLBACK_KEY

    if not x_admin_key or not hmac.compare_digest(x_admin_key.strip(), expected_key):
        raise HTTPException(
            status_code=403,
            detail="Unauthorized: Valid X-Admin-Key header required for admin operations.",
        )
    return True
