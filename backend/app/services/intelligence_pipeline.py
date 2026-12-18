"""Stage 2B.2b Automated Government Data Intelligence Pipeline Orchestrator."""

import argparse
import datetime
import json
import os
import random
import sys
import time
import uuid
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

import httpx

from app.database import (
    InMemoryMongoCollection,
    get_audit_logs_collection,
    get_candidate_updates_collection,
    get_candidate_updates_unique_index_error,
    get_collector_locks_collection,
    get_collector_runs_collection,
    get_extracted_docs_unique_index_error,
    get_extracted_documents_collection,
    get_free_benefits_collection,
    get_scheme_versions_collection,
    get_schemes_collection,
    get_snapshot_unique_index_error,
    get_source_registry_collection,
    get_source_snapshots_collection,
    is_candidate_updates_unique_index_ready,
    is_extracted_docs_unique_index_ready,
    is_mongodb_active,
    is_scheme_versions_unique_index_ready,
    is_snapshot_unique_index_ready,
    supports_mongo_transactions,
)
from app.schemas_intelligence import (
    CollectorRun,
    ExtractionStatus,
    SourceProcessingOutcome,
)
from app.services.candidate_generator import generate_candidates_for_extraction
from app.services.collector_locks import (
    acquire_collector_lock,
    release_collector_lock,
    renew_collector_lock,
)
from app.services.document_extractor import (
    extract_snapshot_document,
    get_extraction_by_snapshot_id,
    get_latest_extracted_document,
    mark_extraction_intelligence_outcome,
    mark_extraction_observed,
)
from app.services.serialization import sanitize_mongo_doc, sanitize_mongo_value
from app.services.snapshot_store import get_latest_snapshot_for_source, get_snapshot_dir
from app.services.source_collector import (
    DomainRateLimiter,
    RobotsPolicyCache,
    assert_source_eligible_for_collection,
    collect_approved_source,
)
from app.services.source_registry import (
    list_due_approved_sources,
    record_audit_event,
    utc_now_iso,
)

DEFAULT_SOURCE_LOCK_TTL_SECONDS = 300
DEFAULT_BATCH_LOCK_TTL_SECONDS = 600
MAX_PIPELINE_BATCH_LIMIT = 25


class IntelligencePipelineError(RuntimeError):
    """Raised on fail-closed readiness, lease loss, or surfaced audit failures."""


def _default_utc_now() -> datetime.datetime:
    return datetime.datetime.now(datetime.timezone.utc)


def _source_lock_id(source_id: str) -> str:
    return f"stage2b_source:{source_id}"


def _build_comparison_pair_key(
    current_snapshot_id: str,
    previous_extraction: Optional[Dict[str, Any]],
) -> str:
    if previous_extraction is None:
        return f"{current_snapshot_id}::BASELINE::"
    prev_sid = str(previous_extraction.get("snapshot_id") or "")
    prev_obs = str(previous_extraction.get("last_observed_at") or previous_extraction.get("fetched_at") or "")
    return f"{current_snapshot_id}::{prev_sid}::{prev_obs}"


def assert_pipeline_indexes_ready(
    *,
    snapshot_col=None,
    extraction_col=None,
    candidate_col=None,
) -> None:
    """
    Fail closed when real MongoDB is active without all required Stage 2B unique indexes.
    InMemoryMongoCollection fallback uses process-local RLock uniqueness separately.
    """
    if not is_mongodb_active():
        return
    s_col = snapshot_col if snapshot_col is not None else get_source_snapshots_collection()
    e_col = extraction_col if extraction_col is not None else get_extracted_documents_collection()
    c_col = candidate_col if candidate_col is not None else get_candidate_updates_collection()

    if not isinstance(s_col, InMemoryMongoCollection) and not is_snapshot_unique_index_ready():
        raise IntelligencePipelineError(
            get_snapshot_unique_index_error() or "MongoDB unique index on source_snapshots is unavailable."
        )
    if not isinstance(e_col, InMemoryMongoCollection) and not is_extracted_docs_unique_index_ready():
        raise IntelligencePipelineError(
            get_extracted_docs_unique_index_error() or "MongoDB unique index on extracted_documents is unavailable."
        )
    if not isinstance(c_col, InMemoryMongoCollection) and not is_candidate_updates_unique_index_ready():
        raise IntelligencePipelineError(
            get_candidate_updates_unique_index_error() or "MongoDB unique index on candidate_updates is unavailable."
        )


