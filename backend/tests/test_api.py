import os
import sys
import pytest
from fastapi.testclient import TestClient

backend_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

from app.main import app
from app.routers.schemes import _normalized_verification_status
from seed_data import seed_database

client = TestClient(app)


def test_missing_verification_status_defaults_to_review_required():
    assert _normalized_verification_status({"scheme_id": "missing-status"}) == "review_required"
    assert _normalized_verification_status({"verification": {"status": "REVIEW_REQUIRED"}}) == "review_required"
    assert _normalized_verification_status({"verification_status": "VERIFIED"}) == "verified"


@pytest.fixture(autouse=True)
def ensure_db_seeded():
    seed_database()


def test_health_check():
    res = client.get("/api/health")
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "healthy"
    assert data["database"] == "connected"
    assert data["total_active_schemes"] >= 10
    assert data["total_verified_schemes"] >= 10


def test_get_all_schemes():
    res = client.get("/api/schemes")
    assert res.status_code == 200
    schemes = res.json()
    assert len(schemes) >= 10
    # Unconfirmed scholarships must appear honestly as review_required (verified=False) rather than falsely VERIFIED
    review_items = [s for s in schemes if s.get("verification_status") == "review_required"]
    assert all(s.get("verified") is False for s in review_items)

    # Filtered verified catalog strictly returns VERIFIED schemes only
    res_ver = client.get("/api/schemes?verified=true")
    assert res_ver.status_code == 200
    ver_schemes = res_ver.json()
    assert len(ver_schemes) >= 10
    assert all(s.get("verified") is True for s in ver_schemes)


def test_category_filtering():
    res = client.get("/api/schemes?category=pension")
    assert res.status_code == 200
    schemes = res.json()
    assert len(schemes) >= 2
    for s in schemes:
        assert s["category"] == "pension" or "pension" in (s.get("sub_category") or "")


def test_search_schemes():
    res = client.get("/api/schemes?search=provident")
    assert res.status_code == 200
    schemes = res.json()
    assert len(schemes) >= 1
    assert any(s["scheme_id"] in ["ppf_001", "ppf"] for s in schemes)


def test_scheme_detail_missing_verification_defaults_to_review_required(monkeypatch):
    from app.routers import schemes as schemes_router

    class FakeSchemesCollection:
        def find_one(self, query):
            return {
                "scheme_id": "test_missing_verification_detail",
                "name": {"en": "Test Scheme Without Verification"},
                "category": "EDUCATION",
                "benefits": {},
                "financial": {},
                "ownership": {},
                "eligibility": {},
                "status": {},
            }

    monkeypatch.setattr(
        schemes_router,
        "get_schemes_collection",
        lambda: FakeSchemesCollection(),
    )

    response = client.get("/api/schemes/test_missing_verification_detail")
    assert response.status_code == 200
    data = response.json()
    assert data["verification_status"] == "review_required"
    assert data["verified"] is False


def test_get_scheme_by_id():
    res = client.get("/api/schemes/ppf_001")
    assert res.status_code == 200
    scheme = res.json()
    assert scheme["scheme_id"] == "ppf_001"
    assert "Public Provident Fund" in str(scheme["name"])
    assert scheme["verified"] is True
    assert scheme["official_url"].startswith("http")


def test_recommendations_endpoint():
    payload = {
        "profile": {
            "age": 32,
            "gender": "Female",
            "saving_for": "self",
            "residency_status": "resident"
        },
        "goal": {
            "goal": "wealth"
        },
        "preferences": {
            "monthly_budget": 2000.0,
            "horizon_years": 15,
            "liquidity_preference": "medium",
            "tax_preference": True
        }
    }
    res = client.post("/api/recommendations", json=payload)
    assert res.status_code == 200
    data = res.json()
    assert data["recommendation_type"] in ["exact_match", "exact_matches", "closest_fit"]
    assert len(data["recommendations"]) > 0
    top = data["recommendations"][0]
    assert top["fit_score"] > 0
    assert top["official_url"].startswith("http")
    assert top["last_verified_date"] != ""


def test_compare_endpoint():
    payload = {
        "scheme_ids": ["ppf_001", "nsc_001"],
        "profile": {
            "age": 30,
            "gender": "Male",
            "residency_status": "resident"
        }
    }
    res = client.post("/api/compare", json=payload)
    assert res.status_code == 200
    data = res.json()
    assert data["total_compared"] == 2
    assert len(data["items"]) == 2
    assert data["items"][0]["scheme_id"] in ["ppf_001", "nsc_001"]


