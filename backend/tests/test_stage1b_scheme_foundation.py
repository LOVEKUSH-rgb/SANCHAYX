"""
Stage 1B Task 1 Regression Tests: v2 Scheme Schema, Ingestion, Verification & Nationwide API Filters.

Covers:
1. Valid v2 scheme ingestion round-trip without flattening or dropping nested metadata.
2. Preservation of nested ownership, verification, status, lifecycle/supersession, and eligibility metadata.
3. Preservation of required_documents, application_url (not invented), and freshness fields
   (last_checked_at / HTTP OK does not falsely mark a record VERIFIED).
4. Explicit rejection and error reporting for malformed records without silent metadata loss.
5. API & search_schemes filtering: level=central, level=state, level=ut, state (includes Central by default),
   state_only=true (excludes Central), include_legacy=true, and default exclusion of historical schemes.
"""

from fastapi.testclient import TestClient
import pytest

from app.database import InMemoryMongoCollection
from app.main import app
from app.schemas import SchemeSchema
from app.services import scheme_ingestion
from app.services.scheme_normalizer import normalize_scheme_record
from app.services.scheme_search import search_schemes
from app.services.scheme_verifier import verify_scheme_compliance

client = TestClient(app)


class _DummyLogsCollection:
    def __init__(self):
        self.items = []

    def insert_one(self, doc):
        self.items.append(dict(doc))


class _DummyDB:
    def __init__(self):
        self.logs = _DummyLogsCollection()

    def get_collection(self, _name):
        return self.logs


def _isolated_collection(tmp_path):
    store_file = tmp_path / "isolated_schemes_store.json"
    return InMemoryMongoCollection(filename=store_file, default_master=None)


def _sample_v2_scheme(**overrides):
    base = {
        "scheme_id": "test_mh_skill_001",
        "name": {"en": "Maharashtra Youth Skill Stipend", "hi": "महाराष्ट्र युवा कौशल वजीफा"},
        "short_name": "MYSS",
        "ownership": {
            "level": "state",
            "state": "maharashtra",
            "ministry": "Skill, Employment, Entrepreneurship and Innovation Department",
            "department": "Directorate of Skill Development",
        },
        "category": "EMPLOYMENT",
        "sub_category": "Skill Stipend",
        "scheme_type": "WELFARE",
        "target_groups": ["youth", "students"],
        "goals": ["employment", "education"],
        "eligibility": {
            "min_age": 18,
            "max_age": 35,
            "gender": "all",
            "residency": "Resident of Maharashtra",
            "income_limit": 300000,
            "income_unit": "annual",
            "occupation": ["student", "unemployed"],
            "education": ["12th_pass"],
            "marital_status": [],
            "guardian_required": False,
            "child_age_limit": None,
            "special_conditions": ["Domicile certificate required"],
        },
        "financial": {
            "minimum_contribution": 0,
            "maximum_contribution": 0,
            "contribution_frequency": "none",
            "lock_in": "None",
            "maturity": "6 months",
            "interest_rate": "Rs 6,000/month stipend",
            "return_type": "direct_benefit",
        },
        "benefits": {
            "summary": "Monthly internship stipend for eligible youth.",
            "amount": "Rs 6,000/month",
            "tax_benefit": "Exempt welfare stipend",
        },
        "liquidity": {"level": "high", "withdrawal_rules": "Direct Bank Transfer monthly"},
        "recommendation": {
            "recommendable": True,
            "suitable_goals": ["employment"],
            "not_suitable_for": [],
        },
        "verification": {
            "status": "VERIFIED",
            "last_verified": "2026-12-10",
            "source_authority": "Government of Maharashtra",
            "official_url": "https://mahaswayam.gov.in/",
            "verification_note": "Verified from official state portal.",
        },
        "search": {"keywords": ["skill", "maharashtra", "stipend"]},
        "status": {
            "active": True,
            "legacy": False,
            "recommendation_enabled": True,
            "lifecycle_status": "active",
            "superseded_by": None,
            "closed_date": None,
            "effective_date": "2024-07-01",
            "transition_note": None,
        },
        "required_documents": ["Aadhaar Card", "Maharashtra Domicile Certificate", "Bank Passbook"],
        "application_url": "https://rojgar.mahaswayam.gov.in/",
        "freshness": {
            "last_checked_at": "2026-12-10T10:00:00Z",
            "last_verified_at": "2026-12-10",
            "check_status": "OK",
            "stale_after_days": 90,
            "needs_human_review": False,
            "review_reason": None,
        },
    }
    base.update(overrides)
    return base