def process_approved_source(
    source: Dict[str, Any],
    *,
    dry_run: bool = False,
    transport: Optional[httpx.BaseTransport] = None,
    robots_cache: Optional[RobotsPolicyCache] = None,
    rate_limiter: Optional[DomainRateLimiter] = None,
    registry_col=None,
    snapshot_col=None,
    extraction_col=None,
    candidate_col=None,
    schemes_col=None,
    free_benefits_col=None,
    lock_col=None,
    audit_col=None,
    snapshot_dir: Optional[Path] = None,
    persist_artifact: bool = True,
    source_lock_ttl_seconds: int = DEFAULT_SOURCE_LOCK_TTL_SECONDS,
    sleep_fn: Callable[[float], None] = time.sleep,
    clock_fn: Callable[[], float] = time.monotonic,
    jitter_fn: Callable[[float, float], float] = random.uniform,
    lock_now_fn: Callable[[], datetime.datetime] = _default_utc_now,
    hard_timeout_seconds: Optional[float] = None,
) -> Dict[str, Any]:
    """
    Execute the end-to-end Stage 2B intelligence pipeline for one approved source:
    eligibility gate -> per-source lock -> collection -> snapshot resolution -> extraction ->
    comparison-pair recovery -> change detection -> candidate generation -> audit log.

    First snapshot establishes an initial baseline only (0 ordinary candidates).
    Dry-run mode is strictly non-mutating and reports skipped persistence stages transparently.
    """
    source_id = str((source or {}).get("source_id") or "")
    assert_source_eligible_for_collection(source)

    eff_reg = registry_col if registry_col is not None else get_source_registry_collection()
    eff_snap = snapshot_col if snapshot_col is not None else get_source_snapshots_collection()
    eff_ext = extraction_col if extraction_col is not None else get_extracted_documents_collection()
    eff_cand = candidate_col if candidate_col is not None else get_candidate_updates_collection()
    eff_locks = lock_col if lock_col is not None else get_collector_locks_collection()
    eff_audit = audit_col if audit_col is not None else get_audit_logs_collection()

    assert_pipeline_indexes_ready(
        snapshot_col=eff_snap,
        extraction_col=eff_ext,
        candidate_col=eff_cand,
    )

    if dry_run:
        latest_snap = get_latest_snapshot_for_source(
            source_id,
            preferred_sha256=source.get("last_content_hash"),
            snapshot_col=eff_snap,
        )
        latest_usable_ext = get_latest_extracted_document(
            source_id,
            only_usable=True,
            extraction_col=eff_ext,
        )
        return SourceProcessingOutcome(
            source_id=source_id,
            dry_run=True,
            collection_status="skipped_dry_run",
            snapshot_status="reused_existing" if latest_snap else "none",
            extraction_status="skipped_dry_run",
            change_detection_status="skipped_dry_run",
            candidate_generation_status="skipped_dry_run",
            human_review_status="not_applicable",
            current_snapshot_id=latest_snap.get("snapshot_id") if latest_snap else None,
            previous_snapshot_id=latest_usable_ext.get("snapshot_id") if latest_usable_ext else None,
            extraction_id=latest_usable_ext.get("extraction_id") if latest_usable_ext else None,
            skipped_stages=[
                "lock_acquisition",
                "http_collection",
                "snapshot_persistence",
                "extraction_persistence",
                "candidate_persistence",
                "registry_outcome",
                "audit_logging",
            ],
        ).model_dump(mode="json")

    lock_id = _source_lock_id(source_id)
    lease = acquire_collector_lock(
        lock_id=lock_id,
        ttl_seconds=source_lock_ttl_seconds,
        purpose=f"stage2b2_source:{source_id}",
        lock_col=eff_locks,
        now_dt=lock_now_fn(),
    )
    if lease is None:
        return SourceProcessingOutcome(
            source_id=source_id,
            collection_status="skipped_source_locked",
            error_message=f"Source '{source_id}' is already locked by another worker.",
        ).model_dump(mode="json")

    try:
        # Step 1: Collect via Stage 2B.1 collector
        collect_res = collect_approved_source(
            source,
            transport=transport,
            robots_cache=robots_cache,
            rate_limiter=rate_limiter,
            snapshot_col=eff_snap,
            registry_col=eff_reg,
            audit_col=eff_audit,
            snapshot_dir=snapshot_dir,
            persist_artifact=persist_artifact,
            sleep_fn=sleep_fn,
            clock_fn=clock_fn,
            jitter_fn=jitter_fn,
        )
        col_status = str(collect_res.get("status") or "failed")

        # Handle non-fetch or failed collection outcomes without misinterpreting them as unchanged content
        if col_status in {"robots_disallowed", "robots_unavailable"}:
            return SourceProcessingOutcome(
                source_id=source_id,
                collection_status="skipped_robots",
                error_message=collect_res.get("reason"),
            ).model_dump(mode="json")

        if col_status in {"blocked_forbidden", "unavailable", "rate_limited", "server_error", "http_error", "network_error"}:
            return SourceProcessingOutcome(
                source_id=source_id,
                collection_status="blocked_forbidden" if col_status == "blocked_forbidden" else (
                    "unavailable" if col_status == "unavailable" else (
                        "rate_limited" if col_status == "rate_limited" else "failed"
                    )
                ),
                error_message=collect_res.get("error") or f"Collection returned status '{col_status}'.",
            ).model_dump(mode="json")

        # Renew per-source lease before snapshot/extraction work
        lease = renew_collector_lock(
            lock_id,
            lease.owner_token,
            ttl_seconds=source_lock_ttl_seconds,
            lock_col=eff_locks,
            now_dt=lock_now_fn(),
        )
        if lease is None:
            return SourceProcessingOutcome(
                source_id=source_id,
                collection_status="lease_lost",
                error_message=f"Lost per-source lease '{lock_id}' before extraction.",
            ).model_dump(mode="json")

        # Step 2: Resolve current snapshot cleanly (supporting collected, deduplicated A->B->A, and 304 crash recovery)
        if col_status in {"collected", "deduplicated"} and collect_res.get("snapshot"):
            current_snap = sanitize_mongo_doc(collect_res["snapshot"])
            snap_status = "created" if col_status == "collected" else "reused_existing"
        else:
            # HTTP 304 Not Modified: look up latest persisted snapshot matching last_content_hash for recovery
            latest_reg = eff_reg.find_one({"source_id": source_id}) or source
            current_snap = get_latest_snapshot_for_source(
                source_id,
                preferred_sha256=latest_reg.get("last_content_hash"),
                snapshot_col=eff_snap,
            )
            if not current_snap:
                return SourceProcessingOutcome(
                    source_id=source_id,
                    collection_status="not_modified",
                    snapshot_status="none",
                    extraction_status="not_run",
                    change_detection_status="no_meaningful_change",
                    candidate_generation_status="no_candidates_needed",
                ).model_dump(mode="json")
            snap_status = "reused_existing"

        current_snap_id = str(current_snap["snapshot_id"])

        # Step 3: Extract current snapshot (or retrieve existing extraction) BEFORE picking prior baseline
        existing_ext = get_extraction_by_snapshot_id(current_snap_id, extraction_col=eff_ext)
        if existing_ext:
            curr_ext = existing_ext
            ext_status = "reused_existing" if curr_ext.get("extraction_status") == ExtractionStatus.EXTRACTED.value else str(curr_ext.get("extraction_status"))
        else:
            ext_res = extract_snapshot_document(
                current_snap,
                snapshot_dir=snapshot_dir,
                extraction_col=eff_ext,
                audit_col=eff_audit,
                hard_timeout_seconds=hard_timeout_seconds,
            )
            curr_ext = ext_res["extraction"]
            ext_status = str(curr_ext["extraction_status"])

        curr_ext_id = str(curr_ext["extraction_id"])
        curr_parse_ok = curr_ext.get("extraction_status") == ExtractionStatus.EXTRACTED.value

        # Step 4: Locate latest preceding USABLE extraction (never letting failed/empty snapshot erase baseline)
        prev_usable_ext = get_latest_extracted_document(
            source_id,
            exclude_snapshot_id=current_snap_id,
            only_usable=True,
            extraction_col=eff_ext,
        )

        # On active 200 fetch (collected/deduplicated), stamp observation time AFTER looking up prior baseline
        # so an A -> B -> A revert accurately compares A against B, and future B sees A as most recent.
        if col_status in {"collected", "deduplicated"}:
            obs_ts = str(current_snap["fetched_at"]) if col_status == "collected" else utc_now_iso()
            refreshed = mark_extraction_observed(curr_ext_id, observed_at=obs_ts, extraction_col=eff_ext)
            if refreshed:
                curr_ext = refreshed

        pair_key = _build_comparison_pair_key(current_snap_id, prev_usable_ext)
        completed_pairs = list(curr_ext.get("intelligence_completed_pairs") or [])
        prev_snap_id = str(prev_usable_ext["snapshot_id"]) if prev_usable_ext else None

        # Step 5: Comparison-pair-aware recovery checkpoint check
        if pair_key in completed_pairs and curr_ext.get("intelligence_processing_status") == "completed":
            return SourceProcessingOutcome(
                source_id=source_id,
                collection_status=col_status,  # type: ignore[arg-type]
                snapshot_status=snap_status,  # type: ignore[arg-type]
                extraction_status=ext_status,  # type: ignore[arg-type]
                change_detection_status="no_meaningful_change",
                candidate_generation_status="no_candidates_needed",
                human_review_status="not_applicable",
                current_snapshot_id=current_snap_id,
                previous_snapshot_id=prev_snap_id,
                extraction_id=curr_ext_id,
                comparison_pair_key=pair_key,
            ).model_dump(mode="json")

        # Renew lease again before change detection & candidate persistence
        lease = renew_collector_lock(
            lock_id,
            lease.owner_token,
            ttl_seconds=source_lock_ttl_seconds,
            lock_col=eff_locks,
            now_dt=lock_now_fn(),
        )
        if lease is None:
            return SourceProcessingOutcome(
                source_id=source_id,
                collection_status="lease_lost",
                snapshot_status=snap_status,  # type: ignore[arg-type]
                extraction_status=ext_status,  # type: ignore[arg-type]
                current_snapshot_id=current_snap_id,
                previous_snapshot_id=prev_snap_id,
                extraction_id=curr_ext_id,
                comparison_pair_key=pair_key,
                error_message=f"Lost per-source lease '{lock_id}' before candidate generation.",
            ).model_dump(mode="json")

        # Step 6: Handle initial baseline (no previous usable extraction exists)
        if prev_usable_ext is None:
            if not curr_parse_ok:
                mark_extraction_intelligence_outcome(
                    curr_ext_id,
                    processing_status="completed",
                    comparison_pair_key=pair_key,
                    previous_snapshot_id=None,
                    extraction_col=eff_ext,
                )
                return SourceProcessingOutcome(
                    source_id=source_id,
                    collection_status=col_status,  # type: ignore[arg-type]
                    snapshot_status=snap_status,  # type: ignore[arg-type]
                    extraction_status=ext_status,  # type: ignore[arg-type]
                    change_detection_status="skipped_non_extractable",
                    candidate_generation_status="not_run",
                    human_review_status="not_applicable",
                    current_snapshot_id=current_snap_id,
                    previous_snapshot_id=None,
                    extraction_id=curr_ext_id,
                    comparison_pair_key=pair_key,
                    error_message=curr_ext.get("error_message"),
                ).model_dump(mode="json")

            mark_extraction_intelligence_outcome(
                curr_ext_id,
                processing_status="completed",
                comparison_pair_key=pair_key,
                previous_snapshot_id=None,
                extraction_col=eff_ext,
            )
            try:
                record_audit_event(
                    action="intelligence_source_processed",
                    target_type="source_registry",
                    target_id=source_id,
                    actor_type="collector_worker",
                    change_summary={
                        "snapshot_id": current_snap_id,
                        "extraction_id": curr_ext_id,
                        "baseline_established": True,
                        "previous_baseline_exists": False,
                        "candidates_created": 0,
                    },
                    audit_col=eff_audit,
                )
            except Exception as exc:
                raise IntelligencePipelineError(
                    f"Audit persistence failed after baseline recording for '{source_id}': {exc}"
                ) from exc

            return SourceProcessingOutcome(
                source_id=source_id,
                collection_status=col_status,  # type: ignore[arg-type]
                snapshot_status=snap_status,  # type: ignore[arg-type]
                extraction_status=ext_status,  # type: ignore[arg-type]
                change_detection_status="baseline_recorded",
                candidate_generation_status="no_candidates_needed",
                human_review_status="not_applicable",
                current_snapshot_id=current_snap_id,
                previous_snapshot_id=None,
                extraction_id=curr_ext_id,
                comparison_pair_key=pair_key,
            ).model_dump(mode="json")

        # Step 7: Diff against prior usable extraction & generate evidence-backed pending candidates
        try:
            cand_res = generate_candidates_for_extraction(
                curr_ext,
                previous_extraction=prev_usable_ext,
                source=source,
                candidate_col=eff_cand,
                registry_col=eff_reg,
                schemes_col=schemes_col if schemes_col is not None else get_schemes_collection(),
                free_benefits_col=free_benefits_col if free_benefits_col is not None else get_free_benefits_collection(),
                audit_col=eff_audit,
            )
        except Exception as exc:
            mark_extraction_intelligence_outcome(
                curr_ext_id,
                processing_status="failed",
                previous_snapshot_id=prev_snap_id,
                error_message=str(exc),
                extraction_col=eff_ext,
            )
            raise

        created_cnt = int(cand_res["candidates_created"])
        dedup_cnt = int(cand_res["candidates_deduplicated"])
        has_change = bool(cand_res["diff_summary"].get("has_meaningful_change"))

        mark_extraction_intelligence_outcome(
            curr_ext_id,
            processing_status="completed",
            comparison_pair_key=pair_key,
            previous_snapshot_id=prev_snap_id,
            extraction_col=eff_ext,
        )

        try:
            record_audit_event(
                action="intelligence_source_processed",
                target_type="source_registry",
                target_id=source_id,
                actor_type="collector_worker",
                change_summary={
                    "snapshot_id": current_snap_id,
                    "previous_snapshot_id": prev_snap_id,
                    "comparison_pair_key": pair_key,
                    "extraction_id": curr_ext_id,
                    "has_meaningful_change": has_change,
                    "candidates_created": created_cnt,
                    "candidates_deduplicated": dedup_cnt,
                },
                audit_col=eff_audit,
            )
        except Exception as exc:
            raise IntelligencePipelineError(
                f"Audit persistence failed after processing source '{source_id}': {exc}"
            ) from exc

        cand_status = (
            "candidates_created" if created_cnt > 0 else (
                "deduplicated_only" if dedup_cnt > 0 else "no_candidates_needed"
            )
        )
        return SourceProcessingOutcome(
            source_id=source_id,
            collection_status=col_status,  # type: ignore[arg-type]
            snapshot_status=snap_status,  # type: ignore[arg-type]
            extraction_status=ext_status,  # type: ignore[arg-type]
            change_detection_status="meaningful_change_detected" if has_change else "no_meaningful_change",
            candidate_generation_status=cand_status,  # type: ignore[arg-type]
            human_review_status="pending_review" if (created_cnt > 0 or dedup_cnt > 0) else "not_applicable",
            current_snapshot_id=current_snap_id,
            previous_snapshot_id=prev_snap_id,
            extraction_id=curr_ext_id,
            comparison_pair_key=pair_key,
            candidates_created=created_cnt,
            candidates_deduplicated=dedup_cnt,
        ).model_dump(mode="json")

    finally:
        if lease is not None:
            release_collector_lock(lock_id, lease.owner_token, lock_col=eff_locks)


