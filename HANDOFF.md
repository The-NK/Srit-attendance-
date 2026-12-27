# SRIT V11 — Stable Named-ID Graphs & Bounded Local Recovery (In Progress)

Branch `fix/v11-graph-and-recovery` based cleanly on `origin/main` (`068775d27e9b000bde591fffc04c4f9733c3f8b6`). `main` and production deployment remain untouched.

## Root Cause Fixed (`Page group 7: Invalid node index`)
- **`portal/pdf_engine/academic.py` (`graph`)**: Replaced fragile positional grid-index coupling with stable named node IDs (`nodes: [{"id": "...", "label": "..."}]`, `edges: [{"from": "...", "to": "...", "type": "power|data|feedback"}]`). Deterministically normalizes valid legacy zero-based string-node graphs to the same canonical named-ID structure (idempotent) while strictly rejecting 1-based, negative, out-of-range, float, boolean, missing, stringified-numeric (`"0"`), positional-int-on-named-nodes, mixed-mode, unknown, or ambiguous endpoints — never blindly subtracting 1, clamping indices, dropping edges, or inventing components. Enforces full topology before layout (3–8 nodes, 1–14 typed edges, connected component, no self-loops, no duplicate or conflicting reverse non-feedback edges, and every `"feedback"` edge closing a directed forward loop). Removed the artificial 2D grid-adjacency rule so legitimate nonadjacent edges are valid.
- **`portal/pdf_engine/graphics.py`**: Separated graph semantics from render coordinates. Added a coordinate-free layout optimizer and 90° orthogonal edge router supporting adjacent edges (with parallel offset for antiparallel power+feedback pairs), same-row outer bypass tracks, cross-row center corridor lanes, `line()`-based `dashed_poly()` (fully compatible with `checkpoints.py` replay whitelist without `setDash`), styled component cards, optional title, and legend.
- **`portal/pdf_engine/planner.py`**:
  - Updated Step 3 `architecture` prompt schema and `_figure_repair_schema_hint()` to prefer stable named node IDs and remove grid-adjacency instructions.
  - Upgraded `_checked_figure()` to up to 2 bounded targeted local repairs (preserving page prose, caption, title, and chart series; passing exact `problem`, `attemptNumber`, `previousErrors`, `expectedSchema`, and `existingComponents`; failing closed cleanly on exhaustion without regenerating the report).
  - Moved `_polish_fig()` into `_parse_diagram()` so truncated diagram labels fail inside `_checked_figure()` and repair locally.
  - Added `_resolve_named_or_zero_based()` for ER/State diagrams and ER cardinality normalization (`1:M -> 1:N`, `M:1 -> N:1`, `M:N -> N:M`).
  - Hardened `_parse_optional_table()` (merges split `headers`+`rows`, extracts dict cell text), wrapped `_page_defect_reason()` table/equation/code checks in `try/except ValueError`, removed the stale 85s cutoff in `_regenerate_unique_table()`, raised display equation limit to 135 chars, and excluded non-rendered graph identifier keys (`id`, `from`, `to`) from `RAW_LATEX_RE` scanning in `validate_plan_v4_guards()`.
- **`portal/pdf_engine/quality_gate.py`**: Updated `_polish_fig()` and `_audit_plan_content()` to polish and verify printed node labels for canonical named-ID architecture figures.
- **`portal/ai_provider.py`**: Hardened `_parse_llm_json_lenient()` (strips UTF-8 BOM, bounded missing-comma loop 4→12, safe recovery of missing commas between JSON string array items while still strictly rejecting truncated JSON).
- **`tests/test_academic.py` & `tests/test_v11_graph_and_recovery.py`**: Updated `test_graph` for coordinate-independent routing and added 13 regression tests (32 subtests) covering named-ID graphs (3–8 nodes), legacy normalization, antiparallel power+feedback, exhaustive malformed endpoint rejections, Page group 7 `Invalid node index` bounded recovery + 2-attempt exhaustion, JSON/table/ER/state recovery, multi-style strict PDF audits (Mini Project 24p/12p, Case Study 9p, Seminar 9p across Modern/Classic/Original), and real FastAPI HTTP preview == download byte equality with unmocked `verify_claims` + `academic.audit` + `audit_pdf_bytes(strict_fill=True)`.

