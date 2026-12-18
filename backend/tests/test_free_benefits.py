import pytest
import sys
from pathlib import Path
from fastapi.testclient import TestClient

backend_dir = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(backend_dir))

from app.main import app
from app.database import get_free_benefits_collection
from app.free_benefits_engine import (
    FreeBenefitUserProfile,
    evaluate_single_free_benefit,
    evaluate_all_free_benefits
)
from app.services.sakhi_free_benefits_handler import (
    handle_free_benefits_chat,
    is_free_benefits_query
)
from app.services.sakhi_lic_handler import detect_query_domain

client = TestClient(app)


def test_free_benefits_database_loading():
    col = get_free_benefits_collection()
    docs = list(col.find({}))
    active_docs = [d for d in docs if d.get("status") == "active_listed"]
    discontinued_docs = [d for d in docs if d.get("status") == "discontinued"]

    # Historical catalog preserved + active/discontinued cleanly separated
    assert len(docs) >= 22, f"Expected full catalog preserved (>= 22), got {len(docs)}"
    assert len(active_docs) >= 21, f"Expected active_listed free benefits (>= 21), got {len(active_docs)}"
    assert any(d["benefit_id"] == "CENTRAL-NAYA-SAVERA-FREE-COACHING" for d in discontinued_docs), (
        "Discontinued Naya Savera must remain in historical catalog with status='discontinued'"
    )
    assert len(docs) == len(active_docs) + len(discontinued_docs)
    
    # Check that no duplicate benefit_id exists
    ids = [d["benefit_id"] for d in docs]
    assert len(ids) == len(set(ids)), f"Duplicate IDs detected: {len(ids)} vs {len(set(ids))}"

    # Verify 5 new IDs are present
    new_ids = [
        "CENTRAL-PMJAY-FREE-HEALTH",
        "CENTRAL-ESDP",
        "CENTRAL-PMKVY-FREE-SKILL",
        "ASSAM-FREE-HEART-SURGERY",
        "CENTRAL-PM-SURYA-GHAR"
    ]
    for nid in new_ids:
        assert nid in ids, f"Missing new benefit ID: {nid}"

    # Check essential fields on every record
    for doc in docs:
        assert "benefit_id" in doc
        assert "name" in doc
        assert "level" in doc
        assert "state" in doc
        assert "category" in doc
        assert "benefit_type" in doc
        assert "status" in doc
        assert "benefit" in doc
        assert "eligibility_text" in doc
        assert "application_mode" in doc
        assert "official_source" in doc
        assert "last_verified" in doc


def test_free_benefits_api_endpoints():
    # 1a. Default list returns active_listed programs only (excludes discontinued Naya Savera)
    res = client.get("/api/v1/free-benefits")
    assert res.status_code == 200
    data = res.json()
    assert len(data) == 21
    assert all(d.get("status") == "active_listed" for d in data)
    assert not any(d.get("benefit_id") == "CENTRAL-NAYA-SAVERA-FREE-COACHING" for d in data)

    # 1b. Historical catalog remains accessible with include_discontinued=true
    res_all = client.get("/api/v1/free-benefits?include_discontinued=true")
    assert res_all.status_code == 200
    all_data = res_all.json()
    assert len(all_data) == 22
    naya = next(d for d in all_data if d.get("benefit_id") == "CENTRAL-NAYA-SAVERA-FREE-COACHING")
    assert naya["status"] == "discontinued"
    assert "lifecycle_warning" in naya

    # 1c. Separated catalog statistics
    res_stats = client.get("/api/v1/free-benefits/stats")
    assert res_stats.status_code == 200
    stats = res_stats.json()
    assert stats["total_catalog"] == 22
    assert stats["active_listed"] == 21
    assert stats["discontinued"] == 1
    assert stats["recommendation_eligible"] == 21

    # 2. Filter by State (Assam)
    res_as = client.get("/api/v1/free-benefits?state=Assam")
    assert res_as.status_code == 200
    as_data = res_as.json()
    assert any(d["benefit_id"] == "ASSAM-FREE-HEART-SURGERY" for d in as_data)

    # 3. Filter by Category (health)
    res_hlth = client.get("/api/v1/free-benefits?category=health")
    assert res_hlth.status_code == 200
    hlth_data = res_hlth.json()
    assert any(d["benefit_id"] == "CENTRAL-PMJAY-FREE-HEALTH" for d in hlth_data)
    assert any(d["benefit_id"] == "ASSAM-FREE-HEART-SURGERY" for d in hlth_data)

    # 4. Verified URLs
    res_pmjay = client.get("/api/v1/free-benefits/CENTRAL-PMJAY-FREE-HEALTH")
    assert res_pmjay.status_code == 200
    assert res_pmjay.json()["application_url"] == "https://pmjay.gov.in/"

    res_surya = client.get("/api/v1/free-benefits/CENTRAL-PM-SURYA-GHAR")
    assert res_surya.status_code == 200
    assert res_surya.json()["benefit_type"] == "subsidy"
    assert res_surya.json()["application_url"] == "https://pmsuryaghar.gov.in/"

    # 5. Null application_url on non-portal schemes
    res_esdp = client.get("/api/v1/free-benefits/CENTRAL-ESDP")
    assert res_esdp.status_code == 200
    assert res_esdp.json()["application_url"] is None
    assert "msme.gov.in" in res_esdp.json()["official_source"]

    res_assam = client.get("/api/v1/free-benefits/ASSAM-FREE-HEART-SURGERY")
    assert res_assam.status_code == 200
    assert res_assam.json()["application_url"] is None


