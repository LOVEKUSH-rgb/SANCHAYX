"""Focused Stage 2D offline tests for Controlled Onboarding, CLI, Monitoring & Recovery."""

import datetime
import json
import os
import sys
import uuid
from pathlib import Path
from typing import Any, Dict

import httpx
import pytest
from fastapi.testclient import TestClient

backend_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

import app.database as db_mod
from app.database import InMemoryMongoCollection
from app.main import app, _resolve_cors_configuration
from app.schemas_intelligence import SourceAccessPolicyUpdateRequest
from app.services import (
    intelligence_pipeline,
    source_access_check,
    source_registry,
)
import tests.test_stage2d_staging_integration as staging_mod


def _make_stage2d_env(tmp_path: Path):
    reg = InMemoryMongoCollection(tmp_path / "registry.json", primary_key="source_id")
    snap = InMemoryMongoCollection(
        tmp_path / "snapshots.json",
        primary_key="snapshot_id",
        enforce_unique_key=True,
        unique_compound_indexes=[("source_id", "sha256_hash")],
    )
    ext = InMemoryMongoCollection(
        tmp_path / "extracted.json",
        primary_key="extraction_id",
        enforce_unique_key=True,
        unique_compound_indexes=[("snapshot_id",)],
    )
    cand = InMemoryMongoCollection(
        tmp_path / "candidates.json",
        primary_key="candidate_id",
        enforce_unique_key=True,
        unique_compound_indexes=[("candidate_key",)],
        partial_unique_indexes=[(("equivalence_key",), {"approval_status": "pending_review"})],
    )
    ver = InMemoryMongoCollection(
        tmp_path / "versions.json",
        primary_key="version_id",
        enforce_unique_key=True,
        unique_compound_indexes=[("candidate_id",)],
    )
    runs = InMemoryMongoCollection(tmp_path / "runs.json", primary_key="run_id")
    locks = InMemoryMongoCollection(tmp_path / "locks.json", primary_key="lock_id", enforce_unique_key=True)
    aud = InMemoryMongoCollection(tmp_path / "audit_logs.json", primary_key="audit_id")
    sch = InMemoryMongoCollection(tmp_path / "schemes.json", primary_key="scheme_id")
    fb = InMemoryMongoCollection(tmp_path / "free_benefits.json", primary_key="benefit_id")
    return {
        "reg": reg,
        "snap": snap,
        "ext": ext,
        "cand": cand,
        "ver": ver,
        "runs": runs,
        "locks": locks,
        "aud": aud,
        "sch": sch,
        "fb": fb,
    }


def _seed_pending_source(env, source_id="src_onboard_01", url="https://example.gov.in/scheme.html", domain="example.gov.in"):
    doc = {
        "source_id": source_id,
        "source_name": f"Ministry Portal {source_id}",
        "jurisdiction": {"level": "central", "code": "IN", "name": "All India"},
        "official_domain": domain,
        "source_url": url,
        "source_type": "scheme_page",
        "collection_method": "manual_only",
        "associated_scheme_ids": ["ppf_001"],
        "checking_frequency_hours": 168,
        "access_policy": {
            "verification_state": "pending_access_check",
            "robots_checked_at": None,
            "crawl_allowed": False,
            "min_delay_seconds": 5,
            "requires_agreement": False,
        },
        "source_status": "pending_access_check",
        "reliability_level": "primary_ministry",
        "enabled": False,
    }
    env["reg"].insert_one(doc)
    return doc


def _patch_app_env(monkeypatch, env):
    class _EnvDB:
        def __init__(self, m):
            self._m = m

        def get_collection(self, name):
            return self._m[name]

        def __getitem__(self, name):
            return self._m[name]

    mapping = {
        "source_registry": env["reg"],
        "source_snapshots": env["snap"],
        "extracted_documents": env["ext"],
        "candidate_updates": env["cand"],
        "scheme_versions": env["ver"],
        "collector_runs": env["runs"],
        "collector_locks": env["locks"],
        "audit_logs": env["aud"],
        "schemes": env["sch"],
        "free_benefits": env["fb"],
    }
    monkeypatch.setattr(db_mod, "_db", _EnvDB(mapping))
    monkeypatch.setattr(db_mod, "_use_fallback", True)
    monkeypatch.setattr(db_mod, "is_mongodb_active", lambda: False)


