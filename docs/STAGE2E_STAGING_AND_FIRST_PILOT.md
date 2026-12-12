# SANCHAY Stage 2E — Staging Verification & First Controlled Government Data Pilot Guide

This runbook documents how to stand up an isolated **staging** environment for SANCHAY's Government Data Intelligence Engine, verify real MongoDB replica-set ACID transactions and persistent snapshot storage, and safely execute the first two-source controlled pilot (**PPF** and **SSY** from National Savings Institute `www.nsiindia.gov.in`).

> [!IMPORTANT]
> Never reuse production `MONGODB_URI`, production `ADMIN_API_KEY`, or production user databases in staging. Never auto-enable all 169 seeded sources or auto-approve candidate updates.

---

## 1. Staging Architecture (Beginner-Friendly Overview)

The Stage 2 Intelligence Pipeline keeps **raw scraped source pages**, **proposed change candidates**, and the **live citizen catalog (`schemes` / `free_benefits`)** strictly separated behind safety gates:

1. **Source Collector (`source_collector.py`):** Fetches ONLY sources where `enabled=true`, `crawl_allowed=true`, and `verification_state="approved_for_collection"`. Enforces SSRF protection, DNS IP pinning, TLS validation, `robots.txt` rules, and >= 5-second same-domain spacing.
2. **Immutable Snapshot Store (`snapshot_store.py`):** Saves raw downloaded bytes to disk (`SANCHAY_SNAPSHOT_DIR`) named by their **SHA-256 fingerprint** (think of SHA-256 as a unique digital wax seal — if even 1 byte changes, the fingerprint changes). Metadata in MongoDB (`source_snapshots`) is written *after* the disk file is safely written and checksum-verified.
3. **Deterministic Document Extractor (`document_extractor.py`) & Change Detector (`change_detector.py`):** Parses HTML/PDF text in bounded memory/subprocess limits and detects meaningful changes (interest/benefit values, age, income, deadlines, lifecycle, documents, URLs) without guessing or inventing missing fields.
4. **Candidate Queue & Evidence Validator (`candidate_generator.py`, `evidence_validator.py`):** Stages proposed edits in `candidate_updates` with `approval_status="pending_review"`. Public citizen endpoints (`/api/schemes/...`) **cannot see pending candidates**.
5. **Human Review & Transactional Approval (`candidate_review.py`, `/admin/review`):** Requires an administrator to inspect source evidence and click Approve/Reject. Approval updates `candidate_updates`, inserts an immutable `SchemeVersion`, writes `audit_logs`, and updates `schemes` inside **one atomic database transaction**.

```
[Admin Pre-Flight] -> [Admin Source Approval] -> [Collector + Disk Snapshot (SHA-256)]
                                                            |
                                                            v
[Public /api/schemes] <--(Atomic MongoDB Tx)-- [Human Review /admin/review] <-- [Extract + Diff + Candidate Queue]
```

---

## 2. MongoDB Replica-Set Requirements

### Why a Replica Set Is Required (Plain-English Explanation)
- A **standalone MongoDB server** saves one document at a time. If the server crashes halfway through approving a scheme update, the scheme could change without recording the `audit_logs` or `scheme_versions` history.
- A **MongoDB Replica Set** (multi-node cluster or MongoDB Atlas M0/Flex/Dedicated cluster) supports **multi-document ACID transactions**: either *all four collections* (`candidate_updates`, `scheme_versions`, `schemes`/`free_benefits`, `audit_logs`) succeed together, or *all of them roll back cleanly*.
- Stage 2C **fails closed** (`HTTP 503 TransactionUnavailableError`) if `supports_mongo_transactions()` sees a standalone database.

### Staging Database Requirements
- **Isolated Cluster:** Separate free/staging MongoDB Atlas cluster or isolated local replica set (`rs0`) — **never** the production cluster.
- **Exact Database Name:** `sanchay_staging_db` (hard-checked by staging tests; production names like `sanchay_db` are rejected).
- **Separate User:** Dedicated database user with read/write access *only* to `sanchay_staging_db`.

### How to Obtain a Dedicated Staging Connection String Safely
1. Log in to MongoDB Atlas (a non-production project or staging organization).
2. Create a dedicated cluster (even an M0 Atlas cluster supports replica-set sessions & transactions).
3. Create a dedicated database user (e.g., `sanchay_staging_svc`) with role `readWrite@sanchay_staging_db`.
4. Restrict network access / IP allowlist to your staging host or CI/developer IP.
5. Copy the `mongodb+srv://...` connection string into your local/staging `.env` (never commit `.env` into Git).

