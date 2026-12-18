import os
import sys
from fastapi.testclient import TestClient

backend_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

from app.main import app

client = TestClient(app)


def _post_rec(profile, goal, preferences=None):
    prefs = preferences or {"monthly_budget": 1500.0, "horizon_years": 5, "liquidity_preference": "medium", "tax_preference": True}
    goal_payload = goal if isinstance(goal, dict) else {"goal": goal}
    res = client.post("/api/recommendations", json={"profile": profile, "goal": goal_payload, "preferences": prefs})
    assert res.status_code == 200
    return res.json()


def test_default_parents_minor_returns_multiple_relevant_schemes_not_only_bbbp():
    data = _post_rec(
        {
            "persona": "parents",
            "life_stage": "parents",
            "saving_for": "minor",
            "age": 25,
            "gender": "all",
            "residency_status": "resident",
            "state": None,
            "annual_income": 350000,
            "occupation": "salaried",
            "child_age": 6,
            "has_guardian": True,
        },
        goal="education",
        preferences={"monthly_budget": 2000.0, "horizon_years": 10},
    )
    recs = data["recommendations"]
    rec_ids = [r["scheme_id"] for r in recs]
    assert len(recs) >= 3
    assert rec_ids != ["bbbp_001"]
    assert "bbbp_001" not in rec_ids[:3]
    # Required card metadata fields present honestly
    top = recs[0]
    assert top["jurisdiction_label"] == "Central Government"
    assert top["verification_status"] == "VERIFIED"
    assert top["official_url"].startswith("http")
    assert isinstance(top["key_eligibility_conditions"], list)
    assert len(top["key_eligibility_conditions"]) >= 1


def test_student_education_profile_and_social_category_separation():
    base_student = {
        "persona": "students",
        "life_stage": "students",
        "saving_for": "self",
        "age": 20,
        "gender": "all",
        "residency_status": "resident",
        "state": "Rajasthan",
        "annual_income": 180000,
        "occupation": "student",
    }
    data = _post_rec(base_student, goal="education", preferences={"monthly_budget": 500.0, "horizon_years": 5})
    strong_ids = {r["scheme_id"] for r in data["recommendations"]}
    potential_ids = {p["scheme_id"] for p in data["closest_fits"]}

    assert len(strong_ids) >= 3
    assert "edu_pm_vidyalaxmi_001" in strong_ids or "edu_nmmss_001" in strong_ids
    # Category-specific scholarships require verification when social_category is unset
    assert "edu_pms_sc_001" not in strong_ids
    assert "edu_pms_sc_001" in potential_ids
    # Unconfirmed Stage 1A verification record must never be recommended
    assert "edu_csss_001" not in strong_ids
    assert "edu_csss_001" not in potential_ids

    # Providing SC category promotes SC scholarship and excludes ST/OBC/Minority
    sc_data = _post_rec({**base_student, "social_category": "sc"}, goal="education", preferences={"monthly_budget": 500.0, "horizon_years": 5})
    sc_strong_ids = {r["scheme_id"] for r in sc_data["recommendations"]}
    sc_pot_ids = {p["scheme_id"] for p in sc_data["closest_fits"]}
    assert "edu_pms_sc_001" in sc_strong_ids
    assert "edu_pms_st_001" not in sc_strong_ids and "edu_pms_st_001" not in sc_pot_ids


def test_farmer_agriculture_profile_includes_maharashtra_and_central_schemes():
    data = _post_rec(
        {
            "persona": "farmers",
            "life_stage": "farmers",
            "saving_for": "self",
            "age": 38,
            "gender": "male",
            "residency_status": "resident",
            "state": "Maharashtra",
            "annual_income": 150000,
            "occupation": "farmer",
        },
        goal="farming",
        preferences={"monthly_budget": 1000.0, "horizon_years": 5},
    )
    recs = data["recommendations"]
    rec_ids = {r["scheme_id"] for r in recs}
    assert len(recs) >= 5
    assert any(r["state"] == "Maharashtra" for r in recs)
    assert "pmkisan_001" in rec_ids
    assert all(r["state"] in ("All India", "Maharashtra") for r in recs)
    assert all(r["category"] == "AGRICULTURE" for r in recs[:5])


