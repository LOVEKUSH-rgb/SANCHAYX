
import re
from typing import Dict, Any, List, Tuple, Optional
from app.schemas import (
    UserProfile, UserGoal, UserPreferences,
    EligibilityEvaluationResult, ScoredScheme
)
from app.services.serialization import sanitize_mongo_doc, sanitize_mongo_value


# Audience tags that describe general/broad eligibility rather than a restrictive occupation
_OPEN_AUDIENCE_GROUPS = {
    "general_public", "small_savers", "first_time_savers", "bank_account_holders",
    "unbanked_citizens", "rural_urban_citizens", "families", "parents",
    "first_time_home_buyers", "women_co_owners", "patients", "consumers"
}

_FARMER_AUDIENCE_GROUPS = {
    "farmers", "small_and_marginal_farmers", "small_marginal_farmers",
    "landholding_farmers", "organic_farmers", "agri_startups", "fpos", "animal_husbandry", "fisheries"
}

_ORGANISED_AUDIENCE_GROUPS = {"organised_sector_workers", "government_employees"}
_UNORGANISED_AUDIENCE_GROUPS = {"unorganised_sector_workers", "unskilled_workers"}
_STUDENT_AUDIENCE_GROUPS = {
    "student", "students", "higher_education_students", "technical_students",
    "meritorious_students", "ews_students",
    "science_students", "phd_scholars", "phd_students", "iit_iisc_researchers",
    "meritorious_graduates", "obc_researchers", "girl_students", "school_students",
    "college_students", "meritorious_college_students", "sc_students", "st_students",
    "obc_students", "minority_students", "obc_ebc_dnt_students",
    "premier_institute_students", "foreign_university_students", "top_quality_heis_students",
    "cbse_students", "single_girl_children", "primary_students", "upper_primary_students",
    "balvatika_children", "government_school_children", "government_school_girls",
    "college_girls", "ba_bsc_bcom_students",
}
_HIGHER_ED_ONLY_STUDENT_GROUPS = {
    "phd_scholars", "phd_students", "iit_iisc_researchers",
    "meritorious_graduates", "obc_researchers", "foreign_university_students",
}
_PRE_COLLEGE_INELIGIBLE_STUDENT_GROUPS = _HIGHER_ED_ONLY_STUDENT_GROUPS | {
    "higher_education_students", "college_students", "meritorious_college_students",
    "college_girls", "top_quality_heis_students", "premier_institute_students",
    "technical_students", "science_students",
}
_CHILD_ONLY_GROUPS = {
    "girl_child", "bpl_girl_children", "children", "children_0_6_years",
    "children_in_need_of_care", "street_children", "infants", "sick_infants",
    "adolescents", "adolescent_girls", "orphans", "covid_orphaned_children",
    "martyr_children",
}
_YOUTH_EMPLOYMENT_GROUPS = {
    "youth", "job_seekers", "school_dropouts", "iti_passouts",
    "diploma_holders", "graduates", "rural_urban_youth", "first_time_entrepreneurs",
    "rural_poor_youth", "unemployed_youth", "unemployed_graduates",
    "unemployed_diploma_holders", "educated_unemployed_youth", "general_graduates",
    "iti_diploma_graduates", "first_generation_entrepreneurs", "class_12_pass",
    "school_college_dropouts", "sc_st_youth", "ebc_youth",
}

_RURAL_ONLY_GROUPS = {
    "rural_households", "rural_poor", "homeless_rural_families",
    "village_residents", "rural_poor_women"
}
_URBAN_ONLY_GROUPS = {"urban_poor", "urban_vendors", "migrant_workers", "urban_households"}

_SOCIAL_CATEGORY_GROUPS = {
    "sc_students": ("sc", "Scheduled Caste (SC)"),
    "st_students": ("st", "Scheduled Tribe (ST)"),
    "obc_students": ("obc", "Other Backward Class (OBC)"),
    "minority_students": ("minority", "Minority community"),
}

_GOAL_EQUIVALENTS = {
    "farming": {"farming", "farmer_support", "crop_protection", "agriculture"},
    "education": {"education", "child_education", "skill_development", "higher_education"},
    "child_education": {"child_education", "education", "skill_development"},
    "retirement": {"retirement", "pension", "old_age_support", "monthly_income"},
    # Wealth means accumulating savings/investments, not merely accessing
    # banking services or receiving monthly income.
    "wealth": {"wealth", "long_term_savings"},
    "health": {"health", "healthcare", "medical_cover"},
    "housing": {"housing", "home_purchase", "home_construction"},
    "business": {"business", "self_employment", "entrepreneurship", "credit", "livelihood_support"},
    "employment": {"employment", "skill_development", "livelihood_support"},
    "tax": {"tax", "tax_saving", "long_term_savings"},
    "emergency": {"emergency", "emergency_support", "short_term_savings", "healthcare"},
    "marriage": {"marriage"},
}


def _calculate_budget_match(financial: Dict[str, Any], monthly_budget: float) -> Tuple[float, str]:
    """
    Compare monthly saving capacity with contributions on a clearly identified
    schedule. Ambiguous, mixed, and one-time schedules stay neutral because
    monthly capacity alone cannot establish lump-sum affordability.
    """
    minimum = financial.get("minimum_contribution")
    maximum = financial.get("maximum_contribution")
    if minimum is None:
        return 90.0, "not_applicable"

    frequency = str(financial.get("contribution_frequency") or "").lower().strip()
    normalized_frequency = frequency.replace("_", "-").replace(" ", "-")

    if "one-time" in normalized_frequency or "onetime" in normalized_frequency:
        return 70.0, "one_time"

    # Identify exactly one recurring contribution period. Mixed schedules
    # such as "monthly/quarterly/half-yearly" must remain neutral.
    detected_periods = set()
    if "monthly" in frequency:
        detected_periods.add("monthly")
    if "quarterly" in frequency:
        detected_periods.add("quarterly")
    if "half-yearly" in frequency or "half yearly" in frequency or "halfyearly" in frequency:
        detected_periods.add("half_yearly")
    if "annual" in frequency or (
        "yearly" in frequency and "half-yearly" not in frequency and "half yearly" not in frequency
    ):
        detected_periods.add("annual")

    if len(detected_periods) != 1:
        # Missing, mixed, tranche-based, anytime, or unclear frequency.
        return 70.0, "unknown"

    budget_period = detected_periods.pop()
    period_months = {
        "monthly": 1.0,
        "quarterly": 3.0,
        "half_yearly": 6.0,
        "annual": 12.0,
    }
    available_budget = monthly_budget * period_months[budget_period]

    if minimum <= available_budget:
        score = 100.0 if maximum is None or available_budget <= maximum else 85.0
    else:
        shortfall_ratio = (minimum - available_budget) / max(float(minimum), 1.0)
        score = max(30.0, 100.0 - (shortfall_ratio * 50.0))

    return score, budget_period


def classify_operational_status(scheme: Dict[str, Any]) -> Dict[str, Any]:
    """
    Distinguish operational status, application-window status, and verification trust cleanly.
    """
    ver = scheme.get("verification") or {}
    status_obj = scheme.get("status") or {}
    freshness = scheme.get("freshness") or {}
    ver_status = str(ver.get("status") or scheme.get("verification_status", "UNVERIFIED")).upper()
    is_active = status_obj.get("active", scheme.get("active", True))
    is_legacy = bool(status_obj.get("legacy", False))
    lifecycle = str(status_obj.get("lifecycle_status") or ("legacy" if is_legacy else "active")).lower().strip()
    app_window = str(status_obj.get("application_window_status") or "").lower().strip()
    rec_enabled = bool(status_obj.get("recommendation_enabled", (scheme.get("recommendation") or {}).get("recommendable", True)))

    if lifecycle in {"discontinued", "superseded"} or is_legacy:
        return {
            "operational_status": lifecycle if lifecycle in {"discontinued", "superseded"} else "discontinued",
            "application_window_status": "closed",
            "label": "Superseded" if lifecycle == "superseded" else "Discontinued",
        }
    if lifecycle == "closed_to_new_applicants" or not is_active:
        return {
            "operational_status": "closed_to_new_applicants",
            "application_window_status": "closed",
            "label": "Closed to New Applicants",
        }
    if lifecycle == "temporarily_suspended":
        return {
            "operational_status": "temporarily_suspended",
            "application_window_status": "closed",
            "label": "Temporarily Suspended",
        }
    if app_window == "closed" or lifecycle in {"operational_applications_closed", "applications_closed"}:
        return {
            "operational_status": "operational",
            "application_window_status": "closed",
            "label": "Operational — Applications Currently Closed",
        }
    if ver_status != "VERIFIED" or not rec_enabled or freshness.get("needs_human_review"):
        return {
            "operational_status": "unverified",
            "application_window_status": app_window or "unknown",
            "label": "Status Not Verified",
        }
    return {
        "operational_status": "operational",
        "application_window_status": app_window or "open",
        "label": "Operational — Applications Open" if (app_window == "open" or scheme.get("application_url")) else "Operational — Verify Window on Official Portal",
    }