---

## 3. Secure Staging Environment Setup

Generate strong staging secrets locally using Python (never copy production keys or use placeholders):

```powershell
# Generate a 48-byte URL-safe random ADMIN_API_KEY (>= 32 chars required)
python -c "import secrets; print(secrets.token_urlsafe(36))"
```

Configure these variables in your staging runtime / backend `.env` (never commit real values):

```env
MONGODB_URI=mongodb+srv://<staging_user>:<staging_password>@<staging-cluster>.mongodb.net/?retryWrites=true&w=majority
DATABASE_NAME=sanchay_staging_db

# Isolated Stage 2 integration test guardrails
STAGING_MONGODB_URI=mongodb+srv://<staging_user>:<staging_password>@<staging-cluster>.mongodb.net/?retryWrites=true&w=majority
STAGING_DATABASE_NAME=sanchay_staging_db
SANCHAY_ENABLE_STAGING_MONGO_TESTS=true
SANCHAY_STAGING_AUTHORIZED=true

# Admin Auth & CORS Hardening
ADMIN_API_KEY=<GENERATED_MIN_32_CHAR_RANDOM_SECRET>
SANCHAY_ADMIN_REVIEWER_ID=stage2e-admin-operator
ALLOW_DEV_ADMIN_KEY=false
ALLOWED_CORS_ORIGINS=https://staging.sanchay.example

# Persistent Snapshot Storage & Collector User-Agent
SANCHAY_SNAPSHOT_DIR=/var/data/sanchay/snapshots
SANCHAY_COLLECTOR_USER_AGENT=SANCHAY-GovDataBot/1.0
```

---

## 4. Persistent Snapshot Storage Configuration

1. **Dedicated Volume:** Mount a persistent disk / volume at `SANCHAY_SNAPSHOT_DIR` (for example `/var/data/sanchay/snapshots` on Render/VM or a persistent staging folder locally). Ephemeral container filesystems lose snapshot artifacts on restart.
2. **Shared Across Web & Worker Processes:** If staging separates the FastAPI web app and scheduled CLI collector worker into two containers, **both containers must mount the exact same persistent volume** at `SANCHAY_SNAPSHOT_DIR` so the web API's `/validate-evidence` and health check can read artifacts written by the worker.
3. **Permissions & Verification:**
   - Restrict directory permissions to the app service user (`0750` for dirs, `0644` for immutable artifacts).
   - Never embed raw PDF or binary document bytes into MongoDB documents or JSON stores (`content_excerpt` stays `null` for `application/pdf`).
4. **Retention & Backups:**
   - Do not delete historical snapshots; content-addressed storage (`<source_id>/<sha256>.<ext>`) automatically deduplicates identical fetches.
   - Include `SANCHAY_SNAPSHOT_DIR` in daily staging/prod filesystem snapshots alongside MongoDB backups so database `storage_reference` pointers always resolve to files on disk.

---

## 5. Integration & Regression Test Instructions

### A. Offline Stage 2A–2E Regression Suite (No Staging DB Required)
Run from `backend/` using the project virtual environment:

```powershell
$env:PYTHONDONTWRITEBYTECODE="1"
$env:MONGODB_URI=""
$env:GEMINI_API_KEY=""
C:\Users\lovek\OneDrive\clonesanchay\SANCHAY\backend\venv\Scripts\python.exe -m pytest `
  tests/test_stage2e_pilot_and_failure_recovery.py `
  tests/test_stage2d_operational_readiness.py `
  tests/test_stage2d_staging_integration.py `
  tests/test_stage2c_human_review.py `
  tests/test_stage2b2b_orchestration.py `
  tests/test_stage2b2_intelligence_pipeline.py `
  tests/test_stage2b_collector_pipeline.py `
  tests/test_source_registry_stage2a.py `
  tests/test_api.py `
  tests/test_stage1b_scheme_foundation.py -v
```

### B. Real Isolated Staging MongoDB Integration Suite (`pytest -m staging_mongo`)
Run **only** after setting `STAGING_MONGODB_URI`, `STAGING_DATABASE_NAME=sanchay_staging_db`, `SANCHAY_ENABLE_STAGING_MONGO_TESTS=true`, `SANCHAY_STAGING_AUTHORIZED=true`, and `SANCHAY_SNAPSHOT_DIR`:

```powershell
$env:PYTHONDONTWRITEBYTECODE="1"
C:\Users\lovek\OneDrive\clonesanchay\SANCHAY\backend\venv\Scripts\python.exe -m pytest -m staging_mongo -v
```

