# Systemic reliability correction (2027-01-02)

**Verdict: NOT READY.** The correction passes offline regression and hosted CI. The one permitted live run stopped during planning, so live academic correctness and end-to-end speed are still unmeasured. Do not merge or deploy without owner approval.

## Revision

Application revision `ef4d12bc7c6b23c47fd2ef946bb63ad7c903dc32`, built on `1b2008b`. Hosted CI [run 53288032538](https://github.com/The-NK/Srit-attendance-/actions/runs/53288032538) passed all three jobs on that exact commit. This record is in a later documentation-only commit.

## Scope of the policy

New reports built from server-retrieved research carry `reliability: 1` in their signed contract. Eligible saved drafts adopt it on resume. Contracts without meaning-based review keep their earlier behaviour. The direct-support checks apply to every meaning-based contract, and code boundary checks apply whenever code is planned or repaired.

## Persistent findings

`portal/pdf_engine/finding_ledger.py` records every blocking model finding in the job checkpoint.

- A finding is bound to the statement or block it concerns. Changes of case, spacing or punctuation, edits to neighbouring sentences and moving the text do not clear it.
- It closes when that content changes. Findings about contradictions, repetition or omissions can also close when the related content changes and the section is read again.
- On unchanged content, only independent evidence closes a finding: a support objection is answered when the separate entailment check confirms every flagged statement with a quote that holds its numbers. The quote is recorded.
- A new objection to text that already passed review is set aside. Contradictions, omissions and failed support checks still count.
- Every closure has a reason, summarised in `independentReview.findingLedger`.

## Enforced checks

| Area | Module | Enforcement |
|---|---|---|
| Bibliography | `bibliography.py` | One entry per work across DOI, arXiv, address and title variants. Duplicates are merged before writing and citations follow the kept record. A written report with a duplicate fails before any model call. |
| Claim support | `entailment.py` | Rejects proposals presented as established practice and absolute terms the source lacks. A span with unjudged content is not supported. Short claims and each source in a large citation group are judged. |
| Sections | `section_integrity.py` | Flags placeholders, truncated text, unanswered lead-ins, openings that refer to missing text, and prose sections under 25 words (16 for mini projects). Deleting a sentence alone must leave 30 words. |
| Code | `code_boundaries.py` | Runs examples in the restricted interpreter to find assertions that cannot fail, endless loops or recursion, broken invariants and clock or sequence state that moves backwards. |
| Diagrams | `diagram_semantics.py` | Checks edge types against the domain, misdirected feedback, duplicates, contradictions, disconnected parts, decision branches, cycles in sequential flows, overlapping comparisons and captions. Safe corrections are applied directly. |

## Regression coverage

- `tests/fixtures/v15_failure_corpus.json.gz`, built by `scripts/build_failure_corpus.py`, holds 326 captured failures, 550 blocking findings across all three report types, the review sequences of live9c and live9d, and the live9d report.
- `tests/test_v15_failure_replay.py` replays each finding against a lenient second review and checks that each captured failure has bounded recovery. Captured failures are replayed through these components. Their original full generations are not re-executed.
- Generalized adversarial fixtures are in `test_v15_systemic_reliability.py`, `test_v15_direct_support.py`, `test_v15_code_boundaries.py`, `test_v15_diagram_accuracy.py` and `test_v15_paid_routes.py`.

## Fewer reviews and budget

- After a repair, only changed sections, summaries that rest on removed material, and sections whose related content changed are read again.
- Section reviews are cached per section. A section reread because its context changed bypasses that cache.
- An inexact reviewer quote is settled from the source passage without another review call.
- A repaired paragraph that passed its fidelity check and stands alone skips a second coherence reading.
- Runs with a call cap overlap independent checks while more than 12 calls remain.

`portal/stage_budget.py` sets call and time budgets for 24 stages from the live9c and live9d measurements. For 9 pages the totals are 70 successful calls and 300 s, and stages that grow with length scale up. Each job logs `Assignment stage budget`. After 45 review calls and at least one repair round in a pass, further model repairs stop and final cleanup runs. No check is skipped. The 300 s budget reflects measured free-tier performance and is above the 60–120 s target.

Synthetic benchmark (`scripts/bench_critical_path.py --policy`):

| Scenario | Calls before → after | Sections reviewed before → after |
|---|---|---|
| Clean review | 11 → 11 | 18 → 18 |
| 14 flagged paragraphs | 30 → 29 | 37 → 33 |
| 3 flagged paragraphs | 22 → 21 | 26 → 22 |

## Paid routes

`providers.route_allowed()` decides every inference request at selection and again at send time. Vertex needs `SRIT_ALLOW_PAID_PROVIDERS=1`, even when the flag is unset. With `=0`, which `render.yaml` sets, paid providers, unknown providers and custom URLs on known paid hosts are refused, redirects are not followed, and OpenRouter accepts only zero-priced requests. With the flag unset, the earlier behaviour for other explicitly configured providers remains.

## Offline verification

pytest 2355 passed with 69 subtests. Node 35 passed, including Pocket Universe. Offline reports 14/14 in all three styles. `verify_student_tools` passed. No frontend file, V15.1 acceptance rule or `render.yaml` setting changed. Two existing tests that exercise the Vertex fallback now opt in explicitly.

## Live run live9e

One fresh 9-page case study, "Circuit breaker pattern for fault tolerance in microservices", from a pinned worktree at `ef4d12b` with a cap of 100 calls. No manual Resume and no second run.

| | |
|---|---|
| Result | 503 `GENERATED_CODE_REPAIR_INCOMPLETE` |
| Elapsed | 113.96 s |
| Provider calls (successful) | 19 (12) |
| Failed calls | 5 × 429, 1 timeout, 1 cancelled |
| Automatic pipeline passes | 3 |

- Cause: the existing limit of 18 lines under 76 characters rejected the planned 23-line example and all eight repairs (18–20 lines, up to 80 characters). The new boundary checks rejected none of them.
- 72 s went to one source-screening call: `gemini-helium` timed out after 55 s and `gemini-3.8-flash` was cancelled after 17 s. Planning took 8.2 s and eight code repairs took 13.8 s.
- Over budget: analysis repair (8 of 3 calls), source screening (80 of 45 s) and research expansion (87 of 60 s).
- The run ended before writing, so the finding ledger, section, diagram and support checks and overlapped review were not exercised live.
- The unreviewed plan had weaknesses. It labelled the share of time before the breaker opens as "effective system availability", and after recovery the example kept old failures in its window, so one more failure would reopen it. The analysis checks had not run yet.
- The log reported rebuilding a saved research ledger over an author name that is only an initial, on every pass.
- No paid route was used. The one quota refusal that named a tier named the free tier.

Metrics: `live-9e-metrics.json`.

## Scheduled live test

Pinned to `ef4d12bc7c6b23c47fd2ef946bb63ad7c903dc32` in `scheduled-live-pin.json`: one submission after 2027-01-03 08:00 UTC. The schedule itself is held by an earlier agent session that this session could not reach, so whoever runs it must use this pin. Superseded by `00f5142`; see `code-recovery.md`.

## Open risks

- No completed live report under this policy. Stricter checks and persistent findings may lower the completion rate.
- Code-length repair can repeat without converging, and software topics have no server-side fallback.
- The timeout cap still does not apply to a model that has already succeeded.
- The offline saving in calls is small. The larger expected saving, from skipped quote retries and the review budget, is unmeasured.