def test_deterministic_eligibility_engine_cases():
    col = get_free_benefits_collection()
    
    # 1. PM-JAY Case
    pmjay_doc = col.find_one({"benefit_id": "CENTRAL-PMJAY-FREE-HEALTH"})
    assert pmjay_doc is not None

    p_pmjay_eligible = FreeBenefitUserProfile(
        has_ration_card=True,
        ration_card_type="PHH",
        state="Bihar"
    )
    res_pmjay = evaluate_single_free_benefit(pmjay_doc, p_pmjay_eligible)
    assert res_pmjay.status == "ELIGIBLE"

    p_pmjay_missing = FreeBenefitUserProfile(state="Uttar Pradesh")
    res_pmjay_m = evaluate_single_free_benefit(pmjay_doc, p_pmjay_missing)
    assert res_pmjay_m.status == "ADDITIONAL_INFORMATION_REQUIRED"

    # 2. Assam Free Heart Surgery Case
    assam_doc = col.find_one({"benefit_id": "ASSAM-FREE-HEART-SURGERY"})
    assert assam_doc is not None

    p_assam_eligible = FreeBenefitUserProfile(
        state="Assam",
        age=8
    )
    res_as = evaluate_single_free_benefit(assam_doc, p_assam_eligible)
    assert res_as.status == "ELIGIBLE"

    p_assam_ineligible = FreeBenefitUserProfile(
        state="Haryana",
        age=8
    )
    res_as_in = evaluate_single_free_benefit(assam_doc, p_assam_ineligible)
    assert res_as_in.status == "INELIGIBLE"

    # 3. PM Surya Ghar Case (Subsidy)
    surya_doc = col.find_one({"benefit_id": "CENTRAL-PM-SURYA-GHAR"})
    assert surya_doc is not None
    assert surya_doc["benefit_type"] == "subsidy"


def test_sakhi_free_benefits_retrieval():
    # Test Sakhi question on PM-JAY
    chat_pmjay = handle_free_benefits_chat("PM-JAY kya hai?")
    pmjay_sources = [s.scheme_id for s in chat_pmjay.sources]
    assert "CENTRAL-PMJAY-FREE-HEALTH" in pmjay_sources or "Ayushman" in chat_pmjay.answer or "PM-JAY" in chat_pmjay.answer

    # Test Sakhi question on PM Surya Ghar free hai?
    chat_surya = handle_free_benefits_chat("PM Surya Ghar free hai?")
    assert any(term in chat_surya.answer.lower() for term in ["subsidy", "free installation", "solar", "rooftop", "surya"])

    # Test Sakhi question on Assam child heart surgery
    chat_assam = handle_free_benefits_chat("Assam me bachche ke liye free heart surgery hai?")
    assam_sources = [s.scheme_id for s in chat_assam.sources]
    assert "ASSAM-FREE-HEART-SURGERY" in assam_sources or "Assam" in chat_assam.answer or "heart" in chat_assam.answer.lower()


