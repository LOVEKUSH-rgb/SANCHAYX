"""
Stage 1A Data Accuracy Remediation & Nationwide Geographic Catalog Regression Tests.

Validates:
1. Lifecycle separation (total historical catalog vs active applicable vs closed/superseded/discontinued vs recommendation-eligible).
2. Preservation of original IDs and valid `superseded_by` successor relationships.
3. Unconfirmed scholarships marked `REVIEW_REQUIRED` (excluded from recommendation-eligible).
4. Telangana Cheyutha keeps documented operational rates (2016/4016) with review flag for proposed 4000 hike.
5. Canonical 28 States + 8 Union Territories catalog, Chandigarh UT mapping, Delhi `ut` classification.
6. API & deterministic engine behavior for historical warnings and discontinued benefits.
"""

import json
from pathlib import Path
from fastapi.testclient import TestClient

from app.main import app
from app.engine import evaluate_eligibility
from app.schemas import UserProfile, UserGoal
from app.free_benefits_engine import FreeBenefitUserProfile, evaluate_single_free_benefit
from app.services.jurisdictions import (
    INDIAN_STATES,
    INDIAN_UNION_TERRITORIES,
    ALL_JURISDICTIONS,
    normalize_jurisdiction,
    get_jurisdiction_level,
)
from app.services.profile_extractor import extract_state_from_text
from app.services.sakhi_free_benefits_handler import find_matching_free_benefits, handle_free_benefits_chat
from app.services.gemini_adapter import sakhi_adapter

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
client = TestClient(app)


def _load_master_schemes():
    return json.loads((DATA_DIR / "master_schemes.json").read_text(encoding="utf-8"))


def _load_free_benefits():
    return json.loads((DATA_DIR / "free_benefits_master.json").read_text(encoding="utf-8"))


def test_scheme_catalog_counts_and_lifecycle_separation():
    ms = _load_master_schemes()
    by_id = {s["scheme_id"]: s for s in ms}
    assert len(ms) == len(by_id), "Duplicate scheme_id detected"

    active_records = [
        s for s in ms
        if s.get("status", {}).get("active") is True and s.get("status", {}).get("legacy") is not True
    ]
    legacy_records = [
        s for s in ms
        if s.get("status", {}).get("legacy") is True
    ]
    closed_records = [
        s for s in legacy_records
        if s.get("status", {}).get("lifecycle_status") == "closed_to_new_applicants"
    ]
    superseded_records = [
        s for s in legacy_records
        if s.get("status", {}).get("lifecycle_status") == "superseded"
    ]
    recommendation_eligible = [
        s for s in active_records
        if s.get("status", {}).get("recommendation_enabled") is True
        and s.get("verification", {}).get("status") == "VERIFIED"
    ]
    review_required = [
        s for s in ms
        if s.get("verification", {}).get("status") == "REVIEW_REQUIRED"
    ]

    # Preserved historical catalog (184 original + 7 active successor records = 191)
    assert len(ms) >= 184
    assert len(ms) == len(active_records) + len(legacy_records)
    assert len(closed_records) == 2  # PMVVY & MSSC
    assert len(superseded_records) == 7  # Rajshree + 2 AP + 1 TS + 3 Odisha
    assert len(review_required) == 3  # CSSS, NFOBC, PM-YASASVI
    assert len(recommendation_eligible) == len(active_records) - len(review_required)

    # Every superseded_by must resolve to an active valid successor
    for old_s in superseded_records:
        succ_id = old_s["status"].get("superseded_by")
        assert succ_id and succ_id in by_id, f"{old_s['scheme_id']} missing valid successor {succ_id}"
        succ = by_id[succ_id]
        assert succ["status"]["active"] is True
        assert succ["status"]["legacy"] is False
        assert succ["verification"]["status"] == "VERIFIED"


