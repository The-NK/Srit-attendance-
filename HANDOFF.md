# SRIT Student Tools reliability — work in progress

Integration branch: `cursor/student-tools-reliability-895f`, based on `e6d789cc2dff21549272eb50a18868d4aa5d23bd`.
Integrated through `95b0c54858fdd48674024577f2507de673e23e61`. Nothing has been deployed.

## Completed milestones

- `da6a7b8` — shared failure classification, safe errors, durable checkpoints, provider limits, metrics, privacy filtering and session revocation.
- `0793c90` — account recovery, login throttling, explicit guest-work transfer, transactional templates and shared accessibility improvements.
- `1cf9edb` — verified backup and restore, Windows memory measurement.
- `95b0c54` — integrated Notes Sharing Hub and Academic AI Assistant improvements.

## Parallel work

- `cursor/notes-assistant-895f` — integrated.
- `cursor/academic-reports-895f` — report evidence, editable DOCX, independent scorecards and generation reliability; integrate remaining commits.
- `cursor/presentations-895f` — presentation reliability and rendering; integrate remaining commits.

## Verification so far

- Existing pytest suite after the shared foundation: 212 passed, 49 subtests passed.
- New foundation tests: 21 passed.
- Account, foundation, template and attendance tests: 42 passed.
- Integrated notes, assistant, account and foundation tests: 82 passed.
- `tests/test_formula_recovery.py`: 8 passed.
- Backup and restore test: 1 passed.

## Live verification and next steps

The user added `GEMINI_API_KEY` as a Cloud Agents Runtime Secret. The current process cannot access it; its value was not printed. After resuming in an environment with the secret, check availability without printing it, verify Gemini connectivity, and run the live PDF matrix, including the 17-page Mini Project **Design and Analysis of a Steel Truss Bridge**.

Then finish integration, run all regression suites and offline verification, inspect browser flows and rendered artifacts, update this handoff, and open a pull request. Do not deploy without approval.

---

# Previous handoff (historical)

# SRIT V11 — Stable Named-ID Graphs & Bounded Local Recovery

Branch `fix/v11-graph-and-recovery` is based on `origin/main` (`068775d27e9b000bde591fffc04c4f9733c3f8b6`). `main` and the production deployment remain untouched pending review.

Implementation commits:

- `6012a17e73ef9c8cee2f79dc71b80a15f6be4843` — named-ID architecture graphs, coordinate-free routing, and bounded local recovery
- `d9ad36779c25b8a3b7717b498f60de9a2c0b2452` — outer-margin route detours so architecture edges stay off cards, plus Windows verification support

## Root cause fixed (`Page group 7: Invalid node index`)

