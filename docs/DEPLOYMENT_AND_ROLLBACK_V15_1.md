# SRIT V15.1 — Final Free-Hosting Deployment, Data Protection, and Rollback Plan

> **Release status:** PR #6 evidence-closure review. **`origin/main` is `943dc2c`.** Live Render branch, auto-deploy switch, and environment variables were not readable from this review. Do **not** merge or deploy until the owner explicitly approves. Merging may trigger Render auto-deploy because `render.yaml` sets `autoDeploy: true`. Before any deployment, set **`SRIT_ALLOW_PAID_PROVIDERS=0`**.

---

## 1. Free-Hosting Release Configuration (`release/v15.1-production` → `main`, PR #5)

- **Active features (fully functional):**
  - **Attendance Tracker (`/`):** Full ECAP lookup, authentication, origin guards, cookies, caching, rate limits, Author controls, themes, and mobile layout.
  - **Assignment PDF/DOCX Generator (`/tools/assignments`):** Verified academic generation engine **unchanged** (zero edits to `portal/pdf_engine/*`, `portal/ai_provider.py`, `portal/providers.py`, `portal/ppt_generation.py`, or `portal/pptx_builder.py`).
  - **PPT Generator (`/tools/ppt`):** Editable 16:9 PowerPoint (`.pptx`) decks, preview, slide regeneration, and export.
  - **Student accounts & optional profiles:** Preserved for active tools.
- **Disabled by default across restarts & redeployments (owner-only reactivation):**
  - **Notes Sharing** (`ENABLE_NOTES_SHARING=false` in `render.yaml`, defaults to `"false"` in `portal/router.py`).
  - **Standalone AI Assistant** (`ENABLE_AI_ASSISTANT=false` in `render.yaml`, defaults to `"false"` in `portal/router.py`).
  - Removed from every public menu & navigation link (`index.html` desktop dropdown & mobile sheet, `static/tools/shell.js`).
  - Direct pages (`/tools/notes`, `/tools/assistant`), feature scripts (`/static/tools/notes.js`, `/static/tools/assistant.js`), and all backend endpoints (`/api/tools/notes*`, `/api/tools/assistant*`) return **`404 Not Found`** with `Cache-Control: no-store` for **both** students and Author while disabled. Toggling global `studentToolsEnabled` OFF→ON never reactivates them.
  - **Source code & database data preserved:** `portal/routes_notes.py`, `portal/routes_assistant.py`, `static/tools/notes.*`, `static/tools/assistant.*`, and all SQLite tables (`shared_notes`, `note_ratings`, `note_reports`, `assistant_messages`, etc.) remain 100% intact.
  - **Owner-only reactivation:** Only the repository/service owner can reactivate either feature by explicitly setting `ENABLE_NOTES_SHARING=true` or `ENABLE_AI_ASSISTANT=true` in Render Dashboard environment variables and redeploying (note: navigation links remain hidden until also re-enabled in UI).
- **Clear temporary-storage disclosure:** Both `/tools/assignments` and `/tools/ppt` display an info banner explaining that online storage on Render Free is temporary and may reset on restart/redeploy, advising students to download finished PDF, DOCX, or PPTX files.

### PR Merge Sequence (ONLY after explicit owner approval)
1. Confirm all 3 GitHub Actions CI checks (`reports`, `tests (ubuntu-latest)`, `tests (windows-latest)`) are green on **PR #5** (`release/v15.1-production` → `main`).
2. Confirm legacy-data backup decision (Section 2 below).
3. Do **NOT** merge intermediate failing **PR #2** (`c21240b`) directly into `main` because `render.yaml` has `autoDeploy: true`.
4. Merge **PR #5** (`release/v15.1-production` → `main`) in one atomic merge; close superseded PR #2 and PR #3 (keep separate PR #4 untouched).

---

## 2. Production Data Protection & Render Free Storage Disclosure