# ---------------------------------------------------------------------------
# Phase 1: Access Pre-Flight, Controlled Onboarding & Env/CORS Hardening
# ---------------------------------------------------------------------------

def test_access_preflight_robots_spa_pdf_ssrf_and_read_only_invariant(tmp_path):
    env = _make_stage2d_env(tmp_path)
    src_html = _seed_pending_source(env, source_id="src_html", url="https://example.gov.in/aid.html")
    src_pdf = _seed_pending_source(env, source_id="src_pdf", url="https://example.gov.in/notice.pdf")
    src_dis = _seed_pending_source(env, source_id="src_dis", url="https://blocked.gov.in/secret")
    src_spa = _seed_pending_source(env, source_id="src_spa", url="https://spa.gov.in/", domain="spa.gov.in")
    src_bad_ct = _seed_pending_source(env, source_id="src_badct", url="https://raw.gov.in/archive.zip", domain="raw.gov.in")

    def _handler(req: httpx.Request):
        host = req.url.host
        if host == "blocked.gov.in":
            if req.url.path == "/robots.txt":
                return httpx.Response(200, text="User-agent: *\nDisallow: /\nCrawl-delay: 2\n")
            return httpx.Response(200, headers={"Content-Type": "text/html"}, text="<html><body><main>Secret</main></body></html>")
        if host == "spa.gov.in":
            if req.url.path == "/robots.txt":
                return httpx.Response(200, text="User-agent: *\nAllow: /\n")
            return httpx.Response(
                200,
                headers={"Content-Type": "text/html"},
                text='<html><body><div id="root"></div><script src="/app.js"></script></body></html>',
            )
        if host == "raw.gov.in":
            if req.url.path == "/robots.txt":
                return httpx.Response(200, text="User-agent: *\nAllow: /\n")
            return httpx.Response(200, headers={"Content-Type": "application/zip"}, content=b"PK\x03\x04zipdata")

        if req.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nAllow: /\nCrawl-delay: 3\n")
        if req.url.path.endswith(".pdf"):
            return httpx.Response(200, headers={"Content-Type": "application/pdf"}, content=b"%PDF-1.4\n%fake\n")
        return httpx.Response(
            200,
            headers={"Content-Type": "text/html"},
            text="<html><body><main><h1>Ministry Scheme Details</h1><p>Verified scheme assistance Rs. 6,000 per year for eligible beneficiaries.</p></main></body></html>",
        )

    transport = httpx.MockTransport(_handler)

    # 1. HTML pre-flight enforces minimum 5s delay cleanly and NEVER enables source
    res_html = source_access_check.run_source_access_preflight(
        src_html["source_id"],
        transport=transport,
        registry_col=env["reg"],
        audit_col=env["aud"],
        sleep_fn=lambda _s: None,
    )
    assert res_html["technical_accessible"] is True
    assert res_html["robots_allowed"] is True
    assert res_html["crawl_delay_seconds"] >= 5.0
    assert res_html["content_type_supported"] is True
    assert res_html["recommended_collection_method"] == "http_html"
    assert res_html["terms_review_required"] is True
    assert res_html["administrator_approval_required"] is True
    stored_html = env["reg"].find_one({"source_id": "src_html"})
    assert stored_html["enabled"] is False
    assert stored_html["access_policy"]["crawl_allowed"] is False
    assert stored_html["access_policy"]["verification_state"] == "pending_access_check"
    assert stored_html["collection_method"] == "manual_only"

    # 2. PDF pre-flight recommends http_pdf cleanly
    res_pdf = source_access_check.run_source_access_preflight(
        src_pdf["source_id"],
        transport=transport,
        registry_col=env["reg"],
        audit_col=env["aud"],
        sleep_fn=lambda _s: None,
    )
    assert res_pdf["recommended_collection_method"] == "http_pdf"
    assert env["reg"].find_one({"source_id": "src_pdf"})["enabled"] is False

    # 3. Robots disallow keeps recommended_collection_method = manual_only and blocks transition
    res_dis = source_access_check.run_source_access_preflight(
        src_dis["source_id"],
        transport=transport,
        registry_col=env["reg"],
        audit_col=env["aud"],
        sleep_fn=lambda _s: None,
    )
    assert res_dis["robots_allowed"] is False
    assert res_dis["recommended_collection_method"] == "manual_only"

    # 4. SPA JS shell detected safely -> warns and keeps manual_only recommendation
    res_spa = source_access_check.run_source_access_preflight(
        src_spa["source_id"],
        transport=transport,
        registry_col=env["reg"],
        audit_col=env["aud"],
        sleep_fn=lambda _s: None,
    )
    assert res_spa["likely_js_spa_shell"] is True
    assert res_spa["recommended_collection_method"] == "manual_only"

    # 5. Unsupported content type rejected cleanly
    res_badct = source_access_check.run_source_access_preflight(
        src_bad_ct["source_id"],
        transport=transport,
        registry_col=env["reg"],
        audit_col=env["aud"],
        sleep_fn=lambda _s: None,
    )
    assert res_badct["content_type_supported"] is False

    # 6. SSRF override rejected cleanly without crash
    res_ssrf = source_access_check.run_source_access_preflight(
        src_html["source_id"],
        source_url_override="https://127.0.0.1/admin",
        transport=transport,
        registry_col=env["reg"],
        audit_col=env["aud"],
        sleep_fn=lambda _s: None,
    )
    assert res_ssrf["technical_accessible"] is False
    assert res_ssrf["official_domain_valid"] is False
    assert res_ssrf["errors"]