def run_intelligence_pipeline_batch(
    *,
    limit: int = 10,
    dry_run: bool = False,
    lock_id: str = "stage2b_collector_global",
    ttl_seconds: int = DEFAULT_BATCH_LOCK_TTL_SECONDS,
    source_lock_ttl_seconds: int = DEFAULT_SOURCE_LOCK_TTL_SECONDS,
    transport: Optional[httpx.BaseTransport] = None,
    robots_cache: Optional[RobotsPolicyCache] = None,
    rate_limiter: Optional[DomainRateLimiter] = None,
    registry_col=None,
    snapshot_col=None,
    extraction_col=None,
    candidate_col=None,
    schemes_col=None,
    free_benefits_col=None,
    run_col=None,
    lock_col=None,
    audit_col=None,
    snapshot_dir: Optional[Path] = None,
    persist_artifact: bool = True,
    sleep_fn: Callable[[float], None] = time.sleep,
    clock_fn: Callable[[], float] = time.monotonic,
    lock_now_fn: Callable[[], datetime.datetime] = _default_utc_now,
    hard_timeout_seconds: Optional[float] = None,
) -> Dict[str, Any]:
    """
    Execute one locked Stage 2B.2b orchestration batch across due approved sources.
    Maintains shared robots/rate-limiter state, per-source isolation, lease renewal,
    separate stage counters, and surfaced audit persistence.
    """
    eff_reg = registry_col if registry_col is not None else get_source_registry_collection()
    eff_snap = snapshot_col if snapshot_col is not None else get_source_snapshots_collection()
    eff_ext = extraction_col if extraction_col is not None else get_extracted_documents_collection()
    eff_cand = candidate_col if candidate_col is not None else get_candidate_updates_collection()
    eff_runs = run_col if run_col is not None else get_collector_runs_collection()
    eff_locks = lock_col if lock_col is not None else get_collector_locks_collection()
    eff_audit = audit_col if audit_col is not None else get_audit_logs_collection()

    assert_pipeline_indexes_ready(
        snapshot_col=eff_snap,
        extraction_col=eff_ext,
        candidate_col=eff_cand,
    )

    run_id = f"run_{uuid.uuid4().hex[:16]}"
    started_at = utc_now_iso()

    if dry_run:
        due_sources = list_due_approved_sources(limit=limit, col=eff_reg)
        outcomes = [
            process_approved_source(
                src,
                dry_run=True,
                registry_col=eff_reg,
                snapshot_col=eff_snap,
                extraction_col=eff_ext,
                candidate_col=eff_cand,
                schemes_col=schemes_col,
                free_benefits_col=free_benefits_col,
                lock_col=eff_locks,
                audit_col=eff_audit,
            )
            for src in due_sources
        ]
        return CollectorRun(
            run_id=run_id,
            pipeline_mode="intelligence_pipeline",
            dry_run=True,
            started_at=started_at,
            finished_at=utc_now_iso(),
            status="completed_dry_run",
            sources_attempted=len(outcomes),
            sources_skipped=len(outcomes),
            source_outcomes=outcomes,
        ).model_dump(mode="json")

    if eff_runs.count_documents({"status": "running"}) > 0:
        reconcile_stale_collector_runs(
            lock_id=lock_id,
            run_col=eff_runs,
            lock_col=eff_locks,
            audit_col=eff_audit,
            now_dt=lock_now_fn(),
        )

    batch_lease = acquire_collector_lock(
        lock_id=lock_id,
        ttl_seconds=ttl_seconds,
        purpose="stage2b2b_intelligence_batch",
        lock_col=eff_locks,
        now_dt=lock_now_fn(),
    )
    if batch_lease is None:
        skipped_run = CollectorRun(
            run_id=run_id,
            pipeline_mode="intelligence_pipeline",
            started_at=started_at,
            finished_at=utc_now_iso(),
            status="skipped_locked",
        ).model_dump(mode="json")
        eff_runs.insert_one(skipped_run)
        return sanitize_mongo_doc(skipped_run)

    run_doc = CollectorRun(
        run_id=run_id,
        pipeline_mode="intelligence_pipeline",
        started_at=started_at,
        status="running",
    ).model_dump(mode="json")
    eff_runs.insert_one(run_doc)

    sources_attempted = 0
    sources_collected = 0
    sources_not_modified = 0
    sources_skipped = 0
    sources_failed = 0
    snapshots_created = 0
    snapshots_deduplicated = 0
    sources_extracted = 0
    extractions_failed = 0
    scanned_pdfs_flagged = 0
    sources_changed = 0
    sources_unchanged = 0
    baselines_established = 0
    candidates_created = 0
    candidates_deduplicated = 0
    outcomes: List[Dict[str, Any]] = []
    errors: List[str] = []
    lease_lost = False

    eff_robots = robots_cache or RobotsPolicyCache(clock_fn=clock_fn)
    eff_limiter = rate_limiter or DomainRateLimiter(clock_fn=clock_fn, sleep_fn=sleep_fn)

    try:
        due_sources = list_due_approved_sources(limit=limit, col=eff_reg)
        for src in due_sources:
            batch_lease = renew_collector_lock(
                lock_id,
                batch_lease.owner_token,
                ttl_seconds=ttl_seconds,
                lock_col=eff_locks,
                now_dt=lock_now_fn(),
            )
            if batch_lease is None:
                lease_lost = True
                errors.append(f"Batch lease '{lock_id}' expired or lost; halting remaining sources.")
                break

            sources_attempted += 1
            sid = str(src.get("source_id") or "")
            try:
                out = process_approved_source(
                    src,
                    dry_run=False,
                    transport=transport,
                    robots_cache=eff_robots,
                    rate_limiter=eff_limiter,
                    registry_col=eff_reg,
                    snapshot_col=eff_snap,
                    extraction_col=eff_ext,
                    candidate_col=eff_cand,
                    schemes_col=schemes_col,
                    free_benefits_col=free_benefits_col,
                    lock_col=eff_locks,
                    audit_col=eff_audit,
                    snapshot_dir=snapshot_dir,
                    persist_artifact=persist_artifact,
                    source_lock_ttl_seconds=source_lock_ttl_seconds,
                    sleep_fn=sleep_fn,
                    clock_fn=clock_fn,
                    lock_now_fn=lock_now_fn,
                    hard_timeout_seconds=hard_timeout_seconds,
                )
                outcomes.append(out)

                c_st = out["collection_status"]
                if c_st in {"collected", "deduplicated"}:
                    sources_collected += 1
                elif c_st == "not_modified":
                    sources_not_modified += 1
                elif c_st in {"skipped_robots", "skipped_source_locked"}:
                    sources_skipped += 1
                elif c_st == "lease_lost":
                    sources_failed += 1
                    errors.append(f"{sid}: {out.get('error_message') or 'source_lease_lost'}")
                else:
                    sources_failed += 1
                    if out.get("error_message"):
                        errors.append(f"{sid}: {out['error_message']}")

                if out["snapshot_status"] == "created":
                    snapshots_created += 1
                elif out["snapshot_status"] == "reused_existing" and c_st == "deduplicated":
                    snapshots_deduplicated += 1

                e_st = out["extraction_status"]
                if e_st in {"extracted", "reused_existing"}:
                    sources_extracted += 1
                elif e_st == "scanned_pdf_no_text":
                    scanned_pdfs_flagged += 1
                elif e_st in {"extraction_failed", "empty_document", "unsupported_format"}:
                    extractions_failed += 1

                cd_st = out["change_detection_status"]
                if cd_st == "meaningful_change_detected":
                    sources_changed += 1
                elif cd_st == "no_meaningful_change":
                    sources_unchanged += 1
                elif cd_st == "baseline_recorded":
                    baselines_established += 1

                candidates_created += int(out.get("candidates_created") or 0)
                candidates_deduplicated += int(out.get("candidates_deduplicated") or 0)
            except Exception as exc:
                sources_failed += 1
                errors.append(f"{sid}: {exc}")

        if lease_lost:
            final_status = "lease_lost"
        elif sources_failed > 0:
            final_status = "completed_with_errors"
        else:
            final_status = "completed"
    finally:
        if batch_lease is not None:
            release_collector_lock(lock_id, batch_lease.owner_token, lock_col=eff_locks)

    finished_at = utc_now_iso()
    final_updates: Dict[str, Any] = {
        "finished_at": finished_at,
        "status": final_status,
        "sources_attempted": sources_attempted,
        "sources_collected": sources_collected,
        "sources_not_modified": sources_not_modified,
        "sources_skipped": sources_skipped,
        "sources_failed": sources_failed,
        "snapshots_created": snapshots_created,
        "snapshots_deduplicated": snapshots_deduplicated,
        "sources_extracted": sources_extracted,
        "extractions_failed": extractions_failed,
        "scanned_pdfs_flagged": scanned_pdfs_flagged,
        "sources_changed": sources_changed,
        "sources_unchanged": sources_unchanged,
        "baselines_established": baselines_established,
        "candidates_created": candidates_created,
        "candidates_deduplicated": candidates_deduplicated,
        "source_outcomes": outcomes,
        "errors": errors,
    }
    eff_runs.update_one({"run_id": run_id}, {"$set": final_updates}, upsert=False)

    try:
        record_audit_event(
            action="intelligence_batch_completed",
            target_type="intelligence_run",
            target_id=run_id,
            actor_type="collector_worker",
            change_summary={
                "status": final_status,
                "sources_attempted": sources_attempted,
                "sources_collected": sources_collected,
                "sources_extracted": sources_extracted,
                "baselines_established": baselines_established,
                "sources_changed": sources_changed,
                "candidates_created": candidates_created,
                "candidates_deduplicated": candidates_deduplicated,
                "sources_failed": sources_failed,
            },
            audit_col=eff_audit,
        )
    except Exception as exc:
        err_note = f"Batch audit persistence failed for '{run_id}': {exc}"
        final_updates["status"] = "failed"
        final_updates["errors"] = list(errors) + [err_note]
        eff_runs.update_one(
            {"run_id": run_id},
            {"$set": {"status": "failed", "errors": final_updates["errors"]}},
            upsert=False,
        )
        raise IntelligencePipelineError(err_note) from exc

    return sanitize_mongo_doc({**run_doc, **final_updates})