def test_critical_11_remediations_and_unconfirmed_scholarships():
    ms = _load_master_schemes()
    by_id = {s["scheme_id"]: s for s in ms}
    fb = {b["benefit_id"]: b for b in _load_free_benefits()}

    # 1 & 2: PMVVY & MSSC closed to new applicants
    for sid, expected_closed in [("pmvvy_001", "2023-03-31"), ("wmn_mssc_001", "2025-03-31")]:
        rec = by_id[sid]
        assert rec["status"]["active"] is False
        assert rec["status"]["legacy"] is True
        assert rec["status"]["recommendation_enabled"] is False
        assert rec["status"]["lifecycle_status"] == "closed_to_new_applicants"
        assert rec["status"]["closed_date"] == expected_closed

    # 3: Naya Savera discontinued in Free Benefits
    naya = fb["CENTRAL-NAYA-SAVERA-FREE-COACHING"]
    assert naya["status"] == "discontinued"
    assert naya["recommendation_enabled"] is False
    assert "FY 2022-23" in str(naya.get("closed_date", ""))

    # 4-11 Superseded state schemes -> valid successors
    expected_transitions = {
        "wmn_raj_rajshree_001": "wmn_raj_lado_protsahan_001",
        "agri_ap_rythu_bharosa_001": "agri_ap_annadata_sukhibhava_001",
        "soc_ap_pension_kanuka_001": "soc_ap_ntr_bharosa_001",
        "agri_ts_rythu_bandhu_001": "agri_ts_rythu_bharosa_001",
        "hlth_odisha_bsky_001": "hlth_odisha_gjay_001",
        "agri_odisha_kalia_001": "agri_odisha_cm_kisan_001",
        "hsg_odisha_biju_pucca_ghar_001": "hsg_odisha_antyodaya_gruha_001",
    }
    for old_id, new_id in expected_transitions.items():
        assert by_id[old_id]["status"]["superseded_by"] == new_id
        assert by_id[old_id]["status"]["legacy"] is True
        assert by_id[new_id]["status"]["active"] is True

    # 8: Telangana Cheyutha keeps operational rates (2016 / 4016), flags 4000 hike for review
    cheyutha = by_id["soc_ts_asara_pension_001"]
    assert "cheyutha.telangana.gov.in" in cheyutha["verification"]["official_url"]
    assert cheyutha["benefits"]["amount"] == "2016-4016/month"
    assert "4,000" in cheyutha["verification"]["verification_note"]
    assert "proposed_general_pension_4000_pending_go" in cheyutha["status"].get("pending_review_fields", [])

    # Unconfirmed scholarships must be REVIEW_REQUIRED
    for sch_id in ("edu_csss_001", "edu_national_fellowship_obc_001", "edu_pm_yasasvi_001"):
        sch = by_id[sch_id]
        assert sch["verification"]["status"] == "REVIEW_REQUIRED"
        assert sch["status"]["recommendation_enabled"] is False
        assert sch["verification"]["last_verified"] is None


def test_canonical_28_states_and_8_uts_and_chandigarh():
    assert len(INDIAN_STATES) == 28
    assert len(INDIAN_UNION_TERRITORIES) == 8
    assert len(ALL_JURISDICTIONS) == 36

    # Fix Chandigarh mapping
    assert normalize_jurisdiction("Chandigarh") == "Chandigarh"
    assert get_jurisdiction_level("Chandigarh") == "ut"
    assert extract_state_from_text("I live in Chandigarh and want savings schemes") == "Chandigarh"
    assert extract_state_from_text("मैं चंडीगढ़ से हूँ") == "Chandigarh"
    assert extract_state_from_text("I live in Ludhiana, Punjab") == "Punjab"

    # Prevent accidental ASCII substring collisions like "up" in "set up" or "gaya" in "ho gaya"
    assert extract_state_from_text("I want to set up a small business") is None
    assert extract_state_from_text("I am from UP and need a loan") == "Uttar Pradesh"

    # Northeastern states & other UTs must resolve cleanly
    for place, expected_level in [
        ("Arunachal Pradesh", "state"),
        ("Manipur", "state"),
        ("Meghalaya", "state"),
        ("Mizoram", "state"),
        ("Nagaland", "state"),
        ("Sikkim", "state"),
        ("Tripura", "state"),
        ("Andaman and Nicobar Islands", "ut"),
        ("Dadra and Nagar Haveli and Daman and Diu", "ut"),
        ("Delhi", "ut"),
        ("Jammu and Kashmir", "ut"),
        ("Ladakh", "ut"),
        ("Lakshadweep", "ut"),
        ("Puducherry", "ut"),
    ]:
        assert normalize_jurisdiction(place) == place
        assert get_jurisdiction_level(place) == expected_level
        assert extract_state_from_text(f"Resident of {place}") == place

    # Check Delhi datasets fixed to level='ut'
    ms = {s["scheme_id"]: s for s in _load_master_schemes()}
    assert ms["hsg_delhi_dda_001"]["ownership"]["level"] == "ut"
    fb = {b["benefit_id"]: b for b in _load_free_benefits()}
    assert fb["DELHI-DHTESS"]["level"] == "ut"
    assert fb["DELHI-JBMPVY"]["level"] == "ut"


