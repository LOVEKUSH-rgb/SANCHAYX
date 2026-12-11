"""Focused Stage 2C tests for Human Review, Evidence Validation & Controlled Approval."""

import copy
import datetime
import hashlib
import os
import sys
import threading
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

import pytest
from fastapi.testclient import TestClient

backend_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

import app.database as db_mod
from app.database import InMemoryMongoCollection
from app.main import app
from app.schemas_intelligence import (
    CandidateApproveRequest,
    CandidateRejectRequest,
    CandidateRequestEvidenceRequest,
    CandidateSupersedeRequest,
    CandidateUpdate,
    EvidenceSpan,
    ReviewerContext,
)
from app.services import candidate_review, evidence_validator
from app.services.source_registry import AuditPersistenceError


def _make_stage2c_env(tmp_path: Path):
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
    sch = InMemoryMongoCollection(tmp_path / "schemes.json", primary_key="scheme_id")
    fb = InMemoryMongoCollection(tmp_path / "free_benefits.json", primary_key="benefit_id")
    aud = InMemoryMongoCollection(tmp_path / "audit_logs.json", primary_key="audit_id")
    return {
        "reg": reg,
        "snap": snap,
        "ext": ext,
        "cand": cand,
        "ver": ver,
        "sch": sch,
        "fb": fb,
        "aud": aud,
    }


def _seed_scheme(env, scheme_id="sch_2c_01", verification_status="VERIFIED", amount="Rs. 6,000/year"):
    doc = {
        "scheme_id": scheme_id,
        "name": {"en": "Test Sovereign Support Scheme", "hi": "परीक्षण योजना"},
        "category": "AGRICULTURE",
        "ownership": {"level": "central", "state": None, "ministry": "Ministry of Agriculture"},
        "eligibility": {"min_age": 18, "max_age": 65, "income_limit": 200000.0, "income_unit": "per_annum"},
        "financial": {"minimum_contribution": 0},
        "benefits": {"summary": "Annual direct financial assistance.", "amount": amount},
        "recommendation": {"recommendable": True, "suitable_goals": ["FARMING"]},
        "verification": {
            "status": verification_status,
            "last_verified": "2026-01-15",
            "source_authority": "Ministry of Agriculture",
            "official_url": "https://pmkisan.gov.in",
        },
        "status": {
            "active": True,
            "legacy": False,
            "recommendation_enabled": verification_status == "VERIFIED",
            "lifecycle_status": "active",
        },
        "required_documents": ["Aadhaar Card", "Bank Passbook"],
        "application_url": "https://pmkisan.gov.in/apply",
        "custom_curated_note": "MUST_NOT_BE_LOST",
    }
    env["sch"].insert_one(doc)
    return doc


def _seed_free_benefit(env, benefit_id="FB-2C-01"):
    doc = {
        "benefit_id": benefit_id,
        "name": "Test Free Skill Aid",
        "level": "central",
        "state": "All India",
        "category": "skill_employment",
        "benefit_type": "free_training",
        "status": "active_listed",
        "benefit": "Rs. 1,000/month stipend",
        "eligibility_text": "Eligible citizens aged 18-45.",
        "structured_eligibility": {"min_age": 18, "max_age": 45, "max_annual_income": 300000.0},
        "required_documents": ["Aadhaar Card"],
        "application_url": "https://msde.gov.in/apply",
        "official_source": "https://msde.gov.in",
        "last_date": "2026-12-31",
        "last_verified": "2026-09-10",
        "custom_benefit_meta": "KEEP_INTACT",
    }
    env["fb"].insert_one(doc)
    return doc


