# SRIT ECAP Live Attendance Tracker

A complete, self-hosted web app + FastAPI Playwright backend for **Srinivasa Ramanujan Institute of Technology (SRIT)** students. Any SRIT student can open one link on their phone or laptop, sign in with their SRIT ECAP Roll Number & Password, and immediately view their live subject-wise attendance, safe-skip counts, and recovery targets.

## Included Files
- `main.py` — FastAPI + Playwright server that serves the web app (`index.html`) AND fetches live attendance from `https://webprosindia.com/srit/` at `/api/attendance`.
- `index.html` — Mobile-first SRIT Attendance Tracker UI (Dashboard, Live ECAP Login, Manual Paste Sync, Today/Timetable, Subjects, What-If Bunk Simulator, Dark Mode, JSON Backup).
- `Dockerfile` — Ready-to-run container with Playwright Chromium preinstalled.
- `render.yaml` — One-click Render.com configuration (Docker, Free tier).
- `requirements.txt` — Python dependencies.

## Free Deployment in 5 Minutes (Works from Phone or Laptop)

### Step 1: Upload to GitHub
1. Create a free account at **https://github.com** (if you don't have one).
2. Click **+** (top right) -> **New repository** -> name it `srit-attendance` -> click **Create repository**.
3. Click **uploading an existing file**, unzip `srit-ecap-attendance-app.zip`, and upload all files (`main.py`, `index.html`, `requirements.txt`, `Dockerfile`, `render.yaml`, `README.md`) directly into the root of the repository -> click **Commit changes**.

### Step 2: Deploy Free on Render
1. Go to **https://render.com** and sign in with your GitHub account.
2. Click **New +** -> **Web Service**.
3. Select your `srit-attendance` repository.
4. Set **Language / Runtime** to **Docker** and choose the **Free** plan.
5. Click **Create Web Service** and wait ~3–4 minutes for the build to finish.

### Step 3: Share Your Live App Link!
Render will give you a live HTTPS link such as:
`https://srit-ecap-attendance.onrender.com`

Open that link on any phone or laptop! Because both the frontend and backend run on the exact same link, **no extra URL setup is needed**—just enter an SRIT Roll Number and ECAP Password and tap **Fetch Live Attendance**.

> **Note on Render Free Tier:** If nobody uses the app for 15 minutes, Render puts the server to sleep. The first student who opens it will wait ~30 seconds while it wakes up; after that, lookups take ~4–6 seconds. Passwords are never saved to any database or browser storage.

## Optional: Run Locally on Your Laptop
```bash
pip install -r requirements.txt
playwright install chromium
uvicorn main:app --reload --port 8000
```
Then open `http://localhost:8000` in your browser.
