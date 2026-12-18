import re
from fastapi import APIRouter, HTTPException, Query
from typing import List, Optional, Dict, Any
from app.database import get_schemes_collection
from app.schemas import SchemeSchema
from app.services.scheme_search import search_schemes
from app.services.serialization import sanitize_mongo_value
from app.services.translation_service import (
    SUPPORTED_TRANSLATION_LANGUAGES, get_cached_translation, translate_content,
)

router = APIRouter(prefix="/schemes", tags=["Schemes & Catalog"])

MASTER_CATEGORIES = [
    {"id": "ALL", "num": "00", "name": "All Schemes", "description": "Complete verified Indian sovereign schemes catalogue"},
    {"id": "SAVINGS", "num": "01", "name": "Savings & Investment", "description": "Sovereign fixed deposits, certificates, and growth accounts"},
    {"id": "PENSION", "num": "02", "name": "Pension & Retirement", "description": "Guaranteed lifelong regular income post age 60"},
    {"id": "INSURANCE", "num": "03", "name": "Protection & Insurance", "description": "Statutory term, life, and accident coverage backed by LIC & GOI"},
    {"id": "EDUCATION", "num": "04", "name": "Education & Scholarships", "description": "Child education corpus and central sector scholarships"},
    {"id": "WOMEN", "num": "05", "name": "Women & Girls", "description": "Tailored savings, maternal grants, and female empowerment programs"},
    {"id": "AGRICULTURE", "num": "06", "name": "Farmers & Agriculture", "description": "Direct income support, crop insurance, and Kisan credit"},
    {"id": "HEALTH", "num": "07", "name": "Healthcare & Wellness", "description": "Sovereign health assurance and affordable medical coverage"},
    {"id": "HOUSING", "num": "08", "name": "Housing & Urban Development", "description": "Interest subsidies and pucca house ownership schemes"},
    {"id": "BUSINESS", "num": "09", "name": "Business & MSME", "description": "Collateral-free credit and micro-enterprise development"},
    {"id": "SOCIAL_SECURITY", "num": "10", "name": "Social Security", "description": "Old age, disability, and unorganised sector safety nets"},
    {"id": "EMPLOYMENT", "num": "11", "name": "Employment & Skills", "description": "Skill certification, apprenticeship, and rural livelihoods"},
    {"id": "FINANCIAL_INCLUSION", "num": "12", "name": "Financial Inclusion", "description": "Basic banking, RuPay cards, and digital security for all"}
]


def _normalized_verification_status(scheme: Dict[str, Any]) -> str:
    """Return a conservative status; missing verification evidence is not verified."""
    verification = scheme.get("verification")
    verification = verification if isinstance(verification, dict) else {}
    raw_status = scheme.get("verification_status") or verification.get("status") or "review_required"
    return str(raw_status).strip().lower() or "review_required"


def _localized_scheme_fields(scheme: Dict[str, Any], language: str, *, generate_missing: bool) -> Dict[str, Any]:
    """Resolve display fields without modifying the approved scheme catalog."""
    name_obj = scheme.get("name", {})
    name_obj = name_obj if isinstance(name_obj, dict) else {"en": str(name_obj)}
    scheme_id = str(scheme.get("scheme_id") or scheme.get("id") or "unknown")
    name_en = str(name_obj.get("en") or "")
    description_en = str(
        scheme.get("description")
        or (scheme.get("benefits") or {}).get("summary")
        or scheme.get("short_description")
        or f"Government of India verified {scheme.get('category')} scheme."
    )
    name_result = {"text": name_en, "status": "source", "review_required": False}
    description_result = {"text": description_en, "status": "source", "review_required": False}

    if language != "en":
        curated_name = name_obj.get(language)
        if curated_name:
            name_result = {"text": str(curated_name), "status": "curated", "review_required": False}
        else:
            cached_name = get_cached_translation(
                name_en, target_language=language, content_type="scheme",
                content_id=scheme_id, field_name="name",
            )
            if cached_name:
                name_result = cached_name
            elif generate_missing and name_en:
                try:
                    name_result = translate_content(
                        name_en, target_language=language, content_type="scheme",
                        content_id=scheme_id, field_name="name", sensitive=True,
                    )
                except Exception:
                    pass

        cached_description = get_cached_translation(
            description_en, target_language=language, content_type="scheme",
            content_id=scheme_id, field_name="description",
        )
        if cached_description:
            description_result = cached_description
        elif generate_missing and description_en:
            try:
                description_result = translate_content(
                    description_en, target_language=language, content_type="scheme",
                    content_id=scheme_id, field_name="description", sensitive=True,
                )
            except Exception:
                pass

    return {
        "name": name_result["text"] or name_en,
        "description": description_result["text"] or description_en,
        "translation_status": {
            "name": name_result.get("status", "source"),
            "description": description_result.get("status", "source"),
            "review_required": bool(name_result.get("review_required") or description_result.get("review_required")),
        },
    }


