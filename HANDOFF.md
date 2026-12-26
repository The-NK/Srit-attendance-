# SRIT Assignment PDF Generator V9 — Engineering Handoff

## Branch & Commit State

- **Active branch:** `fix/assignments-v9`
- **Production branch (`main`):** Untouched at `76fed9f42ad7dfbd7fc08eee8a832446cd3fd023` (no merge, no production deploy)
- **Commits on `fix/assignments-v9` (newest first):**
  1. **This handoff commit** — Adds `HANDOFF.md`
  2. `cb30b1ad56744c08b0f1ca41c4d3e04d3bef4306` (`cb30b1a`) — `fix(v9): harden provenance unit/regex matching and bounded qualitative retry in planner`
  3. `9e04810` — `Validate assignment evidence and rendered figures across styles and add reproducible portal reports` (prior Codex session)
  4. `37deb40` — `Apply v9 plan and render guards to current portal and port eight semantic regressions` (prior Codex session)

---

## Completed Work

### 1. Audit of Existing V9 Integration (`37deb40`, `9e04810`)
Verified that prior Codex commits on `fix/assignments-v9` already integrated:
- `portal/pdf_engine/semantic_v9.py` (repetition, table-reuse, strict figure contract, performance-claim evidence, bar-chart evidence, worked-table & domain checks)
- `portal/pdf_engine/provenance.py` (server-side provenance verification, no client proof trusted, display-equation and chart binding, worked-example edit protection)
- `portal/pdf_engine/calculations.py`, `worked_examples.py`, `database_demo.py`, `database_example.py` (reproducible SQLite schema/query/test demo, MDP policy evaluation, Trigonometry tower survey, Oral History archive consent workflow)
- Strict fail-closed figure rendering across all 3 styles (`modern`, `classic`, `original`), reading-order footers, full heading/caption wrapping, `strict=True` even when `includeAll=False`, and `generatedFor` stale-plan protection
- `scripts/verify_assignment_pdfs.py`, `tests/test_semantic_v9.py`, and `tests/test_v9_integration.py`

### 2. Additional V9 Defects Found & Fixed (`cb30b1a`)
- **`portal/pdf_engine/provenance.py`**
  - Added `_valid_quantity_match(raw_num, ws, raw_unit)` to eliminate false-positive quantity matches on calendar decades (`1970s`, `1980s`, `2020s` previously parsed as seconds) and glued lowercase item labels (`Section 2b`, `Clause 4b`, `Part 3v` previously parsed as bytes/volts), while preserving genuine measurements (`140ms`, `45 ms`, `40%`, `12 MB`, `240 B`, `5 V`, `30°`, `10s`).
  - Expanded `unit()` canonicalization for singular/plural pairs (`point` -> `points`, `iteration` -> `iterations`, `cycle` -> `cycles`, `unit` -> `units`, `task` -> `tasks`, `hour` -> `hours`, `volt`/`volts` -> `v`, `util` -> `utils`, `kbyte`/`mbyte`/`gbyte`, `request/s`, `transaction/s`, `transactions/s`).
  - Updated `check_chart()` title unit validation to accept either canonical unit (`ms`) or raw unit label (`milliseconds`), and corrected capture group indexing after adding explicit whitespace capture.
- **`portal/pdf_engine/semantic_v9.py`**
  - Canonicalized bar-chart evidence units via `provenance.unit()` and compared values with `math.isclose(..., rel_tol=1e-9, abs_tol=1e-9)` so singular/plural or float formatting differences do not spuriously reject valid chart evidence.
- **`portal/pdf_engine/planner.py`**
  - Removed the Step 2 prompt contradiction when `notes` contains no numerical evidence by branching explicitly on `has_notes_evidence = bool(provenance_quantities(notes) or ("=" in notes))` (pure qualitative analysis + topical glossary when no numerical notes are supplied; strict notes-only quantities/equations when supplied).
  - Added bounded 1-retry validation in Step 2 (validating `project_table` for `mini` plus `verify_claims` on outline abstract, conclusion, table, and `numericEvidence`, retrying once with the exact failure reason).
  - Added per-page `_page_defect_reason` pre-validation in Step 3 `_run_batch` checking required `includeTable` presence and `verify_claims`, feeding exact failure reasons into the existing 1-shot targeted batch repair.
  - Guarded empty `paras_clean` against an unhandled `IndexError` (HTTP 500) after `fallback=""`.
  - Preserved `verify_claims(plan, notes)` execution before `validate_and_polish_plan(k, plan)` (so `plan["quantitySources"]` is populated for `validate_semantics`) and re-verified after bounded `repair_arithmetic_async` and final guards.
