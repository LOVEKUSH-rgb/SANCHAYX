"""Authenticated Admin API for Stage 2A Government Source Registry & Audit Logs."""

from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from starlette.concurrency import run_in_threadpool

from app.database import get_audit_logs_collection
from app.schemas_intelligence import (
    ReviewerContext,
    SourceAccessCheckRequest,
    SourceAccessPolicyUpdateRequest,
    SourceRegistryCreateRequest,
    SourceRegistrySummary,
)
from app.services.admin_auth import verify_admin_key, verify_admin_reviewer
from app.services.serialization import sanitize_mongo_doc, sanitize_mongo_value
from app.services.source_access_check import run_source_access_preflight
from app.services.source_registry import (
    AuditPersistenceError,
    build_coverage_summary,
    get_source_by_id,
    list_sources,
    register_source,
    update_source_access_policy,
)

router = APIRouter(
    prefix="/admin/sources",
    tags=["Government Source Registry (Admin)"],
    dependencies=[Depends(verify_admin_key)],
)


@router.get("", response_model=List[Dict[str, Any]])
def admin_list_sources(
    jurisdiction: Optional[str] = Query(None, description="Filter by canonical State/UT name, code, or All India"),
    level: Optional[str] = Query(None, description="Filter by level: central, state, ut"),
    source_type: Optional[str] = Query(None, description="Filter by source_type"),
    source_status: Optional[str] = Query(None, description="Filter by source_status"),
    access_state: Optional[str] = Query(None, description="Filter by access_policy.verification_state"),
    enabled: Optional[bool] = Query(None, description="Filter by enabled toggle"),
):
    return sanitize_mongo_value(
        list_sources(
            jurisdiction=jurisdiction,
            level=level,
            source_type=source_type,
            source_status=source_status,
            access_state=access_state,
            enabled=enabled,
        )
    )


@router.get("/coverage", response_model=SourceRegistrySummary)
def admin_sources_coverage():
    return build_coverage_summary()


@router.get("/audit/logs", response_model=List[Dict[str, Any]])
def admin_source_audit_logs(limit: int = Query(50, ge=1, le=500)):
    col = get_audit_logs_collection()
    docs = [sanitize_mongo_doc(d) for d in col.find({})]
    docs.sort(key=lambda d: str(d.get("timestamp", "")), reverse=True)
    return docs[:limit]


@router.get("/{source_id}", response_model=Dict[str, Any])
def admin_get_source(source_id: str):
    doc = get_source_by_id(source_id)
    if not doc:
        raise HTTPException(status_code=404, detail=f"Source '{source_id}' not found.")
    return doc


@router.post("", response_model=Dict[str, Any], status_code=201)
def admin_register_source(payload: SourceRegistryCreateRequest):
    try:
        created = register_source(payload, actor_type="admin_api")
        return {"success": True, "source": created}
    except AuditPersistenceError as exc:
        raise HTTPException(status_code=500, detail=str(exc))
    except ValueError as exc:
        msg = str(exc)
        status_code = 409 if "already exists" in msg.lower() else 400
        raise HTTPException(status_code=status_code, detail=msg)


@router.post("/{source_id}/check-access", response_model=Dict[str, Any])
async def admin_check_source_access(
    source_id: str,
    payload: Optional[SourceAccessCheckRequest] = None,
    reviewer: ReviewerContext = Depends(verify_admin_reviewer),
):
    """Execute read-only SSRF-safe technical pre-flight check without altering approval or enabling source."""
    override_url = payload.source_url_override if payload else None
    try:
        result = await run_in_threadpool(
            run_source_access_preflight,
            source_id,
            source_url_override=override_url,
            actor_type="admin_api",
            reviewer_id=reviewer.reviewer_id,
        )
        return sanitize_mongo_value({"success": True, "preflight": result})
    except AuditPersistenceError as exc:
        raise HTTPException(status_code=500, detail=str(exc))
    except ValueError as exc:
        msg = str(exc)
        status_code = 404 if "not found" in msg.lower() else 400
        raise HTTPException(status_code=status_code, detail=msg)


@router.patch("/{source_id}/access-policy", response_model=Dict[str, Any])
def admin_update_source_access_policy(
    source_id: str,
    patch: SourceAccessPolicyUpdateRequest,
    reviewer: ReviewerContext = Depends(verify_admin_reviewer),
):
    try:
        updated = update_source_access_policy(
            source_id,
            patch,
            actor_type="admin_api",
            reviewer_id=reviewer.reviewer_id,
        )
    except AuditPersistenceError as exc:
        raise HTTPException(status_code=500, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if not updated:
        raise HTTPException(status_code=404, detail=f"Source '{source_id}' not found.")
    return {"success": True, "source": updated}