*Optional Standalone Fail-Closed Check:* Set `STAGING_STANDALONE_MONGODB_URI` to a separate disposable standalone `mongod` instance to also execute `test_staging_standalone_mongo_fails_closed` (`HTTP 503 TransactionUnavailableError` verification).

---

## 6. PPF & SSY Source Approval Procedure (Mandatory Human Gate)

The first controlled pilot is strictly restricted to these two **National Savings Institute (NSI)** sources:

| Pilot Scheme | Source ID | Registered URL | Scheme ID Mapping |
|---|---|---|---|
| Public Provident Fund (PPF) | `src_in_www_nsiindia_gov_in_3bfea87eb5` | `https://www.nsiindia.gov.in/InternalPage.aspx?Id_Pk=39` | `ppf_001` |
| Sukanya Samriddhi Yojana (SSY) | `src_in_www_nsiindia_gov_in_5ac9937645` | `https://www.nsiindia.gov.in/InternalPage.aspx?Id_Pk=89` | `ssy_001` |

### Step 1 — Run Read-Only Technical Pre-Flight (Does NOT Enable Collection)
Start the staging backend and run pre-flight sequentially (5+ second same-domain spacing is enforced automatically):

```powershell
$headers = @{ "X-Admin-Key" = $env:ADMIN_API_KEY }

# Check PPF source
Invoke-RestMethod -Method Post `
  -Uri "http://127.0.0.1:8005/api/admin/sources/src_in_www_nsiindia_gov_in_3bfea87eb5/check-access" `
  -Headers $headers

# Check SSY source
Invoke-RestMethod -Method Post `
  -Uri "http://127.0.0.1:8005/api/admin/sources/src_in_www_nsiindia_gov_in_5ac9937645/check-access" `
  -Headers $headers
```

### Step 2 — Inspect Pre-Flight Report & Official Terms Before Approving
Confirm **every** condition holds before proceeding:
- `official_domain_valid == true` (`www.nsiindia.gov.in`)
- `technical_accessible == true` and `robots_allowed == true`
- `likely_js_spa_shell == false` (ASP.NET `.aspx` pages return real server-rendered HTML, not an empty JS shell)
- `recommended_collection_method == "http_html"`
- Official portal Terms of Use / Copyright policy reviewed manually (`terms_review_required`) with no prohibition on automated informational retrieval at >= 5s spacing.

### Step 3 — Explicit Administrator Policy Approval (One Source at a Time)
Only after human verification, explicitly transition `ppf` and `ssy`:

```powershell
$headers = @{ "X-Admin-Key" = $env:ADMIN_API_KEY; "Content-Type" = "application/json" }
$body = @{
  verification_state = "approved_for_collection"
  collection_method = "http_html"
  crawl_allowed = $true
  min_delay_seconds = 5
  requires_agreement = $false
  terms_reviewed = $true
  enabled = $true
  notes = "Stage 2E human-approved NSI pilot source after pre-flight and terms review."
} | ConvertTo-Json

Invoke-RestMethod -Method Patch `
  -Uri "http://127.0.0.1:8005/api/admin/sources/src_in_www_nsiindia_gov_in_3bfea87eb5/access-policy" `
  -Headers $headers -Body $body

Invoke-RestMethod -Method Patch `
  -Uri "http://127.0.0.1:8005/api/admin/sources/src_in_www_nsiindia_gov_in_5ac9937645/access-policy" `
  -Headers $headers -Body $body
```

All other **167 seeded sources** must remain `enabled=false` and `verification_state="pending_access_check"`.

---

## 7. First Controlled Collection Procedure

1. **Verify Dry-Run First (Zero Mutations, Zero HTTP Fetches):**
   ```powershell
   python -m app.services.intelligence_pipeline --limit 2
   ```
   Confirm only the 2 approved pilot sources appear as due.
2. **Execute Bounded Baseline Collection:**
   ```powershell
   python -m app.services.intelligence_pipeline --limit 2 --execute-live
   ```
   *(Or `POST /api/admin/intelligence/run` with `{"dry_run": false, "limit": 2}`).*
   - **Expected Baseline Outcome:** First collection creates immutable snapshots, extracts readable text sections, records an initial extraction baseline, and **generates 0 spurious change candidates**.
3. **Subsequent Collection (Scheduled or Manual After Cadence):**
   - Only when a later official NSI revision differs materially from the stored baseline snapshot will `candidate_updates` receive `pending_review` proposals.

