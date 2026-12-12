# SANCHAY Stage 2D — Lightweight Staging & Scheduling Operations Guide

This document describes how to run the SANCHAY Government Data Intelligence Pipeline cleanly in an isolated **staging** environment using the existing CLI and authenticated admin APIs without adding external broker infrastructure.

---

## 1. Isolated Staging Environment Requirements

- **Separate Database:** Set `MONGODB_URI` to a dedicated non-production MongoDB **Replica Set or Atlas cluster** (`DATABASE_NAME=sanchay_staging_db`). Replica-set ACID transactions are mandatory for Stage 2C catalog-mutating candidate approvals (`supports_mongo_transactions()`).
- **Separate Credentials:** Generate a unique >= 32-character random `ADMIN_API_KEY`, set `ALLOW_DEV_ADMIN_KEY=false`, configure `SANCHAY_ADMIN_REVIEWER_ID`, and specify explicit `ALLOWED_CORS_ORIGINS` (never use `*` with credentials or placeholder keys).
- **Persistent Snapshot Storage (`SANCHAY_SNAPSHOT_DIR`):** Point `SANCHAY_SNAPSHOT_DIR` to a persistent mounted disk shared by the FastAPI web service and scheduled worker (ephemeral container disks lose raw snapshot bytes on restart).

---

## 2. Lightweight Scheduling Invocation

- **Suggested Initial Cadence:** Weekly (`checking_frequency_hours=168`) or once per 12h/24h for bounded catch-up across verified pilot sources only (`--limit 5`, max `25`).
- **Dry-Run Default (CLI):**
  ```bash
  python -m app.services.intelligence_pipeline --limit 5
  ```
- **Explicit Live Execution (CLI — run only after manual access verification & source enablement):**
  ```bash
  python -m app.services.intelligence_pipeline --limit 5 --execute-live
  ```
- **Authenticated HTTP Execution API:**
  - `POST /api/admin/intelligence/run` with `X-Admin-Key` header (`dry_run: true` default; requires explicit `{"dry_run": false, "limit": 5}` for live execution).
  - Runs asynchronously inside FastAPI's threadpool (`run_in_threadpool`). Neither the CLI nor API bypasses `enabled=true`, `crawl_allowed=true`, `verification_state="approved_for_collection"`, or SSRF/robots safety gates.

---

## 3. Overlap Prevention, Backoff & Recovery

- **Global & Per-Source Lease Locks (`collector_locks`):** `stage2b_collector_global` prevents concurrent batch runs (`skipped_locked` returned if held); `stage2b_source:{source_id}` prevents two workers colliding on the same source.
- **Retry & Exponential Backoff:** Transient timeouts/5xx retry conservatively with per-domain `>= 5s` floor; HTTP `429` and persistent `5xx`/`403`/`404` failures record `backoff_until`, `consecutive_failures`, and `degraded` state via `record_collection_outcome` without mutating approved catalogs.
- **Stale Run Reconciliation:** `reconcile_stale_collector_runs` (and `POST /api/admin/intelligence/reconcile-stale-runs`) safely transitions abandoned `running` `CollectorRun` rows to `interrupted_stale_lock` only after verifying `stage2b_collector_global` is absent or expired.

---

## 4. Operational Monitoring & Review Workflow

- **Read-Only Monitoring Endpoints (`X-Admin-Key` required):**
  - `GET /api/admin/intelligence/health` — active/enabled/disabled/backed-off/`429` source counts, run status counters, snapshot/extraction/OCR counts, candidate queue backlog, index readiness, storage availability, and replica-set transaction status.
  - `GET /api/admin/intelligence/runs` — paginated `CollectorRun` history.
- **Human Review Console (`/admin/review`):** Displays telemetry cleanly, keeps credentials strictly in volatile memory, and never provides source-enablement or live-collection triggers.
