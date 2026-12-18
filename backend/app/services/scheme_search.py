import re
from typing import Dict, Any, List, Optional, Tuple
from app.database import get_schemes_collection
from app.services.jurisdictions import normalize_jurisdiction


CATEGORY_ALIASES = {
    "SAVINGS": ["SAVINGS", "SAVINGS & INVESTMENT", "SAVINGS & GROWTH"],
    "PENSION": ["PENSION", "PENSION & RETIREMENT", "RETIREMENT"],
    "INSURANCE": ["INSURANCE", "PROTECTION", "PROTECTION & INSURANCE", "LIFE INSURANCE", "ACCIDENT INSURANCE"],
    "PROTECTION": ["INSURANCE", "PROTECTION", "PROTECTION & INSURANCE", "LIFE INSURANCE", "ACCIDENT INSURANCE"],
    "EDUCATION": ["EDUCATION", "EDUCATION & SCHOLARSHIPS"],
    "WOMEN": ["WOMEN", "WOMEN & GIRLS", "WOMEN & CHILD"],
    "AGRICULTURE": ["AGRICULTURE", "FARMERS", "FARMERS & AGRICULTURE", "FARMERS & AGRI"],
    "FARMERS": ["AGRICULTURE", "FARMERS", "FARMERS & AGRICULTURE", "FARMERS & AGRI"],
    "HEALTH": ["HEALTH", "HEALTHCARE", "HEALTHCARE & WELLNESS"],
    "HOUSING": ["HOUSING", "HOUSING & URBAN DEVELOPMENT"],
    "EMPLOYMENT": ["EMPLOYMENT", "EMPLOYMENT & SKILL", "EMPLOYMENT & SKILLS"],
    "EMPLOYMENT & SKILL": ["EMPLOYMENT", "EMPLOYMENT & SKILL", "EMPLOYMENT & SKILLS"],
    "SOCIAL_SECURITY": ["SOCIAL_SECURITY", "SOCIAL SECURITY", "SOCIAL WELFARE"],
    "SOCIAL SECURITY": ["SOCIAL_SECURITY", "SOCIAL SECURITY", "SOCIAL WELFARE"],
    "BUSINESS": ["BUSINESS", "BUSINESS & MSME", "MSME", "SELF EMPLOYMENT"],
    "BUSINESS & MSME": ["BUSINESS", "BUSINESS & MSME", "MSME", "SELF EMPLOYMENT"],
    "FINANCIAL_INCLUSION": ["FINANCIAL_INCLUSION", "FINANCIAL INCLUSION", "BANKING ACCESS"],
    "FINANCIAL INCLUSION": ["FINANCIAL_INCLUSION", "FINANCIAL INCLUSION", "BANKING ACCESS"],
    "SENIOR_CITIZEN": ["SENIOR_CITIZEN", "SENIOR CITIZEN", "SENIOR CITIZENS"],
    "SENIOR CITIZEN": ["SENIOR_CITIZEN", "SENIOR CITIZEN", "SENIOR CITIZENS"],
    "DISABILITY": ["DISABILITY", "DISABILITY SUPPORT", "PERSONS WITH DISABILITIES"],
    "CHILD_WELFARE": ["CHILD_WELFARE", "CHILD WELFARE", "CHILD WELFARE & DEVELOPMENT"]
}

GOAL_ALIASES = {
    "EDUCATION": ["education", "child_education", "higher_education", "girl_child"],
    "RETIREMENT": ["retirement", "pension", "old_age_support"],
    "EMERGENCY": ["emergency", "emergency_support", "short_term_savings"],
    "TAX": ["tax", "tax_saving", "long_term_savings"],
    "MARRIAGE": ["marriage", "girl_child", "women_empowerment"],
    "WEALTH": ["wealth", "long_term_savings", "short_term_savings", "monthly_income"],
    "FARMING": ["farming", "farmer_support", "crop_protection"],
    "HEALTH": ["health", "healthcare"],
    "HOUSING": ["housing", "home_construction", "home_purchase"],
    "BUSINESS": ["business", "self_employment", "livelihood_support"]
}

HISTORICAL_LIFECYCLE_STATES = (
    "closed_to_new_applicants",
    "superseded",
    "discontinued",
    "legacy",
)
HISTORICAL_OPERATIONAL_STATES = (
    "closed_to_new_applicants",
    "superseded",
    "discontinued",
)


def _historical_scheme_query() -> Dict[str, Any]:
    """Match lifecycle states understood by the frontend, including legacy-shaped records."""
    return {
        "$or": [
            {"status.legacy": True},
            {"legacy": True},
            {"status.active": False},
            {"active": False},
            {"status.lifecycle_status": {"$in": list(HISTORICAL_LIFECYCLE_STATES)}},
            {"lifecycle_status": {"$in": list(HISTORICAL_LIFECYCLE_STATES)}},
            {"operational_status": {"$in": list(HISTORICAL_OPERATIONAL_STATES)}},
        ]
    }


