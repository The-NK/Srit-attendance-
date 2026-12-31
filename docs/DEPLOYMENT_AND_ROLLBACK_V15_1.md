# SRIT V15.1 — Deployment, Environment Configuration, and Rollback Plan

> **Release status:** Ready for owner review **only**. **`origin/main` (`e6d789c`) and production are untouched.** Do **not** merge PR #2 or PR #3 or trigger deployment without explicit owner approval.

---

## 1. Stacked Pull Request Merge Order

Merge **in order** after owner review and green GitHub Actions CI (`reports`, `tests (ubuntu-latest)`, `tests (windows-latest)`):

1. **PR #2** — `cursor/student-tools-reliability-895f` → `main` (`https://github.com/The-NK/Srit-attendance-/pull/2`)
   - Title: *Improve reliability, security, and document generation across student tools*
2. **PR #3** — `cursor/quote-support-fixtures-1b4e` → `main` (currently stacked on `cursor/student-tools-reliability-895f`; retarget base to `main` after PR #2 merges, or merge via GitHub's stacked PR flow) (`https://github.com/The-NK/Srit-attendance-/pull/3`)
   - Title: *Expand research evidence and repair report paragraphs as a whole*

**Pre-merge checklist:**
- Confirm PR #3 CI checks are all green (`gh pr checks 3`): `reports`, `tests (ubuntu-latest)`, `tests (windows-latest)`.
- Confirm no secrets, `.env` files, or SQLite backups (`data/backups/`, `*.db`) are staged or committed.
- Note: `.gitignore` currently covers `.env` but **does not** list `*.db` or `data/backups/`. Always verify `git status` before pushing and keep `data/backups/` untracked.
- Review honest caveats & offline-only fixes in `HANDOFF.md` and `docs/live-verification-v15/scorecards-final.md` (especially `7a5c3df` ACI 318 `c/d ≤ 0.375` guard, which is unit-tested offline and not yet live-reverified).

---

## 2. Container & Render Deployment Steps

The service runs as a Docker container defined in `Dockerfile` and `render.yaml` (`srit-ecap-attendance`, `runtime: docker`, `plan: free`, `autoDeploy: true`, `healthCheckPath: /api/health`).

**Runtime image details (`Dockerfile`):**
- Base image: `python:3.12-slim`
- Required system package: `fonts-liberation` (provides all 6 embedded Liberation TTF fonts used by ReportLab/PyMuPDF audit checks)
- Optional build arg: `INSTALL_LIBREOFFICE=true` (adds `libreoffice-writer`, `libreoffice-impress`, `poppler-utils`, `fontconfig` when server-side LibreOffice conversion is desired; defaults to `false`)
- Startup command:
  ```sh
  uvicorn main:app --host 0.0.0.0 --port ${PORT:-8000} --workers 1 --limit-concurrency 100 --timeout-keep-alive 5
  ```
- Writable directories created in image: `/app/data/uploads`, `/app/data/exports`, `/app/data/assets`

**Steps to deploy after PR merge:**
1. Back up the current production SQLite database (`PORTAL_DB_PATH`, default `data/portal.db`) to a safe external location before rollout.
2. Verify all required `sync: false` environment variables in Render Dashboard (Section 3) — **never** paste API keys into repository files or commit logs.
3. Merge PR #2, retarget/merge PR #3 into `main` (`autoDeploy: true` triggers a Docker rebuild on Render).
   - If deploying manually via Docker outside Render:
     ```bash
     docker build -t srit-portal:v15.1 .
     docker run -d --name srit-portal -p 8000:8000 --env-file /path/to/secure.env srit-portal:v15.1
     ```
4. Wait for Render health check on `/api/health` to return HTTP `200` with `{"status": "ok"}`.
5. Run post-deploy smoke checks (Section 4).

---

## 3. Environment Configuration Reference

*Never commit real secret values. Names and safe defaults only.*

### Core & ECAP Attendance Variables (`render.yaml` / `main.py`)

