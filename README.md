# SRIT Attendance Tracker & Student Portal

A fast, low-memory, security-hardened **SRIT Attendance Tracker** and modular **SRIT Student Portal** for **Srinivasa Ramanujan Institute of Technology (SRIT)** students (**Created by Dept of CAD**).

Attendance remains the primary homepage (`/`), preserving every existing feature, Author-only control, and visual token. Student Tools are accessed from a single **Student Tools** menu in the header (desktop dropdown / mobile bottom sheet) and can be disabled cleanly at any time via `ENABLE_STUDENT_TOOLS=false` or the live Author Control Panel.

---

## Architecture & Folder Structure

```text
.
├── main.py                         # Existing Attendance FastAPI backend + conditional Student Portal mount
├── index.html                      # Existing Attendance homepage + single "Student Tools" menu & state preservation
├── data/
│   └── SRIT_Template_Seed.json     # Exact versioned SRIT templates + 7 branch-specific Vision & Mission records
├── portal/
│   ├── db.py                       # SQLite (WAL) schema migrations, seed importer, and storage paths
│   ├── auth.py                     # Signed HttpOnly guest sessions, optional Student Accounts, Author bridge
│   ├── models.py                   # Strict Pydantic schemas & validators (academicYear, branchCode, anti-tampering)
│   ├── templates_repo.py           # Versioned template CRUD, safe merge allowlist, publish/rollback/diff, offerings
│   ├── ai_provider.py              # Configurable Gemini/OpenAI provider, privacy sanitizer, schema guard, fallback PPT
│   ├── diagram_renderer.py         # EXIF/GPS photo sanitizer + high-DPI Pillow structured diagram renderer
│   ├── docx_builder.py             # Genuine OOXML editable Word (.docx) generator (Mini Project, Case Study, Seminar)
│   ├── layout_engine.py            # LibreOffice PAGEREF convergence loop + PNG page preview renderer
│   ├── pptx_builder.py             # Genuine 16:9 editable PowerPoint (.pptx) generator + bounds verifier
│   ├── routes_assignments.py       # Assignment Generator, drafts, photos, Author Template Editor, DOCX export API
│   ├── routes_notes.py             # Notes Sharing upload/search/filter/rate/report/download API
│   ├── routes_assistant.py         # Private Academic AI Assistant + Author-managed Official SRIT Notices API
│   ├── routes_ppt.py               # PPT Generator decks, slide outline edits, slide regen, PPTX export API
│   └── router.py                   # Isolated Student Portal router + owner switch guard
├── static/tools/
│   ├── tools.css                   # Shared responsive Vanilla CSS matching Attendance tokens (no Tailwind CDN)
│   ├── shell.js                    # Shared top bar ("Back to Attendance"), theme toggle, optional Account/Profile modal
│   ├── assignments.html / .js      # 3-step Assignment Generator (Details -> Content -> Review & Download) + Template Editor
│   ├── notes.html / .js            # Notes Sharing Hub
│   ├── assistant.html / .js        # Academic AI Assistant + Official SRIT Notices
│   └── ppt.html / .js              # PPT Generator + 16:9 live slide preview & outline editor
├── scripts/
│   └── generate_samples.py         # Generates 3 synthetic DOCX reports + 2 synthetic PPTX decks + PNG page previews
├── tests/                          # Automated pytest acceptance suite
├── Dockerfile                      # Lean default container (optional LibreOffice via --build-arg)
├── render.yaml                     # Render Blueprint config
├── requirements.txt
└── .env.example
```

---

## Core Modules

1. **Attendance Tracker (`/`) — Preserved Primary Homepage**
   - Pure async HTTP client (`httpx` + `BeautifulSoup` + `lxml` + AES-128-CBC), keeping baseline RAM around **~60–75 MB**.
   - Strict ECAP allowlist (`Academics -> StudentProfile.aspx` only) and immediate in-memory stripping of non-attendance data.
   - Author-only controls (5 taps on `4G`, `/#author`, or `Ctrl+Shift+A`): live telemetry, Maintenance Mode, Announcement Banner, Student Feature locks, and live **Enable Student Tools** switch.

2. **Assignment Generator (`/tools/assignments`)**
   - Supports **Mini Project** (A4, 7 branch-specific Vision & Mission templates: `CSE`, `CSM`, `CAD`, `ECE`, `EEE`, `MEC`, `CIVIL`), **Case Study** (Letter, 9-row metadata table, 9 consecutively numbered sections, 5-row 10-mark rubric), and **Seminar Report** (Letter, 13-row metadata table, SDGs, sanitized private photos with automatic EXIF/GPS stripping, 5-row 10-mark rubric).
   - Every new or duplicated draft starts with `academicYear = null` (explicitly chosen by student).
   - Exports genuine editable `.docx` files with native Word tables, `PAGE` footer fields, OOXML bookmarks + `PAGEREF` fields refreshed via LibreOffice when installed, and blank `Marks Obtained` / unsigned signature blocks.
   - Author Template Editor supports draft editing, publish (new version), rollback, diff comparison, and institutional logo/asset upload without affecting older pinned drafts.

