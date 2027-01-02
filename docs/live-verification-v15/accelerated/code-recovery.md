# Code recovery, technical checks and stage deadlines

Application revision `00f51429acde1e5ac390e9a0532b5f2a19115b66`, built on `ba07a7e`. Hosted CI [run 53294465813](https://github.com/The-NK/Srit-attendance-/actions/runs/53294465813) passed all three jobs on that exact commit. This record is in a later documentation-only commit.

## Cause of the `live9e` failure

- The generated circuit-breaker example and all eight repairs exceeded 18 lines or 75 columns. Each repair was told only the limit.
- The example kept its failure history after recovering, so one later failure reopened the breaker.
- The analysis labelled the share of time in the closed state (0.40%) "Effective system availability", although half of the requests in that state failed.
- One source-screening call took 75 s because a model that had answered once was exempt from the attempt cap.

## Code recovery (`code_layout.py`, `academic_plan.recover_code`)

- Planning and repair prompts ask for one mechanism, at most 14 lines of 70 characters, and three or four assertions. The enforced limits stay at 18 lines, under 76 characters and 1100 characters.
- Compaction tries layouts from least to most invasive: wrapped expressions, one-line guards, paired statements, then two-space indentation. The result must parse to the same syntax tree.
- If that is not enough, equivalent rewrites inline a single-use temporary, fold a two-way branch or import one member directly. Output, calls, final state and assertion results must match the original.
- Every transformed candidate runs again through all planning checks, including boundary tests.
- Assertions are kept unchanged. A combined analysis and code repair for a software topic cannot drop assertions or loosen comparisons. Mandatory code is still required.
- When recovery is impossible, the repair prompt states how many lines to save and any defect the length was hiding.

## Technical checks

- `code_recovery.py` executes stateful guards such as breakers, lockouts and health monitors. A guard that needs several events to trip must need as many after recovering. The deterministic repair clears the leftover count or history and is verified again.
- `metric_validity.py` rejects a ratio labelled availability, success rate or goodput when the stated failure share only sets the operating interval. The formula must discount failures, or the label must name the duty fraction.
- The model-based validity review names the same error. Saved plans are checked again.
- None of the 57 previously passing non-live examples in the calibration corpus was newly rejected.

## Deadlines and model health (`stage_budget.py`, `model_health.py`)

- Every report stage has an attempt limit and a call limit. The attempt limit applies to proven models too and reserves time for another model of the same class. The last candidate may use the remainder.
- Attempt/call seconds: source screening 20/70, planning 65/120, review 40/100, writing and entailment 30/75, light stages 10/28.
- All retries of one screening request share 100 s, and all screening in one expansion shares 120 s. Expiry is a provider outage.
- A timeout, two failures or latency 2.5 times that of peers demotes a model. Penalties decay and recovering models are retried. Health only reorders eligible models of the same class, so substantive stages never fall to light or paid models. No duplicate speculative calls are sent.

## Offline replay

`tests/test_v15_code_recovery.py` replays `tests/fixtures/live9e_code_recovery.json`.

- Six of the nine recorded examples recover without a model call, with every assertion intact and the history cleared.
- The original example needs one line more than fits readably, so it goes to one model repair with specific guidance. One repair trips the existing parameter check and one uses an unsupported variable name.
- Planning rejects the availability claim. With a stand-in correction `(1 - failRate) * tToOpen / totalCycle` and the first recorded repair, planning completes in two calls.
- `tests/test_v15_stage_deadlines.py` replays the stalled screening call with scaled time.

## Verification

pytest 2427 passed with 69 subtests. Node 35 passed. Offline reports 14/14. Student tools passed. No live generation ran in this change.

## Limits

- The guard check covers dictionary state driven by two-valued events. The ratio check covers failure shares that set an operating interval. Other forms rely on the model-based review.
- The 20 s screening limit would cut off two earlier 27-31 s successes from a model that later hung. Model health is held in memory per process.

## Scheduled check

`scheduled-live-pin.json` moves the single `live9f` run from `ef4d12b` to `00f51429acde1e5ac390e9a0532b5f2a19115b66`. The existing one-shot timer held by agent `bc-aada8aed-76ca-4523-93e2-8f1bf70798a1` fires at about 2027-01-03 08:10 UTC and reads this pin before running. No second timer was created.