def search_schemes(
    category: Optional[str] = None,
    search: Optional[str] = None,
    goal: Optional[str] = None,
    life_stage: Optional[str] = None,
    state: Optional[str] = None,
    level: Optional[str] = None,
    state_only: bool = False,
    verified: Optional[bool] = None,
    active_only: bool = True,
    include_legacy: bool = False,
    page: int = 1,
    page_size: int = 50
) -> Tuple[List[Dict[str, Any]], int]:
    """
    Performs multi-field search and filtering across the master schemes collection.
    Searches name.en, name.hi, short_name, search.keywords, category, goals, ministry, state.

    Jurisdiction filter semantics:
    - level ('central' | 'state' | 'ut'): restricts results to ownership.level matching that tier.
    - state (canonical State/UT name, code, or alias): includes both that jurisdiction's schemes
      AND Central ('All India') schemes by default unless state_only=True or level is 'state'/'ut'.
    - state_only=True: excludes Central schemes (with state, returns only that State/UT's schemes;
      without state, returns all State and UT schemes).
    """
    col = get_schemes_collection()
    and_conditions = []

    historical_query = _historical_scheme_query()
    if include_legacy:
        if active_only:
            and_conditions.append({
                "$or": [
                    {"status.active": True},
                    {"active": True},
                    historical_query,
                ]
            })
    else:
        if active_only:
            and_conditions.append({
                "$or": [{"status.active": True}, {"active": True}]
            })
        # The default catalog must not expose records that the frontend labels historical,
        # even when a source omitted status.legacy=True.
        and_conditions.append({"$nor": [historical_query]})

    if verified is not None:
        if verified:
            and_conditions.append({"verification.status": "VERIFIED"})
        else:
            and_conditions.append({"verification.status": {"$ne": "VERIFIED"}})

    # Category filtering
    if category and category.upper() != "ALL" and category.lower() != "all":
        cat_key = category.upper().strip()
        matching_cats = CATEGORY_ALIASES.get(cat_key, [cat_key])
        cat_clauses = [{"category": {"$regex": f"^{re.escape(c)}$", "$options": "i"}} for c in matching_cats]
        if len(cat_clauses) == 1:
            and_conditions.append(cat_clauses[0])
        else:
            and_conditions.append({"$or": cat_clauses})

    # Goal filtering
    if goal and goal.lower() != "all":
        goal_key = goal.upper().strip()
        matching_goals = GOAL_ALIASES.get(goal_key, [goal.lower().strip(), goal.upper().strip()])
        and_conditions.append({"goals": {"$in": matching_goals}})

    # Jurisdiction Level & State/UT filtering
    level_clean = level.strip().lower() if isinstance(level, str) and level.strip().lower() not in ("", "all") else None
    if level_clean:
        and_conditions.append({
            "ownership.level": {"$regex": f"^{re.escape(level_clean)}$", "$options": "i"}
        })

    if state and state.strip().lower() != "all":
        state_clean = normalize_jurisdiction(state) or state.strip()
        if state_clean.lower() in ("all india", "central"):
            if state_only:
                return [], 0
            and_conditions.append({
                "$or": [{"ownership.level": "central"}, {"ownership.state": None}]
            })
        elif state_only or (level_clean in ("state", "ut")):
            and_conditions.append({
                "ownership.state": {"$regex": f"^{re.escape(state_clean)}$", "$options": "i"}
            })
        else:
            and_conditions.append({
                "$or": [
                    {"ownership.state": {"$regex": f"^{re.escape(state_clean)}$", "$options": "i"}},
                    {"ownership.level": "central"},
                    {"ownership.state": None}
                ]
            })
    elif state_only:
        and_conditions.append({
            "ownership.level": {"$in": ["state", "ut"]}
        })

    # Free-text Search across English, Hindi, Marathi, Bengali, Telugu, scheme_id, short_name, keywords, category, goals, ministry, state, benefits, occupation, eligibility
    if search and search.strip():
        s = search.strip()
        raw_tokens = [tok for tok in re.split(r"[\s\-_/]+", s) if tok]
        tokens = raw_tokens or [s]

        for tok in tokens:
            regex_pattern = {"$regex": re.escape(tok), "$options": "i"}
            token_clauses = [
                {"scheme_id": regex_pattern}, {"id": regex_pattern},
                {"name.en": regex_pattern}, {"name.hi": regex_pattern},
                {"name.mr": regex_pattern}, {"name.bn": regex_pattern},
                {"name.te": regex_pattern}, {"name": regex_pattern},
                {"short_name": regex_pattern}, {"search.keywords": regex_pattern},
                {"category": regex_pattern}, {"sub_category": regex_pattern},
                {"scheme_type": regex_pattern}, {"goals": regex_pattern},
                {"tags": regex_pattern}, {"life_stages": regex_pattern},
                {"ownership.ministry": regex_pattern}, {"ownership.department": regex_pattern},
                {"ownership.state": regex_pattern}, {"authority": regex_pattern},
                {"verification.source_authority": regex_pattern},
                {"benefits.summary": regex_pattern}, {"benefits.amount": regex_pattern},
                {"benefits.tax_benefit": regex_pattern}, {"description": regex_pattern},
                {"short_description": regex_pattern}, {"full_description": regex_pattern},
                {"target_groups": regex_pattern}, {"target_users": regex_pattern},
                {"eligibility.occupation": regex_pattern},
                {"eligibility.special_conditions": regex_pattern},
                {"eligibility.residency": regex_pattern},
            ]
            and_conditions.append({"$or": token_clauses})

    if len(and_conditions) == 1:
        query = and_conditions[0]
    elif len(and_conditions) > 1:
        query = {"$and": and_conditions}
    else:
        query = {}

    total = col.count_documents(query)
    skip = max(0, (page - 1) * page_size)
    cursor = col.find(query).skip(skip).limit(page_size)
    results = list(cursor)
    return results, total