## Verification Completed So Far
- `node --check static/tools/assignments.js && node --test tests/draft_recovery.test.js`: **PASS (3/3)**
- `/tmp/srit_venv/bin/python3 -m unittest discover -s tests -v`: **PASS (86/86 tests in 49.97s, OK)**
- `/tmp/srit_venv/bin/pytest -v tests/test_v11_graph_and_recovery.py`: **PASS (13 passed, 32 subtests passed in 10.91s)**
- Full `pytest -v tests/` reached 80% with **0 failures** before being paused on user request for agent handoff.

## Remaining Tasks for Next Agent
1. Complete full `pytest -v tests/` run from start to finish and confirm 100% pass (0 failures).
2. Run offline portal verifier: `rm -rf /tmp/v11_verify && python3 scripts/verify_assignment_pdfs.py /tmp/v11_verify`.
3. Render and visually inspect PNGs of the new coordinate-free directed architecture diagrams (3-node, 6-node Induction Motor closed-loop with nonadjacent bypass + cross-row feedback, 8-node complex architecture, and antiparallel power+feedback) plus sample Mini Project / Case Study / Seminar pages across all 3 styles (`modern`, `classic`, `original`); fix any visual overlap, label collision, or routing defect discovered.
4. Check live Gemini provider credentials (`get_ai_provider_status()["configured"]`). If a live `GEMINI_API_KEY` is provided in runtime env, run real live Gemini generation (`scripts/verify_assignment_pdfs.py --live /tmp/v11_live` plus varied unfamiliar topics including Induction Motor in Mini Project, Case Study, and Seminar across all 3 styles), visually inspect every rendered page, verify all 7 quality categories, numerical evidence, source accuracy, and preview/download byte equality. If no API key is configured, report the live-test blocker honestly without fabricating live results.
5. Commit every verified milestone on `fix/v11-graph-and-recovery`, update this `HANDOFF.md` with final commit hashes, test counts, generated PDF paths, and honest 7-category scorecards, and keep `main` and production untouched until reviewed.

---

# Subject review milestone

Local branch `subject-review`, based on main 6994a85. The earlier milestone below has since shipped on main. This milestone has not been deployed.
Final local verification passed 149 pytest tests plus 17 subtests and 73 unittest tests (overlapping suites). One Starlette deprecation warning. JavaScript syntax and pip dependency checks passed.


## How to verify

Install requirements including Pint in the development environment. Use `python -m pytest -q tests`, `python -m unittest discover -s tests`, `node --check static/tools/assignments.js` and `python scripts/verify_assignment_pdfs.py --live /tmp/subject-live`. Live preflight currently reports no configured provider. The selected cloud instance has no attached secrets or runtime variables. Do not put credentials in this file or source control.

## What to review

- The outline may propose a named-variable workedFormula for an unfamiliar quantitative discipline. A restricted arithmetic interpreter checks dimensions, conversion and results and rejects unsupported syntax. Inputs are illustrative. Invalid proposals use the outline retry and missing worked steps use the existing page repair. Server recalculation also runs on edits. Existing dedicated examples still take priority.
- The planner can route a visual intent to existing architecture, ER, state, comparison or process renderers. It cannot invent a new specialist renderer.
- The academicReview response is separate from the legacy layout scorecard. For a fresh configured AI generation it runs a separate reading of the final plan before preview. The reviewer uses the same provider, at most two concurrent requests and a 60-second overall budget. Each content block is rated 0, 1 or 2 with reasons. The rating is five times the mean, independent of layout. Unsupported citations cap a block at 1 and detected near-repetition sets it to 0. Review does not certify submission readiness. A timeout, unverifiable passage after repair, or incomplete coverage withholds the rating. Edited and sample PDFs do not reuse the rating. Review can add provider charges and latency.
- The UI reports flagged counts and up to two findings. Full block results are in qa.academicReview. Block ids use zero for the abstract group and one-based body group numbers, followed by the zero-based block position.
- Verified against the published FIDVR Crossref abstract. Exact first sentence matched and replacing fifth-order with first-order failed. Tests use simulated AI responses. No independent human or second-provider review has occurred.