### Actual Render Storage Configuration (`render.yaml`)
- Service: `srit-ecap-attendance`, `runtime: docker`, **`plan: free`**, `autoDeploy: true`, `healthCheckPath: /api/health`
- **Persistent disks:** **NONE** (`disks:` is not configured)
- **Render Shell availability:** **Render Free does NOT include Shell access.** Do **not** rely on Render Free Shell to inspect or back up `/app/data/portal.db`.
- **Storage env vars:** Neither `PORTAL_DATA_DIR` nor `PORTAL_DB_PATH` is set in `render.yaml`; the app uses `/app/data/portal.db` and `/app/data/uploads/` on the container's **ephemeral local filesystem**.
- **Impact:** On Render Free, every container restart, spin-down, or redeploy wipes temporary SQLite records and uploaded files. Stateless live ECAP attendance lookup is unaffected.

### VM Access Boundary & Backup Verification (`2026-12-31`)
- This VM has **no Render CLI, Render API token, or production `ADMIN_SECRET`**, so it cannot pull a live production container snapshot. Prior read-only public probe (`2026-12-31 17:12–17:13 UTC`): `GET /api/health` → `200 {"status":"ok"}`, `GET /api/tools/notes` → `200` (`0` public shared notes).
- **Verified workspace backup & isolated restore (`scripts/portal_backup.py`):**
  - Archive created (`chmod 600`) at `/tmp/srit-v15/pr5_backup_verify/portal-backup.zip` (`19` files).
  - Restored cleanly to `/tmp/srit-v15/pr5_backup_verify/restored`: **`PRAGMA integrity_check == "ok"`**, exact row-count parity across all **`19` tables** (`assignment_drafts: 7`, `users: 0`, `student_profiles: 0`, `shared_notes: 0`, `assistant_messages: 0`, `ppt_decks: 0`), exact SHA-256 parity across `uploads/private` (`18/18`) and `uploads/notes` (`0/0`).
  - Isolated `main:app` boot against restored data with AI keys scrubbed and flags defaulted OFF: **`ISOLATED_RESTORE_BOOT=PASS`** (`200` on `/api/health`, `/`, `/tools/assignments`, `/tools/ppt`; `404` on `/tools/notes`, `/tools/assistant`, `/api/tools/notes`, `/api/tools/assistant/history`; `401` on `/api/diagnose`; `403` on unauthenticated `POST /api/attendance`).
- **Owner release gate:** Before approving rollout, explicitly acknowledge whether any live ephemeral records require extraction (via temporary plan upgrade/external backup since Render Free has no Shell) or confirm proceeding on Render Free knowing `0` public shared notes were observed and ephemeral storage resets on restarts.

*(Schema note: `portal/db.py` automatically creates WAL-safe backups into `<db_dir>/backups/` before migrations `v1→v2→v3` on startup. No existing tables or rows are dropped or deleted.)*

---

## 3. Container & Render Deployment Details

- `Dockerfile`: `python:3.12-slim` + `fonts-liberation`, optional `INSTALL_LIBREOFFICE=true` (defaults `false`), single worker:
  ```sh
  uvicorn main:app --host 0.0.0.0 --port ${PORT:-8000} --workers 1 --limit-concurrency 100 --timeout-keep-alive 5
  ```
- Keep existing `sync: false` secrets in Render Dashboard (`ADMIN_SECRET`, `ECAP_PORTAL_USER`, `ECAP_PORTAL_PASS`, `PORTAL_SESSION_SECRET`, approved provider keys) with `ENABLE_STUDENT_TOOLS=true`, **`ENABLE_NOTES_SHARING=false`**, **`ENABLE_AI_ASSISTANT=false`**, `SRIT_ALLOW_PAID_PROVIDERS=0`, and `SRIT_REQUIRE_CAPABLE_MODELS=1`.

---

## 4. Environment Configuration Reference

*Never commit real secret values. Names and safe defaults only.*

