"""Focused Stage 2A tests: Source Registry, Nationwide Discovery, Non-Destructive Sync, DB Isolation & Admin Auth."""

import copy
import json
import os
import sys
from pathlib import Path
from typing import Any, Dict, List

import pytest
from bson import ObjectId
from fastapi.testclient import TestClient

backend_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

import seed_master
from app import database as db_mod
from app import main as main_mod
from app.database import InMemoryMongoCollection, MongoDatabaseWrapper
from app.main import app
from app.routers import sources as sources_router
from app.schemas_intelligence import (
    AccessVerificationState,
    CollectionMethod,
    SourceAccessPolicy,
    SourceAccessPolicyUpdateRequest,
    SourceJurisdiction,
    SourceRegistryCreateRequest,
    SourceRegistryEntry,
)
from app.services import source_discovery, source_registry
from app.services.serialization import is_object_id

DEV_TEST_ADMIN_KEY = "sanchay_admin_secret_key_2026"
client = TestClient(app)


def _assert_no_objectid_or_secret(payload: Any, forbidden_secrets: List[str], path: str = "root") -> None:
    assert not is_object_id(payload), f"BSON ObjectId leaked at {path}"
    if isinstance(payload, dict):
        assert "_id" not in payload, f"Internal '_id' key leaked at {path}"
        for k, v in payload.items():
            assert str(k).lower() not in {"password", "secret", "admin_api_key", "x-admin-key"}
            _assert_no_objectid_or_secret(v, forbidden_secrets, f"{path}.{k}")
    elif isinstance(payload, list):
        for i, item in enumerate(payload):
            _assert_no_objectid_or_secret(item, forbidden_secrets, f"{path}[{i}]")
    elif isinstance(payload, str):
        for secret in forbidden_secrets:
            if secret:
                assert secret not in payload, f"Sensitive secret leaked at {path}"


def test_source_schema_validation_and_safe_enablement():
    with pytest.raises(ValueError, match="crawl_allowed"):
        SourceRegistryEntry(
            source_id="src_test_invalid_enable",
            source_name="Test Ministry Portal",
            jurisdiction=SourceJurisdiction(level="central", code="IN", name="All India"),
            official_domain="myscheme.gov.in",
            source_url="https://www.myscheme.gov.in/",
            enabled=True,
            access_policy=SourceAccessPolicy(
                verification_state=AccessVerificationState.PENDING_ACCESS_CHECK,
                crawl_allowed=False,
            ),
        )

    entry = SourceRegistryEntry(
        source_id="src_test_valid_disabled",
        source_name="Test Ministry Portal",
        jurisdiction=SourceJurisdiction(level="central", code="IN", name="All India"),
        official_domain="www.myscheme.gov.in",
        source_url="https://www.myscheme.gov.in/",
        collection_method=CollectionMethod.MANUAL_ONLY,
        enabled=False,
    )
    assert entry.enabled is False
    assert entry.access_policy.verification_state == AccessVerificationState.PENDING_ACCESS_CHECK


def test_url_validation_rejects_invalid_credentials_and_forbidden_hosts():
    valid_url, domain = source_registry.validate_and_normalize_source_url(
        "https://www.myscheme.gov.in/schemes/pm-kisan",
        "myscheme.gov.in",
    )
    assert valid_url.startswith("https://www.myscheme.gov.in/")
    assert domain == "www.myscheme.gov.in"

    bad_urls = [
        "ftp://india.gov.in/schemes",
        "javascript:alert(1)",
        "https://user:pass@india.gov.in/schemes",
        "https://india.gov.in",  # no path invalid? no, valid -> check domain mismatch separately below
    ]
    for u in bad_urls[:3]:
        with pytest.raises(ValueError):
            source_registry.validate_and_normalize_source_url(u)

    with pytest.raises(ValueError, match="does not match"):
        source_registry.validate_and_normalize_source_url(
            "https://evil-example.com/schemes",
            "india.gov.in",
        )

    forbidden_hosts = [
        "http://localhost:8000/schemes",
        "http://127.0.0.1:8080/api",
        "http://10.0.0.5/internal",
        "http://192.168.1.10/admin",
        "http://169.254.169.254/latest/meta-data/",
        "http://[::1]/test",
        "https://service.internal/schemes",
        "https://1.1.1.1/raw-ip",
    ]
    for bad_host in forbidden_hosts:
        with pytest.raises(ValueError):
            source_registry.validate_and_normalize_source_url(bad_host)