def test_v2_schema_accepts_stage1b_fields_and_distinguishes_urls():
    payload = _sample_v2_scheme(application_url=None)
    model = SchemeSchema(**payload)
    assert model.required_documents == ["Aadhaar Card", "Maharashtra Domicile Certificate", "Bank Passbook"]
    assert model.application_url is None
    assert model.verification.official_url == "https://mahaswayam.gov.in/"
    assert model.freshness is not None
    assert model.freshness.check_status == "OK"
    assert model.freshness.stale_after_days == 90


def test_v2_ingestion_roundtrip_preserves_nested_and_stage1b_metadata(monkeypatch, tmp_path):
    iso_col = _isolated_collection(tmp_path)
    dummy_db = _DummyDB()
    monkeypatch.setattr(scheme_ingestion, "get_schemes_collection", lambda: iso_col)
    monkeypatch.setattr(scheme_ingestion, "get_db", lambda: dummy_db)

    payload = _sample_v2_scheme()
    res = scheme_ingestion.ingest_scheme_batch([payload], imported_by="pytest_stage1b")

    assert res["status"] == "success"
    assert res["ingested"] == 1
    assert res["verified_count"] == 1
    assert res["rejected_count"] == 0

    stored = iso_col.find_one({"scheme_id": "test_mh_skill_001"})
    assert stored is not None
    assert stored["ownership"]["level"] == "state"
    assert stored["ownership"]["state"] == "Maharashtra"  # Canonicalized cleanly
    assert stored["eligibility"]["min_age"] == 18
    assert stored["eligibility"]["max_age"] == 35
    assert stored["eligibility"]["income_limit"] == 300000
    assert stored["verification"]["official_url"] == "https://mahaswayam.gov.in/"
    assert stored["verification"]["status"] == "VERIFIED"
    assert stored["required_documents"] == ["Aadhaar Card", "Maharashtra Domicile Certificate", "Bank Passbook"]
    assert stored["application_url"] == "https://rojgar.mahaswayam.gov.in/"
    assert stored["freshness"]["last_checked_at"] == "2026-12-10T10:00:00Z"
    assert stored["freshness"]["last_verified_at"] == "2026-12-10"
    assert stored["status"]["lifecycle_status"] == "active"
    assert stored["status"]["recommendation_enabled"] is True
    assert len(dummy_db.logs.items) == 1


def test_ingestion_preserves_historical_review_required_and_does_not_invent_urls_or_verify(monkeypatch, tmp_path):
    iso_col = _isolated_collection(tmp_path)
    dummy_db = _DummyDB()
    monkeypatch.setattr(scheme_ingestion, "get_schemes_collection", lambda: iso_col)
    monkeypatch.setattr(scheme_ingestion, "get_db", lambda: dummy_db)

    historical_superseded = _sample_v2_scheme(
        scheme_id="test_old_scheme_001",
        ownership={"level": "central", "state": None, "ministry": "Ministry of Finance"},
        status={
            "active": True,  # Intentionally contradictory input: superseded must force inactive & legacy
            "legacy": True,
            "recommendation_enabled": True,
            "lifecycle_status": "superseded",
            "superseded_by": "test_new_scheme_002",
            "closed_date": "2025-03-31",
            "transition_note": "Superseded by revised scheme.",
        },
        application_url=None,
    )

    review_req_checked_ok = _sample_v2_scheme(
        scheme_id="test_rev_scholarship_001",
        ownership={"level": "central", "state": None, "ministry": "Ministry of Education"},
        verification={
            "status": "REVIEW_REQUIRED",
            "last_verified": None,
            "source_authority": "Ministry of Education",
            "official_url": "https://scholarships.gov.in/",
            "verification_note": "Pending NSP circular confirmation.",
        },
        freshness={
            "last_checked_at": "2026-12-10T11:00:00Z",
            "last_verified_at": None,
            "check_status": "OK",
            "needs_human_review": True,
            "review_reason": "HTTP 200 reachability check is not verification.",
        },
        application_url=None,
    )

    unverified_http_ok = _sample_v2_scheme(
        scheme_id="test_unverified_checked_001",
        ownership={"level": "central", "state": None, "ministry": "Ministry of Finance"},
        verification={
            "status": "UNVERIFIED",
            "last_verified": None,
            "source_authority": "Ministry of Finance",
            "official_url": "https://finmin.nic.in/",
        },
        freshness={
            "last_checked_at": "2026-12-10T11:30:00Z",
            "last_verified_at": None,
            "check_status": "OK",
        },
        application_url=None,
    )

    res = scheme_ingestion.ingest_scheme_batch(
        [historical_superseded, review_req_checked_ok, unverified_http_ok],
        imported_by="pytest_lifecycle",
    )
    assert res["ingested"] == 3
    assert res["verified_count"] == 1
    assert res["unverified_count"] == 2
    assert res["rejected_count"] == 0

    stored_old = iso_col.find_one({"scheme_id": "test_old_scheme_001"})
    assert stored_old["status"]["active"] is False
    assert stored_old["status"]["legacy"] is True
    assert stored_old["status"]["lifecycle_status"] == "superseded"
    assert stored_old["status"]["superseded_by"] == "test_new_scheme_002"
    assert stored_old["status"]["transition_note"] == "Superseded by revised scheme."
    assert stored_old["status"]["recommendation_enabled"] is False
    assert stored_old["recommendation"]["recommendable"] is False
    assert stored_old["application_url"] is None  # Never invented

    stored_rev = iso_col.find_one({"scheme_id": "test_rev_scholarship_001"})
    assert stored_rev["verification"]["status"] == "REVIEW_REQUIRED"
    assert stored_rev["status"]["recommendation_enabled"] is False
    assert stored_rev["freshness"]["check_status"] == "OK"
    assert stored_rev["freshness"]["last_verified_at"] is None

    stored_unv = iso_col.find_one({"scheme_id": "test_unverified_checked_001"})
    assert stored_unv["verification"]["status"] == "UNVERIFIED"
    assert stored_unv["freshness"]["check_status"] == "OK"