## Known limitations

Dimensional consistency does not prove physical relevance. This calculator covers named variables, products, ratios, sums, differences, squares and cubes. It does not validate every inline statement, domain assumption or existing legacy calculation. Exact text matching is limited to available Crossref abstracts for up to five DOI references. Interpretation is assessed by a model at block level and can be wrong. Non-DOI and full-text findings need human review. The academic review is advisory and does not automatically rewrite or block flagged drafts. No claim of universal coverage.

# Academic evidence milestone (partial, review only)

Branch `academic-evidence` starts at main 2392ab0. No deployment. This supersedes the branch and test status in the archived V10 notes below.

## What changed
- Planner builds discipline guidance and optional teaching inputs before allocating sections. Empty notes can use approved examples or a cited formula from a matching DOI passage. The same example is regenerated on the server when rendering edited drafts. The motor routine assumes steady motoring, shaft power and fixed locked-rotor impedance for the voltage comparison. It does not solve transients.
- Verify cited numeric records against the Crossref abstract and retain metadata. The published FIDVR DOI 10.3390/electricity6010008 returned a 2025 abstract during review. Metadata or abstract retrieval failure blocks use of a cited number. No full-text table extraction.
- Architecture figures accept 3 to 8 labels, row major on a two-row grid. Edges [from,to,type] use zero-based indices, adjacent cells and power/data/feedback. Feedback must close a cycle. Legacy blocks remain supported.
- score_pdf_v10 retains legacy heuristic scores for compatibility. academicPass is null, including on a layout pass. Never use scores alone as acceptance evidence.

## Remaining work
The discipline rules are preliminary. No universal verifier for arbitrary prose, paraphrase, scientific relevance, input ranges, dimensions, code execution, diagram meaning or citation entailment. A matched number can still be misinterpreted. Teaching values are illustrative. Only a few domains have examples, and the motor gate checks particular expected values rather than arbitrary designs. Additional source retrieval, per-section evidence binding, semantic repairs and independent review remain necessary. Do not claim simulation, live coverage or academic acceptance.

## Reproduction
143 pytest tests plus 9 subtests passed with one Starlette deprecation warning. 67 unittest tests passed. Offline portal verification passed for 12 PDFs and 156 pages across three styles. Contact sheets reviewed at thumbnail scale only. No independent factual score assigned.

Use an isolated test database as in scripts/verify_assignment_pdfs.py. Run python -m unittest discover -s tests and python -m pytest -q tests. The suites overlap. Run python scripts/verify_assignment_pdfs.py --live /tmp/academic-live with a configured development provider. The local preflight stopped with no configured provider. This matrix adds title-only motor, beam, bisection, event coalescing, cooling and Corn Laws topics. No live 24-page motor result exists for this milestone. Review all pages, inputs, diagrams, calculations and citations independently before release.

# SRIT assignment PDFs, V10 review

Branch `fix/assignments-v9` builds on `b774d29dbf5879e079c0adcfed7f99e1b43e0846`. Verified implementation `61be4d998e8cf6510208e409adc15c221817ab15`. Main stayed at `76fed9f42ad7dfbd7fc08eee8a832446cd3fd023`. No deployment. The previous V9 handoff remains in the base commit.

## Changes

Three-column ER diagrams reserve space for verbs and cardinalities. Cross-row links route around labels. The oral history seminar explains how to verify exhibit removal on the last applications page. Photo pagination already counted pairs correctly. The line chart fixture supplies independent evidence and checks rejection of unsupported data. The mock provider supplies fuller explanations across the report. Production evidence and density checks remain in force.

## Verification

