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
    db_mod.load_configured_env_file()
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
    explicit_staging_mode = (
        bool((os.getenv("SANCHAY_ENV_FILE") or "").strip())
        and (os.getenv("ENVIRONMENT") or "").strip().lower() == "staging"
        and ordinary_db == "sanchay_staging_db"
    )
    if (
        not explicit_staging_mode
        and ordinary_uri
        and urlparse(ordinary_uri).hostname == parsed.hostname
        and ordinary_db == db_name
    ):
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

            # Duplicate snapshot deduplication & non-binary PDF DB metadata invariant
            pdf_bytes = b"%PDF-1.4\n%staging-test-binary\n"
            res_pdf1 = snapshot_store.save_snapshot(
                source_id=src_id,
                source_url=test_source["source_url"],
                final_url=test_source["source_url"],
                http_status=200,
                content_type="application/pdf",
                content_bytes=pdf_bytes,
                collection_method="http_pdf",
                snapshot_col=snap,
                snapshot_dir=snap_dir,
            )
            res_pdf2 = snapshot_store.save_snapshot(
                source_id=src_id,
                source_url=test_source["source_url"],
                final_url=test_source["source_url"],
                http_status=200,
                content_type="application/pdf",
                content_bytes=pdf_bytes,
                collection_method="http_pdf",
                snapshot_col=snap,
                snapshot_dir=snap_dir,
            )
            assert res_pdf1["created"] is True
            assert res_pdf2["created"] is False and res_pdf2["deduplicated"] is True
            pdf_doc = snap.find_one({"snapshot_id": res_pdf1["snapshot"]["snapshot_id"]})
            assert pdf_doc["content_excerpt"] is None
            if pdf_doc.get("storage_reference"):
                created_artifact_paths.append(snap_dir / pdf_doc["storage_reference"])

            # Track snapshot files for isolated cleanup and verify on-disk integrity
            for sdoc in snap.find({"source_id": src_id}):
                ref = sdoc.get("storage_reference")
                if ref:
                    artifact_path = snap_dir / ref
                    if artifact_path not in created_artifact_paths:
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
            assert aud.count_documents({"target_id": cid, "action": "candidate_approved"}) == 1
            pub_approved = public_client.get(f"/api/schemes/{sch_id}")
            assert pub_approved.status_code == 200
            assert pub_approved.json()["benefits"]["amount"] == "Rs. 8,500/year"

            # Duplicate candidate approval fails cleanly with conflict and no extra SchemeVersion
            with pytest.raises(candidate_review.CandidateConflictError):
                candidate_review.approve_candidate(
                    cid,
                    CandidateApproveRequest(
                        substantive_review_confirmed=True,
                        review_notes="Duplicate approval attempt.",
                    ),
                    reviewer,
                )
            assert ver.count_documents({"candidate_id": cid}) == 1

            # Conditional catalog update failure (catalog drifted concurrently) aborts transaction cleanly
            drift_cid = f"{run_tag}_cand_drift"
            drift_doc = dict(c_doc)
            drift_doc.pop("_id", None)
            drift_doc.update(
                {
                    "candidate_id": drift_cid,
                    "candidate_key": hashlib.sha256(f"key_{drift_cid}".encode()).hexdigest(),
                    "equivalence_key": hashlib.sha256(f"eq_{drift_cid}".encode()).hexdigest(),
                    "approval_status": "pending_review",
                    "application_status": "not_applied",
                    "review_version": 0,
                    "current_document_value": "Rs. 9,500/year",
                    "approved_record_value": "Rs. 6,000/year",
                }
            )
            cand.insert_one(drift_doc)
            with pytest.raises(candidate_review.CandidateConflictError):
                candidate_review.approve_candidate(
                    drift_cid,
                    CandidateApproveRequest(
                        substantive_review_confirmed=True,
                        review_notes="Expected live value differs from candidate approved_record_value.",
                    ),
                    reviewer,
                )
            assert cand.find_one({"candidate_id": drift_cid})["approval_status"] == "pending_review"
            assert ver.count_documents({"candidate_id": drift_cid}) == 0
            assert sch.find_one({"scheme_id": sch_id})["benefits"]["amount"] == "Rs. 8,500/year"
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
    try:
        info = client.admin.command("hello")
        assert not info.get("setName") and info.get("msg") != "isdbgrid"
        ok, _reason = candidate_review._check_client_topology_transactions(client)
        assert ok is False

        # Verify catalog-mutating approval fails closed with TransactionUnavailableError (HTTP 503)
        standalone_db = client["sanchay_staging_standalone_test"]
        tag = f"standalone_{uuid.uuid4().hex[:8]}"
        reg_col = standalone_db["source_registry"]
        snap_col = standalone_db["source_snapshots"]
        ext_col = standalone_db["extracted_documents"]
        sch_col = standalone_db["schemes"]
        cand_col = standalone_db["candidate_updates"]
        ver_col = standalone_db["scheme_versions"]
        aud_col = standalone_db["audit_logs"]
        st_hash = hashlib.sha256(b"standalone-tx-fail-closed").hexdigest()
        try:
            reg_col.insert_one(
                {
                    "source_id": f"{tag}_s",
                    "official_domain": "example.gov.in",
                    "source_url": "https://example.gov.in/standalone",
                }
            )
            snap_col.insert_one(
                {
                    "snapshot_id": f"{tag}_snap",
                    "source_id": f"{tag}_s",
                    "sha256_hash": st_hash,
                    "fetched_at": "2026-12-11T00:00:00+00:00",
                }
            )
            ext_col.insert_one(
                {
                    "extraction_id": f"{tag}_ext",
                    "snapshot_id": f"{tag}_snap",
                    "source_id": f"{tag}_s",
                    "sha256_hash": st_hash,
                }
            )
            sch_col.insert_one({"scheme_id": tag, "benefits": {"amount": "Rs. 1,000"}})
            cand_col.insert_one(
                {
                    "candidate_id": f"{tag}_c",
                    "candidate_key": hashlib.sha256(f"k_{tag}".encode()).hexdigest(),
                    "equivalence_key": hashlib.sha256(f"e_{tag}".encode()).hexdigest(),
                    "source_id": f"{tag}_s",
                    "source_url": "https://example.gov.in/standalone",
                    "final_url": "https://example.gov.in/standalone",
                    "fetched_at": "2026-12-11T00:00:00+00:00",
                    "current_snapshot_id": f"{tag}_snap",
                    "current_content_hash": st_hash,
                    "extraction_id": f"{tag}_ext",
                    "target_entity_type": "scheme",
                    "scheme_id": tag,
                    "field_path": "benefits.amount",
                    "change_type": "benefit_amount",
                    "previous_document_value": "Rs. 1,000",
                    "current_document_value": "Rs. 2,000",
                    "approved_record_value": "Rs. 1,000",
                    "evidence_spans": [
                        {
                            "snapshot_id": f"{tag}_snap",
                            "source_id": f"{tag}_s",
                            "source_url": "https://example.gov.in/standalone",
                            "final_url": "https://example.gov.in/standalone",
                            "fetched_at": "2026-12-11T00:00:00+00:00",
                            "sha256_hash": st_hash,
                            "extraction_id": f"{tag}_ext",
                            "excerpt": "Standalone tx fail closed check Rs. 2,000.",
                        }
                    ],
                    "risk_level": "high",
                    "approval_status": "pending_review",
                    "application_status": "not_applied",
                    "review_version": 0,
                    "created_at": "2026-12-11T00:00:00+00:00",
                }
            )
            with pytest.raises(candidate_review.TransactionUnavailableError):
                candidate_review.approve_candidate(
                    f"{tag}_c",
                    CandidateApproveRequest(
                        substantive_review_confirmed=True,
                        review_notes="Standalone must fail closed.",
                    ),
                    ReviewerContext(reviewer_id="staging-verifier-01"),
                    candidate_col=cand_col,
                    version_col=ver_col,
                    registry_col=reg_col,
                    snapshot_col=snap_col,
                    extraction_col=ext_col,
                    schemes_col=sch_col,
                    audit_col=aud_col,
                    mongo_client=client,
                )
        finally:
            reg_col.delete_many({"source_id": f"{tag}_s"})
            snap_col.delete_many({"snapshot_id": f"{tag}_snap"})
            ext_col.delete_many({"extraction_id": f"{tag}_ext"})
            sch_col.delete_many({"scheme_id": tag})
            cand_col.delete_many({"candidate_id": f"{tag}_c"})
            ver_col.delete_many({"scheme_id": tag})
            aud_col.delete_many({"target_id": {"$in": [tag, f"{tag}_c"]}})
    finally:
        client.close()
