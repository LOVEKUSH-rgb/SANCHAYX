# SANCHAY Stage 2F — Beginner-Friendly Staging Operations & Live Pilot Manual

This step-by-step manual walks a new operator through setting up a completely **isolated staging environment** on MongoDB Atlas, securing staging secrets, running the real replica-set ACID transaction tests, and executing SANCHAY's first controlled live government-data pilot (**PPF** and **SSY**).

> [!CAUTION]
> **Never** connect staging tools or integration tests to your production cluster, **never** copy production credentials into staging, and **never** commit `.env` or `.env.staging` files into Git. `.gitignore` automatically ignores `.env`, `.env.*`, `backend/.env`, `backend/.env.*`, `backend/data/snapshots/`, and `backend/data/staging_snapshots/`.

---

## 1. MongoDB Atlas Staging Cluster Setup (Beginner Walkthrough)

### Why You Need a Dedicated Staging Cluster
- **Isolation:** If a test crashes or needs resetting, it never affects real citizen users.
- **Replica-Set ACID Transactions:** MongoDB Atlas clusters (even the free **M0 Sandbox** tier) automatically run as a **3-node Replica Set**. That is what lets Stage 2C commit a candidate approval across four collections (`candidate_updates`, `scheme_versions`, `schemes`, `audit_logs`) together—or roll them all back cleanly if anything fails.

### Step-by-Step Creation
1. **Sign in to MongoDB Atlas** in your browser and choose or create a **Staging Project** (separate from Production).
2. **Create a Cluster:**
   - Plan: **M0 Sandbox (Free tier)** is sufficient for staging verification (**\$0/month** cost; confirm on screen before clicking Create).
   - Cloud Provider & Region: Choose **AWS Mumbai (`ap-south-1`)** (or the closest region to your staging server).
   - Cluster Name: `sanchay-staging-cluster`.
3. **Create a Dedicated Database User:**
   - Go to **Database Access -> Add New Database User**.
   - Username: `sanchay_staging_user`.
   - Generate a strong random password (save it temporarily in your password manager—never in code).
   - Built-in Role / Specific Privilege: Grant **`readWrite`** on database **`sanchay_staging_db`** ONLY (do not grant access to `sanchay_db`).
4. **Configure Network Access (IP Allowlist):**
   - Go to **Network Access -> Add IP Address**.
   - During local/CI staging verification, allow only your specific workstation IP or staging host outbound IPs (avoid `0.0.0.0/0` where possible).
5. **Copy Your Staging Connection String:**
   - Click **Connect -> Drivers -> Python**.
   - Copy the `mongodb+srv://...` URI and replace `<password>` with your `sanchay_staging_user` password.

---

## 2. Secure Environment Configuration & Admin Key Generation

Run this locally in PowerShell inside `SANCHAY-stage2a` to create a local, Git-ignored `backend/.env.staging` (never committed):

```powershell
# Generate a strong >= 32-character random ADMIN_API_KEY (without printing it in Git files)
C:\Users\lovek\OneDrive\clonesanchay\SANCHAY\backend\venv\Scripts\python.exe -c "import secrets; print('ADMIN_API_KEY=' + secrets.token_urlsafe(36))"
```

Place these staging-only values in `backend/.env.staging` (or inject them into your terminal session / staging host secret manager):

```env
ENVIRONMENT=staging
MONGODB_URI=mongodb+srv://sanchay_staging_user:<STAGING_PASSWORD>@sanchay-staging-cluster.example.mongodb.net/?retryWrites=true&w=majority
DATABASE_NAME=sanchay_staging_db

# Strict opt-in flags required by pytest -m staging_mongo
STAGING_MONGODB_URI=mongodb+srv://sanchay_staging_user:<STAGING_PASSWORD>@sanchay-staging-cluster.example.mongodb.net/?retryWrites=true&w=majority
STAGING_DATABASE_NAME=sanchay_staging_db
SANCHAY_ENABLE_STAGING_MONGO_TESTS=true
SANCHAY_STAGING_AUTHORIZED=true

# Staging Admin Authentication (ephemeral memory on frontend, >= 32 chars on backend)
ADMIN_API_KEY=<PASTE_GENERATED_TOKEN_URLS_36_HERE>
SANCHAY_ADMIN_REVIEWER_ID=stage2f-staging-operator
ALLOW_DEV_ADMIN_KEY=false
ALLOWED_CORS_ORIGINS=http://127.0.0.1:3003,http://localhost:3003

# Durable Snapshot Storage & Bot Identity
SANCHAY_SNAPSHOT_DIR=C:/sanchay-staging-data/snapshots
SANCHAY_COLLECTOR_USER_AGENT=SANCHAY-GovDataBot/1.0
```

