import re
from typing import Dict, Any, List, Optional
from fastapi import APIRouter, HTTPException, Query, Body, status
from pydantic import BaseModel, Field

from app.database import get_free_benefits_collection
from app.services.translation_service import (
    SUPPORTED_TRANSLATION_LANGUAGES,
    get_cached_translation,
    translate_content,
)
from app.free_benefits_engine import (
    FreeBenefitUserProfile,
    FreeBenefitEvaluationResult,
    evaluate_single_free_benefit,
    evaluate_all_free_benefits
)

router = APIRouter(prefix="/free-benefits", tags=["Free Benefits & Assistance"])


class FreeBenefitsEvaluationRequest(BaseModel):
    benefit_id: Optional[str] = None
    profile: FreeBenefitUserProfile


class FreeBenefitsEvaluationResponse(BaseModel):
    status: str  # SUCCESS | NO_APPLICABLE_BENEFIT | ERROR
    total_evaluated: int
    eligible_count: int
    additional_info_required_count: int
    results: List[FreeBenefitEvaluationResult]


def serialize_doc(doc: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    if not doc or not isinstance(doc, dict):
        return doc
    clean = dict(doc)
    if "_id" in clean:
        clean["_id"] = str(clean["_id"])
    return clean


def _extract_canonical_benefit_jurisdictions(doc: Dict[str, Any]):
    """Resolve canonical state/UT and All India applicability conservatively without guessing."""
    from app.services.jurisdictions import normalize_jurisdiction

    canonical_states = set()
    is_all_india = False

    def _add(raw_val: Any):
        nonlocal is_all_india
        if not isinstance(raw_val, str) or not raw_val.strip():
            return
        canon = normalize_jurisdiction(raw_val.strip())
        if not canon:
            return
        if canon == "All India":
            is_all_india = True
        else:
            canonical_states.add(canon)

    _add(doc.get("state"))
    allowed = (doc.get("structured_eligibility") or {}).get("allowed_states")
    if isinstance(allowed, list):
        for st in allowed:
            _add(st)

    return is_all_india, canonical_states


def _benefit_matches_state(doc: Dict[str, Any], target_state: str) -> bool:
    """Include All India / Central benefits plus benefits matching the selected canonical State/UT."""
    from app.services.jurisdictions import normalize_jurisdiction

    canon_target = normalize_jurisdiction(target_state.strip())
    if not canon_target:
        # Unknown or ambiguous jurisdiction filter must not expose state-specific benefits arbitrarily
        return False

    is_all_india, canonical_states = _extract_canonical_benefit_jurisdictions(doc)
    if canon_target == "All India":
        return is_all_india
    return is_all_india or (canon_target in canonical_states)


def _benefit_matches_query(doc: Dict[str, Any], raw_q: str) -> bool:
    """Token-aware keyword search with canonical state/UT alias awareness."""
    from app.services.jurisdictions import normalize_jurisdiction

    trimmed = raw_q.strip()
    if not trimmed:
        return True
    tokens = [tok for tok in re.split(r"[\s\-_/]+", trimmed.lower()) if tok]
    if not tokens:
        return True

    allowed = (doc.get("structured_eligibility") or {}).get("allowed_states")
    allowed_str = " ".join(str(x) for x in allowed) if isinstance(allowed, list) else ""
    searchable = " ".join([
        str(doc.get("name", "")),
        str(doc.get("benefit", "")),
        str(doc.get("eligibility_text", "")),
        str(doc.get("state", "")),
        allowed_str,
        str(doc.get("category", "")),
        str(doc.get("benefit_type", "")),
        str(doc.get("benefit_id", ""))
    ]).lower()

    if all(tok in searchable for tok in tokens):
        return True

    q_juris = normalize_jurisdiction(trimmed)
    if q_juris and q_juris != "All India":
        _, canonical_states = _extract_canonical_benefit_jurisdictions(doc)
        return q_juris in canonical_states

    return False


def _normalize_free_benefit_language(language: str) -> str:
    normalized = (language or "en").strip().lower()
    if normalized not in SUPPORTED_TRANSLATION_LANGUAGES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported language. Supported languages: {', '.join(sorted(SUPPORTED_TRANSLATION_LANGUAGES))}",
        )
    return normalized


