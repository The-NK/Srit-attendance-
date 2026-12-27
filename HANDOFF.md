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