def test_controlled_onboarding_policy_transitions_and_env_hardening(tmp_path, monkeypatch):
    env = _make_stage2d_env(tmp_path)
    src_no_check = _seed_pending_source(env, source_id="src_nocheck")
    src_ready = _seed_pending_source(env, source_id="src_ready")
    src_pdf = _seed_pending_source(env, source_id="src_ready_pdf", url="https://example.gov.in/form.pdf")

    # Cannot switch manual_only -> http_html before access pre-flight
    with pytest.raises(ValueError, match="before running read-only access pre-flight"):
        source_registry.update_source_access_policy(
            src_no_check["source_id"],
            SourceAccessPolicyUpdateRequest(
                collection_method="http_html",
                verification_state="approved_for_collection",
                crawl_allowed=True,
            ),
            col=env["reg"],
            audit_col=env["aud"],
        )

    def _ok_handler(req: httpx.Request):
        if req.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nAllow: /\n")
        if req.url.path.endswith(".pdf"):
            return httpx.Response(200, headers={"Content-Type": "application/pdf"}, content=b"%PDF-1.4\nok\n")
        return httpx.Response(
            200,
            headers={"Content-Type": "text/html"},
            text="<html><body><main><p>Authorized static scheme document content is readable cleanly.</p></main></body></html>",
        )

    t = httpx.MockTransport(_ok_handler)
    source_access_check.run_source_access_preflight("src_ready", transport=t, registry_col=env["reg"], audit_col=env["aud"], sleep_fn=lambda _s: None)
    source_access_check.run_source_access_preflight("src_ready_pdf", transport=t, registry_col=env["reg"], audit_col=env["aud"], sleep_fn=lambda _s: None)

    # Cannot downgrade HTTPS -> HTTP
    with pytest.raises(ValueError, match="downgrade"):
        source_registry.update_source_access_policy(
            "src_ready",
            SourceAccessPolicyUpdateRequest(source_url="http://example.gov.in/aid"),
            col=env["reg"],
            audit_col=env["aud"],
        )

    # Cannot transition across mismatched official domain
    with pytest.raises(ValueError, match="does not match"):
        source_registry.update_source_access_policy(
            "src_ready",
            SourceAccessPolicyUpdateRequest(source_url="https://other.gov.in/aid"),
            col=env["reg"],
            audit_col=env["aud"],
        )

    # Authorized admin transition manual_only -> http_html (keeps enabled=False unless explicitly set!)
    upd_html = source_registry.update_source_access_policy(
        "src_ready",
        SourceAccessPolicyUpdateRequest(
            collection_method="http_html",
            verification_state="approved_for_collection",
            crawl_allowed=True,
            notes="Verified robots & static HTML.",
        ),
        col=env["reg"],
        audit_col=env["aud"],
    )
    assert upd_html["collection_method"] == "http_html"
    assert upd_html["enabled"] is False
    upd_pdf = source_registry.update_source_access_policy(
        "src_ready_pdf",
        SourceAccessPolicyUpdateRequest(
            collection_method="http_pdf",
            verification_state="approved_for_collection",
            crawl_allowed=True,
        ),
        col=env["reg"],
        audit_col=env["aud"],
    )
    assert upd_pdf["collection_method"] == "http_pdf"
    assert upd_pdf["enabled"] is False

    # Verify all 169 seed records remain disabled & .env.example files lack insecure default key
    seed_data = json.load(open(Path(backend_dir) / "data" / "source_registry_seed.json", encoding="utf-8"))["sources"]
    assert len(seed_data) == 169
    assert sum(1 for x in seed_data if x.get("enabled")) == 0

    for env_path in (Path(backend_dir) / ".env.example", Path(backend_dir).parent / ".env.example"):
        txt = env_path.read_text(encoding="utf-8")
        assert "sanchay_admin_secret_key_2026" not in txt
        assert "sanchay_staging_db" in txt
        assert "ALLOWED_CORS_ORIGINS" in txt

    monkeypatch.setenv("ALLOWED_CORS_ORIGINS", "https://staging.sanchay.example,https://app.sanchay.example")
    origins, creds = _resolve_cors_configuration()
    assert origins == ["https://staging.sanchay.example", "https://app.sanchay.example"]
    assert creds is True