def test_api_lifecycle_endpoints_and_engine_guards():
    # Count endpoint separates total, active, legacy, and recommendation_eligible
    res_cnt = client.get("/api/schemes/count")
    assert res_cnt.status_code == 200
    c = res_cnt.json()
    assert c["total_schemes"] == c["active_schemes"] + c["legacy_schemes"]
    assert c["legacy_schemes"] == 9
    assert c["review_required_schemes"] == 3
    assert c["recommendation_eligible_schemes"] == c["active_schemes"] - c["review_required_schemes"]

    # Default /api/schemes returns active non-legacy schemes only
    res_active = client.get("/api/schemes?limit=300")
    assert res_active.status_code == 200
    active_ids = {s["scheme_id"] for s in res_active.json()}
    assert "pmvvy_001" not in active_ids
    assert "wmn_mssc_001" not in active_ids
    assert "wmn_raj_lado_protsahan_001" in active_ids

    # include_legacy=true exposes historical schemes with warnings
    res_all = client.get("/api/schemes?include_legacy=true&limit=300")
    assert res_all.status_code == 200
    all_ids = {s["scheme_id"] for s in res_all.json()}
    assert "pmvvy_001" in all_ids
    assert "wmn_mssc_001" in all_ids
    assert len(all_ids) == c["total_schemes"]

    # Direct historical lookup preserves record + transition metadata
    res_pmvvy = client.get("/api/schemes/pmvvy_001")
    assert res_pmvvy.status_code == 200
    pmvvy_data = res_pmvvy.json()
    assert pmvvy_data["legacy"] is True
    assert pmvvy_data["lifecycle_status"] == "closed_to_new_applicants"

    # Engine rejects legacy/closed & flags REVIEW_REQUIRED scholarships cleanly
    ms = {s["scheme_id"]: s for s in _load_master_schemes()}
    pmvvy_eval = evaluate_eligibility(ms["pmvvy_001"], UserProfile(age=65, gender="female"), UserGoal(goal="retirement"))
    assert pmvvy_eval.eligible is False
    assert pmvvy_eval.status == "INELIGIBLE"
    assert any("closed" in f.lower() for f in pmvvy_eval.failed_criteria)

    csss_eval = evaluate_eligibility(ms["edu_csss_001"], UserProfile(age=19, gender="female"), UserGoal(goal="education"))
    assert csss_eval.eligible is False
    assert csss_eval.status == "REVIEW_REQUIRED"

    # Discontinued Naya Savera must evaluate INELIGIBLE in Free Benefits engine and not appear in general searches
    fb = {b["benefit_id"]: b for b in _load_free_benefits()}
    naya_eval = evaluate_single_free_benefit(fb["CENTRAL-NAYA-SAVERA-FREE-COACHING"], FreeBenefitUserProfile(age=22, annual_family_income=200000))
    assert naya_eval.status == "INELIGIBLE"
    assert naya_eval.eligible is False

    # General minority/student free benefits search must exclude Naya Savera, while explicit query warns
    student_matches = find_matching_free_benefits("free scholarship for students")
    assert all(m["benefit_id"] != "CENTRAL-NAYA-SAVERA-FREE-COACHING" for m in student_matches)
    naya_chat = handle_free_benefits_chat("Tell me about Naya Savera scheme")
    assert "discontinued" in naya_chat.answer.lower()

    # Sakhi alias check for MSSC -> wmn_mssc_001 (not broken mssc_001)
    assert "wmn_mssc_001" in sakhi_adapter._extract_scheme_names("Tell me about Mahila Samman Savings Certificate")
    mssc_chat = sakhi_adapter.chat("Tell me about Mahila Samman Savings Certificate", language="en")
    assert "closed" in mssc_chat.answer.lower() or "march 31, 2025" in mssc_chat.answer.lower()