def test_ingestion_rejects_and_reports_malformed_records_without_dropping_valid_siblings(monkeypatch, tmp_path):
    iso_col = _isolated_collection(tmp_path)
    dummy_db = _DummyDB()
    monkeypatch.setattr(scheme_ingestion, "get_schemes_collection", lambda: iso_col)
    monkeypatch.setattr(scheme_ingestion, "get_db", lambda: dummy_db)

    bad_age_bounds = _sample_v2_scheme(
        scheme_id="bad_age_001",
        eligibility={"min_age": 60, "max_age": 30},
    )
    bad_ut_level_mismatch = _sample_v2_scheme(
        scheme_id="bad_jurisdiction_001",
        ownership={"level": "state", "state": "Chandigarh", "ministry": "UT Admin"},
    )
    bad_app_url = _sample_v2_scheme(
        scheme_id="bad_app_url_001",
        application_url="not-a-valid-url",
    )
    missing_id = {"name": {"en": "No ID Scheme"}, "category": "SAVINGS"}
    good_ut = _sample_v2_scheme(
        scheme_id="valid_chandigarh_ut_001",
        ownership={"level": "ut", "state": "Chandigarh", "ministry": "Chandigarh Administration"},
    )

    res = scheme_ingestion.ingest_scheme_batch(
        [bad_age_bounds, bad_ut_level_mismatch, bad_app_url, missing_id, good_ut],
        imported_by="pytest_malformed",
    )

    assert res["status"] == "partial_success"
    assert res["rejected_count"] == 4
    assert res["ingested"] == 1
    assert len(res["errors"]) == 4
    assert any("min_age (60) > max_age (30)" in err for err in res["errors"])
    assert any("invalid" in err.lower() or "chandigarh" in err.lower() or "state" in err.lower() for err in res["errors"])
    assert any("application_url" in err for err in res["errors"])
    assert any("scheme_id" in err for err in res["errors"])

    # Malformed records must NOT be persisted; valid UT sibling must preserve metadata
    assert iso_col.find_one({"scheme_id": "bad_age_001"}) is None
    assert iso_col.find_one({"scheme_id": "bad_jurisdiction_001"}) is None
    assert iso_col.find_one({"scheme_id": "bad_app_url_001"}) is None
    stored_ut = iso_col.find_one({"scheme_id": "valid_chandigarh_ut_001"})
    assert stored_ut is not None
    assert stored_ut["ownership"]["level"] == "ut"
    assert stored_ut["ownership"]["state"] == "Chandigarh"