| Variable | Default / `render.yaml` | Secret? | Purpose |
| --- | --- | --- | --- |
| `ADMIN_SECRET` | `sync: false` | **Yes** | Authorizes `/api/diagnose` and admin controls |
| `ECAP_PORTAL_USER` | `sync: false` | **Yes** | ECAP portal service account username |
| `ECAP_PORTAL_PASS` | `sync: false` | **Yes** | ECAP portal service account password |
| `PORTAL_SESSION_SECRET` | `sync: false` | **Yes** | Signs student/portal session cookies and tokens |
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
| `PORTAL_DB_PATH` | `data/portal.db` | No | SQLite database file path |
| `LOG_LEVEL` | `INFO` | No | Application log level |
| `PORT` | `8000` | No | Listening port passed to `uvicorn` |
| `DEFAULT_ANNOUNCEMENT` | `""` | No | Optional portal banner (max 300 chars) |

### AI Provider Routing & Safety Controls (`portal/ai_provider.py`, `portal/providers.py`, `portal/model_tiers.py`)

| Variable | Default / Recommended | Secret? | Purpose |
| --- | --- | --- | --- |
| `AI_PROVIDER` | `auto` | No | Provider selection (`auto`, `gemini`, `openai`, etc.) |
| `SRIT_ALLOW_PAID_PROVIDERS` | **`0`** (recommended) | No | Set `0` to unconditionally block paid fallback providers |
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

> **Key hygiene reminder from Milestone 52:** During live pool checks, `GEMINI_API_KEY_58`–`GEMINI_API_KEY_67` returned `HTTP 401` and pool index `70` returned `HTTP 400` (`API key not valid`). Rotate or remove any invalid keys from the deployment environment before relying on them in production.

---

## 4. Post-Deploy Smoke Checks

Run immediately after deployment against the live service URL (`BASE_URL`):

1. **Health & Landing:**
   - `GET $BASE_URL/api/health` → HTTP `200`, JSON `{"status": "ok"}`
   - `GET $BASE_URL/` → HTTP `200` (attendance tracker UI)
2. **Student Tools Routes (all HTTP `200`):**
   - `GET $BASE_URL/tools/assignments`
   - `GET $BASE_URL/tools/notes`
   - `GET $BASE_URL/tools/assistant`
   - `GET $BASE_URL/tools/ppt` *(note: route is `/tools/ppt`, not `/tools/presentations`)*
3. **Auth & Admin Guards:**
   - `GET $BASE_URL/api/diagnose` (unauthenticated) → HTTP `401`
   - `POST $BASE_URL/api/attendance` (missing/invalid auth) → HTTP `403`
4. **Functional Check (when owner authorizes live AI usage):**
   - Submit one short Case Study via `/tools/assignments` (Modern, Classic, Original) and confirm preview and download bytes match and zero errors appear.
   - Verify attendance fetch for one valid test account and notes list loading.

---

## 5. Rollback Plan

If any post-deploy smoke check fails, error rates spike, or a regression is observed in production:

### Option A — Instant Render Rollback (fastest, < 2 min)
1. Open the Render Dashboard → `srit-ecap-attendance` → **Events / Deploys**.
2. Locate the last known healthy deploy (corresponding to `origin/main` `e6d789c` or the prior production commit).
3. Click **Rollback to this deploy**.
4. Confirm `GET $BASE_URL/api/health` returns `200 {"status": "ok"}` and smoke-check `/`, `/tools/assignments`, `/tools/notes`, `/tools/assistant`, `/tools/ppt`.

### Option B — Git Revert on `main` (permanent rollback in repo)
1. Record the merged commit SHA(s) for PR #3 (and PR #2 if reverting both).
2. Create a revert branch from `main` (never force-push `main`):
   ```bash
   git fetch origin
   git checkout -b revert/v15-1-rollback origin/main
   git revert -m 1 <PR3_MERGE_COMMIT_SHA>
   # If PR #2 must also be rolled back:
   git revert -m 1 <PR2_MERGE_COMMIT_SHA>
   git push -u origin revert/v15-1-rollback
   ```
   Or target the pre-release baseline directly for inspection: `e6d789c` (`origin/main`).
3. Open a rollback PR to `main`, verify CI, merge, and let Render redeploy automatically.

### Option C — SQLite Database Recovery
1. Stop writes (or enable maintenance state / roll back container first).
2. Copy the pre-deploy backup over the file configured by `PORTAL_DB_PATH` (default `data/portal.db`).
3. Restart the container and verify `/api/health`, `/tools/notes`, and auth flows.

### Feature-Flag Emergency Disable
If only student tools are affected while core ECAP attendance is healthy:
- Set `ENABLE_STUDENT_TOOLS=false` in Render Dashboard and redeploy — `/`, `/api/health`, and `/api/attendance` remain available without mounting `/tools/*`.
