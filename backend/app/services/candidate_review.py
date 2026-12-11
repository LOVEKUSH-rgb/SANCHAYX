"""Controlled Human Review, Versioning & Transaction-Safe Approval Service for Stage 2C."""

import copy
import re
import uuid
from typing import Any, Dict, List, Optional, Tuple

from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError

from app.database import (
    InMemoryMongoCollection,
    get_audit_logs_collection,
    get_candidate_updates_collection,
    get_candidate_updates_unique_index_error,
    get_extracted_documents_collection,
    get_free_benefits_collection,
    get_mongo_client,
    get_scheme_versions_collection,
    get_scheme_versions_unique_index_error,
    get_schemes_collection,
    get_source_registry_collection,
    get_source_snapshots_collection,
    is_candidate_updates_unique_index_ready,
    is_mongodb_active,
    is_scheme_versions_unique_index_ready,
    supports_mongo_transactions,
)
from app.schemas_intelligence import (
    CandidateApproveRequest,
    CandidateRejectRequest,
    CandidateRequestEvidenceRequest,
    CandidateSupersedeRequest,
    EvidenceSpan,
    ReviewerContext,
    SchemeVersion,
)
from app.services.candidate_generator import (
    _canonical_json,
    _lookup_approved_target,
    _read_approved_field_value,
)
from app.services.evidence_validator import (
    SUPPORTED_CATALOG_FIELD_MAP,
    normalize_and_validate_candidate_value,
    validate_candidate_provenance,
)
from app.services.scheme_verifier import validate_scheme_structure, verify_scheme_compliance
from app.services.serialization import sanitize_mongo_doc, sanitize_mongo_value
from app.services.source_registry import (
    AuditPersistenceError,
    _build_audit_entry,
    record_audit_event,
    utc_now_iso,
)


class CandidateReviewError(RuntimeError):
    """Base error for Stage 2C candidate review operations with mapped HTTP status."""

    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.status_code = status_code


class CandidateNotFoundError(CandidateReviewError):
    def __init__(self, message: str):
        super().__init__(message, status_code=404)


class CandidateConflictError(CandidateReviewError):
    def __init__(self, message: str):
        super().__init__(message, status_code=409)


class TransactionUnavailableError(CandidateReviewError):
    def __init__(self, message: str):
        super().__init__(message, status_code=503)


def _assert_review_notes_valid(notes: str) -> str:
    clean = (notes or "").strip()
    if len(clean) < 5:
        raise CandidateReviewError("Meaningful review_notes (>= 5 characters) are required.", status_code=422)
    return clean


def _assert_stage2c_indexes_ready(*, cand_col=None, version_col=None) -> None:
    if not is_mongodb_active():
        return
    c_col = cand_col if cand_col is not None else get_candidate_updates_collection()
    v_col = version_col if version_col is not None else get_scheme_versions_collection()
    if not isinstance(c_col, InMemoryMongoCollection) and not is_candidate_updates_unique_index_ready():
        raise CandidateReviewError(
            get_candidate_updates_unique_index_error() or "MongoDB unique indexes on candidate_updates are not ready.",
            status_code=503,
        )
    if not isinstance(v_col, InMemoryMongoCollection) and not is_scheme_versions_unique_index_ready():
        raise CandidateReviewError(
            get_scheme_versions_unique_index_error() or "MongoDB unique index on scheme_versions is not ready.",
            status_code=503,
        )


def _resolve_transaction_client(*, cand_col, version_col, target_col, audit_col, explicit_client=None):
    """
    Determine whether real MongoDB multi-document transactions are available.
    Returns (client, is_in_memory_mode, error_reason).
    Real MongoDB standalone clusters return (None, False, reason) so catalog mutations fail closed.
    """
    cols = (cand_col, version_col, target_col, audit_col)
    if explicit_client is None and all(isinstance(c, InMemoryMongoCollection) for c in cols) and not is_mongodb_active():
        return None, True, None

    eff_client = explicit_client or get_mongo_client()
    if eff_client is None:
        dbs = {getattr(c, "database", None) for c in cols if getattr(c, "database", None) is not None}
        if len(dbs) == 1:
            eff_client = getattr(next(iter(dbs)), "client", None)

    if eff_client is None:
        return None, False, (
            "Catalog-mutating approval requires a connected MongoDB replica set or Atlas cluster "
            "supporting multi-document ACID transactions."
        )

    # Check actual topology information when real MongoDB or topology-aware mock client is used
    ok, reason = _check_client_topology_transactions(eff_client)
    if not ok:
        return None, False, reason
    return eff_client, False, None


def _check_client_topology_transactions(client: Any) -> Tuple[bool, Optional[str]]:
    if hasattr(client, "admin"):
        try:
            info = client.admin.command("hello")
        except Exception:
            try:
                info = client.admin.command("ismaster")
            except Exception as exc:
                return False, f"Failed verifying MongoDB transaction capability: {exc}"
        if isinstance(info, dict) and (bool(info.get("setName")) or info.get("msg") == "isdbgrid"):
            return True, None
        return (
            False,
            "Catalog-mutating candidate approval failed closed: MongoDB deployment is standalone "
            "and lacks multi-document ACID transaction support (replica set or mongos required).",
        )
    return supports_mongo_transactions(client)