| Variable | Default / Recommended | Secret? | Purpose |
| --- | --- | --- | --- |
| `ADMIN_SECRET` | `sync: false` | **Yes** | Authorizes `/api/diagnose`, `/api/admin/login`, and Author controls |
| `ECAP_PORTAL_USER` / `ECAP_PORTAL_PASS` | `sync: false` | **Yes** | ECAP portal service account credentials |
| `PORTAL_SESSION_SECRET` | `sync: false` | **Yes** | Signs portal session cookies and tokens |
| `ENABLE_STUDENT_TOOLS` | `"true"` | No | Global switch for active Student Tools (`false` disables all tools) |
| **`ENABLE_NOTES_SHARING`** | **`"false"`** | No | **Owner-only flag.** Keeps Notes Sharing OFF (`404`) across restarts unless explicitly set `"true"` |
| **`ENABLE_AI_ASSISTANT`** | **`"false"`** | No | **Owner-only flag.** Keeps standalone AI Assistant OFF (`404`) across restarts unless explicitly set `"true"` |
| `SRIT_ALLOW_PAID_PROVIDERS` | **`0`** | No | Unconditionally disables paid providers when `0`, including explicit `AI_PROVIDER`. `OPENROUTER_API_KEY` then enables verified free models only |
| `SRIT_REQUIRE_CAPABLE_MODELS` | **`1`** | No | Blocks light-model fallback for substantive report drafting/review |
| `AI_PROVIDER` | `auto` | No | Provider selection (`auto`, `gemini`, etc.) |
| `GEMINI_API_KEY` (+ `GOOGLE_API_KEY`, `_KEYS`, `_KEY_1.._N`) | `sync: false` | **Yes** | Approved Gemini key pool |
| `PORTAL_DATA_DIR` / `PORTAL_DB_PATH` | `data` / `data/portal.db` | No | Runtime directory & SQLite path (ephemeral on Render Free) |

---

## 5. Post-Deploy Verification Runbook (Non-Generative)

Run immediately after owner-approved merge & deploy against `BASE_URL` (e.g., `https://srit-ecap-attendance.onrender.com`):

1. **Running commit & startup logs:** Confirm active deploy SHA matches PR #5 merge commit on `main`; zero tracebacks in Render logs.
2. **Active routes (HTTP `200`):**
   - `GET $BASE_URL/api/health` → `200`, `{"status":"ok"}`
   - `GET $BASE_URL/` → `200` (Student Tools menus show **only** Assignment Generator & PPT Generator)
   - `GET $BASE_URL/tools/assignments` → `200` (temporary-storage notice visible)
   - `GET $BASE_URL/tools/ppt` → `200` (temporary-storage notice visible)
3. **Disabled features (HTTP `404`):**
   - `GET $BASE_URL/tools/notes` → **`404`**
   - `GET $BASE_URL/tools/assistant` → **`404`**
   - `GET $BASE_URL/api/tools/notes` → **`404`**
   - `GET $BASE_URL/api/tools/assistant/history` → **`404`**
   - `GET $BASE_URL/static/tools/notes.js` → **`404`**
   - `GET $BASE_URL/static/tools/assistant.js` → **`404`**
4. **Security guards:**
   - `GET $BASE_URL/api/diagnose` (unauthenticated) → `401`
   - `POST $BASE_URL/api/attendance` (missing/invalid origin) → `403`

---

## 6. Rollback Plan

1. **Instant Render rollback (< 2 min):** Render Dashboard → `srit-ecap-attendance` → **Events / Deploys** → roll back to `origin/main` (`943dc2c`). Verify `/api/health` (`200`), `/`, and `/api/diagnose` (`401`). This review did not exercise a live rollback.
2. **Permanent Git revert (never force-push):** `git revert -m 1 <PR5_MERGE_SHA>` on a revert branch, PR into `main`, verify CI green, merge.
3. **Emergency student-tools disable:** Set `ENABLE_STUDENT_TOOLS=false` in Render Dashboard to keep `/` Attendance Tracker live while disabling all `/tools/*`.
4. **Backup restore (off-host / persistent storage):** `python scripts/portal_backup.py restore <archive.zip> <target-dir>` and verify `PRAGMA integrity_check == 'ok'`.