def test_woman_financial_assistance_profile():
    data = _post_rec(
        {
            "persona": "women",
            "life_stage": "women",
            "saving_for": "self",
            "age": 28,
            "gender": "female",
            "residency_status": "resident",
            "state": "Karnataka",
            "annual_income": 200000,
            "occupation": "homemaker",
        },
        goal="wealth",
    )
    recs = data["recommendations"]
    strong_ids = {r["scheme_id"] for r in recs}
    pot_ids = {p["scheme_id"] for p in data["closest_fits"]}
    assert len(recs) >= 4
    # Student scholarships and minor-only child bonds must not appear as strong matches
    assert "edu_pms_sc_001" not in strong_ids
    assert "wmn_kar_bhagyalakshmi_001" not in strong_ids
    # Maternity schemes require pregnancy verification -> potential tier, not guaranteed strong
    assert "pmmvy_001" not in strong_ids
    assert "pmmvy_001" in pot_ids


def test_senior_citizen_pension_profile():
    data = _post_rec(
        {
            "persona": "seniors",
            "life_stage": "seniors",
            "saving_for": "self",
            "age": 65,
            "gender": "all",
            "residency_status": "resident",
            "state": "Delhi",
            "annual_income": 240000,
            "occupation": "retired",
        },
        goal="retirement",
        preferences={"monthly_budget": 2000.0, "horizon_years": 5},
    )
    strong_ids = {r["scheme_id"] for r in data["recommendations"]}
    pot_ids = {p["scheme_id"] for p in data["closest_fits"]}
    assert {"scss_001", "nps_001", "pomis_001"} <= strong_ids
    assert "pmvvy_001" not in strong_ids and "pmvvy_001" not in pot_ids  # Closed scheme excluded
    assert "ignoaps_001" in pot_ids  # BPL senior scheme needs BPL confirmation


def test_unemployed_youth_employment_and_enterprise_profile():
    data = _post_rec(
        {
            "persona": "students",
            "life_stage": "students",
            "saving_for": "self",
            "age": 22,
            "gender": "male",
            "residency_status": "resident",
            "state": "Uttar Pradesh",
            "annual_income": 120000,
            "occupation": "unemployed",
        },
        goal="business",
        preferences={"monthly_budget": 500.0, "horizon_years": 3},
    )
    strong_ids = {r["scheme_id"] for r in data["recommendations"]}
    pot_ids = {p["scheme_id"] for p in data["closest_fits"]}
    assert len(strong_ids) >= 5
    assert "biz_up_yuva_swarozgar_001" in strong_ids
    assert "pmkvy_001" in strong_ids
    assert "mudra_001" in strong_ids
    assert "hlth_nikshay_poshan_001" not in strong_ids and "hlth_nikshay_poshan_001" not in pot_ids
    assert "standupindia_001" in pot_ids  # Male without SC/ST confirmation


def test_low_income_household_residence_and_formal_exclusions():
    base_worker = {
        "persona": "workers",
        "life_stage": "workers",
        "saving_for": "self",
        "age": 32,
        "gender": "all",
        "residency_status": "resident",
        "state": None,
        "annual_income": 90000,
        "occupation": "unorganized",
    }
    data_unset = _post_rec(base_worker, goal="housing", preferences={"monthly_budget": 500.0, "horizon_years": 10})
    strong_unset = {r["scheme_id"] for r in data_unset["recommendations"]}
    pot_unset = {p["scheme_id"] for p in data_unset["closest_fits"]}
    assert "epf_001" not in strong_unset and "eps_001" not in strong_unset
    assert "pmay_u_001" in pot_unset or "pmay_g_001" in pot_unset

    # Specifying rural promotes rural housing and excludes urban-only housing
    data_rural = _post_rec({**base_worker, "residence_type": "rural"}, goal="housing", preferences={"monthly_budget": 500.0, "horizon_years": 10})
    strong_rural = {r["scheme_id"] for r in data_rural["recommendations"]}
    pot_rural = {p["scheme_id"] for p in data_rural["closest_fits"]}
    assert "pmay_g_001" in strong_rural
    assert "pmay_u_001" not in strong_rural and "pmay_u_001" not in pot_rural