- JavaScript syntax passed. V10 passed 9/9. Unittest discovery passed 60. Pytest passed 103 plus 9 subtests with one Starlette TestClient httpx deprecation warning. Suites overlap. The final ER routing adjustment was covered by unittest discovery and a second portal run.
- Compared 74 route declarations with main. Attendance and auth regression tests passed. This checks route signatures and tested behavior only.
- Local FastAPI TestClient generated 12 PDFs with synthetic student data. Open and download bytes matched. Preview pixels matched rendered PDFs. All 156 pages matched between runs. Strict audit recorded zero errors and warnings. Printed SQL checks passed. The 18 additional length variations also returned empty error and warning lists.
- Reviewed rendered sheets for orders 4, 13, 16, 19–20 and 23, policy 3–7, survey 3 and 7, archive 3–9 in each style. Checked declaration alignment, ER attributes, SQL wraps, hatch and ticks, transition labels, subscripts, numbered tables, 27.72 clearance and synthetic attachments. No visible clipping found on those sheets. Also inspected ER fixtures with 2, 3, 5 and 6 entities.
- Live verification blocked. The runtime reported no configured provider. Bind GEMINI_API_KEY or OPENAI_API_KEY securely at runtime. Then run `python scripts/verify_assignment_pdfs.py --live /tmp/v10_live` and review unfamiliar topics across all types and styles before release.

## Automated scorecards

Each score is out of ten. The columns measure academic presentation, typography and alignment, page utilization, diagrams and charts, numerical accuracy, technical depth, and research and references. The rubric deducts for detected defects. A full score means no deduction fired. It cannot establish independent academic quality or verify every cited claim. Span measures vertical extent on ordinary body pages, excluding front matter and final body exceptions. [All page measurements](docs/v10-pages.csv) include band coverage and largest internal gap.

| Report | Pages | Presentation | Type | Utilization | Figures | Numbers | Depth | Sources | Min span % | Mean span % |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| orders-modern | 24 | 10.0 | 10.0 | 10.0 | 10.0 | 10.0 | 10.0 | 10.0 | 90.04 | 93.15 |
| orders-classic | 24 | 10.0 | 10.0 | 10.0 | 10.0 | 10.0 | 10.0 | 10.0 | 86.76 | 91.54 |
| orders-original | 24 | 10.0 | 10.0 | 10.0 | 10.0 | 10.0 | 10.0 | 10.0 | 85.43 | 90.69 |
| policy-modern | 9 | 10.0 | 10.0 | 10.0 | 10.0 | 10.0 | 10.0 | 10.0 | 89.13 | 91.84 |
| policy-classic | 9 | 10.0 | 10.0 | 10.0 | 10.0 | 10.0 | 10.0 | 10.0 | 88.52 | 92.02 |
| policy-original | 9 | 10.0 | 10.0 | 10.0 | 10.0 | 10.0 | 10.0 | 10.0 | 86.97 | 89.84 |
| survey-modern | 9 | 10.0 | 10.0 | 10.0 | 10.0 | 10.0 | 10.0 | 10.0 | 91.76 | 92.79 |
| survey-classic | 9 | 10.0 | 10.0 | 10.0 | 10.0 | 10.0 | 10.0 | 10.0 | 91.1 | 93.72 |
| survey-original | 9 | 10.0 | 10.0 | 10.0 | 10.0 | 10.0 | 10.0 | 10.0 | 88.47 | 92.85 |
| archive-modern | 10 | 10.0 | 10.0 | 10.0 | 10.0 | 10.0 | 10.0 | 10.0 | 88.17 | 90.56 |
| archive-classic | 10 | 10.0 | 10.0 | 10.0 | 10.0 | 10.0 | 10.0 | 10.0 | 87.57 | 90.22 |
| archive-original | 10 | 10.0 | 10.0 | 10.0 | 10.0 | 10.0 | 10.0 | 10.0 | 86.23 | 88.85 |

## Cloud artifacts

- `/workspace/SRIT-V10-reports.zip` contains PDFs and metrics with hashes.
- `/workspace/SRIT-V10-proof.jpg` shows the Modern declaration, comparison, ER diagram and SQL.
- `/workspace/SRIT-V10-evidence.zip` contains all rendered pages, 21 proof sheets, ER examples, metrics and test logs.
- Regenerate locally with `python scripts/verify_assignment_pdfs.py /tmp/v10_verify`.