def classify_product_type(scheme: Dict[str, Any]) -> str:
    """
    Distinguish government schemes/benefits, government-backed savings, insurance, and market-linked options.
    """
    sid = str(scheme.get("scheme_id") or scheme.get("id") or "").lower().strip()
    cat = str(scheme.get("category") or scheme.get("cat") or "").lower().strip()
    sub = str(scheme.get("sub_category") or "").lower().strip()
    stype = str(scheme.get("scheme_type") or "").lower().strip()
    fin = scheme.get("financial") or {}
    ret_type = str(fin.get("return_type") or "").lower().strip()

    if "sgb" in sid or "gold bond" in sub or "nps" in sid or "market" in ret_type or "ulip" in stype or "equity" in ret_type:
        return "market_linked"
    if cat == "insurance" or "insurance" in stype or "bima" in sid:
        return "insurance"
    if cat in {"savings", "pension"} or sid in {
        "ssy_001", "ppf_001", "nsc_001", "kvp_001", "pomis_001", "scss_001",
        "apy_001", "fin_po_rd_001", "fin_po_td_5yr_001", "fin_po_savings_account_001",
        "epf_001", "eps_001", "nps_traders_001", "pm_sym_001", "pmkmy_001",
    }:
        return "government_savings"
    return "government_scheme"


def build_key_eligibility_conditions(scheme: Dict[str, Any]) -> List[str]:
    """Assemble factual eligibility condition summaries directly from scheme metadata."""
    elig = scheme.get("eligibility") or {}
    if not isinstance(elig, dict):
        elig = {}
    ownership = scheme.get("ownership") or {}
    conditions: List[str] = []

    state_val = ownership.get("state")
    if state_val:
        conditions.append(f"State/UT residency: {state_val}")
    else:
        conditions.append("Applicable across India (Central Government)")

    min_age = elig.get("min_age")
    max_age = elig.get("max_age")
    if min_age is not None or max_age is not None:
        if min_age is not None and max_age is not None:
            conditions.append(f"Age limit: {min_age} to {max_age} years")
        elif min_age is not None:
            conditions.append(f"Minimum age: {min_age} years")
        else:
            conditions.append(f"Maximum age: {max_age} years")

    if elig.get("child_age_limit") is not None:
        conditions.append(f"Child age limit: Up to {elig.get('child_age_limit')} years")

    gender_val = elig.get("gender")
    if gender_val and str(gender_val).lower() not in ("all", "any"):
        conditions.append(f"Gender requirement: {gender_val}")

    if elig.get("income_limit") is not None:
        conditions.append(f"Annual income ceiling: ₹{float(elig['income_limit']):,.0f}")

    req_occ = [str(o) for o in (elig.get("occupation") or []) if str(o).lower() not in ("", "any", "all")]
    if req_occ:
        conditions.append(f"Occupation: {', '.join(req_occ)}")

    for sc in (elig.get("special_conditions") or [])[:2]:
        if sc:
            conditions.append(str(sc))

    return conditions[:6]