def _seed_candidate_bundle(
    env,
    *,
    candidate_id: Optional[str] = None,
    source_id: str = "src_in_pmkisan",
    target_entity_type: str = "scheme",
    scheme_id: Optional[str] = "sch_2c_01",
    change_type: str = "benefit_amount",
    field_path: str = "benefits.amount",
    prev_doc_val: Any = "Rs. 6,000",
    curr_doc_val: Any = "Rs. 8,000",
    approved_record_val: Any = "Rs. 6,000/year",
    fetched_at: str = "2026-12-11T10:00:00+00:00",
    confidence_score: float = 0.85,
    uncertainty_reasons: Optional[List[str]] = None,
    needs_ocr_review: bool = False,
    excerpt_truncated: bool = False,
) -> Dict[str, Any]:
    cid = candidate_id or f"cand_{uuid.uuid4().hex[:12]}"
    sid = f"snap_{uuid.uuid4().hex[:12]}"
    eid = f"ext_{uuid.uuid4().hex[:12]}"
    sha = hashlib.sha256(f"{cid}-{fetched_at}".encode("utf-8")).hexdigest()

    if not env["reg"].find_one({"source_id": source_id}):
        env["reg"].insert_one(
            {
                "source_id": source_id,
                "source_name": "Ministry Official Portal",
                "jurisdiction": {"level": "central", "code": "IN", "name": "All India"},
                "official_domain": "pmkisan.gov.in",
                "source_url": "https://pmkisan.gov.in/notice",
                "source_type": "scheme_page",
                "collection_method": "http_html",
                "associated_scheme_ids": [scheme_id] if scheme_id else [],
                "reliability_level": "primary_ministry",
                "enabled": False,
            }
        )

    env["snap"].insert_one(
        {
            "snapshot_id": sid,
            "source_id": source_id,
            "source_url": "https://pmkisan.gov.in/notice",
            "final_url": "https://pmkisan.gov.in/notice",
            "fetched_at": fetched_at,
            "http_status": 200,
            "content_type": "text/html",
            "content_length": 512,
            "sha256_hash": sha,
            "collection_status": "collected",
            "created_at": fetched_at,
        }
    )

    env["ext"].insert_one(
        {
            "extraction_id": eid,
            "snapshot_id": sid,
            "source_id": source_id,
            "source_url": "https://pmkisan.gov.in/notice",
            "final_url": "https://pmkisan.gov.in/notice",
            "fetched_at": fetched_at,
            "content_type": "text/html",
            "sha256_hash": sha,
            "extractor_name": "bs4_pdfplumber_deterministic",
            "extractor_version": "2b2.1",
            "extraction_status": "extracted",
            "needs_ocr_review": needs_ocr_review,
            "normalized_text": f"Official notice update: {curr_doc_val}",
            "normalized_text_hash": hashlib.sha256(str(curr_doc_val).encode("utf-8")).hexdigest(),
            "sections": [{"section_id": "sec_1", "heading": "Benefit Update", "text": f"Updated benefit is {curr_doc_val}", "char_count": 40}],
            "created_at": fetched_at,
        }
    )

    ckey = hashlib.sha256(f"{cid}|key".encode("utf-8")).hexdigest()
    ekey = hashlib.sha256(f"{source_id}|{scheme_id}|{change_type}|{field_path}|{curr_doc_val}".encode("utf-8")).hexdigest()
    cand_doc = CandidateUpdate(
        candidate_id=cid,
        candidate_key=ckey,
        equivalence_key=ekey,
        source_id=source_id,
        source_url="https://pmkisan.gov.in/notice",
        final_url="https://pmkisan.gov.in/notice",
        fetched_at=fetched_at,
        previous_snapshot_id="snap_prev_baseline",
        current_snapshot_id=sid,
        current_content_hash=sha,
        extraction_id=eid,
        target_entity_type=target_entity_type,  # type: ignore[arg-type]
        scheme_id=scheme_id,
        jurisdiction={"level": "central", "code": "IN", "name": "All India"},
        reliability_level="primary_ministry",
        change_type=change_type,  # type: ignore[arg-type]
        field_path=field_path,
        previous_document_value=prev_doc_val,
        current_document_value=curr_doc_val,
        approved_record_value=approved_record_val,
        evidence_spans=[
            EvidenceSpan(
                snapshot_id=sid,
                source_id=source_id,
                source_url="https://pmkisan.gov.in/notice",
                final_url="https://pmkisan.gov.in/notice",
                fetched_at=fetched_at,
                sha256_hash=sha,
                extraction_id=eid,
                page_number=1,
                section_heading="Benefit Update",
                excerpt=f"Official Gazette notification states updated value: {curr_doc_val}",
                previous_excerpt=f"Previous value: {prev_doc_val}" if prev_doc_val is not None else None,
                excerpt_truncated=excerpt_truncated,
                matched_pattern="unit_seed",
            )
        ],
        confidence_score=confidence_score,
        uncertainty_reasons=uncertainty_reasons or [],
        risk_level="high",
        created_at=fetched_at,
    ).model_dump(mode="json")
    env["cand"].insert_one(cand_doc)
    return cand_doc