@router.get("", response_model=List[Dict[str, Any]])
def get_all_schemes(
    category: Optional[str] = Query(None, description="Filter by category (SAVINGS, PENSION, INSURANCE, etc.)"),
    search: Optional[str] = Query(None, description="Search query across name, description, benefits, keywords"),
    goal: Optional[str] = Query(None, description="Filter by goal"),
    state: Optional[str] = Query(None, description="Filter by canonical State, UT, or All India"),
    level: Optional[str] = Query(None, description="Filter by jurisdiction level: central, state, ut"),
    state_only: bool = Query(False, description="When true, exclude Central schemes (return State/UT-specific schemes only)"),
    verified: Optional[bool] = Query(None, description="Filter by verification status"),
    active_only: bool = Query(True, description="Filter for currently active applicable schemes"),
    include_legacy: bool = Query(False, description="Include historical closed/superseded schemes with lifecycle notices"),
    compact: bool = Query(False, description="Omit duplicate raw scheme doc from list response for faster catalog loads"),
    page: int = Query(1, ge=1),
    limit: int = Query(300, ge=1, le=1000),
    language: str = "en"
):
    language = language.lower().strip()
    if language not in SUPPORTED_TRANSLATION_LANGUAGES:
        raise HTTPException(status_code=400, detail="Unsupported language; expected en, hi, mr, bn, or te.")
    if level and level.strip().lower() not in {"all", "central", "state", "ut"}:
        raise HTTPException(status_code=400, detail="Invalid level; expected one of central, state, ut.")

    results, _ = search_schemes(
        category=category,
        search=search,
        goal=goal,
        state=state,
        level=level,
        state_only=state_only,
        verified=verified,
        active_only=active_only,
        include_legacy=include_legacy,
        page=page,
        page_size=limit
    )

    # Standardize output for frontend consumption
    clean_list = []
    for s in results:
        name_obj = s.get("name", {})
        name_en = name_obj.get("en", str(name_obj)) if isinstance(name_obj, dict) else str(name_obj)
        name_hi = name_obj.get("hi") if isinstance(name_obj, dict) else None
        
        fin = s.get("financial", {}) if isinstance(s.get("financial"), dict) else {}
        ben = s.get("benefits", {}) if isinstance(s.get("benefits"), dict) else {}
        ver = s.get("verification", {}) if isinstance(s.get("verification"), dict) else {}
        ownership = s.get("ownership", {}) if isinstance(s.get("ownership"), dict) else {}
        elig = s.get("eligibility", {}) if isinstance(s.get("eligibility"), dict) else {}

        desc = s.get("description") or ben.get("summary") or s.get("short_description") or f"Government of India verified {s.get('category')} scheme."
        localized = _localized_scheme_fields(s, language, generate_missing=False)
        authority_val = ownership.get("authority") or s.get("authority") or ownership.get("ministry") or "Government of India"
        raw_url = str(s.get("official_url") or ver.get("official_url") or "https://india.gov.in")
        if "wcd.nic.in/bbbp-schemes" in raw_url:
            official_url_val = "https://wcd.nic.in"
        elif "pmkmy.gov.in/schemes" in raw_url:
            official_url_val = "https://pmkmy.gov.in"
        elif not raw_url.startswith("http"):
            official_url_val = f"https://{raw_url}"
        else:
            official_url_val = raw_url

        last_verified_val = s.get("last_verified_date") or ver.get("last_verified")
        status_obj = s.get("status", {}) if isinstance(s.get("status"), dict) else {}
        ver_status_raw = _normalized_verification_status(s)
        is_verified_bool = ver_status_raw == "verified"
        image_val = s.get("image")

        interest_display = fin.get("interest_rate") or ben.get("amount") or ben.get("interest_rate") or (f"₹{ben.get('monthly_pension_after_60'):,}/mo Pension" if ben.get("monthly_pension_after_60") else None) or "Statutory Defined Benefit"

        entry = {
            "scheme_id": s.get("scheme_id", s.get("id")),
            "id": s.get("scheme_id", s.get("id")),
            "name": localized["name"],
            "name_en": name_en,
            "name_hi": name_hi,
            "display_name": localized["name"],
            "display_language": language,
            "translation_status": localized["translation_status"],
            "short_name": s.get("short_name") or name_en,
            "category": s.get("category"),
            "sub_category": s.get("sub_category"),
            "scheme_type": s.get("scheme_type"),
            "description": localized["description"],
            "description_en": desc,
            "short_description": localized["description"],
            "full_description": localized["description"],
            "target_users": s.get("target_users") or s.get("target_groups") or s.get("life_stages", []),
            "target_groups": s.get("target_groups") or s.get("target_users", []),
            "life_stages": s.get("life_stages", []),
            "goals": s.get("goals", []),
            "tags": s.get("tags", []),
            "keywords": (s.get("search") or {}).get("keywords") or s.get("keywords", []),
            "authority": authority_val,
            "ministry": ownership.get("ministry") or authority_val,
            "department": ownership.get("department"),
            "state": ownership.get("state"),
            "level": ownership.get("level"),
            "official_url": official_url_val,
            "officialSourceUrl": official_url_val,
            "application_url": s.get("application_url") or None,
            "required_documents": s.get("required_documents") or [],
            "freshness": s.get("freshness"),
            "verified": is_verified_bool,
            "verification_status": ver_status_raw,
            "verification_note": ver.get("verification_note"),
            "last_verified_date": last_verified_val,
            "lastVerifiedDate": last_verified_val,
            "active": status_obj.get("active", True),
            "legacy": status_obj.get("legacy", False),
            "recommendation_enabled": status_obj.get("recommendation_enabled", True),
            "lifecycle_status": status_obj.get("lifecycle_status", "legacy" if status_obj.get("legacy") else "active"),
            "superseded_by": status_obj.get("superseded_by"),
            "closed_date": status_obj.get("closed_date"),
            "transition_note": status_obj.get("transition_note"),
            "image": image_val,
            "benefits": {
                "type": ben.get("type", "Statutory Benefit"),
                "summary": ben.get("summary") or desc,
                "interest_rate": interest_display,
                "amount": ben.get("amount") or interest_display,
                "tax_benefit": ben.get("tax_benefit") or s.get("tax_treatment")
            },
            "financial": {
                "contribution_required": fin.get("contribution_required", False),
                "loan": fin.get("loan", False),
                "pension": fin.get("pension", False),
                "insurance": fin.get("insurance", False),
                "minimum_contribution": fin.get("minimum_contribution") or 0,
                "maximum_contribution": fin.get("maximum_contribution"),
                "contribution_frequency": fin.get("contribution_frequency"),
                "lock_in": str(s.get("lock_in") or fin.get("lock_in") or "None"),
                "lock_in_years": fin.get("lock_in_years") or 0,
                "maturity": fin.get("maturity"),
                "tax_treatment": str(s.get("tax_treatment") or ben.get("tax_benefit") or "Statutory Provisions")
            },
            "eligibility": elig,
            "liquidity": s.get("liquidity") or {"level": "medium", "withdrawal_rules": str(s.get("withdrawal_rules") or "")},
        }
        if not compact:
            entry["raw"] = s
        clean_list.append(sanitize_mongo_value(entry))

    return clean_list


