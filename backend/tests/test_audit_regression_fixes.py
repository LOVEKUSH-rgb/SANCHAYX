import os
import pytest

from fastapi import HTTPException

from app.routers import sakhi as sakhi_router
from app.services import financial_tools
from app.services.gemini_adapter import GeminiSakhiAdapter, build_evidence_block
from app.services.scheme_search import CATEGORY_ALIASES


def test_sakhi_rate_limit_records_requests_and_rejects_over_limit(monkeypatch):
    sakhi_router._rate_limits.clear()
    monkeypatch.setattr(sakhi_router.time, "time", lambda: 1000.0)
    for _ in range(sakhi_router.MAX_REQUESTS_PER_WINDOW):
        sakhi_router.check_rate_limit("test-client")
    with pytest.raises(HTTPException) as exc:
        sakhi_router.check_rate_limit("test-client")
    assert exc.value.status_code == 429
    sakhi_router._rate_limits.clear()


def test_public_sakhi_diagnostic_is_disabled_by_default(monkeypatch):
    monkeypatch.delenv("ENABLE_SAKHI_DIAGNOSTICS", raising=False)
    monkeypatch.delenv("ENVIRONMENT", raising=False)
    with pytest.raises(HTTPException) as exc:
        sakhi_router.validate_sakhi_suite()
    assert exc.value.status_code == 404


def test_sakhi_numerical_guardrail_requires_exact_evidence():
    adapter = GeminiSakhiAdapter.__new__(GeminiSakhiAdapter)
    evidence = [{"interest_rate": "7.1%", "minimum_contribution": "₹500"}]
    safe, status = adapter.sanitize_numerical_guardrails("The rate is 7.1% and minimum is ₹500.", evidence)
    assert status is None
    assert "7.1%" in safe
    unsafe, status = adapter.sanitize_numerical_guardrails("The rate is 8.2% and minimum is ₹500.", evidence)
    assert status == "UNVERIFIED_NUMERIC_STRIPPED"
    assert "8.2%" not in unsafe


def test_missing_verification_status_is_not_assumed_verified():
    block = build_evidence_block({"scheme_id": "unknown", "name": {"en": "Unknown"}})
    assert block["verification"]["status"] == "REVIEW_REQUIRED"


def test_category_aliases_cover_missing_catalogue_categories():
    assert "SENIOR_CITIZEN" in CATEGORY_ALIASES
    assert "DISABILITY" in CATEGORY_ALIASES
    assert "CHILD_WELFARE" in CATEGORY_ALIASES


def test_sakhi_scheme_search_maps_nested_catalogue_fields(monkeypatch):
    sample = {
        "scheme_id": "sample_001",
        "name": {"en": "Sample Scheme", "hi": "नमूना योजना"},
        "category": "SAVINGS",
        "financial": {"interest_rate": "7.1%", "lock_in": "15 years"},
        "benefits": {"tax_benefit": "80C", "summary": "Verified benefit summary"},
        "official_url": "https://example.gov.in",
        "ownership": {"level": "central"},
    }
    monkeypatch.setattr(financial_tools, "search_schemes", lambda **kwargs: ([sample], 1))
    result = financial_tools.search_government_schemes(query="sample")
    item = result["returned_schemes"][0]
    assert item["interest_rate"] == "7.1%"
    assert item["lock_in_period"] == "15 years"
    assert item["tax_benefit"] == "80C"
    assert item["summary"] == "Verified benefit summary"
    assert item["sovereign_guarantee"] is None


def test_sakhi_exact_lookup_excludes_review_required_records(monkeypatch):
    class FakeCollection:
        def find_one(self, query):
            return {
                "scheme_id": "review_001",
                "name": {"en": "Needs Review"},
                "verification": {"status": "REVIEW_REQUIRED"},
            }

    monkeypatch.setattr("app.services.gemini_adapter.get_schemes_collection", lambda: FakeCollection())
    adapter = GeminiSakhiAdapter.__new__(GeminiSakhiAdapter)
    assert adapter.resolve_schemes(["review_001"], allow_defaults=False) == []