def _patch_app_db(monkeypatch, env):
    class _EnvDB:
        def __init__(self, mapping):
            self._m = mapping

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
        "schemes": env["sch"],
        "free_benefits": env["fb"],
        "audit_logs": env["aud"],
    }
    fake_db = _EnvDB(mapping)
    monkeypatch.setattr(db_mod, "_db", fake_db)
    monkeypatch.setattr(db_mod, "_use_fallback", True)
    monkeypatch.setattr(db_mod, "is_mongodb_active", lambda: False)
    return fake_db


# ---------------------------------------------------------------------------
# 1. Authentication & Server-Derived Reviewer Attribution
# ---------------------------------------------------------------------------

def test_reviewer_auth_and_server_derived_attribution(tmp_path, monkeypatch):
    env = _make_stage2c_env(tmp_path)
    _seed_scheme(env)
    cand = _seed_candidate_bundle(env)
    _patch_app_db(monkeypatch, env)

    admin_key = "super_strong_test_admin_key_2026"
    monkeypatch.setenv("ADMIN_API_KEY", admin_key)
    monkeypatch.delenv("SANCHAY_ADMIN_REVIEWER_ID", raising=False)

    client = TestClient(app)

    # Missing / invalid key -> 403
    assert client.get("/api/admin/candidates").status_code == 403
    assert client.get("/api/admin/candidates", headers={"X-Admin-Key": "wrong_key_12345678"}).status_code == 403
    assert client.post(
        f"/api/admin/candidates/{cand['candidate_id']}/reject",
        json={"review_notes": "Rejecting without auth"},
    ).status_code == 403

    # Correct key -> 200 and server-derived fingerprint reviewer_id; client reviewed_by cannot spoof
    expected_fp = f"admin_key:{hashlib.sha256(admin_key.encode('utf-8')).hexdigest()[:12]}"
    res = client.post(
        f"/api/admin/candidates/{cand['candidate_id']}/request-evidence",
        headers={"X-Admin-Key": admin_key, "X-Admin-Operator": "Ops Desk Alice"},
        json={
            "reviewed_by": "spoofed_root_admin",
            "review_notes": "Need circular PDF before approval",
            "requested_evidence_hint": "Attach gazette PDF",
        },
    )
    assert res.status_code == 200
    body_cand = res.json()["candidate"]
    assert body_cand["reviewed_by"] == expected_fp
    assert body_cand["reviewed_by"] != "spoofed_root_admin"
    assert body_cand["reviewer_auth_method"] == "shared_admin_api_key"
    assert body_cand["operator_label"] == "Ops Desk Alice"
    assert body_cand["approval_status"] == "pending_review"
    assert body_cand["review_substatus"] == "needs_more_evidence"

    # Explicit SANCHAY_ADMIN_REVIEWER_ID overrides key fingerprint cleanly
    monkeypatch.setenv("SANCHAY_ADMIN_REVIEWER_ID", "gov-reviewer-prod-01")
    res_app = client.post(
        f"/api/admin/candidates/{cand['candidate_id']}/approve",
        headers={"X-Admin-Key": admin_key},
        json={
            "reviewed_by": "forged_user",
            "substantive_review_confirmed": True,
            "review_notes": "Verified directly against gazette circular.",
            "approved_value": "Rs. 8,000/year",
        },
    )
    assert res_app.status_code == 200
    assert res_app.json()["candidate"]["reviewed_by"] == "gov-reviewer-prod-01"
    assert res_app.json()["version"]["reviewed_by"] == "gov-reviewer-prod-01"


# ---------------------------------------------------------------------------
# 2. Evidence & Provenance Validation Rules
# ---------------------------------------------------------------------------

