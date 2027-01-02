# SRIT V15.1 accelerated release decision

**Verdict: NOT READY.** Do not merge or deploy without explicit owner approval. `render.yaml` has `autoDeploy: true`.

- Branch: `cursor/srit-recovery-speed-universe-98a1`, draft PR #7 against `main`.
- Application revision: `85216e297aacc2c0c26b333102ea5158abbd8aba`. Later commits on this branch add documentation only. The final head and its hosted CI run are recorded on PR #7.
- Source: hotfix `1c2e6082789ec3ebb65d36289430545ec68af6f2`, which descends from `b7f5892e1afc4c3e4e83b6e31fcb54da88a6c715`.
- Environment: Windows, Python 3.12, pytest 9.2.0, Node 22. Live runs used `SRIT_ALLOW_PAID_PROVIDERS=0` and `SRIT_REQUIRE_CAPABLE_MODELS=1`.

## Reliability and quota update (`85216e2`)

- `quota-routing.md`: separate routing and expiring state for grounded search. On fake transport a refused search costs 3 calls, down from 31, and the next 10 cost none.
- `review-integrity.md`: stable claim IDs, snapshot-bound references, item-level retries. The discard fallback from `3ef692a` is removed.
- `recovery-and-checkpoints.md`: provider outages no longer charge the academic budget; checkpoints are bound and fenced; storage on Render Free remains ephemeral.
- `critical-path.md`: breakdown of the 150 calls. In a synthetic wide repair, calls fell from 41 to 33 with rounds unchanged. A clean review is unchanged.
- Each submission logs `Assignment job metrics` with physical calls and stage wall time.
- Fresh offline at `85216e2`: pytest 1841 passed, 69 subtests passed, 0 failed.
- Live: not run on this revision. All six keys had exhausted the daily free-tier quota for `gemini-3-flash`, which resets at midnight Pacific. One 9-page check is deferred until then.

## Incident

The original student draft was unavailable. The `PERFORMANCE_EVIDENCE_REQUIRED` incident was reconstructed with a synthetic unsupported claim ("The query latency was 0.5 s for 100 records."). Nothing here establishes the exact content of the real incident.

## Changes

| Commit | Change |
| --- | --- |
| `1c2e608` | Earlier hotfix: withdraw unsupported generated performance claims within the same job. |
| `48776c2` | Supplied patch: withdrawal requires matching metrics and units. |
| `98a3aa0`, `05623ae` | Persisted recovery budget, one in-job regeneration, re-review after repair. |
| `d13258e` | Per-page investigation of sparse fixture pages. |
| `e122925` | Overlapped review checks and reuse of bound verdicts (`performance.md`). |
| `70c2d85` | Optional Pocket Universe on the preparing screen (`pocket-universe.md`). |
| `fa289ef`, `3ef692a` | Handling of unknown reviewer statement references (finding F1). |
| `2314283`..`85216e2` | Recovery engine, checkpoint fencing, quota routing, review integrity, repair batching, job metrics. |

## Gates

| Gate | Status | Evidence |
| --- | --- | --- |
| 01 Lineage | VERIFIED | Descends from `1c2e608`; no files deleted. |
| 02 Reconstructed incident | VERIFIED | `tests/test_v15_integration.py` variants for direct, background, restored and post-review paths; `tests/test_v15_tied_evidence.py`, `tests/test_v15_claim_hotfix.py`. |
| 03 Bounded recovery | VERIFIED | `tests/test_v15_recovery_budget.py`, `tests/test_v15_recovery_engine.py`. The ledger lives on local disk, so a Render Free restart clears it. |
| 04 Protection | VERIFIED | Existing account, isolation, cancellation and publication regressions in the full suite. The ledger is removed with the draft. |
| 05 Academic correctness | BLOCKED | No live report completed, so there is no fresh live academic evidence. |
| 06 Artifact contract | VERIFIED | 14/14 offline cases, 42 PDF/DOCX pairs, 498 pages. |
| 07 Sparse pages | VERIFIED | All 43 sub-85% pages investigated in `sparse-pages.csv`. They remain open as fixture limitations. |
| 08 Measured sizes | BLOCKED | 24-page run not attempted; neither attempted run completed. |
| 09 Speed target | BLOCKED | Only synthetic review-stage figures. No live speedup is claimed. |
| 10 Provider policy | VERIFIED | Both flags pinned in `render.yaml`; only Gemini was called live; existing provider regressions pass. Production environment values were not inspected. |
| 11 Pocket Universe | BLOCKED | 18/18 mocked browser scenarios passed. Real screen reader, CPU/heap and non-Chromium proof is missing. |
| 12 Overall evaluation | BLOCKED | Offline checks passed; focused live checks produced no completed report. |
| 13 Hosted CI | PENDING | Recorded on PR #7 for the final head. Earlier heads through `f7f15d8` were green. |
| 14 Rollback and next steps | VERIFIED | Below. |