def _localized_free_benefit_fields(
    benefit: Dict[str, Any],
    language: str,
    *,
    generate_missing: bool,
) -> Dict[str, Any]:
    """Localize descriptive text without changing benefit rules or source data."""
    result = dict(benefit)

    if language == "en":
        return result

    benefit_id = str(benefit.get("benefit_id") or "")
    text_fields = ("name", "benefit", "eligibility_text", "application_steps")
    field_status = {}
    review_required = False

    source_fallback = False

    for field_name in text_fields:
        original = benefit.get(field_name)
        if not isinstance(original, str) or not original.strip():
            continue

        # Always retain the authoritative source text as the safe fallback.
        field_status[field_name] = "source"
        translation = None
        try:
            translation = get_cached_translation(
                original,
                target_language=language,
                content_type="free_benefit",
                content_id=benefit_id,
                field_name=field_name,
            )

            if translation is None and generate_missing:
                translation = translate_content(
                    original,
                    target_language=language,
                    content_type="free_benefit",
                    content_id=benefit_id,
                    field_name=field_name,
                    sensitive=True,
                )
        except Exception:
            # Translation is optional; an unavailable provider/cache must never
            # prevent a user from reading the verified source-language benefit.
            translation = None

        translated_text = (
            translation.get("text") if isinstance(translation, dict) else None
        )
        if isinstance(translated_text, str) and translated_text.strip():
            result[field_name] = translated_text.strip()
            field_status[field_name] = translation.get(
                "status", "generated_unreviewed"
            )
            review_required = review_required or (
                translation.get("review_required") is True
                or field_status[field_name] == "generated_unreviewed"
            )
        else:
            result[field_name] = original
            source_fallback = True

    result["display_language"] = language
    result["translation_status"] = {
        "fields": field_status,
        "review_required": review_required,
        "source_fallback": source_fallback,
    }
    return result


@router.get("", response_model=List[Dict[str, Any]], summary="List & filter Free Benefits & Assistance")
def list_free_benefits(
    state: Optional[str] = Query(None, description="Filter by State or 'All India'"),
    level: Optional[str] = Query(None, description="Filter by level: central, state, ut"),
    category: Optional[str] = Query(None, description="Filter by category: food, education, skill_employment"),
    benefit_type: Optional[str] = Query(None, description="Filter by benefit_type"),
    status: Optional[str] = Query(None, description="Filter by status, e.g. active_listed, discontinued"),
    include_discontinued: bool = Query(False, description="Include historical discontinued benefits with warnings"),
    q: Optional[str] = Query(None, description="Search query"),
    language: str = "en"
):
    """
    Returns free benefits matching specified filter parameters.
    By default returns active_listed programs; pass include_discontinued=true or status=discontinued for historical records.
    """
    language = _normalize_free_benefit_language(language)
    col = get_free_benefits_collection()
    query: Dict[str, Any] = {}

    if isinstance(level, str) and level.strip() and level.strip().lower() != "all":
        query["level"] = {"$regex": f"^{re.escape(level.strip())}$", "$options": "i"}

    if isinstance(category, str) and category.strip() and category.strip().lower() != "all":
        query["category"] = {"$regex": f"^{re.escape(category.strip())}$", "$options": "i"}

    if isinstance(benefit_type, str) and benefit_type.strip() and benefit_type.strip().lower() != "all":
        query["benefit_type"] = {"$regex": f"^{re.escape(benefit_type.strip())}$", "$options": "i"}

    if isinstance(status, str) and status.strip() and status.strip().lower() != "all":
        query["status"] = status.strip()
    elif not (isinstance(include_discontinued, bool) and include_discontinued):
        query["status"] = "active_listed"

    raw_docs = list(col.find(query))
    docs = [serialize_doc(d) for d in raw_docs if d]

    if isinstance(state, str) and state.strip() and state.strip().lower() != "all":
        docs = [d for d in docs if _benefit_matches_state(d, state)]
        from app.services.jurisdictions import normalize_jurisdiction
        canon_target = normalize_jurisdiction(state.strip())
        if canon_target and canon_target != "All India":
            docs.sort(
                key=lambda d: 0 if canon_target in _extract_canonical_benefit_jurisdictions(d)[1] else 1
            )

    # Search keyword filtering if query is provided
    if isinstance(q, str) and q.strip():
        docs = [d for d in docs if _benefit_matches_query(d, q)]

    if language != "en":
        docs = [
            _localized_free_benefit_fields(
                doc, language, generate_missing=False
            )
            for doc in docs
        ]

    return docs