3. **Notes Sharing (`/tools/notes`)**
   - Upload PDF, DOCX, PPTX, PNG, JPG, TXT (max 10 MB) with magic-byte content validation.
   - Combined search, branch, semester, subject filter, and sort (`Newest`, `Highest Rated`, `Most Downloaded`).
   - One changeable 1–5 star rating per authenticated Student Account per note, download counter, abuse reporting, and owner/Author delete.

4. **Academic AI Assistant (`/tools/assistant`)**
   - Private per-session/per-account multi-turn chat with Stop and Clear Chat controls.
   - College-specific questions only cite Author-verified **Official SRIT Notices** with notice date and never fabricate timetables, attendance, or college rules.

5. **PPT Generator (`/tools/ppt`)**
   - Generates genuine editable 16:9 `.pptx` files from a topic or a saved Seminar Report draft.
   - Independent controls for exact slide count (`4–20`), simplicity (`Simple`, `Balanced`, `Detailed`), tone (`Formal`, `Technical`, `Simple`), and visual theme (`Cobalt`, `Slate`, `Emerald`), plus slide outline reordering, per-slide editing, single-slide regeneration, and embedded speaker notes.

---

## Environment Configuration

Copy `.env.example` to `.env` (or configure in Render Dashboard -> Environment):

| Variable | Required | Default | Description |
|---|---|---|---|
| `ECAP_PORTAL_USER` | For live attendance | — | SRIT ECAP portal username |
| `ECAP_PORTAL_PASS` | For live attendance | — | SRIT ECAP portal password |
| `ADMIN_SECRET` | Recommended | — | Private passcode for Author Mode, `/api/diagnose`, Template Editor, and Notices |
| `ENABLE_STUDENT_TOOLS` | No | `true` | Set `false` to disable all Student Tools and run Attendance-only mode |
| `PORTAL_SESSION_SECRET` | Recommended | derived | Secret for signing guest and Student Account `HttpOnly` cookies |
| `PORTAL_DB_PATH` | No | `./data/portal.db` | SQLite database path (mount a persistent disk in production if keeping drafts/notes across redeploys) |
| `AI_PROVIDER` | No | `auto` | `auto`, one provider name such as `gemini`, `openai`, `claude` or `groq`, or an ordered list such as `groq,gemini,claude` |
| `GEMINI_API_KEY` | For AI drafting/chat | — | Google Gemini API key |
| `GEMINI_API_KEY_<n>`, `GEMINI_API_KEYS`, `GOOGLE_API_KEY` | No | — | Extra Gemini keys for failover: any number of numbered variables (read in numeric order, any letter case), or a comma- or newline-separated list. Empty and duplicate values are skipped. Keys only add capacity when they belong to separate Google Cloud projects. |
| `GEMINI_MODEL` | No | `gemini-helium` | Gemini model ID |
| `OPENAI_API_KEY` | For AI drafting/chat | — | OpenAI API key |
| `OPENAI_MODEL` | No | `gpt-4o-mini` | OpenAI model ID |
| `AI_API_KEYS`, `AI_API_KEY`, `API_KEY` | For AI drafting/chat | — | Keys from any mix of providers, separated by commas, spaces or new lines. The engine detects each key's provider. Optional forms: `provider:key`, and `key\|https://host/v1\|model` for a private service |
| `AI_AUTO_DETECT` | No | `1` | Set `0` to stop checking unrecognised keys against known providers |
| `<PROVIDER>_API_KEY` | No | — | A key for one named provider, such as `ANTHROPIC` (`CLAUDE`), `XAI` (`GROK`), `GROQ`, `DEEPSEEK`, `OPENROUTER`, `MISTRAL`, `TOGETHER`, `CEREBRAS`, `FIREWORKS`, `PERPLEXITY`, `NVIDIA`, `SAMBANOVA`, `MOONSHOT` (`KIMI`), `COHERE`, `HUGGINGFACE`, `QWEN`, `ZAI`, `MINIMAX`, `DEEPINFRA`, `NOVITA`, `NEBIUS`, `SARVAM`, `OLLAMA` or `POE`. The full list is in `portal/llm_providers.py` |
| `AP_KEY` | No | — | Key for the Andhra Pradesh AI Living Labs inference service (`https://inference-dashboard.ailivinglabs.ap.gov.in/v1`). It is sent only there |
| `<PROVIDER>_API_KEYS`, `<PROVIDER>_API_KEY_<n>` | No | — | Extra keys for any provider above |
| `<PROVIDER>_MODEL`, `<PROVIDER>_LIGHT_MODEL` | No | chosen automatically | Model ID, or a comma-separated list, for the providers above. `LIGHT_MODEL` serves simple report stages |
| `<PROVIDER>_BASE_URL`, `<PROVIDER>_MAX_TOKENS` | No | — | Override the endpoint or cap output length |
| `CUSTOM_AI_API_KEY`, `CUSTOM_AI_BASE_URL`, `CUSTOM_AI_MODEL` | No | — | Any other OpenAI-compatible service. `LLM_` and `AI_` work the same way. Any `<NAME>_API_KEY` with a matching `<NAME>_BASE_URL` ending in `/v1` is picked up; list other names in `AI_CUSTOM_PROVIDERS` |

