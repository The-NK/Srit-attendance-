# Zero-preventable-failure preflight

**Decision: HOLD.** The first unmet gate is G02. G04, G07, G08, G09, G10 and G13 are also unmet. `live9f` must not run.

The most consequential open issue is that the only strict full-path evidence is one reconstructed 9-page case study. No recorded run replays end to end, and semantic reversals still depend on the model judge. Next authorized action: the user decides whether to continue offline engineering on the open cases below or to accept specific risks explicitly.

## Offline result

| Gate | Status | Release-decision gates | Basis |
|---|---|---|---|
| G01 | VERIFIED_OFFLINE | 01 | Descends from 00f5142 and 3f0d5c1; no files deleted; all baseline tests kept; 0 unmapped codes. |
| G02 | INCONCLUSIVE | 02 | 30/30 reconstructed scenarios pass. No recorded full flow completes and 168 replayable failures lack an individual replay. |
| G03 | VERIFIED_OFFLINE | 02, 05 | Nine inputs covered by identity; three repair paths exercised within budget. |
| G04 | INCONCLUSIVE | 05 | Causality, population, comparator and most paraphrased reversals depend on the model judge. The claim map is not consumed by repair or carried into exports. |
| G05 | VERIFIED_OFFLINE | 03, 04 | Automatic repair, bounded failure and restart-safe Resume verified on persistent storage. Ephemeral Render Free disk is documented. |
| G06 | VERIFIED_OFFLINE | 10 | Adapter faults, deadlines, quota policy and the concurrent physical cap verified. |
| G07 | INCONCLUSIVE | 06, 08 | 27 sample and 3 strict 9-page AI cases verified. 15 AI cases have stand-in or re-export evidence only. |
| G08 | FAILED | 06, 07 | Bundled Trigonometry sample has body pages below 85% without an accepted exception. |
| G09 | INCONCLUSIVE | 04, 11 | Host profile unbounded and no memory-pressure test. |
| G10 | INCONCLUSIVE | 05, 12 | All listed mutation classes are detected; subtle semantic reversals survive the deterministic guards. |
| G11 | VERIFIED_OFFLINE | 09 | Sources separated. The only regression is the explained cost of building Word documents before publication. |
| G12 | VERIFIED_OFFLINE | 13, 14 | Full regression and hosted CI passed on the candidate tree. |
| G13 | BLOCKED_EXTERNAL | none (Gate 13 is hosted CI) | Owner acknowledged the hold but has not wired the dispatch guard or physical cap. |

G01-G13 belong only to this preflight. The original gates 01-14 in `release-decision.md` keep their IDs and statuses. Original Gate 13 is hosted CI and says nothing about G13. OFFLINE PREFLIGHT PASSED needs G01-G12 and LIVE9F ELIGIBLE needs G01-G13. Production readiness remains a separate decision.

Rows: `preflight-matrix.csv` (182 rows). Every original occurrence is in `preflight-corpus-index.json.gz`, with separate component, reconstructed, recorded and fresh-live columns. Raw suite results: `preflight-evidence.json`.

## Candidate

- C: `33496940908a222144961528f4dbd22381151f60`, descending from `00f5142` and `3f0d5c1`. No files deleted. `render.yaml`, `requirements.txt`, workflows and frontend files are unchanged.
- CI: https://github.com/The-NK/Srit-attendance-/actions/runs/53308280470 passed on Ubuntu, Windows and reports. Each job checked out merge commit `11b3e1650095e14a24a69e7798b4c55197c2651e` of C into `b7f5892`, with the same tree as C. This session could not start `workflow_dispatch`.
- The handoff commit that adds this file changes only `HANDOFF.md` and inert records here. Its SHA and CI are on PR #7.

## Fixes