def test_canonical_jurisdiction_normalization():
    mh = source_registry.normalize_source_jurisdiction("Mumbai", "state")
    assert mh.code == "IN-MH"
    assert mh.name == "Maharashtra"
    assert mh.level.value == "state"

    mh_code = source_registry.normalize_source_jurisdiction("IN-MH")
    assert mh_code.name == "Maharashtra"

    central = source_registry.normalize_source_jurisdiction("All India / Central")
    assert central.code == "IN"
    assert central.level.value == "central"

    ch = source_registry.normalize_source_jurisdiction("Chandigarh", "ut")
    assert ch.code == "IN-CH"
    assert ch.name == "Chandigarh"
    assert ch.level.value == "ut"

    with pytest.raises(ValueError, match="level mismatch"):
        source_registry.normalize_source_jurisdiction("Chandigarh", "state")

    with pytest.raises(ValueError, match="Unrecognized jurisdiction"):
        source_registry.normalize_source_jurisdiction("Atlantis", "state")


def test_deterministic_seeding_dedup_and_36_jurisdictions_coverage(tmp_path):
    iso_sources = InMemoryMongoCollection(tmp_path / "src_reg.json", primary_key="source_id")
    iso_audits = InMemoryMongoCollection(tmp_path / "audits.json", primary_key="audit_id")

    first = source_discovery.seed_source_registry_if_missing(col=iso_sources, audit_col=iso_audits, record_audit=True)
    second = source_discovery.seed_source_registry_if_missing(col=iso_sources, audit_col=iso_audits, record_audit=True)

    assert first["inserted"] >= 150
    assert second["inserted"] == 0
    assert second["preserved_existing"] == first["total_manifest_sources"]

    # Every seeded record starts safe/disabled and deduplicated
    all_docs = list(iso_sources.find({}))
    ids = [d["source_id"] for d in all_docs]
    assert len(ids) == len(set(ids))
    assert all(d["enabled"] is False for d in all_docs)
    assert all(d["access_policy"]["verification_state"] == "pending_access_check" for d in all_docs)

    summary = source_registry.build_coverage_summary(col=iso_sources)
    assert summary.states_total == 28
    assert summary.uts_total == 8
    assert summary.subnational_jurisdictions_total == 36
    # 1 Central + 28 States + 8 UTs = 37 entries
    assert len(summary.coverage) == 37
    assert summary.jurisdictions_with_sources + summary.jurisdictions_needing_discovery == 36
    assert summary.jurisdictions_needing_discovery > 0
    needs_disc = [c for c in summary.coverage if c.coverage_status.value == "needs_discovery"]
    assert all(c.total_sources == 0 for c in needs_disc)
    assert any(c.name == "Ladakh" and c.coverage_status.value == "needs_discovery" for c in needs_disc)