def test_adult_myself_salaried_and_parents_context_exclude_scholarships_and_child_only():
    excluded_for_adult_self = {
        "edu_inspire_she_001",
        "edu_pmrf_001",
        "edu_csss_001",
        "edu_nmmss_001",
        "edu_aicte_pragati_001",
        "edu_samagra_shiksha_001",
        "edu_pm_poshan_001",
        "edu_pm_vidyalaxmi_001",
        "ssy_001",
        "bbbp_001",
        "wmn_kar_bhagyalakshmi_001",
        "biz_champions_001",
    }
    for persona in ("workers", "parents"):
        for goal in ("education", "wealth"):
            data = _post_rec(
                {
                    "persona": persona,
                    "life_stage": persona,
                    "saving_for": "self",
                    "age": 32,
                    "gender": "all",
                    "residency_status": "resident",
                    "annual_income": 500000,
                    "occupation": "salaried",
                },
                goal=goal,
                preferences={"monthly_budget": 2000.0, "horizon_years": 15},
            )
            strong_ids = {r["scheme_id"] for r in data["recommendations"]}
            pot_ids = {p["scheme_id"] for p in data["closest_fits"]}
            assert strong_ids.isdisjoint(excluded_for_adult_self), (
                f"Adult Myself ({persona}, {goal}) unexpectedly received strong student/child schemes: "
                f"{strong_ids & excluded_for_adult_self}"
            )
            assert pot_ids.isdisjoint({"edu_inspire_she_001", "edu_pmrf_001", "ssy_001", "bbbp_001"})
            if goal == "wealth":
                assert "ppf_001" in strong_ids
            else:
                assert len(strong_ids) > 0


def test_seniors_myself_and_guardian_required_semantics():
    seniors_data = _post_rec(
        {
            "persona": "seniors",
            "life_stage": "seniors",
            "saving_for": "self",
            "age": 65,
            "gender": "all",
            "residency_status": "resident",
            "annual_income": 300000,
            "occupation": "retired",
        },
        goal="retirement",
        preferences={"monthly_budget": 2000.0, "horizon_years": 5},
    )
    senior_strong = {r["scheme_id"] for r in seniors_data["recommendations"]}
    assert {"scss_001", "nps_001", "pomis_001"} <= senior_strong
    assert senior_strong.isdisjoint({"edu_inspire_she_001", "edu_pmrf_001", "ssy_001", "bbbp_001"})

    # Guardian-required minor schemes must allow minor+guardian but reject missing guardian or adult self
    minor_ok = _post_rec(
        {
            "persona": "parents",
            "life_stage": "parents",
            "saving_for": "minor",
            "age": 35,
            "child_age": 6,
            "has_guardian": True,
            "gender": "female",
            "residency_status": "resident",
            "annual_income": 500000,
            "occupation": "salaried",
        },
        goal="education",
        preferences={"monthly_budget": 2000.0, "horizon_years": 15},
    )
    minor_strong = {r["scheme_id"] for r in minor_ok["recommendations"]}
    assert "ssy_001" in minor_strong
    assert "epf_001" not in minor_strong
    assert "edu_pmrf_001" not in minor_strong  # PhD research fellowship must not match 6-yr-old child

    minor_no_guardian = _post_rec(
        {
            "persona": "parents",
            "life_stage": "parents",
            "saving_for": "minor",
            "age": 35,
            "child_age": 6,
            "has_guardian": False,
            "gender": "female",
            "residency_status": "resident",
            "annual_income": 500000,
            "occupation": "salaried",
        },
        goal="education",
        preferences={"monthly_budget": 2000.0, "horizon_years": 15},
    )
    assert "ssy_001" not in {r["scheme_id"] for r in minor_no_guardian["recommendations"]}