| Symptom | Repair | Regression | Outcome |
|---|---|---|---|
| A three-iteration test loop was read as a sleep duration when a parameter was named `state` | `code_parameters` requires shared role, binding and unit | `test_v15_code_parameters.py` | Unrelated loops pass; `tSleep = 3` and `nFailMax = 3` still fail |
| 3-of-5 window code accepted beside a 10-failure model | `code_alignment` measures the program in the restricted interpreter | `test_v15_code_alignment.py` | All recorded variants rejected |
| Other forms of the undiscounted availability ratio passed | `duty_model` judges by value | `test_v15_duty_model.py` | 1/251 and 1/502 controls hold |
| Circular equality checks never fired | `circular_checks` reads the specification | `test_v15_circular_checks.py` | Refused in planning |
| Wrong unit, sign, direction, year or certainty passed a lenient judge | `claim_guards`, `polarity_guards` | `test_v15_preflight_mutations.py` | Refused; saved verdicts re-judged |
| Wrong totals, percent changes, captions, arrows, conclusions and order passed | `consistency_guards`, `guard_repair` | `test_v15_guard_repair.py` | 12/12 consistency cases recover without model help |
| New guards refused valid phrasing | Narrowed after independent review | `test_v15_independent_preflight.py` (412) | 0 false positives on 1653 accepted claims |
| Outages read as academic; cycles restarted after restart; budgets lost | Nested causes, persisted cycles, locked ledger | `test_v15_preflight_recovery.py` | 1 pass instead of 3; 50/50 records kept |
| Forged or stale approvals, stale writers, late cancels | Sealed approvals, fencing, guarded publication | `test_v15_preflight_lifecycle.py`, `test_v15_preflight_closure.py` | Refused or withdrawn |
| No hard physical call cap; tests reached the network | `attempt_ledger`, `attempt_need`, `tests/egress_guard.py` | `test_v15_attempt_cap.py`, `test_v15_early_stop.py` | Attempt 101 never starts |
| Shared quota, malformed envelopes, key fingerprints in logs | Policy, parsing and redaction fixes | `test_v15_provider_policy.py`, `test_v15_adapter_faults.py` | Fixed |
| PDF published before its Word document existed | `paired_export` validates and stores both for reviewed reports | `test_v15_paired_export.py` | Failure publishes nothing and keeps the old pair |
| Failed replacement lost the old render; damaged manifests and photos mishandled | Deferred replacement and input checks | `test_v15_export_publication.py` | Fixed |

Existing tests changed: two router tests now forbid raw key fingerprints in logs; three tests gained the offline research fixture; two code-recovery tests use the aligned reply because the recorded reply has the mechanism mismatch, and one compares assertions after the `_` rename; one ledger test also tears the new mirror.

Conflicts: sample and legacy reports keep on-demand Word export because earlier V15 tests require it. A successfully replaced or edited render is still revoked, as the existing invalidation tests require.

## Recovery

| Input | Component recovery | Full path (reconstructed) |
|---|---|---|
| CODE-00 `answer.code.source` | 23x57, needs model repair | 200, 20 calls |
| CODE-01 `repairs[0]` | 18x63 | 200, 20 calls |
| CODE-02 `repairs[1]` | 17x70 | 200, 20 calls |
| CODE-03 `repairs[2]` | 17x63 | 200, 20 calls |
| CODE-04 `repairs[3]` | 18x63 | 200, 20 calls |
| CODE-05 `repairs[4]` | 18x55 | 200, 20 calls |
| CODE-06 `repairs[5]` | 17x67 | 200, 20 calls |
| CODE-07 `repairs[6]` | 18x54 | 200, 20 calls |
| CODE-08 `repairs[7]` | 18x57 | 200, 20 calls |

CODE-00, CODE-02 and CODE-06 reject malformed, invalid and off-by-one replies, complete with a corrected reply and stop within the unchanged three-attempt budget. CODE-02 and CODE-06 need no repair when the analysis matches. `tests/fixtures/live9e_aligned.json` deliberately replaces the window with a counter that trips at 10 failures.

Reconstructed anchors (main / exhaustion calls): INC-00 19/15, live9b 19/34, live9c 26/27, live9d 32/37, live9e 21/9. INC-00 recovers automatically and through authorized Resume; persistent failure ends in `RECOVERY_EXHAUSTED`. The others end in `ACADEMIC_VERIFICATION_INCOMPLETE` with nothing published. Recorded strict replay diverges at 2/77 (live9c), 1/96 (live9d) and 0/12 (live9e).

Corpus: 8964 raw, 7062 deduplicated, 3184 replayable, 5780 missing context. Inventory: 43 codes, 0 unmapped.

## Academic quality

All 28 baseline mutation survivors are fixed. On mutated accepted claims the deterministic guards caught 21/21 percentage-point, 11/25 unit, 14/36 year, 22/61 direction, 16/250 negation and 3/44 certainty changes. The rest rely on the model judge. Six recorded live9d exports fail the independent audit.

## Verification

Clean detached worktree, Windows, Python 3.12.10, pytest 9.2.0, Node 22, no credentials.

- pytest 3903 passed, 0 failed, skipped or xfailed, 477 s. All 2427 earlier identities kept. unittest 179 passed, all inside pytest.
- Focused groups: 52, 49, 255, 164 passed. Node 40 passed. Reports 14/14. Student tools 4.
- Strict replay 30/30, 654 offline calls.
- Report matrix: 66 pairs, 801 pages, 0 inspector issues, 17/17 extras. 27 sample and 3 strict 9-page AI cases verified; 15 AI cases inconclusive.
- Sparse pages: 38 of the earlier 43 remain at unchanged fill and 5 are resolved.
- Security: pip-audit finds only pillow 13.0.0 CVE-2026-137940, which has no fix and concerns unused ImageMath. bandit: 0 high, 6 medium (false positives). No configured key in history.
- Measured before the last commits, with renderers and frontend unchanged: LibreOffice 26.2 rendered 40 Word files (9 one page longer); 62/62 Chromium checks on desktop and emulated mobile.