def test_non_destructive_startup_sync_preserves_existing_and_inserts_missing(monkeypatch, tmp_path):
    # Prepare schemes store missing 1 scheme and having 1 customized scheme
    schemes_master = json.loads(Path(seed_master.MASTER_DATA_PATH).read_text(encoding="utf-8"))
    modified_ppf = copy.deepcopy(next(s for s in schemes_master if s["scheme_id"] == "ppf_001"))
    modified_ppf["benefits"]["summary"] = "APPROVED STAGE 2 OVERRIDE SUMMARY"
    modified_ppf["freshness"] = {
        "last_checked_at": "2026-12-11T00:00:00Z",
        "check_status": "OK",
        "stale_after_days": 90,
        "needs_human_review": False,
    }
    subset_schemes = [copy.deepcopy(s) for s in schemes_master if s["scheme_id"] not in {"ppf_001", "apy_001"}]
    subset_schemes.insert(0, modified_ppf)

    schemes_file = tmp_path / "schemes_store.json"
    schemes_file.write_text(json.dumps(subset_schemes, indent=2), encoding="utf-8")
    iso_schemes = InMemoryMongoCollection(schemes_file, default_master=Path(seed_master.MASTER_DATA_PATH), primary_key="scheme_id")

    monkeypatch.setattr(seed_master, "get_schemes_collection", lambda: iso_schemes)
    result = seed_master.seed_master_schemes(seed_master.MASTER_DATA_PATH)
    assert result["duplicates"] == len(subset_schemes)
    assert result["successfully_imported"] == 1  # only missing apy_001 inserted

    ppf_after = iso_schemes.find_one({"scheme_id": "ppf_001"})
    assert ppf_after["benefits"]["summary"] == "APPROVED STAGE 2 OVERRIDE SUMMARY"
    assert ppf_after["freshness"]["check_status"] == "OK"
    assert iso_schemes.find_one({"scheme_id": "apy_001"}) is not None

    # Now test Free Benefits non-destructive startup sync via isolated MongoDatabaseWrapper
    fb_master_path = Path(backend_dir) / "data" / "free_benefits_master.json"
    fb_master = json.loads(fb_master_path.read_text(encoding="utf-8"))
    custom_pmgkay = copy.deepcopy(next(b for b in fb_master if b["benefit_id"] == "CENTRAL-PMGKAY"))
    custom_pmgkay["benefit"] = "APPROVED FREE BENEFIT OVERRIDE"
    subset_fb = [copy.deepcopy(b) for b in fb_master if b["benefit_id"] not in {"CENTRAL-PMGKAY", "CENTRAL-PM-DAKSH"}]
    subset_fb.insert(0, custom_pmgkay)

    fb_file = tmp_path / "free_benefits_store.json"
    fb_file.write_text(json.dumps(subset_fb, indent=2), encoding="utf-8")
    iso_fb = InMemoryMongoCollection(fb_file, default_master=fb_master_path, primary_key="benefit_id")
    iso_lic = InMemoryMongoCollection(tmp_path / "lic_plans.json", primary_key="plan_id")
    iso_src = InMemoryMongoCollection(tmp_path / "source_reg.json", primary_key="source_id")

    monkeypatch.setattr(main_mod, "init_db", lambda: None)
    monkeypatch.setattr(main_mod, "get_schemes_collection", lambda: iso_schemes)
    monkeypatch.setattr(main_mod, "get_free_benefits_collection", lambda: iso_fb)
    monkeypatch.setattr(main_mod, "get_lic_plans_collection", lambda: iso_lic)
    monkeypatch.setattr(main_mod, "get_source_registry_collection", lambda: iso_src)
    monkeypatch.setattr(main_mod, "seed_lic_database", lambda: {"successfully_imported": 0})
    monkeypatch.setattr(source_discovery, "get_source_registry_collection", lambda: iso_src)

    main_mod.on_startup()

    assert iso_fb.find_one({"benefit_id": "CENTRAL-PMGKAY"})["benefit"] == "APPROVED FREE BENEFIT OVERRIDE"
    assert iso_fb.find_one({"benefit_id": "CENTRAL-PM-DAKSH"}) is not None
    assert iso_src.count_documents({}) >= 150