With `AI_PROVIDER=auto`, the engine tries Gemini, then OpenAI, then the other configured providers, and moves to the next one when a provider fails. Custom endpoints must use HTTPS unless they run on localhost. Built-in web search uses Gemini or OpenAI only.

Keys with a distinctive format go straight to their provider. Other keys in `AI_API_KEYS` are checked against the known providers that issue keys of that shape, so those providers briefly receive the key. The result is remembered by a hash of the key.

---

## Run Locally & Test

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# Optional (Ubuntu/Debian) for exact LibreOffice PAGEREF refresh & PNG page preview:
# sudo apt-get install -y libreoffice-writer libreoffice-impress poppler-utils fonts-liberation

# Start server
ADMIN_SECRET=local-dev-secret uvicorn main:app --reload --port 8000

# Run full automated test suite
pytest -v

# Generate synthetic sample DOCX & PPTX files + rendered page PNGs
python3 scripts/generate_samples.py
```

---

## Key API Endpoints

### Attendance & Author (Preserved)
- `GET /` — Attendance Tracker homepage
- `GET /api/health` — Minimal `{"status":"ok"}` publicly; telemetry for authenticated Author
- `GET /api/config` — Public UI flags, announcement, maintenance mode, `studentToolsEnabled`
- `POST /api/attendance` — `{ "rollNumber": "..." }` -> Roll Number, Name, Present Attendance
- `POST /api/admin/login`, `POST /api/admin/logout`, `GET /api/admin/status`, `POST /api/admin/config`, `GET /api/diagnose`

### Student Portal (`/api/tools/*`, gated by `ENABLE_STUDENT_TOOLS` & Author toggle)
- **Identity & Profile:** `GET /api/tools/me`, `POST /api/tools/auth/{register,login,logout}`, `POST /api/tools/profile`, `POST /api/tools/guest/clear`
- **Templates & Branches:** `GET /api/tools/templates/current`, `GET /api/tools/templates/branch/{code}`, `GET /api/tools/course-offerings`
- **Author Template Editor:** `GET /api/tools/admin/templates`, `POST /api/tools/admin/templates/draft`, `POST /api/tools/admin/templates/publish`, `POST /api/tools/admin/templates/rollback`, `POST /api/tools/admin/templates/assets`
- **Assignments:** `GET/POST /api/tools/assignments/drafts` (supports `duplicateFromId`), `GET/PUT/DELETE /api/tools/assignments/drafts/{id}`, `POST .../upgrade-template`, `POST/PATCH/DELETE .../files`, `POST .../generate`, `POST .../regenerate-section`, `POST .../preview`, `POST .../export/docx`
- **Notes Sharing:** `GET/POST /api/tools/notes`, `GET /api/tools/notes/{id}/download`, `POST /api/tools/notes/{id}/rate`, `POST /api/tools/notes/{id}/report`, `DELETE /api/tools/notes/{id}`
- **AI Assistant & Notices:** `GET/DELETE /api/tools/assistant/history`, `POST /api/tools/assistant/chat`, `GET /api/tools/assistant/notices`, `POST/DELETE /api/tools/assistant/admin/notices`
- **PPT Generator:** `GET /api/tools/ppt/decks`, `POST /api/tools/ppt/generate`, `GET/PUT/DELETE /api/tools/ppt/decks/{id}`, `POST /api/tools/ppt/decks/{id}/regenerate-slide`, `POST /api/tools/ppt/decks/{id}/export/pptx`

---

## Rollback / Disabling Student Tools

- **Instant live rollback (zero redeploy):** Open **Author Control Panel** -> uncheck **Enable Student Tools** -> click **Save Live Controls**. Attendance continues uninterrupted; `/tools/*` and `/api/tools/*` return `503` for students.
- **Environment rollback:** Set `ENABLE_STUDENT_TOOLS=false` in Render Environment -> Save Changes. The portal router is never mounted at boot.
- **Docker with LibreOffice (for larger plans):** `docker build --build-arg INSTALL_LIBREOFFICE=true -t srit-portal .`
