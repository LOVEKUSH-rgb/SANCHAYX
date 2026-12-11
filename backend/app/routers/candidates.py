"""Authenticated Admin API for Stage 2C Human Review, Evidence Validation & Controlled Approval."""

from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query

from app.schemas_intelligence import (
    CandidateApproveRequest,
    CandidateRejectRequest,
    CandidateRequestEvidenceRequest,
    CandidateSupersedeRequest,
    ReviewerContext,
)
from app.services.admin_auth import verify_admin_key, verify_admin_reviewer
from app.services.candidate_review import (
    CandidateReviewError,
    approve_candidate,
    get_candidate_detail,
    list_candidates_queue,
    list_review_audit_logs,
    list_version_history,
    reject_candidate,
    request_more_evidence,
    supersede_candidate,
    validate_candidate_evidence_action,
)
from app.services.serialization import sanitize_mongo_value
from app.services.source_registry import AuditPersistenceError

router = APIRouter(
    prefix="/admin/candidates",
    tags=["Government Intelligence Human Review (Admin)"],
    dependencies=[Depends(verify_admin_key)],
)


@router.get("", response_model=Dict[str, Any])
def admin_list_candidates(
    approval_status: Optional[str] = Query(None, description="Filter by approval_status: pending_review, approved, rejected, superseded"),
    review_substatus: Optional[str] = Query(None, description="Filter by review_substatus: awaiting_review, needs_more_evidence"),
    application_status: Optional[str] = Query(None, description="Filter by application_status"),
    risk_level: Optional[str] = Query(None, description="Filter by risk_level: low, medium, high, critical"),
    change_type: Optional[str] = Query(None, description="Filter by CandidateChangeType"),
    target_entity_type: Optional[str] = Query(None, description="Filter by scheme, free_benefit, portal_source"),
    source_id: Optional[str] = Query(None, description="Filter by source_id"),
    scheme_id: Optional[str] = Query(None, description="Filter by target scheme_id or benefit_id"),
    page: int = Query(1, ge=1),
    limit: int = Query(25, ge=1, le=200),
):
    return sanitize_mongo_value(
        list_candidates_queue(
            approval_status=approval_status,
            review_substatus=review_substatus,
            application_status=application_status,
            risk_level=risk_level,
            change_type=change_type,
            target_entity_type=target_entity_type,
            source_id=source_id,
            scheme_id=scheme_id,
            page=page,
            limit=limit,
        )
    )


@router.get("/history/versions", response_model=List[Dict[str, Any]])
def admin_list_scheme_versions(
    scheme_id: Optional[str] = Query(None, description="Filter version history by target scheme_id or benefit_id"),
    candidate_id: Optional[str] = Query(None, description="Filter version history by candidate_id"),
    limit: int = Query(50, ge=1, le=500),
):
    return sanitize_mongo_value(
        list_version_history(scheme_id=scheme_id, candidate_id=candidate_id, limit=limit)
    )


@router.get("/audit/logs", response_model=List[Dict[str, Any]])
def admin_list_review_audit_logs(limit: int = Query(50, ge=1, le=500)):
    return sanitize_mongo_value(list_review_audit_logs(limit=limit))


@router.get("/{candidate_id}", response_model=Dict[str, Any])
def admin_get_candidate_detail(candidate_id: str):
    try:
        return sanitize_mongo_value(get_candidate_detail(candidate_id))
    except CandidateReviewError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc))


@router.post("/{candidate_id}/validate-evidence", response_model=Dict[str, Any])
def admin_validate_candidate_evidence(
    candidate_id: str,
    reviewer: ReviewerContext = Depends(verify_admin_reviewer),
):
    try:
        result = validate_candidate_evidence_action(candidate_id, reviewer)
        return sanitize_mongo_value({"success": True, **result})
    except CandidateReviewError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc))
    except AuditPersistenceError as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.post("/{candidate_id}/approve", response_model=Dict[str, Any])
def admin_approve_candidate(
    candidate_id: str,
    payload: CandidateApproveRequest,
    reviewer: ReviewerContext = Depends(verify_admin_reviewer),
):
    try:
        result = approve_candidate(candidate_id, payload, reviewer)
        return sanitize_mongo_value({"success": True, **result})
    except CandidateReviewError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc))
    except AuditPersistenceError as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.post("/{candidate_id}/reject", response_model=Dict[str, Any])
def admin_reject_candidate(
    candidate_id: str,
    payload: CandidateRejectRequest,
    reviewer: ReviewerContext = Depends(verify_admin_reviewer),
):
    try:
        candidate = reject_candidate(candidate_id, payload, reviewer)
        return sanitize_mongo_value({"success": True, "candidate": candidate})
    except CandidateReviewError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc))
    except AuditPersistenceError as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.post("/{candidate_id}/request-evidence", response_model=Dict[str, Any])
def admin_request_more_evidence(
    candidate_id: str,
    payload: CandidateRequestEvidenceRequest,
    reviewer: ReviewerContext = Depends(verify_admin_reviewer),
):
    try:
        candidate = request_more_evidence(candidate_id, payload, reviewer)
        return sanitize_mongo_value({"success": True, "candidate": candidate})
    except CandidateReviewError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc))
    except AuditPersistenceError as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.post("/{candidate_id}/supersede", response_model=Dict[str, Any])
def admin_supersede_candidate(
    candidate_id: str,
    payload: CandidateSupersedeRequest,
    reviewer: ReviewerContext = Depends(verify_admin_reviewer),
):
    try:
        candidate = supersede_candidate(candidate_id, payload, reviewer)
        return sanitize_mongo_value({"success": True, "candidate": candidate})
    except CandidateReviewError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc))
    except AuditPersistenceError as exc:
        raise HTTPException(status_code=500, detail=str(exc))