def test_admin_endpoints_protection(monkeypatch):
    monkeypatch.setenv("ALLOW_DEV_ADMIN_KEY", "true")
    # 1. Unauthenticated request without header must be rejected with 403
    res_no_auth = client.get("/api/admin/schemes")
    assert res_no_auth.status_code == 403
    assert "Unauthorized" in res_no_auth.json().get("detail", "")

    # 2. Invalid admin key must be rejected with 403
    res_bad_key = client.get("/api/admin/schemes", headers={"X-Admin-Key": "invalid_wrong_key"})
    assert res_bad_key.status_code == 403
    assert "Unauthorized" in res_bad_key.json().get("detail", "")

    # 3. Post creation endpoint must also be protected with 403
    res_post_unauth = client.post("/api/admin/schemes", json={})
    assert res_post_unauth.status_code == 403

    # 4. Valid admin key must successfully authenticate and return full schema catalog
    headers = {"X-Admin-Key": "sanchay_admin_secret_key_2026"}
    res_auth = client.get("/api/admin/schemes", headers=headers)
    assert res_auth.status_code == 200
    all_schemes = res_auth.json()
    assert len(all_schemes) >= 184
    # Validate essential schema fields on admin records
    sample = all_schemes[0]
    assert "scheme_id" in sample and "name" in sample and "verification" in sample


def test_pre_deployment_audit_requires_admin_auth(monkeypatch):
    from app.database import get_users_collection

    users_col = get_users_collection()
    users_before = users_col.count_documents({})

    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.delenv("ADMIN_API_KEY", raising=False)
    monkeypatch.setenv("ALLOW_DEV_ADMIN_KEY", "true")

    # 1. Missing X-Admin-Key on both /api and root prefixes must fail closed with 403 and perform zero DB writes
    for audit_path in ("/api/pre_deployment_audit/run_full_audit", "/pre_deployment_audit/run_full_audit"):
        res_missing = client.get(audit_path)
        assert res_missing.status_code == 403
        assert "Unauthorized" in res_missing.json().get("detail", "")
    assert users_col.count_documents({}) == users_before

    # 2. Invalid/placeholder admin key must be rejected with 403 and perform zero DB writes
    for bad_key in ("invalid_wrong_key", "sanchay_admin_secret_key_2026"):
        res_invalid = client.get(
            "/api/pre_deployment_audit/run_full_audit",
            headers={"X-Admin-Key": bad_key},
        )
        assert res_invalid.status_code == 403
    assert users_col.count_documents({}) == users_before

    # 3. Existing Stage 2 admin routes remain fail-closed without valid key
    assert client.get("/api/admin/sources").status_code == 403
    assert client.get("/api/admin/candidates").status_code == 403
    assert client.post("/api/admin/intelligence/run", json={"dry_run": True}).status_code == 403

    # 4. Valid strong admin key retains authorized audit behavior
    strong_key = "prod_verified_admin_secret_key_for_audit_9876543210"
    monkeypatch.setenv("ADMIN_API_KEY", strong_key)
    try:
        res_valid = client.get(
            "/api/pre_deployment_audit/run_full_audit",
            headers={"X-Admin-Key": strong_key},
        )
        assert res_valid.status_code == 200
        body = res_valid.json()
        assert body.get("overall_status") in ("READY", "NOT READY")
        assert "audit_results" in body
    finally:
        users_col.delete_many({"email": {"$regex": r"^test_user_[ab]_\d+@sanchaytest\.org$"}})