# ---------------------------------------------------------------------------
# Targeted Stage 1A Pre-Merge Remediation Regression Tests (Deterministic)
# ---------------------------------------------------------------------------

def test_remediation_mssc_how_to_apply_returns_closure_notice(monkeypatch):
    monkeypatch.setattr(sakhi_adapter, "client", None)
    monkeypatch.setattr(sakhi_adapter, "get_client", lambda: None)
    res = sakhi_adapter.chat("How to apply for Mahila Samman Savings Certificate?", language="en")
    lower = res.answer.lower()
    assert res.intent == "HOW_TO_APPLY"
    assert "applications closed" in lower
    assert "2025-03-31" in lower or "31 march 2025" in lower
    assert "continue" in lower
    assert "indiapost.gov.in" in lower
    assert "steps to apply" not in lower


def test_remediation_mssc_eligibility_returns_lifecycle_ineligible(monkeypatch):
    monkeypatch.setattr(sakhi_adapter, "client", None)
    monkeypatch.setattr(sakhi_adapter, "get_client", lambda: None)
    res = sakhi_adapter.chat(
        "Am I eligible for Mahila Samman Savings Certificate?",
        language="en",
        context={"profile": {"age": 30, "gender": "female", "income": 200000}},
    )
    lower = res.answer.lower()
    assert res.intent == "CHECK_ELIGIBILITY"
    assert "ineligible" in lower
    assert "closed to new" in lower
    assert "31 march 2025" in lower
    assert "top compatible" not in lower


def test_remediation_ap_and_ts_rythu_bharosa_disambiguation(monkeypatch):
    monkeypatch.setattr(sakhi_adapter, "client", None)
    monkeypatch.setattr(sakhi_adapter, "get_client", lambda: None)
    ap_ids = sakhi_adapter._extract_scheme_names("Tell me about YSR Rythu Bharosa")
    assert "agri_ap_rythu_bharosa_001" in ap_ids
    assert "agri_ts_rythu_bharosa_001" not in ap_ids

    ap_res = sakhi_adapter.chat("Tell me about YSR Rythu Bharosa", language="en")
    ap_lower = ap_res.answer.lower()
    assert "annadata sukhibhava" in ap_lower
    assert "superseded" in ap_lower
    assert "12000/acre/year" not in ap_lower

    ts_ids = sakhi_adapter._extract_scheme_names("Tell me about Telangana Rythu Bharosa")
    assert "agri_ts_rythu_bharosa_001" in ts_ids
    ts_res = sakhi_adapter.chat("Tell me about Telangana Rythu Bharosa", language="en")
    assert "telangana rythu bharosa" in ts_res.answer.lower()


def test_remediation_pmvvy_bsky_and_rythu_bandhu_discoverable(monkeypatch):
    monkeypatch.setattr(sakhi_adapter, "client", None)
    monkeypatch.setattr(sakhi_adapter, "get_client", lambda: None)

    assert "pmvvy_001" in sakhi_adapter._extract_scheme_names("Tell me about PMVVY")
    pmvvy_res = sakhi_adapter.chat("Tell me about PMVVY", language="en")
    pmvvy_lower = pmvvy_res.answer.lower()
    assert "closed to new" in pmvvy_lower
    assert "31 march 2023" in pmvvy_lower or "march 31, 2023" in pmvvy_lower
    assert "existing policyholders" in pmvvy_lower

    assert "hlth_odisha_bsky_001" in sakhi_adapter._extract_scheme_names("Tell me about Biju Swasthya Kalyan Yojana")
    bsky_res = sakhi_adapter.chat("Tell me about Biju Swasthya Kalyan Yojana", language="en")
    bsky_lower = bsky_res.answer.lower()
    assert "superseded" in bsky_lower
    assert "gopabandhu jan arogya yojana" in bsky_lower

    assert "agri_ts_rythu_bandhu_001" in sakhi_adapter._extract_scheme_names("Tell me about Telangana Rythu Bandhu")
    tb_res = sakhi_adapter.chat("Tell me about Telangana Rythu Bandhu", language="en")
    tb_lower = tb_res.answer.lower()
    assert "superseded" in tb_lower
    assert "rythu bharosa" in tb_lower


