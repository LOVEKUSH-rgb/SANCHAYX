"""Authenticated Admin Execution & Operational Monitoring APIs for Stage 2D."""

from typing import Any, Dict, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field
from starlette.concurrency import run_in_threadpool

from app.schemas_intelligence import ReviewerContext
from app.services.admin_auth import verify_admin_key, verify_admin_reviewer
from app.services.intelligence_pipeline import (
    MAX_PIPELINE_BATCH_LIMIT,
    IntelligencePipelineError,
    build_intelligence_health,
    list_intelligence_runs,
    reconcile_stale_collector_runs,
    run_intelligence_pipeline_batch,
)
from app.services.serialization import sanitize_mongo_value
from app.services.source_registry import AuditPersistenceError, record_audit_event

router = APIRouter(
    prefix="/admin/intelligence",
    tags=["Government Intelligence Execution & Monitoring (Admin)"],
    dependencies=[Depends(verify_admin_key)],
)


class IntelligenceRunRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")

    dry_run: bool = True
    limit: int = Field(default=5, ge=1, le=MAX_PIPELINE_BATCH_LIMIT)


@router.post("/run", response_model=Dict[str, Any])
async def admin_run_intelligence_pipeline(
    payload: Optional[IntelligenceRunRequest] = None,
    reviewer: ReviewerContext = Depends(verify_admin_reviewer),
):
    """
    Execute bounded intelligence batch inside threadpool.
    Defaults to dry_run=True; live batch collection requires dry_run=False and respects all source gates.
    """
    req = payload or IntelligenceRunRequest()
    try:
        if not req.dry_run:
            record_audit_event(
                action="intelligence_manual_run_requested",
                target_type="intelligence_run",
                target_id="stage2b_collector_global",
                actor_type="admin_api",
                change_summary={
                    "reviewed_by": reviewer.reviewer_id,
                    "auth_method": reviewer.auth_method,
                    "operator_label": reviewer.operator_label,
                    "dry_run": req.dry_run,
                    "limit": req.limit,
                },
            )
        result = await run_in_threadpool(
            run_intelligence_pipeline_batch,
            limit=req.limit,
            dry_run=req.dry_run,
        )
        return sanitize_mongo_value({"success": True, "run": result})
    except (IntelligencePipelineError, AuditPersistenceError) as exc:
        raise HTTPException(status_code=503, detail=str(exc))


@router.get("/runs", response_model=Dict[str, Any])
async def admin_list_intelligence_runs(
    status: Optional[str] = Query(None, description="Filter CollectorRun status"),
    page: int = Query(1, ge=1),
    limit: int = Query(25, ge=1, le=100),
):
    result = await run_in_threadpool(list_intelligence_runs, limit=limit, page=page, status=status)
    return sanitize_mongo_value(result)


@router.get("/health", response_model=Dict[str, Any])
async def admin_intelligence_health():
    result = await run_in_threadpool(build_intelligence_health)
    return sanitize_mongo_value(result)


@router.post("/reconcile-stale-runs", response_model=Dict[str, Any])
async def admin_reconcile_stale_runs(reviewer: ReviewerContext = Depends(verify_admin_reviewer)):
    try:
        res = await run_in_threadpool(reconcile_stale_collector_runs)
        return sanitize_mongo_value({"success": True, **res})
    except (IntelligencePipelineError, AuditPersistenceError) as exc:
        raise HTTPException(status_code=500, detail=str(exc))
