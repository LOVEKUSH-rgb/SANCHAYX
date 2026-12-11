"""
Opt-in real MongoDB staging integration tests (`pytest -m staging_mongo`).

Safety invariants:
- Disabled by default; never falls back to MONGODB_URI or production databases.
- Requires SANCHAY_ENABLE_STAGING_MONGO_TESTS=true, SANCHAY_STAGING_AUTHORIZED=true,
  explicit STAGING_MONGODB_URI, and explicit STAGING_DATABASE_NAME=sanchay_staging_db.
- Never prints or leaks database credentials in exceptions or test output.
"""

import hashlib
import os
import sys
import threading
import uuid
from pathlib import Path
from typing import Tuple
from urllib.parse import urlparse

import httpx
import pytest
from fastapi.testclient import TestClient
from pymongo import MongoClient

backend_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

import app.database as db_mod
from app.main import app
from app.schemas_intelligence import CandidateApproveRequest, ReviewerContext
from app.services import (
    candidate_review,
    evidence_validator,
    intelligence_pipeline,
    snapshot_store,
)

FORBIDDEN_PROD_DB_NAMES = {"sanchay_db", "sanchay_prod", "sanchay_production", "prod", "production", "live"}


def _mask_uri_safe(uri: str) -> str:
    parsed = urlparse(uri or "")
    return f"{parsed.scheme or 'mongodb'}://{parsed.hostname or 'unknown-host'}"


def _validate_staging_environment() -> Tuple[str, str]:
    enabled = (os.getenv("SANCHAY_ENABLE_STAGING_MONGO_TESTS") or "").strip().lower() == "true"
    authorized = (os.getenv("SANCHAY_STAGING_AUTHORIZED") or "").strip().lower() == "true"
    if not (enabled and authorized):
        pytest.skip(
            "Staging MongoDB integration tests disabled (set SANCHAY_ENABLE_STAGING_MONGO_TESTS=true and SANCHAY_STAGING_AUTHORIZED=true)."
        )

    staging_uri = (os.getenv("STAGING_MONGODB_URI") or "").strip().strip("'\"")
    if not staging_uri:
        raise RuntimeError("STAGING_MONGODB_URI is required; refusing to fall back to MONGODB_URI.")

    db_name = (os.getenv("STAGING_DATABASE_NAME") or "").strip()
    if db_name != "sanchay_staging_db":
        raise RuntimeError(
            f"STAGING_DATABASE_NAME must explicitly equal 'sanchay_staging_db' (got '{db_name or '<empty>'}')."
        )
    if db_name.lower() in FORBIDDEN_PROD_DB_NAMES:
        raise RuntimeError(f"Refusing forbidden production database name '{db_name}'.")

    parsed = urlparse(staging_uri)
    host = (parsed.hostname or "").strip().lower()
    if not host:
        raise RuntimeError("Invalid STAGING_MONGODB_URI: missing hostname.")

    prod_marker_uri = (os.getenv("PRODUCTION_MONGODB_URI") or os.getenv("PROD_MONGODB_URI") or "").strip()
    prod_host = (urlparse(prod_marker_uri).hostname or "").strip().lower() if prod_marker_uri else ""
    if prod_host and host == prod_host:
        raise RuntimeError(
            f"Refusing staging test against production cluster host '{_mask_uri_safe(staging_uri)}'."
        )

    ordinary_uri = (os.getenv("MONGODB_URI") or "").strip()
    ordinary_db = (os.getenv("DATABASE_NAME") or "sanchay_db").strip()
    if ordinary_uri and urlparse(ordinary_uri).hostname == parsed.hostname and ordinary_db == db_name:
        raise RuntimeError("Refusing STAGING_MONGODB_URI pointing to the active MONGODB_URI + DATABASE_NAME.")

    return staging_uri, db_name


