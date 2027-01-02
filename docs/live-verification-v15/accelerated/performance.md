# Review speed optimizations

Base revision `48776c2`. No live model calls were made. All before/after figures below are **synthetic**.

## Prior evidence

- `milestone39/usage-by-stage.md` records 853 requests in runs 133–144, of which 410 failed. Review, repair and the narrow checks account for most requests.
- Saved successful responses in runs 111–143 (33 runs, 1,201 calls) sum to about 5,810 s and occupy about 5,140 s of wall time, so little work overlapped. Timestamps have one-second resolution.
- Those traces keep only the first 500 characters of each instruction. Exact duplicate requests therefore cannot be counted. Of 977 section reviews, 551 revisited a section already reviewed in the same run, which includes legitimate rechecks after repair.
- The 17-page AI Agents smoke run took 328 s in one later submission, partly on lightweight models. One observation does not establish typical latency.

## Changes

- **Overlap.** In the current meaning-based review path, section-review batches, the technical, coherence, absolute-claim, statistic and whole-report checks now run together once citation verdicts exist. Repair chunks and leftover citation claims also overlap. One shared limit of 3 calls applies per review (`SRIT_REVIEW_CONCURRENCY`, 1–4). The two absolute-claim passes remain separate requests.
- **Failure handling.** After a failure no queued work starts. In-flight calls finish, because cancelling one marks its model unhealthy in the router.
- **Deduplication.** Identical statements in one check are judged once and each id gets the verdict. Concurrent callers judging the same citation share one request. The planner reuses the validity verdict it just obtained. Short-abstract lookups fetch each DOI once, three at a time.
- **Batch recovery.** A retry asks only for unresolved ids. Conflicting verdicts for one id count as unresolved. A partly answered batch gets at most two smaller follow-up requests, except during a provider outage. Resolved verdicts are saved even if the batch fails. Missing verdicts still block acceptance.
- **Reuse.** Repaired-paragraph checks are reused per item. Keys bind content, source, criterion and model policy. Technical verdicts now include the topic, section reviews include the remaining reviewer inputs, and citation verdicts include the passage and topic. Reuse stays inside one review run or that job's private checkpoint.
- **Overhead.** Verdicts from one batch share a single checkpoint write. Page balancing judges only requested additions and reuses its baseline findings.

Batch sizes, prompts, model routing and provider policy are unchanged.

## Synthetic measurements

`python scripts/bench_review_speed.py [repo_root]` runs identical inputs against either revision. Each call takes one virtual round, capped at 4 provider slots. Simulated time is rounds × 4.5 s. Deterministic checks are stubbed for the synthetic text. Coverage was identical in every cold run.

| Scenario | Calls before → after | Items before → after | Rounds before → after | Simulated s before → after |
| --- | --- | --- | --- | --- |
| Cold review, 9-page case study | 13 → 13 | 115 → 115 | 9 → 5 | 40.5 → 22.5 |
| Cold review, 17-page mini project | 14 → 14 | 129 → 129 | 9 → 5 | 40.5 → 22.5 |
| Cold review, 24-page mini project | 22 → 22 | 227 → 227 | 12 → 8 | 54.0 → 36.0 |
| Warm repeat, each size | 0 → 0 | 0 → 0 | 0 → 0 | 0 → 0 |
| 48 statements, 30 unique | 4 → 3 | 48 → 30 | 1 → 1 | 4.5 → 4.5 |
| Partial batch, 8 of 12 answered | 2 → 2 (failed → passed) | 24 → 16 | 2 → 2 | 9.0 → 9.0 |
| Resume after 8 of 12 answered | 1 → 1 | 12 → 4 | 1 → 1 | 4.5 → 4.5 |
| Same repaired paragraph, 3 checks | 3 → 1 | 3 → 1 | 3 → 1 | 13.5 → 4.5 |
| Same claim, 3 concurrent callers | 3 → 1 | 3 → 1 | 1 → 1 | 4.5 → 4.5 |
| Chunked repair, 16 blocks | 4 → 4 | n/a | 4 → 2 | 18.0 → 9.0 |
| 6 short abstracts, 4 unique | 6 → 4 | n/a | 6 → 2 | 27.0 → 9.0 |

With a limit of 2, the cold reviews took 7, 7 and 11 rounds.

## Limitations

- These figures cover the review stage only. They exclude research, writing, rendering, rate limits and retries, and do not predict end-to-end live latency. Overlap may increase rate limiting on constrained keys.
- Cold review makes the same number of calls. The duplicate-heavy scenarios are constructed to exercise deduplication, and real savings from it are likely smaller.
- If section review fails, checks that ran alongside it have already spent calls. Their verdicts are saved in the job.
- The new cache keys make checkpoints from earlier revisions re-judge their verdicts once.
- With `SRIT_MAX_PROVIDER_CALLS` or `SRIT_MAX_PROVIDER_TOKENS` set, new overlap is disabled because that budget does not reserve calls before dispatch. A budgeted live run will not show the overlap gain.
- Contracts without meaning-based review keep serial review scheduling.
- Section reviews remain keyed to the whole document, since each reviewer compares sections across it.

## Suggested follow-ups in files owned elsewhere

- `portal/pdf_engine/checkpoints.py`: add a public multi-entry write and avoid rewriting stored PDF bytes on every save.
- `portal/routes_assignments.py`: record per-stage wall time and cache hits, and report an exhausted provider budget distinctly from a generic outage.
