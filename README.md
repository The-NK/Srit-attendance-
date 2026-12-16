# SRIT ECAP Live Attendance Tracker

A fast, low-memory, security-hardened web app + FastAPI backend for **Srinivasa Ramanujan Institute of Technology (SRIT)** students (Created by Dept of CAD).

## High-Efficiency & Security-Hardened Architecture
- **Zero Headless Browser / No Chromium:** Uses a pure async HTTP client (`httpx` + `BeautifulSoup` + `lxml` + AES-128-CBC), keeping container RAM around **~58–68 MB** on Render's 512 MB Free tier.
- **Strict ECAP Allowlist (`Academics -> StudentProfile` Only):** Every upstream HTTP request and redirect hop is allowlisted to `https://webprosindia.com/srit/` login and `Academics/StudentProfile.aspx` (`ShowStudentProfileNew` with `isImageDisplay=false`). No other ECAP page or module can ever be accessed.
- **Strict Data Minimization (Name & Present Attendance Only):** All non-attendance sections (`divProfile_Past`, `divProfile_Fees`, `divProfile_Backlogs`, `divProfile_Outings`, `divProfile_Counseling`, `divProfile_DisciplinaryAction`, student photos, and personal BioData fields) are destroyed immediately in memory. `/api/attendance` returns strictly **Roll Number, Student Name, and Present Attendance**.
- **Anti-Scraping & API Lockdown:** OpenAPI `/docs`, `/redoc`, and `/openapi.json` are disabled; CORS is locked to allowed origins; same-origin & `Sec-Fetch-Site` checks block external websites and direct bot scripts; strict security headers (`X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`, `X-Robots-Tag: noindex, nofollow`) and per-IP rate limiting are enforced.
- **No Credentials in Code:** `ECAP_PORTAL_USER`, `ECAP_PORTAL_PASS`, and `ADMIN_SECRET` are read strictly from Render Environment Variables.
- **Author-Only Controls:** Unlock via **5 taps on the `4G` badge**, `/#author`, or `Ctrl+Shift+A` (HMAC-signed `HttpOnly` cookie with brute-force protection).

## Required Render Environment Variables
Set these 3 variables in **Render Dashboard -> Environment**:
| Variable | Required | Description |
|---|---|---|
| `ECAP_PORTAL_USER` | **Yes** | SRIT ECAP portal username |
| `ECAP_PORTAL_PASS` | **Yes** | SRIT ECAP portal password |
| `ADMIN_SECRET` | **Yes** | Private passcode to unlock Author Mode & `/api/diagnose` |

### Optional Tuning Variables
| Variable | Default | Description |
|---|---|---|
| `ALLOWED_ORIGINS` | `https://srit-ecap-attendance.onrender.com,...` | Comma-separated allowed browser origins |
| `ECAP_SESSION_POOL_SIZE` | `4` | Max concurrent reusable ECAP sessions (`1–10`) |
| `CACHE_TTL_SECONDS` | `300` | Roll lookup cache TTL in seconds (`0` to disable) |
| `CACHE_MAX_ENTRIES` | `1000` | Max cached roll numbers in LRU memory cache |
| `RATE_LIMIT_PER_MINUTE` | `15` | Max requests per IP per minute (non-authors) |

## Run Locally
```bash
pip install -r requirements.txt
ECAP_PORTAL_USER=... ECAP_PORTAL_PASS=... ADMIN_SECRET=... uvicorn main:app --reload --port 8000
```