@pytest.mark.staging_mongo
def test_staging_replica_set_transactions_indexes_and_e2e_workflow(tmp_path, monkeypatch):
    staging_uri, db_name = _validate_staging_environment()

    monkeypatch.setenv("MONGODB_URI", staging_uri)
    monkeypatch.setenv("DATABASE_NAME", db_name)
    snap_dir_env = (os.getenv("SANCHAY_SNAPSHOT_DIR") or "").strip()
    snap_dir = Path(snap_dir_env) if snap_dir_env else (tmp_path / "staging_snapshots")
    snap_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("SANCHAY_SNAPSHOT_DIR", str(snap_dir))

    db_mod.init_db()
    try:
        assert db_mod.is_mongodb_active() is True
        tx_ok, tx_reason = db_mod.supports_mongo_transactions()
        assert tx_ok is True, f"Staging MongoDB must support replica-set transactions: {tx_reason}"
        assert db_mod.is_snapshot_unique_index_ready() is True
        assert db_mod.is_extracted_docs_unique_index_ready() is True
        assert db_mod.is_candidate_updates_unique_index_ready() is True
        assert db_mod.is_scheme_versions_unique_index_ready() is True

        run_tag = f"stgtest_{uuid.uuid4().hex[:10]}"
        src_id = f"{run_tag}_src"
        sch_id = f"{run_tag}_sch"
        reviewer = ReviewerContext(reviewer_id="staging-verifier-01")

        reg = db_mod.get_source_registry_collection()
        snap = db_mod.get_source_snapshots_collection()
        ext = db_mod.get_extracted_documents_collection()
        cand = db_mod.get_candidate_updates_collection()
        ver = db_mod.get_scheme_versions_collection()
        sch = db_mod.get_schemes_collection()
        aud = db_mod.get_audit_logs_collection()

        created_artifact_paths = []
        try:
            sch.insert_one(
                {
                    "scheme_id": sch_id,
                    "name": {"en": f"Staging Test Scheme {run_tag}"},
                    "category": "AGRICULTURE",
                    "ownership": {"level": "central", "state": None, "ministry": "Test Ministry"},
                    "eligibility": {"min_age": 18, "max_age": 60, "income_limit": 200000.0},
                    "benefits": {"summary": "Test staging assistance.", "amount": "Rs. 6,000/year"},
                    "verification": {
                        "status": "VERIFIED",
                        "last_verified": "2026-01-01",
                        "source_authority": "Test Ministry",
                        "official_url": "https://example.gov.in",
                    },
                    "status": {"active": True, "legacy": False, "recommendation_enabled": True, "lifecycle_status": "active"},
                    "recommendation": {"recommendable": True},
                }
            )
            test_source = {
                "source_id": src_id,
                "source_name": f"Staging Synthetic Source {run_tag}",
                "jurisdiction": {"level": "central", "code": "IN", "name": "All India"},
                "official_domain": "example.gov.in",
                "source_url": f"https://example.gov.in/{run_tag}",
                "source_type": "scheme_page",
                "collection_method": "http_html",
                "associated_scheme_ids": [sch_id],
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
            reg.insert_one(test_source)

            page_ver = {"n": 1}

            def _fixture_transport(req: httpx.Request):
                if req.url.path == "/robots.txt":
                    return httpx.Response(200, text="User-agent: *\nAllow: /\n")
                amt = "Rs. 6,000 per year" if page_ver["n"] == 1 else "Rs. 8,500 per year"
                return httpx.Response(
                    200,
                    headers={"Content-Type": "text/html"},
                    text=f"<html><body><main><p>Official scheme benefit is {amt}.</p></main></body></html>",
                )

            t = httpx.MockTransport(_fixture_transport)
            b1 = intelligence_pipeline.process_approved_source(test_source, transport=t, snapshot_dir=snap_dir, sleep_fn=lambda _s: None)
            assert b1["change_detection_status"] == "baseline_recorded"

            page_ver["n"] = 2
            b2 = intelligence_pipeline.process_approved_source(test_source, transport=t, snapshot_dir=snap_dir, sleep_fn=lambda _s: None)
            assert b2["change_detection_status"] == "meaningful_change_detected"
            assert b2["candidates_created"] >= 1

            # Track snapshot files for isolated cleanup and verify on-disk integrity
            for sdoc in snap.find({"source_id": src_id}):
                ref = sdoc.get("storage_reference")
                if ref:
                    artifact_path = snap_dir / ref
                    created_artifact_paths.append(artifact_path)
                    assert artifact_path.is_file()
                    assert hashlib.sha256(artifact_path.read_bytes()).hexdigest() == sdoc["sha256_hash"]

            c_doc = cand.find_one({"source_id": src_id, "approval_status": "pending_review"})
            assert c_doc is not None
            cid = c_doc["candidate_id"]

            # Public record and public API still show old value while pending
            assert sch.find_one({"scheme_id": sch_id})["benefits"]["amount"] == "Rs. 6,000/year"
            public_client = TestClient(app)
            pub_pending = public_client.get(f"/api/schemes/{sch_id}")
            assert pub_pending.status_code == 200
            assert pub_pending.json()["benefits"]["amount"] == "Rs. 6,000/year"

            # Transaction abort check on injected audit error
            class _TxFailingAudit:
                def insert_one(self, _doc, session=None):
                    raise RuntimeError("Injected staging audit tx abort")

            with pytest.raises(Exception):
                candidate_review.approve_candidate(
                    cid,
                    CandidateApproveRequest(substantive_review_confirmed=True, review_notes="Should abort atomically"),
                    reviewer,
                    audit_col=_TxFailingAudit(),
                )
            assert cand.find_one({"candidate_id": cid})["approval_status"] == "pending_review"
            assert ver.count_documents({"candidate_id": cid}) == 0
            assert sch.find_one({"scheme_id": sch_id})["benefits"]["amount"] == "Rs. 6,000/year"

            # Concurrent approval race against live staging MongoDB -> 1 wins, 1 conflicts
            race_outcomes = []
            rlock = threading.Lock()

            def _race():
                try:
                    candidate_review.approve_candidate(
                        cid,
                        CandidateApproveRequest(
                            substantive_review_confirmed=True,
                            review_notes="Concurrent staging approval check.",
                            approved_value="Rs. 8,500/year",
                        ),
                        reviewer,
                    )
                    with rlock:
                        race_outcomes.append("approved")
                except candidate_review.CandidateConflictError:
                    with rlock:
                        race_outcomes.append("conflict")

            t1 = threading.Thread(target=_race)
            t2 = threading.Thread(target=_race)
            t1.start()
            t2.start()
            t1.join()
            t2.join()
            assert sorted(race_outcomes) == ["approved", "conflict"]
            assert sch.find_one({"scheme_id": sch_id})["benefits"]["amount"] == "Rs. 8,500/year"
            assert ver.count_documents({"candidate_id": cid}) == 1
            pub_approved = public_client.get(f"/api/schemes/{sch_id}")
            assert pub_approved.status_code == 200
            assert pub_approved.json()["benefits"]["amount"] == "Rs. 8,500/year"
        finally:
            reg.delete_many({"source_id": src_id})
            snap.delete_many({"source_id": src_id})
            ext.delete_many({"source_id": src_id})
            cand.delete_many({"source_id": src_id})
            ver.delete_many({"scheme_id": sch_id})
            sch.delete_many({"scheme_id": sch_id})
            aud.delete_many({"target_id": {"$regex": f"^{run_tag}"}})
            for ap in created_artifact_paths:
                try:
                    ap.unlink(missing_ok=True)
                except Exception:
                    pass
    finally:
        db_mod._mongo_client = None
        db_mod._db = None


@pytest.mark.staging_mongo
def test_staging_standalone_mongo_fails_closed():
    _validate_staging_environment()
    standalone_uri = (os.getenv("STAGING_STANDALONE_MONGODB_URI") or "").strip().strip("'\"")
    if not standalone_uri:
        pytest.skip("STAGING_STANDALONE_MONGODB_URI not configured.")

    client = MongoClient(standalone_uri, serverSelectionTimeoutMS=3000)
    info = client.admin.command("hello")
    assert not info.get("setName") and info.get("msg") != "isdbgrid"
    ok, _reason = candidate_review._check_client_topology_transactions(client)
    assert ok is False
