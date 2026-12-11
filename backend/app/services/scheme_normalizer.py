import copy
import re
from typing import Dict, Any, Optional, List
from app.services.jurisdictions import normalize_jurisdiction, get_jurisdiction_level

CANONICAL_MASTER_CATEGORIES = {
    "SAVINGS",
    "PENSION",
    "INSURANCE",
    "EDUCATION",
    "WOMEN",
    "AGRICULTURE",
    "HEALTH",
    "HOUSING",
    "BUSINESS",
    "SOCIAL_SECURITY",
    "EMPLOYMENT",
    "FINANCIAL_INCLUSION",
    "SENIOR_CITIZEN",
    "DISABILITY",
    "CHILD_WELFARE",
}

INACTIVE_LIFECYCLE_STATUSES = {
    "closed_to_new_applicants",
    "superseded",
    "discontinued",
}


def normalize_category(cat: str) -> str:
    raw_upper = (cat or "").upper().strip()
    if raw_upper in CANONICAL_MASTER_CATEGORIES:
        return raw_upper
    c = (cat or "").lower().strip()
    if any(k in c for k in ["saving", "fixed", "deposit", "growth"]):
        return "SAVINGS"
    if any(k in c for k in ["pension", "retire"]):
        return "PENSION"
    if any(k in c for k in ["senior"]):
        return "SENIOR_CITIZEN"
    if any(k in c for k in ["protection", "insurance", "bima", "lic"]):
        return "INSURANCE"
    if any(k in c for k in ["education", "scholarship", "student"]):
        return "EDUCATION"
    if any(k in c for k in ["women", "girl", "mahila", "beti", "matru"]):
        return "WOMEN"
    if any(k in c for k in ["child"]):
        return "CHILD_WELFARE"
    if any(k in c for k in ["disab"]):
        return "DISABILITY"
    if any(k in c for k in ["agriculture", "farmer", "kisan", "crop", "agri"]):
        return "AGRICULTURE"
    if any(k in c for k in ["health", "medical", "ayushman", "swasthya"]):
        return "HEALTH"
    if any(k in c for k in ["housing", "awas", "home", "shelter"]):
        return "HOUSING"
    if any(k in c for k in ["employment", "skill", "kaushal", "rozgar", "internship", "rural", "nrlm", "gramin", "mgnrega"]):
        return "EMPLOYMENT"
    if any(k in c for k in ["social", "security", "maandhan", "unorganized"]):
        return "SOCIAL_SECURITY"
    if any(k in c for k in ["business", "msme", "mudra", "svanidhi", "udyam"]):
        return "BUSINESS"
    if any(k in c for k in ["financial", "inclusion", "banking"]):
        return "FINANCIAL_INCLUSION"
    return raw_upper or "SAVINGS"


def _normalize_name(raw_name: Any) -> Any:
    if isinstance(raw_name, dict):
        cleaned = {str(k).strip(): str(v).strip() for k, v in raw_name.items() if v is not None and str(v).strip()}
        return cleaned
    if isinstance(raw_name, str) and raw_name.strip():
        return {"en": raw_name.strip()}
    return {}


def _normalize_optional_url(value: Any) -> Optional[str]:
    if value is None:
        return None
    s = str(value).strip()
    return s if s else None


def _normalize_documents(raw_docs: Any) -> List[str]:
    if not raw_docs:
        return []
    if isinstance(raw_docs, str):
        parts = [p.strip() for p in re.split(r"[\n,;]+", raw_docs) if p.strip()]
        return parts
    if isinstance(raw_docs, list):
        return [str(d).strip() for d in raw_docs if d is not None and str(d).strip()]
    return []


