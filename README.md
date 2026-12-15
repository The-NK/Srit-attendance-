# SRIT ECAP Live Attendance Tracker

A fast, low-memory, self-hosted web app + FastAPI backend for **Srinivasa Ramanujan Institute of Technology (SRIT)** students. Any SRIT student can open one link on their phone or laptop, enter their SRIT Roll Number, and immediately view their live subject-wise attendance, safe-skip counts, and recovery targets.

## High-Efficiency Architecture (Render Free Tier Ready)
- **Zero Headless Browser / No Chromium:** Uses a pure async HTTP client (`httpx` + `BeautifulSoup` + `lxml` + AES-128-CBC) instead of Playwright/Chromium, dropping container RAM from **250–900 MB (OOM crashes)** down to **~40–60 MB**.
- **Reusable Authenticated Session Pool:** Maintains a small pool of logged-in ECAP sessions (`ECAP_SESSION_POOL_SIZE=4`) with automatic session-expiry recovery so multiple students fetch in parallel in **~0.5–1.5s** instead of logging in from scratch per request.
- **Bounded LRU TTL Cache + Singleflight Deduplication:** Caches roll lookups for 5 minutes (capped at 1,000 entries, < 1 MB RAM) and coalesces simultaneous lookups for the same roll number into a single upstream request.
- **Traffic & Memory Guardrails:** Built-in memory-bounded per-IP rate limiting, GZip compression, single-worker async `uvicorn`, and live RSS memory reporting on `/api/health`.

## Included Files
- `main.py` — FastAPI async HTTP server serving `index.html` and live attendance at `/api/attendance` (plus `/api/health` and `/api/diagnose`).
- `index.html` — Mobile-first SRIT Attendance Tracker UI (Dashboard, Live Roll Lookup, Manual Paste Sync, Subjects, What-If Bunk Simulator, Dark Mode, JSON Backup).
- `Dockerfile` — Lightweight `python:3.12-slim` container (~140 MB, fast builds).
- `render.yaml` — One-click Render.com configuration (Docker, Free tier).
- `requirements.txt` — Lightweight Python dependencies.

## Environment Variables (Optional)
| Variable | Default | Description |
|---|---|---|
| `ECAP_PORTAL_USER` | `895` | SRIT ECAP portal username |
| `ECAP_PORTAL_PASS` | *(set in env)* | SRIT ECAP portal password |
| `ECAP_SESSION_POOL_SIZE` | `4` | Max concurrent reusable ECAP sessions (`1–10`) |
| `CACHE_TTL_SECONDS` | `300` | Roll lookup cache TTL in seconds (`0` to disable) |
| `CACHE_MAX_ENTRIES` | `1000` | Max cached roll numbers in LRU memory cache |
| `RATE_LIMIT_PER_MINUTE` | `30` | Max requests per IP per minute |

## Run Locally
```bash
pip install -r requirements.txt
uvicorn main:app --reload --port 8000
```
Then open `http://localhost:8000` in your browser.