def test_independent_fallback_stores_and_primary_keys(monkeypatch, tmp_path):
    monkeypatch.setattr(db_mod, "FALLBACK_SCHEMES_FILE", tmp_path / "schemes_store.json")
    monkeypatch.setattr(db_mod, "FALLBACK_LOGS_FILE", tmp_path / "logs_store.json")
    monkeypatch.setattr(db_mod, "FALLBACK_USERS_FILE", tmp_path / "users_store.json")
    monkeypatch.setattr(db_mod, "FALLBACK_LIC_PLANS_FILE", tmp_path / "lic_plans_store.json")
    monkeypatch.setattr(db_mod, "FALLBACK_LIC_INFO_FILE", tmp_path / "lic_information_store.json")
    monkeypatch.setattr(db_mod, "FALLBACK_FREE_BENEFITS_FILE", tmp_path / "free_benefits_store.json")
    monkeypatch.setattr(db_mod, "FALLBACK_SOURCE_REGISTRY_FILE", tmp_path / "source_registry_store.json")
    monkeypatch.setattr(db_mod, "FALLBACK_SOURCE_SNAPSHOTS_FILE", tmp_path / "source_snapshots_store.json")
    monkeypatch.setattr(db_mod, "FALLBACK_CANDIDATE_UPDATES_FILE", tmp_path / "candidate_updates_store.json")
    monkeypatch.setattr(db_mod, "FALLBACK_SCHEME_VERSIONS_FILE", tmp_path / "scheme_versions_store.json")
    monkeypatch.setattr(db_mod, "FALLBACK_COLLECTOR_RUNS_FILE", tmp_path / "collector_runs_store.json")
    monkeypatch.setattr(db_mod, "FALLBACK_AUDIT_LOGS_FILE", tmp_path / "audit_logs_store.json")
    monkeypatch.setattr(db_mod, "FALLBACK_COLLECTOR_LOCKS_FILE", tmp_path / "collector_locks_store.json")

    wrapper = MongoDatabaseWrapper(real_db=None)
    logs_col = wrapper.get_collection("recommendation_logs")
    expected_collections = [
        ("source_registry", "source_id", "src_1", "source_registry_store.json"),
        ("source_snapshots", "snapshot_id", "snap_1", "source_snapshots_store.json"),
        ("candidate_updates", "candidate_id", "cand_1", "candidate_updates_store.json"),
        ("scheme_versions", "version_id", "ver_1", "scheme_versions_store.json"),
        ("collector_runs", "run_id", "run_1", "collector_runs_store.json"),
        ("audit_logs", "audit_id", "aud_1", "audit_logs_store.json"),
        ("collector_locks", "lock_id", "lock_1", "collector_locks_store.json"),
    ]

    for col_name, pk_field, pk_val, fname in expected_collections:
        col = wrapper.get_collection(col_name)
        assert col is not logs_col
        res = col.insert_one({pk_field: pk_val, "status": "initial"})
        assert res.inserted_id == pk_val
        assert col.find_one({pk_field: pk_val})["status"] == "initial"
        col.update_one({pk_field: pk_val}, {"$setOnInsert": {"status": "should_not_apply"}}, upsert=True)
        assert col.find_one({pk_field: pk_val})["status"] == "initial"
        assert (tmp_path / fname).exists()
        assert col.delete_one({pk_field: pk_val}).deleted_count == 1
        assert col.find_one({pk_field: pk_val}) is None

    assert not (tmp_path / "logs_store.json").exists()


