"""Focused Stage 2F tests for Staging Security Hardening, Gitignore Safety,
and Admin UI Source-Access & Stale-Run Recovery Contracts.
"""

import json
import os
import secrets
import subprocess
import sys
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

backend_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
repo_root = os.path.abspath(os.path.join(backend_dir, ".."))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

import app.database as db_mod
from app.database import DATA_DIR, InMemoryMongoCollection
from app.main import app
from app.routers import sources as sources_router


PPF_SOURCE_ID = "src_in_www_nsiindia_gov_in_3bfea87eb5"
SSY_SOURCE_ID = "src_in_www_nsiindia_gov_in_5ac9937645"


def _make_stage2f_env(tmp_path: Path):
    return {
        "reg": InMemoryMongoCollection(tmp_path / "registry.json", primary_key="source_id"),
        "snap": InMemoryMongoCollection(tmp_path / "snapshots.json", primary_key="snapshot_id"),
        "ext": InMemoryMongoCollection(tmp_path / "extracted.json", primary_key="extraction_id"),
        "cand": InMemoryMongoCollection(tmp_path / "candidates.json", primary_key="candidate_id"),
        "ver": InMemoryMongoCollection(tmp_path / "versions.json", primary_key="version_id"),
        "runs": InMemoryMongoCollection(tmp_path / "runs.json", primary_key="run_id"),
        "locks": InMemoryMongoCollection(tmp_path / "locks.json", primary_key="lock_id", enforce_unique_key=True),
        "aud": InMemoryMongoCollection(tmp_path / "audit.json", primary_key="audit_id"),
        "sch": InMemoryMongoCollection(tmp_path / "schemes.json", primary_key="scheme_id"),
        "fb": InMemoryMongoCollection(tmp_path / "free_benefits.json", primary_key="benefit_id"),
    }


def _patch_env(monkeypatch, env):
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


def test_gitignore_protects_staging_env_and_snapshot_directories():
    ignored_candidates = [
        ".env",
        ".env.staging",
        "backend/.env",
        "backend/.env.staging",
        "backend/data/staging_snapshots/sample.html",
        "backend/data/snapshots/sample.html",
    ]
    for rel in ignored_candidates:
        proc = subprocess.run(
            ["git", "check-ignore", "-q", rel],
            cwd=repo_root,
            check=False,
        )
        assert proc.returncode == 0, f"Expected '{rel}' to be excluded by .gitignore"

    for tracked_template in (".env.example", "backend/.env.example"):
        proc = subprocess.run(
            ["git", "check-ignore", "-q", tracked_template],
            cwd=repo_root,
            check=False,
        )
        assert proc.returncode != 0, f"Template '{tracked_template}' must remain unignored"


def test_staging_crypto_admin_key_strict_enforcement_and_no_secret_leak(tmp_path, monkeypatch):
    env = _make_stage2f_env(tmp_path)
    snap_dir = tmp_path / "snap"
    snap_dir.mkdir(parents=True, exist_ok=True)
    _patch_env(monkeypatch, env)
    monkeypatch.setenv("SANCHAY_SNAPSHOT_DIR", str(snap_dir))
    monkeypatch.setenv("ALLOW_DEV_ADMIN_KEY", "false")
    monkeypatch.setenv("ENVIRONMENT", "staging")

    client = TestClient(app)

    # Weak/placeholder keys fail closed in staging
    for bad_key in ("short", "sanchay_dev_admin_key", "changeme-please-replace-with-strong-key"):
        monkeypatch.setenv("ADMIN_API_KEY", bad_key)
        assert client.get("/api/admin/sources", headers={"X-Admin-Key": bad_key}).status_code == 403

    # Cryptographically random >= 32-char staging key succeeds and never leaks
    strong_key = secrets.token_urlsafe(36)
    assert len(strong_key) >= 32
    monkeypatch.setenv("ADMIN_API_KEY", strong_key)
    monkeypatch.setenv("SANCHAY_ADMIN_REVIEWER_ID", "stage2f-staging-verifier")

    health_res = client.get("/api/admin/intelligence/health", headers={"X-Admin-Key": strong_key})
    assert health_res.status_code == 200
    assert strong_key not in json.dumps(health_res.json())