def normalize_scheme_record(raw: Dict[str, Any]) -> Dict[str, Any]:
    """
    Cleanses and normalizes a scheme record into SANCHAY's canonical v2 nested schema
    while preserving nested ownership, verification, status, eligibility, financial,
    benefits, liquidity, recommendation, search, required_documents, application_url,
    and freshness metadata. Supports legacy v1 inputs without flattening v2 payloads.
    """
    if not isinstance(raw, dict):
        raise ValueError("Scheme payload must be a JSON object.")

    scheme_id = str(raw.get("scheme_id") or raw.get("id") or "").strip()
    name_norm = _normalize_name(raw.get("name"))
    if not scheme_id:
        raise ValueError("Missing required 'scheme_id'.")
    if not name_norm or not name_norm.get("en"):
        raise ValueError(f"Scheme '{scheme_id}' is missing required English 'name'.")

    category_raw = raw.get("category")
    if not category_raw or not str(category_raw).strip():
        raise ValueError(f"Scheme '{scheme_id}' is missing required 'category'.")
    category = normalize_category(str(category_raw))
    sub_category = raw.get("sub_category") or category

    # Ownership normalization (v2 nested or v1 flat)
    own_raw = copy.deepcopy(raw.get("ownership")) if isinstance(raw.get("ownership"), dict) else {}
    raw_state = own_raw.get("state") if "state" in own_raw else raw.get("state")
    raw_level = (own_raw.get("level") if "level" in own_raw else raw.get("level")) or "central"
    level_clean = str(raw_level).strip().lower()

    state_clean: Optional[str] = None
    if raw_state is not None and str(raw_state).strip():
        state_str = str(raw_state).strip()
        canonical_state = normalize_jurisdiction(state_str)
        if canonical_state == "All India":
            state_clean = None
            if level_clean not in ("central", "state", "ut"):
                level_clean = "central"
        elif canonical_state:
            state_clean = canonical_state
            inferred_level = get_jurisdiction_level(canonical_state)
            if inferred_level in ("state", "ut") and level_clean not in ("state", "ut"):
                level_clean = inferred_level
        else:
            # Preserve unknown raw value so validator can reject explicitly
            state_clean = state_str

    ministry_val = own_raw.get("ministry") or raw.get("ministry") or raw.get("authority") or raw.get("official_authority")
    department_val = own_raw.get("department") or raw.get("department")
    ownership: Dict[str, Any] = {
        "level": level_clean,
        "state": state_clean,
        "ministry": str(ministry_val).strip() if ministry_val else None,
        "department": str(department_val).strip() if department_val else None,
    }
    if own_raw.get("authority") or raw.get("authority"):
        ownership["authority"] = str(own_raw.get("authority") or raw.get("authority")).strip()

    # Eligibility normalization (supports v2 min_age/max_age and v1 age_min/age_max)
    elig_raw = copy.deepcopy(raw.get("eligibility")) if isinstance(raw.get("eligibility"), dict) else {}
    min_age = elig_raw.get("min_age") if "min_age" in elig_raw else elig_raw.get("age_min", raw.get("min_age", raw.get("age_min")))
    max_age = elig_raw.get("max_age") if "max_age" in elig_raw else elig_raw.get("age_max", raw.get("max_age", raw.get("age_max")))
    residency_val = elig_raw.get("residency") if "residency" in elig_raw else raw.get("residency", "Resident Indian")
    if isinstance(residency_val, list):
        residency_val = ", ".join(str(x).strip() for x in residency_val if str(x).strip()) or "Resident Indian"
    eligibility = {
        **elig_raw,
        "min_age": int(min_age) if min_age is not None else None,
        "max_age": int(max_age) if max_age is not None else None,
        "gender": str(elig_raw.get("gender") or raw.get("gender") or "all").strip().lower(),
        "residency": residency_val,
        "income_limit": float(elig_raw.get("income_limit")) if elig_raw.get("income_limit") is not None else None,
        "income_unit": elig_raw.get("income_unit"),
        "occupation": list(elig_raw.get("occupation") or []),
        "education": list(elig_raw.get("education") or []),
        "marital_status": list(elig_raw.get("marital_status") or []),
        "disability_requirement": elig_raw.get("disability_requirement"),
        "guardian_required": elig_raw.get("guardian_required"),
        "child_age_limit": elig_raw.get("child_age_limit"),
        "special_conditions": elig_raw.get("special_conditions") if elig_raw.get("special_conditions") is not None else [],
    }

    # Financial normalization
    fin_raw = copy.deepcopy(raw.get("financial")) if isinstance(raw.get("financial"), dict) else {}
    min_contrib = fin_raw.get("minimum_contribution") if "minimum_contribution" in fin_raw else raw.get("minimum_contribution")
    max_contrib = fin_raw.get("maximum_contribution") if "maximum_contribution" in fin_raw else raw.get("maximum_contribution")
    financial = {
        **fin_raw,
        "minimum_contribution": float(min_contrib) if min_contrib is not None else None,
        "maximum_contribution": float(max_contrib) if max_contrib is not None else None,
        "contribution_frequency": fin_raw.get("contribution_frequency"),
        "lock_in": fin_raw.get("lock_in") or raw.get("lock_in"),
        "lock_in_years": fin_raw.get("lock_in_years") if "lock_in_years" in fin_raw else raw.get("lock_in_years"),
        "maturity": fin_raw.get("maturity") or raw.get("maturity"),
        "interest_rate": fin_raw.get("interest_rate") or raw.get("interest_rate"),
        "return_type": fin_raw.get("return_type"),
    }

    # Benefits & Liquidity normalization
    ben_raw = copy.deepcopy(raw.get("benefits")) if isinstance(raw.get("benefits"), dict) else {}
    summary_val = ben_raw.get("summary") or raw.get("description") or raw.get("short_description")
    benefits = {
        **ben_raw,
        "summary": summary_val,
        "amount": ben_raw.get("amount") or raw.get("benefit_amount"),
        "tax_benefit": ben_raw.get("tax_benefit") or raw.get("tax_treatment"),
    }

    liq_raw = copy.deepcopy(raw.get("liquidity")) if isinstance(raw.get("liquidity"), dict) else {}
    liquidity = {
        **liq_raw,
        "level": liq_raw.get("level"),
        "withdrawal_rules": liq_raw.get("withdrawal_rules") or raw.get("withdrawal_rules"),
    }

    # Verification normalization — never invent official_url or last_verified
    ver_raw = copy.deepcopy(raw.get("verification")) if isinstance(raw.get("verification"), dict) else {}
    raw_ver_status = ver_raw.get("status") or raw.get("verification_status")
    if raw_ver_status:
        ver_status_clean = str(raw_ver_status).strip().upper()
    elif raw.get("verified") is True:
        ver_status_clean = "VERIFIED"
    else:
        ver_status_clean = "UNVERIFIED"

    source_authority = (
        ver_raw.get("source_authority")
        or raw.get("source_authority")
        or ownership.get("authority")
        or ownership.get("ministry")
    )
    official_url = _normalize_optional_url(
        ver_raw.get("official_url")
        if "official_url" in ver_raw
        else raw.get("official_url") or raw.get("official_source_url")
    )
    last_verified = ver_raw.get("last_verified") if "last_verified" in ver_raw else (raw.get("last_verified_date") or raw.get("last_verified"))
    if last_verified is not None:
        last_verified = str(last_verified).strip() or None

    verification = {
        **ver_raw,
        "status": ver_status_clean,
        "last_verified": last_verified,
        "source_authority": str(source_authority).strip() if source_authority else None,
        "official_url": official_url,
        "verification_note": ver_raw.get("verification_note") or raw.get("verification_note"),
    }

    # Status / Lifecycle normalization — preserve historical, closed, superseded, review states
    st_raw = copy.deepcopy(raw.get("status")) if isinstance(raw.get("status"), dict) else {}
    lifecycle_status = str(
        st_raw.get("lifecycle_status")
        or raw.get("lifecycle_status")
        or ("legacy" if (st_raw.get("legacy") or raw.get("legacy")) else "active")
    ).strip().lower()

    is_legacy = bool(st_raw.get("legacy") if "legacy" in st_raw else raw.get("legacy", False))
    if lifecycle_status in INACTIVE_LIFECYCLE_STATUSES:
        is_legacy = True

    active_default = False if lifecycle_status in INACTIVE_LIFECYCLE_STATUSES or is_legacy else True
    active_flag = bool(st_raw.get("active") if "active" in st_raw else raw.get("active", active_default))
    if lifecycle_status in INACTIVE_LIFECYCLE_STATUSES:
        active_flag = False

    rec_meta_raw = copy.deepcopy(raw.get("recommendation")) if isinstance(raw.get("recommendation"), dict) else {}
    rec_default = active_flag and (not is_legacy) and (ver_status_clean == "VERIFIED")
    rec_enabled = bool(st_raw.get("recommendation_enabled")) if "recommendation_enabled" in st_raw else rec_default
    if lifecycle_status in INACTIVE_LIFECYCLE_STATUSES or is_legacy or ver_status_clean != "VERIFIED":
        rec_enabled = False

    status = {
        **st_raw,
        "active": active_flag,
        "legacy": is_legacy,
        "recommendation_enabled": rec_enabled,
        "lifecycle_status": lifecycle_status,
        "superseded_by": st_raw.get("superseded_by") if "superseded_by" in st_raw else raw.get("superseded_by"),
        "closed_date": st_raw.get("closed_date") if "closed_date" in st_raw else raw.get("closed_date"),
        "effective_date": st_raw.get("effective_date") if "effective_date" in st_raw else raw.get("effective_date"),
        "transition_note": st_raw.get("transition_note") if "transition_note" in st_raw else raw.get("transition_note"),
    }

    recommendation = {
        "recommendable": bool(rec_meta_raw.get("recommendable")) if "recommendable" in rec_meta_raw else rec_enabled,
        "suitable_goals": list(rec_meta_raw.get("suitable_goals") or raw.get("goals") or []),
        "not_suitable_for": list(rec_meta_raw.get("not_suitable_for") or []),
    }
    if not rec_enabled:
        recommendation["recommendable"] = False

    search_raw = copy.deepcopy(raw.get("search")) if isinstance(raw.get("search"), dict) else {}
    search = {
        "keywords": list(search_raw.get("keywords") or raw.get("tags") or []),
    }

    # Stage 1B additive fields
    required_documents = _normalize_documents(raw.get("required_documents") or raw.get("documents_required"))
    application_url = _normalize_optional_url(raw.get("application_url"))

    freshness = None
    if isinstance(raw.get("freshness"), dict):
        f_raw = raw["freshness"]
        freshness = {
            "last_checked_at": f_raw.get("last_checked_at"),
            "last_verified_at": f_raw.get("last_verified_at"),
            "check_status": f_raw.get("check_status"),
            "stale_after_days": f_raw.get("stale_after_days"),
            "needs_human_review": f_raw.get("needs_human_review"),
            "review_reason": f_raw.get("review_reason"),
        }

    result: Dict[str, Any] = {
        "scheme_id": scheme_id,
        "name": name_norm,
        "short_name": (str(raw["short_name"]).strip() if raw.get("short_name") else None),
        "ownership": ownership,
        "category": category,
        "sub_category": sub_category,
        "scheme_type": raw.get("scheme_type") or category,
        "target_groups": list(raw.get("target_groups") or raw.get("target_users") or []),
        "goals": list(raw.get("goals") or []),
        "eligibility": eligibility,
        "financial": financial,
        "benefits": benefits,
        "liquidity": liquidity,
        "recommendation": recommendation,
        "verification": verification,
        "search": search,
        "status": status,
        "required_documents": required_documents,
        "application_url": application_url,
    }
    if freshness is not None:
        result["freshness"] = freshness
    if raw.get("life_stages"):
        result["life_stages"] = list(raw["life_stages"])
    if raw.get("tags"):
        result["tags"] = list(raw["tags"])

    return result