def list_candidates_queue(
    *,
    approval_status: Optional[str] = None,
    review_substatus: Optional[str] = None,
    application_status: Optional[str] = None,
    risk_level: Optional[str] = None,
    change_type: Optional[str] = None,
    target_entity_type: Optional[str] = None,
    source_id: Optional[str] = None,
    scheme_id: Optional[str] = None,
    page: int = 1,
    limit: int = 25,
    candidate_col=None,
) -> Dict[str, Any]:
    col = candidate_col if candidate_col is not None else get_candidate_updates_collection()
    query: Dict[str, Any] = {}
    if approval_status and approval_status.lower() != "all":
        query["approval_status"] = approval_status
    if review_substatus and review_substatus.lower() != "all":
        query["review_substatus"] = review_substatus
    if application_status and application_status.lower() != "all":
        query["application_status"] = application_status
    if risk_level and risk_level.lower() != "all":
        query["risk_level"] = risk_level
    if change_type and change_type.lower() != "all":
        query["change_type"] = change_type
    if target_entity_type and target_entity_type.lower() != "all":
        query["target_entity_type"] = target_entity_type
    if source_id:
        query["source_id"] = source_id
    if scheme_id:
        query["scheme_id"] = scheme_id

    docs = [sanitize_mongo_doc(d) for d in col.find(query)]
    docs.sort(key=lambda d: (str(d.get("created_at") or ""), str(d.get("candidate_id") or "")), reverse=True)
    total = len(docs)
    safe_limit = max(1, min(limit, 200))
    safe_page = max(1, page)
    start = (safe_page - 1) * safe_limit
    items = docs[start : start + safe_limit]
    total_pages = max(1, (total + safe_limit - 1) // safe_limit)
    return {
        "items": items,
        "total": total,
        "page": safe_page,
        "limit": safe_limit,
        "total_pages": total_pages,
    }


def get_candidate_detail(
    candidate_id: str,
    *,
    candidate_col=None,
    registry_col=None,
    snapshot_col=None,
    extraction_col=None,
    schemes_col=None,
    free_benefits_col=None,
    version_col=None,
    audit_col=None,
) -> Dict[str, Any]:
    eff_cand = candidate_col if candidate_col is not None else get_candidate_updates_collection()
    eff_reg = registry_col if registry_col is not None else get_source_registry_collection()
    eff_snap = snapshot_col if snapshot_col is not None else get_source_snapshots_collection()
    eff_ext = extraction_col if extraction_col is not None else get_extracted_documents_collection()
    eff_sch = schemes_col if schemes_col is not None else get_schemes_collection()
    eff_fb = free_benefits_col if free_benefits_col is not None else get_free_benefits_collection()
    eff_ver = version_col if version_col is not None else get_scheme_versions_collection()
    eff_aud = audit_col if audit_col is not None else get_audit_logs_collection()

    raw = eff_cand.find_one({"candidate_id": candidate_id})
    if not raw:
        raise CandidateNotFoundError(f"Candidate '{candidate_id}' not found.")
    cand = sanitize_mongo_doc(raw)

    source_doc = eff_reg.find_one({"source_id": cand.get("source_id")})
    snap_doc = eff_snap.find_one({"snapshot_id": cand.get("current_snapshot_id")})
    ext_doc = eff_ext.find_one({"extraction_id": cand.get("extraction_id")})

    target_type = str(cand.get("target_entity_type") or "portal_source")
    scheme_id = cand.get("scheme_id")
    live_record = None
    live_field_val = None
    if target_type in ("scheme", "free_benefit") and scheme_id:
        found_type, resolved = _lookup_approved_target(
            str(scheme_id),
            schemes_col=eff_sch,
            free_benefits_col=eff_fb,
        )
        if resolved and found_type == target_type:
            live_record = resolved
            live_field_val = _read_approved_field_value(target_type, live_record, str(cand.get("field_path") or ""))

    validation = validate_candidate_provenance(
        cand,
        registry_col=eff_reg,
        snapshot_col=eff_snap,
        extraction_col=eff_ext,
        candidate_col=eff_cand,
        schemes_col=eff_sch,
        free_benefits_col=eff_fb,
    )

    ver_query: Dict[str, Any] = {"candidate_id": candidate_id}
    if scheme_id:
        ver_query = {"$or": [{"candidate_id": candidate_id}, {"scheme_id": scheme_id}]}
    versions = [sanitize_mongo_doc(v) for v in eff_ver.find(ver_query)]
    versions.sort(key=lambda v: (int(v.get("version_number") or 0), str(v.get("created_at") or "")), reverse=True)

    aud_ids = [candidate_id] + ([str(scheme_id)] if scheme_id else [])
    audits = [sanitize_mongo_doc(a) for a in eff_aud.find({"target_id": {"$in": aud_ids}})]
    audits.sort(key=lambda a: str(a.get("timestamp") or ""), reverse=True)

    ext_summary = None
    if ext_doc:
        ext_clean = sanitize_mongo_doc(ext_doc)
        ext_summary = {
            "extraction_id": ext_clean.get("extraction_id"),
            "snapshot_id": ext_clean.get("snapshot_id"),
            "extraction_status": ext_clean.get("extraction_status"),
            "title": ext_clean.get("title"),
            "needs_ocr_review": ext_clean.get("needs_ocr_review"),
            "detected_scripts": ext_clean.get("detected_scripts"),
            "text_truncated": ext_clean.get("text_truncated"),
            "signals_truncated": ext_clean.get("signals_truncated"),
            "truncation_reason": ext_clean.get("truncation_reason"),
            "sections": (ext_clean.get("sections") or [])[:12],
            "discovered_links": (ext_clean.get("discovered_links") or [])[:20],
        }

    return {
        "candidate": cand,
        "source": sanitize_mongo_doc(source_doc) if source_doc else None,
        "snapshot": sanitize_mongo_doc(snap_doc) if snap_doc else None,
        "extraction": ext_summary,
        "live_catalog_record": live_record,
        "live_catalog_field_value": sanitize_mongo_value(live_field_val),
        "validation": validation,
        "versions": versions[:25],
        "audit_logs": audits[:50],
    }


def validate_candidate_evidence_action(
    candidate_id: str,
    reviewer: ReviewerContext,
    *,
    candidate_col=None,
    registry_col=None,
    snapshot_col=None,
    extraction_col=None,
    schemes_col=None,
    free_benefits_col=None,
    audit_col=None,
) -> Dict[str, Any]:
    eff_cand = candidate_col if candidate_col is not None else get_candidate_updates_collection()
    eff_aud = audit_col if audit_col is not None else get_audit_logs_collection()
    raw = eff_cand.find_one({"candidate_id": candidate_id})
    if not raw:
        raise CandidateNotFoundError(f"Candidate '{candidate_id}' not found.")
    cand = sanitize_mongo_doc(raw)

    validation = validate_candidate_provenance(
        cand,
        registry_col=registry_col,
        snapshot_col=snapshot_col,
        extraction_col=extraction_col,
        candidate_col=eff_cand,
        schemes_col=schemes_col,
        free_benefits_col=free_benefits_col,
    )

    prev_stage = cand.get("pipeline_stage")
    prev_val = cand.get("evidence_validation")
    is_pending = cand.get("approval_status") == "pending_review"
    next_stage = (
        "evidence_validated"
        if is_pending and prev_stage == "candidate_generated"
        else prev_stage
    )
    if is_pending:
        eff_cand.update_one(
            {"candidate_id": candidate_id, "approval_status": "pending_review"},
            {"$set": {"evidence_validation": validation, "pipeline_stage": next_stage}},
            upsert=False,
        )
    try:
        record_audit_event(
            action="candidate_evidence_validated",
            target_type="candidate_update",
            target_id=candidate_id,
            actor_type="admin_api",
            change_summary={
                "reviewed_by": reviewer.reviewer_id,
                "auth_method": reviewer.auth_method,
                "operator_label": reviewer.operator_label,
                "technical_provenance_valid": validation["technical_provenance_valid"],
                "catalog_mutation_allowed": validation["catalog_mutation_allowed"],
                "blocking_issues": validation["blocking_issues"],
            },
            audit_col=eff_aud,
        )
    except Exception as exc:
        if is_pending:
            eff_cand.update_one(
                {"candidate_id": candidate_id},
                {"$set": {"evidence_validation": prev_val, "pipeline_stage": prev_stage}},
                upsert=False,
            )
        raise AuditPersistenceError(f"Audit persistence failed during evidence validation: {exc}") from exc

    updated = eff_cand.find_one({"candidate_id": candidate_id})
    return {"candidate": sanitize_mongo_doc(updated), "validation": validation}


def _transition_pending_without_catalog_mutation(
    *,
    candidate_id: str,
    reviewer: ReviewerContext,
    expected_review_version: Optional[int],
    updates: Dict[str, Any],
    audit_action: str,
    audit_summary: Dict[str, Any],
    candidate_col=None,
    audit_col=None,
) -> Dict[str, Any]:
    eff_cand = candidate_col if candidate_col is not None else get_candidate_updates_collection()
    eff_aud = audit_col if audit_col is not None else get_audit_logs_collection()

    existing_raw = eff_cand.find_one({"candidate_id": candidate_id})
    if not existing_raw:
        raise CandidateNotFoundError(f"Candidate '{candidate_id}' not found.")
    existing = sanitize_mongo_doc(existing_raw)

    if existing.get("approval_status") != "pending_review":
        raise CandidateConflictError(
            f"Candidate '{candidate_id}' cannot be modified because approval_status is '{existing.get('approval_status')}'."
        )
    if existing.get("application_status") in {"applying", "application_failed_requires_recovery"}:
        raise CandidateConflictError(
            f"Candidate '{candidate_id}' has application_status='{existing.get('application_status')}'."
        )
    cur_ver = int(existing.get("review_version") or 0)
    if expected_review_version is not None and cur_ver != expected_review_version:
        raise CandidateConflictError(
            f"Concurrent update conflict on '{candidate_id}': expected review_version={expected_review_version}, found {cur_ver}."
        )

    claim_filter: Dict[str, Any] = {
        "candidate_id": candidate_id,
        "approval_status": "pending_review",
        "application_status": {"$nin": ["applying", "application_failed_requires_recovery"]},
    }
    if expected_review_version is not None:
        claim_filter["review_version"] = expected_review_version

    claimed = eff_cand.find_one_and_update(
        claim_filter,
        {"$set": updates, "$inc": {"review_version": 1}},
        upsert=False,
        return_document=ReturnDocument.AFTER,
    )
    if not claimed:
        raise CandidateConflictError(f"Candidate '{candidate_id}' was modified concurrently by another reviewer.")

    try:
        record_audit_event(
            action=audit_action,
            target_type="candidate_update",
            target_id=candidate_id,
            actor_type="admin_api",
            change_summary={
                "reviewed_by": reviewer.reviewer_id,
                "auth_method": reviewer.auth_method,
                "operator_label": reviewer.operator_label,
                **audit_summary,
            },
            audit_col=eff_aud,
        )
    except Exception as exc:
        # Roll back pending transition if audit log persistence fails
        restore = {k: existing.get(k) for k in updates.keys()}
        restore["review_version"] = cur_ver
        try:
            eff_cand.update_one({"candidate_id": candidate_id}, {"$set": restore}, upsert=False)
        except Exception:
            pass
        raise AuditPersistenceError(f"Audit persistence failed for '{candidate_id}': {exc}") from exc

    return sanitize_mongo_doc(claimed)


def request_more_evidence(
    candidate_id: str,
    payload: CandidateRequestEvidenceRequest,
    reviewer: ReviewerContext,
    *,
    candidate_col=None,
    audit_col=None,
) -> Dict[str, Any]:
    notes = _assert_review_notes_valid(payload.review_notes)
    now_iso = utc_now_iso()
    updates = {
        "approval_status": "pending_review",
        "review_substatus": "needs_more_evidence",
        "reviewed_by": reviewer.reviewer_id,
        "reviewer_auth_method": reviewer.auth_method,
        "operator_label": reviewer.operator_label,
        "reviewed_at": now_iso,
        "review_notes": notes,
        "requested_evidence_hint": payload.requested_evidence_hint.strip() if payload.requested_evidence_hint else None,
    }
    return _transition_pending_without_catalog_mutation(
        candidate_id=candidate_id,
        reviewer=reviewer,
        expected_review_version=payload.expected_review_version,
        updates=updates,
        audit_action="candidate_more_evidence_requested",
        audit_summary={
            "review_substatus": "needs_more_evidence",
            "review_notes": notes,
            "requested_evidence_hint": updates["requested_evidence_hint"],
        },
        candidate_col=candidate_col,
        audit_col=audit_col,
    )


def reject_candidate(
    candidate_id: str,
    payload: CandidateRejectRequest,
    reviewer: ReviewerContext,
    *,
    candidate_col=None,
    audit_col=None,
) -> Dict[str, Any]:
    notes = _assert_review_notes_valid(payload.review_notes)
    now_iso = utc_now_iso()
    updates = {
        "approval_status": "rejected",
        "pipeline_stage": "rejected",
        "application_status": "not_applicable",
        "reviewed_by": reviewer.reviewer_id,
        "reviewer_auth_method": reviewer.auth_method,
        "operator_label": reviewer.operator_label,
        "reviewed_at": now_iso,
        "review_notes": notes,
    }
    return _transition_pending_without_catalog_mutation(
        candidate_id=candidate_id,
        reviewer=reviewer,
        expected_review_version=payload.expected_review_version,
        updates=updates,
        audit_action="candidate_rejected",
        audit_summary={"approval_status": "rejected", "review_notes": notes},
        candidate_col=candidate_col,
        audit_col=audit_col,
    )


def supersede_candidate(
    candidate_id: str,
    payload: CandidateSupersedeRequest,
    reviewer: ReviewerContext,
    *,
    candidate_col=None,
    audit_col=None,
) -> Dict[str, Any]:
    notes = _assert_review_notes_valid(payload.review_notes)
    now_iso = utc_now_iso()
    updates = {
        "approval_status": "superseded",
        "pipeline_stage": "superseded",
        "application_status": "not_applicable",
        "superseded_by_candidate_id": payload.superseded_by_candidate_id,
        "reviewed_by": reviewer.reviewer_id,
        "reviewer_auth_method": reviewer.auth_method,
        "operator_label": reviewer.operator_label,
        "reviewed_at": now_iso,
        "review_notes": notes,
    }
    return _transition_pending_without_catalog_mutation(
        candidate_id=candidate_id,
        reviewer=reviewer,
        expected_review_version=payload.expected_review_version,
        updates=updates,
        audit_action="candidate_superseded",
        audit_summary={
            "approval_status": "superseded",
            "superseded_by_candidate_id": payload.superseded_by_candidate_id,
            "review_notes": notes,
        },
        candidate_col=candidate_col,
        audit_col=audit_col,
    )


def _build_surgical_catalog_patch(
    *,
    target_entity_type: str,
    target_doc: Dict[str, Any],
    change_type: str,
    field_path: str,
    normalized_value: Any,
    payload: CandidateApproveRequest,
    candidate_id: str,
    version_id: str,
    now_iso: str,
    schemes_col=None,
) -> Tuple[Dict[str, Any], Dict[str, Any], Dict[str, Any]]:
    """
    Build allowlisted surgical $set fields AND the full updated snapshot for SchemeVersion archival.
    Returns (catalog_query, set_patch, updated_full_record).
    Never overwrites unrelated metadata or upgrades scheme verification.status automatically.
    """
    adapter_kind = SUPPORTED_CATALOG_FIELD_MAP.get((change_type, field_path))
    if not adapter_kind:
        raise CandidateReviewError(
            f"Unsupported catalog mutation mapping for change_type='{change_type}', field_path='{field_path}'.",
            status_code=422,
        )

    prev_doc = sanitize_mongo_doc(target_doc)
    updated_doc = copy.deepcopy(prev_doc)
    patch: Dict[str, Any] = {}

    if target_entity_type == "scheme":
        scheme_id = str(prev_doc.get("scheme_id") or prev_doc.get("id"))
        prev_ver = copy.deepcopy(prev_doc.get("verification") if isinstance(prev_doc.get("verification"), dict) else {})
        prev_ver_status = prev_ver.get("status")
        prev_ver_legacy = prev_doc.get("verification_status")

        if adapter_kind == "benefit_amount":
            updated_doc.setdefault("benefits", {})["amount"] = normalized_value
            patch["benefits.amount"] = normalized_value
        elif adapter_kind == "eligibility_age":
            updated_doc.setdefault("eligibility", {})["min_age"] = normalized_value["min_age"]
            updated_doc.setdefault("eligibility", {})["max_age"] = normalized_value["max_age"]
            patch["eligibility.min_age"] = normalized_value["min_age"]
            patch["eligibility.max_age"] = normalized_value["max_age"]
        elif adapter_kind == "eligibility_income":
            updated_doc.setdefault("eligibility", {})["income_limit"] = normalized_value["income_limit"]
            updated_doc.setdefault("eligibility", {})["income_unit"] = normalized_value["income_unit"]
            patch["eligibility.income_limit"] = normalized_value["income_limit"]
            patch["eligibility.income_unit"] = normalized_value["income_unit"]
        elif adapter_kind == "eligibility_criteria":
            updated_doc.setdefault("eligibility", {})["special_conditions"] = normalized_value
            patch["eligibility.special_conditions"] = normalized_value
        elif adapter_kind == "deadline_date":
            updated_doc.setdefault("status", {})["closed_date"] = normalized_value
            patch["status.closed_date"] = normalized_value
        elif adapter_kind == "required_documents":
            updated_doc["required_documents"] = list(normalized_value)
            patch["required_documents"] = list(normalized_value)
        elif adapter_kind == "application_url":
            updated_doc["application_url"] = normalized_value
            patch["application_url"] = normalized_value
        elif adapter_kind == "description_or_rules":
            updated_doc.setdefault("benefits", {})["summary"] = normalized_value
            patch["benefits.summary"] = normalized_value
        elif adapter_kind == "lifecycle_status":
            st = updated_doc.setdefault("status", {})
            rec = updated_doc.setdefault("recommendation", {})
            st["lifecycle_status"] = normalized_value
            if payload.superseded_by is not None:
                sup_id = payload.superseded_by.strip()
                if sup_id == scheme_id:
                    raise CandidateReviewError("superseded_by cannot reference the scheme itself.", status_code=422)
                if sup_id and schemes_col is not None:
                    sup_doc = schemes_col.find_one({"$or": [{"scheme_id": sup_id}, {"id": sup_id}]})
                    if not sup_doc:
                        raise CandidateReviewError(
                            f"Referenced superseded_by scheme '{sup_id}' does not exist in schemes catalog.",
                            status_code=422,
                        )
                st["superseded_by"] = sup_id or None
            if payload.closed_date is not None:
                st["closed_date"] = payload.closed_date.strip() or None
            if payload.transition_note is not None:
                st["transition_note"] = payload.transition_note.strip() or None

            is_legacy_lc = normalized_value in {"closed_to_new_applicants", "superseded", "discontinued"}
            if is_legacy_lc:
                st["legacy"] = True
                st["active"] = False
                st["recommendation_enabled"] = False
                rec["recommendable"] = False
            elif normalized_value == "active":
                st["legacy"] = False
                st["active"] = True
                st["recommendation_enabled"] = prev_ver_status != "REVIEW_REQUIRED"
                rec["recommendable"] = prev_ver_status != "REVIEW_REQUIRED"
            elif normalized_value == "review_required":
                st["recommendation_enabled"] = False
                rec["recommendable"] = False

            patch["status"] = copy.deepcopy(st)
            patch["recommendation"] = copy.deepcopy(rec)

        struct_errs = validate_scheme_structure(updated_doc)
        if struct_errs:
            raise CandidateReviewError(
                f"Resulting scheme failed structural validation: {'; '.join(struct_errs)}",
                status_code=422,
            )

        # Validate lifecycle/compliance invariants without allowing verify_scheme_compliance to promote verification.status
        _, _, verified_doc = verify_scheme_compliance(updated_doc)
        if adapter_kind == "lifecycle_status":
            patch["status"] = copy.deepcopy(verified_doc.get("status") or patch["status"])
            patch["recommendation"] = copy.deepcopy(verified_doc.get("recommendation") or patch["recommendation"])
            updated_doc["status"] = copy.deepcopy(patch["status"])
            updated_doc["recommendation"] = copy.deepcopy(patch["recommendation"])

        # Preserve prior catalog verification status unconditionally
        if prev_ver_status is not None:
            updated_doc.setdefault("verification", {})["status"] = prev_ver_status
        if prev_ver_legacy is not None:
            updated_doc["verification_status"] = prev_ver_legacy

        freshness = updated_doc.get("freshness") if isinstance(updated_doc.get("freshness"), dict) else {}
        freshness = {
            **freshness,
            "last_verified_at": now_iso,
            "needs_human_review": False,
            "check_status": "OK",
            "last_candidate_id": candidate_id,
            "last_applied_version_id": version_id,
        }
        updated_doc["freshness"] = freshness
        patch["freshness"] = freshness
        return {"scheme_id": scheme_id}, patch, updated_doc

    if target_entity_type == "free_benefit":
        benefit_id = str(prev_doc.get("benefit_id"))
        if adapter_kind == "benefit_amount":
            updated_doc["benefit"] = normalized_value
            patch["benefit"] = normalized_value
        elif adapter_kind == "eligibility_age":
            updated_doc.setdefault("structured_eligibility", {})["min_age"] = normalized_value["min_age"]
            updated_doc.setdefault("structured_eligibility", {})["max_age"] = normalized_value["max_age"]
            patch["structured_eligibility.min_age"] = normalized_value["min_age"]
            patch["structured_eligibility.max_age"] = normalized_value["max_age"]
        elif adapter_kind == "eligibility_income":
            updated_doc.setdefault("structured_eligibility", {})["max_annual_income"] = normalized_value["income_limit"]
            patch["structured_eligibility.max_annual_income"] = normalized_value["income_limit"]
        elif adapter_kind in ("eligibility_criteria", "description_or_rules"):
            updated_doc["eligibility_text"] = normalized_value
            patch["eligibility_text"] = normalized_value
        elif adapter_kind == "deadline_date":
            updated_doc["last_date"] = normalized_value
            patch["last_date"] = normalized_value
        elif adapter_kind == "required_documents":
            updated_doc["required_documents"] = list(normalized_value)
            patch["required_documents"] = list(normalized_value)
        elif adapter_kind == "application_url":
            updated_doc["application_url"] = normalized_value
            patch["application_url"] = normalized_value
        elif adapter_kind == "lifecycle_status":
            updated_doc["status"] = normalized_value
            patch["status"] = normalized_value
            if payload.transition_note is not None:
                updated_doc["status_note"] = payload.transition_note.strip() or None
                patch["status_note"] = updated_doc["status_note"]

        updated_doc["last_verified"] = now_iso[:10]
        updated_doc["last_candidate_id"] = candidate_id
        updated_doc["last_applied_version_id"] = version_id
        patch["last_verified"] = now_iso[:10]
        patch["last_candidate_id"] = candidate_id
        patch["last_applied_version_id"] = version_id
        return {"benefit_id": benefit_id}, patch, updated_doc

    raise CandidateReviewError(f"Unsupported target_entity_type '{target_entity_type}'.", status_code=422)


def approve_candidate(
    candidate_id: str,
    payload: CandidateApproveRequest,
    reviewer: ReviewerContext,
    *,
    candidate_col=None,
    version_col=None,
    registry_col=None,
    snapshot_col=None,
    extraction_col=None,
    schemes_col=None,
    free_benefits_col=None,
    audit_col=None,
    mongo_client=None,
) -> Dict[str, Any]:
    """
    Controlled human approval of a Stage 2B candidate:
    - Requires substantive_review_confirmed=True and meaningful review_notes.
    - Separates technical provenance validation from human decision.
    - Blocks portal_source candidates from modifying schemes or free_benefits.
    - Requires real MongoDB multi-document transactions for catalog mutations (fails closed on standalone MongoDB).
    - Never sets approval_status='approved' while catalog application or audit logging is unconfirmed.
    """
    notes = _assert_review_notes_valid(payload.review_notes)
    if payload.substantive_review_confirmed is not True:
        raise CandidateReviewError(
            "Explicit human confirmation (substantive_review_confirmed=true) is required before approval.",
            status_code=422,
        )

    eff_cand = candidate_col if candidate_col is not None else get_candidate_updates_collection()
    eff_ver = version_col if version_col is not None else get_scheme_versions_collection()
    eff_reg = registry_col if registry_col is not None else get_source_registry_collection()
    eff_snap = snapshot_col if snapshot_col is not None else get_source_snapshots_collection()
    eff_ext = extraction_col if extraction_col is not None else get_extracted_documents_collection()
    eff_sch = schemes_col if schemes_col is not None else get_schemes_collection()
    eff_fb = free_benefits_col if free_benefits_col is not None else get_free_benefits_collection()
    eff_aud = audit_col if audit_col is not None else get_audit_logs_collection()

    _assert_stage2c_indexes_ready(cand_col=eff_cand, version_col=eff_ver)

    raw = eff_cand.find_one({"candidate_id": candidate_id})
    if not raw:
        raise CandidateNotFoundError(f"Candidate '{candidate_id}' not found.")
    cand = sanitize_mongo_doc(raw)

    if cand.get("approval_status") != "pending_review":
        raise CandidateConflictError(
            f"Candidate '{candidate_id}' cannot be approved because approval_status is '{cand.get('approval_status')}'."
        )
    if cand.get("application_status") in {"applying", "application_failed_requires_recovery"}:
        raise CandidateConflictError(
            f"Candidate '{candidate_id}' is in application_status='{cand.get('application_status')}' and cannot be re-approved."
        )
    cur_ver = int(cand.get("review_version") or 0)
    if payload.expected_review_version is not None and cur_ver != payload.expected_review_version:
        raise CandidateConflictError(
            f"Concurrent review conflict on '{candidate_id}': expected review_version={payload.expected_review_version}, found {cur_ver}."
        )

    target_type = str(cand.get("target_entity_type") or "portal_source")
    field_path = str(cand.get("field_path") or "")
    change_type = str(cand.get("change_type") or "")
    has_override = payload.approved_value is not None

    validation = validate_candidate_provenance(
        cand,
        approved_value_override=payload.approved_value,
        has_value_override=has_override,
        registry_col=eff_reg,
        snapshot_col=eff_snap,
        extraction_col=eff_ext,
        candidate_col=eff_cand,
        schemes_col=eff_sch,
        free_benefits_col=eff_fb,
    )

    if validation["stale_detected"] or validation["newer_snapshot_conflict"]:
        raise CandidateConflictError(
            f"Cannot approve '{candidate_id}': {'; '.join(validation['blocking_issues'])}"
        )

    # Non-catalog portal / observation candidates: acknowledge ONLY when explicitly requested
    is_portal_or_unlinked = target_type == "portal_source" or not cand.get("scheme_id") or (change_type, field_path) not in SUPPORTED_CATALOG_FIELD_MAP
    if is_portal_or_unlinked:
        if not payload.acknowledge_portal_only:
            raise CandidateReviewError(
                "Portal-source or non-catalog candidates cannot modify schemes or free_benefits; "
                "set acknowledge_portal_only=true to resolve without catalog mutation.",
                status_code=422,
            )
        if not (
            validation["snapshot_verified"]
            and validation["sha256_verified"]
            and validation["extraction_verified"]
            and validation["evidence_span_complete"]
        ):
            raise CandidateReviewError(
                f"Provenance verification failed: {'; '.join(validation['blocking_issues'])}",
                status_code=422,
            )
        now_iso = utc_now_iso()
        updates = {
            "approval_status": "approved",
            "application_status": "acknowledged_no_catalog_change",
            "pipeline_stage": "approved",
            "evidence_validation": validation,
            "reviewed_by": reviewer.reviewer_id,
            "reviewer_auth_method": reviewer.auth_method,
            "operator_label": reviewer.operator_label,
            "reviewed_at": now_iso,
            "review_notes": notes,
        }
        updated_cand = _transition_pending_without_catalog_mutation(
            candidate_id=candidate_id,
            reviewer=reviewer,
            expected_review_version=payload.expected_review_version,
            updates=updates,
            audit_action="candidate_acknowledged_portal",
            audit_summary={
                "approval_status": "approved",
                "application_status": "acknowledged_no_catalog_change",
                "field_path": field_path,
                "review_notes": notes,
            },
            candidate_col=eff_cand,
            audit_col=eff_aud,
        )
        return {"candidate": updated_cand, "version": None, "validation": validation}

    # Catalog-mutating approval requires full technical provenance & allowlisted target validation
    if not validation["catalog_mutation_allowed"] or not validation["technical_provenance_valid"]:
        raise CandidateReviewError(
            f"Evidence and field validation failed: {'; '.join(validation['blocking_issues'])}",
            status_code=422,
        )

    eff_target_col = eff_sch if target_type == "scheme" else eff_fb
    tx_client, is_in_memory, tx_reason = _resolve_transaction_client(
        cand_col=eff_cand,
        version_col=eff_ver,
        target_col=eff_target_col,
        audit_col=eff_aud,
        explicit_client=mongo_client,
    )
    if tx_client is None and not is_in_memory:
        raise TransactionUnavailableError(
            tx_reason or "MongoDB transactions are unavailable; failing closed for catalog-mutating approval."
        )

    scheme_id = str(cand["scheme_id"])
    found_type, live_target = _lookup_approved_target(
        scheme_id,
        schemes_col=eff_sch,
        free_benefits_col=eff_fb,
    )
    if not live_target or found_type != target_type:
        raise CandidateNotFoundError(f"Target {target_type} '{scheme_id}' not found.")

    live_field_val = _read_approved_field_value(target_type, live_target, field_path)
    if payload.expected_catalog_value_supplied and _canonical_json(payload.expected_catalog_value) != _canonical_json(live_field_val):
        raise CandidateConflictError(
            "Expected catalog value mismatch: catalog record changed concurrently before approval."
        )

    now_iso = utc_now_iso()
    version_id = f"ver_{uuid.uuid4().hex[:16]}"
    apply_tx_id = f"tx_{uuid.uuid4().hex[:16]}"
    normalized_new_val = validation["proposed_catalog_value"]

    target_query, set_patch, updated_target_snapshot = _build_surgical_catalog_patch(
        target_entity_type=target_type,
        target_doc=live_target,
        change_type=change_type,
        field_path=field_path,
        normalized_value=normalized_new_val,
        payload=payload,
        candidate_id=candidate_id,
        version_id=version_id,
        now_iso=now_iso,
        schemes_col=eff_sch,
    )

    if tx_client is not None:
        return _execute_mongo_transaction_approval(
            tx_client=tx_client,
            candidate_id=candidate_id,
            cand=cand,
            cur_ver=cur_ver,
            target_type=target_type,
            scheme_id=scheme_id,
            field_path=field_path,
            live_target=live_target,
            live_field_val=live_field_val,
            normalized_new_val=normalized_new_val,
            target_query=target_query,
            set_patch=set_patch,
            updated_target_snapshot=updated_target_snapshot,
            validation=validation,
            notes=notes,
            reviewer=reviewer,
            version_id=version_id,
            apply_tx_id=apply_tx_id,
            now_iso=now_iso,
            eff_cand=eff_cand,
            eff_ver=eff_ver,
            eff_target_col=eff_target_col,
            eff_aud=eff_aud,
        )

    # Single-process InMemoryMongoCollection execution path (for offline tests & local non-DB driver only)
    return _execute_in_memory_approval(
        candidate_id=candidate_id,
        cand=cand,
        cur_ver=cur_ver,
        target_type=target_type,
        scheme_id=scheme_id,
        field_path=field_path,
        live_target=live_target,
        live_field_val=live_field_val,
        normalized_new_val=normalized_new_val,
        target_query=target_query,
        set_patch=set_patch,
        updated_target_snapshot=updated_target_snapshot,
        validation=validation,
        notes=notes,
        reviewer=reviewer,
        version_id=version_id,
        apply_tx_id=apply_tx_id,
        now_iso=now_iso,
        eff_cand=eff_cand,
        eff_ver=eff_ver,
        eff_target_col=eff_target_col,
        eff_aud=eff_aud,
    )


def _next_version_number(version_col, target_entity_type: str, scheme_id: str, session=None) -> int:
    kwargs = {"session": session} if session is not None else {}
    existing_versions = [
        sanitize_mongo_doc(v)
        for v in version_col.find({"target_entity_type": target_entity_type, "scheme_id": scheme_id}, **kwargs)
    ]
    if not existing_versions:
        return 1
    return max(int(v.get("version_number") or 0) for v in existing_versions) + 1


def _build_version_and_audits(
    *,
    version_id: str,
    candidate_id: str,
    cand: Dict[str, Any],
    target_type: str,
    scheme_id: str,
    version_number: int,
    field_path: str,
    live_field_val: Any,
    normalized_new_val: Any,
    live_target: Dict[str, Any],
    updated_target_snapshot: Dict[str, Any],
    reviewer: ReviewerContext,
    notes: str,
    apply_tx_id: str,
    now_iso: str,
) -> Tuple[Dict[str, Any], Dict[str, Any], Dict[str, Any]]:
    version_doc = SchemeVersion(
        version_id=version_id,
        candidate_id=candidate_id,
        target_entity_type=target_type,  # type: ignore[arg-type]
        scheme_id=scheme_id,
        version_number=version_number,
        changed_field_path=field_path,
        previous_value=sanitize_mongo_value(live_field_val),
        new_value=sanitize_mongo_value(normalized_new_val),
        previous_record_snapshot=sanitize_mongo_doc(live_target),
        updated_record_snapshot=sanitize_mongo_doc(updated_target_snapshot),
        source_id=str(cand["source_id"]),
        snapshot_id=str(cand["current_snapshot_id"]),
        extraction_id=str(cand["extraction_id"]),
        evidence_spans=[EvidenceSpan(**sp) for sp in cand["evidence_spans"]],
        reviewed_by=reviewer.reviewer_id,
        reviewer_auth_method=reviewer.auth_method,
        operator_label=reviewer.operator_label,
        review_notes=notes,
        apply_tx_id=apply_tx_id,
        created_at=now_iso,
    ).model_dump(mode="json")

    aud_cand = _build_audit_entry(
        action="candidate_approved",
        target_type="candidate_update",
        target_id=candidate_id,
        actor_type="admin_api",
        change_summary={
            "reviewed_by": reviewer.reviewer_id,
            "auth_method": reviewer.auth_method,
            "operator_label": reviewer.operator_label,
            "scheme_id": scheme_id,
            "target_entity_type": target_type,
            "field_path": field_path,
            "previous_value": live_field_val,
            "applied_value": normalized_new_val,
            "version_id": version_id,
            "snapshot_id": cand["current_snapshot_id"],
            "review_notes": notes,
        },
    )
    aud_cat = _build_audit_entry(
        action="catalog_updated_from_candidate",
        target_type="scheme" if target_type == "scheme" else "free_benefit",
        target_id=scheme_id,
        actor_type="admin_api",
        change_summary={
            "reviewed_by": reviewer.reviewer_id,
            "auth_method": reviewer.auth_method,
            "operator_label": reviewer.operator_label,
            "candidate_id": candidate_id,
            "version_id": version_id,
            "field_path": field_path,
            "previous_value": live_field_val,
            "new_value": normalized_new_val,
            "snapshot_id": cand["current_snapshot_id"],
        },
    )
    return version_doc, aud_cand, aud_cat


def _execute_mongo_transaction_approval(
    *,
    tx_client,
    candidate_id: str,
    cand: Dict[str, Any],
    cur_ver: int,
    target_type: str,
    scheme_id: str,
    field_path: str,
    live_target: Dict[str, Any],
    live_field_val: Any,
    normalized_new_val: Any,
    target_query: Dict[str, Any],
    set_patch: Dict[str, Any],
    updated_target_snapshot: Dict[str, Any],
    validation: Dict[str, Any],
    notes: str,
    reviewer: ReviewerContext,
    version_id: str,
    apply_tx_id: str,
    now_iso: str,
    eff_cand,
    eff_ver,
    eff_target_col,
    eff_aud,
) -> Dict[str, Any]:
    with tx_client.start_session() as session:
        with session.start_transaction():
            claimed = eff_cand.find_one_and_update(
                {
                    "candidate_id": candidate_id,
                    "approval_status": "pending_review",
                    "$and": [
                        {"$or": [{"application_status": "not_applicable"}, {"application_status": {"$exists": False}}]},
                        {"$or": [{"review_version": cur_ver}, {"review_version": {"$exists": False}}]}
                        if cur_ver == 0
                        else {"review_version": cur_ver},
                    ],
                },
                {
                    "$set": {
                        "application_status": "applying",
                        "apply_tx_id": apply_tx_id,
                        "evidence_validation": validation,
                    }
                },
                upsert=False,
                return_document=ReturnDocument.AFTER,
                session=session,
            )
            if not claimed:
                raise CandidateConflictError(
                    f"Candidate '{candidate_id}' was already claimed or modified concurrently."
                )

            ver_num = _next_version_number(eff_ver, target_type, scheme_id, session=session)
            version_doc, aud_cand, aud_cat = _build_version_and_audits(
                version_id=version_id,
                candidate_id=candidate_id,
                cand=cand,
                target_type=target_type,
                scheme_id=scheme_id,
                version_number=ver_num,
                field_path=field_path,
                live_field_val=live_field_val,
                normalized_new_val=normalized_new_val,
                live_target=live_target,
                updated_target_snapshot=updated_target_snapshot,
                reviewer=reviewer,
                notes=notes,
                apply_tx_id=apply_tx_id,
                now_iso=now_iso,
            )

            try:
                eff_ver.insert_one(version_doc, session=session)
            except DuplicateKeyError as exc:
                raise CandidateConflictError(
                    f"A version record for candidate '{candidate_id}' already exists."
                ) from exc

            upd_res = eff_target_col.update_one(
                target_query,
                {"$set": set_patch},
                upsert=False,
                session=session,
            )
            if getattr(upd_res, "matched_count", 0) != 1:
                raise CandidateConflictError(
                    f"Catalog update failed: target '{scheme_id}' no longer matched expected state."
                )

            try:
                eff_aud.insert_one(aud_cand, session=session)
                eff_aud.insert_one(aud_cat, session=session)
            except Exception as exc:
                raise AuditPersistenceError(
                    f"Audit persistence failed inside approval transaction for '{candidate_id}': {exc}"
                ) from exc

            finalized = eff_cand.find_one_and_update(
                {
                    "candidate_id": candidate_id,
                    "apply_tx_id": apply_tx_id,
                    "application_status": "applying",
                },
                {
                    "$set": {
                        "approval_status": "approved",
                        "application_status": "applied",
                        "pipeline_stage": "published",
                        "reviewed_by": reviewer.reviewer_id,
                        "reviewer_auth_method": reviewer.auth_method,
                        "operator_label": reviewer.operator_label,
                        "reviewed_at": now_iso,
                        "review_notes": notes,
                        "applied_value": normalized_new_val,
                        "applied_version_id": version_id,
                    },
                    "$inc": {"review_version": 1},
                },
                upsert=False,
                return_document=ReturnDocument.AFTER,
                session=session,
            )
            if not finalized:
                raise CandidateConflictError(
                    f"Failed finalizing candidate '{candidate_id}' inside approval transaction."
                )

    return {
        "candidate": sanitize_mongo_doc(finalized),
        "version": sanitize_mongo_doc(version_doc),
        "validation": validation,
    }


def _execute_in_memory_approval(
    *,
    candidate_id: str,
    cand: Dict[str, Any],
    cur_ver: int,
    target_type: str,
    scheme_id: str,
    field_path: str,
    live_target: Dict[str, Any],
    live_field_val: Any,
    normalized_new_val: Any,
    target_query: Dict[str, Any],
    set_patch: Dict[str, Any],
    updated_target_snapshot: Dict[str, Any],
    validation: Dict[str, Any],
    notes: str,
    reviewer: ReviewerContext,
    version_id: str,
    apply_tx_id: str,
    now_iso: str,
    eff_cand,
    eff_ver,
    eff_target_col,
    eff_aud,
) -> Dict[str, Any]:
    claimed = eff_cand.find_one_and_update(
        {
            "candidate_id": candidate_id,
            "approval_status": "pending_review",
            "$and": [
                {"$or": [{"application_status": "not_applicable"}, {"application_status": {"$exists": False}}]},
                {"$or": [{"review_version": cur_ver}, {"review_version": {"$exists": False}}]}
                if cur_ver == 0
                else {"review_version": cur_ver},
            ],
        },
        {
            "$set": {
                "application_status": "applying",
                "apply_tx_id": apply_tx_id,
                "evidence_validation": validation,
            }
        },
        upsert=False,
        return_document=ReturnDocument.AFTER,
    )
    if not claimed:
        raise CandidateConflictError(f"Candidate '{candidate_id}' was claimed concurrently by another worker.")

    ver_num = _next_version_number(eff_ver, target_type, scheme_id)
    version_doc, aud_cand, aud_cat = _build_version_and_audits(
        version_id=version_id,
        candidate_id=candidate_id,
        cand=cand,
        target_type=target_type,
        scheme_id=scheme_id,
        version_number=ver_num,
        field_path=field_path,
        live_field_val=live_field_val,
        normalized_new_val=normalized_new_val,
        live_target=live_target,
        updated_target_snapshot=updated_target_snapshot,
        reviewer=reviewer,
        notes=notes,
        apply_tx_id=apply_tx_id,
        now_iso=now_iso,
    )

    inserted_version = False
    updated_catalog = False
    inserted_audits: List[str] = []

    try:
        try:
            eff_ver.insert_one(version_doc)
            inserted_version = True
        except DuplicateKeyError as exc:
            raise CandidateConflictError(f"A version record for candidate '{candidate_id}' already exists.") from exc

        upd_res = eff_target_col.update_one(target_query, {"$set": set_patch}, upsert=False)
        if getattr(upd_res, "matched_count", 0) != 1:
            raise CandidateConflictError(f"Catalog update failed: target '{scheme_id}' missing.")
        updated_catalog = True

        eff_aud.insert_one(aud_cand)
        inserted_audits.append(aud_cand["audit_id"])
        eff_aud.insert_one(aud_cat)
        inserted_audits.append(aud_cat["audit_id"])

        finalized = eff_cand.find_one_and_update(
            {
                "candidate_id": candidate_id,
                "apply_tx_id": apply_tx_id,
                "application_status": "applying",
            },
            {
                "$set": {
                    "approval_status": "approved",
                    "application_status": "applied",
                    "pipeline_stage": "published",
                    "reviewed_by": reviewer.reviewer_id,
                    "reviewer_auth_method": reviewer.auth_method,
                    "operator_label": reviewer.operator_label,
                    "reviewed_at": now_iso,
                    "review_notes": notes,
                    "applied_value": normalized_new_val,
                    "applied_version_id": version_id,
                },
                "$inc": {"review_version": 1},
            },
            upsert=False,
            return_document=ReturnDocument.AFTER,
        )
        if not finalized:
            raise CandidateConflictError(f"Failed finalizing candidate '{candidate_id}'.")

        return {
            "candidate": sanitize_mongo_doc(finalized),
            "version": sanitize_mongo_doc(version_doc),
            "validation": validation,
        }
    except Exception:
        # Rollback in-memory fallback steps on failure so approval_status never ends approved without full apply+audit
        if inserted_audits:
            for aid in inserted_audits:
                try:
                    eff_aud.delete_one({"audit_id": aid})
                except Exception:
                    pass
        if updated_catalog:
            try:
                eff_target_col.update_one(target_query, {"$set": sanitize_mongo_doc(live_target)}, upsert=False)
            except Exception:
                pass
        if inserted_version:
            try:
                eff_ver.delete_one({"version_id": version_id})
            except Exception:
                pass
        try:
            eff_cand.update_one(
                {"candidate_id": candidate_id, "apply_tx_id": apply_tx_id},
                {
                    "$set": {
                        "approval_status": "pending_review",
                        "application_status": "application_failed_requires_recovery",
                        "apply_tx_id": None,
                    }
                },
                upsert=False,
            )
        except Exception:
            pass
        raise


def list_version_history(
    *,
    scheme_id: Optional[str] = None,
    candidate_id: Optional[str] = None,
    limit: int = 50,
    version_col=None,
) -> List[Dict[str, Any]]:
    col = version_col if version_col is not None else get_scheme_versions_collection()
    query: Dict[str, Any] = {}
    if scheme_id:
        query["scheme_id"] = scheme_id
    if candidate_id:
        query["candidate_id"] = candidate_id
    docs = [sanitize_mongo_doc(d) for d in col.find(query)]
    docs.sort(key=lambda d: (str(d.get("created_at") or ""), int(d.get("version_number") or 0)), reverse=True)
    return docs[: max(1, min(limit, 500))]


def list_review_audit_logs(*, limit: int = 50, audit_col=None) -> List[Dict[str, Any]]:
    col = audit_col if audit_col is not None else get_audit_logs_collection()
    docs = [
        sanitize_mongo_doc(d)
        for d in col.find(
            {
                "action": {
                    "$in": [
                        "candidate_evidence_validated",
                        "candidate_more_evidence_requested",
                        "candidate_rejected",
                        "candidate_superseded",
                        "candidate_acknowledged_portal",
                        "candidate_approved",
                        "catalog_updated_from_candidate",
                    ]
                }
            }
        )
    ]
    docs.sort(key=lambda d: str(d.get("timestamp") or ""), reverse=True)
    return docs[: max(1, min(limit, 500))]