def test_genuine_student_and_broad_youth_employment_preserved():
    student_data = _post_rec(
        {
            "persona": "students",
            "life_stage": "students",
            "saving_for": "self",
            "age": 20,
            "gender": "female",
            "residency_status": "resident",
            "annual_income": 150000,
            "occupation": "student",
        },
        goal="education",
        preferences={"monthly_budget": 500.0, "horizon_years": 5},
    )
    student_strong = {r["scheme_id"] for r in student_data["recommendations"]}
    assert {"edu_inspire_she_001", "edu_pmrf_001", "edu_pm_vidyalaxmi_001"} <= student_strong
    assert "ssy_001" not in student_strong

    youth_data = _post_rec(
        {
            "persona": "workers",
            "life_stage": "workers",
            "saving_for": "self",
            "age": 24,
            "gender": "male",
            "residency_status": "resident",
            "residence_type": "rural",
            "annual_income": 120000,
            "occupation": "unemployed",
        },
        goal="employment",
        preferences={"monthly_budget": 500.0, "horizon_years": 3},
    )
    youth_strong = {r["scheme_id"] for r in youth_data["recommendations"]}
    assert {"pmkvy_001", "emp_ddu_gky_001", "emp_naps_001", "emp_shreyas_001"} <= youth_strong


def test_minor_recommendations_adapt_across_primary_goals_and_stay_consistent():
    minor_female = {
        "persona": "parents",
        "life_stage": "parents",
        "saving_for": "minor",
        "age": 35,
        "child_age": 6,
        "has_guardian": True,
        "gender": "female",
        "residency_status": "resident",
        "annual_income": 500000,
        "occupation": "salaried",
    }
    minor_male = {**minor_female, "gender": "male"}
    prefs = {"monthly_budget": 2000.0, "horizon_years": 15}

    # 1. Child + Education returns dedicated child education schemes, not generic RD/SGB deposits
    edu_res = _post_rec(minor_female, goal="education", preferences=prefs)
    edu_ids = [r["scheme_id"] for r in edu_res["recommendations"]]
    assert {"edu_samagra_shiksha_001", "edu_pm_poshan_001", "ssy_001", "ppf_001"} <= set(edu_ids)
    assert set(edu_ids).isdisjoint({"fin_po_rd_001", "fin_sgb_001", "fin_po_td_5yr_001", "kvp_001"})

    # 2. Child + Health returns real health/child-health schemes, not savings/bank/distress accounts
    hlth_res = _post_rec(minor_female, goal="health", preferences=prefs)
    hlth_ids = [r["scheme_id"] for r in hlth_res["recommendations"]]
    assert hlth_ids[0] == "hlth_rbsk_001"
    assert {"hlth_rbsk_001", "edu_pm_poshan_001", "hlth_pmabhim_001"} <= set(hlth_ids)
    assert set(hlth_ids).isdisjoint({"fin_po_savings_account_001", "fin_ippb_account_001", "wmn_one_stop_centre_001", "ssy_001"})

    # 3. Child + Wealth/Savings returns sovereign wealth/savings schemes
    wealth_res = _post_rec(minor_female, goal="wealth", preferences=prefs)
    wealth_ids = [r["scheme_id"] for r in wealth_res["recommendations"]]
    assert {"ppf_001", "fin_po_rd_001", "nsc_001"} <= set(wealth_ids)
    assert set(wealth_ids).isdisjoint({
        "edu_samagra_shiksha_001",
        "hlth_rbsk_001",
        "pmjdy_001",
        "hlth_abdm_001",
        "fin_ippb_account_001",
        "pomis_001",
        "wmn_mahila_ehaat_001",
    })

    # 4. Child + Marriage permits eligible female <=10 (ssy_001), denies female >10 and male child
    marriage_girl_ok = _post_rec(minor_female, goal="marriage", preferences=prefs)
    assert [r["scheme_id"] for r in marriage_girl_ok["recommendations"]] == ["ssy_001"]

    marriage_girl_overage = _post_rec({**minor_female, "child_age": 12}, goal="marriage", preferences=prefs)
    assert marriage_girl_overage["recommendation_type"] == "no_exact_match"
    assert marriage_girl_overage["recommendations"] == []

    marriage_boy = _post_rec(minor_male, goal="marriage", preferences=prefs)
    assert marriage_boy["recommendation_type"] == "no_exact_match"
    assert marriage_boy["recommendations"] == []
    assert any(c["scheme_id"] in {"fin_po_rd_001", "ppf_001"} for c in marriage_boy["closest_fits"])

    # 5 & 6. Goal transitions produce distinct strong rankings; returning to prior goal matches consistently
    assert edu_ids != hlth_ids
    assert hlth_ids != wealth_ids
    assert edu_ids != wealth_ids
    edu_repeat = _post_rec(minor_female, goal="education", preferences=prefs)
    assert [r["scheme_id"] for r in edu_repeat["recommendations"]] == edu_ids

    # 7. Genuine multi-goal schemes stay available across supported goals
    assert "ppf_001" in edu_ids and "ppf_001" in wealth_ids
    assert "edu_pm_poshan_001" in edu_ids and "edu_pm_poshan_001" in hlth_ids
    assert "ssy_001" in edu_ids and "ssy_001" in [r["scheme_id"] for r in marriage_girl_ok["recommendations"]]

    # 8. Eligible-but-unrelated schemes (e.g. COVID orphan PM CARES / maternity) do not enter strong matches
    assert "chld_pm_cares_children_001" not in set(edu_ids) | set(hlth_ids) | set(wealth_ids)
    assert "wmn_step_scheme_001" not in set(edu_ids) | set(hlth_ids) | set(wealth_ids)