- **`tests/test_v9_integration.py`**
  - Added `test_provenance_decades_section_labels_and_plural_units` and `test_step2_and_step3_bounded_qualitative_retry_on_unsupported_claims`.

---

## Test & Verification Results (Post-`cb30b1a`)

| Check | Command | Result |
| --- | --- | --- |
| Frontend JS syntax | `node --check static/tools/assignments.js` | **PASS** (exit 0) |
| Unit tests (`unittest`) | `/tmp/srit_venv/bin/python3 -m unittest discover -v` | **PASS** — **51 tests OK** in 21.14s (`test_quality_gate.py`, `test_semantic_v9.py`, `test_v9_integration.py`, etc.) |
| Full `pytest` suite | `/tmp/srit_venv/bin/pytest -v tests/` | **PASS** — **94 passed, 9 subtests passed** in 153.49s |
| Real portal PDF matrix (offline worked examples) | `/tmp/srit_venv/bin/python3 scripts/verify_assignment_pdfs.py /tmp/v9_verify_final` | **PASS** — **12/12 PDFs passed** (4 reports x 3 styles), byte-identical preview/download, pixel-exact `pageUrls`, printed SQLite DDL/query independently executed and verified, **0 warnings** |
| Extra edge-case renders (portal pipeline) | 1-photo Seminar (`original`), 3-photo Seminar (`classic`), 14p Mini (`modern`), 7p Case Study (`original`) | **PASS** — 4/4 passed strict audit with 0 warnings and clean visual layouts |
| Offline stress matrix (prior baseline + verified layout engine) | Mini Trig 12p–17p, Case Study Trig 6p–11p, Seminar 0/1/2/3 photos x 3 styles | **PASS** — 20/20 configurations (60 PDFs) |
| Route & security regression smoke test | `TestClient` against `/`, `/api/health`, `/api/config`, `/tools/assignments`, `/tools/notes`, `/tools/ppt`, `/tools/assistant`, `/api/attendance` | **PASS** — all GET routes HTTP 200; `/` retains `SRIT Attendance Tracker` and `Created by Dept of CAD`; `/api/attendance` anti-scraping guard intact |
| Live Browser UI verification (Desktop 1280x800 + Mobile 390x844) | Temporary local `uvicorn` on `127.0.0.1:8765` inspected via browser subagent | **PASS** — `/` renders cleanly with zero console errors; `/tools/assignments` generates 24p Mini Project worked example, switches cleanly across Modern / SRIT Classic / SRIT Original with 24 loaded page images each, verified Open/Download URLs, zero mobile page overflow |

### Per-Report PDF Audit Metrics (`/tmp/v9_verify_final/metrics.json`)

| Report & Style | Pages | Body Pages | Warnings | Bookmarks | Links | Body Vertical Span | Body Band Coverage | Max Internal Gap |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `orders-modern` (Mini Project, SQLite DB) | 24 | 16 | 0 | 24 | 44 | 81.7–93.2% | 48.0–65.2% | 29.5 pt |
| `orders-classic` (Mini Project, SQLite DB) | 24 | 16 | 0 | 24 | 44 | 78.5–94.2% | 45.3–61.8% | 39.3 pt |
| `orders-original` (Mini Project, SQLite DB) | 24 | 16 | 0 | 24 | 44 | 80.8–92.9% | 45.2–61.9% | 39.3 pt |
| `policy-modern` (Case Study, MDP) | 9 | 7 | 0 | 9 | 3 | 82.1–91.0% | 47.6–66.6% | 36.3 pt |
| `policy-classic` (Case Study, MDP) | 9 | 7 | 0 | 9 | 3 | 81.6–93.6% | 46.2–64.8% | 44.7 pt |
| `policy-original` (Case Study, MDP) | 9 | 7 | 0 | 9 | 3 | 80.3–95.4% | 46.0–62.5% | 46.7 pt |
| `survey-modern` (Case Study, Trig) | 9 | 7 | 0 | 9 | 3 | 86.2–92.4% | 52.2–66.6% | 31.5 pt |
| `survey-classic` (Case Study, Trig) | 9 | 7 | 0 | 9 | 3 | 85.7–93.1% | 50.6–64.8% | 41.9 pt |
| `survey-original` (Case Study, Trig) | 9 | 7 | 0 | 9 | 3 | 84.3–94.6% | 50.5–64.3% | 33.1 pt |
| `archive-modern` (Seminar, Oral History + 2 photos) | 10 | 7 | 0 | 10 | 2 | 80.0–93.0% | 47.5–73.8% | 36.3 pt |
| `archive-classic` (Seminar, Oral History + 2 photos) | 10 | 7 | 0 | 10 | 2 | 79.5–94.1% | 46.0–73.7% | 41.9 pt |
| `archive-original` (Seminar, Oral History + 2 photos) | 10 | 7 | 0 | 10 | 2 | 78.2–92.6% | 45.9–71.4% | 36.3 pt |

