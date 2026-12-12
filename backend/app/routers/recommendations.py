import uuid
from datetime import datetime
from fastapi import APIRouter, HTTPException
from typing import List, Optional, Dict, Any
from app.database import get_schemes_collection, get_logs_collection
from app.schemas import (
    RecommendationRequest, RecommendationResponse,
    UserProfile, UserGoal, UserPreferences, ScoredScheme
)
from app.engine import (
    evaluate_scheme_fit,
    score_scheme_relevance,
    build_key_eligibility_conditions,
    classify_operational_status,
    classify_product_type,
)
from app.services.jurisdictions import normalize_jurisdiction
from app.services.serialization import sanitize_mongo_doc, sanitize_mongo_value

router = APIRouter(prefix="/recommendations", tags=["Recommendations & Fit-Score"])


def _sanitize_scored_scheme(scored: ScoredScheme) -> ScoredScheme:
    return scored.model_copy(
        update={
            "name": sanitize_mongo_value(scored.name),
            "ownership": sanitize_mongo_value(scored.ownership),
            "eligibility_summary": sanitize_mongo_value(scored.eligibility_summary),
            "verified_source": sanitize_mongo_value(scored.verified_source),
            "scheme": sanitize_mongo_doc(scored.scheme),
        }
    )


def _serialize_recommendation_card(
    scored: ScoredScheme,
    raw_scheme: Optional[Dict[str, Any]] = None,
    rel_override: Optional[Dict[str, Any]] = None,
    match_tier: str = "strong",
    missing_information: Optional[List[str]] = None,
) -> Dict[str, Any]:
    scheme_doc = sanitize_mongo_doc(raw_scheme or scored.scheme or {})
    fin = scheme_doc.get("financial", {})
    ben = scheme_doc.get("benefits", {})
    ver = scheme_doc.get("verification", {})
    ownership = scheme_doc.get("ownership", {}) or scored.ownership or {}
    freshness = scheme_doc.get("freshness", {})

    name_str = scored.name.get("en") if isinstance(scored.name, dict) else str(scored.name)
    state_name = ownership.get("state")
    level_raw = str(ownership.get("level") or ("state" if state_name else "central")).lower()
    if level_raw == "ut" and state_name:
        jurisdiction_label = f"Union Territory: {state_name}"
    elif state_name:
        jurisdiction_label = f"State: {state_name}"
    else:
        jurisdiction_label = "Central Government"

    fit_val = rel_override["fit_score"] if rel_override else scored.fit_score
    goal_val = rel_override["goal_match"] if rel_override else scored.goal_match
    budget_val = rel_override["budget_match"] if rel_override else scored.budget_match
    horizon_val = rel_override["horizon_match"] if rel_override else scored.horizon_match
    liq_val = rel_override["liquidity_match"] if rel_override else scored.liquidity_match
    tax_val = rel_override["tax_match"] if rel_override else scored.tax_match
    elig_val = rel_override["eligibility_strength"] if rel_override else scored.eligibility_strength
    why_list = rel_override["why_this_fits"] if rel_override else scored.why_this_fits

    req_docs = scheme_doc.get("required_documents") or scheme_doc.get("eligibility", {}).get("documents") or []
    if not isinstance(req_docs, list):
        req_docs = [str(req_docs)]

    conditions = scored.key_eligibility_conditions or build_key_eligibility_conditions(scheme_doc)
    missing_list = missing_information if missing_information is not None else (scored.missing_information or [])
    op_info = classify_operational_status(scheme_doc)
    product_type = classify_product_type(scheme_doc)

    return sanitize_mongo_value({
        "scheme_id": scored.scheme_id,
        "id": scored.scheme_id,
        "name": name_str,
        "short_name": scored.short_name or name_str,
        "category": scored.category,
        "sub_category": scored.sub_category,
        "scheme_type": scheme_doc.get("scheme_type"),
        "product_type": product_type,
        "operational_status": op_info["operational_status"],
        "application_window_status": op_info["application_window_status"],
        "operational_label": op_info["label"],
        "source_mode": "backend_catalog",
        "fit_score": fit_val,
        "match_tier": match_tier,
        "match_label": "Strong profile match" if match_tier == "strong" else "Potential match — additional verification needed",
        "jurisdiction_level": level_raw,
        "state": state_name or "All India",
        "jurisdiction_label": jurisdiction_label,
        "short_description": ben.get("summary") or f"Government verified {scored.category} scheme.",
        "full_description": ben.get("summary"),
        "authority": ver.get("source_authority") or ownership.get("ministry") or "Government of India",
        "official_url": ver.get("official_url") or "https://india.gov.in",
        "application_url": scheme_doc.get("application_url"),
        "verification_status": ver.get("status", "VERIFIED"),
        "last_verified_date": ver.get("last_verified"),
        "freshness": freshness,
        "required_documents": req_docs,
        "key_eligibility_conditions": conditions,
        "missing_information": missing_list,
        "benefits": {
            "interest_rate": fin.get("interest_rate") or ben.get("amount") or "Statutory Defined Benefit",
            "amount": ben.get("amount"),
            "summary": ben.get("summary"),
            "tax_benefit": ben.get("tax_benefit"),
        },
        "financial": {
            "minimum_contribution": fin.get("minimum_contribution") or 0,
            "maximum_contribution": fin.get("maximum_contribution"),
            "lock_in_years": fin.get("lock_in_years") or 0,
            "tax_treatment": ben.get("tax_benefit") or "Statutory Provisions"
        },
        "eligibility": scheme_doc.get("eligibility", {}),
        "why_it_fits": " ".join(why_list) if why_list else "Matches your financial profile and statutory criteria.",
        "match_reasons": why_list,
        "breakdown": {
            "goal_score": goal_val,
            "monthly_budget_score": budget_val,
            "time_horizon_score": horizon_val,
            "liquidity_score": liq_val,
            "tax_preference_score": tax_val,
            "eligibility_score": elig_val
        }
    })