def test_screenshot_parent_age25_child_age6_marriage_and_adult_marriage_and_operational_statuses():
    from app.engine import evaluate_eligibility, classify_operational_status
    from app.schemas import UserProfile, UserGoal

    # Child age 6, parent age 25, gender='all', Marriage, ₹250/mo -> must NOT surface SCSS age-60 or salaried worker errors
    minor_all = _post_rec(
        {
            "persona": "school_child",
            "life_stage": "school_child",
            "saving_for": "minor",
            "age": 25,
            "child_age": 6,
            "has_guardian": True,
            "gender": "all",
            "residency_status": "resident",
            "annual_income": 350000,
            "occupation": "salaried",
        },
        goal="marriage",
        preferences={"monthly_budget": 250.0, "horizon_years": 15},
    )
    assert minor_all["recommendation_type"] == "no_exact_match"
    assert minor_all["data_source"] == "backend_catalog"
    joined_reasons = " | ".join(minor_all["failed_reasons"]).lower()
    assert "minimum joining age is 60" not in joined_reasons
    assert "applicant is 'salaried'" not in joined_reasons
    assert any("girl child confirmation" in r.lower() for r in minor_all["failed_reasons"])
    # SSY requires girl child confirmation; SGB / PO RD / PPF must be clearly separated from welfare grants
    closest_by_id = {c["scheme_id"]: c for c in minor_all["closest_fits"]}
    assert "ssy_001" in closest_by_id
    assert closest_by_id["ssy_001"]["product_type"] == "government_savings"
    if "fin_sgb_001" in closest_by_id:
        assert closest_by_id["fin_sgb_001"]["product_type"] == "market_linked"

    # Adult Myself age 25 salaried Marriage -> honest no_exact_match without senior/worker noise
    adult_self_marriage = _post_rec(
        {
            "persona": "workers",
            "life_stage": "workers",
            "saving_for": "self",
            "age": 25,
            "gender": "all",
            "residency_status": "resident",
            "annual_income": 350000,
            "occupation": "salaried",
        },
        goal="marriage",
        preferences={"monthly_budget": 250.0, "horizon_years": 15},
    )
    assert adult_self_marriage["recommendation_type"] == "no_exact_match"
    assert adult_self_marriage["recommendations"] == []

    # Direct child age vs parent age separation check on SCSS (min_age=60) and Samagra Shiksha (3-18)
    scss = {
        "scheme_id": "scss_test",
        "name": {"en": "Senior Citizens Savings Scheme"},
        "category": "SENIOR_CITIZEN",
        "ownership": {"level": "central"},
        "verification": {"status": "VERIFIED", "last_verified": "2026-12-01", "official_url": "https://nsiindia.gov.in"},
        "status": {"active": True, "legacy": False, "recommendation_enabled": True},
        "eligibility": {"min_age": 60, "max_age": None, "gender": "all", "residency": "Resident Indian"},
    }
    res_minor_scss = evaluate_eligibility(
        scss,
        UserProfile(age=25, child_age=6, saving_for="minor", has_guardian=True, occupation="salaried", residency_status="resident"),
        UserGoal(goal="marriage"),
    )
    assert res_minor_scss.status == "INELIGIBLE"
    assert any("6 yrs" in fc and "minor beneficiary" in fc.lower() for fc in res_minor_scss.failed_criteria)

    # Operational status differentiation: operational_open, operational_applications_closed, unverified, discontinued
    open_scheme = {
        "scheme_id": "open_ut_test",
        "name": {"en": "Chandigarh Test Scholarship"},
        "category": "EDUCATION",
        "ownership": {"level": "ut", "state": "Chandigarh"},
        "verification": {"status": "VERIFIED", "last_verified": "2026-12-01", "official_url": "https://chd.gov.in"},
        "status": {"active": True, "legacy": False, "recommendation_enabled": True, "lifecycle_status": "active", "application_window_status": "open"},
        "application_url": "https://apply.chd.gov.in",
        "eligibility": {"min_age": 5, "max_age": 18, "gender": "all", "residency": "Resident Indian"},
    }
    closed_window_scheme = {
        **open_scheme,
        "scheme_id": "closed_win_test",
        "status": {"active": True, "legacy": False, "recommendation_enabled": True, "lifecycle_status": "active", "application_window_status": "closed"},
    }
    unverified_scheme = {
        **open_scheme,
        "scheme_id": "unverified_test",
        "verification": {"status": "UNVERIFIED"},
    }
    discontinued_scheme = {
        **open_scheme,
        "scheme_id": "disc_test",
        "status": {"active": False, "legacy": True, "lifecycle_status": "discontinued"},
    }
    assert classify_operational_status(open_scheme)["label"] == "Operational — Applications Open"
    assert classify_operational_status(closed_window_scheme)["label"] == "Operational — Applications Currently Closed"
    assert classify_operational_status(unverified_scheme)["label"] == "Status Not Verified"
    assert classify_operational_status(discontinued_scheme)["label"] == "Discontinued"

    minor_ut = UserProfile(age=35, child_age=10, saving_for="minor", has_guardian=True, state="Chandigarh", residency_status="resident")
    assert evaluate_eligibility(open_scheme, minor_ut).status == "ELIGIBLE"
    closed_eval = evaluate_eligibility(closed_window_scheme, minor_ut)
    assert closed_eval.status == "REVIEW_REQUIRED"
    assert "application_window" in closed_eval.review_required_fields
    assert evaluate_eligibility(unverified_scheme, minor_ut).status == "REVIEW_REQUIRED"
    assert evaluate_eligibility(discontinued_scheme, minor_ut).status == "INELIGIBLE"