@router.get("/categories")
def get_categories():
    """
    Returns dynamically computed category metadata with scheme counts from the master database.
    """
    col = get_schemes_collection()
    categories_with_counts = []
    
    from app.services.scheme_search import CATEGORY_ALIASES

    for cat in MASTER_CATEGORIES:
        if cat["id"] == "ALL":
            count = col.count_documents({
                "$and": [
                    {"$or": [{"status.active": True}, {"active": True}]},
                    {"status.legacy": {"$ne": True}}
                ]
            })
        else:
            matching_cats = CATEGORY_ALIASES.get(cat["id"], [cat["id"]])
            cat_clauses = [{"category": {"$regex": f"^{re.escape(c)}$", "$options": "i"}} for c in matching_cats]
            count = col.count_documents({
                "$and": [
                    {"$or": [{"status.active": True}, {"active": True}]},
                    {"status.legacy": {"$ne": True}},
                    {"$or": cat_clauses}
                ]
            })
        categories_with_counts.append({
            **cat,
            "count": count
        })

    return categories_with_counts


@router.get("/count")
def get_schemes_count():
    """
    Returns separated catalog metrics: total, active applicable, historical/legacy,
    recommendation-eligible, verified, and review-required counts.
    """
    col = get_schemes_collection()
    all_docs = list(col.find({}))
    total = len(all_docs)
    active = sum(1 for d in all_docs if (d.get("status", {}).get("active", d.get("active", True)) and not d.get("status", {}).get("legacy", False)))
    legacy = sum(1 for d in all_docs if d.get("status", {}).get("legacy", False))
    verified = sum(1 for d in all_docs if str((d.get("verification") or {}).get("status") or d.get("verification_status") or "").upper() == "VERIFIED")
    review_required = sum(1 for d in all_docs if str((d.get("verification") or {}).get("status") or d.get("verification_status") or "").upper() == "REVIEW_REQUIRED")
    rec_eligible = sum(
        1 for d in all_docs
        if (d.get("status", {}).get("active", d.get("active", True))
            and not d.get("status", {}).get("legacy", False)
            and d.get("status", {}).get("recommendation_enabled", True)
            and str((d.get("verification") or {}).get("status") or d.get("verification_status") or "").upper() == "VERIFIED")
    )
    return {
        "count": active,
        "total": total,
        "total_schemes": total,
        "active": active,
        "active_schemes": active,
        "legacy_schemes": legacy,
        "recommendation_eligible_schemes": rec_eligible,
        "verified": verified,
        "verified_schemes": verified,
        "review_required_schemes": review_required,
    }


