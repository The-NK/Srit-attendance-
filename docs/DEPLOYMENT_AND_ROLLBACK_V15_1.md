# SRIT V15.1 — Deployment, Data Protection, Environment Configuration, and Rollback Plan

> **Release status:** Consolidated release candidate **`release/v15.1-production` → `main`** prepared for owner review **only**. **`origin/main` (`e6d789c`) and production are untouched.** Do **not** merge or deploy until the owner explicitly approves the release and selects a durable storage option below.

---

## 1. Single Consolidated Release PR (`release/v15.1-production` → `main`)

Do **NOT** merge PR #2 directly into `main` on its own:

- **PR #2** (`cursor/student-tools-reliability-895f`, head `c21240b`) has **failing CI** (`tests (ubuntu-latest)` and `tests (windows-latest)` FAILED). Because `render.yaml` has `autoDeploy: true`, merging PR #2 into `main` first would automatically deploy that broken intermediate commit to production.
- **PR #3** (`cursor/quote-support-fixtures-1b4e`, head `3ab448b`) contains the complete verified fix set stacked on top of PR #2 (`3/3` CI checks green).
- **Consolidated Release Branch (`release/v15.1-production`):** Branched directly from `3ab448b56fedbc57a8c472526e36b4c928c2e89c` with full preserved history (`origin/main` `e6d789c`, PR #2 `c21240b`, and PR #3 `3ab448b` are all ancestors; `0` commits behind `main`; no force-push).
- **PR #4** (`cursor/universal-ai-providers-249c`, head `1a30a1c`, targeting PR #3) is a separate feature branch and is **not** included in this release candidate.

**Merge sequence (only after explicit owner approval):**
1. Verify all 3 GitHub Actions CI checks (`reports`, `tests (ubuntu-latest)`, `tests (windows-latest)`) are green on the consolidated Release PR targeting `main`.
2. Verify production data backup and durable storage decision (Section 2 below).
3. Merge the **single consolidated Release PR** (`release/v15.1-production` → `main`). Render builds and deploys the complete candidate in **one** atomic deployment.
4. Close PR #2 and PR #3 as superseded by the consolidated Release PR (leave PR #4 separate for its own review).

**Pre-merge safety checklist:**
- Zero secrets, `.env` files, or SQLite files/backups (`data/backups/`, `data/pdf_jobs/`, `*.db`, `*.db-wal`, `*.db-shm`) are tracked (`.gitignore` hardened in this release candidate; `data/SRIT_Template_Seed.json` remains tracked).
- Honest caveats & offline-only fixes reviewed in `HANDOFF.md` and `docs/live-verification-v15/scorecards-final.md` — **strict unqualified `10/10` is NOT claimed**.
- Zero live AI generation calls were run during final release preparation.

---

## 2. Production Data Protection & Durable Storage Assessment

### Actual Render Storage Configuration (`render.yaml`)
- Service: `srit-ecap-attendance`, `runtime: docker`, **`plan: free`**, `autoDeploy: true`, `healthCheckPath: /api/health`
- **Persistent disks:** **NONE** (`disks:` is not configured in `render.yaml`)
- **Storage env vars:** Neither `PORTAL_DATA_DIR` nor `PORTAL_DB_PATH` is set in `render.yaml`, so the app defaults to `/app/data/portal.db` and `/app/data/uploads/` on the container's **ephemeral local filesystem**.
- **Impact:** On Render Free, **every container restart, spin-down, or redeploy wipes SQLite records** (`users`, `student_profiles`, `student_account_recovery`, `assignment_drafts`, `assignment_files`, `shared_notes`, `note_ratings`, `note_reports`, `assistant_messages`, `ppt_decks`, `course_offerings`, `template_assets`, `tool_checkpoints`, `revoked_student_sessions`, etc.) and uploaded files under `data/uploads/`. Stateless live ECAP attendance lookup is unaffected.

### VM Access Boundary & Read-Only Production Observations
- This VM has **no Render CLI, Render API token, or production `ADMIN_SECRET`**, so it cannot directly inspect Render Dashboard disks/env vars or pull a live production SQLite snapshot.
- Read-only public HTTP checks executed `2026-12-31 17:12–17:13 UTC`:
  - `GET https://srit-ecap-attendance.onrender.com/api/health` → HTTP `200`, `{"status":"ok"}`
  - `GET https://srit-ecap-attendance.onrender.com/api/tools/notes` → HTTP `200`, `0` public shared notes
- **Required owner action before rollout (if any live student accounts, drafts, or notes exist):**
  1. Open **Render Shell** for `srit-ecap-attendance` (or set maintenance mode first).
  2. Run:
     ```bash
     python scripts/portal_backup.py create /tmp/srit-prod-backup.zip
     chmod 600 /tmp/srit-prod-backup.zip
     ```
  3. Transfer `/tmp/srit-prod-backup.zip` off-host to private encrypted storage (**never** commit it to GitHub or expose it publicly).
  4. Verify it in an isolated directory before rollout:
     ```bash
     python scripts/portal_backup.py restore /tmp/srit-prod-backup.zip /tmp/srit-restore-verify
     ```

### Verified Local Backup & Isolated Restore Test (`2026-12-31`)
- `pytest -q tests/test_portal_backup.py`: **`1 passed`** (`0.93 s`).
- Full backup & restore executed against workspace `data/portal.db` + `data/uploads/` into `/tmp/srit-v15/release-backup-test/` (outside repo, archive `chmod 600`):
  - `scripts/portal_backup.py create`: **7 files** archived (`portal.db` + `6` `uploads/private` files).
  - `scripts/portal_backup.py restore`: **`PRAGMA integrity_check == "ok"`**, exact row-count parity across all **`19` tables**, exact SHA-256 parity across `uploads/private` (`6/6`) and `uploads/notes` (`0/0`).
  - Isolated `main:app` boot against restored directory with all AI provider keys scrubbed: **`ISOLATED_BOOT=PASS`** (HTTP `200` on `/api/health`, `/`, `/tools/assignments`, `/tools/notes`, `/tools/assistant`, `/tools/ppt`, `/api/tools/notes`; HTTP `401` on `/api/diagnose`; HTTP `403` on unauthenticated `POST /api/attendance`).

### Durable Storage Options (Owner Decision Required Before Paid Charges)

| Option | Cost | Code Changes | Persistence Guarantee | Notes |
| --- | --- | --- | --- | --- |
| **Option 1 (Recommended): Render Starter + Persistent Disk** | **Paid** (Starter ~\$7/mo + 1 GB Disk ~\$0.25/mo; verify current Render pricing) | **None** | **Survives restarts & redeploys** | Mount disk at `/var/data`; set `PORTAL_DATA_DIR=/var/data` and `PORTAL_DB_PATH=/var/data/portal.db`; keep `--workers 1` in `Dockerfile`. Both `portal/db.py` and `portal/pdf_engine/checkpoints.py` already honor these env vars. |
| **Option 2: External Managed DB + Object Storage** | Free-tier options exist (e.g., Postgres/Turso + S3/R2) | **Significant migration required** | **Survives restarts & redeploys** | Requires migrating 18+ SQLite tables (`portal/db.py`) and upload paths (`data/uploads/`) plus a dedicated test cycle outside this release freeze. |
| **Option 3: Stay on Render Free (Temporary)** | \$0 | None | **NOT persistent** (ephemeral) | Safe **only** if owner explicitly accepts that student accounts, drafts, notes, decks, and uploads reset on restart/redeploy. ECAP attendance lookup remains unaffected. |

*(Schema note: `portal/db.py` automatically runs WAL-safe SQLite backups into `<db_dir>/backups/` before applying migrations `v1→v2→v3` on startup.)*

---

## 3. Container & Render Deployment Steps

The service runs as a Docker container defined in `Dockerfile` and `render.yaml` (`srit-ecap-attendance`, `runtime: docker`, `healthCheckPath: /api/health`).

**Runtime image details (`Dockerfile`):**
- Base image: `python:3.12-slim`
- Required system package: `fonts-liberation` (provides all 6 embedded Liberation TTF fonts used by ReportLab/PyMuPDF audit checks)
- Optional build arg: `INSTALL_LIBREOFFICE=true` (adds `libreoffice-writer`, `libreoffice-impress`, `poppler-utils`, `fontconfig`; defaults to `false`)
- Startup command:
  ```sh
  uvicorn main:app --host 0.0.0.0 --port ${PORT:-8000} --workers 1 --limit-concurrency 100 --timeout-keep-alive 5
  ```
- Writable directories created in image: `/app/data/uploads`, `/app/data/exports`, `/app/data/assets`

**Deployment steps (after explicit owner approval):**
1. Complete production backup (Section 2) and apply the owner-approved storage option (for Option 1, attach disk at `/var/data` and set `PORTAL_DATA_DIR=/var/data` + `PORTAL_DB_PATH=/var/data/portal.db`).
2. Verify all required `sync: false` environment variables in Render Dashboard (Section 4) — keep existing `ADMIN_SECRET`, `ECAP_PORTAL_USER`, `ECAP_PORTAL_PASS`, `PORTAL_SESSION_SECRET`, and provider keys intact. Set `SRIT_ALLOW_PAID_PROVIDERS=0` unless paid fallback is explicitly approved.
3. Merge the consolidated Release PR (`release/v15.1-production` → `main`). Confirm Render deploys the **exact merge commit SHA** (not any intermediate commit).
   - Manual Docker fallback outside Render:
     ```bash
     docker build -t srit-portal:v15.1 .
     docker run -d --name srit-portal -p 8000:8000 --env-file /path/to/secure.env srit-portal:v15.1
     ```
4. If restoring a pre-upgrade production backup onto a newly mounted persistent disk, restore it into `/var/data` via `scripts/portal_backup.py restore` before enabling public writes.
5. Run the post-deploy verification runbook (Section 5).

---

## 4. Environment Configuration Reference

*Never commit real secret values. Names and safe defaults only.*

### Core, Storage & ECAP Attendance Variables (`render.yaml` / `main.py` / `portal/db.py`)

| Variable | Default / Recommended | Secret? | Purpose |
| --- | --- | --- | --- |
| `ADMIN_SECRET` | `sync: false` | **Yes** | Authorizes `/api/diagnose`, `/api/admin/login`, and admin status |
| `ECAP_PORTAL_USER` | `sync: false` | **Yes** | ECAP portal service account username |
| `ECAP_PORTAL_PASS` | `sync: false` | **Yes** | ECAP portal service account password |
| `PORTAL_SESSION_SECRET` | `sync: false` | **Yes** | Signs student/portal session cookies and tokens |
| `PORTAL_DATA_DIR` | `data` (set `/var/data` on persistent disk) | No | Root directory for DB, `uploads/`, `assets/`, `exports/` |
| `PORTAL_DB_PATH` | `<PORTAL_DATA_DIR>/portal.db` (set `/var/data/portal.db` on persistent disk) | No | SQLite database file path (`pdf_jobs/` sits beside it) |
| `ECAP_SESSION_POOL_SIZE` | `4` (`1`–`10`) | No | Pooled upstream ECAP HTTP sessions |
| `ECAP_ACQUIRE_TIMEOUT` | `25` | No | Seconds to wait for a pooled ECAP session |
| `ECAP_UPSTREAM_TIMEOUT` | `20` | No | Upstream ECAP request timeout (seconds) |
| `ECAP_SESSION_IDLE_TTL` | `900` | No | Idle TTL for pooled ECAP sessions (seconds) |
| `ECAP_SESSION_MAX_AGE` | `3600` | No | Max age for pooled ECAP sessions (seconds) |
| `CACHE_TTL_SECONDS` | `300` | No | Attendance response cache TTL (seconds) |
| `CACHE_MAX_ENTRIES` | `1000` | No | Max cached attendance entries |
| `RATE_LIMIT_PER_MINUTE` | `15` | No | Per-client request rate limit |
| `AUTHOR_SESSION_TTL` | `604800` (7 d) | No | Author/admin session TTL (seconds) |
| `ENABLE_STUDENT_TOOLS` | `"true"` | No | Mounts `/tools/*` and `/api/tools/*` |
| `LOG_LEVEL` | `INFO` | No | Application log level |
| `PORT` | `8000` | No | Listening port passed to `uvicorn` |
| `DEFAULT_ANNOUNCEMENT` | `""` | No | Optional portal banner (max 300 chars) |

### AI Provider Routing & Safety Controls (`portal/ai_provider.py`, `portal/providers.py`, `portal/model_tiers.py`)

| Variable | Default / Recommended | Secret? | Purpose |
| --- | --- | --- | --- |
| `AI_PROVIDER` | `auto` | No | Provider selection (`auto`, `gemini`, `openai`, etc.) |
| `SRIT_ALLOW_PAID_PROVIDERS` | **`0`** (required to block paid fallback) | No | Set `0` to unconditionally disable **all** paid fallback providers, including legacy `openai` compatibility fallback (`scripts/probe_providers.py` verified all 6 paid providers `authorized: false` when set to `0`) |
| `SRIT_REQUIRE_CAPABLE_MODELS` | **`1`** (recommended for strict reports) | No | Prevents fallback to light models for substantive report drafting/review |
| `AI_SOURCE_CACHE_TTL` | `21600` (6 h) | No | Grounded source cache TTL (seconds) |
| `AI_QUEUE_TIMEOUT` | `65` | No | AI concurrency queue wait timeout (seconds) |
| `AI_MAX_CONCURRENT` | auto | No | Optional cap on concurrent provider requests |
| `GEMINI_API_KEY` (+ `GOOGLE_API_KEY`) | `sync: false` | **Yes** | Primary Gemini key |
| `GEMINI_API_KEYS` / `GEMINI_API_KEY_1`..`_N` | optional | **Yes** | Multi-key Gemini pool (supports dynamically numbered suffixes beyond 40; discovered and deduplicated automatically) |
| `GEMINI_BASE_URL` | Google Studio default | No | Optional custom Gemini endpoint |
| `OPENAI_API_KEY` / `OPENAI_API_KEYS` / `OPENAI_API_KEY_*` | `sync: false` (optional) | **Yes** | Optional OpenAI adapter keys |
| `OPENAI_MODEL` | `gpt-4o-mini` / `gpt-4.1-mini` | No | Optional OpenAI model override |
| `OPENAI_BASE_URL` | OpenAI default | No | Optional OpenAI-compatible base URL |
| `ANTHROPIC_API_KEY` / `CLAUDE_API_KEY` (+ `_KEYS`, `_KEY_*`) | optional | **Yes** | Optional Anthropic Claude adapter keys (`ANTHROPIC_VERSION=2023-06-01`, `ANTHROPIC_MAX_TOKENS=4096`) |
| `XAI_API_KEY` / `GROK_API_KEY` (+ `_KEYS`, `_KEY_*`) | optional | **Yes** | Optional xAI Grok adapter keys (`XAI_MODEL`/`GROK_MODEL`) |
| `GROQ_API_KEY` (+ `_KEYS`, `_KEY_*`) | optional | **Yes** | Optional Groq adapter keys |
| `DEEPSEEK_API_KEY` (+ `_KEYS`, `_KEY_*`) | optional | **Yes** | Optional DeepSeek adapter keys |
| `MISTRAL_API_KEY` (+ `_KEYS`, `_KEY_*`) | optional | **Yes** | Optional Mistral adapter keys |
| `OPENROUTER_API_KEY` (+ `_KEYS`, `_KEY_*`) | optional | **Yes** | Optional OpenRouter adapter keys (`OPENROUTER_SITE_URL`, `OPENROUTER_APP_TITLE`) |

> **Key hygiene reminder (no values printed):** On the release-prep VM, `probe_providers.py` offline discovery found `99` unique Gemini keys (`0` keys for the other 7 providers). Previously during Milestone 52, `GEMINI_API_KEY_58`–`GEMINI_API_KEY_67` returned `HTTP 401` and pool index `70` returned `HTTP 400` (`API key not valid`). Rotate or remove any invalid keys in Render before relying on them in production.

---

## 5. Post-Deploy Verification Runbook (Non-Generative)

Run immediately after owner-approved deployment against `BASE_URL` (e.g., `https://srit-ecap-attendance.onrender.com`). **Do NOT run another full live AI benchmark.**

1. **Running Commit & Startup Logs:**
   - In Render Dashboard → **Deploys / Logs**, confirm the active deploy matches the merged consolidated Release PR commit SHA (`main`).
   - Confirm startup log shows `Mounted SRIT Student Portal routes (/tools/*, /api/tools/*).`, `Starting SRIT Attendance Tracker ...`, and **zero** Python tracebacks or DB migration errors.
   - Note: public `GET /api/health` intentionally returns only `{"status":"ok"}` (version/config details require authenticated Author session cookies).
2. **Route & Health Checks (all HTTP `200`):**
   - `GET $BASE_URL/api/health` → `200`, `{"status":"ok"}`
   - `GET $BASE_URL/` → `200` (attendance tracker UI)
   - `GET $BASE_URL/tools/assignments` → `200`
   - `GET $BASE_URL/tools/notes` → `200`
   - `GET $BASE_URL/tools/assistant` → `200`
   - `GET $BASE_URL/tools/ppt` → `200` *(route is `/tools/ppt`, not `/tools/presentations`)*
   - `GET $BASE_URL/api/tools/notes` → `200`
3. **Authentication & Admin Guards:**
   - `GET $BASE_URL/api/diagnose` (unauthenticated) → `401`
   - `POST $BASE_URL/api/attendance` (missing/invalid auth) → `403`
4. **Authorized Non-Generative Smoke Tests:**
   - Sign in as Author/admin (verify `/api/health` returns `portalConfigured: true` and expected `memoryRssMb`), verify one valid ECAP attendance lookup, verify notes listing and student account login/logout, and verify SQLite integrity (`python -c "import sqlite3, os; c=sqlite3.connect(os.getenv('PORTAL_DB_PATH','data/portal.db')); print(c.execute('PRAGMA integrity_check').fetchone())"` → `('ok',)`).
   - Monitor Render logs, 4xx/5xx rates, memory RSS, and uptime. If a material regression appears, immediately follow Section 6.

---

## 6. Rollback Plan

If any post-deploy check fails, error rates spike, startup fails, or DB integrity issues appear:

### Option A — Instant Render Rollback (fastest, < 2 min)
1. Open Render Dashboard → `srit-ecap-attendance` → **Events / Deploys**.
2. Locate the last known healthy deploy (baseline `origin/main` commit `e6d789c`).
3. Click **Rollback to this deploy**.
4. Verify `GET $BASE_URL/api/health` → `200 {"status":"ok"}` and re-check `/`, `/tools/assignments`, `/tools/notes`, `/tools/assistant`, `/tools/ppt`, `/api/diagnose` (`401`).

### Option B — Permanent Git Revert on `main` (never force-push)
1. Record the consolidated Release PR merge commit SHA (`<RELEASE_PR_MERGE_SHA>`).
2. Create a revert branch from `main`:
   ```bash
   git fetch origin
   git checkout -b revert/v15-1-rollback origin/main
   git revert -m 1 <RELEASE_PR_MERGE_SHA>
   git push -u origin revert/v15-1-rollback
   ```
3. Open a rollback PR to `main`, verify CI passes, merge, and confirm Render redeploys cleanly.

### Option C — Database & Uploads Recovery (`scripts/portal_backup.py`)
1. Pause writes (roll back container or enable maintenance mode first).
2. Restore the verified pre-deploy backup archive into a fresh directory:
   ```bash
   python scripts/portal_backup.py restore /path/to/srit-prod-backup.zip /var/data-restored
   ```
3. Swap `/var/data-restored` into the active `PORTAL_DATA_DIR` / `PORTAL_DB_PATH` location, restart the service, verify `PRAGMA integrity_check == 'ok'`, and re-run Section 5 checks.

### Option D — Feature-Flag Emergency Disable
If only student tools are affected while core ECAP attendance is healthy:
- Set `ENABLE_STUDENT_TOOLS=false` in Render Dashboard and redeploy — `/`, `/api/health`, and `/api/attendance` remain available without mounting `/tools/*`.