## Offline evidence

- Earlier, `3ef692a`: pytest 1679 passed, 69 subtests passed, 0 failed.
- `70c2d85`: unittest 179 passed (overlaps pytest); Node 25 passed; student tools 4 passed, 2 skipped (assistant and presentations need `--live`); reports 14/14. Later commits touch only live review validation, so these were not rerun.
- Page fill across 498 pages: 43 below 85%, 39 at 85–88%, 225 at 88–95%, 14 above 95%, 177 non-body. This matches the kit baseline.
- Sparse pages by fixture: mathematics 9, experiment 8, normalization 7, truss 7, detailed-notes 5, truss-detailed 5, motor 2. The lowest is 78.34% on page 16 of `truss-original` and `truss-detailed-original`, before the conclusion. All come from fixed fixture content in `scripts/assignment_fixtures.py`.

## Live evidence (started at `70c2d85`, degraded free tier, one first submission each)

| Size | Case | Result | Elapsed | Transport calls (ok) | Repair requests | In-job recoveries |
| --- | --- | --- | --- | --- | --- | --- |
| 9 | Case study, "Caching strategies in web applications" | 0/1, 503 `ACADEMIC_VERIFICATION_INCOMPLETE` | 272.86 s | 86 (45) | 3 | 2 |
| 17 | Mini project, "Analysis of forces in a planar steel roof truss" | 0/1, 503 at the 150-call probe cap | 1225.91 s | 150 (81) | 13, plus 6 claim, 6 figure, 6 layout | 2 |
| 24 | Mini project, "Heat transfer through insulated composite walls" | Not run | – | – | – | – |

- 9 pages: 33 HTTP 429 (30 grounded search, 3 daily free-tier quota), 6 HTTP 503, 1 HTTP 404, 1 timeout.
- 17 pages: 40 HTTP 429 (10 daily free-tier quota), 16 timeouts, 11 HTTP 503, 2 HTTP 404. The first in-job recovery followed daily quota exhaustion. Coherence checks took 504 s of summed request time.
- The 17-page run started at `70c2d85`, but `independent_review.py` was edited in the same checkout while it ran. That module is imported lazily, so the run may have used the `fa289ef` or `3ef692a` review code. Its log has no unknown-statement error. Run future checks from a pinned worktree.
- 24 pages was skipped because quota was exhausted and the provider was degraded.
- Historical comparison, not rerun: about 214 s for one 9-page smoke run and 328 s for one 17-page run partly on lightweight models. Neither is comparable to these conditions.

## Findings

**F1 (major, independent review).** Expected a valid section review. Observed repeated `s3.0: claim refers to an unknown report statement` in the 9-page run; the same error appears in many historical runs. Historical reviewers used bare block IDs, quoted text or invented IDs. Correction: unambiguous references resolve to exact report text, the retry prompt explains valid IDs, and after retries an unlocatable claim is set aside only on a clean passing review that keeps another claim and only when that claim could not raise a finding (cited claims are re-judged from the passage). Evidence: `tests/test_v15_review_identifiers.py`. Uncertainty: the live response was not captured, so this may not cover the observed case. Superseded by `review-integrity.md`. Status PENDING live confirmation.

**F2 (major, provider capacity).** Free-tier daily quota (20 requests per day for `gemini-3-flash` per key) and provider timeouts prevented completion. Each run spent 30 calls on refused grounded search. `quota-routing.md` limits that; daily quota itself remains. Status BLOCKED.

**F3 (minor, budget accounting).** The harness's own cap error and the first 17-page failure, which followed quota exhaustion, were counted against the recovery budget. Corrected in `recovery-and-checkpoints.md`; covered offline.

**F4 (minor, layout).** 43 sparse offline fixture pages remain open.

## Limitations

- The indexed appendix matrices were not executed row by row. Coverage is the named tests above.
- Section [10] diagnostics beyond an opaque reference and budget log lines were not built. No owner timeline view exists.
- The offline report verifier substitutes fixture review results and cannot certify academic quality or speed.
- Browser checks used mocked jobs and emulated viewports in Chromium only.
- Overlapped review may increase rate limiting on constrained keys.

## Rollback

Fallback: `b7f5892e1afc4c3e4e83b6e31fcb54da88a6c715`. Reconfirm before use. No rollback was executed.

Triggers: unauthorized access, unsupported published claims, corrupt downloads, duplicate jobs, significant latency regression. The diff has no database or template migration. `recovery.ledger` is a sidecar that older code ignores. Review cache keys changed, so saved verdicts are judged again in either direction. Render Free disk is ephemeral. After a separately approved rollback, check the served revision, `/api/health`, attendance, feature flags and one synthetic report.

## Next operations

1. After the free-tier quota resets, run one 9-page submission from a pinned checkout, capturing reviewer responses privately.
2. If it succeeds and capacity remains, run one 17-page check.
3. Complete the missing Pocket Universe accessibility and profiling checks.