@router.get("/stats")
def get_schemes_stats():
    """
    Returns master database catalog statistics with dynamic lifecycle breakdown.
    """
    col = get_schemes_collection()
    all_docs = list(col.find({}))
    total = len(all_docs)
    active = sum(1 for d in all_docs if (d.get("status", {}).get("active", d.get("active", True)) and not d.get("status", {}).get("legacy", False)))
    legacy = sum(1 for d in all_docs if d.get("status", {}).get("legacy", False))
    verified = sum(1 for d in all_docs if str((d.get("verification") or {}).get("status") or d.get("verification_status") or "").upper() == "VERIFIED")
    review_required = sum(1 for d in all_docs if str((d.get("verification") or {}).get("status") or d.get("verification_status") or "").upper() == "REVIEW_REQUIRED")
    rec_eligible = sum(
        1 for d in all_docs
        if (d.get("status", {}).get("active", d.get("active", True))
            and not d.get("status", {}).get("legacy", False)
            and d.get("status", {}).get("recommendation_enabled", True)
            and str((d.get("verification") or {}).get("status") or d.get("verification_status") or "").upper() == "VERIFIED")
    )
    try:
        categories = col.distinct("category")
    except Exception:
        categories = [c["id"] for c in MASTER_CATEGORIES if c["id"] != "ALL"]

    dates = [str((d.get("verification") or {}).get("last_verified") or "") for d in all_docs if (d.get("verification") or {}).get("last_verified")]
    latest_audit = max(dates) if dates else None

    return {
        "total_schemes": total,
        "active_schemes": active,
        "total_active_schemes": active,
        "legacy_schemes": legacy,
        "recommendation_eligible_schemes": rec_eligible,
        "verified_schemes": verified,
        "total_verified_schemes": verified,
        "review_required_schemes": review_required,
        "categories_count": len(categories),
        "categories": categories,
        "master_categories": MASTER_CATEGORIES,
        "last_updated": latest_audit
    }