def test_evidence_validation_failures_and_warnings(tmp_path):
    env = _make_stage2c_env(tmp_path)
    _seed_scheme(env)
    reviewer = ReviewerContext(reviewer_id="rev_test")

    # A. Missing snapshot + sha mismatch + extraction mismatch + missing span
    c_bad = _seed_candidate_bundle(env, needs_ocr_review=True, excerpt_truncated=True, confidence_score=0.45)
    env["cand"].update_one(
        {"candidate_id": c_bad["candidate_id"]},
        {"$set": {"current_content_hash": "f" * 64, "evidence_spans": []}},
    )
    res_bad = evidence_validator.validate_candidate_provenance(
        env["cand"].find_one({"candidate_id": c_bad["candidate_id"]}),
        registry_col=env["reg"],
        snapshot_col=env["snap"],
        extraction_col=env["ext"],
        candidate_col=env["cand"],
        schemes_col=env["sch"],
        free_benefits_col=env["fb"],
    )
    assert res_bad["technical_provenance_valid"] is False
    assert res_bad["sha256_verified"] is False
    assert res_bad["extraction_verified"] is False
    assert res_bad["evidence_span_complete"] is False
    assert "extraction_flagged_needs_ocr_review" in res_bad["review_warnings"]
    assert any("low_automated_confidence" in w for w in res_bad["review_warnings"])

    # Remove snapshot completely -> snapshot_verified False
    env["snap"].delete_one({"snapshot_id": c_bad["current_snapshot_id"]})
    res_missing_snap = evidence_validator.validate_candidate_provenance(
        env["cand"].find_one({"candidate_id": c_bad["candidate_id"]}),
        registry_col=env["reg"],
        snapshot_col=env["snap"],
        extraction_col=env["ext"],
        candidate_col=env["cand"],
        schemes_col=env["sch"],
        free_benefits_col=env["fb"],
    )
    assert res_missing_snap["snapshot_verified"] is False

    # B. Invalid field types & SSRF/invalid URLs
    c_age = _seed_candidate_bundle(
        env,
        change_type="eligibility_age",
        field_path="eligibility.age_bounds",
        prev_doc_val="18-65",
        curr_doc_val="65-18",  # min > max invalid!
        approved_record_val={"min_age": 18, "max_age": 65},
    )
    with pytest.raises(candidate_review.CandidateReviewError) as age_exc:
        candidate_review.approve_candidate(
            c_age["candidate_id"],
            CandidateApproveRequest(substantive_review_confirmed=True, review_notes="Attempting invalid age"),
            reviewer,
            candidate_col=env["cand"],
            version_col=env["ver"],
            registry_col=env["reg"],
            snapshot_col=env["snap"],
            extraction_col=env["ext"],
            schemes_col=env["sch"],
            free_benefits_col=env["fb"],
            audit_col=env["aud"],
        )
    assert age_exc.value.status_code == 422

    c_url = _seed_candidate_bundle(
        env,
        change_type="application_url",
        field_path="application_url",
        prev_doc_val="https://pmkisan.gov.in/apply",
        curr_doc_val="http://127.0.0.1/internal",  # SSRF local IP blocked!
        approved_record_val="https://pmkisan.gov.in/apply",
    )
    with pytest.raises(candidate_review.CandidateReviewError) as url_exc:
        candidate_review.approve_candidate(
            c_url["candidate_id"],
            CandidateApproveRequest(substantive_review_confirmed=True, review_notes="Testing SSRF URL block"),
            reviewer,
            candidate_col=env["cand"],
            version_col=env["ver"],
            registry_col=env["reg"],
            snapshot_col=env["snap"],
            extraction_col=env["ext"],
            schemes_col=env["sch"],
            free_benefits_col=env["fb"],
            audit_col=env["aud"],
        )
    assert url_exc.value.status_code == 422

    # C. Portal-source candidates cannot mutate schemes or free_benefits
    c_portal = _seed_candidate_bundle(
        env,
        target_entity_type="portal_source",
        scheme_id=None,
        change_type="portal_content_change",
        field_path="extraction.needs_ocr_review",
        prev_doc_val="extracted",
        curr_doc_val="scanned_pdf_no_text",
        approved_record_val=None,
    )
    with pytest.raises(candidate_review.CandidateReviewError) as portal_exc:
        candidate_review.approve_candidate(
            c_portal["candidate_id"],
            CandidateApproveRequest(substantive_review_confirmed=True, review_notes="Trying catalog apply on portal"),
            reviewer,
            candidate_col=env["cand"],
            version_col=env["ver"],
            registry_col=env["reg"],
            snapshot_col=env["snap"],
            extraction_col=env["ext"],
            schemes_col=env["sch"],
            free_benefits_col=env["fb"],
            audit_col=env["aud"],
        )
    assert portal_exc.value.status_code == 422

    # Portal acknowledgment works cleanly without mutating schemes or free_benefits
    ack_res = candidate_review.approve_candidate(
        c_portal["candidate_id"],
        CandidateApproveRequest(
            substantive_review_confirmed=True,
            review_notes="Acknowledged scanned circular; queued manual transcription.",
            acknowledge_portal_only=True,
        ),
        reviewer,
        candidate_col=env["cand"],
        version_col=env["ver"],
        registry_col=env["reg"],
        snapshot_col=env["snap"],
        extraction_col=env["ext"],
        schemes_col=env["sch"],
        free_benefits_col=env["fb"],
        audit_col=env["aud"],
    )
    assert ack_res["candidate"]["approval_status"] == "approved"
    assert ack_res["candidate"]["application_status"] == "acknowledged_no_catalog_change"
    assert ack_res["version"] is None


