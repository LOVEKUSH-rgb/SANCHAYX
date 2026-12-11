"""Focused Stage 2E offline tests for Pilot Safeguards, Real Snapshot Storage,
Failure/Recovery Scenarios (Phase H), and India-Wide Governance Invariants (Phase I).

No external network calls or production database access are performed here; all HTTP
responses are served via in-process httpx.MockTransport fixtures and real disk storage
runs inside pytest's isolated tmp_path.
"""

import datetime
import hashlib
import json
import os
import sys
import time
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

backend_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

import app.database as db_mod
from app.database import DATA_DIR, InMemoryMongoCollection
from app.main import app
from app.schemas_intelligence import CandidateApproveRequest, CandidateRejectRequest, ReviewerContext
from app.services import (
    candidate_generator,
    candidate_review,
    document_extractor,
    evidence_validator,
    intelligence_pipeline,
    snapshot_store,
    source_access_check,
    source_collector,
    source_registry,
)
from app.services.collector_locks import acquire_collector_lock

PPF_SOURCE_ID = "src_in_www_nsiindia_gov_in_3bfea87eb5"
SSY_SOURCE_ID = "src_in_www_nsiindia_gov_in_5ac9937645"


def _build_env(tmp_path: Path):
    return {
        "reg": InMemoryMongoCollection(tmp_path / "source_registry.json", primary_key="source_id"),
        "snap": InMemoryMongoCollection(
            tmp_path / "source_snapshots.json",
            primary_key="snapshot_id",
            enforce_unique_key=True,
            unique_compound_indexes=[("source_id", "sha256_hash")],
        ),
        "ext": InMemoryMongoCollection(
            tmp_path / "extracted_documents.json",
            primary_key="extraction_id",
            enforce_unique_key=True,
            unique_compound_indexes=[("snapshot_id",)],
        ),
        "cand": InMemoryMongoCollection(
            tmp_path / "candidate_updates.json",
            primary_key="candidate_id",
            enforce_unique_key=True,
            unique_compound_indexes=[("candidate_key",)],
            partial_unique_indexes=[(("equivalence_key",), {"approval_status": "pending_review"})],
        ),
        "ver": InMemoryMongoCollection(
            tmp_path / "scheme_versions.json",
            primary_key="version_id",
            enforce_unique_key=True,
            unique_compound_indexes=[("candidate_id",)],
        ),
        "runs": InMemoryMongoCollection(tmp_path / "collector_runs.json", primary_key="run_id"),
        "locks": InMemoryMongoCollection(tmp_path / "collector_locks.json", primary_key="lock_id", enforce_unique_key=True),
        "aud": InMemoryMongoCollection(tmp_path / "audit_logs.json", primary_key="audit_id"),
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


# ---------------------------------------------------------------------------
# Phase C — Real Disk Snapshot Storage Verification
# ---------------------------------------------------------------------------

def test_phase_c_real_snapshot_disk_persistence_restart_and_binary_isolation(tmp_path):
    env = _build_env(tmp_path)
    snap_dir = tmp_path / "staging_snapshots"
    snap_dir.mkdir(parents=True, exist_ok=True)

    html_bytes = b"<html><body><main><h1>PPF Notification</h1><p>Interest Rate 7.1% p.a.</p></main></body></html>"
    expected_html_sha = hashlib.sha256(html_bytes).hexdigest()
    pdf_bytes = b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\n%%EOF\n"
    expected_pdf_sha = hashlib.sha256(pdf_bytes).hexdigest()

    # 1. Store HTML + PDF snapshots atomically on real disk and verify SHA-256
    r_html = snapshot_store.save_snapshot(
        source_id=PPF_SOURCE_ID,
        source_url="https://www.nsiindia.gov.in/InternalPage.aspx?Id_Pk=39",
        final_url="https://www.nsiindia.gov.in/InternalPage.aspx?Id_Pk=39",
        http_status=200,
        content_type="text/html; charset=utf-8",
        content_bytes=html_bytes,
        collection_method="http_html",
        snapshot_col=env["snap"],
        snapshot_dir=snap_dir,
    )
    assert r_html["created"] is True
    html_ref = r_html["snapshot"]["storage_reference"]
    html_path = snap_dir / html_ref
    assert html_path.is_file()
    assert hashlib.sha256(html_path.read_bytes()).hexdigest() == expected_html_sha

    r_pdf = snapshot_store.save_snapshot(
        source_id=SSY_SOURCE_ID,
        source_url="https://www.nsiindia.gov.in/InternalPage.aspx?Id_Pk=89",
        final_url="https://www.nsiindia.gov.in/InternalPage.aspx?Id_Pk=89",
        http_status=200,
        content_type="application/pdf",
        content_bytes=pdf_bytes,
        collection_method="http_pdf",
        snapshot_col=env["snap"],
        snapshot_dir=snap_dir,
    )
    assert r_pdf["created"] is True
    assert r_pdf["snapshot"]["content_excerpt"] is None
    pdf_ref = r_pdf["snapshot"]["storage_reference"]
    pdf_path = snap_dir / pdf_ref
    assert hashlib.sha256(pdf_path.read_bytes()).hexdigest() == expected_pdf_sha

    # Ensure raw PDF bytes were never embedded into the JSON store
    raw_store_text = (tmp_path / "source_snapshots.json").read_text(encoding="utf-8")
    assert "%PDF-1.4" not in raw_store_text

    # 2. Duplicate snapshot returns deduplicated=True without overwriting disk file
    orig_inode = os.stat(html_path).st_ino
    r_dup = snapshot_store.save_snapshot(
        source_id=PPF_SOURCE_ID,
        source_url="https://www.nsiindia.gov.in/InternalPage.aspx?Id_Pk=39",
        final_url="https://www.nsiindia.gov.in/InternalPage.aspx?Id_Pk=39",
        http_status=200,
        content_type="text/html",
        content_bytes=html_bytes,
        collection_method="http_html",
        snapshot_col=env["snap"],
        snapshot_dir=snap_dir,
    )
    assert r_dup["created"] is False and r_dup["deduplicated"] is True
    assert os.stat(html_path).st_ino == orig_inode

    # 3. DB insertion failure preserves already-promoted artifact on disk
    other_bytes = b"<html><body><main>Other artifact</main></body></html>"
    other_sha = hashlib.sha256(other_bytes).hexdigest()

    class _FailingSnapCol:
        def find_one(self, _q):
            return None

        def insert_one(self, _doc):
            raise RuntimeError("disk metadata insert failed")

    with pytest.raises(snapshot_store.SnapshotStorageError):
        snapshot_store.save_snapshot(
            source_id=PPF_SOURCE_ID,
            source_url="https://www.nsiindia.gov.in/InternalPage.aspx?Id_Pk=39",
            final_url="https://www.nsiindia.gov.in/InternalPage.aspx?Id_Pk=39",
            http_status=200,
            content_type="text/html",
            content_bytes=other_bytes,
            collection_method="http_html",
            snapshot_col=_FailingSnapCol(),
            snapshot_dir=snap_dir,
        )
    preserved = snap_dir / PPF_SOURCE_ID / f"{other_sha}.html"
    assert preserved.is_file()
    assert hashlib.sha256(preserved.read_bytes()).hexdigest() == other_sha

    # 4. Simulated process restart: fresh reader collection loads metadata and verifies disk integrity
    restarted_snap_col = InMemoryMongoCollection(
        tmp_path / "source_snapshots.json",
        primary_key="snapshot_id",
        enforce_unique_key=True,
        unique_compound_indexes=[("source_id", "sha256_hash")],
    )
    reloaded = restarted_snap_col.find_one({"snapshot_id": r_html["snapshot"]["snapshot_id"]})
    assert reloaded is not None
    reloaded_path = snap_dir / reloaded["storage_reference"]
    assert hashlib.sha256(reloaded_path.read_bytes()).hexdigest() == expected_html_sha

    # 5. Missing artifact on disk is detected cleanly by extractor & health telemetry
    pdf_path.unlink()
    ext_res = document_extractor.extract_snapshot_document(
        restarted_snap_col.find_one({"snapshot_id": r_pdf["snapshot"]["snapshot_id"]}),
        snapshot_dir=snap_dir,
        extraction_col=env["ext"],
        audit_col=env["aud"],
    )
    ext_doc = ext_res["extraction"]
    assert ext_doc["extraction_status"] == "extraction_failed"
    assert "missing" in (ext_doc.get("error_message") or "").lower()

    health = intelligence_pipeline.build_intelligence_health(
        registry_col=env["reg"],
        snapshot_col=restarted_snap_col,
        extraction_col=env["ext"],
        candidate_col=env["cand"],
        version_col=env["ver"],
        run_col=env["runs"],
        lock_col=env["locks"],
        snapshot_dir=snap_dir,
    )
    assert health["documents"]["missing_artifact_warnings"] >= 1


# ---------------------------------------------------------------------------
# Phase D, E, F, G, I — Offline PPF & SSY Pilot E2E + India-Wide Governance
# ---------------------------------------------------------------------------

def test_phase_d_e_f_g_i_offline_ppf_ssy_pilot_and_seed_invariants(tmp_path, monkeypatch):
    env = _build_env(tmp_path)
    snap_dir = tmp_path / "pilot_snapshots"
    snap_dir.mkdir(parents=True, exist_ok=True)
    _patch_env(monkeypatch, env)

    admin_key = "SanchayStage2EPilotKey_Minimum32Chars_9988"
    monkeypatch.setenv("ADMIN_API_KEY", admin_key)
    monkeypatch.setenv("ALLOW_DEV_ADMIN_KEY", "false")
    monkeypatch.setenv("SANCHAY_ADMIN_REVIEWER_ID", "stage2e-admin-reviewer")
    monkeypatch.setenv("SANCHAY_SNAPSHOT_DIR", str(snap_dir))

    # 1. Load real seed registry & master schemes (verify all 169 sources start disabled)
    seed_payload = json.loads((DATA_DIR / "source_registry_seed.json").read_text(encoding="utf-8"))
    seed_records = seed_payload["sources"] if isinstance(seed_payload, dict) else seed_payload
    assert len(seed_records) == 169
    assert all(r.get("enabled") is False for r in seed_records)
    assert all((r.get("access_policy") or {}).get("crawl_allowed") is False for r in seed_records)
    for rec in seed_records:
        env["reg"].insert_one(dict(rec))

    schemes_payload = json.loads((DATA_DIR / "master_schemes.json").read_text(encoding="utf-8"))
    scheme_records = schemes_payload.get("schemes", schemes_payload) if isinstance(schemes_payload, dict) else schemes_payload
    for sch_rec in scheme_records:
        if sch_rec.get("scheme_id") in ("ppf_001", "ssy_001"):
            env["sch"].insert_one(dict(sch_rec))

    # Confirm Central/All-India coverage and strict scheme mapping non-mixing
    ppf_src = env["reg"].find_one({"source_id": PPF_SOURCE_ID})
    ssy_src = env["reg"].find_one({"source_id": SSY_SOURCE_ID})
    assert ppf_src["associated_scheme_ids"] == ["ppf_001"]
    assert ssy_src["associated_scheme_ids"] == ["ssy_001"]
    assert ppf_src["jurisdiction"]["code"] == "IN" and ssy_src["jurisdiction"]["code"] == "IN"
    assert env["reg"].count_documents({"jurisdiction.level": "state"}) > 0
    assert env["reg"].count_documents({"jurisdiction.level": "ut"}) > 0

    # Mock NSI HTTP responses in-memory ONLY (zero real traffic to nsiindia.gov.in)
    phase = {"step": 1}
    requested_urls = []
    sleep_durations = []

    def _nsi_handler(req: httpx.Request):
        requested_urls.append(str(req.url))
        if req.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nAllow: /\nCrawl-delay: 5\n")
        if "Id_Pk=39" in str(req.url):
            if phase["step"] == 1:
                html = (
                    "<html><body><main><h1>Public Provident Fund (PPF)</h1>"
                    "<p>Minimum age: 18 years. Annual deposit limit up to Rs. 1,50,000. "
                    "Verified benefit summary: Long-term sovereign tax-free savings.</p>"
                    "</main></body></html>"
                )
            else:
                html = (
                    "<html><body><main><h1>Public Provident Fund (PPF)</h1>"
                    "<p>Minimum age: 18 years. Annual deposit up to Rs. 2,00,000 and "
                    "Benefit amount Rs. 7,500 per year bonus assistance updated by NSI.</p>"
                    "</main></body></html>"
                )
            return httpx.Response(
                200,
                headers={"Content-Type": "text/html; charset=utf-8", "ETag": f'"ppf-v{phase["step"]}"'},
                text=html,
            )
        if "Id_Pk=89" in str(req.url):
            html = (
                "<html><body><main><h1>Sukanya Samriddhi Yojana (SSY)</h1>"
                "<p>Girl child savings account opened before age 10 years. "
                "Annual deposit limit up to Rs. 1,50,000 under EEE tax status.</p>"
                "</main></body></html>"
            )
            return httpx.Response(
                200,
                headers={"Content-Type": "text/html; charset=utf-8", "ETag": '"ssy-v1"'},
                text=html,
            )
        return httpx.Response(404, text="Not found")

    mock_transport = httpx.MockTransport(_nsi_handler)

    # 2. Authorized Read-Only Pre-Flight for ONLY PPF and SSY (same-domain rate limiter >= 5s)
    res_ppf_check = source_access_check.run_source_access_preflight(
        PPF_SOURCE_ID,
        transport=mock_transport,
        registry_col=env["reg"],
        audit_col=env["aud"],
        sleep_fn=lambda s: sleep_durations.append(s),
    )
    res_ssy_check = source_access_check.run_source_access_preflight(
        SSY_SOURCE_ID,
        transport=mock_transport,
        registry_col=env["reg"],
        audit_col=env["aud"],
        sleep_fn=lambda s: sleep_durations.append(s),
    )
    assert res_ppf_check["technical_accessible"] is True
    assert res_ppf_check["recommended_collection_method"] == "http_html"
    assert res_ssy_check["technical_accessible"] is True
    assert res_ssy_check["recommended_collection_method"] == "http_html"
    assert env["reg"].find_one({"source_id": PPF_SOURCE_ID})["enabled"] is False
    assert env["reg"].find_one({"source_id": SSY_SOURCE_ID})["enabled"] is False

    # 3. Human Administrator Policy Approval via Authenticated Admin API
    client = TestClient(app)
    orig_ppf_public = client.get("/api/schemes/ppf_001").json()["benefits"]["amount"]
    orig_ssy_public = client.get("/api/schemes/ssy_001").json()["benefits"]["amount"]
    hdrs = {"X-Admin-Key": admin_key, "X-Admin-Operator": "pilot-lead"}
    for sid in (PPF_SOURCE_ID, SSY_SOURCE_ID):
        pol_res = client.patch(
            f"/api/admin/sources/{sid}/access-policy",
            headers=hdrs,
            json={
                "verification_state": "approved_for_collection",
                "collection_method": "http_html",
                "crawl_allowed": True,
                "min_delay_seconds": 5,
                "requires_agreement": False,
                "terms_reviewed": True,
                "enabled": True,
                "notes": "Stage 2E controlled pilot approval.",
            },
        )
        assert pol_res.status_code == 200
        assert pol_res.json()["source"]["enabled"] is True

    # Confirm remaining 167 seed sources remain disabled!
    assert env["reg"].count_documents({"enabled": True}) == 2
    assert env["reg"].count_documents({"enabled": False}) == 167

    # 4. Run Baseline Collection Batch (#1) -> establishes baseline snapshots, 0 false candidates
    requested_urls.clear()
    baseline_run = intelligence_pipeline.run_intelligence_pipeline_batch(
        limit=5,
        dry_run=False,
        transport=mock_transport,
        registry_col=env["reg"],
        snapshot_col=env["snap"],
        extraction_col=env["ext"],
        candidate_col=env["cand"],
        schemes_col=env["sch"],
        free_benefits_col=env["fb"],
        run_col=env["runs"],
        lock_col=env["locks"],
        audit_col=env["aud"],
        snapshot_dir=snap_dir,
        sleep_fn=lambda s: sleep_durations.append(s),
    )
    assert baseline_run["sources_collected"] == 2
    assert baseline_run["candidates_created"] == 0
    assert all("nsiindia.gov.in" in u for u in requested_urls)

    # 5. Run Delta Collection Batch (#2) -> PPF updates benefit figure, SSY unchanged
    phase["step"] = 2
    # Make both sources immediately due again for the simulated follow-up poll
    past_due = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(minutes=5)).isoformat()
    for sid in (PPF_SOURCE_ID, SSY_SOURCE_ID):
        env["reg"].update_one({"source_id": sid}, {"$set": {"next_check_at": past_due}})

    delta_run = intelligence_pipeline.run_intelligence_pipeline_batch(
        limit=5,
        dry_run=False,
        transport=mock_transport,
        registry_col=env["reg"],
        snapshot_col=env["snap"],
        extraction_col=env["ext"],
        candidate_col=env["cand"],
        schemes_col=env["sch"],
        free_benefits_col=env["fb"],
        run_col=env["runs"],
        lock_col=env["locks"],
        audit_col=env["aud"],
        snapshot_dir=snap_dir,
        sleep_fn=lambda s: sleep_durations.append(s),
    )
    assert delta_run["sources_collected"] == 2
    assert delta_run["candidates_created"] >= 1

    # Verify candidates exist ONLY for PPF (not SSY or any unrelated scheme)
    pending_cands = list(env["cand"].find({"approval_status": "pending_review"}))
    assert pending_cands
    assert all(c.get("scheme_id") == "ppf_001" for c in pending_cands)

    # Verify Public API still serves original PPF data while candidates remain pending
    pub_before = client.get("/api/schemes/ppf_001")
    assert pub_before.status_code == 200
    assert pub_before.json()["benefits"]["amount"] == orig_ppf_public

    # 6. Human Review & Controlled Approval vs Rejection via Stage 2C Admin API
    amount_cand = next(
        (c for c in pending_cands if c.get("field_path") == "benefits.amount"),
        pending_cands[0],
    )
    other_cands = [c for c in pending_cands if c["candidate_id"] != amount_cand["candidate_id"]]

    # Validate evidence first
    val_res = client.post(
        f"/api/admin/candidates/{amount_cand['candidate_id']}/validate-evidence",
        headers=hdrs,
    )
    assert val_res.status_code == 200
    assert val_res.json()["validation"]["technical_provenance_valid"] is True

    # Approve via API with substantive confirmation
    app_res = client.post(
        f"/api/admin/candidates/{amount_cand['candidate_id']}/approve",
        headers=hdrs,
        json={
            "substantive_review_confirmed": True,
            "review_notes": "Verified NSI PPF notification text matches official portal.",
        },
    )
    assert app_res.status_code == 200
    app_body = app_res.json()
    assert app_body["candidate"]["approval_status"] == "approved"
    assert app_body["candidate"]["reviewed_by"] == "stage2e-admin-reviewer"
    assert env["ver"].count_documents({"candidate_id": amount_cand["candidate_id"]}) == 1

    # Reject any remaining candidate and confirm SSY stays completely unchanged
    if other_cands:
        rej_res = client.post(
            f"/api/admin/candidates/{other_cands[0]['candidate_id']}/reject",
            headers=hdrs,
            json={"review_notes": "Not ready in pilot scope."},
        )
        assert rej_res.status_code == 200
        assert rej_res.json()["candidate"]["approval_status"] == "rejected"

    pub_after = client.get("/api/schemes/ppf_001")
    assert pub_after.status_code == 200
    expected_applied = amount_cand["current_document_value"]
    assert pub_after.json()["benefits"]["amount"] == expected_applied
    pub_ssy = client.get("/api/schemes/ssy_001")
    assert pub_ssy.status_code == 200
    assert pub_ssy.json()["benefits"]["amount"] == orig_ssy_public

    # 7. Admin Operations Summary reflects real staging telemetry without secrets
    health_res = client.get("/api/admin/intelligence/health", headers=hdrs)
    assert health_res.status_code == 200
    h = health_res.json()
    assert h["collection"]["enabled_sources_count"] == 2
    assert h["collection"]["disabled_sources_count"] == 167
    assert h["documents"]["snapshots_total"] >= 3
    assert h["candidate_workflow"]["versions_total"] == 1
    assert admin_key not in json.dumps(h)

    runs_res = client.get("/api/admin/intelligence/runs?limit=10", headers=hdrs)
    assert runs_res.status_code == 200
    assert runs_res.json()["total"] == 2