def evaluate_eligibility(
    scheme: Dict[str, Any],
    profile: UserProfile,
    goal: Optional[UserGoal] = None
) -> EligibilityEvaluationResult:
    """
    Deterministic rule-based eligibility engine.
    Returns status: ELIGIBLE, INELIGIBLE, or REVIEW_REQUIRED.
    Mandatory conditions act as strict HARD FILTERS.
    """
    reasons: List[str] = []
    failed_criteria: List[str] = []
    review_required_fields: List[str] = []

    # 1. Verification and Status Gate (Mandatory)
    ver = scheme.get("verification", {})
    status_obj = scheme.get("status", {})

    ver_status = str(ver.get("status") or scheme.get("verification_status", "UNVERIFIED")).upper()
    is_active = status_obj.get("active", scheme.get("active", True))
    is_legacy = status_obj.get("legacy", False)
    rec_enabled = status_obj.get("recommendation_enabled", scheme.get("recommendation", {}).get("recommendable", True))
    lifecycle = str(status_obj.get("lifecycle_status") or ("legacy" if is_legacy else "active")).lower().strip()
    app_window = str(status_obj.get("application_window_status") or "").lower().strip()

    if not (is_active and not is_legacy) or lifecycle in {"closed_to_new_applicants", "superseded", "discontinued", "temporarily_suspended"}:
        superseded_by = status_obj.get("superseded_by")
        transition_note = status_obj.get("transition_note")
        detail = f"Scheme is {str(lifecycle).replace('_', ' ')} and not open for new recommendations."
        if superseded_by:
            detail += f" Superseded by scheme ID '{superseded_by}'."
        if transition_note:
            detail += f" {transition_note}"
        failed_criteria.append(detail)
        return EligibilityEvaluationResult(
            status="INELIGIBLE",
            eligible=False,
            reasons=[],
            failed_criteria=failed_criteria
        )

    if app_window == "closed" or lifecycle in {"operational_applications_closed", "applications_closed"}:
        review_required_fields.append("application_window")
        failed_criteria.append("Scheme is operational, but applications are currently closed for the active cycle.")
        return EligibilityEvaluationResult(
            status="REVIEW_REQUIRED",
            eligible=False,
            reasons=[],
            failed_criteria=failed_criteria,
            review_required_fields=review_required_fields
        )

    if ver_status != "VERIFIED" or not rec_enabled:
        review_required_fields.append("verification_status")
        failed_criteria.append(
            f"Scheme verification status is '{ver_status}' (Official verification review required before recommendation)."
        )
        return EligibilityEvaluationResult(
            status="REVIEW_REQUIRED",
            eligible=False,
            reasons=[],
            failed_criteria=failed_criteria,
            review_required_fields=review_required_fields
        )

    elig = scheme.get("eligibility", {})
    if not isinstance(elig, dict):
        elig = elig.model_dump() if hasattr(elig, "model_dump") else {}

    # 2. State Check (State-specific schemes vs Central)
    from app.services.jurisdictions import normalize_jurisdiction
    ownership = scheme.get("ownership", {})
    scheme_state = ownership.get("state")
    scheme_level = str(ownership.get("level", "central")).lower()
    raw_user_state = profile.state.strip() if profile.state else None
    user_state = normalize_jurisdiction(raw_user_state) or raw_user_state
    norm_scheme_state = normalize_jurisdiction(scheme_state) or (scheme_state.strip() if scheme_state else None)

    if norm_scheme_state and norm_scheme_state.strip():
        if not user_state or user_state.lower() in ("all india", "central"):
            review_required_fields.append("state")
            failed_criteria.append(f"State residency required: Scheme is specific to '{norm_scheme_state}'.")
        elif user_state.lower() != norm_scheme_state.strip().lower():
            failed_criteria.append(
                f"State mismatch: Scheme is reserved for '{norm_scheme_state}', applicant is in '{user_state}'."
            )
        else:
            reasons.append(f"State residency in {norm_scheme_state} verified.")
    else:
        reasons.append("National / Central scheme applicable across Indian states.")

    # 3. Residency Check (Resident Indian vs NRI)
    scheme_res = elig.get("residency", "resident")
    if isinstance(scheme_res, list):
        scheme_res_str = " ".join([str(r).lower() for r in scheme_res])
    else:
        scheme_res_str = str(scheme_res).lower()

    user_residency = str(profile.residency_status or profile.residency or "resident").lower()
    is_nri = ("nri" in user_residency) or (user_residency == "nri")

    if is_nri and ("resident" in scheme_res_str or "indian citizen" in scheme_res_str) and ("nri" not in scheme_res_str and "all" not in scheme_res_str):
        failed_criteria.append("Not eligible because this scheme requires Resident Indian status; NRIs are ineligible.")
    else:
        reasons.append("Residency requirement satisfied (Indian Citizen / Resident).")

    # 4. Age Boundary Check (Strict Hard Gate)
    scheme_id_raw = str(scheme.get("scheme_id", scheme.get("id", ""))).lower().strip()
    short_name_raw = str(scheme.get("short_name", "")).upper().strip()
    is_scss = ("scss" in scheme_id_raw) or (short_name_raw == "SCSS")
    user_occ_raw = str(profile.occupation or "").lower().strip()
    user_persona_raw = str(profile.persona or profile.life_stage or "").lower().strip()
    is_retired_vrs = (
        getattr(profile, "is_retired", False)
        or getattr(profile, "is_vrs", False)
        or "retired" in user_occ_raw
        or "retire" in user_persona_raw
        or "vrs" in user_occ_raw
        or "vrs" in user_persona_raw
        or "superannuation" in user_occ_raw
        or "superannuation" in user_persona_raw
    )

    min_age = elig.get("min_age")
    max_age = elig.get("max_age")
    user_age = profile.age
    user_gender = str(profile.gender or "").lower().strip()
    child_gender = str(getattr(profile, "child_gender", "") or "").lower().strip()
    is_saving_for_minor = (
        (profile.saving_for in ["minor", "children", "daughter", "son", "child"])
        or (user_age is not None and user_age < 18)
        or (profile.child_age is not None)
        or bool(child_gender)
    )
    raw_tg_pre = {str(tg).lower().strip() for tg in (scheme.get("target_groups") or []) if str(tg).strip()}
    scheme_cat_pre = str(scheme.get("category") or scheme.get("cat") or "").lower().strip()
    is_minor_scoped_scheme = (
        (elig.get("child_age_limit") is not None)
        or (max_age is not None and max_age <= 25)
        or bool(raw_tg_pre & (_CHILD_ONLY_GROUPS | _STUDENT_AUDIENCE_GROUPS))
        or (scheme_cat_pre == "education")
        or (scheme_cat_pre == "women" and min_age is not None and min_age <= 21)
    )
    is_adult_only_age_scheme = (
        is_saving_for_minor
        and not is_minor_scoped_scheme
        and min_age is not None
        and min_age >= 18
        and scheme_id_raw != "ppf_001"
    )
    if is_saving_for_minor and (is_minor_scoped_scheme or is_adult_only_age_scheme):
        eval_age = profile.child_age if profile.child_age is not None else (user_age if (user_age is not None and user_age < 18) else None)
    else:
        eval_age = user_age

    if is_scss and not is_saving_for_minor and user_age is not None and 55 <= user_age < 60 and is_retired_vrs:
        reasons.append(
            f"Eligible under SCSS Special Statutory Retirement Exception for retired civilian/government employees (age {user_age} within 55–60 years with retirement benefits)."
        )
    elif min_age is not None or max_age is not None:
        if eval_age is None:
            if is_saving_for_minor and (is_minor_scoped_scheme or is_adult_only_age_scheme):
                review_required_fields.append("child_age")
                failed_criteria.append("Child age is required for this age-restricted scheme.")
            else:
                review_required_fields.append("age")
                failed_criteria.append("Applicant age is required for this age-restricted scheme.")
        else:
            if min_age is not None and eval_age < min_age:
                if is_scss and not is_saving_for_minor and 55 <= eval_age < 60:
                    failed_criteria.append(
                        f"Not eligible because SCSS entry before age 60 requires proof of retirement/VRS superannuation benefits (applicant is {eval_age} yrs)."
                    )
                elif is_saving_for_minor:
                    failed_criteria.append(
                        f"Not eligible for minor beneficiary: Minimum joining age is {min_age} years (dependent child is {eval_age} yrs)."
                    )
                else:
                    failed_criteria.append(
                        f"Not eligible because of age requirement: Minimum joining age is {min_age} years (applicant is {eval_age} yrs)."
                    )
            elif max_age is not None and eval_age > max_age:
                if is_saving_for_minor:
                    failed_criteria.append(
                        f"Not eligible for minor beneficiary: Maximum entry age limit is {max_age} years (dependent child is {eval_age} yrs)."
                    )
                else:
                    failed_criteria.append(
                        f"Not eligible because of age requirement: Maximum entry age limit is {max_age} years (applicant is {eval_age} yrs)."
                    )
            else:
                reasons.append(f"Age criteria ({eval_age} yrs within {min_age or 0}–{max_age or '∞'}) satisfied.")
    else:
        reasons.append("No restrictive entry age boundary.")

    # 5. Gender Specificity Check
    scheme_gender_val = elig.get("gender", "all")

    if isinstance(scheme_gender_val, list):
        genders_lower = [str(g).lower().strip() for g in scheme_gender_val]

        is_all_gender = (
            ("male" in genders_lower and "female" in genders_lower)
            or "all" in genders_lower
            or "any" in genders_lower
            or "other" in genders_lower
        )

        is_female_only = (
            any("female" in g or "girl" in g or "women" in g for g in genders_lower)
            and not any(g == "male" for g in genders_lower)
        )

        is_male_only = (
            any("male" in g or "men" in g for g in genders_lower)
            and not any(g == "female" for g in genders_lower)
        )
    else:
        g_str = str(scheme_gender_val).lower().strip()

        is_all_gender = g_str in ["all", "any", "male, female", "all genders"]
        is_female_only = g_str in [
            "female", "women", "woman", "girl", "girl_child", "female only"
        ]
        is_male_only = g_str in ["male", "men", "boy", "male only"]

    # For minor profiles, use the beneficiary's gender rather than the
    # applicant/parent's gender. Fall back to legacy gender only when
    # child_gender is absent or empty.
    #
    # An explicit "all" value is not missing and must trigger review
    # for gender-exclusive schemes rather than using the parent's gender.
    effective_gender = (
        child_gender
        if is_saving_for_minor and child_gender
        else user_gender
    )

    if is_female_only:
        if effective_gender in ["male", "boy", "son", "men"]:
            failed_criteria.append(
                "Not eligible because this scheme is reserved exclusively for female beneficiaries / girl child (beneficiary is male)."
            )
        elif not effective_gender or effective_gender in ["all", "any"]:
            if profile.saving_for == "daughter":
                reasons.append("Saving for girl child beneficiary.")
            elif profile.saving_for in ["minor", "children"]:
                review_required_fields.append("girl_child_gender")
                failed_criteria.append(
                    "Girl child confirmation required: Verify that the minor beneficiary is a female child."
                )
            else:
                review_required_fields.append("gender")
                failed_criteria.append("Gender verification required for female/girl-child specific scheme.")
        elif effective_gender not in ["female", "women", "woman", "girl"]:
            failed_criteria.append(
                "Not eligible because this scheme is reserved exclusively for female beneficiaries / girl child."
            )
        else:
            reasons.append("Female eligibility criterion satisfied.")

    elif is_male_only:
        if effective_gender in ["female", "girl", "women", "woman"]:
            failed_criteria.append(
                "Not eligible because this scheme is reserved exclusively for male beneficiaries (beneficiary is female)."
            )
        elif not effective_gender or effective_gender in ["all", "any"]:
            review_required_fields.append("gender")
            failed_criteria.append("Gender verification required for male-specific scheme.")
        elif effective_gender not in ["male", "men", "boy", "son"]:
            review_required_fields.append("gender")
            failed_criteria.append("Beneficiary gender verification required for male-specific scheme.")
        else:
            reasons.append("Male eligibility criterion satisfied.")

    else:
        reasons.append("Gender eligibility criterion satisfied (Open to all genders).")

    # 6. Guardian & Minor Check
    guardian_req = elig.get("guardian_required")
    child_age_limit = elig.get("child_age_limit")

    if is_saving_for_minor or guardian_req:
        if guardian_req and profile.saving_for == "self" and (user_age is None or user_age >= 18):
            failed_criteria.append("Scheme is exclusively for minor/child beneficiaries opened through a parent or guardian.")
        elif guardian_req and profile.has_guardian is False:
            failed_criteria.append("Scheme mandates account opening and operation by a natural or legal guardian.")
        elif guardian_req and profile.has_guardian is None:
            if user_age is None or user_age >= 18:
                reasons.append("Parent / Legal Guardian account representation verified.")
            else:
                review_required_fields.append("has_guardian")
                failed_criteria.append("Guardian representation status required.")
        else:
            reasons.append("Guardian requirement verified.")

        if child_age_limit is not None:
            effective_child_age = profile.child_age if profile.child_age is not None else (user_age if (user_age is not None and user_age < 18) else None)
            if effective_child_age is not None and effective_child_age > child_age_limit:
                failed_criteria.append(
                    f"Child age ({effective_child_age} yrs) exceeds statutory maximum limit of {child_age_limit} years."
                )
            elif effective_child_age is not None:
                reasons.append(f"Child age ({effective_child_age} yrs) is within {child_age_limit} year limit.")
            elif is_saving_for_minor:
                review_required_fields.append("child_age")
                failed_criteria.append(f"Child age required to confirm maximum entry limit of {child_age_limit} years.")

    # 7. Income Limit Check
    income_limit = elig.get("income_limit")
    monthly_income_max = elig.get("monthly_income_max")
    user_income = profile.annual_income if profile.annual_income is not None else profile.income

    if monthly_income_max is not None and user_income is not None:
        user_monthly = user_income / 12.0
        if user_monthly > monthly_income_max * 1.5:  # tolerance for household
            failed_criteria.append(
                f"Income limit exceeded: Scheme mandates monthly wage/income below ₹{monthly_income_max:,.0f}."
            )
        else:
            reasons.append(f"Monthly income within statutory threshold of ₹{monthly_income_max:,.0f}/mo.")
    elif income_limit is not None:
        if user_income is not None:
            if user_income > income_limit:
                failed_criteria.append(
                    f"Income limit exceeded: Applicant income (₹{user_income:,.0f}) exceeds statutory limit of ₹{income_limit:,.0f}."
                )
            else:
                reasons.append(f"Income (₹{user_income:,.0f}) within statutory threshold of ₹{income_limit:,.0f}.")
        else:
            # Income is required for means-tested scheme
            review_required_fields.append("income")
            failed_criteria.append(f"Income declaration required (statutory ceiling: ₹{income_limit:,.0f}).")

    # 8. Occupation, Employment Status, and Excluded Occupations Check
    scheme_id_str = str(scheme.get("scheme_id", scheme.get("id", ""))).lower().strip()
    short_name_str = str(scheme.get("short_name", "")).lower().strip()
    scheme_cat = str(scheme.get("category", "")).lower().strip()
    scheme_sub_cat = str(scheme.get("sub_category", "")).lower().strip()
    scheme_type_str = str(scheme.get("scheme_type", "")).lower().strip()
    target_groups = [str(tg).lower().strip() for tg in scheme.get("target_groups", [])]

    required_occupations = elig.get("occupation", [])
    if isinstance(required_occupations, str):
        required_occupations = [required_occupations]

    emp_statuses = elig.get("employment_status", [])
    if isinstance(emp_statuses, str):
        emp_statuses = [emp_statuses]

    excluded_occupations = elig.get("excluded_occupations", [])
    if isinstance(excluded_occupations, str):
        excluded_occupations = [excluded_occupations]

    # For minor beneficiary evaluation, do not attribute parent's adult occupation/seniors status to the child.
    raw_user_occ = str(profile.occupation or "").lower().strip()
    user_occ = "minor" if is_saving_for_minor else raw_user_occ
    user_persona = str(profile.persona or profile.life_stage or "").lower().strip()

    # Safe token-based / word-boundary matching for salaried employment categories.
    # Prevents false substring matches (e.g., 'it' matching inside 'senior_citizen')
    # while preserving legitimate matches for IT professionals and other salaried roles.
    occ_tokens = set(re.findall(r"[a-zA-Z0-9]+", user_occ))
    salaried_tokens = {
        "salaried", "private", "employee", "corporate", "it",
        "formal", "banker", "tech", "executive", "clerk", "manager", "staff"
    }
    is_salaried = bool(occ_tokens & salaried_tokens) or "i.t." in user_occ

    # 8A. MGNREGA / Rural Manual Wage Employment Special Statutory Rule
    is_mgnrega = (
        scheme_id_str in ["mgnrega_001", "sc-emp-001", "mgnrega"] or
        "mgnrega" in short_name_str or
        ("rural" in scheme_sub_cat and "employment" in scheme_cat and "guarantee" in scheme_sub_cat) or
        ("rural_households" in target_groups and "unskilled_workers" in target_groups and scheme_type_str in ["wage_employment", "social_assistance"])
    )

    if is_mgnrega:
        if is_salaried:
            failed_criteria.append(
                "Not eligible based on occupational criteria: MGNREGA provides guaranteed manual unskilled wage employment exclusively to rural households; formal salaried/private sector employees are ineligible."
            )
        elif user_occ in ["student", "youth"] or (not user_occ and user_persona in ["students", "student"]):
            review_required_fields.append("rural_household_labor")
            failed_criteria.append(
                "Additional information required: MGNREGA requires applicant to be an adult member of a rural household volunteering for unskilled manual labor."
            )
        elif any(k in user_occ for k in ["farmer", "agri", "casual", "unskilled", "labor", "labour", "rural", "worker", "unemployed"]) or user_persona in ["farmers", "workers", "rural"]:
            reasons.append("Rural manual wage employment eligibility validated for rural household / agricultural worker.")
        elif user_occ in ["senior", "retired", "senior_citizen"] or (profile.age is not None and profile.age >= 60) or user_persona in ["seniors", "senior_citizen"]:
            reasons.append("Adult members of rural households of any age (18+) can volunteer for unskilled manual work under MGNREGA.")
        elif not user_occ or user_occ in ["any", "all"]:
            review_required_fields.append("rural_household_labor")
            failed_criteria.append(
                "Additional information required: MGNREGA requires adult membership in a rural household volunteering for unskilled manual labor."
            )
        else:
            failed_criteria.append(
                f"Not eligible based on occupational criteria: MGNREGA requires volunteering for unskilled manual labor in a rural household; incompatible with '{user_occ}'."
            )

    else:
        # 8B. Separate true occupational constraints from descriptive target_groups
        excl_clean = [str(e).lower().strip() for e in excluded_occupations if str(e).lower().strip() not in ["", "none"]]
        explicit_occ = [
            str(o).lower().strip()
            for o in (required_occupations + emp_statuses)
            if str(o).lower().strip() not in ["any", "all", "", "none"]
        ]
        tg_set = {tg for tg in target_groups if tg not in _OPEN_AUDIENCE_GROUPS and tg not in ["any", "all", "", "none"]}

        scheme_cat_lower = str(scheme.get("cat") or scheme.get("category") or "").lower().strip()
        raw_tg_lower = {str(tg).lower().strip() for tg in target_groups}
        is_minor_or_child_beneficiary = is_saving_for_minor or (user_age is not None and user_age < 18)
        is_explicit_student = (
            any(s in user_occ for s in ["student", "scholar"])
            or getattr(profile, "is_student", False)
            or (
                user_persona in ["students", "student"]
                and not is_salaried
                and not any(x in user_occ for x in ["farmer", "agri", "retired", "senior", "homemaker", "unemployed"])
            )
        )

        # APY statutory eligibility is independent of occupation. From 1 Oct 2022,
        # a person who is or has been an income-tax payer cannot join APY.
        # Evaluate this BEFORE generic organised/unorganised target-group rules so
        # neither salaried status nor an unorganised-worker label bypasses the rule.
        is_apy_scheme = (scheme_id_str == "apy_001") or (short_name_str == "apy") or ("atal pension" in short_name_str)
        if is_apy_scheme:
            if is_saving_for_minor:
                failed_criteria.append(
                    "Not eligible for minor beneficiary: APY is an adult pension scheme with entry age 18–40 years."
                )
            elif profile.is_income_tax_payer is True:
                failed_criteria.append(
                    "Not eligible for APY: a person who is or has been an income-tax payer cannot join APY for a new account."
                )
            elif profile.is_income_tax_payer is False:
                reasons.append(
                    "APY income-tax-payer condition satisfied: applicant confirms they are not and have never been an income-tax payer."
                )
            else:
                review_required_fields.append("is_income_tax_payer")
                failed_criteria.append(
                    "Confirm whether the applicant is or has ever been an income-tax payer; APY eligibility cannot be finalized without this information."
                )

        # Check explicit exclusions for non-APY schemes.
        elif excl_clean and any(e in user_occ or user_occ in e for e in excl_clean):
            failed_criteria.append(
                f"Not eligible based on occupational criteria: Scheme explicitly excludes '{user_occ}' applicants."
            )
        elif explicit_occ:
            # Mandatory occupation metadata from eligibility.occupation / employment_status
            if any("farmer" in r or "agricultural" in r for r in explicit_occ):
                if any(f in user_occ for f in ["farmer", "agri", "cultivator", "peasant"]) or user_persona in ["farmers", "rural"]:
                    reasons.append("Farmer occupational eligibility validated.")
                elif is_salaried:
                    failed_criteria.append(
                        "Not eligible based on occupational criteria: Scheme is reserved for farmers; formal salaried employees are ineligible."
                    )
                elif not user_occ or user_occ in ["any", "all"]:
                    review_required_fields.append("occupation")
                    failed_criteria.append("Additional information required: Scheme mandates active farming occupation.")
                else:
                    failed_criteria.append(f"Occupational mismatch: Scheme requires farming occupation, applicant profile is '{user_occ}'.")
            elif any("student" in r for r in explicit_occ):
                is_student_eligible = is_explicit_student or is_minor_or_child_beneficiary
                if is_student_eligible:
                    reasons.append("Student / education beneficiary qualification validated.")
                elif not user_occ or user_occ in ["any", "all"]:
                    review_required_fields.append("student_status")
                    failed_criteria.append("Additional information required: Confirm active student enrollment.")
                else:
                    failed_criteria.append(f"Occupational mismatch: Scheme requires enrolled student status, applicant is '{user_occ}'.")
            else:
                if is_saving_for_minor:
                    failed_criteria.append(
                        f"Not eligible for minor beneficiary: Scheme targets adult occupations ('{', '.join(set(explicit_occ))}'), not a dependent child."
                    )
                else:
                    matched = any(r in user_occ or user_occ in r or r in user_persona or user_persona in r for r in explicit_occ)
                    if matched:
                        reasons.append(f"Occupational eligibility validated ({user_occ or user_persona}).")
                    elif not user_occ or user_occ in ["any", "all"]:
                        review_required_fields.append("occupation")
                        failed_criteria.append(f"Additional information required: Scheme requires '{', '.join(set(explicit_occ))}'.")
                    else:
                        failed_criteria.append(f"Occupational mismatch: Scheme requires '{', '.join(set(explicit_occ))}', applicant is '{user_occ}'.")

        elif tg_set:
            # Target-group-based audience & statutory guardrails (never treat general_public/parents as an occupation!)
            is_unorg_user = (
                any(u in user_occ for u in ["unorganised", "unorganized", "gig", "informal", "casual", "driver", "maid", "vendor", "worker", "laborer", "labourer", "unemployed", "job_seeker", "homemaker", "business", "self"])
                or user_persona == "workers"
            )
            is_farmer_user = any(f in user_occ for f in ["farmer", "agri", "cultivator", "peasant"]) or user_persona == "farmers"
            is_student_or_youth = (
                any(s in user_occ for s in ["student", "youth", "unemployed", "seeker"])
                or user_persona in ["students", "student"]
                or profile.saving_for in ["minor", "children", "daughter"]
                or (user_age is not None and user_age <= 35)
            )

            # 1. Organised sector / EPF / EPS (skip if scheme explicitly includes general_public like NPS)
            if tg_set & _ORGANISED_AUDIENCE_GROUPS and "general_public" not in target_groups:
                if is_saving_for_minor:
                    failed_criteria.append(
                        "Occupational mismatch: Scheme is for active salaried/organised-sector employees, not minor beneficiaries."
                    )
                elif is_salaried or "govt" in user_occ or "organised" in user_occ or "organized" in user_occ:
                    reasons.append("Organised/salaried sector eligibility validated.")
                elif not user_occ or user_occ in ["any", "all"]:
                    review_required_fields.append("occupation")
                    failed_criteria.append("Additional information required: Scheme requires organised/salaried employment.")
                else:
                    failed_criteria.append(
                        f"Occupational mismatch: Scheme is for organised-sector / formal salaried employees, applicant is '{user_occ}'."
                    )

            # 2. Unorganised sector statutory schemes (exclude formal salaried except APY)
            elif tg_set & _UNORGANISED_AUDIENCE_GROUPS:
                is_apy = ("apy" in scheme_id_str) or (short_name_str == "apy")
                if is_saving_for_minor:
                    failed_criteria.append(
                        "Not eligible for minor beneficiary: Scheme is reserved for adult workers aged 18+."
                    )
                elif is_unorg_user or is_farmer_user:
                    reasons.append("Unorganised / informal sector eligibility validated.")
                elif is_apy and (not user_occ or user_occ in ["any", "all"] or (user_age is not None and 18 <= user_age <= 40)):
                    if is_salaried:
                        review_required_fields.append("taxpayer_status")
                        failed_criteria.append("Confirm non-income-tax-payer status (required for APY since Oct 2022).")
                    else:
                        reasons.append("APY adult citizen eligibility satisfied.")
                elif is_salaried:
                    failed_criteria.append(
                        "Not eligible based on occupational criteria: Scheme is strictly for unorganised sector workers without formal EPFO/ESIC coverage."
                    )
                elif not user_occ or user_occ in ["any", "all"]:
                    review_required_fields.append("occupation")
                    failed_criteria.append("Additional information required: Scheme requires unorganised sector worker status.")
                else:
                    failed_criteria.append(f"Occupational mismatch: Scheme requires unorganised sector worker status, applicant is '{user_occ}'.")

            # 3. Farmer target group schemes without explicit eligibility.occupation
            elif tg_set & _FARMER_AUDIENCE_GROUPS and not (tg_set & {"elderly", "senior_citizens", "widows"}):
                if is_saving_for_minor:
                    failed_criteria.append(
                        "Not eligible for minor beneficiary: Scheme targets active adult farmers."
                    )
                elif is_farmer_user:
                    reasons.append("Farmer / rural agricultural eligibility validated.")
                elif is_salaried:
                    failed_criteria.append(
                        "Not eligible based on occupational criteria: Scheme is reserved for farmers; formal salaried employees are ineligible."
                    )
                elif not user_occ or user_occ in ["any", "all"]:
                    review_required_fields.append("occupation")
                    failed_criteria.append("Additional information required: Scheme targets active farmers.")
                else:
                    failed_criteria.append(f"Occupational mismatch: Scheme targets farmers, applicant is '{user_occ}'.")

            # 4. Street vendors / traditional artisans
            elif tg_set & {"street_vendors", "urban_vendors", "traditional_artisans", "craftspeople"}:
                if is_saving_for_minor:
                    failed_criteria.append(
                        f"Not eligible for minor beneficiary: Scheme is reserved for adult trades ({', '.join(sorted(tg_set))})."
                    )
                elif any(b in user_occ for b in ["vendor", "artisan", "craftsperson", "hawker", "self", "business", "entrepreneur", "unorganized", "unorganised"]):
                    reasons.append(f"Self-employed / trade qualification compatible ({user_occ}).")
                elif is_salaried:
                    failed_criteria.append(
                        f"Not eligible based on occupational criteria: Scheme is reserved for {', '.join(sorted(tg_set))}; salaried employees are ineligible."
                    )
                elif not user_occ or user_occ in ["any", "all"]:
                    review_required_fields.append("occupation")
                    failed_criteria.append(f"Additional information required: Confirm trade eligibility ({', '.join(sorted(tg_set))}).")
                else:
                    failed_criteria.append(f"Occupational mismatch: Scheme targets {', '.join(sorted(tg_set))}, applicant is '{user_occ}'.")

            # 5. Student-specific schemes (scholarships/education; preserve broad youth employment & startup schemes)
            elif (
                (tg_set & _STUDENT_AUDIENCE_GROUPS)
                and "general_public" not in raw_tg_lower
                and not (scheme_cat_lower == "employment" and bool(tg_set & _YOUTH_EMPLOYMENT_GROUPS))
                and not (scheme_cat_lower == "business" and bool(tg_set & {"startups", "msme_innovators"}))
            ):
                effective_minor_age = profile.child_age if profile.child_age is not None else user_age
                is_young_minor_only = (
                    is_saving_for_minor
                    and effective_minor_age is not None
                    and effective_minor_age < 15
                    and bool(tg_set & _PRE_COLLEGE_INELIGIBLE_STUDENT_GROUPS)
                    and not is_explicit_student
                )
                if is_young_minor_only:
                    failed_criteria.append(
                        f"Stage mismatch: Scheme targets Class 12+ / college / higher-education scholars, whereas child age is {effective_minor_age} yrs."
                    )
                elif is_explicit_student or is_minor_or_child_beneficiary:
                    reasons.append("Student / education beneficiary eligibility validated.")
                elif not user_occ or user_occ in ["any", "all"]:
                    review_required_fields.append("student_status")
                    failed_criteria.append("Additional information required: Confirm enrolled student status.")
                else:
                    failed_criteria.append(
                        f"Occupational mismatch: Scholarship/student scheme requires enrolled student or minor beneficiary, applicant is '{user_occ}'."
                    )

            # 5B. Child-exclusive / girl-child welfare schemes (never strong match for adult Myself profiles)
            elif (tg_set & _CHILD_ONLY_GROUPS) and "general_public" not in raw_tg_lower:
                if is_minor_or_child_beneficiary:
                    reasons.append("Child / minor beneficiary eligibility validated.")
                else:
                    failed_criteria.append(
                        "Child-benefit mismatch: Scheme is specifically intended for minor or girl-child beneficiaries."
                    )

            # 6. Youth / Job-seeker / Skill & Entrepreneurship schemes
            elif tg_set & _YOUTH_EMPLOYMENT_GROUPS:
                unemployed_only_tags = {"unemployed_graduates", "unemployed_diploma_holders", "unemployed_youth"}
                is_unemployment_allowance = bool(tg_set & unemployed_only_tags) and not bool(tg_set - unemployed_only_tags)
                if (
                    any(s in user_occ for s in ["student", "youth", "seeker", "unemployed", "business", "self", "unorganized", "unorganised"])
                    or user_persona in ["students", "student", "young_adults", "young_adult", "unemployed", "job_seeker", "women"]
                    or (user_age is not None and user_age <= 40 and not is_salaried)
                ):
                    reasons.append(f"Youth / job-seeker / entrepreneurship eligibility validated ({user_occ or 'applicant'}).")
                elif is_salaried and is_unemployment_allowance:
                    failed_criteria.append(
                        f"Occupational mismatch: Scheme is exclusively for unemployed youth, applicant is '{user_occ}'."
                    )
                elif is_salaried and user_age is not None and user_age <= 35:
                    review_required_fields.append("skill_need")
                    failed_criteria.append("Additional information required: Confirm need for skill certification, apprenticeship, or enterprise setup.")
                else:
                    failed_criteria.append(
                        "Occupational mismatch: Scheme primarily targets youth, job seekers, or first-time entrepreneurs."
                    )

            # 6B. Startup / MSME innovator schemes
            elif tg_set & {"startups", "msme_innovators"}:
                if (
                    any(s in user_occ for s in ["business", "self", "startup", "entrepreneur", "msme", "vendor", "artisan", "student"])
                    or is_explicit_student
                ):
                    reasons.append(f"MSME / startup / innovation eligibility aligned ({user_occ or user_persona}).")
                elif is_salaried or is_saving_for_minor:
                    failed_criteria.append(
                        "Occupational mismatch: Scheme targets MSME entrepreneurs, startups, or student innovators."
                    )
                elif not user_occ or user_occ in ["any", "all"]:
                    review_required_fields.append("business_status")
                    failed_criteria.append("Additional information required: Confirm startup, MSME enterprise, or student innovator status.")
                else:
                    failed_criteria.append(
                        f"Occupational mismatch: Scheme targets startups/MSME innovators, applicant is '{user_occ}'."
                    )

            # 7. Senior citizen / retired schemes (unless multi-group OR scheme like soc_raj_ssp_pension_001)
            elif tg_set & {"senior_citizens", "destitute_seniors", "bpl_seniors"} and not (tg_set & {"widows", "small_farmers"}):
                if is_saving_for_minor:
                    failed_criteria.append(
                        "Not eligible for minor beneficiary: Scheme is reserved for senior citizens or retired adults."
                    )
                elif any(k in user_occ for k in ["senior", "retired", "senior_citizen", "elderly"]) or user_persona in ["seniors", "senior_citizen", "senior"] or is_retired_vrs or (user_age is not None and user_age >= 60):
                    reasons.append("Senior citizen / retirement qualification validated.")
                elif not user_occ or user_occ in ["any", "all"]:
                    if user_age is not None and user_age >= 60:
                        reasons.append(f"Senior citizen age qualification ({user_age} yrs) satisfied.")
                    else:
                        review_required_fields.append("occupation")
                        failed_criteria.append("Additional information required: Scheme requires senior citizen (age 60+) or retired status.")
                else:
                    failed_criteria.append(f"Occupational mismatch: Scheme requires senior citizen or retired status, applicant is '{user_occ}'.")
            elif tg_set & {"micro_entrepreneurs", "small_business_owners", "aquaculture_entrepreneurs", "fishers", "fish_farmers"}:
                required_groups = sorted(tg_set & {"micro_entrepreneurs", "small_business_owners", "aquaculture_entrepreneurs", "fishers", "fish_farmers"})
                business_match = any(x in user_occ for x in ("business", "self", "entrepreneur", "vendor", "artisan", "msme"))
                fishery_match = any(x in user_occ for x in ("fish", "fisher", "aquaculture"))
                if business_match and not (tg_set & {"fishers", "fish_farmers", "aquaculture_entrepreneurs"}):
                    reasons.append("Business-owner occupational profile is consistent with the scheme target group; statutory conditions still require verification.")
                elif fishery_match and tg_set & {"fishers", "fish_farmers", "aquaculture_entrepreneurs"}:
                    reasons.append("Fisheries occupational profile is consistent with the scheme target group; statutory conditions still require verification.")
                elif not user_occ or user_occ in ["any", "all"]:
                    review_required_fields.append("occupation")
                    failed_criteria.append(f"Additional information required: Confirm target-group status ({', '.join(required_groups)}).")
                else:
                    failed_criteria.append(f"Occupational mismatch: Scheme targets {', '.join(required_groups)}, applicant is '{user_occ}'.")
            else:
                # Unknown specific audience tags are not proof of compatibility.
                # Keep the result in review rather than silently approving a match.
                review_required_fields.append("target_group_confirmation")
                failed_criteria.append(f"Additional information required: Confirm whether the applicant belongs to the scheme's specific target group ({', '.join(sorted(tg_set))}).")
        else:
            reasons.append("Open to all occupational categories (Salaried, Self-employed, Farmers, Students, Homemakers, Retired, Unemployed).")

    # 9. Disability Check (strict exclusion when disability-exclusive)
    disability_req = elig.get("disability_requirement")
    user_disability = bool(profile.has_disability or profile.disability)
    tg_lower = {tg for tg in target_groups}
    is_disability_only = bool(disability_req) or (
        bool(tg_lower & {"persons_with_disabilities", "specially_abled", "divyangjan"})
        and not (tg_lower & {"senior_citizens", "elderly", "small_farmers", "general_public"})
    )

    if is_disability_only:
        if not user_disability:
            failed_criteria.append("Scheme requires official certified disability status.")
        else:
            reasons.append("Disability assistance qualification met.")

    # 10. Conditional Demographic / Household / Residency Type Verification Gates
    # Preserves transparent separation of Strong Matches vs Potential Matches (REVIEW_REQUIRED)
    user_soc = str(getattr(profile, "social_category", None) or profile.caste or "").lower().strip()
    user_marital = str(profile.marital_status or "").lower().strip()
    user_res_type = str(getattr(profile, "residence_type", None) or "").lower().strip()

    # 10A. Exclusive Social Category Schemes (SC/ST/OBC/Minority)
    matched_cat_req = next((_SOCIAL_CATEGORY_GROUPS[g] for g in tg_lower if g in _SOCIAL_CATEGORY_GROUPS), None)
    if matched_cat_req:
        req_code, req_label = matched_cat_req
        if user_soc == req_code:
            reasons.append(f"Social category verified ({req_label}).")
        elif user_soc in ["general", "sc", "st", "obc", "ews", "minority"]:
            failed_criteria.append(f"Social category mismatch: Scheme is reserved for {req_label} applicants.")
        else:
            review_required_fields.append("social_category")
            failed_criteria.append(f"Social category verification required: Confirm applicant belongs to {req_label}.")

    # 10B. Rural vs Urban Specific Schemes
    is_rural_only = bool(tg_lower & _RURAL_ONLY_GROUPS) and not bool(tg_lower & _URBAN_ONLY_GROUPS)
    is_urban_only = bool(tg_lower & _URBAN_ONLY_GROUPS) and not bool(tg_lower & _RURAL_ONLY_GROUPS)
    if is_rural_only and not is_mgnrega:
        if user_res_type == "urban":
            failed_criteria.append("Residence mismatch: Scheme applies exclusively to rural households.")
        elif user_res_type == "rural" or any(f in user_occ for f in ["farmer", "agri"]) or user_persona == "rural":
            reasons.append("Rural household eligibility aligned.")
        else:
            review_required_fields.append("residence_type")
            failed_criteria.append("Confirm rural household residence to verify final eligibility.")
    elif is_urban_only:
        if user_res_type == "rural":
            failed_criteria.append("Residence mismatch: Scheme applies exclusively to urban residents/workers.")
        elif user_res_type == "urban":
            reasons.append("Urban residence eligibility verified.")
        else:
            review_required_fields.append("residence_type")
            failed_criteria.append("Confirm urban residence/workplace eligibility.")

    # 10C. Widow-exclusive Schemes (skip multi-group OR schemes covering elderly/farmers too)
    if "widows" in tg_lower and not (tg_lower & {"elderly", "senior_citizens", "small_farmers"}):
        if user_gender in ["male", "boy"]:
            failed_criteria.append("Not eligible: Scheme is specifically for widow beneficiaries.")
        elif user_marital == "widowed":
            reasons.append("Widow beneficiary status verified.")
        elif user_marital in ["single", "married", "divorced"]:
            failed_criteria.append("Not eligible: Scheme requires widowed marital status.")
        else:
            review_required_fields.append("marital_status")
            failed_criteria.append("Confirm widow beneficiary status for final eligibility.")

    # 10D. Maternity / Pregnancy Schemes
    if tg_lower & {"pregnant_women", "lactating_mothers"}:
        if user_gender in ["male", "boy"]:
            failed_criteria.append("Not eligible: Maternal scheme applies to pregnant women / lactating mothers.")
        else:
            review_required_fields.append("maternity_status")
            failed_criteria.append("Maternity / pregnancy verification required for final benefit eligibility.")

    # 10E. Condition-specific medical & specialized merit/orphan programs
    if "tb_patients" in tg_lower:
        review_required_fields.append("medical_condition")
        failed_criteria.append("Requires confirmed TB patient registration under Nikshay.")

    if tg_lower & {"orphans", "covid_orphaned_children", "martyr_children"}:
        review_required_fields.append("special_category")
        failed_criteria.append("Requires verification of orphan, parent-loss, or armed forces martyr ward status.")

    if tg_lower & {"women_in_distress", "violence_affected_women"}:
        review_required_fields.append("special_category")
        failed_criteria.append("Crisis support scheme requires specific distress/support case verification.")

    # 10F. Combined Woman OR SC/ST entrepreneur schemes (e.g. Stand-Up India)
    if "women_entrepreneurs" in tg_lower and "sc_st_entrepreneurs" in tg_lower:
        if user_gender in ["female", "woman", "women", "girl"] or user_soc in ["sc", "st"]:
            reasons.append("Eligible under Women / SC / ST entrepreneurship criteria.")
        elif user_soc in ["general", "obc", "ews", "minority"] and user_gender in ["male", "boy"]:
            failed_criteria.append("Stand-Up India is reserved for Woman or SC/ST entrepreneurs.")
        else:
            review_required_fields.append("social_category")
            failed_criteria.append("Stand-Up India requires borrower to be a Woman or SC/ST entrepreneur.")

    # 10G. BPL / Destitute Schemes without explicit income_limit
    if (tg_lower & {"bpl_families", "bpl_households", "bpl_seniors", "destitute_seniors", "poor_women", "bpl_girl_children"}) and income_limit is None:
        if user_income is not None and user_income > 300000:
            failed_criteria.append(
                f"Income exceeds typical BPL/SECC low-income thresholds (household income ₹{user_income:,.0f})."
            )
        else:
            review_required_fields.append("bpl_status")
            failed_criteria.append("Confirm BPL / SECC / Antyodaya ration-card eligibility as per official guidelines.")

    # Check if ALL failures are missing/conditional verification requests
    if len(failed_criteria) > 0:
        if len(review_required_fields) > 0 and len(review_required_fields) >= len(failed_criteria):
            return EligibilityEvaluationResult(
                status="REVIEW_REQUIRED",
                eligible=False,
                reasons=reasons,
                failed_criteria=failed_criteria,
                review_required_fields=review_required_fields
            )
        all_are_review = len(review_required_fields) > 0 and all(
            any(field in fc.lower() for field in review_required_fields)
            or "additional information required" in fc.lower()
            or "confirm" in fc.lower()
            or "verification required" in fc.lower()
            for fc in failed_criteria
        )
        if all_are_review:
            return EligibilityEvaluationResult(
                status="REVIEW_REQUIRED",
                eligible=False,
                reasons=reasons,
                failed_criteria=failed_criteria,
                review_required_fields=review_required_fields
            )
        return EligibilityEvaluationResult(
            status="INELIGIBLE",
            eligible=False,
            reasons=[],
            failed_criteria=failed_criteria,
            review_required_fields=review_required_fields
        )

    return EligibilityEvaluationResult(
        status="ELIGIBLE",
        eligible=True,
        reasons=reasons,
        failed_criteria=[],
        review_required_fields=[]
    )


