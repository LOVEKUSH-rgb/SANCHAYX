"""Stage 2B.2b Automated Government Data Intelligence Pipeline Orchestrator."""

import datetime
import random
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
    get_schemes_collection,
    get_snapshot_unique_index_error,
    get_source_registry_collection,
    get_source_snapshots_collection,
    is_candidate_updates_unique_index_ready,
    is_extracted_docs_unique_index_ready,
    is_mongodb_active,
    is_snapshot_unique_index_ready,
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
from app.services.serialization import sanitize_mongo_doc
from app.services.snapshot_store import get_latest_snapshot_for_source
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
