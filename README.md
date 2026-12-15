# SRIT ECAP Live Attendance Tracker

A fast, low-memory, self-hosted web app + FastAPI backend for **Srinivasa Ramanujan Institute of Technology (SRIT)** students. Any SRIT student can open one link on their phone or laptop, enter their SRIT Roll Number, and immediately view their live subject-wise attendance, safe-skip counts, and recovery targets.

## High-Efficiency Architecture (Render Free Tier Ready)
- **Zero Headless Browser / No Chromium:** Uses a pure async HTTP client (`httpx` + `BeautifulSoup` + `lxml` + AES-128-CBC) instead of Playwright/Chromium, dropping container RAM from **250–900 MB (OOM crashes)** down to **~58–68 MB**.
- **Reusable Authenticated Session Pool:** Maintains a small pool of logged-in ECAP sessions (`ECAP_SESSION_POOL_SIZE=4`) with automatic session-expiry recovery so multiple students fetch in parallel in **~0.5s**.
- **Bounded LRU TTL Cache + Singleflight Deduplication:** Caches roll lookups for 5 minutes (capped at 1,000 entries, < 1 MB RAM) and coalesces simultaneous lookups for the same roll number into a single upstream request.
- **Author-Only Controls (Backend-Enforced):** Lock server endpoints, toggle maintenance mode, broadcast live announcement banners, inspect live RAM/cache telemetry, and control which UI buttons students can see.

## Setting Up Author-Only Access on Render
1. Open your Render Web Service -> **Environment** -> click **Add Environment Variable**.
2. Add **`ADMIN_SECRET`** with a strong private passcode of your choice and save (Render restarts automatically).
3. Open your live site and unlock Author Mode in any of 3 hidden ways:
   - **Tap/click the `4G` logo badge 5 times quickly** (works on phone & desktop), **or**
   - Visit **`https://srit-ecap-attendance.onrender.com/#author`**, **or**
   - Press **`Ctrl + Shift + A`** on desktop.
4. Enter your `ADMIN_SECRET` passcode to unlock the **👑 Author Control Panel** (secured via an HMAC-signed `HttpOnly` cookie with brute-force rate limiting).

### What Is Locked to Author Only
- **Server Endpoints & Settings:** `/api/diagnose` returns `401` for non-authors; `/api/health` returns only `{"status": "ok"}` for non-authors; **Sync API Endpoint** and **Force fresh ECAP fetch** are hidden and enforced Author-only on the backend.
- **Maintenance Mode & Announcements:** Pause student lookups with a custom message (while you can still test lookups as Author) and show a live announcement banner to all students.
- **Feature Visibility Toggles:** `Manual Paste Sync`, `Add Subject`, `Export/Import JSON`, and `Try Demo Student` are **Author-only by default** and can be toggled ON/OFF for students live from the Author Control Panel.

## Environment Variables
| Variable | Default | Description |
|---|---|---|
| `ADMIN_SECRET` | *(required for Author Mode)* | Secret passcode to unlock Author Mode & `/api/diagnose` |
| `ECAP_PORTAL_USER` | `895` | SRIT ECAP portal username |
| `ECAP_PORTAL_PASS` | *(set in env)* | SRIT ECAP portal password |
| `ECAP_SESSION_POOL_SIZE` | `4` | Max concurrent reusable ECAP sessions (`1–10`) |
| `CACHE_TTL_SECONDS` | `300` | Roll lookup cache TTL in seconds (`0` to disable) |
| `CACHE_MAX_ENTRIES` | `1000` | Max cached roll numbers in LRU memory cache |
| `RATE_LIMIT_PER_MINUTE` | `30` | Max requests per IP per minute (non-authors) |
| `DEFAULT_MAINTENANCE_MODE` | `false` | Optional startup maintenance mode default |
| `DEFAULT_ANNOUNCEMENT` | `""` | Optional startup announcement banner text |
| `ALLOW_STUDENT_MANUAL_PASTE` | `false` | Optional startup default for student Manual Paste access |
| `ALLOW_STUDENT_ADD_SUBJECT` | `false` | Optional startup default for student Add Subject access |
| `ALLOW_STUDENT_EXPORT_IMPORT` | `false` | Optional startup default for student JSON Export/Import |
| `ALLOW_STUDENT_DEMO_STUDENT` | `false` | Optional startup default for student Demo button |

## Run Locally
```bash
pip install -r requirements.txt
ADMIN_SECRET=your-secret-passcode uvicorn main:app --reload --port 8000
```
Then open `http://localhost:8000` in your browser.
