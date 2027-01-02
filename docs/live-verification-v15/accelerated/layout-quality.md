# Layout quality review

Reviewed at `1ab3b6f`. The engine fix is commit `b8cc2c4`. No live model calls were made, and no fixture, threshold or academic check was changed.

## Outcome

The 43 body pages below 85% fill come from how the offline fixture builder in `scripts/assignment_fixtures.py` allocates content. The earlier attribution holds, and `sparse-pages.csv` now records the specific cause for each page. The renderer had already chosen its loosest spacing on every one of them.

One separate, general engine defect was found and fixed. The rule that turns a flow diagram vertical on a short page measured spare room inconsistently across styles. It affects none of the 43 fixture pages, so the offline distribution is unchanged.

## Distribution

| Source and style | Below 85% | 85–88% | 88–95% | Above 95% |
|---|---:|---:|---:|---:|
| Modern | 10 | 13 | 79 | 5 |
| Classic | 16 | 13 | 73 | 5 |
| Original | 17 | 13 | 73 | 4 |
| Bundled samples (4 cases, 111 pages) | 0 | 15 | 96 | 0 |
| Fixtures (10 cases, 210 pages) | 43 | 24 | 129 | 14 |
| **Total before** | **43** | **39** | **225** | **14** |
| **Total after** | **43** | **39** | **225** | **14** |

Each run has 498 pages, including 177 non-body pages.

## Method

- Fill is the audited vertical span from the first to the last occupied band, divided by the declared frame: y = 60–778 pt (718 pt) for Modern and y = 48–778 pt (730 pt) for Classic and Original. The audit counts text lines and vector shapes at least 35 pt wide and 15–265 pt tall.
- All 498 pages were measured for leading, font size, extent, margins, gaps and the last element. Each of the 17 distinct sparse pages was viewed in at least one style, and 9 of the 14 crowded pages were viewed.
- To check whether a pattern generalizes, 111 saved live plans from `docs/live-verification-v15` (57 Case Study, 33 Mini Project, 21 Seminar) were re-rendered offline in all three styles with test form fields. This gives 1,917 body pages. Near-duplicate reruns are included, and 11 longer plans were skipped because the test input helper rejects their page counts.

## Why the 43 pages are short

The fixture builder assigns content by position and ignores how much each page holds. Its fitter adds a generic comparison figure or paragraph only when a page fails the hard gate (76% span, 45% band coverage or a 100 pt gap). A page between 76% and 85% is therefore left as built. The route's under-85% deepening pass needs a model, so it cannot help offline.

| Cause in the fixture builder | Pages (case: page) | Rendered pages |
|---|---|---:|
| The opening page gets three paragraphs (13 lines) and its table moves to page 3 | detailed-notes, experiment, mathematics, normalization: 2 | 10 |
| Twelve extra sentences and twelve review rows are dealt round-robin over seven pages, so the last two pages get one of each | experiment: 7, 8; mathematics: 8; normalization: 8; motor: 15 | 12 |
| Equations go only to the first six of eight truss pages | truss, truss-detailed: 16 | 6 |
| A fixed share of three paragraphs, an equation or short code block, and a two-row table | truss: 12, 14; truss-detailed: 14; normalization: 4 | 9 |
| The added notes paragraph lifted the page past the hard gate, so no figure was added. The same page in `humanities` received one | detailed-notes: 5 | 3 |
| The fitter moved a table here from an overflowing page 3 | mathematics: 4 | 3 |

Thirty-three pages use 20 pt leading and the ten opening pages use 18 pt, the maximum of each ladder. Band coverage is at least 45.75% and the largest internal gap is 41.9 pt. The unused space is at the foot of the page. The fixture references are bare titles with no source text, so there is no grounded material to add.

Thirty of these pages are short in Modern as well. The other 13 fall below 85% only in Classic or Original.

## Why Classic and Original measure shorter

Body text, tables, equations and figures have the same geometry in every style, and line counts match on these pages. The difference comes from the heading block of each style and from the frame used as the denominator.

| Page type | Classic vs Modern | Original vs Modern |
|---|---|---|
| Case Study or Seminar body | 0.5–0.7 points lower. The span is 6.2 pt longer, but the frame is 12 pt taller | 1.8–2.0 points lower (3.6 pt shorter span) |
| Opening page | 0.5–0.6 points lower (6.2 pt longer span) | 2.4 points lower (7.6 pt shorter span, including a 4 pt smaller table offset) |
| Mini Project body | 3.2–3.7 points lower (13–17 pt shorter span) | 4.5–4.6 points lower (22.8 pt shorter span) |

Modern stacks a chapter label above a 22 pt title. Classic and Original put both on one centred line. These are intentional style rules, and enlarging them would only raise the measurement. Across the replayed live plans, where spacing can adapt, mean fill is 92.2% for Modern, 92.4% for Classic and 92.1% for Original. The larger gaps of up to 8.7 points on Original opening pages in older runs predate commit `591b0d6`, which added the missing heading there.

## Page before the conclusion

Eight of the 43 pages precede a Mini Project conclusion. The fixture builder front-loads equations and deals remainders to early pages, which leaves the last page of the sequence thinnest. The production planner does the opposite and places a diagram on that page. None of the 99 replayed live pages in that position is below 85%, and their mean is 93.4%.

## Keep-together and rebalancing

PDF page boundaries are fixed in the plan, so no keep-together rule can push content to the next page. Figures and their captions, and tables and their captions, are laid out as units. No body page ends with a heading, in the offline matrix or in the replay.