# ---------------------------------------------------------------------------
# 3. Catalog Field Mappings, Verification Independence & Lifecycle Cascade
# ---------------------------------------------------------------------------

def test_scheme_and_free_benefit_mappings_preserve_metadata_and_verification_independence(tmp_path):
    env = _make_stage2c_env(tmp_path)
    _seed_scheme(env, scheme_id="sch_rev_req", verification_status="REVIEW_REQUIRED")
    _seed_scheme(env, scheme_id="sch_successor", verification_status="VERIFIED")
    _seed_free_benefit(env, benefit_id="FB-2C-01")
    reviewer = ReviewerContext(reviewer_id="rev_policy_01")

    # 1. Approving one change MUST NOT mark a REVIEW_REQUIRED scheme VERIFIED
    c_inc = _seed_candidate_bundle(
        env,
        scheme_id="sch_rev_req",
        change_type="eligibility_income",
        field_path="eligibility.income_limit",
        prev_doc_val="Rs. 2,00,000",
        curr_doc_val="Rs. 3 lakh per annum",
        approved_record_val={"income_limit": 200000.0, "income_unit": "per_annum"},
    )
    out_inc = candidate_review.approve_candidate(
        c_inc["candidate_id"],
        CandidateApproveRequest(
            substantive_review_confirmed=True,
            review_notes="Confirmed revised 3 lakh cap from gazette.",
        ),
        reviewer,
        candidate_col=env["cand"],
        version_col=env["ver"],
        registry_col=env["reg"],
        snapshot_col=env["snap"],
        extraction_col=env["ext"],
        schemes_col=env["sch"],
        free_benefits_col=env["fb"],
        audit_col=env["aud"],
    )
    sch_after = env["sch"].find_one({"scheme_id": "sch_rev_req"})
    assert sch_after["eligibility"]["income_limit"] == 300000.0
    assert sch_after["eligibility"]["income_unit"] == "per_annum"
    assert sch_after["verification"]["status"] == "REVIEW_REQUIRED"  # Verification status stayed independent!
    assert sch_after["custom_curated_note"] == "MUST_NOT_BE_LOST"
    assert out_inc["version"]["version_number"] == 1

    # 2. Lifecycle transition cascades legacy=True, active=False, recommendation_enabled=False
    c_lc = _seed_candidate_bundle(
        env,
        scheme_id="sch_rev_req",
        change_type="lifecycle_status",
        field_path="status.lifecycle_status",
        prev_doc_val="active",
        curr_doc_val="superseded",
        approved_record_val="active",
        fetched_at="2026-12-11T11:00:00+00:00",
    )
    out_lc = candidate_review.approve_candidate(
        c_lc["candidate_id"],
        CandidateApproveRequest(
            substantive_review_confirmed=True,
            review_notes="Superseded by sch_successor per Gazette notification.",
            superseded_by="sch_successor",
            closed_date="2026-12-01",
            transition_note="Transitioned to successor scheme.",
        ),
        reviewer,
        candidate_col=env["cand"],
        version_col=env["ver"],
        registry_col=env["reg"],
        snapshot_col=env["snap"],
        extraction_col=env["ext"],
        schemes_col=env["sch"],
        free_benefits_col=env["fb"],
        audit_col=env["aud"],
    )
    sch_lc = env["sch"].find_one({"scheme_id": "sch_rev_req"})
    assert sch_lc["status"]["lifecycle_status"] == "superseded"
    assert sch_lc["status"]["legacy"] is True
    assert sch_lc["status"]["active"] is False
    assert sch_lc["status"]["recommendation_enabled"] is False
    assert sch_lc["recommendation"]["recommendable"] is False
    assert sch_lc["status"]["superseded_by"] == "sch_successor"
    assert out_lc["version"]["version_number"] == 2

    # 3. Free Benefit deadline + required documents updates
    c_fb_dl = _seed_candidate_bundle(
        env,
        source_id="src_fb_portal",
        target_entity_type="free_benefit",
        scheme_id="FB-2C-01",
        change_type="deadline_date",
        field_path="status.deadline_date",
        prev_doc_val="2026-12-31",
        curr_doc_val="31/03/2027",
        approved_record_val="2026-12-31",
    )
    out_fb = candidate_review.approve_candidate(
        c_fb_dl["candidate_id"],
        CandidateApproveRequest(substantive_review_confirmed=True, review_notes="Extension circular verified."),
        reviewer,
        candidate_col=env["cand"],
        version_col=env["ver"],
        registry_col=env["reg"],
        snapshot_col=env["snap"],
        extraction_col=env["ext"],
        schemes_col=env["sch"],
        free_benefits_col=env["fb"],
        audit_col=env["aud"],
    )
    fb_after = env["fb"].find_one({"benefit_id": "FB-2C-01"})
    assert fb_after["last_date"] == "2027-03-31"
    assert fb_after["custom_benefit_meta"] == "KEEP_INTACT"
    assert out_fb["version"]["target_entity_type"] == "free_benefit"