def test_connected_primary_other_goals_and_life_stage_preferences_flow():
    # Minor Girl (Age 6): Primary Education + Other Goal Wealth + goal_details propagates cleanly
    girl_profile = {
        "persona": "school_child",
        "life_stage": "school_child",
        "saving_for": "minor",
        "age": 34,
        "child_age": 6,
        "child_gender": "female",
        "has_guardian": True,
        "gender": "female",
        "residency_status": "resident",
        "state": "Rajasthan",
        "occupation": "salaried",
    }
    resp = _post_rec(
        girl_profile,
        goal={"goal": "education", "other_goals": ["wealth", "health"]},
        preferences={
            "monthly_budget": 2500.0,
            "horizon_years": 15,
            "liquidity_preference": "low",
            "tax_preference": False,
            "goal_details": {"educationStage": "primary_middle", "scholarshipFocus": "both"},
        },
    )
    assert resp["recommendation_type"] == "exact_match"
    rec_ids = [r["scheme_id"] for r in resp["recommendations"]]
    assert any(sid in rec_ids for sid in ("ssy_001", "edu_samagra_shiksha_001", "ppf_001"))
    assert any(
        any("secondary goal" in mr.lower() for mr in r.get("match_reasons", []))
        for r in resp["recommendations"]
    )

    # Young Adult + Unemployed connected stages work cleanly without child leakage
    young_adult_res = _post_rec(
        {
            "persona": "young_adults",
            "life_stage": "young_adults",
            "saving_for": "self",
            "age": 24,
            "gender": "all",
            "occupation": "salaried",
            "annual_income": 450000,
            "residency_status": "resident",
        },
        goal={"goal": "wealth", "other_goals": ["tax"]},
        preferences={
            "monthly_budget": 3000.0,
            "horizon_years": 12,
            "tax_preference": True,
            "goal_details": {"wealthObjective": "financial_independence", "taxRegime": "old_regime"},
        },
    )
    assert young_adult_res["recommendation_type"] == "exact_match"
    ya_ids = [r["scheme_id"] for r in young_adult_res["recommendations"]]
    assert "ppf_001" in ya_ids
    assert "ssy_001" not in ya_ids

    unemployed_res = _post_rec(
        {
            "persona": "unemployed",
            "life_stage": "unemployed",
            "saving_for": "self",
            "age": 23,
            "gender": "male",
            "occupation": "unemployed",
            "annual_income": 120000,
            "residency_status": "resident",
        },
        goal={"goal": "employment", "other_goals": ["business"]},
        preferences={
            "monthly_budget": 500.0,
            "horizon_years": 2,
            "tax_preference": False,
            "goal_details": {"trainingGoal": "placement_linked_training"},
        },
    )
    assert unemployed_res["recommendation_type"] == "exact_match"
    assert len(unemployed_res["recommendations"]) >= 1

    # Student age 19 with explicit monthly_budget=0 preserves 0 budget and matches zero-fee education/scholarships
    student_zero_res = _post_rec(
        {
            "persona": "students",
            "life_stage": "students",
            "saving_for": "self",
            "age": 19,
            "gender": "female",
            "occupation": "student",
            "annual_income": 150000,
            "residency_status": "resident",
        },
        goal={"goal": "education", "other_goals": []},
        preferences={"monthly_budget": 0.0, "horizon_years": 4, "liquidity_preference": "high", "tax_preference": False},
    )
    assert student_zero_res["recommendation_type"] == "exact_match"
    assert len(student_zero_res["recommendations"]) >= 1

    # Compact schemes listing omits redundant raw subdocument while keeping default & detail full
    compact_res = client.get("/api/schemes?limit=5&compact=true")
    assert compact_res.status_code == 200
    compact_items = compact_res.json()
    assert len(compact_items) == 5
    assert all("raw" not in item for item in compact_items)
    full_res = client.get("/api/schemes/ppf_001")
    assert full_res.status_code == 200
    assert "raw" in full_res.json()
