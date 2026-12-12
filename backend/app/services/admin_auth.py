"""Shared administrative key verification failing closed unless explicitly configured."""

import hashlib
import hmac
import os
from typing import Optional

from fastapi import Header, HTTPException

from app.database import get_mongodb_uri
from app.schemas_intelligence import ReviewerContext

_DEV_TEST_FALLBACK_KEY = "sanchay_admin_secret_key_2026"
_MIN_ADMIN_KEY_LENGTH = 16
_DISALLOWED_PROD_KEYS = {
    _DEV_TEST_FALLBACK_KEY,
    "sanchay_dev_admin_key",
    "changeme",
    "change-me",
    "admin",
    "secret",
    "password",
}
_DISALLOWED_STRICT_SUBSTRINGS = (
    "changeme",
    "change-me",
    "placeholder",
    "dev_admin_key",
    "replace-with",
)


def _is_disallowed_strict_key(key: str) -> bool:
    low = (key or "").strip().lower()
    if low in _DISALLOWED_PROD_KEYS:
        return True
    if low.startswith("<") and low.endswith(">"):
        return True
    return any(tok in low for tok in _DISALLOWED_STRICT_SUBSTRINGS)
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


def _resolve_validated_admin_key(x_admin_key: Optional[str]) -> str:
    """
    Validate X-Admin-Key header with constant-time comparison and return the validated key.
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
        if strict_mode and _is_disallowed_strict_key(configured_key):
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
    return expected_key


def verify_admin_key(x_admin_key: Optional[str] = Header(None)) -> bool:
    """Validate X-Admin-Key header with constant-time comparison."""
    _resolve_validated_admin_key(x_admin_key)
    return True


def verify_admin_reviewer(
    x_admin_key: Optional[str] = Header(None),
    x_admin_operator: Optional[str] = Header(None),
) -> ReviewerContext:
    """
    Validate X-Admin-Key and derive authoritative server-side ReviewerContext.
    Never trusts client-supplied reviewed_by; treats optional X-Admin-Operator strictly as unverified metadata.
    """
    validated_key = _resolve_validated_admin_key(x_admin_key)
    configured_reviewer = (os.getenv("SANCHAY_ADMIN_REVIEWER_ID") or "").strip()
    if configured_reviewer:
        reviewer_id = configured_reviewer[:64]
    else:
        key_fp = hashlib.sha256(validated_key.encode("utf-8")).hexdigest()[:12]
        reviewer_id = f"admin_key:{key_fp}"

    op_label = x_admin_operator.strip()[:64] if isinstance(x_admin_operator, str) and x_admin_operator.strip() else None
    return ReviewerContext(
        reviewer_id=reviewer_id,
        auth_method="shared_admin_api_key",
        operator_label=op_label,
    )