- **`portal/pdf_engine/academic.py` (`graph`)**: Replaced fragile positional grid-index coupling with stable named node IDs (`nodes: [{"id": "...", "label": "..."}]`, `edges: [{"from": "...", "to": "...", "type": "power|data|feedback"}]`). Deterministically normalizes valid legacy zero-based string-node graphs to the same canonical named-ID structure (idempotent) while strictly rejecting 1-based, negative, out-of-range, float, boolean, missing, stringified-numeric (`"0"`), positional-int-on-named-nodes, mixed-mode, unknown, or ambiguous endpoints. Never blindly subtracts 1, clamps indices, drops edges, or invents components. Enforces full topology before layout (3–8 nodes, 1–14 typed edges, connected component, no self-loops, no duplicate or conflicting reverse non-feedback edges, and every `"feedback"` edge closing a directed forward loop). Removed the artificial 2D grid-adjacency rule so legitimate nonadjacent edges are valid.
- **`portal/pdf_engine/graphics.py`**: Separated graph semantics from render coordinates. Added a coordinate-free layout optimizer and 90° orthogonal edge router supporting adjacent edges (with parallel offset for antiparallel power+feedback pairs), same-row outer bypass tracks, cross-row center corridor lanes, outer-margin detours when corridor polylines would cross, `line()`-based `dashed_poly()` (compatible with the `checkpoints.py` replay whitelist without `setDash`), styled component cards, optional title, and legend. `architecture_route_conflicts()` reports crossings, collinear overlaps, and box hits.
- **`portal/pdf_engine/planner.py`**:
  - Updated the Step 3 `architecture` prompt schema and `_figure_repair_schema_hint()` to prefer stable named node IDs and remove grid-adjacency instructions.
  - Upgraded `_checked_figure()` to up to 2 bounded targeted local repairs (preserving page prose, caption, title, and chart series; passing exact `problem`, `attemptNumber`, `previousErrors`, `expectedSchema`, and `existingComponents`; failing closed on exhaustion without regenerating the report).
  - Moved `_polish_fig()` into `_parse_diagram()` so truncated diagram labels fail inside `_checked_figure()` and repair locally.
  - Added `_resolve_named_or_zero_based()` for ER/State diagrams and ER cardinality normalization (`1:M -> 1:N`, `M:1 -> N:1`, `M:N -> N:M`).
  - Hardened `_parse_optional_table()`, wrapped `_page_defect_reason()` table/equation/code checks in `try/except ValueError`, removed the stale 85s cutoff in `_regenerate_unique_table()`, raised the display equation limit to 135 chars, and excluded non-rendered graph identifier keys (`id`, `from`, `to`) from `RAW_LATEX_RE` scanning in `validate_plan_v4_guards()`.
- **`portal/pdf_engine/quality_gate.py`**: Updated `_polish_fig()` and `_audit_plan_content()` to polish and verify printed node labels for canonical named-ID architecture figures.
- **`portal/ai_provider.py`**: Hardened `_parse_llm_json_lenient()` (strips UTF-8 BOM, bounded missing-comma recovery, safe recovery of missing commas between JSON string array items, still rejecting truncated JSON).
- **`main.py`**: Skips the Unix-only `resource` import so Windows verification hosts can collect tests. `get_memory_rss_mb()` returns `0.0` when `resource` is unavailable.
- **`tests/test_academic.py` and `tests/test_v11_graph_and_recovery.py`**: Updated `test_graph` for coordinate-independent routing and added regression coverage for named-ID graphs, legacy normalization, antiparallel power+feedback, malformed endpoint rejections, Page group 7 bounded recovery, JSON/table/ER/state recovery, multi-style strict PDF audits, complex-route conflict checks, and FastAPI preview/download byte equality.

## Verification

Commands were run on the Windows verification host with Python 3.12.10 after commit `d9ad36779c25b8a3b7717b498f60de9a2c0b2452`.

- `node --check static/tools/assignments.js && node --test tests/draft_recovery.test.js`: **PASS (3/3)**
- `python -m unittest discover -s tests -v`: **PASS (87 tests in 28.050s, OK)**
- `python -m pytest -v tests/`: **PASS (173 passed, 49 subtests passed in 130.10s, 0 failures)**. One Starlette deprecation warning from `fastapi.testclient`.
- Offline portal verifier: `python scripts/verify_assignment_pdfs.py C:\tmp\v11_verify` (Windows path used for `/tmp/v11_verify`). Exit code 0. All 12 reports (156 pages) passed strict audit, printed SQL checks, PDFium preview match, and preview/download byte equality:
  - `C:\tmp\v11_verify\reports\orders-{modern,classic,original}.pdf` — Mini Project, 24 pages
  - `C:\tmp\v11_verify\reports\policy-{modern,classic,original}.pdf` — Case Study, 9 pages
  - `C:\tmp\v11_verify\reports\survey-{modern,classic,original}.pdf` — Case Study, 9 pages
  - `C:\tmp\v11_verify\reports\archive-{modern,classic,original}.pdf` — Seminar, 10 pages because two synthetic exhibit attachments add a page

## Automated 7-category scorecards