def test_authenticated_source_api_objectid_and_audit_logs(monkeypatch, tmp_path):
    iso_src = InMemoryMongoCollection(tmp_path / "source_registry.json", primary_key="source_id")
    iso_audits = InMemoryMongoCollection(tmp_path / "audit_logs.json", primary_key="audit_id")
    source_discovery.seed_source_registry_if_missing(col=iso_src, audit_col=iso_audits, record_audit=False)

    # Inject live BSON ObjectIds on stored source docs to verify safe response serialization
    seeded_docs = list(iso_src.find({}))
    sample_id = seeded_docs[0]["source_id"]
    iso_src._data[sample_id]["_id"] = ObjectId()
    iso_src._data[sample_id]["audit_ref"] = ObjectId()

    monkeypatch.setenv("ALLOW_DEV_ADMIN_KEY", "true")
    monkeypatch.setattr(source_registry, "get_source_registry_collection", lambda: iso_src)
    monkeypatch.setattr(source_registry, "get_audit_logs_collection", lambda: iso_audits)
    monkeypatch.setattr(sources_router, "get_audit_logs_collection", lambda: iso_audits)

    # Unauthenticated & invalid key rejected
    assert client.get("/api/admin/sources").status_code == 403
    assert client.get("/api/admin/sources/coverage").status_code == 403
    assert client.post("/api/admin/sources", json={}).status_code == 403
    assert client.get("/api/admin/sources", headers={"X-Admin-Key": "wrong_key"}).status_code == 403

    headers = {"X-Admin-Key": DEV_TEST_ADMIN_KEY}

    # Authenticated read + BSON ObjectId sanitization check
    res_list = client.get("/api/admin/sources?level=state", headers=headers)
    assert res_list.status_code == 200
    sources_list = res_list.json()
    assert len(sources_list) > 0
    _assert_no_objectid_or_secret(sources_list, [DEV_TEST_ADMIN_KEY])

    res_single = client.get(f"/api/admin/sources/{sample_id}", headers=headers)
    assert res_single.status_code == 200
    _assert_no_objectid_or_secret(res_single.json(), [DEV_TEST_ADMIN_KEY])
    assert isinstance(iso_src._data[sample_id]["_id"], ObjectId)

    res_cov = client.get("/api/admin/sources/coverage", headers=headers)
    assert res_cov.status_code == 200
    cov = res_cov.json()
    assert cov["states_total"] == 28
    assert cov["uts_total"] == 8

    # Register new valid official source -> persisted + audit logged + rejects duplicate
    new_payload = {
        "source_name": "Chandigarh UT Official Portal",
        "jurisdiction_level": "ut",
        "jurisdiction_name": "Chandigarh",
        "official_domain": "chandigarh.gov.in",
        "source_url": "https://chandigarh.gov.in/departments",
        "source_type": "portal",
        "collection_method": "manual_only",
        "enabled": False,
    }
    res_create = client.post("/api/admin/sources", headers=headers, json=new_payload)
    assert res_create.status_code == 201
    created_source = res_create.json()["source"]
    created_id = created_source["source_id"]
    assert created_source["jurisdiction"]["code"] == "IN-CH"
    assert created_source["enabled"] is False
    assert created_source["access_policy"]["verification_state"] == "pending_access_check"

    res_dup = client.post("/api/admin/sources", headers=headers, json=new_payload)
    assert res_dup.status_code == 409

    # Cannot enable while crawl_allowed is False
    res_bad_enable = client.patch(
        f"/api/admin/sources/{created_id}/access-policy",
        headers=headers,
        json={"enabled": True},
    )
    assert res_bad_enable.status_code == 400

    # Safe policy update records audit log without secrets
    res_patch = client.patch(
        f"/api/admin/sources/{created_id}/access-policy",
        headers=headers,
        json={
            "verification_state": "manual_only",
            "crawl_allowed": False,
            "notes": "Verified official portal; manual review only.",
        },
    )
    assert res_patch.status_code == 200
    assert res_patch.json()["source"]["access_policy"]["verification_state"] == "manual_only"

    res_audits = client.get("/api/admin/sources/audit/logs", headers=headers)
    assert res_audits.status_code == 200
    audit_entries = res_audits.json()
    assert len(audit_entries) >= 2
    _assert_no_objectid_or_secret(audit_entries, [DEV_TEST_ADMIN_KEY])
    assert any(a["action"] == "source_created" and a["target_id"] == created_id for a in audit_entries)
    assert any(a["action"] == "source_access_policy_updated" and a["target_id"] == created_id for a in audit_entries)