def test_admin_import_endpoint_handles_v2_dict_payloads(monkeypatch, tmp_path):
    monkeypatch.setenv("ALLOW_DEV_ADMIN_KEY", "true")
    iso_col = _isolated_collection(tmp_path)
    dummy_db = _DummyDB()
    monkeypatch.setattr(scheme_ingestion, "get_schemes_collection", lambda: iso_col)
    monkeypatch.setattr(scheme_ingestion, "get_db", lambda: dummy_db)

    res = client.post(
        "/api/admin/import-schemes",
        headers={"X-Admin-Key": "sanchay_admin_secret_key_2026"},
        json={"schemes": [_sample_v2_scheme(scheme_id="admin_v2_test_001")]},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["success"] is True
    assert data["data"]["ingested"] == 1
    assert iso_col.find_one({"scheme_id": "admin_v2_test_001"}) is not None


def test_api_level_central_state_ut_and_state_only_filters():
    # Central level filter returns only Central schemes
    res_central = client.get("/api/schemes?level=central&limit=300")
    assert res_central.status_code == 200
    central_items = res_central.json()
    assert len(central_items) > 100
    assert all(item["level"] == "central" for item in central_items)
    assert any(item["scheme_id"] == "ppf_001" for item in central_items)

    # State level filter returns only State schemes across India (no Central, no UT)
    res_state_lvl = client.get("/api/schemes?level=state&limit=300")
    assert res_state_lvl.status_code == 200
    state_lvl_items = res_state_lvl.json()
    assert len(state_lvl_items) >= 50
    assert all(item["level"] == "state" for item in state_lvl_items)
    assert all(item["scheme_id"] != "ppf_001" for item in state_lvl_items)
    assert all(item["scheme_id"] != "hsg_delhi_dda_001" for item in state_lvl_items)

    # UT level filter returns UT schemes (Delhi DDA)
    res_ut_lvl = client.get("/api/schemes?level=ut&limit=300")
    assert res_ut_lvl.status_code == 200
    ut_items = res_ut_lvl.json()
    assert len(ut_items) >= 1
    assert all(item["level"] == "ut" for item in ut_items)
    assert any(item["scheme_id"] == "hsg_delhi_dda_001" for item in ut_items)

    # Default state query includes Central schemes + matching State schemes
    res_mh_default = client.get("/api/schemes?state=Maharashtra&limit=300")
    assert res_mh_default.status_code == 200
    mh_default = res_mh_default.json()
    mh_ids = {item["scheme_id"] for item in mh_default}
    assert "ppf_001" in mh_ids  # Central included by default
    assert any(item["state"] == "Maharashtra" for item in mh_default)
    assert all(item["level"] == "central" or item["state"] == "Maharashtra" for item in mh_default)

    # state_only=true excludes Central schemes (canonical name and ISO code both work)
    res_mh_only = client.get("/api/schemes?state=IN-MH&state_only=true&limit=300")
    assert res_mh_only.status_code == 200
    mh_only = res_mh_only.json()
    assert len(mh_only) >= 5
    assert all(item["state"] == "Maharashtra" and item["level"] == "state" for item in mh_only)
    assert all(item["scheme_id"] != "ppf_001" for item in mh_only)

    # UT queries follow the same semantics: default includes Central; state_only=true excludes Central
    res_dl_default = client.get("/api/schemes?state=Delhi&limit=300")
    assert res_dl_default.status_code == 200
    dl_ids = {item["scheme_id"] for item in res_dl_default.json()}
    assert "ppf_001" in dl_ids
    assert "hsg_delhi_dda_001" in dl_ids

    res_dl_only = client.get("/api/schemes?state=Delhi&state_only=true&limit=300")
    assert res_dl_only.status_code == 200
    dl_only = res_dl_only.json()
    assert [item["scheme_id"] for item in dl_only] == ["hsg_delhi_dda_001"]

    res_ch_only = client.get("/api/schemes?state=Chandigarh&state_only=true&limit=300")
    assert res_ch_only.status_code == 200
    assert res_ch_only.json() == []

    # Invalid level returns explicit 400
    res_bad_lvl = client.get("/api/schemes?level=municipality")
    assert res_bad_lvl.status_code == 400


def test_api_historical_exclusion_default_and_include_legacy_combination():
    # Historical schemes excluded by default (both globally and in state queries)
    res_default = client.get("/api/schemes?limit=300")
    assert res_default.status_code == 200
    default_ids = {item["scheme_id"] for item in res_default.json()}
    assert "pmvvy_001" not in default_ids
    assert "wmn_mssc_001" not in default_ids
    assert "agri_ap_rythu_bharosa_001" not in default_ids

    res_ap_default = client.get("/api/schemes?state=Andhra Pradesh&state_only=true&limit=300")
    assert res_ap_default.status_code == 200
    ap_default_ids = {item["scheme_id"] for item in res_ap_default.json()}
    assert "agri_ap_annadata_sukhibhava_001" in ap_default_ids
    assert "agri_ap_rythu_bharosa_001" not in ap_default_ids

    # include_legacy=true exposes historical schemes alongside active ones
    res_ap_legacy = client.get("/api/schemes?state=Andhra Pradesh&state_only=true&include_legacy=true&limit=300")
    assert res_ap_legacy.status_code == 200
    ap_legacy_map = {item["scheme_id"]: item for item in res_ap_legacy.json()}
    assert "agri_ap_rythu_bharosa_001" in ap_legacy_map
    assert ap_legacy_map["agri_ap_rythu_bharosa_001"]["legacy"] is True
    assert ap_legacy_map["agri_ap_rythu_bharosa_001"]["superseded_by"] == "agri_ap_annadata_sukhibhava_001"

    # Existing API fields + new optional Stage 1B fields stay cleanly typed
    sample = ap_legacy_map["agri_ap_annadata_sukhibhava_001"]
    assert isinstance(sample["required_documents"], list)
    assert "application_url" in sample
    assert "freshness" in sample

    # Direct verify_scheme_compliance preserves v2 keys on normalized record
    norm = normalize_scheme_record(_sample_v2_scheme())
    ok, _msg, verified = verify_scheme_compliance(norm)
    assert ok is True
    assert verified["ownership"]["state"] == "Maharashtra"
    assert verified["eligibility"]["min_age"] == 18
    assert verified["freshness"]["check_status"] == "OK"

    # Verify search_schemes returns consistent state_only=True without state (State + UT only)
    non_central, total_non_central = search_schemes(state_only=True, page_size=300)
    assert total_non_central >= 50
    assert all(d.get("ownership", {}).get("level") in ("state", "ut") for d in non_central)


def test_api_scheme_search_multiword_acronyms_keywords_and_historical():
    # Multi-word hyphenated scheme query
    res_pmk = client.get("/api/schemes?search=pm%20kisan&limit=50")
    assert res_pmk.status_code == 200
    pmk_items = res_pmk.json()
    pmk_ids = {item["scheme_id"] for item in pmk_items}
    assert "pmkisan_001" in pmk_ids
    pmk_item = next(item for item in pmk_items if item["scheme_id"] == "pmkisan_001")
    assert isinstance(pmk_item.get("keywords"), list)

    # Acronym / short_name queries
    res_pmjay = client.get("/api/schemes?search=pmjay&limit=50")
    assert res_pmjay.status_code == 200
    pmjay_ids = {item["scheme_id"] for item in res_pmjay.json()}
    assert "pmjay_001" in pmjay_ids

    res_ssy = client.get("/api/schemes?search=ssy&limit=50")
    assert res_ssy.status_code == 200
    assert any("ssy" in item["scheme_id"] or item["short_name"] == "SSY" for item in res_ssy.json())

    # Cross-field state + occupation search
    res_mh_farmer = client.get("/api/schemes?search=maharashtra%20farmer&limit=50")
    assert res_mh_farmer.status_code == 200
    mh_items = res_mh_farmer.json()
    assert len(mh_items) >= 1
    assert any(item["state"] == "Maharashtra" for item in mh_items)

    # Historical schemes stay excluded unless include_legacy=true
    res_mssc_default = client.get("/api/schemes?search=mssc&limit=50")
    assert res_mssc_default.status_code == 200
    assert all(item["scheme_id"] != "wmn_mssc_001" for item in res_mssc_default.json())

    res_mssc_legacy = client.get("/api/schemes?search=mssc&include_legacy=true&limit=50")
    assert res_mssc_legacy.status_code == 200
    assert any(item["scheme_id"] == "wmn_mssc_001" for item in res_mssc_legacy.json())

    # Detail endpoint also exposes keywords list cleanly
    res_detail = client.get("/api/schemes/pmkisan_001")
    assert res_detail.status_code == 200
    assert isinstance(res_detail.json().get("keywords"), list)

    # Unmatched search returns empty list without error
    res_none = client.get("/api/schemes?search=xyznonexistentterm987")
    assert res_none.status_code == 200
    assert res_none.json() == []