# ---------------------------------------------------------------------------
# Phase H — All Controlled Failure & Recovery Scenarios
# ---------------------------------------------------------------------------

def test_phase_h_all_controlled_failure_and_recovery_scenarios(tmp_path, monkeypatch):
    env = _build_env(tmp_path)
    snap_dir = tmp_path / "fail_snapshots"
    snap_dir.mkdir(parents=True, exist_ok=True)
    _patch_env(monkeypatch, env)

    def _make_approved_source(sid: str, url: str, domain: str = "example.gov.in"):
        doc = {
            "source_id": sid,
            "source_name": f"Test {sid}",
            "jurisdiction": {"level": "central", "code": "IN", "name": "All India"},
            "official_domain": domain,
            "source_url": url,
            "source_type": "scheme_page",
            "collection_method": "http_html",
            "associated_scheme_ids": ["ppf_001"],
            "checking_frequency_hours": 168,
            "access_policy": {
                "verification_state": "approved_for_collection",
                "robots_checked_at": "2026-12-11T00:00:00+00:00",
                "crawl_allowed": True,
                "min_delay_seconds": 5,
                "requires_agreement": False,
            },
            "source_status": "active",
            "reliability_level": "primary_ministry",
            "enabled": True,
        }
        env["reg"].insert_one(doc)
        return doc

    # 1. HTTP 403 -> downgraded manual_only, stops immediately
    s_403 = _make_approved_source("s_403", "https://example.gov.in/403")
    calls_403 = {"n": 0}

    def _h403(req: httpx.Request):
        if req.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nAllow: /\n")
        calls_403["n"] += 1
        return httpx.Response(403, text="Forbidden")

    r403 = source_collector.collect_approved_source(
        s_403,
        transport=httpx.MockTransport(_h403),
        registry_col=env["reg"],
        snapshot_col=env["snap"],
        audit_col=env["aud"],
        snapshot_dir=snap_dir,
        sleep_fn=lambda _s: None,
    )
    assert r403["status"] == "blocked_forbidden"
    assert calls_403["n"] == 1
    assert env["reg"].find_one({"source_id": "s_403"})["collection_method"] == "manual_only"

    # 2. HTTP 429 + Retry-After -> backoff set, stops without retry loop
    s_429 = _make_approved_source("s_429", "https://example.gov.in/429")
    r429 = source_collector.collect_approved_source(
        s_429,
        transport=httpx.MockTransport(
            lambda req: httpx.Response(200, text="User-agent: *\nAllow: /\n")
            if req.url.path == "/robots.txt"
            else httpx.Response(429, headers={"Retry-After": "120"}, text="Too Many")
        ),
        registry_col=env["reg"],
        snapshot_col=env["snap"],
        audit_col=env["aud"],
        snapshot_dir=snap_dir,
        sleep_fn=lambda _s: None,
    )
    assert r429["status"] == "rate_limited"
    assert r429["retry_after_seconds"] == 120
    stored_429 = env["reg"].find_one({"source_id": "s_429"})
    assert stored_429["last_http_status"] == 429
    assert stored_429["backoff_until"] is not None

    # 3. Redirect to blocked/untrusted destination
    s_redir = _make_approved_source("s_redir", "https://example.gov.in/redir")
    r_redir = source_access_check.run_source_access_preflight(
        "s_redir",
        transport=httpx.MockTransport(
            lambda req: httpx.Response(200, text="User-agent: *\nAllow: /\n")
            if req.url.path == "/robots.txt"
            else httpx.Response(302, headers={"Location": "http://127.0.0.1/admin"})
        ),
        registry_col=env["reg"],
        audit_col=env["aud"],
        sleep_fn=lambda _s: None,
    )
    assert r_redir["official_domain_valid"] is False and r_redir["technical_accessible"] is False

    # 4. Unsupported Content-Type -> rejected without corrupt snapshot
    s_ct = _make_approved_source("s_ct", "https://example.gov.in/archive.zip")
    with pytest.raises(source_collector.ContentTypeRejectedError):
        source_collector.collect_approved_source(
            s_ct,
            transport=httpx.MockTransport(
                lambda req: httpx.Response(200, text="User-agent: *\nAllow: /\n")
                if req.url.path == "/robots.txt"
                else httpx.Response(200, headers={"Content-Type": "application/zip"}, content=b"PK\x03\x04zip")
            ),
            registry_col=env["reg"],
            snapshot_col=env["snap"],
            audit_col=env["aud"],
            snapshot_dir=snap_dir,
            sleep_fn=lambda _s: None,
        )
    assert env["snap"].count_documents({"source_id": "s_ct"}) == 0

    # 5. Response body exceeds MAX_HTML_BYTES -> SnapshotSizeLimitError path stops cleanly
    s_big = _make_approved_source("s_big", "https://example.gov.in/big.html")
    oversized = b"<html><body>" + (b"A" * (snapshot_store.MAX_HTML_BYTES + 1024)) + b"</body></html>"
    with pytest.raises(snapshot_store.SnapshotSizeLimitError):
        source_collector.collect_approved_source(
            s_big,
            transport=httpx.MockTransport(
                lambda req: httpx.Response(200, text="User-agent: *\nAllow: /\n")
                if req.url.path == "/robots.txt"
                else httpx.Response(200, headers={"Content-Type": "text/html"}, content=oversized)
            ),
            registry_col=env["reg"],
            snapshot_col=env["snap"],
            audit_col=env["aud"],
            snapshot_dir=snap_dir,
            sleep_fn=lambda _s: None,
        )
    assert env["snap"].count_documents({"source_id": "s_big"}) == 0

    # 6. Snapshot storage unavailable (file path placed where directory is expected)
    bad_storage = tmp_path / "blocked_file_as_dir"
    bad_storage.write_text("occupied", encoding="utf-8")
    with pytest.raises(snapshot_store.SnapshotStorageError):
        snapshot_store.save_snapshot(
            source_id="s_403",
            source_url="https://example.gov.in/ok",
            final_url="https://example.gov.in/ok",
            http_status=200,
            content_type="text/html",
            content_bytes=b"<html><body>Hello</body></html>",
            snapshot_col=env["snap"],
            snapshot_dir=bad_storage,
        )

    # 7. Corrupt PDF extraction failure preserves usable baseline and surfaces error
    corrupt_pdf = snapshot_store.save_snapshot(
        source_id="s_403",
        source_url="https://example.gov.in/bad.pdf",
        final_url="https://example.gov.in/bad.pdf",
        http_status=200,
        content_type="application/pdf",
        content_bytes=b"NOT_A_VALID_PDF_HEADER",
        collection_method="http_pdf",
        snapshot_col=env["snap"],
        snapshot_dir=snap_dir,
    )
    ext_fail = document_extractor.extract_snapshot_document(
        corrupt_pdf["snapshot"],
        snapshot_dir=snap_dir,
        extraction_col=env["ext"],
        audit_col=env["aud"],
    )
    ext_fail_doc = ext_fail["extraction"]
    assert ext_fail_doc["extraction_status"] == "extraction_failed"

    # 8. Candidate becomes stale when a newer snapshot arrives before review -> 409 conflict
    env["sch"].insert_one({"scheme_id": "ppf_001", "benefits": {"amount": "Rs. 6,000"}})
    _make_approved_source("s_stale_src", "https://example.gov.in/s")
    snap_old = snapshot_store.save_snapshot(
        source_id="s_stale_src",
        source_url="https://example.gov.in/s",
        final_url="https://example.gov.in/s",
        http_status=200,
        content_type="text/html",
        content_bytes=b"<html><body><main><p>Rs. 7,000 benefit notice</p></main></body></html>",
        fetched_at="2026-12-01T00:00:00+00:00",
        snapshot_col=env["snap"],
        snapshot_dir=snap_dir,
    )["snapshot"]
    ext_old = document_extractor.extract_snapshot_document(
        snap_old,
        snapshot_dir=snap_dir,
        extraction_col=env["ext"],
        audit_col=env["aud"],
    )["extraction"]
    snap_new = snapshot_store.save_snapshot(
        source_id="s_stale_src",
        source_url="https://example.gov.in/s",
        final_url="https://example.gov.in/s",
        http_status=200,
        content_type="text/html",
        content_bytes=b"<html><body><main><p>Rs. 7,500 newer benefit notice</p></main></body></html>",
        fetched_at="2026-12-10T00:00:00+00:00",
        snapshot_col=env["snap"],
        snapshot_dir=snap_dir,
    )["snapshot"]
    ext_new = document_extractor.extract_snapshot_document(
        snap_new,
        snapshot_dir=snap_dir,
        extraction_col=env["ext"],
        audit_col=env["aud"],
    )["extraction"]
    env["cand"].insert_one(
        {
            "candidate_id": "cand_stale_01",
            "candidate_key": "a" * 64,
            "equivalence_key": "b" * 64,
            "source_id": "s_stale_src",
            "source_url": "https://example.gov.in/s",
            "final_url": "https://example.gov.in/s",
            "fetched_at": "2026-12-01T00:00:00+00:00",
            "current_snapshot_id": snap_old["snapshot_id"],
            "current_content_hash": snap_old["sha256_hash"],
            "extraction_id": ext_old["extraction_id"],
            "target_entity_type": "scheme",
            "scheme_id": "ppf_001",
            "field_path": "benefits.amount",
            "change_type": "benefit_amount",
            "previous_document_value": "Rs. 6,000",
            "current_document_value": "Rs. 7,000",
            "approved_record_value": "Rs. 6,000",
            "evidence_spans": [
                {
                    "snapshot_id": snap_old["snapshot_id"],
                    "source_id": "s_stale_src",
                    "source_url": "https://example.gov.in/s",
                    "final_url": "https://example.gov.in/s",
                    "fetched_at": "2026-12-01T00:00:00+00:00",
                    "sha256_hash": snap_old["sha256_hash"],
                    "extraction_id": ext_old["extraction_id"],
                    "excerpt": "Rs. 7,000 benefit notice",
                }
            ],
            "risk_level": "high",
            "approval_status": "pending_review",
            "application_status": "not_applied",
            "review_version": 0,
            "created_at": "2026-12-02T00:00:00+00:00",
        }
    )
    with pytest.raises(candidate_review.CandidateConflictError, match="Newer source snapshot"):
        candidate_review.approve_candidate(
            "cand_stale_01",
            CandidateApproveRequest(substantive_review_confirmed=True, review_notes="Stale check."),
            ReviewerContext(reviewer_id="rev-01"),
            candidate_col=env["cand"],
            version_col=env["ver"],
            registry_col=env["reg"],
            extraction_col=env["ext"],
            schemes_col=env["sch"],
            snapshot_col=env["snap"],
            audit_col=env["aud"],
        )

    # 9. Fresh candidate on standalone/unavailable MongoDB transaction -> fails closed with TransactionUnavailableError
    env["cand"].insert_one(
        {
            "candidate_id": "cand_fresh_tx",
            "candidate_key": "c" * 64,
            "equivalence_key": "d" * 64,
            "source_id": "s_stale_src",
            "source_url": "https://example.gov.in/s",
            "final_url": "https://example.gov.in/s",
            "fetched_at": "2026-12-10T00:00:00+00:00",
            "current_snapshot_id": snap_new["snapshot_id"],
            "current_content_hash": snap_new["sha256_hash"],
            "extraction_id": ext_new["extraction_id"],
            "target_entity_type": "scheme",
            "scheme_id": "ppf_001",
            "field_path": "benefits.amount",
            "change_type": "benefit_amount",
            "previous_document_value": "Rs. 6,000",
            "current_document_value": "Rs. 7,500",
            "approved_record_value": "Rs. 6,000",
            "evidence_spans": [
                {
                    "snapshot_id": snap_new["snapshot_id"],
                    "source_id": "s_stale_src",
                    "source_url": "https://example.gov.in/s",
                    "final_url": "https://example.gov.in/s",
                    "fetched_at": "2026-12-10T00:00:00+00:00",
                    "sha256_hash": snap_new["sha256_hash"],
                    "extraction_id": ext_new["extraction_id"],
                    "excerpt": "Rs. 7,500 newer benefit notice",
                }
            ],
            "risk_level": "high",
            "approval_status": "pending_review",
            "application_status": "not_applied",
            "review_version": 0,
            "created_at": "2026-12-10T00:00:01+00:00",
        }
    )
    monkeypatch.setattr(candidate_review, "is_mongodb_active", lambda: True)
    monkeypatch.setattr(candidate_review, "supports_mongo_transactions", lambda: (False, "standalone topology"))
    with pytest.raises(candidate_review.TransactionUnavailableError):
        candidate_review.approve_candidate(
            "cand_fresh_tx",
            CandidateApproveRequest(substantive_review_confirmed=True, review_notes="No tx."),
            ReviewerContext(reviewer_id="rev-01"),
            candidate_col=env["cand"],
            version_col=env["ver"],
            registry_col=env["reg"],
            extraction_col=env["ext"],
            schemes_col=env["sch"],
            snapshot_col=env["snap"],
            audit_col=env["aud"],
        )
    monkeypatch.setattr(candidate_review, "is_mongodb_active", lambda: False)
    monkeypatch.setattr(candidate_review, "supports_mongo_transactions", lambda: (False, "in-memory fallback"))

    # 10. Worker lock termination & restart recovery after expired lease
    t0 = datetime.datetime(2026, 12, 11, 10, 0, 0, tzinfo=datetime.timezone.utc)
    held = acquire_collector_lock(
        lock_id="stage2b_collector_global",
        ttl_seconds=60,
        lock_col=env["locks"],
        now_dt=t0,
    )
    assert held is not None
    env["runs"].insert_one(
        {
            "run_id": "run_crashed_worker",
            "status": "running",
            "started_at": t0.isoformat(),
            "finished_at": None,
            "lock_id": "stage2b_collector_global",
            "reconciled_at": None,
            "reconcile_reason": None,
        }
    )
    # While lease is active, second worker skips and reconciler waits
    assert intelligence_pipeline.reconcile_stale_collector_runs(
        run_col=env["runs"], lock_col=env["locks"], audit_col=env["aud"], now_dt=t0 + datetime.timedelta(seconds=30)
    )["reconciled_count"] == 0

    # Once lease expires, reconciler transitions job cleanly and next worker acquires lock
    t_expired = t0 + datetime.timedelta(seconds=120)
    rec = intelligence_pipeline.reconcile_stale_collector_runs(
        run_col=env["runs"], lock_col=env["locks"], audit_col=env["aud"], now_dt=t_expired
    )
    assert rec["reconciled_run_ids"] == ["run_crashed_worker"]
    reacquired = acquire_collector_lock(
        lock_id="stage2b_collector_global",
        ttl_seconds=60,
        lock_col=env["locks"],
        now_dt=t_expired,
    )
    assert reacquired is not None