def reconcile_stale_collector_runs(
    *,
    lock_id: str = "stage2b_collector_global",
    run_col=None,
    lock_col=None,
    audit_col=None,
    now_dt: Optional[datetime.datetime] = None,
) -> Dict[str, Any]:
    """
    Reconcile abandoned CollectorRun records left in 'running' status after an expired batch lease.
    Never interrupts runs while an unexpired global batch lock is active. Preserves all run history.
    """
    eff_runs = run_col if run_col is not None else get_collector_runs_collection()
    eff_locks = lock_col if lock_col is not None else get_collector_locks_collection()
    eff_aud = audit_col if audit_col is not None else get_audit_logs_collection()

    now = now_dt if now_dt is not None else _default_utc_now()
    if now.tzinfo is None:
        now = now.replace(tzinfo=datetime.timezone.utc)
    now_iso = now.isoformat()

    active_lock = eff_locks.find_one({"lock_id": lock_id})
    if active_lock and str(active_lock.get("expires_at") or "") > now_iso:
        return {
            "reconciled_count": 0,
            "skipped_active_lock": True,
            "reconciled_run_ids": [],
        }

    stale_running = [sanitize_mongo_doc(d) for d in eff_runs.find({"status": "running"})]
    reconciled_ids: List[str] = []
    reason = f"Global lease '{lock_id}' was absent or expired at {now_iso} while run remained 'running'."

    for run in stale_running:
        rid = str(run.get("run_id") or "")
        if not rid:
            continue
        # Re-verify lock is still expired right before each atomic conditional transition
        cur_lock = eff_locks.find_one({"lock_id": lock_id})
        if cur_lock and str(cur_lock.get("expires_at") or "") > now_iso:
            break

        res = eff_runs.update_one(
            {"run_id": rid, "status": "running"},
            {
                "$set": {
                    "status": "interrupted_stale_lock",
                    "finished_at": run.get("finished_at") or now_iso,
                    "reconciled_at": now_iso,
                    "reconcile_reason": reason,
                }
            },
            upsert=False,
        )
        if getattr(res, "modified_count", 0) == 1:
            try:
                record_audit_event(
                    action="collector_run_reconciled",
                    target_type="collector_run",
                    target_id=rid,
                    actor_type="automation_policy",
                    change_summary={
                        "previous_status": "running",
                        "new_status": "interrupted_stale_lock",
                        "reconciled_at": now_iso,
                        "reconcile_reason": reason,
                    },
                    audit_col=eff_aud,
                )
                reconciled_ids.append(rid)
            except Exception as exc:
                try:
                    eff_runs.update_one(
                        {"run_id": rid, "reconciled_at": now_iso},
                        {
                            "$set": {
                                "status": "running",
                                "finished_at": run.get("finished_at"),
                                "reconciled_at": run.get("reconciled_at"),
                                "reconcile_reason": run.get("reconcile_reason"),
                            }
                        },
                        upsert=False,
                    )
                except Exception:
                    pass
                raise IntelligencePipelineError(
                    f"Audit persistence failed after reconciling stale run '{rid}': {exc}"
                ) from exc

    return {
        "reconciled_count": len(reconciled_ids),
        "skipped_active_lock": False,
        "reconciled_run_ids": reconciled_ids,
    }