def test_free_benefits_state_wise_filtering_canonical_and_conservative():
    from app.services.jurisdictions import INDIAN_STATES, INDIAN_UNION_TERRITORIES
    from app.routers.free_benefits import _benefit_matches_state

    # 1. Rajasthan returns All India + Rajasthan benefits (excludes Maharashtra, Gujarat, Assam, etc.)
    res_rj = client.get("/api/v1/free-benefits?state=Rajasthan")
    assert res_rj.status_code == 200
    rj_items = res_rj.json()
    rj_ids = {d["benefit_id"] for d in rj_items}
    assert {"RAJASTHAN-FREE-HOSTEL", "RAJASTHAN-SC-POSTMATRIC", "RAJASTHAN-EBC-POSTMATRIC"} <= rj_ids
    assert "CENTRAL-PMGKAY" in rj_ids
    assert {d["state"] for d in rj_items} == {"All India", "Rajasthan"}
    # State-specific Rajasthan benefits are sorted ahead of All India Central schemes
    assert [d["state"] for d in rj_items[:3]] == ["Rajasthan", "Rajasthan", "Rajasthan"]

    # 2. Maharashtra returns All India + Maharashtra benefits only
    res_mh = client.get("/api/v1/free-benefits?state=Maharashtra")
    assert res_mh.status_code == 200
    mh_items = res_mh.json()
    mh_ids = {d["benefit_id"] for d in mh_items}
    assert "MAHARASHTRA-PMS-VJNT" in mh_ids
    assert "RAJASTHAN-FREE-HOSTEL" not in mh_ids
    assert {d["state"] for d in mh_items} == {"All India", "Maharashtra"}

    # 3. Delhi (and aliases like NCT of Delhi / IN-DL) returns All India + Delhi UT benefits
    res_dl = client.get("/api/v1/free-benefits?state=Delhi")
    assert res_dl.status_code == 200
    dl_items = res_dl.json()
    dl_ids = {d["benefit_id"] for d in dl_items}
    assert {"DELHI-DHTESS", "DELHI-JBMPVY"} <= dl_ids
    assert {d["state"] for d in dl_items} == {"All India", "Delhi"}

    res_dl_alias = client.get("/api/v1/free-benefits?state=NCT%20of%20Delhi")
    assert res_dl_alias.status_code == 200
    assert {d["benefit_id"] for d in res_dl_alias.json()} == dl_ids

    # 4. Verify all 28 States + 8 UTs never leak unrelated state benefits
    all_jurisdictions = list(INDIAN_STATES) + list(INDIAN_UNION_TERRITORIES)
    assert len(all_jurisdictions) == 36
    for j_name in all_jurisdictions:
        res_j = client.get(f"/api/v1/free-benefits?state={j_name}")
        assert res_j.status_code == 200
        j_items = res_j.json()
        assert len(j_items) >= 10
        assert all(d["state"] in ("All India", j_name) for d in j_items)

    # 5. All India (Central) vs all
    res_central = client.get("/api/v1/free-benefits?state=All%20India")
    assert res_central.status_code == 200
    assert all(d["state"] == "All India" for d in res_central.json())

    res_all = client.get("/api/v1/free-benefits?state=all")
    assert res_all.status_code == 200
    assert len(res_all.json()) == 21

    # 6. Search + state filter works together
    res_search = client.get("/api/v1/free-benefits?state=Rajasthan&q=hostel")
    assert res_search.status_code == 200
    assert [d["benefit_id"] for d in res_search.json()] == ["RAJASTHAN-FREE-HOSTEL"]

    # 7. Conservative handling of missing / ambiguous jurisdiction records
    missing_doc = {"benefit_id": "X-MISSING", "level": "state", "state": ""}
    ambiguous_doc = {
        "benefit_id": "X-AMBIGUOUS",
        "level": "state",
        "state": "Regional / Multi-State",
        "structured_eligibility": {"allowed_states": ["Unknown Zone"]},
    }
    for doc in (missing_doc, ambiguous_doc):
        assert _benefit_matches_state(doc, "Rajasthan") is False
        assert _benefit_matches_state(doc, "Maharashtra") is False
        assert _benefit_matches_state(doc, "Delhi") is False
        assert _benefit_matches_state(doc, "All India") is False


if __name__ == "__main__":
    test_free_benefits_database_loading()
    test_free_benefits_api_endpoints()
    test_deterministic_eligibility_engine_cases()
    test_sakhi_free_benefits_retrieval()
    print("All 22 Free Benefits expansion tests passed successfully!")