# ---------------------------------------------------------------------------
# Phase 2: CLI, Admin Execution API, Stale Run Reconciliation & Monitoring APIs
# ---------------------------------------------------------------------------

def test_cli_execution_api_stale_run_recovery_and_monitoring_endpoints(tmp_path, monkeypatch):
    env = _make_stage2d_env(tmp_path)
    _seed_pending_source(env, source_id="src_disabled_01")
    _patch_app_env(monkeypatch, env)

    admin_key = "strong_stage2d_admin_key_2026"
    monkeypatch.setenv("ADMIN_API_KEY", admin_key)
    snap_dir = tmp_path / "snaps"
    snap_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("SANCHAY_SNAPSHOT_DIR", str(snap_dir))

    # 1. CLI flags validation & dry-run default
    assert intelligence_pipeline._run_cli(["--dry-run", "--execute-live"]) == 2
    assert intelligence_pipeline._run_cli(["--limit", "30"]) == 2
    monkeypatch.setattr(intelligence_pipeline, "run_intelligence_pipeline_batch", lambda limit=5, dry_run=True: {
        "run_id": "run_cli_test",
        "dry_run": dry_run,
        "status": "completed_dry_run" if dry_run else "completed",
        "sources_attempted": 0,
    })
    assert intelligence_pipeline._run_cli(["--limit", "5"]) == 0
    monkeypatch.undo()
    _patch_app_env(monkeypatch, env)
    monkeypatch.setenv("ADMIN_API_KEY", admin_key)
    monkeypatch.setenv("SANCHAY_SNAPSHOT_DIR", str(snap_dir))

    # 2. Stale CollectorRun reconciliation respects active lease and reconciles expired runs atomically
    t0 = datetime.datetime(2026, 12, 11, 15, 0, 0, tzinfo=datetime.timezone.utc)
    env["runs"].insert_one({
        "run_id": "run_abandoned_01",
        "pipeline_mode": "intelligence_pipeline",
        "started_at": "2026-12-11T14:00:00+00:00",
        "status": "running",
    })
    env["locks"].insert_one({
        "lock_id": "stage2b_collector_global",
        "owner_token": "active_worker",
        "acquired_at": "2026-12-11T14:58:00+00:00",
        "expires_at": "2026-12-11T15:05:00+00:00",
        "purpose": "test",
    })
    # While active lock holds at t0 -> skipped cleanly
    res_skip = intelligence_pipeline.reconcile_stale_collector_runs(
        run_col=env["runs"],
        lock_col=env["locks"],
        audit_col=env["aud"],
        now_dt=t0,
    )
    assert res_skip["skipped_active_lock"] is True
    assert env["runs"].find_one({"run_id": "run_abandoned_01"})["status"] == "running"

    # Once expired (t0 + 10m) -> reconciled atomically preserving history + idempotency
    res_rec = intelligence_pipeline.reconcile_stale_collector_runs(
        run_col=env["runs"],
        lock_col=env["locks"],
        audit_col=env["aud"],
        now_dt=t0 + datetime.timedelta(minutes=10),
    )
    assert res_rec["reconciled_count"] == 1
    assert res_rec["reconciled_run_ids"] == ["run_abandoned_01"]
    rec_doc = env["runs"].find_one({"run_id": "run_abandoned_01"})
    assert rec_doc["status"] == "interrupted_stale_lock"
    assert rec_doc["reconciled_at"] is not None
    # Idempotent rerun
    assert intelligence_pipeline.reconcile_stale_collector_runs(
        run_col=env["runs"], lock_col=env["locks"], audit_col=env["aud"], now_dt=t0 + datetime.timedelta(minutes=11)
    )["reconciled_count"] == 0

    # 3. Authenticated Admin APIs (/admin/intelligence/run, /runs, /health, /check-access)
    client = TestClient(app)
    assert client.post("/api/admin/intelligence/run", json={}).status_code == 403
    assert client.get("/api/admin/intelligence/health").status_code == 403
    assert client.get("/api/admin/intelligence/runs").status_code == 403

    hdrs = {"X-Admin-Key": admin_key}
    # Excessive batch size > 25 rejected with 422
    assert client.post("/api/admin/intelligence/run", headers=hdrs, json={"dry_run": True, "limit": 26}).status_code == 422

    # Default dry_run=True run
    run_res = client.post("/api/admin/intelligence/run", headers=hdrs, json={})
    assert run_res.status_code == 200
    assert run_res.json()["run"]["dry_run"] is True
    assert run_res.json()["run"]["status"] == "completed_dry_run"

    # Runs & Health APIs return accurate metrics without secrets
    runs_res = client.get("/api/admin/intelligence/runs?limit=10", headers=hdrs)
    assert runs_res.status_code == 200
    assert runs_res.json()["total"] == 1
    assert runs_res.json()["items"][0]["status"] == "interrupted_stale_lock"

    health_res = client.get("/api/admin/intelligence/health", headers=hdrs)
    assert health_res.status_code == 200
    h = health_res.json()
    assert h["collection"]["enabled_sources_count"] == 0
    assert h["collection"]["disabled_sources_count"] == 1
    assert h["collection"]["interrupted_runs_count"] == 1
    assert h["system_readiness"]["snapshot_storage"]["available"] is True
    assert admin_key not in json.dumps(h)