@router.get("/{scheme_id}")
def get_scheme_by_id(
    scheme_id: str,
    language: str = "en",
):
    language = language.lower().strip()
    if language not in SUPPORTED_TRANSLATION_LANGUAGES:
        raise HTTPException(status_code=400, detail="Unsupported language; expected en, hi, mr, bn, or te.")
    col = get_schemes_collection()
    s = col.find_one({"$or": [{"scheme_id": scheme_id}, {"id": scheme_id}, {"short_name": scheme_id}]})
    if not s:
        raise HTTPException(status_code=404, detail=f"Scheme '{scheme_id}' not found in master database.")

    name_obj = s.get("name", {})
    name_en = name_obj.get("en", str(name_obj)) if isinstance(name_obj, dict) else str(name_obj)
    name_hi = name_obj.get("hi") if isinstance(name_obj, dict) else None

    fin = s.get("financial", {}) if isinstance(s.get("financial"), dict) else {}
    ben = s.get("benefits", {}) if isinstance(s.get("benefits"), dict) else {}
    ver = s.get("verification", {}) if isinstance(s.get("verification"), dict) else {}
    ownership = s.get("ownership", {}) if isinstance(s.get("ownership"), dict) else {}
    elig = s.get("eligibility", {}) if isinstance(s.get("eligibility"), dict) else {}

    desc = s.get("description") or ben.get("summary") or s.get("short_description") or f"Government of India verified {s.get('category')} scheme."
    localized = _localized_scheme_fields(s, language, generate_missing=False)
    authority_val = s.get("authority") or ver.get("source_authority") or ownership.get("ministry") or "Government of India"
    official_url_val = s.get("official_url") or ver.get("official_url") or "https://india.gov.in"
    last_verified_val = s.get("last_verified_date") or ver.get("last_verified")
    status_obj = s.get("status", {}) if isinstance(s.get("status"), dict) else {}
    ver_status_raw = _normalized_verification_status(s)
    is_verified_bool = ver_status_raw == "verified"
    image_val = s.get("image")

    interest_display = fin.get("interest_rate") or ben.get("amount") or ben.get("interest_rate") or (f"₹{ben.get('monthly_pension_after_60'):,}/mo Pension" if ben.get("monthly_pension_after_60") else None) or "Statutory Defined Benefit"

    return sanitize_mongo_value({
        "scheme_id": s.get("scheme_id", s.get("id")),
        "id": s.get("scheme_id", s.get("id")),
        "name": localized["name"],
        "name_en": name_en,
        "name_hi": name_hi,
        "display_name": localized["name"],
        "display_language": language,
        "translation_status": localized["translation_status"],
        "short_name": s.get("short_name") or name_en,
        "category": s.get("category"),
        "sub_category": s.get("sub_category"),
        "scheme_type": s.get("scheme_type"),
        "description": localized["description"],
        "description_en": desc,
        "short_description": localized["description"],
        "full_description": localized["description"],
        "target_users": s.get("target_users") or s.get("target_groups") or s.get("life_stages", []),
        "target_groups": s.get("target_groups") or s.get("target_users", []),
        "life_stages": s.get("life_stages", []),
        "goals": s.get("goals", []),
        "tags": s.get("tags", []),
        "keywords": (s.get("search") or {}).get("keywords") or s.get("keywords", []),
        "authority": authority_val,
        "ministry": ownership.get("ministry") or authority_val,
        "department": ownership.get("department"),
        "state": ownership.get("state"),
        "level": ownership.get("level"),
        "official_url": official_url_val,
        "officialSourceUrl": official_url_val,
        "application_url": s.get("application_url"),
        "required_documents": s.get("required_documents") or [],
        "freshness": s.get("freshness"),
        "verified": is_verified_bool,
        "verification_status": ver_status_raw,
        "verification_note": ver.get("verification_note"),
        "last_verified_date": last_verified_val,
        "lastVerifiedDate": last_verified_val,
        "active": status_obj.get("active", True),
        "legacy": status_obj.get("legacy", False),
        "recommendation_enabled": status_obj.get("recommendation_enabled", True),
        "lifecycle_status": status_obj.get("lifecycle_status", "legacy" if status_obj.get("legacy") else "active"),
        "superseded_by": status_obj.get("superseded_by"),
        "closed_date": status_obj.get("closed_date"),
        "transition_note": status_obj.get("transition_note"),
        "image": image_val,
        "benefits": {
            "type": ben.get("type", "Statutory Benefit"),
            "summary": ben.get("summary") or desc,
            "interest_rate": interest_display,
            "amount": ben.get("amount") or interest_display,
            "tax_benefit": ben.get("tax_benefit") or s.get("tax_treatment")
        },
        "financial": {
            "contribution_required": fin.get("contribution_required", False),
            "loan": fin.get("loan", False),
            "pension": fin.get("pension", False),
            "insurance": fin.get("insurance", False),
            "minimum_contribution": fin.get("minimum_contribution") or 0,
            "maximum_contribution": fin.get("maximum_contribution"),
            "contribution_frequency": fin.get("contribution_frequency"),
            "lock_in": str(s.get("lock_in") or fin.get("lock_in") or "None"),
            "lock_in_years": fin.get("lock_in_years") or 0,
            "maturity": fin.get("maturity"),
            "tax_treatment": str(s.get("tax_treatment") or ben.get("tax_benefit") or "Statutory Provisions")
        },
        "eligibility": elig,
        "liquidity": s.get("liquidity") or {"level": "medium", "withdrawal_rules": str(s.get("withdrawal_rules") or "")},
        "raw": s
    })
