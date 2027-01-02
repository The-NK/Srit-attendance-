# Critical path of review and repair

This note explains how one live 17-page run spent its 150 provider calls, what changed in the review and repair path, and what a synthetic benchmark measures. No live model calls were made after the change.

## Where the 150 calls went (live-17)

The run was a 17-page mini report on forces in a planar steel roof truss, recorded at commit `70c2d85`. It stopped at the probe cap of 150 calls after 1226 s. 81 calls succeeded and 69 failed: 40 rate limits (10 of them daily quota), 16 timeouts, 11 unavailable responses and 2 not-found responses. Summed over overlapping calls, failures took about 927 s and successes about 982 s. All 31 grounded-search calls failed (30 rate limits, 1 not found).

| Phase | Calls | Succeeded | What happened |
| --- | ---: | ---: | --- |
| Research and planning | 39 | 6 | Failed search calls dominate. |
| First generation | 26 | 13 | Failed right after two figure repairs. The cause was not logged, and the assembled work was discarded. |
| Regeneration and layout | 19 | 15 | 5 successful layout repairs; pages 13 and 14 were each repaired twice. |
| First review | 23 | 16 | 18 blocking findings in 15 blocks, 14 of them unsupported claims. |
| Repair | 31 | 20 | 14 paragraphs rewritten in 3 chunks: 9 rewrite, 7 fidelity and 4 entailment successes, about 455 s. |
| Re-review | 7 | 7 | 13 of 20 sections reviewed again. |
| Third review | 5 | 4 | Cut off by the cap, which surfaced as an incomplete academic review. |

Phase boundaries are inferred from call timestamps.

- The coherence stage, which covers both coherence and fidelity checks, made 24 calls with 15 successes. Failures took 339.5 s of its 504 s. Repair lost 167.5 s of 289 s the same way.
- Saved verdicts: 0 of 58 coherence verdicts, 1 of 54 technical verdicts and 1 of 14 fidelity verdicts were negative. 15 of 47 entailment verdicts were unsupported, 7 of those by deterministic rules.
- A cold check of the saved draft needs 4 technical and 4 coherence batches at current batch sizes.
- One response was rejected as `AI_INVALID_SCHEMA`.

The 9-page run used 86 calls with 45 successes. It also made 31 search calls, and its 11 review calls include repeated retries for unknown statements. 3 of 29 coherence verdicts were negative, and some checks ended with tail batches of one or two items.

Most of the cost came from provider failures, a discarded generation and a wide repair. Repair chunks each ran their own follow-up rounds and judgments, which is the part this change reduces.

## Changes

**Fewer calls during repair.** Repair chunks now advance one round at a time. Leftover paragraphs from different chunks are regrouped evenly, and all candidates of a round share entailment and fidelity judgments. Fidelity batches keep their previous size limit.

**Reuse.** Identical whole-report substance reviews inside one run share a single call. A complete answer for the same report also serves a later review of a subset of its blocks. An answer that reached the eight-defect cap is not reused this way. A subset with no block that can carry a defect makes no call.

**Resume.** Before a re-review, the passing reviews that the run keeps are saved with the set of sections to recheck. The record is bound to the exact draft, request, sources, analysis and review criteria. A resumed run reviews only the recheck set. If anything does not match, a kept review is not a pass, or a summary section is missing from the recheck set, the whole report is reviewed.

**Repeated candidates.** An unchanged paragraph skips the fidelity check, and a candidate already rejected in that repair reuses its rejection. A repeated rejected page addition is not judged again. A repaired draft identical to one that already failed in the same run is rejected without another review.

**Provider outages.** An outage is an error with `provider_failure` set and a `provider_code` other than `AI_INVALID_SCHEMA`.

- Batched checks stop retrying and skip queued batches. The same `RecoverableAcademicError` is raised with `provider_failure` and `provider_code` set. Verdicts already received are kept.
- An incomplete section review caused by an outage carries the same attributes.
- Targeted repair, chunked repair and page balancing raise the outage. Previously a final attempt could treat it as an empty repair and withdraw text.
- A draft saved because of an outage is marked interrupted, so the next run does not count it as a failed run. A correction interrupted while fitting pages is kept.
- Outline validation, page repair, table regeneration and arithmetic repair in the planner raise the outage. Length repair raises it only when local trimming also fails. Optional density polish skips its corrective round and returns without failing.

All gates, the two independent passes for absolute claims and the existing batch sizes for technical and coherence checks are unchanged.

## Synthetic benchmark

**These numbers are synthetic.** `scripts/bench_critical_path.py` drives the real review loop with a deterministic fake model and a generated 18-section draft. Deterministic content checks are stubbed. Every call takes one virtual round, and concurrent calls share a round. Run `python scripts/bench_critical_path.py --compare <baseline checkout>`. The baseline is `f7f15d8`.

| Scenario | Calls | Rounds | Sections reviewed | Outcome |
| --- | --- | --- | --- | --- |
| Clean review | 11 → 11 | 4 → 4 | 18 → 18 | passed |
| Duplicate review of the same draft | 0 → 0 | 0 → 0 | 0 → 0 | passed |
| 14 flagged paragraphs, 2 repair rounds | 41 → 33 | 15 → 15 | 37 → 37 | passed |
| 3 flagged paragraphs, 2 repair rounds | 22 → 22 | 11 → 11 | 26 → 26 | passed |
| Outage during re-review | 19 → 19 | 9 → 9 | 28 → 28 | academic failure → provider outage |
| Resume after that outage | 2 → 1 | 1 → 1 | 18 → 5 | passed |
| Quota during targeted repair | 19 → 15 | 10 → 8 | 23 → 18 | passed after withdrawal → provider outage |
| Quota during the technical check | 14 → 11 | 5 → 4 | 18 → 18 | academic failure → provider outage |
| Repair returns the unchanged paragraph | 16 → 15 | 9 → 8 | 18 → 18 | academic failure |

In the 14-paragraph scenario, entailment calls fell from 8 to 4, fidelity from 6 to 4 and rewrites from 6 to 4.

## Limitations

- Clean reviews and repairs that fit in one chunk cost the same. The wide repair saves calls but no virtual rounds.
- Lockstep rounds make a fast chunk wait for the slowest one. The virtual clock hides that effect.
- Search failures, provider routing, the discarded first generation and retries inside the section review are outside this change. The section review still retries during an outage; only the resulting error is marked.
- Optional steps in the planner (density polish, expansion of short pages, summary reconciliation) still fall back during an outage.
- Tests are in `tests/test_v15_critical_path.py`.