> [!NOTE]
> The integration test suite explicitly **refuses to run** if `STAGING_DATABASE_NAME` is not `sanchay_staging_db`, if `STAGING_MONGODB_URI` is missing, or if the hostname matches `PRODUCTION_MONGODB_URI`.

---

## 3. Persistent Snapshot Storage (`SANCHAY_SNAPSHOT_DIR`)

1. **Create a durable directory outside Git:**
   - Locally / Windows staging VM: e.g., `C:\sanchay-staging-data\snapshots`.
   - Cloud containers (e.g., Render): attach a **Persistent Disk** mounted at `/var/data/sanchay/snapshots` (note: Render persistent disks typically incur small monthly per-GB billing; confirm pricing before attaching).
2. **Shared Web + Worker Requirement:** If FastAPI (`uvicorn`) and scheduled collector (`python -m app.services.intelligence_pipeline`) run in **two separate containers**, both containers must mount the **same shared persistent volume** at `SANCHAY_SNAPSHOT_DIR`. Otherwise the web UI will report `"missing_snapshot_artifact"` when validating evidence.
3. **Storage Guarantees:**
   - Artifacts are written to a unique temp file first, fsynced, atomically promoted without overwriting existing hashes, and checksum-verified (`SHA-256`) **before** MongoDB metadata is inserted.
   - Binary PDFs never leak raw binary bytes into `source_snapshots.content_excerpt`.

---

## 4. Running Real Staging Database Integration Tests (`Phase B`)

Once your staging variables are loaded in the shell session (without printing secrets):

```powershell
Set-Location C:\Users\lovek\OneDrive\clonesanchay\SANCHAY-stage2a\backend
$env:PYTHONDONTWRITEBYTECODE="1"
C:\Users\lovek\OneDrive\clonesanchay\SANCHAY\backend\venv\Scripts\python.exe -m pytest -m staging_mongo -v
```

What this verifies on your real Atlas cluster (`sanchay_staging_db`):
- `db_mod.init_db()` and unique index readiness (`source_snapshots`, `extracted_documents`, `candidate_updates`, `scheme_versions`).
- End-to-end collection -> SHA-256 snapshot -> extraction -> candidate generation -> public API isolation (`pending` hidden).
- Multi-document transaction atomic commit + rollback on audit failure + rollback on drifted catalog condition + duplicate conflict (`409`) + concurrent thread race (`1 approved, 1 conflict`).
- Unique fixture cleanup deleting **only** the `stgtest_*` synthetic test documents created by the test.

*(Optional)* To also verify fail-closed `HTTP 503 TransactionUnavailableError` on a disposable standalone `mongod`, set `$env:STAGING_STANDALONE_MONGODB_URI="mongodb://127.0.0.1:27019"` and run the same command.

---

## 5. Starting the Staging Backend & Admin Console (`Phase D`)

Start the backend pointing ONLY to staging:

```powershell
Set-Location C:\Users\lovek\OneDrive\clonesanchay\SANCHAY-stage2a\backend
C:\Users\lovek\OneDrive\clonesanchay\SANCHAY\backend\venv\Scripts\uvicorn app.main:app --host 127.0.0.1 --port 8005
```

Start the frontend against `http://127.0.0.1:8005` (`npm run dev -- --port 3003`), then open:
`http://127.0.0.1:3003/admin/review`

Log in by entering your staging `ADMIN_API_KEY` (stored strictly in React in-memory state—refreshing the browser tab locks the console cleanly).

---

## 6. Executing PPF & SSY Pre-Flight & Human Approval (`Phase E`)

In `/admin/review`, look at the **Controlled Pilot Source Gate (PPF & SSY Only)** panel:
- **PPF:** `src_in_www_nsiindia_gov_in_3bfea87eb5` -> `https://www.nsiindia.gov.in/InternalPage.aspx?Id_Pk=39` (`ppf_001`)
- **SSY:** `src_in_www_nsiindia_gov_in_5ac9937645` -> `https://www.nsiindia.gov.in/InternalPage.aspx?Id_Pk=89` (`ssy_001`)