def test_production_admin_auth_fails_closed_when_secret_missing_or_weak(monkeypatch, tmp_path):
    iso_src = InMemoryMongoCollection(tmp_path / "source_registry.json", primary_key="source_id")
    monkeypatch.setattr(source_registry, "get_source_registry_collection", lambda: iso_src)

    # 1. Generic deployment with NO production marker, NO ADMIN_API_KEY, and NO ALLOW_DEV_ADMIN_KEY opt-in fails closed
    for var in ("ENVIRONMENT", "APP_ENV", "FASTAPI_ENV", "NODE_ENV", "RENDER", "RENDER_SERVICE_ID", "VERCEL", "ADMIN_API_KEY", "ALLOW_DEV_ADMIN_KEY"):
        monkeypatch.delenv(var, raising=False)
    assert client.get("/api/admin/sources", headers={"X-Admin-Key": DEV_TEST_ADMIN_KEY}).status_code == 403
    assert client.get("/api/admin/schemes", headers={"X-Admin-Key": DEV_TEST_ADMIN_KEY}).status_code == 403

    # 2. Explicit local development opt-in allows dev key only outside production/staging
    monkeypatch.setenv("ALLOW_DEV_ADMIN_KEY", "true")
    assert client.get("/api/admin/sources/coverage", headers={"X-Admin-Key": DEV_TEST_ADMIN_KEY}).status_code == 200

    # 3. Production with missing key fails closed even if ALLOW_DEV_ADMIN_KEY=true is set
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.delenv("ADMIN_API_KEY", raising=False)
    assert client.get("/api/admin/sources", headers={"X-Admin-Key": DEV_TEST_ADMIN_KEY}).status_code == 403
    assert client.get("/api/admin/schemes", headers={"X-Admin-Key": DEV_TEST_ADMIN_KEY}).status_code == 403

    # 4. Production with placeholder key fails closed
    monkeypatch.setenv("ADMIN_API_KEY", DEV_TEST_ADMIN_KEY)
    assert client.get("/api/admin/sources", headers={"X-Admin-Key": DEV_TEST_ADMIN_KEY}).status_code == 403

    # 5. Short key (< 16 chars) rejected in both production and generic environments
    monkeypatch.setenv("ADMIN_API_KEY", "short_key_123")
    assert client.get("/api/admin/sources", headers={"X-Admin-Key": "short_key_123"}).status_code == 403
    monkeypatch.delenv("ENVIRONMENT", raising=False)
    assert client.get("/api/admin/sources", headers={"X-Admin-Key": "short_key_123"}).status_code == 403

    # 6. Production with valid strong key accepts only the strong secret
    monkeypatch.setenv("ENVIRONMENT", "production")
    strong_secret = "stage2a_strong_production_admin_secret_987654"
    monkeypatch.setenv("ADMIN_API_KEY", strong_secret)
    assert client.get("/api/admin/sources", headers={"X-Admin-Key": DEV_TEST_ADMIN_KEY}).status_code == 403
    res_ok = client.get("/api/admin/sources/coverage", headers={"X-Admin-Key": strong_secret})
    assert res_ok.status_code == 200
    _assert_no_objectid_or_secret(res_ok.json(), [strong_secret, DEV_TEST_ADMIN_KEY])


def test_official_domain_matching_strict_subdomain_rules():
    accepted = [
        ("https://example.gov.in/schemes", "example.gov.in"),
        ("https://www.example.gov.in/schemes", "example.gov.in"),
        ("https://services.example.gov.in/apply", "example.gov.in"),
        ("https://SERVICES.EXAMPLE.GOV.IN/apply", "EXAMPLE.GOV.IN."),
    ]
    for url, declared in accepted:
        norm_url, host = source_registry.validate_and_normalize_source_url(url, declared)
        assert norm_url.startswith("https://")
        assert host == declared.strip().lower().rstrip(".") or host.endswith(".example.gov.in")

    rejected = [
        ("https://gov.in/schemes", "example.gov.in"),
        ("https://other.gov.in/schemes", "example.gov.in"),
        ("https://example.gov.in.attacker.com/schemes", "example.gov.in"),
        ("https://attackerexample.gov.in/schemes", "example.gov.in"),
    ]
    for url, declared in rejected:
        with pytest.raises(ValueError, match="does not match"):
            source_registry.validate_and_normalize_source_url(url, declared)


