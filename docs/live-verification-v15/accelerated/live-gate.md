# Scheduled live gate

One fresh 9-page case study ("Caching strategies in web applications") ran from a pinned worktree at `233ec036922173172232e485d61a0c990667cbe9` (application `67c5c9f`) after the quota reset. Paid providers were off and capable models were required. Source was not edited during the run.

**Result: failed.** HTTP 503 `ACADEMIC_VERIFICATION_INCOMPLETE` after 615.84 s and 134 transport calls. The 17-page check was not run, as the gate requires. No speedup is claimed. Sanitized metrics: `live-9b-metrics.json`. Reviewer responses are kept privately.

## Calls

115 succeeded. Failures: 9 HTTP 429 (3 refused grounded searches, 6 daily free-tier quota), 5 timeouts, 4 HTTP 503, 1 HTTP 404. Successful calls by model: `gemini-3-flash-preview` 106, `gemini-helium` 4, `gemini-3.8-flash` 4, `gemini-3.5-flash-lite` 1 (research planning, a light-tier stage).

| Stage | Runs | Calls | Wall s |
| --- | --- | --- | --- |
| independent-review (encloses the checks below) | 3 | – | 338.2 |
| review | 18 | 21 | 174.5 |
| analysis-check | 4 | 7 | 124.1 |
| technical-check | 13 | 14 | 90.7 |
| coherence-check | 23 | 25 | 82.9 |
| planning | 1 | 2 | 82.1 |
| substance-review | 11 | 14 | 76.0 |
| repair | 20 | 23 | 40.9 |
| writing | 6 | 6 | 28.5 |
| research-expansion | 1 | 0 | 19.9 |
| entailment-check | 13 | 13 | 17.9 |
| source-screen | 2 | 2 | 16.0 |
| other (outline, discovery, research plan, figure and layout repair) | 5 | 4 | 13.8 |
| grounded search (attributed to pipeline-pass) | – | 3 | – |

Stages overlap, so wall times do not add up. About 160 s went to provider errors and timeouts in planning and analysis checks before writing began. The last pass spent about 160 s on fallback models after the daily quota ran out.

## What held

- Refused grounded search cost 3 calls. The earlier run of this case spent 30.
- All 18 review responses echoed the snapshot and all 292 claims used tagged statement IDs. There were no unknown-statement errors. One retry followed a finding that pointed at another section.
- The job stopped after three passes and recorded an incident classified as academic.

## Findings

**F5 (critical). Performance recovery rewrote the verified assumptions.** The performance gate accepted only the worked steps of the server-computed analysis. Its recovery then replaced the illustrative inputs in the assumptions paragraph with generic test proposals, before the plan was first saved. Independent review requires that paragraph verbatim, so no repair could succeed. Any chain analysis whose inputs mention latency, throughput or hit rate with a time or percentage was exposed. The finding was also attached to an unrelated section.

Correction in `e773b9c`: a complete paragraph that exactly matches one recomputed from the signed server contract is accepted. Altered, partial or extended paragraphs, client-supplied analyses and sentences claiming measurement are still checked. The finding now points at the surviving analysis, and generated figure references are no longer appended to protected paragraphs. Replaying the saved plan offline with the original paragraph restored keeps it intact.

**F6 (major). The reviewer reported existing figures as missing.** Six findings said Figure 2 or 3 did not exist, although the figure was in the same section. The reviewer saw unnumbered blocks. Correction in `e773b9c`: the review request lists every figure by printed number. Whether this stops the false findings needs a live run.

**F7 (addressed offline in `aa0f606`, see `reliability-closure.md`). Recovery continued on an unrecoverable defect.** The same missing-analysis finding survived all three passes. Each pass had a different failure signature, so the stop for repeated unchanged failures did not apply. Checkpoints saved before `e773b9c` with an altered paragraph cannot be repaired by resuming.

**F8 (open). Capacity.** One 9-page job exhausted the daily `gemini-3-flash` quota of all six keys. 31 sentences were removed during repair. Some of that cost came from F5 and F6, but the cost of a clean run is unknown.
