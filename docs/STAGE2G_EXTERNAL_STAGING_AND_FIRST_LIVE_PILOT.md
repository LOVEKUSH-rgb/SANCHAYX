# SANCHAY Stage 2G — External Staging Setup & First Live Pilot Execution Guide

This guide explains exactly what has already been prepared locally on your computer for Stage 2G, what external Atlas steps only you can approve/complete, and the exact commands to finish real staging verification and the PPF/SSY pilot.

---

## 1. What Stage 2G Already Prepared Safely on Your Machine

1. **Git-Ignored Local Staging Config (`backend/.env.staging`):**
   - Created cleanly inside `SANCHAY-stage2a\backend\.env.staging` and confirmed ignored by `.gitignore` (`git check-ignore -q backend/.env.staging` passes).
   - Pre-configured with:
     - `ENVIRONMENT=staging`, `PORT=8005`
     - `DATABASE_NAME=sanchay_staging_db`, `STAGING_DATABASE_NAME=sanchay_staging_db`
     - `SANCHAY_ENABLE_STAGING_MONGO_TESTS=true`, `SANCHAY_STAGING_AUTHORIZED=true`
     - Cryptographically random >= 32-character `ADMIN_API_KEY` (generated locally without printing or committing)
     - `SANCHAY_ADMIN_REVIEWER_ID=stage2g-staging-operator`, `ALLOW_DEV_ADMIN_KEY=false`
     - `ALLOWED_CORS_ORIGINS=http://127.0.0.1:3003,http://localhost:3003`
     - `SANCHAY_SNAPSHOT_DIR=C:/Users/lovek/OneDrive/clonesanchay/SANCHAY-stage2a/backend/data/staging_snapshots`
     - Empty `MONGODB_URI=` and `STAGING_MONGODB_URI=` (refuses to run against production).