1. Click **Run Read-Only Pre-Flight** for PPF, wait for completion, then click **Run Read-Only Pre-Flight** for SSY (the backend enforces `>= 5s` spacing automatically on `www.nsiindia.gov.in`).
2. Verify in the Pre-Flight box for **both** sources:
   - `accessible=true`, `domain=true`, `robots=true`
   - `SPA shell: false` and `Recommended: http_html`
   - Manually read NSI website Terms / Copyright rules in a browser tab before proceeding.
3. For each source individually, enter substantive review notes, tick `"I verified official domain, robots.txt, HTML suitability, scheme mapping, and terms"`, and click **Approve Source Policy**.
4. Confirm on the **Operations Summary** card that `Sources (Enabled / Dis.)` reads **`2 / 167`** (all other 167 seeded sources stay disabled).

---

## 7. First Controlled Live Collection (`Phase F`)

Run a dry run first, then execute bounded baseline collection (`--limit 2`):

```powershell
Set-Location C:\Users\lovek\OneDrive\clonesanchay\SANCHAY-stage2a\backend
# 1. Dry-run preview (zero HTTP requests, zero DB writes)
C:\Users\lovek\OneDrive\clonesanchay\SANCHAY\backend\venv\Scripts\python.exe -m app.services.intelligence_pipeline --limit 2

# 2. First bounded live collection (establishes initial baseline; 0 false candidates)
C:\Users\lovek\OneDrive\clonesanchay\SANCHAY\backend\venv\Scripts\python.exe -m app.services.intelligence_pipeline --limit 2 --execute-live
```

Wait at least the configured frequency (`168h` or your staging re-check schedule) before running a follow-up check. Only real page updates generate `pending_review` candidates.

---

## 8. Candidate Review, Transactional Approval & Public API Check (`Phases G–H`)

1. In `/admin/review`, click **Validate Evidence** on any pending PPF or SSY candidate.
2. Compare **Live Catalog Value** vs **Proposed Value** and read the **Source URL / Evidence Excerpt**.
3. Either **Approve** (requires confirmation checkbox + notes) or **Reject** (never mutates the public catalog).
4. Verify live public endpoints reflect approved data while keeping pending/rejected data hidden:
   - `GET http://127.0.0.1:8005/api/schemes/ppf_001`
   - `GET http://127.0.0.1:8005/api/schemes/ssy_001`

---

## 9. Monitoring, Recovery & Troubleshooting (`Phases I & K`)

- **Operations Summary Telemetry:** Shows `Enabled / Disabled Sources`, `Latest Collector Run`, `429 / Backoff / Degraded` counts, `Snapshots / OCR / Missing Artifacts`, `Pending / Evidence / Recovery`, `Active locks`, and `Mongo Transactions` (`Ready (Replica Set)`).
- **Stuck Lock / Crashed Worker:** Click **Reconcile Stale Runs** in `/admin/review` (or `POST /api/admin/intelligence/reconcile-stale-runs`). Abandoned runs wait until `collector_locks` TTL expires and then cleanly transition to `interrupted_stale_lock` without deleting audit logs.
- **HTTP 403 / 429:** Collector automatically pauses (`429` honors `Retry-After`; `403` sets `manual_only`). Never delete audit history or bypass WAF protections.
- **Standalone MongoDB Error (`HTTP 503`):** Check that `STAGING_MONGODB_URI` points to an Atlas cluster or local `rs0` replica set—not a standalone `mongod` node.

---

## 10. Costs, Dependencies & Remaining Limitations

- **External Dependencies & Cost:** MongoDB Atlas M0 Sandbox is **\$0/month** (free tier). Persistent cloud disk mounts (e.g., Render Disks for `SANCHAY_SNAPSHOT_DIR`) and paid compute tiers carry hosting fees—always approve provider/region/cost before provisioning cloud resources.
- **Remaining Technical Limitations:** JavaScript SPA portals (`likely_js_spa_shell=true`) and image/scanned PDFs (`needs_ocr_review=true`) intentionally stay behind manual human review rather than guessing extracted text. Public UI labels display explicit verification dates and check status rather than claiming live real-time government synchronization.