# ---------------------------------------------------------------------------
# 4. Reject, Supersede, Stale Protection, Duplicate & Concurrency Safety
# ---------------------------------------------------------------------------

def test_stale_newer_snapshot_duplicate_concurrent_reject_and_supersede(tmp_path):
    env = _make_stage2c_env(tmp_path)
    _seed_scheme(env, scheme_id="sch_conc_01", amount="Rs. 6,000/year")
    _seed_scheme(env, scheme_id="sch_stale_01", amount="Rs. 6,000/year")
    reviewer = ReviewerContext(reviewer_id="rev_conc_01")

    # Concurrent reviewers racing on identical candidate: strictly 1 succeeds, 1 gets 409 Conflict
    c_race = _seed_candidate_bundle(env, scheme_id="sch_conc_01")
    results: List[str] = []
    lock = threading.Lock()

    def _worker():
        try:
            candidate_review.approve_candidate(
                c_race["candidate_id"],
                CandidateApproveRequest(
                    substantive_review_confirmed=True,
                    review_notes="Concurrent race approval test",
                    approved_value="Rs. 9,000/year",
                ),
                reviewer,
                candidate_col=env["cand"],
                version_col=env["ver"],
                registry_col=env["reg"],
                snapshot_col=env["snap"],
                extraction_col=env["ext"],
                schemes_col=env["sch"],
                free_benefits_col=env["fb"],
                audit_col=env["aud"],
            )
            with lock:
                results.append("approved")
        except candidate_review.CandidateConflictError:
            with lock:
                results.append("conflict")

    t1 = threading.Thread(target=_worker)
    t2 = threading.Thread(target=_worker)
    t1.start()
    t2.start()
    t1.join()
    t2.join()
    assert sorted(results) == ["approved", "conflict"]
    assert env["ver"].count_documents({"candidate_id": c_race["candidate_id"]}) == 1

    # Duplicate sequential approval attempt fails with 409 Conflict
    with pytest.raises(candidate_review.CandidateConflictError):
        candidate_review.approve_candidate(
            c_race["candidate_id"],
            CandidateApproveRequest(substantive_review_confirmed=True, review_notes="Duplicate call"),
            reviewer,
            candidate_col=env["cand"],
            version_col=env["ver"],
            registry_col=env["reg"],
            snapshot_col=env["snap"],
            extraction_col=env["ext"],
            schemes_col=env["sch"],
            free_benefits_col=env["fb"],
            audit_col=env["aud"],
        )

    # Stale candidate vs manual catalog edit -> 409 Conflict, then cleanly supersede
    c_stale = _seed_candidate_bundle(env, scheme_id="sch_stale_01")
    env["sch"].update_one({"scheme_id": "sch_stale_01"}, {"$set": {"benefits.amount": "Rs. 7,500/year"}})
    with pytest.raises(candidate_review.CandidateConflictError, match="Stale candidate"):
        candidate_review.approve_candidate(
            c_stale["candidate_id"],
            CandidateApproveRequest(substantive_review_confirmed=True, review_notes="Attempting stale apply"),
            reviewer,
            candidate_col=env["cand"],
            version_col=env["ver"],
            registry_col=env["reg"],
            snapshot_col=env["snap"],
            extraction_col=env["ext"],
            schemes_col=env["sch"],
            free_benefits_col=env["fb"],
            audit_col=env["aud"],
        )
    sup = candidate_review.supersede_candidate(
        c_stale["candidate_id"],
        CandidateSupersedeRequest(review_notes="Superseded by manual admin update."),
        reviewer,
        candidate_col=env["cand"],
        audit_col=env["aud"],
    )
    assert sup["approval_status"] == "superseded"
    assert env["sch"].find_one({"scheme_id": "sch_stale_01"})["benefits"]["amount"] == "Rs. 7,500/year"

    # Newer snapshot blocks older pending candidate cleanly until rejected
    c_old = _seed_candidate_bundle(
        env,
        source_id="src_newer_test",
        scheme_id="sch_stale_01",
        approved_record_val="Rs. 7,500/year",
        fetched_at="2026-12-10T10:00:00+00:00",
    )
    _seed_candidate_bundle(
        env,
        source_id="src_newer_test",
        scheme_id="sch_stale_01",
        approved_record_val="Rs. 7,500/year",
        curr_doc_val="Rs. 10,000",
        fetched_at="2026-12-11T10:00:00+00:00",
    )
    with pytest.raises(candidate_review.CandidateConflictError, match="Newer source snapshot"):
        candidate_review.approve_candidate(
            c_old["candidate_id"],
            CandidateApproveRequest(substantive_review_confirmed=True, review_notes="Applying outdated snapshot"),
            reviewer,
            candidate_col=env["cand"],
            version_col=env["ver"],
            registry_col=env["reg"],
            snapshot_col=env["snap"],
            extraction_col=env["ext"],
            schemes_col=env["sch"],
            free_benefits_col=env["fb"],
            audit_col=env["aud"],
        )
    rej = candidate_review.reject_candidate(
        c_old["candidate_id"],
        CandidateRejectRequest(review_notes="Rejected superseded older snapshot."),
        reviewer,
        candidate_col=env["cand"],
        audit_col=env["aud"],
    )
    assert rej["approval_status"] == "rejected"
    assert env["sch"].find_one({"scheme_id": "sch_stale_01"})["benefits"]["amount"] == "Rs. 7,500/year"