def test_scheme_search_lifecycle_filter_matches_frontend_historical_states(monkeypatch):
    from app.services import scheme_search

    captured = {}

    class FakeCursor:
        def skip(self, _value):
            return self
        def limit(self, _value):
            return self
        def __iter__(self):
            return iter([])

    class FakeSchemesCollection:
        def count_documents(self, query):
            captured["query"] = query
            return 0
        def find(self, query):
            captured["query"] = query
            return FakeCursor()

    def contains_clause(value, expected):
        if value == expected:
            return True
        if isinstance(value, dict):
            return any(contains_clause(child, expected) for child in value.values())
        if isinstance(value, list):
            return any(contains_clause(child, expected) for child in value)
        return False

    monkeypatch.setattr(scheme_search, "get_schemes_collection", lambda: FakeSchemesCollection())

    scheme_search.search_schemes(active_only=True, include_legacy=False)
    default_query = captured["query"]
    assert contains_clause(default_query, {"status.lifecycle_status": {"$in": [
        "closed_to_new_applicants", "superseded", "discontinued", "legacy"
    ]}})
    assert contains_clause(default_query, {"lifecycle_status": {"$in": [
        "closed_to_new_applicants", "superseded", "discontinued", "legacy"
    ]}})
    assert contains_clause(default_query, {"operational_status": {"$in": [
        "closed_to_new_applicants", "superseded", "discontinued"
    ]}})
    assert contains_clause(default_query, {"$nor": [{
        "$or": [
            {"status.legacy": True}, {"legacy": True},
            {"status.active": False}, {"active": False},
            {"status.lifecycle_status": {"$in": ["closed_to_new_applicants", "superseded", "discontinued", "legacy"]}},
            {"lifecycle_status": {"$in": ["closed_to_new_applicants", "superseded", "discontinued", "legacy"]}},
            {"operational_status": {"$in": ["closed_to_new_applicants", "superseded", "discontinued"]}},
        ]
    }]})

    scheme_search.search_schemes(active_only=True, include_legacy=True)
    historical_query = captured["query"]
    assert contains_clause(historical_query, {"status.legacy": True})
    assert contains_clause(historical_query, {"lifecycle_status": {"$in": [
        "closed_to_new_applicants", "superseded", "discontinued", "legacy"
    ]}})


def test_scheme_search_can_include_historical_records_when_active_filter_disabled(monkeypatch):
    from app.services import scheme_search

    captured = {}
    class FakeCursor:
        def skip(self, _value): return self
        def limit(self, _value): return self
        def __iter__(self): return iter([])
    class FakeCollection:
        def count_documents(self, query):
            captured["query"] = query
            return 0
        def find(self, query):
            captured["query"] = query
            return FakeCursor()

    monkeypatch.setattr(scheme_search, "get_schemes_collection", lambda: FakeCollection())
    scheme_search.search_schemes(active_only=False, include_legacy=True)
    assert captured["query"] == {}
def test_inmemory_collection_supports_nor_operator_and_lifecycle_search(monkeypatch, tmp_path):
    from app.database import InMemoryMongoCollection
    from app.services import scheme_search

    collection = InMemoryMongoCollection(
        filename=tmp_path / "lifecycle_nor_test.json",
        primary_key="scheme_id",
    )
    collection.insert_many([
        {
            "scheme_id": "active_test",
            "status": {"active": True, "legacy": False, "lifecycle_status": "active"},
        },
        {
            "scheme_id": "discontinued_test",
            "status": {"active": False, "legacy": True, "lifecycle_status": "discontinued"},
        },
        {
            "scheme_id": "superseded_test",
            "status": {"active": False, "legacy": False, "lifecycle_status": "superseded"},
        },
    ])

    monkeypatch.setattr(scheme_search, "get_schemes_collection", lambda: collection)

    default_results, default_total = scheme_search.search_schemes(
        active_only=True,
        include_legacy=False,
        page_size=20,
    )
    assert default_total == 1
    assert [item["scheme_id"] for item in default_results] == ["active_test"]

    historical_results, historical_total = scheme_search.search_schemes(
        active_only=True,
        include_legacy=True,
        page_size=20,
    )
    assert historical_total == 3
    assert {item["scheme_id"] for item in historical_results} == {
        "active_test", "discontinued_test", "superseded_test"
    }

    all_results, all_total = scheme_search.search_schemes(
        active_only=False,
        include_legacy=True,
        page_size=20,
    )
    assert all_total == 3
    assert len(all_results) == 3


def test_inmemory_collection_nor_matches_mongo_semantics(tmp_path):
    from app.database import InMemoryMongoCollection

    collection = InMemoryMongoCollection(
        filename=tmp_path / "nor_operator_test.json",
        primary_key="scheme_id",
    )
    collection.insert_many([
        {"scheme_id": "keep", "status": {"active": True}},
        {"scheme_id": "exclude", "status": {"active": False}},
        {"scheme_id": "missing"},
    ])

    query = {"$nor": [{"status.active": False}]}
    assert collection.count_documents(query) == 2
    assert {item["scheme_id"] for item in collection.find(query)} == {"keep", "missing"}