2. **Explicit Env Loader (`SANCHAY_ENV_FILE`):**
   - [database.py](file:///C:/Users/lovek/OneDrive/clonesanchay/SANCHAY-stage2a/backend/app/database.py), [main.py](file:///C:/Users/lovek/OneDrive/clonesanchay/SANCHAY-stage2a/backend/app/main.py), and [test_stage2d_staging_integration.py](file:///C:/Users/lovek/OneDrive/clonesanchay/SANCHAY-stage2a/backend/tests/test_stage2d_staging_integration.py) now support `$env:SANCHAY_ENV_FILE="backend\.env.staging"` so staging runs never mix your ordinary `.env` settings.
3. **Durable Snapshot Directory (`backend/data/staging_snapshots`):**
   - Created locally, verified ignored by Git, and tested for read/write and SHA-256 checksum integrity.
   - *Container note:* Locally this directory serves a single machine. If deployed on two separate cloud containers (e.g., Render Web + Render Worker), attach a single shared Persistent Disk mounted at the same `SANCHAY_SNAPSHOT_DIR`.

---

## 2. MongoDB Atlas Tier, Pricing & Transaction Capability (Verified)

Per MongoDB Atlas official Free & Shared cluster specifications:
- **Recommended Lowest-Cost Option:** **MongoDB Atlas M0 Free Cluster (\$0/month)**
  - Runs as a 3-node replica set with WiredTiger and **supports multi-document ACID transactions** required by Stage 2C/2D.
  - Resource bounds: **512 MB** storage, **100 ops/sec**, **200 concurrent connections/node**, 10 GB in / 10 GB out per 7 days, no Change Streams. Sufficient for isolated staging verification and the 2-source PPF/SSY pilot.
- **Paid Upgrade Options (only if needed later & approved by you):**
  - **Atlas Flex Tier:** ~\$8/month base (strictly capped around \$30/month), up to 5 GB storage and 500 ops/sec, also supports multi-document ACID transactions (no Change Streams).
  - **Dedicated M10+:** Paid tier required if Change Streams or heavy production concurrency are ever needed.

---

## 3. Exact Step-by-Step Atlas Setup (User Action Required)

Because no local `mongod`, `docker`, or authenticated Atlas session exists, complete these quick steps in MongoDB Atlas (takes ~3 minutes):

1. Open [MongoDB Atlas](https://cloud.mongodb.com/) and create or select a **Staging Project** separate from Production.
2. Click **Create Deployment -> M0 (Free, \$0/month)**, select **AWS Mumbai (`ap-south-1`)** (or nearest staging region), name it `sanchay-staging-cluster`, and create the cluster.
3. Under **Database Access**, add a dedicated user `sanchay_staging_user` with a new random password and privilege **`readWrite`** on **`sanchay_staging_db` ONLY**.
4. Under **Network Access**, add **ONLY your current IP address** (avoid `0.0.0.0/0`).
5. Click **Connect -> Drivers -> Python** and copy your `mongodb+srv://...` connection string.
6. Open `SANCHAY-stage2a\backend\.env.staging` locally (never paste it into chat!) and fill in:
   - `MONGODB_URI=mongodb+srv://...`
   - `STAGING_MONGODB_URI=mongodb+srv://...`

---

## 4. Verify Real Atlas Transactions (`Phase D`)

Once `backend/.env.staging` has your `STAGING_MONGODB_URI`:

```powershell
Set-Location C:\Users\lovek\OneDrive\clonesanchay\SANCHAY-stage2a\backend
$env:PYTHONDONTWRITEBYTECODE="1"
$env:SANCHAY_ENV_FILE="backend\.env.staging"
C:\Users\lovek\OneDrive\clonesanchay\SANCHAY\backend\venv\Scripts\python.exe -m pytest -m staging_mongo -v
```

*(Expected result: `2 passed` or `1 passed, 1 skipped` if no separate disposable `STAGING_STANDALONE_MONGODB_URI` is set.)*

---

## 5. Start Staging Backend & Frontend (`Phase F`)

Open **Terminal 1 (Staging Backend on Port 8005)**:

```powershell
Set-Location C:\Users\lovek\OneDrive\clonesanchay\SANCHAY-stage2a\backend
$env:SANCHAY_ENV_FILE="backend\.env.staging"
C:\Users\lovek\OneDrive\clonesanchay\SANCHAY\backend\venv\Scripts\uvicorn app.main:app --host 127.0.0.1 --port 8005
```

Open **Terminal 2 (Frontend pointing to Stage 2G Backend on Port 3003)**:

```powershell
Set-Location C:\Users\lovek\OneDrive\clonesanchay\SANCHAY-stage2a
# Note: link or install node_modules cleanly first if needed
$env:VITE_API_URL="http://127.0.0.1:8005"
npm run dev -- --port 3003
```

---

## 6. Execute PPF & SSY Pre-Flight, Approval & Pilot (`Phases G–J`)

1. Copy the `ADMIN_API_KEY` value from `backend/.env.staging` on your computer.
2. Visit `http://127.0.0.1:3003/admin/review` and unlock with `ADMIN_API_KEY` (stored only in browser tab memory).
3. In **Controlled Pilot Source Gate (PPF & SSY Only)**:
   - Click **Run Read-Only Pre-Flight** for **PPF** (`src_in_www_nsiindia_gov_in_3bfea87eb5`), wait, then click **Run Read-Only Pre-Flight** for **SSY** (`src_in_www_nsiindia_gov_in_5ac9937645`).
   - Verify `accessible=true`, `domain=true`, `robots=true`, `SPA shell: false`, and inspect official NSI Terms of Use in a browser tab.
   - For each source individually, write review notes, check the human verification box, and click **Approve Source Policy**. Confirm Operations Summary reads **`2 / 167`** enabled/disabled sources.
4. Run bounded initial collection (`--limit 2` dry run first, then live baseline):
   ```powershell
   Set-Location C:\Users\lovek\OneDrive\clonesanchay\SANCHAY-stage2a\backend
   $env:SANCHAY_ENV_FILE="backend\.env.staging"
   C:\Users\lovek\OneDrive\clonesanchay\SANCHAY\backend\venv\Scripts\python.exe -m app.services.intelligence_pipeline --limit 2
   C:\Users\lovek\OneDrive\clonesanchay\SANCHAY\backend\venv\Scripts\python.exe -m app.services.intelligence_pipeline --limit 2 --execute-live
   ```
5. Review any generated candidates in `/admin/review` (click **Validate Evidence**, enter notes, approve/reject explicitly) and verify public staging endpoints:
   - `http://127.0.0.1:8005/api/schemes/ppf_001`
   - `http://127.0.0.1:8005/api/schemes/ssy_001`
   - `http://127.0.0.1:8005/api/health`