# ---------------------------------------------------------------------------
# Phase 4 Guard Safety Check (Offline Validation of Staging Auth Gates)
# ---------------------------------------------------------------------------

def test_staging_integration_guards_fail_closed(monkeypatch):
    # Missing authorization flags -> cleanly skips rather than touching any DB
    monkeypatch.delenv("SANCHAY_ENABLE_STAGING_MONGO_TESTS", raising=False)
    monkeypatch.delenv("SANCHAY_STAGING_AUTHORIZED", raising=False)
    with pytest.raises(pytest.skip.Exception):
        staging_mod._validate_staging_environment()

    # Enabled without explicit STAGING_MONGODB_URI -> fails closed (never falls back to MONGODB_URI)
    monkeypatch.setenv("SANCHAY_ENABLE_STAGING_MONGO_TESTS", "true")
    monkeypatch.setenv("SANCHAY_STAGING_AUTHORIZED", "true")
    monkeypatch.setenv("MONGODB_URI", "mongodb://prod-secret:pass@prod.example.com/sanchay_db")
    monkeypatch.delenv("STAGING_MONGODB_URI", raising=False)
    with pytest.raises(RuntimeError, match="refusing to fall back"):
        staging_mod._validate_staging_environment()

    # Production DB name rejected even with STAGING_MONGODB_URI set
    monkeypatch.setenv("STAGING_MONGODB_URI", "mongodb+srv://user:topsecret_pw@staging.example.net")
    monkeypatch.setenv("STAGING_DATABASE_NAME", "sanchay_db")
    with pytest.raises(RuntimeError, match="sanchay_staging_db"):
        staging_mod._validate_staging_environment()

    # Production host match rejected without exposing credentials
    monkeypatch.setenv("STAGING_DATABASE_NAME", "sanchay_staging_db")
    monkeypatch.setenv("PRODUCTION_MONGODB_URI", "mongodb+srv://produser:othersecret@staging.example.net")
    with pytest.raises(RuntimeError) as host_exc:
        staging_mod._validate_staging_environment()
    assert "topsecret_pw" not in str(host_exc.value)
    assert "othersecret" not in str(host_exc.value)