These are `score_pdf_v10` layout scores from the offline audits. Every portal PDF scored **10.0** in academic presentation, typography and alignment, page utilization, diagrams and charts, numerical accuracy, technical depth, and research and references, with 0 warnings. `academicPass` is `null` and `academicReview.status` is `unreviewed` on every audited PDF. A 10.0 layout score is not academic acceptance and is not a live-generation result.

| Report | Pages | Min ordinary span % | Mean ordinary span % |
| --- | ---: | ---: | ---: |
| orders-modern | 24 | 90.04 | 93.15 |
| orders-classic | 24 | 86.76 | 91.54 |
| orders-original | 24 | 85.43 | 90.69 |
| policy-modern | 9 | 89.13 | 92.11 |
| policy-classic | 9 | 88.52 | 92.02 |
| policy-original | 9 | 86.97 | 89.84 |
| survey-modern | 9 | 91.76 | 92.79 |
| survey-classic | 9 | 91.10 | 93.72 |
| survey-original | 9 | 88.47 | 92.85 |
| archive-modern | 10 | 88.17 | 90.56 |
| archive-classic | 10 | 87.57 | 90.22 |
| archive-original | 10 | 86.23 | 88.85 |

Sample renders under `C:\tmp\v11_figures\reports\` also audited `ok=true` with the same seven 10.0 category scores and 0 warnings. The coherent Induction Motor write-up is `motor12-{modern,classic,original}.pdf` (12 pages; min/mean ordinary span 93.47/93.99, 91.48/94.19, 94.01/95.19). Architecture figure PNGs are under `C:\tmp\v11_figures\arch-*.png`. Contact sheets are under `C:\tmp\v11_verify\sheets\`.

## Visual inspection

Rendered and inspected high-resolution PNGs for architecture figures in `modern`, `classic`, and `original`: 3-node, 4-node, 5-node, 6-node closed-loop Induction Motor with nonadjacent supply-to-motor bypass and PI-to-inverter feedback, 7-node, 8-node, and antiparallel power+feedback. After the outer detour, the 8-node Stage 1 to Stage 6 edge runs down the left margin and across the bottom channel without crossing the corridor edge. Motor and report pages show arrows stopping on card borders, readable labels, and no box-cutting routes.

Also inspected Mini Project, Case Study, and Seminar pages in all three styles, including `C:\tmp\v11_figures\pages\` and the portal contact sheets. Portal seminar page 10 is the evaluation and references page after the exhibit page; content sits in the upper half with open space below the signature lines, and the strict audit still passed. Local seminar sample renders without exhibit attachments are 9 pages. Original-style chapter titles that exceed the line width wrap onto a second underlined line; the wrapped words remain fully visible.

`mini-motor`, `case-motor`, and `seminar-motor` are layout fixtures: they keep the sample prose and swap in the Induction Motor title and architecture figure. Their body text still describes the original sample topic. They are not coherent Induction Motor reports. Use `motor12` for a topic-consistent motor report.

## Live Gemini blocker

`get_ai_provider_status()["configured"]` is `False` and `geminiKeyCount` is `0`. Runtime `GEMINI_API_KEY`, `GOOGLE_API_KEY`, `OPENAI_API_KEY`, and `GEMINI_API_KEYS` are unset. No app secrets are available to this workspace. Live generation was not run. No live PDFs, live scorecards, or live source-accuracy results exist for this milestone. `C:\tmp\v11_live` was not created.

## Remaining review items

- Keep `main` and production untouched until this branch is reviewed.
- Re-run `python scripts/verify_assignment_pdfs.py --live /tmp/v11_live` only after a development Gemini key is configured, then inspect those live pages independently, including unfamiliar topics and the Induction Motor report in Mini Project, Case Study, and Seminar across all 3 styles.
- Automated scores do not certify submission readiness.
- Earlier milestone notes remain in git history on `origin/main` and prior commits. They describe superseded graph-index behavior and must not be treated as the current V11 contract.