---

## 8. Candidate Review Procedure (`/admin/review`)

1. Open `https://<staging-frontend>/admin/review` in your browser.
2. Enter your staging `ADMIN_API_KEY` and operator label in memory (credentials are never written to `localStorage`).
3. Inspect each `pending_review` candidate:
   - Click **Validate Evidence** (`POST /api/admin/candidates/{candidate_id}/validate-evidence`) to verify SHA-256 disk integrity, extraction match, freshness, and allowed field path.
   - Read the side-by-side **Live Catalog Value**, **Proposed Value**, **Evidence Excerpt**, and clickable **Source URL / Snapshot provenance**.
4. **Substantive Human Decision:**
   - **Approve:** Check the substantive verification confirmation box, write detailed `review_notes`, and approve (`SchemeVersion` + audit event + `schemes` update commit atomically; verify via `GET /api/schemes/ppf_001` or `GET /api/schemes/ssy_001`).
   - **Reject:** Record clear `review_notes`; verify public catalog remains unchanged.

---

## 9. Rollback & Recovery (Without Deleting History)

- **Interrupted Collector / Stuck Lock:** Run `POST /api/admin/intelligence/reconcile-stale-runs` (or `reconcile_stale_collector_runs()`). Only once the `collector_locks` TTL expires, abandoned `running` runs safely transition to `interrupted_stale_lock` while keeping `CollectorRun` and `audit_logs` intact.
- **HTTP 403 / 429 / Degraded Source:** Collector stops immediately without retry loops (`403` downgrades `collection_method="manual_only"`; `429` records `backoff_until` honoring `Retry-After`). Do **not** manually clear backoff without investigating.
- **Bad Catalog Approval Recovery:** Never edit MongoDB directly or delete `scheme_versions`. Submit a corrective candidate or administrator review entry referencing the previous `SchemeVersion.before_snapshot` so every state change remains auditable.

---

## 10. Operational Monitoring

Use the authenticated read-only endpoints (surfaced in the **Operations Summary** panel at `/admin/review`):
- `GET /api/admin/intelligence/health`: Reports enabled/disabled source counts, `429` / backed-off / degraded counts, running & interrupted jobs, snapshot count, missing artifact warnings, OCR-required count, pending candidate backlog, failed recovery count, MongoDB replica-set transaction status, and unique-index readiness.
- `GET /api/admin/intelligence/runs?limit=25`: Paginated `CollectorRun` audit history.

---

## 11. Repeating India-Wide Onboarding (States, UTs & Central)

The Stage 2 registry already covers Central Government portals plus state/UT jurisdictions across India (169 total seeded entries, with canonical normalization for all 28 States and 8 Union Territories). After PPF and SSY pass full staging verification:
1. Select the next small batch (2–5 high-value Central or State/UT sources).
2. Run pre-flight (`POST /api/admin/sources/{id}/check-access`).
3. Verify official terms, SPA vs server-rendered HTML suitability, and `associated_scheme_ids`.
4. Approve policy explicitly per source, capture a clean baseline before change detection, and never display "real-time" labels for periodically checked datasets (always surface `Last Verified Date`, `Last Checked`, or `Needs manual review`).

---

## 12. Known Limitations & Production-Readiness Checklist

### Known Limitations
- JavaScript-rendered SPA portals (e.g., React/Angular shells without server-rendered HTML) are flagged `likely_js_spa_shell=true` and kept `manual_only` by design.
- Scanned or image-only PDFs set `needs_ocr_review=true` and require human transcription rather than automated guessing.
- WAF/bot protection or HTTP `403` on `.gov.in` domains requires manual verification; SANCHAY never bypasses access controls.

### Mandatory Checklist Before Any Future Production Promotion
- [ ] Dedicated Atlas replica-set staging DB (`sanchay_staging_db`) tested cleanly with `pytest -m staging_mongo` (`0 failed`, `0 skipped`).
- [ ] Shared persistent `SANCHAY_SNAPSHOT_DIR` volume verified across process restarts and API + worker containers.
- [ ] Real PPF & SSY pre-flight executed by authorized operator; terms reviewed; explicit admin approvals logged.
- [ ] Baseline + delta + human review + public API check completed in staging.
- [ ] Production `.env` hardened (`ALLOW_DEV_ADMIN_KEY=false`, >= 32-char `ADMIN_API_KEY`, explicit `ALLOWED_CORS_ORIGINS`, persistent snapshot disk, replica-set MongoDB).
