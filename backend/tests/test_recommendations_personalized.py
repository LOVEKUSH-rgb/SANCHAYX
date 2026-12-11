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
    res = client.post("/api/recommendations", json={"profile": profile, "goal": {"goal": goal}, "preferences": prefs})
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