def score_scheme_relevance(
    scheme: Dict[str, Any],
    profile: UserProfile,
    goal: UserGoal,
    preferences: UserPreferences,
    elig_reasons: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """Compute explainable goal, profile, budget, horizon, liquidity, and tax relevance."""
    fin = scheme.get("financial", {})
    benefits = scheme.get("benefits", {})
    liquidity = scheme.get("liquidity", {})
    ver = scheme.get("verification", {})
    ownership = scheme.get("ownership", {})

    scheme_id = str(scheme.get("scheme_id", "")).lower().strip()
    category = str(scheme.get("category", "")).upper()
    cat_lower = category.lower()
    sub_cat = str(scheme.get("sub_category", "")).lower()
    scheme_type = str(scheme.get("scheme_type", "")).lower()

    target_goal = (goal.goal or "").lower().strip()
    scheme_goals = [str(g).lower() for g in scheme.get("goals", [])]
    suitable_goals = [str(g).lower() for g in scheme.get("recommendation", {}).get("suitable_goals", [])]
    all_scheme_goals = set(scheme_goals + suitable_goals)
    tg_set = {str(tg).lower() for tg in scheme.get("target_groups", [])}

    user_occ = str(profile.occupation or "").lower().strip()
    user_persona = str(profile.persona or profile.life_stage or "").lower().strip()
    user_gender = str(profile.gender or "").lower().strip()
    user_income = profile.annual_income if profile.annual_income is not None else profile.income

    min_contrib = fin.get("minimum_contribution")
    max_contrib = fin.get("maximum_contribution")
    has_deposit_feature = min_contrib is not None or "savings" in cat_lower or "deposit" in scheme_type
    has_tax_benefit = bool(benefits.get("tax_benefit"))
    tax_text = str(benefits.get("tax_benefit") or "").lower()

    equiv_goals = _GOAL_EQUIVALENTS.get(target_goal, {target_goal})
    other_goals_raw = getattr(goal, "other_goals", None) or getattr(goal, "secondary_goals", None) or []
    secondary_goals = [
        str(og).lower().strip()
        for og in other_goals_raw
        if og and str(og).lower().strip() != target_goal
    ]
    goal_details = getattr(preferences, "goal_details", None) or {}
    if not isinstance(goal_details, dict):
        goal_details = {}

    is_minor = profile.saving_for in ["minor", "children", "daughter", "son", "child"]
    is_student_user = ("student" in user_occ) or (user_persona in ["students", "student"]) or getattr(profile, "is_student", False)
    is_unemployed_user = ("unemployed" in user_occ) or ("job_seeker" in user_occ) or ("seeker" in user_occ) or (user_persona in ["unemployed", "job_seeker"]) or getattr(profile, "is_unemployed", False)
    is_farmer_user = ("farmer" in user_occ) or ("agri" in user_occ) or (user_persona in ["farmers", "rural"])
    is_woman_user = (user_gender in ["female", "woman", "women", "girl"]) or (user_persona == "women")
    is_senior_user = (profile.age is not None and profile.age >= 60) or ("retire" in user_occ) or (user_persona in ["seniors", "senior_citizen", "senior"])

    # Awareness/advocacy programs should not outrank concrete direct-benefit schemes
    is_awareness_campaign = ("awareness" in scheme_type) or (scheme_id == "bbbp_001")

    goal_match = 15.0
    if is_unemployed_user and target_goal in ["business", "employment", "msme", "self_employment"] and (cat_lower == "employment" or "employment" in all_scheme_goals or "skill_development" in all_scheme_goals) and cat_lower != "health":
        goal_match = 100.0
    elif target_goal in ["business", "employment", "msme", "self_employment"] and "tb_patients" in tg_set:
        goal_match = 20.0
    elif target_goal in all_scheme_goals or bool(all_scheme_goals & equiv_goals):
        goal_match = 100.0 if target_goal in all_scheme_goals else 95.0
    elif target_goal == "tax" and (has_tax_benefit and any(k in tax_text for k in ["80c", "80ccd", "eee", "exempt", "deduction"])):
        goal_match = 96.0
    elif target_goal in ["business", "msme", "self_employment"]:
        if is_unemployed_user and ("employment" in all_scheme_goals or "skill_development" in all_scheme_goals or cat_lower == "employment"):
            goal_match = 96.0
        elif any(k in cat_lower for k in ["business", "credit"]):
            goal_match = 92.0
        elif is_woman_user and cat_lower == "women" and ("business" in str(all_scheme_goals) or "livelihood" in str(all_scheme_goals)):
            goal_match = 90.0
    elif target_goal in ["education", "child_education"]:
        if is_minor and (cat_lower == "education" or "child_education" in all_scheme_goals or "education" in all_scheme_goals):
            goal_match = 100.0 if (cat_lower == "education" or scheme_id == "ssy_001") else 95.0
        elif "education" in cat_lower or "skill" in sub_cat:
            goal_match = 92.0
        elif is_minor and "long_term_savings" in all_scheme_goals:
            # Generic long-term savings without education mandate stay supplementary (closest_fits)
            goal_match = 48.0
    elif target_goal == "farming" and cat_lower == "agriculture":
        goal_match = 96.0
    elif target_goal == "wealth":
        # Long-term savings/investment products receive strong relevance
        # through _GOAL_EQUIVALENTS above.
        # Short-term savings are useful alternatives, but are not equivalent
        # to a long-term wealth-building product.
        if "short_term_savings" in all_scheme_goals and cat_lower == "savings":
            goal_match = 72.0
        elif "monthly_income" in all_scheme_goals and cat_lower == "savings":
            # Income-generating products are supplementary to wealth accumulation.
            goal_match = 58.0
        elif cat_lower == "savings" and scheme_type == "savings":
            # Savings products without a declared long-term purpose remain
            # relevant alternatives, not automatic strong wealth matches.
            goal_match = 68.0
        elif (
            is_woman_user
            and not is_minor
            and cat_lower == "women"
            and "pregnant_women" in tg_set
            and "lactating_mothers" in tg_set
        ):
            # Maternity benefits are conditional support, not wealth products.
            # Keep them eligible for potential review, never a strong wealth match.
            goal_match = 60.0
        elif is_woman_user and cat_lower == "women" and (
            "business" in all_scheme_goals or "livelihood_support" in all_scheme_goals
        ):
            # Women's livelihood programs may support earning capacity,
            # but are not automatically wealth accumulation products.
            goal_match = 55.0
        elif user_occ in ["business", "self"] and cat_lower == "business":
            goal_match = 65.0
    elif target_goal == "retirement" and cat_lower in ["pension", "senior_citizen"]:
        goal_match = 95.0
    elif target_goal == "health" and cat_lower == "health":
        goal_match = 100.0 if (is_minor and bool(tg_set & _CHILD_ONLY_GROUPS)) else 95.0
    elif target_goal == "housing" and cat_lower == "housing":
        goal_match = 95.0
    elif target_goal == "emergency" and (liquidity.get("level") == "high" or cat_lower in ["health", "savings"]):
        goal_match = 82.0
    elif target_goal == "marriage":
        if "marriage" in all_scheme_goals:
            goal_match = 100.0
        elif "long_term_savings" in all_scheme_goals:
            # Generic savings can fund future marriage corpus as potential alternatives, never strong marriage schemes
            goal_match = 48.0
    elif target_goal in cat_lower or target_goal in sub_cat:
        goal_match = 90.0

    # Dedicated child-oriented boost so school/child programs outrank generic deposits on minor goals
    if is_minor and target_goal in ["education", "child_education"]:
        if cat_lower == "education" or scheme_id == "ssy_001":
            goal_match = 100.0
    elif is_minor and target_goal == "health":
        if cat_lower == "health" and bool(tg_set & _CHILD_ONLY_GROUPS):
            goal_match = 100.0
    elif is_minor and target_goal == "wealth":
        if scheme_id == "ssy_001":
            goal_match = 97.0

    # Student / Youth seeking education/skills: rank direct scholarships/skill schemes ahead of MSME portals or generic savings
    if target_goal == "education" and not is_minor and (is_student_user or is_unemployed_user):
        if cat_lower in ["education", "employment"]:
            goal_match = max(goal_match, 98.0)
        elif cat_lower in ["business", "savings"]:
            goal_match = min(goal_match, 68.0)

    # Awareness campaign should stay supplementary rather than top match
    if is_awareness_campaign:
        goal_match = min(goal_match, 52.0 if target_goal in ["education", "child_education", "marriage", "wealth"] else 40.0)

    # Profile & Jurisdiction Relevance Strength (0 - 100)
    eligibility_strength = 85.0
    from app.services.jurisdictions import normalize_jurisdiction
    norm_user_state = normalize_jurisdiction(profile.state) if profile.state else None
    norm_scheme_state = normalize_jurisdiction(ownership.get("state")) if ownership.get("state") else None
    state_boost = 0.0
    if norm_user_state and norm_scheme_state and norm_user_state.lower() == norm_scheme_state.lower():
        eligibility_strength += 10.0
        state_boost = 3.0

    if is_minor and (cat_lower == "education" or bool(tg_set & _CHILD_ONLY_GROUPS)):
        eligibility_strength += 5.0
    elif is_student_user and (cat_lower == "education" or bool(tg_set & _STUDENT_AUDIENCE_GROUPS)):
        eligibility_strength += 5.0
    elif is_farmer_user and cat_lower == "agriculture":
        eligibility_strength += 5.0
    elif is_woman_user and (cat_lower == "women" or "women_empowerment" in all_scheme_goals or "women" in str(tg_set)):
        eligibility_strength += 5.0
    elif is_senior_user and cat_lower in ["senior_citizen", "pension"]:
        eligibility_strength += 5.0
    elif is_unemployed_user and cat_lower in ["employment", "business"]:
        eligibility_strength += 5.0
    elif user_income is not None and user_income <= 250000 and cat_lower in ["housing", "health", "social_security"]:
        eligibility_strength += 5.0

    eligibility_strength = min(100.0, eligibility_strength)

    # Budget Fit (0 - 100): compare only compatible contribution periods.
    # A monthly budget cannot prove that a one-time lump sum is available.
    user_budget = float(preferences.monthly_budget) if preferences.monthly_budget is not None else 2000.0
    budget_match, budget_frequency = _calculate_budget_match(fin, user_budget)

    # Time Horizon Match (0 - 100)
    user_horizon = int(preferences.horizon_years) if preferences.horizon_years is not None else 10
    lock_in_years = fin.get("lock_in_years")
    if lock_in_years is None:
        lock_in_str = str(fin.get("lock_in", "")).lower()
        if "15" in lock_in_str:
            lock_in_years = 15
        elif "21" in lock_in_str:
            lock_in_years = 21
        elif "5" in lock_in_str:
            lock_in_years = 5
        elif "60" in lock_in_str:
            lock_in_years = max(0, 60 - (profile.age or 30))
        else:
            lock_in_years = 0

    if lock_in_years <= user_horizon:
        horizon_match = 100.0
    else:
        diff = lock_in_years - user_horizon
        horizon_match = max(35.0, 100.0 - (diff * 7.0))

    # Liquidity Match (0 - 100)
    user_liq = (preferences.liquidity_preference or "medium").lower()
    scheme_liq = str(liquidity.get("level", "medium")).lower()
    if user_liq == scheme_liq:
        liquidity_match = 100.0
    elif user_liq == "low":
        liquidity_match = 95.0
    elif user_liq == "high" and scheme_liq == "low":
        liquidity_match = 45.0
    else:
        liquidity_match = 75.0

    # Tax Preference Match (0 - 100)
    user_tax_pref = preferences.tax_preference if preferences.tax_preference is not None else True
    if user_tax_pref:
        tax_match = 100.0 if has_tax_benefit else 65.0
    else:
        tax_match = 85.0

    # Secondary ("Other") Goals support bonus (primary goal still dominates strong ranking)
    matched_secondary: List[str] = []
    for sec_g in secondary_goals:
        sec_equiv = _GOAL_EQUIVALENTS.get(sec_g, {sec_g})
        sec_hit = (
            sec_g in all_scheme_goals
            or bool(all_scheme_goals & sec_equiv)
            or (sec_g == "tax" and has_tax_benefit and any(k in tax_text for k in ["80c", "80ccd", "eee", "exempt", "deduction"]))
            or (sec_g == "health" and cat_lower == "health")
            or (
                sec_g == "wealth"
                and cat_lower == "savings"
                and scheme_type == "savings"
                and (
                    "long_term_savings" in all_scheme_goals
                    or "short_term_savings" in all_scheme_goals
                )
            )
            or (sec_g == "retirement" and cat_lower in ["pension", "senior_citizen"])
            or (sec_g == "employment" and cat_lower == "employment")
            or (sec_g == "business" and cat_lower == "business")
            or (sec_g == "housing" and cat_lower == "housing")
            or (sec_g == "farming" and cat_lower == "agriculture")
            or (sec_g == "emergency" and (liquidity.get("level") == "high" or cat_lower in ["health", "savings"]))
            or (sec_g in {"education", "child_education"} and (cat_lower == "education" or scheme_id == "ssy_001"))
        )
        if sec_hit:
            matched_secondary.append(sec_g)
    secondary_boost = min(8.0, 4.0 * len(matched_secondary)) if matched_secondary else 0.0

    # Goal-specific preference detail nuance (secondary tie-breaking, never overrides eligibility)
    detail_boost = 0.0
    scholarship_focus = str(goal_details.get("scholarshipFocus") or "").lower()
    if target_goal in {"education", "child_education"} and scholarship_focus:
        is_loan_scheme = ("loan" in scheme_id) or ("loan" in sub_cat) or ("loan" in scheme_type) or ("vidyalakshmi" in scheme_id)
        if scholarship_focus == "education_loans" and is_loan_scheme:
            detail_boost += 4.0
        elif scholarship_focus == "scholarships_grants" and not is_loan_scheme and cat_lower == "education":
            detail_boost += 3.0

    health_priority = str(goal_details.get("healthPriority") or "").lower()
    if target_goal == "health" and health_priority:
        if health_priority == "hospitalisation_cover" and ("pmjay" in scheme_id or "insurance" in sub_cat or "health" in cat_lower):
            detail_boost += 3.0
        elif health_priority == "preventive_nutrition" and any(k in scheme_id or k in sub_cat for k in ["rbsk", "poshan", "nutrition", "icds", "screening"]):
            detail_boost += 4.0

    risk_pref = str(goal_details.get("riskPreference") or "").lower()
    if risk_pref == "growth_market_linked" and ("sgb" in scheme_id or "nps" in scheme_id):
        detail_boost += 4.0
    elif risk_pref == "sovereign_guaranteed" and cat_lower in ["savings", "pension"]:
        detail_boost += 2.0

    tax_regime = str(goal_details.get("taxRegime") or "").lower()
    if tax_regime == "old_regime" and has_tax_benefit:
        detail_boost += 2.5

    total_fit_score = round(
        min(
            100.0,
            (goal_match * 0.40) +
            (eligibility_strength * 0.20) +
            (budget_match * 0.15) +
            (horizon_match * 0.10) +
            (liquidity_match * 0.10) +
            (tax_match * 0.05) +
            state_boost +
            secondary_boost +
            detail_boost
        ),
        1,
    )

    why_this_fits: List[str] = []
    if goal_match >= 90:
        why_this_fits.append(f"Aligns with your '{goal.goal}' goal ({category.replace('_', ' ').title()}).")
    elif goal_match >= 60:
        why_this_fits.append(f"Relevant to your '{goal.goal}' objective and profile needs.")
    if matched_secondary:
        why_this_fits.append(
            f"Also supports your secondary goal(s): {', '.join(g.replace('_', ' ').title() for g in matched_secondary)}."
        )
    if tax_regime == "old_regime" and has_tax_benefit:
        why_this_fits.append("Compatible with Old Tax Regime statutory deduction evaluation (verify individual limits).")
    elif tax_regime == "new_regime" and has_tax_benefit and "80c" in tax_text:
        why_this_fits.append("Tax note: Section 80C deductions generally apply under Old Tax Regime; verify current tax rules.")
    if norm_user_state and norm_scheme_state and norm_user_state.lower() == norm_scheme_state.lower():
        why_this_fits.append(f"State-specific scheme for {norm_scheme_state}.")
    elif not norm_scheme_state:
        why_this_fits.append("Central Government scheme available across India.")
    if elig_reasons:
        why_this_fits.append(f"Profile criteria checked: {elig_reasons[0]}")
    if budget_match >= 90 and min_contrib is not None:
        if budget_frequency == "monthly":
            why_this_fits.append(f"Your monthly budget (₹{user_budget:,.0f}/mo) meets the stated monthly minimum contribution.")
        elif budget_frequency == "quarterly":
            why_this_fits.append(f"Your estimated quarterly saving capacity (Rs. {user_budget * 3:,.0f}/quarter) meets the stated quarterly minimum contribution.")
        elif budget_frequency == "half_yearly":
            why_this_fits.append(f"Your estimated half-yearly saving capacity (Rs. {user_budget * 6:,.0f}/half-year) meets the stated half-yearly minimum contribution.")
        elif budget_frequency == "annual":
            why_this_fits.append(f"Your estimated annual saving capacity (₹{user_budget * 12:,.0f}/year) meets the stated annual minimum contribution.")
    if has_tax_benefit and user_tax_pref:
        why_this_fits.append(f"Tax provisions: {benefits.get('tax_benefit')}.")
    if ver.get("source_authority"):
        why_this_fits.append(f"Source authority: {ver.get('source_authority')}.")

    return {
        "fit_score": total_fit_score,
        "goal_match": goal_match,
        "eligibility_strength": eligibility_strength,
        "budget_match": budget_match,
        "horizon_match": horizon_match,
        "liquidity_match": liquidity_match,
        "tax_match": tax_match,
        "why_this_fits": why_this_fits,
    }


def evaluate_scheme_fit(
    scheme: Dict[str, Any],
    profile: UserProfile,
    goal: UserGoal,
    preferences: UserPreferences,
    weights: Optional[Dict[str, float]] = None
) -> ScoredScheme:
    """
    Two-Stage Recommendation Engine:
    Stage 1: Hard deterministic eligibility filter (ELIGIBLE / INELIGIBLE / REVIEW_REQUIRED).
    Stage 2: Explainable Fit-Score (0-100) ONLY for ELIGIBLE schemes.
    """
    elig_res = evaluate_eligibility(scheme, profile, goal)

    ver = scheme.get("verification", {})
    ownership = scheme.get("ownership", {})
    scheme_id = str(scheme.get("scheme_id", ""))
    name = scheme.get("name", "")
    category = str(scheme.get("category", "")).upper()
    sub_cat = str(scheme.get("sub_category", ""))
    short_name = scheme.get("short_name") or (name if isinstance(name, str) else name.get("en", ""))
    key_conditions = build_key_eligibility_conditions(scheme)

    verified_source = {
        "source_authority": ver.get("source_authority") or ownership.get("ministry") or "Government of India",
        "official_url": ver.get("official_url") or "https://india.gov.in",
        "last_verified": ver.get("last_verified"),
        "status": ver.get("status", "VERIFIED")
    }

    if not elig_res.eligible:
        is_review = elig_res.status == "REVIEW_REQUIRED"
        return ScoredScheme(
            scheme_id=scheme_id,
            name=name,
            short_name=short_name,
            category=category,
            sub_category=sub_cat,
            scheme_type=scheme.get("scheme_type"),
            ownership=sanitize_mongo_value(ownership),
            status=elig_res.status,
            fit_score=0.0,
            goal_match=0.0,
            eligibility_strength=0.0,
            budget_match=0.0,
            horizon_match=0.0,
            liquidity_match=0.0,
            tax_match=0.0,
            why_this_fits=[],
            match_tier="potential" if is_review else "ineligible",
            missing_information=elig_res.failed_criteria if is_review else [],
            key_eligibility_conditions=key_conditions,
            eligibility_summary={
                "status": elig_res.status,
                "reasons": elig_res.reasons,
                "failed_criteria": elig_res.failed_criteria,
                "review_required_fields": elig_res.review_required_fields
            },
            verified_source=verified_source,
            scheme=sanitize_mongo_doc(scheme)
        )

    rel = score_scheme_relevance(scheme, profile, goal, preferences, elig_res.reasons)
    match_tier = "strong" if (rel["fit_score"] >= 60.0 and rel["goal_match"] >= 55.0) else "potential"

    return ScoredScheme(
        scheme_id=scheme_id,
        name=name,
        short_name=short_name,
        category=category,
        sub_category=sub_cat,
        scheme_type=scheme.get("scheme_type"),
        ownership=sanitize_mongo_value(ownership),
        status="ELIGIBLE",
        fit_score=rel["fit_score"],
        goal_match=rel["goal_match"],
        eligibility_strength=rel["eligibility_strength"],
        budget_match=rel["budget_match"],
        horizon_match=rel["horizon_match"],
        liquidity_match=rel["liquidity_match"],
        tax_match=rel["tax_match"],
        why_this_fits=rel["why_this_fits"],
        match_tier=match_tier,
        missing_information=[],
        key_eligibility_conditions=key_conditions,
        eligibility_summary={
            "status": "ELIGIBLE",
            "reasons": elig_res.reasons,
            "failed_criteria": [],
            "review_required_fields": []
        },
        verified_source=verified_source,
        scheme=sanitize_mongo_doc(scheme)
    )