`rebalance_adjacent_pages` moves a paragraph only between pages of the same chapter when one side is above 345 and the other below 245 load units. It cannot apply to the Case Study fixtures, whose pages are separate sections, or to the truss and motor pages, which each open with their own subheading.

All 42 DOCX files carry keep-with-next, non-splitting rows and repeated table headers. DOCX pagination was not measured.

## Pages at 85–88% and above 95%

All 39 pages at 85–88% are also at maximum leading. Fifteen belong to the bundled samples (`orders` 14 and 23, `policy` 5 and 8, `archive` 4, 6 and 8). Raising them would require more content or spacing beyond the 20 pt limit.

All 14 pages above 95% are fixtures at the tightest spacing for their font size: six at 14.8 pt, two at 15 pt in the tight table mode, one opening page at 15.5 pt, and five reduced to 11.5 or 11 pt. `algorithm` and `title-only` pack surplus fixture sections into short reports, and `experiment` and `mathematics` page 3 receive the table moved off the opening page. The lowest content ends at y = 774 pt, inside the 778 pt frame and 16 pt above the Modern footer rule. Text stays within x = 63–532.4 pt. The audit reported no overlap or clipping.

## Fixed defect: vertical flow threshold

`Report.body` draws a 3–5 step flow diagram top to bottom when a page has spare room. Commit `b92fc7a` aligned spacing with the audited frame but left this test measuring from below the heading to y = 754. Its nominal 88% threshold was really about 83% for a Modern Case Study page and 84–85% for Classic and Original. The same plan could therefore get a vertical diagram in one style and stay sparse in another. On page 6 of the saved `run119` plan, Modern measured 83.9% while Classic and Original measured above 91%.

The test now uses the audited frame in every style. Diagram sizing is unchanged, and a diagram still stays horizontal when the vertical form does not fit.

| Replayed live plans (1,917 pages) | Below 85% | 85–88% | 88–95% | Above 95% |
|---|---:|---:|---:|---:|
| Before | 38 | 63 | 1,574 | 242 |
| After | 32 | 58 | 1,585 | 242 |

Eleven rendered pages across nine saved plans improved, all landing between 90.9% and 92.1% at 18–19 pt leading. No page got worse.

## Figure reference numbering

`ensure_figure_references` in `portal/pdf_engine/content_recovery.py` inserted a paragraph while iterating with `enumerate`, so the same figure was counted twice. Later references carried the wrong number and sat beside the wrong figure. This affected `truss`, `truss-detailed`, `motor` and `mathematics`. None of the 122 saved live plans contained the generated sentence, but a live figure following an equation or table without a reference would have triggered it. The loop now steps past the inserted paragraph (`tests/test_v15_figure_references.py`).

After this fix the offline verifier passed 14/14 cases. Text changed on 51 of 498 pages. Distribution: 38 below 85%, 43 at 85–88%, 228 at 88–95%, 12 above 95%, 177 non-body. Five pages rose above 85% because they now carry the reference that belongs to their figure: page 8 of `mathematics` in all styles and page 15 of `motor` in Classic and Original. No new page fell below 85%. `sparse-pages.csv` keeps the original measurements and adds `fill_after_figure_fix_pct`. The 38 remaining pages are accepted fixture exceptions.

## Open findings outside this change

- **Final Case Study page.** All 17 replayed Case Study pages below 85% that end the report share one shape: two sections and a four-row table. The planner budgets 255 words there, and those pages held 203–240. The under-85% deepening pass skips the final body page by design. Changing the budget needs live validation.
- **Opening page density.** 50 of 234 replayed opening pages exceed 95%. Most Case Study cases were well over the 225-word budget. The opening ladder also stops at 15.5 pt leading and still aims at y = 754. Lowering that target would only tighten spacing.
- **Fixture structure.** Case Study fixtures print only the first heading of a merged page, so Scope and Conclusion are absent. The production planner and bundled samples keep them.

## Exceptions by page role

| Role | Pages | Measured span | Reason |
|---|---:|---|---|
| Cover | 42 | 85.7–99.1% | Fixed institutional composition |
| Vision & Mission | 15 | 74.4–82.0% | Official text of fixed length |
| Certificate | 15 | 91.3–95.2% | Fixed wording and signature space |
| Declaration | 15 | 51.5–92.3% | Fixed wording. Original places the sign-off close to the statement |
| Acknowledgement | 15 | 91.9–94.0% | Locked six-paragraph text |
| Abstract | 15 | 77.6–93.2% | Front matter. Only the bundled `orders` abstract is below 85% |
| Contents and indexes | 27 | 64.9–97.5% | Length follows the number of entries |
| Photo exhibits | 6 | 2.2–3.1% | The audit ignores images. The photographs fill the page at their natural aspect ratio |
| Evaluation and signatures | 27 | 96.2–98.6% | Fixed rubric, feedback and signature positions |

The 43 fixture pages are recorded as accepted exceptions caused by fixture allocation. That acceptance applies to the offline fixtures only and sets no precedent for generated reports.

## Historical Modern page 7 at 80.7%

No matching artifact was found in the saved metrics. The only page 7 near that value is `run25/dijkstra` in Classic (80.71%), where Modern measured 81.2%.

## Verification

- `python scripts/verify_assignment_pdfs.py --cases all`: 14/14 cases, with exact page counts and matching preview and download bytes.
- Independent inspection of 42 PDF and DOCX pairs found no issues, and extracted text matched the baseline on all 498 pages.
- `tests/test_v15_flow_fill.py` adds six tests. The three below-band cases fail with the old threshold.
- 105 layout, rendering, DOCX and quality-gate tests passed.
