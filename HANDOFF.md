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