**Extra Edge-Case Renders (`/tmp/v9_extra_sheets/`):**
- `seminar_1photo_original` (10p, unpaired single photo centered cleanly): 0 warns, span 78.2–92.6%, bands 45.9–71.4%, maxGap 36.3 pt
- `seminar_3photos_classic` (11p, paired + unpaired photo page): 0 warns, span 79.5–94.1%, bands 46.0–73.7%, maxGap 41.9 pt
- `mini_14p_modern` (14p Trigonometry Mini Project): 0 warns, span 90.4–94.0%, bands 46.4–68.5%, maxGap 29.5 pt
- `case_7p_original` (7p Trigonometry Case Study): 0 warns, span 78.9–95.6%, bands 45.9–63.0%, maxGap 37.1 pt

---

## Generated PDF & Visual Inspection Paths

- **Full 12-PDF verification directory (reports, per-page PNGs, contact sheets, `metrics.json`):**
  - `/tmp/v9_verify_final/reports/` (`orders-{modern,classic,original}.pdf`, `policy-{modern,classic,original}.pdf`, `survey-{modern,classic,original}.pdf`, `archive-{modern,classic,original}.pdf`)
  - `/tmp/v9_verify_final/sheets/` (21 contact sheets covering all 156 rendered pages; visually inspected across all report types and styles)
  - `/tmp/v9_verify_final/metrics.json`
- **Extra edge-case contact sheets:**
  - `/tmp/v9_extra_sheets/{seminar_1photo_original,seminar_3photos_classic,mini_14p_modern,case_7p_original}.jpg`
- **Persisted sample PDFs & proof collage (conversation artifact directory):**
  - `/home/antigravity/.gemini/jetski/brain/v1/default/jetski_remote_agents_3p_devbox/5e4758b0-5c2a-47e4-9000-9a895f5ab328/SRIT_v9_Mini_Project_24p_Orders_Original.pdf`
  - `/home/antigravity/.gemini/jetski/brain/v1/default/jetski_remote_agents_3p_devbox/5e4758b0-5c2a-47e4-9000-9a895f5ab328/SRIT_v9_Mini_Project_24p_Orders_Modern.pdf`
  - `/home/antigravity/.gemini/jetski/brain/v1/default/jetski_remote_agents_3p_devbox/5e4758b0-5c2a-47e4-9000-9a895f5ab328/SRIT_v9_Case_Study_9p_Policy_Original.pdf`
  - `/home/antigravity/.gemini/jetski/brain/v1/default/jetski_remote_agents_3p_devbox/5e4758b0-5c2a-47e4-9000-9a895f5ab328/SRIT_v9_Case_Study_9p_Survey_Modern.pdf`
  - `/home/antigravity/.gemini/jetski/brain/v1/default/jetski_remote_agents_3p_devbox/5e4758b0-5c2a-47e4-9000-9a895f5ab328/SRIT_v9_Seminar_10p_Archive_Classic.pdf`
  - `/home/antigravity/.gemini/jetski/brain/v1/default/jetski_remote_agents_3p_devbox/5e4758b0-5c2a-47e4-9000-9a895f5ab328/v9_verified_sheets_proof.png`

---

## Remaining Tasks Before Merging to `main`

1. **Live AI Provider Verification (`--live`) — NOT YET EXECUTED LOCALLY:**
   - This VM has no `GEMINI_API_KEY`, `GOOGLE_API_KEY`, or `OPENAI_API_KEY` set in its environment, and production Render was intentionally left untouched.
   - Before merging `fix/assignments-v9` into `main`, run the live AI matrix in a non-production environment (or Render PR preview) with an active provider key:
     ```bash
     python3 scripts/verify_assignment_pdfs.py --live /tmp/v9_verify_live
     ```
   - Inspect all generated contact sheets in `/tmp/v9_verify_live/sheets/` and also test 2–3 freeform user topics with `notes=""` (qualitative-only mode) as well as notes containing numerical inputs/equations to verify real-provider compliance with Step 2/Step 3 bounded retries and `verify_claims`.
2. **Review & Merge Gate:**
   - Open a PR from `fix/assignments-v9` -> `main`, review diffs (`git diff main..fix/assignments-v9`), confirm live AI verification passes cleanly, and only then merge/deploy to production.
