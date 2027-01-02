# Reliability and speed closure

Application revision `aa0f606c4d0c8e171025f820afdff2a9b9545502`. All evidence here is offline. No live speedup is claimed.

## Consistent verification rules

`portal/pdf_engine/verified_analysis.py` is now the one definition of server-verified analysis text. The performance gate, the review gate, protected blocks and every repair path use it.

| Interaction | Earlier conflict | Rule now |
| --- | --- | --- |
| Analysis and polishing | Gates compared different spellings of one paragraph. | All gates accept the same cleaned and polished spellings. |
| Analysis and repetition | Cleanup and layout repair removed the later copy even when it was verified analysis. Review blamed the fixed copy. | The copy outside the analysis is the one removed or repaired. |
| Analysis and display | Position fixes ("table above") rewrote fixed text. | Fixed text takes notation changes only. |
| Analysis and citations | Citation attachment could add a citation to fixed text or to a computed value. | Fixed text and computed quantities are left alone. |
| Analysis and claims | Claim recovery could alter fixed text. | Such a recovery is refused. |
| Analysis and code | Code-echo cleanup could drop fixed text. | Fixed text is exempt. |
| Analysis and later gates | A defect inside fixed assumptions surfaced only after writing. | `preflight` runs the later gates on the analysis during planning, so the plan is corrected there. |
| Figures | "Figures 2 and 3" was not recognised, and a gap could be anchored on a fixed block. | Grouped references count, and the gap is anchored on an editable block. A repair keeps a dropped reference. |
| Performance and coherence | Recovery put a test proposal under a Benefits heading. | The claim is dropped when the paragraph stands without it. |
| Repair and fidelity | The fidelity judge was told to accept verified results it could not see. | The judge receives the verified analysis. |
| Cleanup replacements | A replacement could be a statement the coherence checks reject. | Such statements are skipped. |

`preflight` accepts all 34 analyses in the archived accepted live reports, the captured analysis and 72 specifications collected from the test suite. It rejects the adversarial ones (measurement wording, citation markers, unsupported sensitivity claims, reversed relations). Fixtures: `tests/test_v15_reliability_closure.py`.

## Damaged checkpoints

On resume, missing or altered verified paragraphs and table rows are rebuilt from the analysis recomputed from the signed contract. `academicPlan.analysis` is never a source. Unsigned, forged or foreign contracts restore nothing. Failures recorded against the damaged draft are cleared.

If the analysis has no identifiable place, review stops before any model call. The job rebuilds the plan and content once from saved research. If that also fails, it stops with `RECOVERY_EXHAUSTED` and offers **Start fresh** once for those inputs. Ordinary exhausted budgets cannot be reset this way, and `force` still cannot bypass them.

## Recurring failures

`portal/pdf_engine/recurrence.py` identifies a defect by kind and section, ignoring wording, numbers and block IDs.

- A defect that returns after a correction is withdrawn when that is safe. Otherwise the paragraph is rebuilt from different evidence with at most two attempts.
- The recovery budget uses these identities, so reworded failures count as one.
- When a second pass leaves only defects the first pass already had, automatic passes stop.

## Offline replay of the failed report

`scripts/replay_failed_report.py` loads the captured checkpoint of the `233ec03` run into a throwaway database and runs the real pipeline. Captured review answers are reused for unchanged sections. A permissive stand-in answers the rest. This shows the engine can finish the draft. It is not an academic verdict.

| Check | Resume | Cold (saved verdicts ignored) |
| --- | --- | --- |
| Missing verified paragraphs | 1 before, 0 after | 1 before, 0 after |
| Figures kept and referenced | 3 of 3 | 3 of 3 |
| Protected blocks | 4 | 4 |
| Sections reviewed | 10 of 10 | 10 of 10 |
| Integrity issues | 0 | 0 |
| Modern, Classic, Original PDF and Word | passed, 9 pages | passed, 9 pages |
| Stand-in calls | 7 | 16 |

The dependent sections are Results, Benefits and Conclusion. In the cold replay the follow-up round covered 4 of 10 sections. Results: `replay-9b.json`.

## Where the 134 calls went

| Phase | Calls | Succeeded |
| --- | --- | --- |
| Research, planning, writing | 24 | 17 |
| First review round | 10 | 10 |
| Repair and re-review in pass 1 | 42 | 42 |
| Pass 2 | 33 | 32 |
| Pass 3 | 25 | 14 |

Passes 2 and 3 (58 calls) repeated the same unrepairable failure. Four re-reviews in passes 1 and 2 followed no repair call and each used two section-review calls, which matches whole-report review after cleanup.

## Calls removed

- No model calls on a draft whose verified analysis cannot be restored, and no third pass on unchanged defects.
- Final cleanup and late fitting re-review only changed, open and dependent summary sections, the rule ordinary repair rounds already used.
- The whole-report check after cleanup judges only changed text. An open defect follows its paragraph when that paragraph moves.
- A passing coherence verdict is reused after a neighbour changes only when the paragraph has no referring words.
- A short final batch of independent checks is spread over the other batches, at most 20% larger. Every item still needs its own verdict.
- Text added during late fitting now gets the whole-report check, which it skipped before.

Synthetic benchmark against `1fb8df4`: wide repair 33 to 30 calls and 15 to 14 rounds. All other scenarios are unchanged.

## Expected call budget, 9-page case study

Estimates from the captured run and the replay. Provider retries are excluded.

| Stage | Clean | One repair round | Heavy repair |
| --- | --- | --- | --- |
| Research plan and source screening | 3 | 3 | 3 |
| Planning | 1 | 1 | 2 |
| Analysis checks | 4 | 4 | 7 |
| Outline and writing | 6 | 7 | 8 |
| Figure and layout repair | 0 | 1 | 2 |
| Entailment | 1 | 2 | 5 |
| Section review | 2 | 3 | 5 |
| Technical check | 2 | 3 | 5 |
| Coherence and fidelity | 2 | 4 | 8 |
| Whole-report check | 1 | 2 | 4 |
| Repair | 0 | 2 | 7 |
| **Total** | **22** | **32** | **56** |

One model on six free keys allows about 120 calls a day. A 17-page report has roughly twice the sections, so it proceeds only if the 9-page run succeeds and at least twice its successful calls remain.

## Outages and quota

Outages during final cleanup and late fitting now mark the draft as interrupted. A failed review in which the provider refused a request is reported as an outage. An unavailable service at review time is reported as an outage. Tests cover rate limits, budget exhaustion, unavailability and timeouts: work is kept and no academic attempt is charged.

## Storage

`render.yaml` is unchanged. Checkpoints and the recovery ledger stay on ephemeral disk under Render Free, which the owner accepts.

## Verification

- pytest 1931 passed, 69 subtests. Node 35 passed.
- Security: the suite includes provider key isolation, incident privacy, checkpoint ownership and fencing, and the new forged-contract and fresh-start abuse tests. A scan of the diff found no credentials.
- The Start fresh and Resume flows passed in Edge at desktop and phone widths against the real server with a stubbed planner.
- Hosted CI for the final head is recorded on PR #7.