# ---------------------------------------------------------------------------
# 5. MongoDB Transaction Enforcement, Audit Failure Rollback & Public Isolation
# ---------------------------------------------------------------------------

def test_mongo_transaction_requirements_audit_rollback_and_public_isolation(tmp_path, monkeypatch):
    env = _make_stage2c_env(tmp_path)
    _seed_scheme(env, scheme_id="sch_tx_01", amount="Rs. 6,000/year")
    c_tx = _seed_candidate_bundle(env, scheme_id="sch_tx_01", curr_doc_val="Rs. 12,000/year")
    reviewer = ReviewerContext(reviewer_id="rev_tx_01")

    # A. Public API isolation check: pending candidate value MUST NOT appear in /api/schemes
    _patch_app_db(monkeypatch, env)
    pub_client = TestClient(app)
    pub_res = pub_client.get("/api/schemes/sch_tx_01")
    assert pub_res.status_code == 200
    assert pub_res.json()["benefits"]["amount"] == "Rs. 6,000/year"
    monkeypatch.undo()

    # B. Standalone MongoDB (hello returns no setName / isdbgrid) FAILS CLOSED
    class _StandaloneClient:
        class _Admin:
            def command(self, _cmd):
                return {"ok": 1}  # standalone mongod
        admin = _Admin()

    monkeypatch.setattr(candidate_review, "is_mongodb_active", lambda: True)
    monkeypatch.setattr(candidate_review, "is_candidate_updates_unique_index_ready", lambda: True)
    monkeypatch.setattr(candidate_review, "is_scheme_versions_unique_index_ready", lambda: True)

    with pytest.raises(candidate_review.TransactionUnavailableError, match="standalone"):
        candidate_review.approve_candidate(
            c_tx["candidate_id"],
            CandidateApproveRequest(substantive_review_confirmed=True, review_notes="Should fail closed on standalone"),
            reviewer,
            candidate_col=env["cand"],
            version_col=env["ver"],
            registry_col=env["reg"],
            snapshot_col=env["snap"],
            extraction_col=env["ext"],
            schemes_col=env["sch"],
            free_benefits_col=env["fb"],
            audit_col=env["aud"],
            mongo_client=_StandaloneClient(),
        )
    assert env["cand"].find_one({"candidate_id": c_tx["candidate_id"]})["approval_status"] == "pending_review"
    assert env["sch"].find_one({"scheme_id": "sch_tx_01"})["benefits"]["amount"] == "Rs. 6,000/year"
    monkeypatch.undo()

    # C. Replica-set mocked MongoDB client invokes real start_session + start_transaction + commit
    tx_events: List[str] = []

    class _MockSession:
        def __enter__(self):
            tx_events.append("enter_session")
            return self

        def __exit__(self, *_a):
            tx_events.append("exit_session")

        class _Tx:
            def __enter__(self):
                tx_events.append("start_tx")
                return self

            def __exit__(self, exc_type, *_a):
                tx_events.append("abort_tx" if exc_type else "commit_tx")

        def start_transaction(self):
            return self._Tx()

    class _ReplicaClient:
        class _Admin:
            def command(self, _cmd):
                return {"ok": 1, "setName": "atlas-rs0"}

        admin = _Admin()

        def start_session(self):
            return _MockSession()

    class _SessionCompatCol:
        """Wraps InMemoryMongoCollection to verify session kwarg forwarding during mocked transaction tests."""

        def __init__(self, inner: InMemoryMongoCollection):
            self._inner = inner

        def find(self, *args, **kwargs):
            kwargs.pop("session", None)
            return self._inner.find(*args, **kwargs)

        def find_one(self, *args, **kwargs):
            kwargs.pop("session", None)
            return self._inner.find_one(*args, **kwargs)

        def find_one_and_update(self, *args, **kwargs):
            assert kwargs.pop("session", None) is not None
            return self._inner.find_one_and_update(*args, **kwargs)

        def insert_one(self, *args, **kwargs):
            assert kwargs.pop("session", None) is not None
            return self._inner.insert_one(*args, **kwargs)

        def update_one(self, *args, **kwargs):
            assert kwargs.pop("session", None) is not None
            return self._inner.update_one(*args, **kwargs)

    c_rs = _seed_candidate_bundle(env, scheme_id="sch_tx_01", curr_doc_val="Rs. 11,000/year")
    rs_res = candidate_review.approve_candidate(
        c_rs["candidate_id"],
        CandidateApproveRequest(substantive_review_confirmed=True, review_notes="Replica set tx verification."),
        reviewer,
        candidate_col=_SessionCompatCol(env["cand"]),
        version_col=_SessionCompatCol(env["ver"]),
        registry_col=env["reg"],
        snapshot_col=env["snap"],
        extraction_col=env["ext"],
        schemes_col=_SessionCompatCol(env["sch"]),
        free_benefits_col=env["fb"],
        audit_col=_SessionCompatCol(env["aud"]),
        mongo_client=_ReplicaClient(),
    )
    assert "commit_tx" in tx_events
    assert rs_res["candidate"]["approval_status"] == "approved"
    assert rs_res["candidate"]["application_status"] == "applied"

    # D. Audit failure aborts/rolls back catalog & version cleanly, never leaving approved status
    _seed_scheme(env, scheme_id="sch_aud_fail", amount="Rs. 5,000/year")
    c_aud = _seed_candidate_bundle(
        env,
        scheme_id="sch_aud_fail",
        curr_doc_val="Rs. 9,500/year",
        approved_record_val="Rs. 5,000/year",
    )

    class _FailingAudit(InMemoryMongoCollection):
        def insert_one(self, _doc):
            raise RuntimeError("Audit DB unreachable")

    with pytest.raises(RuntimeError, match="Audit DB unreachable"):
        candidate_review.approve_candidate(
            c_aud["candidate_id"],
            CandidateApproveRequest(substantive_review_confirmed=True, review_notes="Audit rollback check"),
            reviewer,
            candidate_col=env["cand"],
            version_col=env["ver"],
            registry_col=env["reg"],
            snapshot_col=env["snap"],
            extraction_col=env["ext"],
            schemes_col=env["sch"],
            free_benefits_col=env["fb"],
            audit_col=_FailingAudit(tmp_path / "fail_aud.json", primary_key="audit_id"),
        )
    # Hard invariant: approval_status never became approved, catalog & version rolled back!
    c_after_fail = env["cand"].find_one({"candidate_id": c_aud["candidate_id"]})
    assert c_after_fail["approval_status"] == "pending_review"
    assert c_after_fail["application_status"] == "application_failed_requires_recovery"
    assert env["sch"].find_one({"scheme_id": "sch_aud_fail"})["benefits"]["amount"] == "Rs. 5,000/year"
    assert env["ver"].count_documents({"candidate_id": c_aud["candidate_id"]}) == 0