def test_remediation_naya_savera_discovered_as_discontinued(monkeypatch):
    monkeypatch.setattr(sakhi_adapter, "client", None)
    monkeypatch.setattr(sakhi_adapter, "get_client", lambda: None)
    res = sakhi_adapter.chat("Tell me about Naya Savera", language="en")
    lower = res.answer.lower()
    assert res.intent == "free_benefits_info"
    assert "naya savera" in lower
    assert "discontinued" in lower


def test_remediation_free_benefits_historical_api_and_ui_guards():
    # Default active listing excludes discontinued Naya Savera
    res_default = client.get("/api/free-benefits")
    assert res_default.status_code == 200
    assert all(b["benefit_id"] != "CENTRAL-NAYA-SAVERA-FREE-COACHING" for b in res_default.json())

    # include_discontinued=true exposes discontinued record with lifecycle_warning
    res_hist = client.get("/api/free-benefits?include_discontinued=true")
    assert res_hist.status_code == 200
    hist_map = {b["benefit_id"]: b for b in res_hist.json()}
    naya = hist_map["CENTRAL-NAYA-SAVERA-FREE-COACHING"]
    assert naya["status"] == "discontinued"
    assert naya.get("lifecycle_warning")

    # Verify UI components enforce DISCONTINUED badge, warning rendering, and hide open CTAs
    repo_root = Path(__file__).resolve().parent.parent.parent
    page_jsx = (repo_root / "src" / "pages" / "FreeBenefitsPage.jsx").read_text(encoding="utf-8")
    modal_jsx = (repo_root / "src" / "components" / "free_benefits" / "FreeBenefitDetailsModal.jsx").read_text(encoding="utf-8")
    assert "DISCONTINUED" in page_jsx
    assert "item.lifecycle_warning" in page_jsx
    assert "verified benefit(s) found" not in page_jsx
    assert "!isDiscontinued" in page_jsx
    assert "DISCONTINUED" in modal_jsx
    assert "benefit.lifecycle_warning" in modal_jsx
    assert "benefit.status === 'discontinued'" in modal_jsx


def test_remediation_compare_endpoint_no_synthetic_date_and_lifecycle_metadata():
    res = client.post(
        "/api/compare",
        json={"scheme_ids": ["wmn_mssc_001", "edu_csss_001", "agri_ap_rythu_bharosa_001", "ppf_001"]},
    )
    assert res.status_code == 200
    items = {item["scheme_id"]: item for item in res.json()["items"]}

    mssc = items["wmn_mssc_001"]
    assert mssc["active"] is False
    assert mssc["legacy"] is True
    assert mssc["lifecycle_status"] == "closed_to_new_applicants"
    assert mssc["transition_note"]
    assert mssc["last_verified_date"] != "2026-08-29"

    csss = items["edu_csss_001"]
    assert csss["verified"] is False
    assert csss["verification_status"] == "review_required"
    assert csss["last_verified_date"] is None

    ap = items["agri_ap_rythu_bharosa_001"]
    assert ap["legacy"] is True
    assert ap["lifecycle_status"] == "superseded"
    assert ap["superseded_by"] == "agri_ap_annadata_sukhibhava_001"

    ppf = items["ppf_001"]
    assert ppf["active"] is True
    assert ppf["legacy"] is False
    assert ppf["verified"] is True
    assert ppf["last_verified_date"] is not None