def test_non_standard_ipv4_notations_rejected_while_domains_allowed():
    non_standard_ips = [
        "http://0x7f.0.0.1/",
        "http://0177.0.0.1/",
        "http://2130706433/",
        "http://127.1/",
        "http://0x7f000001/",
        "http://10.1/",
    ]
    for bad_url in non_standard_ips:
        with pytest.raises(ValueError):
            source_registry.validate_and_normalize_source_url(bad_url)

    valid_domains = [
        "https://india.gov.in/",
        "https://www.myscheme.gov.in/schemes/pm-kisan",
        "https://v2.pmjay.gov.in/",
        "https://123.example.gov.in/",
    ]
    for good_url in valid_domains:
        norm, host = source_registry.validate_and_normalize_source_url(good_url)
        assert norm == good_url
        assert host


def test_audit_failure_rolls_back_registration_and_policy_update(monkeypatch, tmp_path):
    class _FailingAuditCollection:
        def __init__(self):
            self.calls = 0

        def insert_one(self, _doc):
            self.calls += 1
            raise RuntimeError("Simulated audit storage write failure")

        def find(self, _q=None):
            return []

    iso_src = InMemoryMongoCollection(tmp_path / "source_registry.json", primary_key="source_id")
    failing_audits = _FailingAuditCollection()

    monkeypatch.setenv("ALLOW_DEV_ADMIN_KEY", "true")
    monkeypatch.setattr(source_registry, "get_source_registry_collection", lambda: iso_src)
    monkeypatch.setattr(source_registry, "get_audit_logs_collection", lambda: failing_audits)
    monkeypatch.setattr(sources_router, "get_audit_logs_collection", lambda: failing_audits)

    headers = {"X-Admin-Key": DEV_TEST_ADMIN_KEY}
    create_payload = {
        "source_name": "Rajasthan Official Test Portal",
        "jurisdiction_level": "state",
        "jurisdiction_name": "Rajasthan",
        "official_domain": "rajasthan.gov.in",
        "source_url": "https://rajasthan.gov.in/schemes",
        "source_type": "portal",
        "collection_method": "manual_only",
        "enabled": False,
    }

    # Audit failure during registration must roll back source_registry insert and return 500
    res_reg_fail = client.post("/api/admin/sources", headers=headers, json=create_payload)
    assert res_reg_fail.status_code == 500
    assert "rolled back" in res_reg_fail.json()["detail"].lower()
    assert iso_src.count_documents({}) == 0
    assert failing_audits.calls == 1

    # Seed one valid source cleanly using working audit storage, then simulate audit failure on PATCH
    working_audits = InMemoryMongoCollection(tmp_path / "working_audits.json", primary_key="audit_id")
    monkeypatch.setattr(source_registry, "get_audit_logs_collection", lambda: working_audits)
    res_ok = client.post("/api/admin/sources", headers=headers, json=create_payload)
    assert res_ok.status_code == 201
    sid = res_ok.json()["source"]["source_id"]
    before_doc = copy.deepcopy(iso_src.find_one({"source_id": sid}))
    assert working_audits.count_documents({}) == 1

    # Invalid update (400) must not create false audit logs
    res_invalid = client.patch(f"/api/admin/sources/{sid}/access-policy", headers=headers, json={"enabled": True})
    assert res_invalid.status_code == 400
    assert working_audits.count_documents({}) == 1

    # Audit failure during PATCH must roll back source_registry to exact prior state
    monkeypatch.setattr(source_registry, "get_audit_logs_collection", lambda: failing_audits)
    res_patch_fail = client.patch(
        f"/api/admin/sources/{sid}/access-policy",
        headers=headers,
        json={
            "verification_state": "manual_only",
            "crawl_allowed": False,
            "notes": "Should be rolled back when audit fails",
        },
    )
    assert res_patch_fail.status_code == 500
    assert "rolled back" in res_patch_fail.json()["detail"].lower()
    after_doc = iso_src.find_one({"source_id": sid})
    assert after_doc == before_doc
