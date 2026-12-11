import copy
from typing import Dict, Any, Tuple, List
from urllib.parse import urlparse
from app.services.jurisdictions import normalize_jurisdiction, get_jurisdiction_level

TRUSTED_AUTHORITY_DOMAINS = [
    "gov.in",
    "nic.in",
    "indiapost.gov.in",
    "pfrda.org.in",
    "nsiindia.gov.in",
    "licindia.in",
    "myscheme.gov.in",
    "india.gov.in",
    "rbi.org.in",
    "sebi.gov.in",
    "uidai.gov.in",
    "epfindia.gov.in",
]

VALID_LEVELS = {"central", "state", "ut"}
VALID_LIFECYCLE_STATUSES = {
    "active",
    "closed_to_new_applicants",
    "superseded",
    "discontinued",
    "review_required",
    "legacy",
}


def _is_valid_http_url(url: str) -> bool:
    try:
        parsed = urlparse(url)
        return parsed.scheme in ("http", "https") and bool(parsed.netloc)
    except Exception:
        return False


def validate_scheme_structure(scheme: Dict[str, Any]) -> List[str]:
    """
    Validates structural integrity of a normalized v2 scheme record.
    Returns a list of explicit human-readable validation errors (empty = structurally valid).
    """
    errors: List[str] = []
    if not isinstance(scheme, dict):
        return ["Scheme payload must be an object"]

    scheme_id = str(scheme.get("scheme_id") or "").strip()
    if not scheme_id:
        errors.append("Missing required scheme_id")

    name = scheme.get("name")
    name_en = name.get("en", "") if isinstance(name, dict) else (name or "")
    if not str(name_en).strip():
        errors.append("Missing required English scheme name")

    if not str(scheme.get("category") or "").strip():
        errors.append("Missing required category")

    ownership = scheme.get("ownership") if isinstance(scheme.get("ownership"), dict) else {}
    level = str(ownership.get("level") or "").strip().lower()
    if level not in VALID_LEVELS:
        errors.append(f"Invalid ownership.level '{ownership.get('level')}'; expected one of central, state, ut")
    elif level in ("state", "ut"):
        raw_state = ownership.get("state")
        canonical = normalize_jurisdiction(raw_state) if raw_state else None
        if not canonical or canonical == "All India":
            errors.append(f"ownership.state '{raw_state}' is not a valid canonical State or Union Territory")
        else:
            expected_level = get_jurisdiction_level(canonical)
            if expected_level != level:
                errors.append(
                    f"Jurisdiction mismatch: '{canonical}' has level '{expected_level}', not '{level}'"
                )

    elig = scheme.get("eligibility") if isinstance(scheme.get("eligibility"), dict) else {}
    min_age = elig.get("min_age") if "min_age" in elig else elig.get("age_min")
    max_age = elig.get("max_age") if "max_age" in elig else elig.get("age_max")
    if min_age is not None and min_age < 0:
        errors.append(f"Invalid min_age ({min_age}): cannot be negative")
    if max_age is not None and max_age < 0:
        errors.append(f"Invalid max_age ({max_age}): cannot be negative")
    if min_age is not None and max_age is not None and min_age > max_age:
        errors.append(f"Invalid age bounds: min_age ({min_age}) > max_age ({max_age})")

    income_limit = elig.get("income_limit")
    if income_limit is not None and income_limit < 0:
        errors.append(f"Invalid income_limit ({income_limit}): cannot be negative")

    app_url = scheme.get("application_url")
    if app_url is not None and not _is_valid_http_url(str(app_url)):
        errors.append("Invalid application_url: must be a valid HTTP/HTTPS URL")

    status = scheme.get("status") if isinstance(scheme.get("status"), dict) else {}
    lc = str(status.get("lifecycle_status") or "active").strip().lower()
    if lc not in VALID_LIFECYCLE_STATUSES:
        errors.append(f"Invalid lifecycle_status '{status.get('lifecycle_status')}'")
    superseded_by = status.get("superseded_by")
    if superseded_by and scheme_id and str(superseded_by).strip() == scheme_id:
        errors.append("superseded_by cannot reference the scheme itself")

    return errors


def verify_scheme_compliance(scheme: Dict[str, Any]) -> Tuple[bool, str, Dict[str, Any]]:
    """
    Validates a v2 nested (or v1 fallback) scheme against SANCHAY's compliance rules
    without flattening v2 metadata, inventing application URLs, or converting
    REVIEW_REQUIRED / historical schemes into active VERIFIED schemes.
    """
    out = copy.deepcopy(scheme)
    reasons = validate_scheme_structure(out)

    ver = out.get("verification") if isinstance(out.get("verification"), dict) else {}
    ownership = out.get("ownership") if isinstance(out.get("ownership"), dict) else {}
    status = out.get("status") if isinstance(out.get("status"), dict) else {}
    rec = out.get("recommendation") if isinstance(out.get("recommendation"), dict) else {}

    official_url = str(ver.get("official_url") or out.get("official_url") or "").strip()
    source_authority = str(
        ver.get("source_authority")
        or ownership.get("ministry")
        or ownership.get("authority")
        or out.get("authority")
        or ""
    ).strip()
    last_verified = ver.get("last_verified") if "last_verified" in ver else out.get("last_verified_date")
    last_verified_str = str(last_verified).strip() if last_verified else ""
    current_ver_status = str(ver.get("status") or out.get("verification_status") or "").strip().upper()

    if not official_url or not _is_valid_http_url(official_url):
        reasons.append("Missing valid official verification HTTP/HTTPS URL")

    if not source_authority or source_authority.lower() in {"unknown", "n/a", "not specified"}:
        reasons.append("Missing statutory source authority or issuing ministry")

    if not last_verified_str:
        reasons.append("Missing verification timestamp (last_verified)")

    # Preserve lifecycle / legacy / supersession constraints strictly
    lifecycle_status = str(status.get("lifecycle_status") or "active").strip().lower()
    is_legacy = bool(status.get("legacy", False)) or lifecycle_status in {
        "closed_to_new_applicants",
        "superseded",
        "discontinued",
    }
    if is_legacy:
        status["legacy"] = True
        status["active"] = False
        status["recommendation_enabled"] = False
        rec["recommendable"] = False

    # Never upgrade REVIEW_REQUIRED to VERIFIED automatically
    if current_ver_status == "REVIEW_REQUIRED":
        ver["status"] = "REVIEW_REQUIRED"
        status["recommendation_enabled"] = False
        rec["recommendable"] = False
        out["verification"] = ver
        out["status"] = status
        out["recommendation"] = rec
        note = ver.get("verification_note") or "Flagged REVIEW_REQUIRED pending official verification"
        return False, f"Verification pending: {note}", out

    if reasons:
        ver["status"] = "UNVERIFIED"
        status["recommendation_enabled"] = False
        rec["recommendable"] = False
        out["verification"] = ver
        out["status"] = status
        out["recommendation"] = rec
        return False, f"Verification failed: {'; '.join(reasons)}", out

    ver["status"] = "VERIFIED"
    ver["official_url"] = official_url
    ver["source_authority"] = source_authority
    ver["last_verified"] = last_verified_str
    out["verification"] = ver
    out["status"] = status
    out["recommendation"] = rec
    return True, "Verified statutory scheme meeting all integrity requirements", out
