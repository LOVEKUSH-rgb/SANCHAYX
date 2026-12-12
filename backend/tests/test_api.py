import os
import sys
import pytest
from fastapi.testclient import TestClient

backend_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

from app.main import app
from seed_data import seed_database

client = TestClient(app)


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