def test_free_benefits_translation_safety_and_language_support(monkeypatch):
    from app.routers import free_benefits as router_module

    # English remains byte-for-byte equivalent at the JSON response level.
    baseline = client.get("/api/v1/free-benefits/CENTRAL-PMGKAY")
    explicit_en = client.get(
        "/api/v1/free-benefits/CENTRAL-PMGKAY?language=en"
    )
    assert baseline.status_code == 200
    assert explicit_en.status_code == 200
    assert explicit_en.json() == baseline.json()

    # A list request must never generate missing translations.
    generated_calls = []

    def unexpected_generation(*args, **kwargs):
        generated_calls.append((args, kwargs))
        raise AssertionError("List endpoint must not generate translations")

    monkeypatch.setattr(
        router_module, "get_cached_translation", lambda *a, **k: None
    )
    monkeypatch.setattr(
        router_module, "translate_content", unexpected_generation
    )

    hindi_list = client.get("/api/v1/free-benefits?language=hi")
    assert hindi_list.status_code == 200
    assert len(hindi_list.json()) == 21
    assert hindi_list.json()[0]["display_language"] == "hi"
    assert hindi_list.json()[0]["translation_status"]["fields"] == {}
    assert generated_calls == []

    # Detail may generate translations, but only for the four approved
    # descriptive fields. Rule data, amounts, IDs and metadata stay intact.
    translated_fields = []

    def fake_translation(text, **kwargs):
        translated_fields.append(kwargs["field_name"])
        return {
            "text": "TEST_TRANSLATION",
            "status": "generated_unreviewed",
            "review_required": True,
        }

    monkeypatch.setattr(
        router_module, "translate_content", fake_translation
    )

    hindi_detail = client.get(
        "/api/v1/free-benefits/CENTRAL-PMGKAY?language=hi"
    )
    assert hindi_detail.status_code == 200
    localized = hindi_detail.json()
    original = baseline.json()

    expected_fields = {
        "name", "benefit", "eligibility_text", "application_steps"
    }
    assert set(translated_fields) == expected_fields
    for field in expected_fields:
        assert localized[field] == "TEST_TRANSLATION"

    protected_fields = set(original) - expected_fields - {
        "display_language", "translation_status"
    }
    for field in protected_fields:
        assert localized[field] == original[field], (
            f"Protected field changed: {field}"
        )

    assert localized["display_language"] == "hi"
    assert localized["translation_status"]["review_required"] is True
    assert all(
        value == "generated_unreviewed"
        for value in localized["translation_status"]["fields"].values()
    )
    assert localized["translation_status"]["source_fallback"] is False

    # Gemini/provider failure must not break detail retrieval or replace
    # authoritative source-language content with an error or empty value.
    monkeypatch.setattr(
        router_module, "get_cached_translation", lambda *a, **k: None
    )

    def failed_translation(*args, **kwargs):
        raise RuntimeError("simulated Gemini outage")

    monkeypatch.setattr(router_module, "translate_content", failed_translation)
    fallback_response = client.get(
        "/api/v1/free-benefits/CENTRAL-PMGKAY?language=hi"
    )
    assert fallback_response.status_code == 200
    fallback = fallback_response.json()
    for field in expected_fields:
        assert fallback[field] == original[field]
        assert fallback["translation_status"]["fields"][field] == "source"
    assert fallback["translation_status"]["review_required"] is False
    assert fallback["translation_status"]["source_fallback"] is True

    # Translation-cache failure must also be non-fatal.
    def failed_cache(*args, **kwargs):
        raise RuntimeError("simulated translation cache outage")

    monkeypatch.setattr(router_module, "get_cached_translation", failed_cache)
    cache_fallback_response = client.get(
        "/api/v1/free-benefits/CENTRAL-PMGKAY?language=hi"
    )
    assert cache_fallback_response.status_code == 200
    assert cache_fallback_response.json()["name"] == original["name"]
    assert cache_fallback_response.json()["translation_status"]["source_fallback"] is True

    # Unsupported languages are rejected on both endpoints.
    assert client.get(
        "/api/v1/free-benefits?language=fr"
    ).status_code == 400
    assert client.get(
        "/api/v1/free-benefits/CENTRAL-PMGKAY?language=fr"
    ).status_code == 400