def list_intelligence_runs(
    *,
    limit: int = 25,
    page: int = 1,
    status: Optional[str] = None,
    run_col=None,
) -> Dict[str, Any]:
    """Return bounded, paginated CollectorRun history newest-first."""
    eff_runs = run_col if run_col is not None else get_collector_runs_collection()
    query: Dict[str, Any] = {}
    if status and status.lower() != "all":
        query["status"] = status

    total = eff_runs.count_documents(query)
    safe_limit = max(1, min(limit, 100))
    safe_page = max(1, page)
    skip = (safe_page - 1) * safe_limit

    try:
        docs = [
            sanitize_mongo_doc(d)
            for d in eff_runs.find(query).sort([("started_at", -1), ("run_id", -1)]).skip(skip).limit(safe_limit)
        ]
    except Exception:
        all_docs = [sanitize_mongo_doc(d) for d in eff_runs.find(query)]
        all_docs.sort(key=lambda d: (str(d.get("started_at") or ""), str(d.get("run_id") or "")), reverse=True)
        docs = all_docs[skip : skip + safe_limit]

    total_pages = max(1, (total + safe_limit - 1) // safe_limit)
    return {
        "items": docs,
        "total": total,
        "page": safe_page,
        "limit": safe_limit,
        "total_pages": total_pages,
    }


def build_intelligence_health(
    *,
    registry_col=None,
    snapshot_col=None,
    extraction_col=None,
    candidate_col=None,
    version_col=None,
    run_col=None,
    lock_col=None,
    snapshot_dir: Optional[Path] = None,
    now_dt: Optional[datetime.datetime] = None,
) -> Dict[str, Any]:
    """
    Compute operational health metrics using bounded counts/queries without exposing secrets.
    Distinguishes unknown/unmeasurable metrics (None) cleanly from verified zero (0).
    """
    eff_reg = registry_col if registry_col is not None else get_source_registry_collection()
    eff_snap = snapshot_col if snapshot_col is not None else get_source_snapshots_collection()
    eff_ext = extraction_col if extraction_col is not None else get_extracted_documents_collection()
    eff_cand = candidate_col if candidate_col is not None else get_candidate_updates_collection()
    eff_ver = version_col if version_col is not None else get_scheme_versions_collection()
    eff_runs = run_col if run_col is not None else get_collector_runs_collection()
    eff_locks = lock_col if lock_col is not None else get_collector_locks_collection()

    now = now_dt if now_dt is not None else _default_utc_now()
    if now.tzinfo is None:
        now = now.replace(tzinfo=datetime.timezone.utc)
    now_iso = now.isoformat()

    recent_runs = list_intelligence_runs(limit=10, page=1, run_col=eff_runs)["items"]
    latest_run = recent_runs[0] if recent_runs else None

    active_locks = [
        {
            "lock_id": d.get("lock_id"),
            "purpose": d.get("purpose"),
            "acquired_at": d.get("acquired_at"),
            "expires_at": d.get("expires_at"),
        }
        for d in (sanitize_mongo_doc(raw) for raw in eff_locks.find({"expires_at": {"$gt": now_iso}}))
    ]

    enabled_cnt = eff_reg.count_documents({"enabled": True})
    disabled_cnt = eff_reg.count_documents({"enabled": False})
    backed_off_cnt = eff_reg.count_documents({"backoff_until": {"$gt": now_iso}})
    http_429_cnt = eff_reg.count_documents({"last_http_status": 429})
    degraded_cnt = eff_reg.count_documents({"source_status": {"$in": ["degraded", "blocked"]}})
    failures_cnt = eff_reg.count_documents({"consecutive_failures": {"$gt": 0}})

    snaps_total = eff_snap.count_documents({})
    ext_ok_cnt = eff_ext.count_documents({"extraction_status": ExtractionStatus.EXTRACTED.value})
    ext_fail_cnt = eff_ext.count_documents(
        {
            "extraction_status": {
                "$in": [
                    ExtractionStatus.EXTRACTION_FAILED.value,
                    ExtractionStatus.EMPTY_DOCUMENT.value,
                    ExtractionStatus.UNSUPPORTED_FORMAT.value,
                ]
            }
        }
    )
    ocr_cnt = eff_ext.count_documents({"needs_ocr_review": True})

    # Bounded read-only artifact availability check over up to latest 50 snapshots with local storage_reference
    snap_base = get_snapshot_dir(snapshot_dir)
    missing_artifact_warnings: Optional[int] = None
    dir_available = snap_base.exists() and snap_base.is_dir()
    dir_writable = bool(dir_available and os.access(snap_base, os.W_OK))

    if dir_available:
        resolved_base = snap_base.resolve()
        missing_cnt = 0
        try:
            sample_snaps = [
                sanitize_mongo_doc(d)
                for d in eff_snap.find({"storage_reference": {"$exists": True}}).sort([("fetched_at", -1)]).limit(50)
            ]
        except Exception:
            sample_snaps = []
        for sp in sample_snaps:
            ref = sp.get("storage_reference")
            if not isinstance(ref, str) or not ref.strip():
                continue
            cand_p = (resolved_base / ref).resolve()
            if not cand_p.is_relative_to(resolved_base) or not cand_p.exists() or not cand_p.is_file():
                missing_cnt += 1
        missing_artifact_warnings = missing_cnt

    mongo_active = is_mongodb_active()
    tx_supported, tx_reason = supports_mongo_transactions() if mongo_active else (False, "In-memory/local fallback active (no MongoDB cluster).")

    snap_idx_ok = True if not mongo_active else is_snapshot_unique_index_ready()
    ext_idx_ok = True if not mongo_active else is_extracted_docs_unique_index_ready()
    cand_idx_ok = True if not mongo_active else is_candidate_updates_unique_index_ready()
    ver_idx_ok = True if not mongo_active else is_scheme_versions_unique_index_ready()

    return sanitize_mongo_value(
        {
            "checked_at": now_iso,
            "collection": {
                "recent_runs": recent_runs,
                "last_run_at": latest_run.get("started_at") if latest_run else None,
                "last_run_status": latest_run.get("status") if latest_run else None,
                "running_jobs_count": eff_runs.count_documents({"status": "running"}),
                "interrupted_runs_count": eff_runs.count_documents({"status": "interrupted_stale_lock"}),
                "failed_runs_count": eff_runs.count_documents({"status": {"$in": ["failed", "lease_lost"]}}),
                "active_locks": active_locks,
                "enabled_sources_count": enabled_cnt,
                "disabled_sources_count": disabled_cnt,
                "backed_off_sources_count": backed_off_cnt,
                "http_429_sources_count": http_429_cnt,
                "degraded_sources_count": degraded_cnt,
                "sources_with_failures_count": failures_cnt,
            },
            "documents": {
                "snapshots_total": snaps_total,
                "latest_run_snapshots_deduplicated": latest_run.get("snapshots_deduplicated") if latest_run else None,
                "extraction_successes": ext_ok_cnt,
                "extraction_failures": ext_fail_cnt,
                "ocr_review_required_count": ocr_cnt,
                "missing_artifact_warnings": missing_artifact_warnings,
            },
            "candidate_workflow": {
                "pending_review_count": eff_cand.count_documents(
                    {
                        "approval_status": "pending_review",
                        "$or": [{"review_substatus": "awaiting_review"}, {"review_substatus": {"$exists": False}}],
                    }
                ),
                "needs_more_evidence_count": eff_cand.count_documents(
                    {"approval_status": "pending_review", "review_substatus": "needs_more_evidence"}
                ),
                "approved_count": eff_cand.count_documents({"approval_status": "approved"}),
                "rejected_count": eff_cand.count_documents({"approval_status": "rejected"}),
                "superseded_count": eff_cand.count_documents({"approval_status": "superseded"}),
                "failed_application_recovery_count": eff_cand.count_documents(
                    {"application_status": "application_failed_requires_recovery"}
                ),
                "versions_total": eff_ver.count_documents({}),
            },
            "system_readiness": {
                "mongodb_active": mongo_active,
                "transaction_supported": tx_supported,
                "transaction_reason": tx_reason,
                "unique_indexes_ready": {
                    "source_snapshots": snap_idx_ok,
                    "extracted_documents": ext_idx_ok,
                    "candidate_updates": cand_idx_ok,
                    "scheme_versions": ver_idx_ok,
                },
                "snapshot_storage": {
                    "available": dir_available,
                    "writable": dir_writable,
                    "custom_dir_configured": bool((os.getenv("SANCHAY_SNAPSHOT_DIR") or "").strip()),
                },
                "collector_ready": bool(snap_idx_ok and ext_idx_ok and cand_idx_ok and dir_writable and enabled_cnt > 0),
                "scheduling": get_intelligence_schedule_config(),
            },
        }
    )


def get_intelligence_schedule_config() -> Dict[str, Any]:
    """
    Read configurable intelligence scheduling settings (strictly disabled & dry-run by default).
    """
    enabled = (os.getenv("SANCHAY_INTELLIGENCE_SCHEDULE_ENABLED") or "false").strip().lower() in {"1", "true", "yes"}
    dry_run = (os.getenv("SANCHAY_INTELLIGENCE_SCHEDULE_DRY_RUN") or "true").strip().lower() not in {"0", "false", "no"}
    try:
        interval_hours = max(1, min(8760, int(os.getenv("SANCHAY_INTELLIGENCE_INTERVAL_HOURS", "168"))))
    except ValueError:
        interval_hours = 168
    try:
        batch_limit = max(1, min(MAX_PIPELINE_BATCH_LIMIT, int(os.getenv("SANCHAY_INTELLIGENCE_BATCH_LIMIT", "5"))))
    except ValueError:
        batch_limit = 5
    return {
        "enabled": enabled,
        "dry_run": dry_run,
        "interval_hours": interval_hours,
        "batch_limit": batch_limit,
        "mode": "scheduled_cron_tick" if enabled else "disabled_manual_only",
    }


def run_scheduled_intelligence_tick(
    *,
    registry_col=None,
    snapshot_col=None,
    extraction_col=None,
    candidate_col=None,
    schemes_col=None,
    free_benefits_col=None,
    run_col=None,
    lock_col=None,
    audit_col=None,
    snapshot_dir: Optional[Path] = None,
    transport: Optional[httpx.BaseTransport] = None,
) -> Dict[str, Any]:
    """
    Execute a scheduled collection tick ONLY when explicitly enabled via environment configuration.
    Fails closed (no-op) when disabled, and respects dry-run and bounded batch limits.
    """
    cfg = get_intelligence_schedule_config()
    if not cfg["enabled"]:
        return {
            "status": "skipped_schedule_disabled",
            "schedule": cfg,
            "sources_attempted": 0,
        }
    return run_intelligence_pipeline_batch(
        limit=cfg["batch_limit"],
        dry_run=cfg["dry_run"],
        transport=transport,
        registry_col=registry_col,
        snapshot_col=snapshot_col,
        extraction_col=extraction_col,
        candidate_col=candidate_col,
        schemes_col=schemes_col,
        free_benefits_col=free_benefits_col,
        run_col=run_col,
        lock_col=lock_col,
        audit_col=audit_col,
        snapshot_dir=snapshot_dir,
    )


def _run_cli(argv: Optional[List[str]] = None) -> int:
    """Safe bounded CLI runner for scheduled or manual operator invocation (defaults to dry-run)."""
    parser = argparse.ArgumentParser(
        prog="python -m app.services.intelligence_pipeline",
        description="Run bounded Stage 2 Intelligence Pipeline batch (dry-run by default).",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=5,
        help=f"Maximum due approved sources to process (1..{MAX_PIPELINE_BATCH_LIMIT}).",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        default=False,
        help="Run in strictly read-only dry-run mode (default unless --execute-live is specified).",
    )
    parser.add_argument(
        "--execute-live",
        action="store_true",
        default=False,
        help="Explicitly authorize non-dry-run batch execution across already-approved enabled sources.",
    )
    parser.add_argument(
        "--scheduled-tick",
        action="store_true",
        default=False,
        help="Run controlled scheduled tick (no-op unless SANCHAY_INTELLIGENCE_SCHEDULE_ENABLED=true).",
    )
    args = parser.parse_args(argv)

    if args.dry_run and args.execute_live:
        print(json.dumps({"error": "Conflicting flags: cannot combine --dry-run and --execute-live."}))
        return 2
    if args.limit < 1 or args.limit > MAX_PIPELINE_BATCH_LIMIT:
        print(json.dumps({"error": f"Invalid --limit {args.limit}; must be between 1 and {MAX_PIPELINE_BATCH_LIMIT}."}))
        return 2

    eff_dry_run = not args.execute_live
    try:
        from app.database import init_db
        if os.getenv("MONGODB_URI") or os.getenv("SANCHAY_CLI_INIT_DB", "true").lower() == "true":
            init_db()
        if args.scheduled_tick:
            res = run_scheduled_intelligence_tick()
        else:
            res = run_intelligence_pipeline_batch(limit=args.limit, dry_run=eff_dry_run)
        print(json.dumps(sanitize_mongo_value(res), indent=2, default=str))
        return 1 if res.get("status") in {"failed", "lease_lost"} else 0
    except Exception as exc:
        print(json.dumps({"error": str(exc)}))
        return 1


if __name__ == "__main__":
    sys.exit(_run_cli())