## Speed and quota

Live spend in this preflight: 0 calls.

Offline, baseline `3f0d5c1` against C, n=6, median:

| Offline case | Baseline median s (range) | Candidate median s (range) | Change | CPU s | Peak Python MiB |
|---|---|---|---|---|---|
| http-sample-9 | 1.69 (1.63-1.82) | 1.67 (1.64-1.72) | -1% | 1.62 / 1.59 | 4.6 / 4.6 |
| reexport-9 | 0.52 (0.51-0.58) | 0.51 (0.51-0.53) | -2% | 0.52 / 0.52 | 2.9 / 2.9 |
| http-sample-17 | 2.98 (2.90-3.31) | 2.95 (2.87-3.08) | -1% | 2.91 / 2.87 | 5.2 / 5.2 |
| reexport-17 | 0.86 (0.86-0.89) | 0.86 (0.86-0.97) | +0% | 0.87 / 0.86 | 3.3 / 3.3 |
| http-sample-24 | 3.77 (3.64-3.84) | 3.76 (3.67-3.93) | -0% | 3.70 / 3.66 | 5.7 / 5.7 |
| reexport-24 | 1.40 (1.37-1.50) | 1.38 (1.37-1.39) | -1% | 1.39 / 1.38 | 3.2 / 3.2 |
| synthetic-ai-6 | 2.96 (2.78-3.40) | 3.59 (3.55-3.88) | +21% | 2.74 / 3.41 | 8.1 / 13.2 |

Strict 9-page control with instant replies, n=3: submission 4.91 s to 6.02 s, publishing 0.25 s to 1.20 s, first download 0.37 s to 0.14 s, 19 calls on both. The added time builds three Word documents before publication.

| Pages | Recorded live run | Outcome | Seconds | Calls (successful) |
|---|---|---|---|---|
| 9 | `70c2d85` | failed | 272.86 | 86 (45) |
| 9 | live9b `233ec03` | failed | 615.84 | 134 (115) |
| 9 | live9c `4029cd0` | failed | 365.38 | 90 (77) |
| 9 | live9d `2644ddb` | exported, academic defects | 420.87 | 106 (96) |
| 9 | live9e `ef4d12b` | failed | 113.96 | 19 (12) |
| 17 | `70c2d85` | failed at cap | 1225.91 | 150 (81) |
| 24 | none | not run | - | - |

The 60-120 s target for 17 pages is unverified.

## Scheduled verification

Owner `bc-aada8aed-76ca-4523-93e2-8f1bf70798a1`, one timer `sub_dc49899d-142f-474b-98f7-44bdb70fb266` due about 2027-01-03 08:09:51 UTC. The pin names C and supersedes `00f5142`, with `dispatch.state` HOLD. The owner recorded the hold in its checkpoint at 13:17 UTC. One submission and 100 attempts remain unused.

Before any later release the owner must run `scripts/live_dispatch_guard.py claim` with `SRIT_MAX_PHYSICAL_ATTEMPTS=100` and apply the returned environment. The guard opens at 08:10:00 UTC, a few seconds after the timer is due.

## Limitations

- G02: no recorded full-flow pass; 168 replayable failures lack an individual replay.
- G04, G10: model-dependent semantics; the claim map is derived only; guards are lexical.
- G07: no strict replay content beyond the 9-page case study.
- G08: 57 of 258 body pages across all Trigonometry sample sizes are below 85% (lowest 77.5%). They need authored content or an accepted exception.
- G09: unbounded host profile, no memory-pressure test, ephemeral Render Free disk.
- Every live9e variant needs one successful model repair. The independent code export check is test-only.
- `scripts/preflight_report_matrix.py --bench` needs an alias for `run_default_pipeline` to finish on `3f0d5c1`.

## Rollback

Reference `b7f5892e1afc4c3e4e83b6e31fcb54da88a6c715` only. No database migration. Older code ignores stored Word files and seals. Approvals issued before sealing show as unreviewed after a rerender.

## Continuation checkpoint

- Last verified commit: `33496940908a222144961528f4dbd22381151f60`
- Open: REPLAY-RECORDED, REPLAY-OPEN, EVID, EVID-MODEL, EVID-POLARITY, DEPMAP, MUTATE, REVIEW-19, 15 AI DOC rows, PDF, EXPORTS-08, HOST, CRASH-STORAGE, PIN-OWNER
- Next safe command: `python scripts/replay_anchors.py --only control`
- Allowance consumed: 0 of 100
- Owner acknowledgement: hold acknowledged at `3065a9a`; this pin not yet acknowledged