def test_stage2d_review_fixes_redirect_expiry_mismatch_and_audit_rollback(tmp_path):
    env = _make_stage2d_env(tmp_path)

    # 1. Redirect to untrusted domain sets official_domain_valid=False & technical_accessible=False
    src_redir = _seed_pending_source(
        env,
        source_id="src_redir",
        url="https://redirect.gov.in/scheme",
        domain="redirect.gov.in",
    )

    def _redir_handler(req: httpx.Request):
        if req.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nAllow: /\n")
        return httpx.Response(302, headers={"Location": "https://evil.com/phish"})

    res_redir = source_access_check.run_source_access_preflight(
        src_redir["source_id"],
        transport=httpx.MockTransport(_redir_handler),
        registry_col=env["reg"],
        audit_col=env["aud"],
        sleep_fn=lambda _s: None,
    )
    assert res_redir["official_domain_valid"] is False
    assert res_redir["technical_accessible"] is False
    assert res_redir["recommended_collection_method"] == "manual_only"

    # 2. Stale pre-flight (>7 days old) and URL-mismatch 2-step bypass rejected
    stale_time = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=10)).isoformat()
    src_stale = _seed_pending_source(env, source_id="src_stale", url="https://example.gov.in/a")
    env["reg"].update_one(
        {"source_id": src_stale["source_id"]},
        {
            "$set": {
                "last_access_check": {
                    "checked_at": stale_time,
                    "checked_url": "https://example.gov.in/a",
                    "technical_accessible": True,
                    "official_domain_valid": True,
                    "robots_allowed": True,
                    "content_type_supported": True,
                    "recommended_collection_method": "http_html",
                    "crawl_delay_seconds": 5.0,
                }
            }
        },
    )
    with pytest.raises(ValueError, match="expired"):
        source_registry.update_source_access_policy(
            src_stale["source_id"],
            SourceAccessPolicyUpdateRequest(
                verification_state="approved_for_collection",
                collection_method="http_html",
                crawl_allowed=True,
                min_delay_seconds=5,
                enabled=False,
            ),
            col=env["reg"],
            audit_col=env["aud"],
            reviewer_id="admin-reviewer-99",
        )

    fresh_time = datetime.datetime.now(datetime.timezone.utc).isoformat()
    env["reg"].update_one(
        {"source_id": src_stale["source_id"]},
        {"$set": {"last_access_check.checked_at": fresh_time}},
    )
    with pytest.raises(ValueError, match="does not match"):
        source_registry.update_source_access_policy(
            src_stale["source_id"],
            SourceAccessPolicyUpdateRequest(
                verification_state="approved_for_collection",
                collection_method="http_html",
                crawl_allowed=True,
                min_delay_seconds=5,
                source_url="https://example.gov.in/b",
                enabled=False,
            ),
            col=env["reg"],
            audit_col=env["aud"],
            reviewer_id="admin-reviewer-99",
        )

    # Fresh matching check succeeds and records reviewer_id cleanly in audit log
    updated = source_registry.update_source_access_policy(
        src_stale["source_id"],
        SourceAccessPolicyUpdateRequest(
            verification_state="approved_for_collection",
            collection_method="http_html",
            crawl_allowed=True,
            min_delay_seconds=5,
            enabled=False,
        ),
        col=env["reg"],
        audit_col=env["aud"],
        reviewer_id="admin-reviewer-99",
    )
    assert updated["access_policy"]["verification_state"] == "approved_for_collection"
    audit_recs = list(env["aud"].find({"target_id": src_stale["source_id"]}))
    assert any(a.get("change_summary", {}).get("reviewed_by") == "admin-reviewer-99" for a in audit_recs)

    # 3. Audit failure during reconcile_stale_collector_runs rolls run state back cleanly
    t0 = datetime.datetime(2026, 12, 11, 12, 0, 0, tzinfo=datetime.timezone.utc)
    env["runs"].insert_one(
        {
            "run_id": "run_rollback_01",
            "status": "running",
            "started_at": (t0 - datetime.timedelta(minutes=5)).isoformat(),
            "finished_at": None,
            "lock_id": "missing_lock_01",
            "reconciled_at": None,
            "reconcile_reason": None,
        }
    )

    class _FailingAuditCol:
        def insert_one(self, _doc):
            raise RuntimeError("audit storage unavailable")

    with pytest.raises(intelligence_pipeline.IntelligencePipelineError, match="audit"):
        intelligence_pipeline.reconcile_stale_collector_runs(
            run_col=env["runs"],
            lock_col=env["locks"],
            audit_col=_FailingAuditCol(),
            now_dt=t0,
        )
    rolled_back = env["runs"].find_one({"run_id": "run_rollback_01"})
    assert rolled_back["status"] == "running"
    assert rolled_back["finished_at"] is None
    assert rolled_back["reconciled_at"] is None
    assert rolled_back["reconcile_reason"] is None