def test_admin_ui_pilot_source_access_and_reconcile_contracts(tmp_path, monkeypatch):
    env = _make_stage2f_env(tmp_path)
    snap_dir = tmp_path / "snap_ui"
    snap_dir.mkdir(parents=True, exist_ok=True)
    _patch_env(monkeypatch, env)

    admin_key = secrets.token_urlsafe(36)
    monkeypatch.setenv("ADMIN_API_KEY", admin_key)
    monkeypatch.setenv("ALLOW_DEV_ADMIN_KEY", "false")
    monkeypatch.setenv("SANCHAY_ADMIN_REVIEWER_ID", "stage2f-ui-reviewer")
    monkeypatch.setenv("SANCHAY_SNAPSHOT_DIR", str(snap_dir))

    # Load all 169 real seed entries in disabled state
    seed_payload = json.loads((DATA_DIR / "source_registry_seed.json").read_text(encoding="utf-8"))
    seed_records = seed_payload["sources"] if isinstance(seed_payload, dict) else seed_payload
    for rec in seed_records:
        env["reg"].insert_one(dict(rec))

    # Patch run_source_access_preflight transport ONLY for offline API contract verification
    orig_preflight = sources_router.run_source_access_preflight

    def _mock_preflight(source_id, **kwargs):
        kwargs["transport"] = httpx.MockTransport(
            lambda req: httpx.Response(200, text="User-agent: *\nAllow: /\nCrawl-delay: 5\n")
            if req.url.path == "/robots.txt"
            else httpx.Response(
                200,
                headers={"Content-Type": "text/html; charset=utf-8"},
                text="<html><body><main><h1>Official NSI Scheme</h1><p>PPF rules verified server HTML.</p></main></body></html>",
            )
        )
        kwargs["sleep_fn"] = lambda _s: None
        return orig_preflight(source_id, **kwargs)

    monkeypatch.setattr(sources_router, "run_source_access_preflight", _mock_preflight)

    client = TestClient(app)
    hdrs = {"X-Admin-Key": admin_key, "X-Admin-Operator": "pilot-admin"}

    # 1. GET /api/admin/sources?level=central returns PPF and SSY initially disabled
    list_res = client.get("/api/admin/sources?level=central", headers=hdrs)
    assert list_res.status_code == 200
    pilot_map = {s["source_id"]: s for s in list_res.json() if s["source_id"] in (PPF_SOURCE_ID, SSY_SOURCE_ID)}
    assert set(pilot_map.keys()) == {PPF_SOURCE_ID, SSY_SOURCE_ID}
    assert pilot_map[PPF_SOURCE_ID]["enabled"] is False
    assert pilot_map[SSY_SOURCE_ID]["enabled"] is False

    # 2. POST /api/admin/sources/{id}/check-access runs read-only check without enabling source
    chk_res = client.post(f"/api/admin/sources/{PPF_SOURCE_ID}/check-access", headers=hdrs, json={})
    assert chk_res.status_code == 200
    pf = chk_res.json()["preflight"]
    assert pf["technical_accessible"] is True
    assert pf["recommended_collection_method"] == "http_html"
    assert env["reg"].find_one({"source_id": PPF_SOURCE_ID})["enabled"] is False

    # 3. PATCH /api/admin/sources/{id}/access-policy approves ONLY PPF, leaving 168 sources disabled
    pol_res = client.patch(
        f"/api/admin/sources/{PPF_SOURCE_ID}/access-policy",
        headers=hdrs,
        json={
            "verification_state": "approved_for_collection",
            "collection_method": "http_html",
            "crawl_allowed": True,
            "min_delay_seconds": 5,
            "requires_agreement": False,
            "terms_reviewed": True,
            "enabled": True,
            "notes": "Verified domain, robots.txt, HTML, and mapping for PPF only.",
        },
    )
    assert pol_res.status_code == 200
    assert pol_res.json()["source"]["enabled"] is True
    assert env["reg"].count_documents({"enabled": True}) == 1
    assert env["reg"].count_documents({"enabled": False}) == 168

    # 4. POST /api/admin/intelligence/reconcile-stale-runs matches frontend adminApi contract
    rec_res = client.post("/api/admin/intelligence/reconcile-stale-runs", headers=hdrs)
    assert rec_res.status_code == 200
    assert rec_res.json()["success"] is True
    assert rec_res.json()["reconciled_count"] == 0