@router.post("", response_model=RecommendationResponse)
def generate_recommendations(req: RecommendationRequest):
    # Parse Profile Inputs
    if req.profile is not None:
        profile = req.profile
    else:
        profile = UserProfile(
            age=req.age,
            gender=req.gender or "all",
            state=normalize_jurisdiction(req.state) or req.state,
            residency=req.residency or "Resident Indian",
            residency_status=req.residency or "resident",
            income=req.income,
            annual_income=req.income,
            occupation=req.occupation,
            residence_type=req.residence_type,
            social_category=req.social_category,
            saving_for=req.saving_for or "self",
            has_guardian=req.has_guardian,
            child_age=req.child_age
        )

    # Parse Goal Inputs
    if req.goal is not None:
        goal = req.goal
    else:
        goal = UserGoal(
            goal=req.goal_name or "wealth",
            other_goals=req.other_goals or [],
        )

    # Parse Preferences Inputs
    if req.preferences is not None:
        preferences = req.preferences
    else:
        preferences = UserPreferences(
            monthly_budget=req.monthly_budget if req.monthly_budget is not None else 2000.0,
            horizon_years=req.horizon_years if req.horizon_years is not None else 10,
            liquidity_preference=req.liquidity_preference or "medium",
            tax_preference=req.tax_preference if req.tax_preference is not None else True
        )

    # 1. Fetch all active non-legacy schemes from the master collection
    col = get_schemes_collection()
    raw_schemes = list(col.find({
        "$and": [
            {"$or": [{"status.active": True}, {"active": True}]},
            {"status.legacy": {"$ne": True}}
        ]
    }))

    if not raw_schemes:
        raise HTTPException(
            status_code=500,
            detail="No schemes found in SANCHAY master database. Please run the seed script."
        )

    total_evaluated = len(raw_schemes)
    exact_matches: List[ScoredScheme] = []
    closest_matches: List[ScoredScheme] = []
    conditional_potential: List[tuple] = []
    rejected_schemes: List[Dict[str, Any]] = []
    review_required: List[Dict[str, Any]] = []
    goal_relevant_failed_reasons: List[str] = []

    cat_filter = (req.category_filter or "all").upper().strip()

    # 2. Evaluate all schemes deterministically
    for s in raw_schemes:
        scored = evaluate_scheme_fit(s, profile, goal, preferences)

        # Category filter check if specified
        if cat_filter != "ALL" and cat_filter != "all":
            scheme_cat = str(scored.category).upper()
            if cat_filter not in scheme_cat:
                continue

        if scored.status == "ELIGIBLE":
            if scored.match_tier == "strong":
                exact_matches.append(scored)
            else:
                closest_matches.append(scored)
        elif scored.status == "REVIEW_REQUIRED":
            rev_fields = scored.eligibility_summary.get("review_required_fields", [])
            failed_list = scored.eligibility_summary.get("failed_criteria", [])
            review_required.append({
                "scheme_id": scored.scheme_id,
                "name": scored.name,
                "category": scored.category,
                "review_required_fields": rev_fields,
                "reasons": failed_list,
            })
            # Check goal relevance for clear review & no-match diagnostics
            ver_status = str((s.get("verification") or {}).get("status", "")).upper()
            rec_enabled = (s.get("status") or {}).get(
                "recommendation_enabled",
                (s.get("recommendation") or {}).get("recommendable", True),
            )
            rel = score_scheme_relevance(s, profile, goal, preferences, scored.eligibility_summary.get("reasons", []))
            if rel["goal_match"] >= 60.0:
                goal_relevant_failed_reasons.extend(failed_list)
                if ver_status == "VERIFIED" and rec_enabled and "verification_status" not in rev_fields:
                    conditional_potential.append((rel["fit_score"], scored, s, rel))
        else:
            failed_list = scored.eligibility_summary.get("failed_criteria", [])
            rejected_schemes.append({
                "scheme_id": scored.scheme_id,
                "name": scored.name,
                "category": scored.category,
                "failed_criteria": failed_list,
            })
            rel_rejected = score_scheme_relevance(s, profile, goal, preferences, [])
            if rel_rejected["goal_match"] >= 60.0:
                goal_relevant_failed_reasons.extend(failed_list)

    # Sort eligible schemes descending by Fit Score
    exact_matches.sort(key=lambda x: (x.fit_score, x.goal_match), reverse=True)
    closest_matches.sort(key=lambda x: (x.goal_match, x.fit_score), reverse=True)
    conditional_potential.sort(key=lambda item: (item[0], item[3]["goal_match"]), reverse=True)

    # Top strong recommendations (up to 8) + potential matches (up to 5)
    top_exact = [_sanitize_scored_scheme(em) for em in exact_matches[:8]]
    top_closest = [_sanitize_scored_scheme(cm) for cm in closest_matches if cm.goal_match >= 45.0][:3]
    sanitized_rejected = sanitize_mongo_value(rejected_schemes)
    sanitized_review_required = sanitize_mongo_value(review_required)

    ui_recommendations = [
        _serialize_recommendation_card(em, match_tier="strong", missing_information=[])
        for em in top_exact
    ]

    potential_cards: List[Dict[str, Any]] = []
    seen_potential = set()
    for _score, cond_scored, raw_s, rel in conditional_potential:
        if len(potential_cards) >= 5:
            break
        seen_potential.add(cond_scored.scheme_id)
        potential_cards.append(
            _serialize_recommendation_card(
                cond_scored,
                raw_scheme=raw_s,
                rel_override=rel,
                match_tier="potential",
                missing_information=cond_scored.missing_information,
            )
        )
    for cm in top_closest:
        if len(potential_cards) >= 5:
            break
        if cm.scheme_id not in seen_potential:
            seen_potential.add(cm.scheme_id)
            p_type = classify_product_type(cm.scheme or {})
            if p_type == "government_savings":
                honest_note = "General government-backed savings option for long-term corpus planning (not a dedicated welfare grant for this goal)."
            elif p_type == "market_linked":
                honest_note = "Market-linked / sovereign bond option for long-term corpus planning (not a statutory welfare scheme)."
            elif p_type == "insurance":
                honest_note = "Insurance protection product; review policy eligibility and coverage terms separately."
            else:
                honest_note = "Partial goal/budget alignment — review official scheme conditions carefully."
            potential_cards.append(
                _serialize_recommendation_card(
                    cm,
                    match_tier="potential",
                    missing_information=[honest_note],
                )
            )

    # Generate recommendation run session ID
    recommendation_id = f"rec_{uuid.uuid4().hex[:12]}"

    # Determine recommendation type and summary
    rec_type = "exact_match" if top_exact else "no_exact_match"
    if top_exact:
        explanation = f"Found {len(top_exact)} strong verified scheme matches aligned with your profile and '{goal.goal}' goal."
    elif potential_cards:
        explanation = f"No confirmed unconditional match found for '{goal.goal}', showing {len(potential_cards)} closest alternatives or verification-needed schemes."
    else:
        explanation = f"No active verified scheme in the catalog is designated for your profile and '{goal.goal}' goal."

    dedup_goal_reasons = list(dict.fromkeys(goal_relevant_failed_reasons))
    if dedup_goal_reasons:
        all_failed_reasons = dedup_goal_reasons[:6]
    elif rec_type == "no_exact_match":
        all_failed_reasons = [
            f"No dedicated verified scheme matches the selected '{goal.goal}' goal for this beneficiary profile."
        ]
    else:
        all_failed_reasons = []

    # Persist compact audit log server-side without repeating full master scheme JSON documents
    try:
        logs_col = get_logs_collection()
        def _compact_scored_log(item):
            return {
                "scheme_id": item.scheme_id,
                "short_name": item.short_name,
                "category": item.category,
                "fit_score": item.fit_score,
                "goal_match": item.goal_match,
                "match_tier": item.match_tier,
            }

        log_entry = sanitize_mongo_value({
            "recommendation_id": recommendation_id,
            "created_at": datetime.utcnow().isoformat(),
            "profile": profile.model_dump() if hasattr(profile, "model_dump") else dict(profile),
            "goal": goal.model_dump() if hasattr(goal, "model_dump") else dict(goal),
            "preferences": preferences.model_dump() if hasattr(preferences, "model_dump") else dict(preferences),
            "exact_matches": [_compact_scored_log(em) for em in top_exact],
            "closest_matches": [_compact_scored_log(cm) for cm in top_closest],
            "rejected_count": len(sanitized_rejected),
            "review_required_count": len(sanitized_review_required),
        })
        logs_col.insert_one(log_entry)
    except Exception as e:
        print(f"Notice: Failed to log recommendation session: {e}")

    return RecommendationResponse(
        recommendation_id=recommendation_id,
        status="success",
        recommendation_type=rec_type,
        explanation=explanation,
        exact_matches=top_exact,
        closest_matches=top_closest,
        rejected_schemes=sanitized_rejected,
        review_required=sanitized_review_required,
        total_evaluated=total_evaluated,
        total_eligible=len(exact_matches) + len(closest_matches),
        total_ineligible=len(rejected_schemes),
        total_review_required=len(review_required),
        recommendations=ui_recommendations,
        closest_fits=potential_cards,
        failed_reasons=all_failed_reasons,
        data_source="backend_catalog",
    )