@router.get("/stats", summary="Get Free Benefits catalog metrics")
def get_free_benefits_stats():
    col = get_free_benefits_collection()
    docs = list(col.find({}))
    total = len(docs)
    active = sum(1 for d in docs if d.get("status") == "active_listed")
    discontinued = sum(1 for d in docs if d.get("status") == "discontinued")
    return {
        "total_catalog": total,
        "active_listed": active,
        "discontinued": discontinued,
        "recommendation_eligible": active,
    }


@router.get("/latest", response_model=List[Dict[str, Any]], summary="Get latest active Free Benefits for homepage updates")
def get_latest_free_benefits(
    limit: int = Query(4, ge=1, le=10, description="Max items to return")
):
    """
    Returns recently verified, active listed Free Benefits for the homepage news/update module.
    """
    col = get_free_benefits_collection()
    raw_docs = list(col.find({"status": "active_listed"}))
    docs = [serialize_doc(d) for d in raw_docs if d]
    # Sort by last_verified descending if available
    sorted_docs = sorted(docs, key=lambda x: str(x.get("last_verified", "")), reverse=True)
    return sorted_docs[:limit]


@router.get("/{benefit_id}", response_model=Dict[str, Any], summary="Get Free Benefit details by ID")
def get_free_benefit_by_id(
    benefit_id: str,
    language: str = "en",
):
    """
    Returns full record for a verified Free Benefit.
    """
    language = _normalize_free_benefit_language(language)
    col = get_free_benefits_collection()
    doc = col.find_one({"benefit_id": benefit_id}) or col.find_one({"benefit_id": benefit_id.upper()})
    if not doc:
        # Try case-insensitive scan
        for item in col.find({}):
            if str(item.get("benefit_id", "")).lower() == benefit_id.lower():
                serialized = serialize_doc(item)
                return _localized_free_benefit_fields(
                    serialized, language, generate_missing=True
                )
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Free Benefit with ID '{benefit_id}' was not found in verified database."
        )
    serialized = serialize_doc(doc)
    return _localized_free_benefit_fields(
        serialized, language, generate_missing=True
    )


@router.post("/evaluate", response_model=FreeBenefitsEvaluationResponse, summary="Deterministically evaluate Free Benefits eligibility")
def evaluate_free_benefits(
    payload: FreeBenefitsEvaluationRequest = Body(...)
):
    """
    Runs deterministic Free Benefits Eligibility Engine against verified rules.
    Returns ELIGIBLE, INELIGIBLE, or ADDITIONAL_INFORMATION_REQUIRED without guessing.
    """
    col = get_free_benefits_collection()
    
    if payload.benefit_id:
        target_doc = col.find_one({"benefit_id": payload.benefit_id}) or col.find_one({"benefit_id": payload.benefit_id.upper()})
        if not target_doc:
            # Try case-insensitive scan
            for item in col.find({}):
                if str(item.get("benefit_id", "")).lower() == payload.benefit_id.lower():
                    target_doc = item
                    break
        if not target_doc:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Benefit with ID '{payload.benefit_id}' does not exist."
            )
        res = evaluate_single_free_benefit(target_doc, payload.profile)
        return FreeBenefitsEvaluationResponse(
            status="SUCCESS",
            total_evaluated=1,
            eligible_count=1 if res.status == "ELIGIBLE" else 0,
            additional_info_required_count=1 if res.status == "ADDITIONAL_INFORMATION_REQUIRED" else 0,
            results=[res]
        )

    # Evaluate across active benefits in the database
    all_docs = list(col.find({"status": "active_listed"}))
    results = evaluate_all_free_benefits(all_docs, payload.profile)

    eligible_count = sum(1 for r in results if r.status == "ELIGIBLE")
    additional_count = sum(1 for r in results if r.status == "ADDITIONAL_INFORMATION_REQUIRED")

    final_status = "SUCCESS" if (eligible_count > 0 or additional_count > 0) else "NO_APPLICABLE_BENEFIT"

    return FreeBenefitsEvaluationResponse(
        status=final_status,
        total_evaluated=len(results),
        eligible_count=eligible_count,
        additional_info_required_count=additional_count,
        results=results
    )
