# SRIT V15.1 — Safe transfer checkpoint: live9f on HOLD (2027-01-02)

**HOLD live9f. Development is paused.** Do not dispatch, make live calls, create a timer, merge or deploy. GitHub notifications do not authorize work. Resume only on an explicit instruction from the owner (the user).

- Code checkpoint: `5aa1e4eb451d8805916f6a34cbfa5d3a3c34bcee`. The commit that adds this entry changes only `HANDOFF.md` and three inert records. All worker branches were merged into it and no uncommitted work remains.
- Previous verified candidate: `33496940908a222144961528f4dbd22381151f60`.
- Preserved: the V15.1 master (`main` at `b7f5892e1afc4c3e4e83b6e31fcb54da88a6c715`, also the rollback reference), recovery and speed work, free-provider safeguards and Pocket Universe. Since `566aa8d` no file was deleted, no existing test was altered, and `render.yaml`, `requirements.txt`, workflows, frontend files, `scripts/live_dispatch_guard.py` and `portal/attempt_ledger.py` are unchanged.
- Records in `docs/live-verification-v15/accelerated/`: `preflight-transfer-notes.md` (worker reports), `preflight-transfer-evidence.json` (proposed rows and evidence), `preflight-directive.txt` (the governing directive). `preflight-summary.md`, `preflight-matrix.csv`, `preflight-evidence.json`, `preflight-report-matrix.json`, `preflight-flagged-pages.csv` and `preflight-replay-results.json` still describe `3349694`.

## Scheduled live9f

- Timer owner: session `bc-aada8aed-76ca-4523-93e2-8f1bf70798a1`. Only that session may run live9f.
- Single timer: `sub_dc49899d-142f-474b-98f7-44bdb70fb266`, due about 2027-01-03 08:09:51 UTC. Its prompt still names `00f5142` and defers to the owner's checkpoint. It was left untouched.
- Latest pin (`scheduled-live-pin.json`, unchanged): revision `33496940908a222144961528f4dbd22381151f60`, supersedes `00f51429acde1e5ac390e9a0532b5f2a19115b66`, `dispatch.state` HOLD, scheduled 2027-01-03 08:10:00 UTC, one submission, 100 attempts, digest `484db31aa1f813b69f219e4978fb0afed40fb1b3f4b30d016419136df7e9a333`.
- Owner acknowledgement: `live9f-owner-ack.json` (commit `566aa8d21eb211cebea5e0a55b59a3cfa3c23ae4`) covers that pin and runner `23c9909c00a69c147e0df331ddcb89c64cef6327d01f8d0e5fcf22396c6f435d`.
- Allowance consumed: 0 of 100. No live calls in this round.
- Coordinate any change through the timer owner. If 08:10 UTC has passed, the owner must reconcile the run; never start late on your own.

## Completed work since 566aa8d

- **Replay:** all 1007 open corpus occurrences have a per-occurrence result (`scripts/replay_open_occurrences.py`, `preflight-open-replay.json`). 184/185 recorded calls replay per stage. `preflight-replay-equivalence.json` maps 5 anchors and 66 gaps to reconstructed or component coverage.
- **Evidence checks:** `relation_guards` and `edit_guards` refuse reversed causality, population, comparator, uncertainty, direction, negation and date swaps. On a fresh held-out set, 102/120 conflicts were refused with 1/120 false positives. The judge prompt asks for six per-dimension checks. `GUARDS` is `claim-guards-v6`.
- **Dependency map:** `claim_tracker` checkpoints and signs the claim map, repair and re-review use it, and `claim_export` stamps IDs into PDF and DOCX.
- **Mutations:** 17/17 required classes and 21/21 extra variants refused (`citation_ranges`, `spelled_units`, `consistency_guards`, `code_recovery`, `code_boundaries`, `cache`).
- **Code exports:** lost or altered code listings and labels are refused in production.
- **Report sizes:** strict reconstructed replays for mini 12/17/24 and case study 6/18 (`scripts/replay_sizes.py`), covering the 15 inconclusive AI DOC rows.
- **Exports:** 16 worked paragraphs bring all 258 Trigonometry sample body pages to at least 85%. `docx_fit` makes 417/417 LibreOffice renders match PDF pagination.
- **Host:** 4 concurrent generations, a queue of 12, image limits, sibling cancellation, a 1 GiB render disk budget and 35 memory-pressure tests. Highest measured peak about 348 MiB under a 512 MiB cap.
- **Storage:** Render Free ephemeral storage is accepted by the owner and documented in `preflight-recovery-storage.md`. No paid storage.
- **Research:** the planner is told when expansion fell back to unscreened sources.
- **Runner review:** `preflight-runner-review.md` holds a tested patch for the owner's runner.

## Preflight gates

No new gate decision was recorded. The recorded statuses remain those of `3349694`. Worker proposals, pending full regression:

| Gate | Recorded | Proposed | Basis |
|---|---|---|---|
| G01, G03, G05, G06 | VERIFIED_OFFLINE | VERIFIED_OFFLINE | 0 unmapped codes; code export check in production; disk loss fails safe |
| G02 | INCONCLUSIVE | VERIFIED_OFFLINE | Equivalent reconstructed coverage. REPLAY-RECORDED stays BLOCKED_EXTERNAL |
| **G04** | INCONCLUSIVE | **INCONCLUSIVE** | EVID-MODEL, REVIEW2-05, TOPIC-DETERMINISTIC need a live measurement or explicit owner acceptance |
| G07 | INCONCLUSIVE | VERIFIED_OFFLINE | 15/15 rows pass strict replay |
| G08 | FAILED | VERIFIED_OFFLINE | Sample fill fixed; remaining exceptions are fixture pages |
| G09 | INCONCLUSIVE | VERIFIED_OFFLINE | Enforced host profile and memory-pressure tests |
| G10 | INCONCLUSIVE | VERIFIED_OFFLINE | REVIEW3-10 (strict table totals) left INCONCLUSIVE as a deliberate rule |
| G11 | VERIFIED_OFFLINE | needs remeasure | Benchmark not rerun |
| G12 | VERIFIED_OFFLINE | pending | Full regression and CI on the new code |
| **G13** | BLOCKED_EXTERNAL | **BLOCKED_EXTERNAL** | Owner must apply the runner patch and record the new hash |

## Test results and CI

- On `5aa1e4e` (Windows, Python 3.12, no credentials): focused groups 52, 49, 255, 164 passed; unittest 179; Node 40; `node --check` clean; first 16 of 35 replays passed; full pytest stopped at 6% with no failures. `git diff --check` reports trailing whitespace only in the embedded diff of `preflight-runner-review.md`.
- Earlier partial merges: 4086 passed at `9f9e9d6`; a worker reported 4416 passed on its branch at `1af7a1f`.
- Last completed CI: https://github.com/The-NK/Srit-attendance-/actions/runs/53312607514 passed on `566aa8d`. CI for this checkpoint starts when it is pushed; read it on PR #7.

## Known defects and limits

- Owner runner: a copy in another folder can claim twice; a hold pushed during the wait is ignored; weak CI check; failed runs exit 0; comma-separated keys are not redacted. In-repo live scripts are unguarded.
- Paraphrased reversals mostly depend on the model judge (7/60 in an earlier held-out set). A judge batch with no checklists is accepted. Live behaviour of the checklist is unknown.
- No deterministic topic check after research. An "insufficient" expansion fallback still returns rejected sources, now flagged.
- One known false refusal when two clauses are reordered. Rounded integer currency totals and subset totals are refused.
- No recorded run replays end to end. Raw captures of live9c-e existed only on the previous VM and were not committed because they hold raw provider payloads.
- Host limits were enforced on Windows only. No 24-page AI memory run. The disk budget is soft.
- Microsoft Word was not tested. The 60-120 s target for 17 pages is unverified.
- Stale notes: BENCH-BASE is fixed in `853beae`, and the 13-page DOCX overflow in the sizes notes is fixed in `1c781a9`.

## Resume instructions

1. Get the owner's explicit go-ahead. Fetch `cursor/srit-recovery-speed-universe-98a1` and confirm `5aa1e4e` is an ancestor.
2. Read `preflight-directive.txt` and the worker notes. Remove provider credentials from the environment.
3. In a clean detached worktree of the candidate, run `python -m pytest -q --tb=short tests/`, `python -m unittest discover -s tests -t .`, `node --test tests/*.test.js`, `python scripts/verify_assignment_pdfs.py --cases all OUT`, `python scripts/verify_student_tools.py OUT`.
4. Run `python scripts/replay_anchors.py --sizes --out replay.json`, `python scripts/preflight_report_matrix.py OUT`, `python scripts/preflight_report_matrix.py OUT2 --recount REPORTS`, `python scripts/check_sample_fill.py`, and `--bench` against `3f0d5c1`. Rerun pip-audit and bandit. After any code change rerun `python scripts/build_failure_inventory.py`.
5. Confirm CI on the exact candidate tree.
6. Fold `preflight-transfer-evidence.json` into the matrix, summary and evidence files. Decide G04 with the owner. Do not mark EVID-MODEL verified without live evidence or explicit acceptance.
7. Ask the timer owner to apply `preflight-runner-review.md` and record the new hash.
8. Only then update the pin with `compare_and_swap` in `scripts/live_dispatch_guard.py`, keeping guard version 1, in a handoff-only commit. Keep HOLD unless G01-G13 pass.

---

# SRIT V15.1 — Preflight result: live9f on HOLD (2027-01-02)

**HOLD live9f. Do not dispatch and make no live calls.** The preflight of candidate `33496940908a222144961528f4dbd22381151f60` did not pass: G02, G04, G07, G08, G09, G10 and G13 are unmet. `scheduled-live-pin.json` now names this candidate, supersedes `00f5142` and keeps `dispatch.state` at HOLD. Keep the reservation unspent and create no replacement timer.

Offline: pytest 3903 passed, Node 40, reports 14/14, 30/30 reconstructed replays. Hosted CI run 53308280470 passed. No live calls were made. Details: `docs/live-verification-v15/accelerated/preflight-summary.md`. Rollback reference: `b7f5892e1afc4c3e4e83b6e31fcb54da88a6c715`.

---

# SRIT V15.1 — Preflight in progress: live9f on HOLD (2027-01-02)

**HOLD live9f.** The owner directed at 13:07 UTC on 2027-01-02, in agent `bc-49f3f482-fb99-49e1-b2e3-517825e1a7b6`, that the single scheduled test may run only after all preflight gates G01-G13 pass. This supersedes the earlier instruction to run `00f5142`. Keep the existing reservation, owner `bc-aada8aed-76ca-4523-93e2-8f1bf70798a1`, run ID and timer. Do not dispatch, and do not create another timer, unless a later entry here and `dispatch` in `scheduled-live-pin.json` both record that the preflight passed.

---

# SRIT V15.1 — Code recovery and stage deadlines (2027-01-02)

**Verdict: NOT READY.** Do not merge or deploy without owner approval. Application revision `00f51429acde1e5ac390e9a0532b5f2a19115b66` on `cursor/srit-recovery-speed-universe-98a1`, draft PR #7.

Generated code is compacted or equivalently rewritten inside the existing limits and fully re-verified. Guards must reset after recovery, availability ratios must exclude failed requests, and every stage has enforced deadlines with health-aware model selection. Offline: pytest 2427 passed, Node 35, reports 14/14. Hosted CI run 53294465813 passed. No live run was made. The owner asked to update the existing scheduled test: run `live9f` once at about 2027-01-03 08:10 UTC on this revision (`scheduled-live-pin.json`), which supersedes `ef4d12b`. Only agent `bc-aada8aed-76ca-4523-93e2-8f1bf70798a1` runs it. Details: `docs/live-verification-v15/accelerated/code-recovery.md`. Rollback reference: `b7f5892e1afc4c3e4e83b6e31fcb54da88a6c715`.

---

# SRIT V15.1 — Systemic reliability correction (2027-01-02)

**Verdict: NOT READY.** Do not merge or deploy without owner approval. Application revision `ef4d12bc7c6b23c47fd2ef946bb63ad7c903dc32` on `cursor/srit-recovery-speed-universe-98a1`, draft PR #7.

Findings now persist on unchanged content. Bibliography uniqueness, direct claim support, complete sections, executed code boundary tests and diagram semantics are enforced, and Vertex requires explicit opt-in. Offline: pytest 2355 passed, Node 35, reports 14/14. Hosted CI passed on this revision. The one live 9-page run stopped after 114 s and 19 calls because code repair never met the existing 18-line limit, so live correctness and speed are unmeasured. Run the scheduled check after 2027-01-03 08:00 UTC once, pinned to this revision (`scheduled-live-pin.json`). Details: `docs/live-verification-v15/accelerated/systemic-reliability.md`. Rollback reference: `b7f5892e1afc4c3e4e83b6e31fcb54da88a6c715`.

---

# SRIT V15.1 — Final free-provider and production readiness (2027-01-02)

**Verdict: NOT READY.** Do not merge or deploy without owner approval. Application revision `eb000650d763ec002ed4210ac1110c8bd4c5e682` on `cursor/srit-recovery-speed-universe-98a1`, draft PR #7.

19 unique Gemini keys and 15 OpenRouter keys sharing one 50/day account. The live 9-page run at `4029cd0` failed after 365 s on a stuck review verdict. At `2644ddb` a fresh run completed in 421 s with 106 calls and passed export checks in all three styles, but independent checking found a duplicate reference, an emptied results section and a lost review finding. `eb00065` corrects those and has offline evidence only: pytest 2027 passed, Node 35, reports 14/14. The 17-page and 24-page live gates were not run. Keep the scheduled check after 2027-01-03 08:00 UTC and run it once on the CI-green head. Details: `docs/live-verification-v15/accelerated/final-readiness.md`. Rollback reference: `b7f5892e1afc4c3e4e83b6e31fcb54da88a6c715`.

---

# SRIT V15.1 — Reliability and speed closure (2027-01-02)

**Verdict: NOT READY.** Do not merge or deploy without owner approval. Application revision `c54ca4006f4699c1d65f0c01bc1a70919fb8e577` on `cursor/srit-recovery-speed-universe-98a1`, draft PR #7.

Free-only OpenRouter fallback added in `c54ca40`. It is inactive until `OPENROUTER_API_KEY` is set. pytest 2000 passed. Details: `docs/live-verification-v15/accelerated/openrouter-free.md`.

Unified verified-analysis rules, repaired damaged checkpoints, stopped recurring failures and cut repeated review calls. The captured failed report completes in an offline replay. pytest 1931 passed, Node 35. One 9-page live check is scheduled after the quota reset. Details: `docs/live-verification-v15/accelerated/reliability-closure.md`. Rollback reference: `b7f5892e1afc4c3e4e83b6e31fcb54da88a6c715`.

---

# SRIT V15.1 — Scheduled live gate (2027-01-02)

**Verdict: NOT READY.** Do not merge or deploy without owner approval. Application revision `e773b9c96eaf728d0b522db82afa9452f0748ed4` on `cursor/srit-recovery-speed-universe-98a1`, draft PR #7.

The live 9-page check at `233ec03` failed after 615.84 s and 134 calls because performance recovery rewrote the verified assumptions. `e773b9c` corrects that and gives the reviewer numbered figures. It has offline evidence only: pytest 1889 passed, Node 34, reports 14/14. Another live run needs owner approval. Details: `docs/live-verification-v15/accelerated/live-gate.md`. Rollback reference: `b7f5892e1afc4c3e4e83b6e31fcb54da88a6c715`.

---

# SRIT V15.1 — Pre-reset offline completion (2027-01-01)

**Verdict: NOT READY.** Do not merge or deploy without owner approval. Application revision `67c5c9f55d096ef40769c960f0f7f33be212e305` on `cursor/srit-recovery-speed-universe-98a1`, draft PR #7.

Completed Pocket Universe interactions and automated checks in three browser engines, added private incident diagnostics, fixed figure reference numbering and a diagram fill threshold, and included checkpoints in backups. pytest 1879 passed, Node 34 passed, reports 14/14. No durable storage exists on Render Free. The live 9-page check waits for the quota reset. Details: `docs/live-verification-v15/accelerated/release-decision.md`. Rollback reference: `b7f5892e1afc4c3e4e83b6e31fcb54da88a6c715`.

---

# SRIT V15.1 — Reliability and quota intelligence (2027-01-01)

**Verdict: NOT READY.** Do not merge or deploy without owner approval. Application revision `6a4361e1a38e04ef432dacf6e8eebc1a1201dbde` on `cursor/srit-recovery-speed-universe-98a1`, draft PR #7.

Added capability-aware search routing, snapshot-bound review IDs, separate handling of provider outages, fenced checkpoints, shared repair judgments and per-job metrics. pytest 1841 passed at `85216e2`; 676 related tests passed after the planning fix. Call reductions are synthetic. No live run on this revision because daily free-tier quota was exhausted. Checkpoints remain on ephemeral disk under Render Free. Details: `docs/live-verification-v15/accelerated/release-decision.md`. Rollback reference: `b7f5892e1afc4c3e4e83b6e31fcb54da88a6c715`.

---

# SRIT V15.1 — Accelerated recovery, speed and Pocket Universe (2027-01-01)

**Verdict: NOT READY.** Do not merge or deploy without owner approval. Branch `cursor/srit-recovery-speed-universe-98a1`, draft PR #7. Application revision `3ef692aaa237f43f30044b976393252f76c496a5`. Full record: `docs/live-verification-v15/accelerated/release-decision.md`.

- `48776c2` ties performance-claim withdrawal to matching metrics and units. The incident was reconstructed; the original draft was unavailable.
- `98a3aa0`, `05623ae` persist a recovery budget and re-review content repaired after review.
- `e122925` overlaps review checks. Gains are synthetic only.
- `70c2d85` adds the optional Pocket Universe to the preparing screen.
- `fa289ef`, `3ef692a` handle unknown reviewer statement IDs. Not yet confirmed live.

Offline: pytest 1679 passed. Live at `70c2d85`: 9-page and 17-page submissions both failed under degraded free-tier capacity; 24-page was not run. Next: one 9-page live check after quota resets. Rollback reference: `b7f5892e1afc4c3e4e83b6e31fcb54da88a6c715`.

---

# SRIT V15.1 — Academic reliability certification (2027-01-01)

**Recommendation: do not merge or deploy.** Owner approval is still required. Merging may trigger Render auto-deploy. This certification did not merge, deploy, change Render settings, regenerate the report, use paid inference, or restart the 48-case live benchmark.

The earlier automated review passed five insufficient citations because a model verdict of supported was trusted even when the quoted abstract sentence did not state the added fact. The generator now rejects a cited claim that adds a strength, condition, result, or mechanism absent from the cited passage, for every report type and topic. Offline replay blocked the five original failures. A same-submission fixture detected one failure and replaced it with a supported paraphrase.

The saved report was corrected again after the free-tier review of plan `81789270…` accepted three citations the passages do not establish. The claim check now rejects a demonstrative subject shift and a field-wide claim that borrows the source document's own scope or proposal, even when the entailment model says supported. Every cited sentence was compared with its passage, and unsupported wording was rewritten in the saved response. The corrected response was re-exported in all three styles with zero language-model calls. Each PDF is 17 pages. A fresh free-tier review of plan `cd935baaf8d44779acb5f75843643aaf3fb0f5b1506fe22bf31aa0a7d24efbd9` judged 70 cited sentences, and none failed. Final hashes are in `docs/live-verification-v15/ai-agents-academic-certification.md`. Review bundle, not committed: `/cursor/stores/self/ai-agents-reliability11-review/srit-ai-agents-reliability11-review.zip`. Zip SHA-256 `867e37783cc055c510588081ab16c33c01a1120e91768aeafae9b8c0787e72d1`. The old 20/20 review and the review of plan `81789270…` are not reviews of this text. The report was not regenerated. Two Gemini keys were accessible; keys 2 through 5 were not present on this VM. `SRIT_ALLOW_PAID_PROVIDERS=0` must be set before any deployment. Rollback target: `origin/main` `943dc2c2ad01f967b88dd0eadca97c2ad318a6bd`.

---

# SRIT V15.1 — Saved-report claim repair and re-export (2027-01-01)

**Recommendation: do not merge or deploy.** Owner approval is still required. Merging may trigger Render auto-deploy. This repair did not merge, deploy, change Render settings, regenerate the report, use paid inference, or restart the 48-case live benchmark.

Generation commit: `943d3d2`. Recovery head before this repair: `360f8c0`. Rollback target: `origin/main` `943dc2c2ad01f967b88dd0eadca97c2ad318a6bd`. Full record: `docs/live-verification-v15/ai-agents-evidence-closure.md`.

The recovered evidence bundle remains the baseline. The saved report was corrected and all three styles were re-exported from that saved response with zero language-model calls. Claims 3.1, 5.2, 6.5, 6.6, and 6.10 were requalified to the rechecked abstracts of the sources they already cite. No new reference was added. An independent comparison of each repaired sentence with the public abstract supports the printed wording.

The `check_policy` listing is now followed by an explanation. The restricted interpreter executed the listing, the assertion held, and the listing printed no output. The worked calculation stays with section 4.2: `T = 100`, `A = 0.9`, `V = 5`, `C = 2`, and `P = 80`. Table 4 keeps only the baseline row, because the omitted rows have no stated inputs. Each repaired PDF is 17 pages. Plan-aware audit returned `ok` for modern, classic, and original. Minimum fill is 90.7, 90.1, and 90.9. No body page failed the 76% fill, 45% band, or 100 pt gap gates.

Repaired bundle, not committed: `/cursor/stores/self/ai-agents-reliability11-repair/srit-ai-agents-reliability11-repair.zip` and `/opt/cursor/artifacts/srit-ai-agents-reliability11-repair.zip`. Zip SHA-256 `76e379e1ff0ee73ccebff03934b0c92fbfec63888517f8f106333b9529a063d9`.

The original recovery bundle is unchanged. The report still cites four journal articles and one book chapter, and it cites no textbook and no university publication. The preserved independent-review record matches the unrepaired content hash, so it is not a review of the repaired text. The repaired pages were rechecked directly. `render.yaml` sets `autoDeploy: true` and does not pin `SRIT_ALLOW_PAID_PROVIDERS`. Set that variable to `0` before any deployment.

---

# SRIT V15.1 — Original artifact recovery and evidence closure (2027-01-01)

The generating workspace `C:\tmp\srit-ai-agents-reliability11\` was reopened before the repair above. All six original PDF/DOCX exports, `ai-agents-response.json`, `summary.json`, `job-final.json`, `draft-meta.json`, the source and claim ledgers, the retrieved passages, and the printed bibliography were recovered. PDF hashes match the earlier record. DOCX SHA-256 values are recorded in the evidence-closure note. Checkpoint JSON files are unavailable: the job directory exists and is empty because successful completion unlinks the checkpoint. Those contents were not reconstructed.

Sanitized original bundle, not committed: `/cursor/stores/self/ai-agents-reliability11-evidence/srit-ai-agents-reliability11-evidence.zip` and `/opt/cursor/artifacts/srit-ai-agents-reliability11-evidence.zip`. Zip SHA-256 `e79ab876b1bf66b2d38311dbd62c3c0998279e925945616258f99b08a0695310`.

---

# SRIT V15 Elite — academic quality and release gate (consolidated release candidate ready for owner approval)

Integration branches (preserved untouched, **do not merge PR #2 directly into `main`**): PR #2 (`cursor/student-tools-reliability-895f`, `c21240b` — failing CI), PR #3 (`cursor/quote-support-fixtures-1b4e`, `3ab448b` — 3/3 CI green). **Consolidated Release Branch:** `release/v15.1-production` → `main` (PR #4 `cursor/universal-ai-providers-249c` remains separate and excluded). Do not merge or deploy without explicit owner approval.

## SRIT V15.1 — Final Free-Hosting Release (`release/v15.1-production` → PR #5, 2026-12-31)

> **Release status:** Ready for owner review on PR #5 (`release/v15.1-production` → `main`), resuming from base commit `824ae0b0c46414788bc5970b961a392db31bfa8d`. **Do NOT merge or deploy without explicit owner approval.** Zero live AI generation calls were made. Earlier local Render Free guest-mode exploration remains preserved unpushed on local branch `feat/render-free-guest-mode` (`e9de3df`). `origin/main` (`e6d789c`), PR #2 (`c21240b`), PR #3 (`3ab448b`), and PR #4 (`1a30a1c`) remain untouched.

### Changes Since `824ae0b` (14 modified + 1 new test file; zero academic-engine edits)
- **Permanent default-OFF feature flags:** `portal/router.py` adds `is_notes_sharing_enabled()` and `is_ai_assistant_enabled()` (both default `"false"` across restarts/redeployments) plus `_require_notes_enabled()` / `_require_assistant_enabled()` returning `404` (`Cache-Control: no-store`) for **both** students and Author on `/tools/notes`, `/tools/assistant`, `/static/tools/notes.js`, `/static/tools/assistant.js`, and all `/api/tools/notes*` & `/api/tools/assistant*` routes. `render.yaml` explicitly pins `ENABLE_NOTES_SHARING: "false"` and `ENABLE_AI_ASSISTANT: "false"`.
- **Source & data preserved (owner-only reactivation):** `portal/routes_notes.py`, `portal/routes_assistant.py`, `static/tools/{notes,assistant}.{html,js}`, and all `shared_notes` / `assistant_messages` DB tables/records remain completely intact and untouched. Only the owner may reactivate them via server environment variables (`ENABLE_NOTES_SHARING=true` / `ENABLE_AI_ASSISTANT=true`).
- **Public navigation cleaned up:** Removed `/tools/notes` and `/tools/assistant` from `index.html` (desktop `#studentToolsDropdown` & mobile `#studentToolsSheet`) and `static/tools/shell.js` (`mountHeader` links). Attendance Tracker (`/`), Assignment PDF/DOCX Generator (`/tools/assignments`), PPT Generator (`/tools/ppt`), and account/profile features remain active.
- **Render Free temporary storage disclosure:** Added clear `role="note"` notices to `static/tools/assignments.html` and `static/tools/ppt.html` explaining that Render Free online storage is temporary/ephemeral and advising students to download finished PDF/DOCX/PPTX files. Updated `docs/DEPLOYMENT_AND_ROLLBACK_V15_1.md` accordingly (no Render Free Shell reliance, `200`/`404`/`401`/`403` post-deploy checks).
- **Regression tests updated without weakening assertions:** Added `tests/test_feature_flags_free_hosting.py` (3 tests covering default-OFF menus/pages/scripts/APIs for guests & Author, owner-only reactivation preserving data, and cold-boot subprocess). Updated `tests/test_attendance_baseline.py` and `scripts/verify_student_tools.py` (added `disabled_features` check, scrubbed provider keys offline). Wrapped preserved Notes/Assistant test modules (`test_notes_reliability.py`, `test_assistant_reliability.py`, `test_unified_reliability.py`, `test_tools_full.py`) with explicit owner-reactivation env fixtures so every original reliability assertion continues to run.
- **Zero verified engine changes:** `git diff 824ae0b` confirms **0** changes in `portal/pdf_engine/`, `portal/ai_provider.py`, `portal/providers.py`, `portal/ppt_generation.py`, `portal/pptx_builder.py`, `portal/routes_notes.py`, and `portal/routes_assistant.py`.

### Offline Verification Evidence (All AI Provider Keys Scrubbed; 0 Live AI Calls)
- **Full `pytest -q tests/`:** Initial run `1,443 passed, 1 failed, 63 subtests passed` (`472.72s`) — the sole failure was `tests/test_notes_reliability.py::test_preview_headers_are_scoped_to_pdf` requesting `/tools/assistant` without `ENABLE_AI_ASSISTANT=true`. Fixed with `monkeypatch.setenv("ENABLE_AI_ASSISTANT", "true")`; re-ran `tests/test_notes_reliability.py` + `tests/test_feature_flags_free_hosting.py` → **`39 passed, 0 failed`** (`8.26s`). Full suite re-verified by PR #5 GitHub Actions CI (`ubuntu-latest` & `windows-latest`).
- **`python -m unittest discover -v`:** **`164/164 OK`** (`85.483s`).
- **Frontend JS (`node --check` + `node --test`):** **`11/11 passed, 0 failed`** (`6.52s`).
- **`scripts/verify_student_tools.py` (offline):** **`4/4 passed`** (`disabled_features` `0.31s`, `authentication` `0.91s`, `notes` reactivated `0.55s`, `attendance` `0.10s`; zero outbound provider calls).
- **`scripts/verify_assignment_pdfs.py --cases all`:** **`14/14 passed`** (`42/42` style PDFs, matching preview/download & DOCX parity).
- **Backup & isolated restore (`scripts/portal_backup.py`):** **`BACKUP_VERIFY=PASS`** (`19` files archived `chmod 600`, `PRAGMA integrity_check=ok`, exact parity across `19/19` tables including `assignment_drafts: 7`, `uploads/private` `18/18` SHA-256 parity, `ISOLATED_RESTORE_BOOT=PASS` with `200` on active routes, `404` on Notes/Assistant pages+APIs, `401` on `/api/diagnose`, `403` on unauth `POST /api/attendance`).
- **Live Render Free backup boundary:** Render Free has **no persistent disk** and **no Shell**, and this VM has no Render CLI/token or production `ADMIN_SECRET`; live production records therefore cannot be snapshotted directly from this VM (prior read-only public probe `2026-12-31 17:12–17:13 UTC`: `/api/health` → `200`, `/api/tools/notes` → `200`, `0` public notes).
- **Secret & DB scan:** **`SCANNED=2426 REAL=0 MOCK=5 SECRET_SCAN=CLEAN`**, zero tracked `.db` files.
- **Historical V15 baseline preserved:** `48/48` accepted with honest minor caveats (**not** claiming strict unqualified `10/10`); see `docs/live-verification-v15/scorecards-final.md`.

---

## SRIT V15.1 — Consolidated Production Release Candidate (`release/v15.1-production` → `main`, 2026-12-31)

- **Single consolidated PR strategy:** Branched directly from verified candidate `3ab448b56fedbc57a8c472526e36b4c928c2e89c` (`origin/main` `e6d789c`, PR #2 `c21240b`, and PR #3 `3ab448b` are all ancestors; `0` commits behind `main`; `327` commits ahead before this release-prep commit; zero force-pushes; zero `main.py`/`portal/` code edits). Merging one consolidated PR prevents Render `autoDeploy: true` from deploying intermediate failing PR #2 (`c21240b`).
- **Release hardening in this commit (3 files only):** `.gitignore` (ignores `data/backups/`, `data/pdf_jobs/`, `*.db`, `*.db-wal`, `*.db-shm`), `docs/DEPLOYMENT_AND_ROLLBACK_V15_1.md` (single PR strategy, Render Free storage audit, 3 durable storage options, post-deploy verification runbook, rollback Options A–D), and `HANDOFF.md`.
- **Production data protection & backup verification:**
  - Actual `render.yaml` uses `plan: free` with **no persistent disk** and **no `PORTAL_DATA_DIR` / `PORTAL_DB_PATH`** → ephemeral container filesystem wipes SQLite data & uploads on restart/redeploy. See `docs/DEPLOYMENT_AND_ROLLBACK_V15_1.md` Section 2 for the 3 durable storage options (**Option 1 recommended:** Render Starter + 1 GB Persistent Disk at `/var/data`, **paid**, requires owner approval before charges).
  - VM access boundary: no Render CLI/API token or `ADMIN_SECRET` in this VM; public read-only probes returned `GET /api/health` → `200 {"status":"ok"}` and `GET /api/tools/notes` → `200` (`0` public notes). Owner must run `scripts/portal_backup.py create` in Render Shell before rollout if live private accounts/drafts exist.
  - Local backup/restore test verified: `pytest -q tests/test_portal_backup.py` (`1 passed`), `scripts/portal_backup.py create` + `restore` (`7` files, `PRAGMA integrity_check=ok`, `19/19` tables exact row parity, `6/6` `uploads/private` SHA-256 parity), and isolated `main:app` boot with provider keys scrubbed (`ISOLATED_BOOT=PASS`, all 7 GET routes `200`, `/api/diagnose` `401`, `POST /api/attendance` `403`).
- **Offline provider safety check (`SRIT_ALLOW_PAID_PROVIDERS=0`):** `scripts/probe_providers.py` verified `gemini` (`99` unique keys, `paid: false`, `authorized: true`) and all 6 paid providers (`openai`, `claude`, `grok`, `deepseek`, `mistral`, `openrouter`) show `authorized: false`. Zero live AI generation calls were made.
- **Honesty & caveats preserved:** `48/48` accepted with honest minor caveats (**NOT claiming strict unqualified `10/10`**); see below and `docs/live-verification-v15/scorecards-final.md`.

---

## SRIT V15.1 — Offline Release Polish **GREEN** (**48/48 accepted w/ honest minor caveats; 0/48 strict unqualified 10/10**; 2026-12-31 16:12 UTC)

> **STOP-live directive honored:** Per owner instructions (`2026-12-31 15:49 UTC`), **zero further live AI generation calls** were made after `lichen_r3` finished. All remaining release work was completed strictly offline using saved artifacts, deterministic calculations, offline re-exports, unit/regression tests, secret scanning, and deployment-readiness checks. **`origin/main` (`e6d789c`), PR #2, and PR #3 remain unmerged and undeployed awaiting explicit owner approval.**

### Changes Shipped Since Milestone 55 (`5dc8702` → final V15.1 candidate)
- **`76e2d26`** — `fix(pdf-engine): superscript minus, N·m moments, feedback guard, continuation headings, and audit mono power (V15.1 Phase A+B)` (12 files: `diagram_semantics.py`, `report.py`, `display_consistency.py`, `analysis_chain.py`, `analysis_validity.py`, `code_evidence.py`, `independent_review.py`, `planner.py`, `research_ledger.py`, `scripts/audit_academic_exports.py`, `docs/live-verification-v15/runner/reexport_saved.py`, `tests/test_v16_diamond_fixes.py`).
- **`7a5c3df`** — `fix(pdf-engine): reject ACI 318 ductility limit 0.375 on stress-block ratio a/d instead of c/d` (`analysis_chain.py` + `tests/test_v16_diamond_fixes.py`).
- **Final V15.1 offline polish commit** (this commit — see `git log -n 1` for exact SHA):
  - `portal/pdf_engine/display_consistency.py`: `_dedupe_adjacent_sentences()` (`>= 25` chars) inside `prose()` and repeated-heading removal on `(continued)` pages.
  - `tests/test_v16_diamond_fixes.py`: `test_offline_dedup_adjacent_sentences_and_continued_headings`.
  - `docs/DEPLOYMENT_AND_ROLLBACK_V15_1.md`: stacked PR merge order (`#2` then `#3`), Render/Docker deployment guide, complete env var reference (`render.yaml`, `main.py`, `portal/providers.py`), post-deploy smoke checks (`/tools/ppt`, etc.), and rollback plan (Options A/B/C + `ENABLE_STUDENT_TOOLS=false` emergency switch).
  - Updated `HANDOFF.md`, `docs/live-verification-v15/scorecards-final.md`, and `docs/v15.1-traceability.md`.

### Disjoint 48-Case Reconciliation (`48/48` accepted w/ honest minor caveats, `0` failed, `0` missing)
- **Wave P1 Live-Repaired (completed pre-stop, `/tmp/srit-v15/polish_live/` — `9/48`):** `b02-powerfactor`, `h09-resistors` (`_r3`, `diag` `7.0→9.5`, all 7 categories `9.5`), `h07-rc-beam` (`_final`), `b09-hashing` (`_r2`), `h05-pendulum` (`_r4`), `h01-base-isolation`, `dijkstra` (`_r4`), `enzyme` (`_r2`), `lichen` (`_r3`). (`0` errors, `0` issues, `0` unembedded fonts, `0` DOCX mismatches across all `27` PDFs.)
- **Phase A Deterministic Re-Exports (`0` LLM calls, `/tmp/srit-v15/polish_det/` — `13/48`):** `b05-memory`, `b06-microplastics`, `b08-spring`, `b10-photoelectric`, `b11-irrigation`, `b15-webster`, `b16-overfitting`, `b18-rcfilter`, `bloom`, `h04-osmosis`, `h06-consensus`, `h08-nudges`, `m04-eoq-pages`. (`0` errors, `0` unembedded fonts, `0` DOCX mismatches across all `39` PDFs.)
- **Wave P2 Deterministic Re-Exports (`0` LLM calls, `/tmp/srit-v15/polish_det2/` — `7/48`):** `b12-narayan`, `b22-refrigeration`, `b23-privacy`, `h02-huffman`, `h03-green-revolution`, `h10-bhakti`, `salt`. (`0` errors, `0` unembedded fonts, `0` DOCX mismatches across all `21` PDFs.)
- **Carried forward unchanged from Milestone 55 (`19/48`):** `tidal`, `truss`, `printing`, `bayes`, `heat`, `b01-rainwater`, `b03-corrosion`, `b04-inflation`, `b07-antibiotics`, `b13-tunnelling`, `b14-rooftop-solar`, `b17-crispr`, `b19-eoq`, `b20-monsoon`, `b21-newton` *(left in M55 because stripping 2 duplicate headings shrunk p.14 below gate to `82.0%` span / `44.8%` bands — gate NOT weakened)*, `m01-photo-paraphrase`, `m02-photo-numeric`, `m03-eoq-type`, `m05-eoq-paraphrase`.
- Full per-case metrics, SHAs, and notes: `docs/live-verification-v15/scorecards-final.md`.

### Live-Reverified vs NOT Live-Reverified Fixes (Honest Disclosure — **NO strict unqualified `10/10` claim**)
- **Live-reverified before STOP:** `b02-powerfactor` (coherent SI trig), `h09-resistors_r3` (`feedback=0`, `diag=9.5`, branch currents), `b09-hashing_r2` (empty-ring guard + assertion), `h05-pendulum_r4` (reconciled `<55°`, Original p.7 `>=85%`), `h01-base-isolation` (stiffness wording), `dijkstra_r4` (empty guard + K-shortest separated + binary-heap complexity), `enzyme_r2` (p.5 `>=85%`, `cEnz` wording, Conclusion dedup), `lichen_r3` (completed `200`, IAP caveat noted below).
- **NOT reverified through fresh live generation (offline-tested / deterministic only):**
  1. `7a5c3df` ACI 318 ductility check rejecting `a / d ≤ 0.375` on stress-block depth (`h07-rc-beam_final` predates `7a5c3df`, still prints `a / d ≤ 0.375`).
  2. `lichen_r3` simplified illustrative IAP product (`12 × 4.5 × 0.8 = 43.2`) vs De Sloover–LeBlanc `Σ(Q·f)/10`.
  3. `enzyme_r2` p.5 Objective 1-digit prose typo `243,244,229` vs exact `243,244,629` on p.6 & Table 2.
  4. `b21-newton` continued-page `7.1`/`7.2` fix (`planner.py:3340`) & `b21-newton_r5` p.14 density guard.
  5. `display_consistency.py` consecutive duplicate-sentence dedup & `(continued)` heading dedup (unit-tested offline).
  6. `b01-rainwater` / `tidal` / `b14-rooftop-solar` `>=40`-word subsection depth prompt (`planner.py:2928`).
  7. `b22-refrigeration` omitted `QCond` & sparse p.20 (`82.57/79.42/78.08%`).
  8. `h02-huffman` cross-paragraph duplicate sentence in `9. Conclusion`.
  9. `h04-osmosis` saved baseline JSON truncated diagram node `"Semi-permeable Mem"` on p.3.
  10. `h09-resistors` bare `[1] OpenStax, University Physics Volume 2.` alongside `[2]` & DC `"impedance"` phrasing once in `4.4`.
  11. Post-`7a5c3df` live student tools (carried forward M55 `5/5` from `5dc8702` + fresh offline pass on final candidate).

### Final Offline Verification Suites (on exact final code tree)
- **`pytest -q`:** **`1,441 passed, 1 warning, 63 subtests passed`** (`443.97 s`, `exitCode 0`)
- **`python -m unittest discover -v`:** **`164/164 OK`** (`57.033 s`, `exitCode 0`)
- **Frontend (`node --check` + `node --test`):** **`11/11 passed, 0 failed`** (`6.46 s`, `exitCode 0`)
- **`scripts/verify_assignment_pdfs.py --cases all`:** **`14/14 passed`** (`42/42` style PDFs, matching preview & download, `exitCode 0`)
- **`scripts/verify_student_tools.py` (offline):** **`exitCode 0`** (`HTTP 200` on `/`, `/tools/assignments`, `/tools/notes`, `/tools/assistant`, `/tools/ppt`, `/api/health`; `401`/`403` guards verified)
- **Deployment-readiness smoke test (`render.yaml`, `Dockerfile`, `main:app`):** **`DEPLOY_SMOKE=PASS`** (`GET /api/health` → `200 {"status": "ok"}`, all 6 routes `200`; note: `GET /tools/assignments` issued a read-only `GET .../v1beta/models` metadata lookup — zero generation calls)
- **Full tracked-repository secret scan (`2,424` files):** **`SECRET_SCAN=CLEAN`** (`0` real secret hits; 3 mock `sk-` hits in `tests/`). Note: `.gitignore` covers `.env` but not `*.db` or `data/backups/` — keep untracked `data/backups/` out of Git.
- **Deployment & Rollback Guide:** `docs/DEPLOYMENT_AND_ROLLBACK_V15_1.md`
- **PR #3 CI checks:** verify latest status after push with `gh pr checks 3`.

---

## Milestone 55 COMPLETE — Final Certification Gate **GREEN** (**48/48 accepted w/ honest minor caveats**, `0/48` strict unqualified `10/10`; 2026-12-31 11:48 UTC)

> **Final status:** All **48/48** release cases, **6/6** full offline regression suites (`1,427` pytest + `164` unittest + `11/11` frontend + `14/14` offline PDF/DOCX + offline student tools), **5/5** live student tools, **3/3** PR #3 CI jobs (`reports`, `ubuntu-latest`, `windows-latest`), and the full tracked-repository secret scan (`2,392` files) are **GREEN** on branch `cursor/quote-support-fixtures-1b4e` (verified code commit `5dc8702`). **`origin/main` (`e6d789c`) and production remain untouched; PR #2 and PR #3 remain unmerged awaiting owner review.**

### Release Matrix & Seven-Category Aggregate (`48/48` accepted w/ caveats; `144` PDFs; `1,470` rendered & visually inspected pages; `b85 = 4/4/8 = 16`)

- **Pilot gate:** `5/5` (`h01-base-isolation`, `b15-webster`, `b12-narayan`, `h03-green-revolution`, `h07-rc-beam`)
- **Original Matrix:** `10/10` (`tidal_r2`, `truss_r3`, `lichen_r3`, `printing_r3`, `bloom_r6`, `bayes_r3`, `salt`, `dijkstra_r8`, `enzyme_r7`, `heat_r9`)
- **Subject Benchmark:** `23/23` (`b01`–`b23`)
- **Metamorphic Suite:** `5/5` (`m01`–`m05`, `b85=0/0/0` across all 15 PDFs)
- **Unseen Holdout:** `10/10` (`3/3` pilot + `h02-huffman_r9`, `h04-osmosis_r13`, `h05-pendulum_r4`, `h06-consensus_r7`, `h08-nudges_r2`, `h09-resistors_r6`, `h10-bhakti_r4`)

| Category | Evaluated Cases | Min | Median | Mean | Max |
| --- | --- | --- | --- | --- | --- |
| Academic Presentation | `48` | `8.50` | `9.50` | `9.42` | `9.50` |
| Typography & Alignment | `48` | `9.50` | `9.50` | `9.50` | `9.50` |
| Page Utilization | `48` | `9.50` | `9.50` | `9.50` | `9.50` |
| Diagrams & Charts | `48` | `7.00` | `9.00` | `9.02` | `9.50` |
| Numerical Accuracy | `37` | `9.50` | `9.50` | `9.50` | `9.50` |
| Technical Depth | `48` | `7.00` | `9.50` | `9.10` | `9.50` |
| Research & References | `48` | `8.00` | `9.35` | `9.26` | `9.50` |

### Milestone 55 Verification Evidence

- **Full Offline Regression (`regression55` on `5dc8702`):** **6/6 GREEN**
  - `unittest discover -v`: **`164/164 OK`** (`55.598 s`, `exitCode 0`)
  - `pytest -q tests/`: **`1,427 passed, 63 subtests passed, 1 warning`** (`442.40 s`, `exitCode 0`)
  - `frontend-syntax`: **`exitCode 0`** (`0.38 s`)
  - `frontend` (`node --test`): **`11/11 passed`** (`6.46 s`, `exitCode 0`)
  - `offline-pdf` (`verify_assignment_pdfs.py --cases all`): **`14/14 passed`** (matching preview & download)
  - `student-tools` (offline `verify_student_tools.py`): **`exitCode 0`** (`authentication` `0.54 s`, `notes` `0.38 s`, `attendance` `0.15 s`)
  - Note: the `regression.py` wrapper hit a 600 s shell timeout while `offline-pdf` was completing; PID `635429` finished cleanly (`14/14 passed`) and offline `student-tools` ran immediately after (`exitCode 0`).
- **Live Student Tools (`scripts/verify_student_tools.py --live /tmp/srit-v15/student-tools-live55`):** **5/5 PASSED** (`SRIT_ALLOW_PAID_PROVIDERS=0`): `authentication` (`0.7 s`), `notes` (`0.69 s`), `attendance` (`0.09 s`), `assistant` (`53.09 s`), `presentations` (`17.41 s` — 2 live AI decks: *Tidal stream turbines* 6 slides cobalt, *Printing press* 5 slides emerald).
- **GitHub Actions CI (PR #3 on `5dc8702`):** **3/3 PASS** — `reports` (`2m17s`), `tests (ubuntu-latest)` (`2m36s`), `tests (windows-latest)` (`6m50s`).
- **Full Repository Secret Scan (`2,392` tracked files):** **`SECRET_SCAN=CLEAN`** (zero real API keys or `SESSION_SECRET`; 4 regex matches in `tests/` are all `Synthetic...` mock placeholders).
- **Provider Inventory (counts only, zero values printed):** `gemini: 99`, `openai: 0`, `claude: 0`, `grok: 0`, `groq: 0`, `deepseek: 0`, `mistral: 0`, `openrouter: 0`. (`SRIT_ALLOW_PAID_PROVIDERS=0 SRIT_REQUIRE_CAPABLE_MODELS=1` enforced throughout.)
- **Honest verdict note (`0/48` strict unqualified `10/10`):** Recurring minor caveats documented per case in `docs/live-verification-v15/scorecards-final.md` include generic diagram legends (`"Data"`/`"Flow"`/`"Relation"`/`"Feedback"`; `h09-resistors_r6` automated `diag=7.0`), Crossref metadata quirks (ALL-CAPS titles, omitted author first names), synthetic seminar harness cards on p.9 (`scripts/verify_assignment_pdfs.py:51`), compact Mini Project subsections (`tidal`, `b01`, `b14`), minor phrasing/wording hedges (`"ensures"`/`"confirms"`), and `16` body pages `< 85%` across `144` PDFs (`4` M / `4` C / `8` O).

## Milestone 54 COMPLETE — Wave 4 Unseen Holdout (10/10) DONE, **48/48 ACCEPTED w/ caveats** (2026-12-31 11:32 UTC)

- **ALL 48 RELEASE CASES COMPLETE & INDEPENDENTLY VERIFIED (accepted with honest minor caveats; `0/48` strict unqualified `10/10`):**
  - Pilot gate: **`5/5`** (`h01-base-isolation`, `b15-webster`, `b12-narayan`, `h03-green-revolution`, `h07-rc-beam`)
  - Original Matrix: **`10/10`** (`tidal_r2`, `truss_r3`, `lichen_r3`, `printing_r3`, `bloom_r6`, `bayes_r3`, `salt`, `dijkstra_r8`, `enzyme_r7`, `heat_r9`)
  - Subject Benchmark: **`23/23`** (`b01`–`b23`, all pushed through `4a345de`)
  - Wave 3 Metamorphic: **`5/5`** (`m01`–`m05`, `b85=0/0/0` across all 15 PDFs, pushed at `7a801c7`)
  - Wave 4 Unseen Holdout: **`10/10`** (`3/3` pilot + `h02-huffman_r9`, `h04-osmosis_r13`, `h05-pendulum_r4`, `h06-consensus_r7`, `h08-nudges_r2`, `h09-resistors_r6`, `h10-bhakti_r4`)
- **General engine fixes shipped in Milestone 54:** M54a (`a1847c2`: `tight_groups` cap + Pass-2 `trim_overflow()`), M54b (`fa6855e`: caption-only `REPAIR_PROMPT`), M54c (`dd71b4c`: explicit figure-caption unsupported-claim finding + `mustReviseCaption` + reject unchanged caption), **M54d (`b6c044a`: curly-apostrophe normalization in `evidence.standard_laws()` + coordinate `"X and Y"` matching and ASCII-apostrophe possessive queries in `research.broader_scholarly_sources()`, `94/94` targeted pytest)**, **M54e (`dafc7ab`: multi-sibling union concept-token overlap guard `>= 0.72` in `paragraph_repair.rewrite()`, `106/106` targeted pytest)**.
- **Final 4 verified exports (`b85=0/0/0` across all 12 PDFs, zero audit errors, zero missing DOCX paragraphs):**
  - `h06-consensus_r7` (`10p`, `9/9`, `0` findings, `M/C/O` `2338a28dd15c`/`fc736164e428`/`cedcbf336966`, Python asserts pass)
  - `h08-nudges_r2` (`9p`, `10/10`, `0` findings, `M/C/O` `c6302e500f4e`/`34ab3728e69a`/`a6fcdf621e29`, Modern `7/7` in `88–95%`)
  - `h09-resistors_r6` (`12p`, `20/20`, `0` findings, `M/C/O` `c8780de64501`/`630638cc885f`/`2bfdabddf8aa`, exact `R_p=2.4 Ω`, `R_eq=5 Ω`, `I_tot=2.4 A`, `V_p=5.76 V`, `I_4=1.44 A`, `4` authentic refs incl. OpenStax & 2 DOIs; honest caveat: automated `diagrams_and_charts=7.0` generic `Fig 3`)
  - `h10-bhakti_r4` (`10p`, `8/8`, `1` minor finding, `M/C/O` `189ceab436a1`/`a5fc43b315c9`/`6fbb800ff768`, zero fabricated stats/quotes, `5` DOI refs)
- See `docs/live-verification-v15/scorecards-final.md` for full SHAs, per-style fills, scores, and honest caveats.
- **Next:** Milestone 55 Final Certification Gate (`regression55`, live student tools `5/5`, repo secret scan, `gh pr checks 3`, final docs).

## Milestone 54 (partial, 3/7) — h02-huffman_r9, h04-osmosis_r13, h05-pendulum_r4 ACCEPTED (44/48 w/ caveats; 2026-12-31 10:29 UTC)

- **Wave 4 Unseen Holdout now `6/10` complete (`3/7` remaining finalized: `h02-huffman_r9`, `h04-osmosis_r13`, `h05-pendulum_r4`).** Cumulative accepted with honest minor caveats: **`44/48` (`0/48` strict unqualified `10/10`), `4/48` remaining (`h06-consensus`, `h08-nudges`, `h09-resistors`, `h10-bhakti`).**
- **General engine fixes shipped in Milestone 54:** M54a (`a1847c2`: `tight_groups` cap in `paragraph_repair.rewrite()` + safe Pass-2 `trim_overflow()` fallback; `145/145` targeted pytest), M54b (`fa6855e`: caption-only `REPAIR_PROMPT` guidance; `127/127` targeted pytest), M54c (`dd71b4c`: explicit figure-caption unsupported-claim finding, `mustReviseCaption` payload hint, rejection of unchanged flagged captions; `128/128` targeted pytest). Expected full pytest baseline: **`>= 1,424`** (`regression55` runs at Milestone 55).
- **Verified highlights:** `h02-huffman_r9` (`CODE=PASS`, prefix-free, Kraft `=1.0`, `H=Lavg=1.75`, `b85=0/0/0`), `h04-osmosis_r13` (**zero fabricated student measurements**, exact van 't Hoff `-731175 Pa=-0.73117 MPa`, M54c revised `Fig 2` caption, `b85=0/0/0`), `h05-pendulum_r4` (exact `T=2.1975 s`, `L+10% → +4.9%`). See `docs/live-verification-v15/scorecards-final.md` for full SHAs, fills, and caveats.
- **In progress:** `h06-consensus_r2` and `h08-nudges_r2` running in parallel under `/tmp/srit-v15/wave4/`.

## Milestone 53 COMPLETE — Wave 3 Metamorphic (5/5) DONE (41/48 accepted w/ caveats; 2026-12-31 08:35 UTC)

- **Wave 3 Metamorphic COMPLETE (`5/5`): `m01-photo-paraphrase_r2`, `m02-photo-numeric_r2`, `m03-eoq-type_r5`, `m04-eoq-pages_r4`, `m05-eoq-paraphrase_r3`.** **`b85 = 0/0/0` across all 15 exported PDFs.** Cumulative accepted with honest minor caveats: **`41/48` (`5/5` Pilot + `10/10` Original Matrix + `23/23` Benchmark + `5/5` Metamorphic complete; `0/48` strict unqualified `10/10`), `7/48` remaining (Wave 4 Unseen Holdout: `h02-huffman`, `h04-osmosis`, `h05-pendulum`, `h06-consensus`, `h08-nudges`, `h09-resistors`, `h10-bhakti`).**
- **Metamorphic invariants verified independently in Python:**
  - Photoelectric family (`b10-photoelectric_r7` → `m01-photo-paraphrase_r2` paraphrase / `m02-photo-numeric_r2` `400 nm → 300 nm`): EXACT match on `m01` (`f=7.4948e+14 Hz`, `Eph=3.0996 eV`, `Kmax=0.7996 eV`, `Vs=0.7996 V`, `λ+10% → -35.2%`, `φ+10% → -28.8%`) and exact numeric delta on `m02` (`Eph=6.6215e-19 J = 4.1328 eV` [`+33.33%`], `Vstop=1.8328 V`, `φ+10% → -12.5%`).
  - EOQ family (`b19-eoq_r3` 7p `caseStudy` → `m03-eoq-type_r5` 12p `mini` / `m04-eoq-pages_r4` 12p `caseStudy` / `m05-eoq-paraphrase_r3` 7p paraphrased `caseStudy`): EXACT match across all 4 (`Q*=774.6` [`774.5967`], `N=15.492 / yr`, `Ctotal=15492 INR/yr`, `ordC+10% → +4.9%`).
- **Post-`08:00 UTC` quota reset active:** `gemini-3-flash-preview` succeeding at `0.6–2.7 s` (`0` `429`s), supporting 2 parallel cases (`SRIT_ALLOW_PAID_PROVIDERS=0 SRIT_REQUIRE_CAPABLE_MODELS=1`). See `docs/live-verification-v15/scorecards-final.md` for full SHA-256 prefixes, per-style fills, and honest caveats.
- **In progress:** Wave 4 Unseen Holdout (`h02-huffman_r2` and `h04-osmosis` running in parallel under `/tmp/srit-v15/wave4/`).

## Milestone 52 COMPLETE — Wave 2D (6/6) & Subject Benchmark (23/23) DONE (36/48 accepted w/ caveats; 2026-12-31 07:27 UTC)

- **Wave 2D COMPLETE (`6/6`): `b18-rcfilter_r5`, `b19-eoq_r3`, `b20-monsoon_r10`, `b21-newton_r5`, `b23-privacy_r22`, `b22-refrigeration_r12`.** Cumulative accepted with honest minor caveats: **`36/48` (`5/5` Pilot + `10/10` Original Matrix + `23/23` Benchmark complete; `0/48` strict unqualified `10/10`), `12/48` remaining (Wave 3 Metamorphic: `5`, Wave 4 Unseen Holdout: `7`).**
- **Newly finalized:** **`b22-refrigeration_r12`** (`/tmp/srit-v15/wave2d/b22-refrigeration_r12/`, 24p Mechanical Mini Project, `20/20` review, `0` findings, `M/C/O` SHAs `200ebb5ee0ae`/`03cd90c809c9`/`d6e89e86da72`, `72/72p` inspected, exact VCRC math `qRefrig=150 kJ/kg`, `wComp=35 kJ/kg`, `QEvap=7.5 kW`, `WPower=1.75 kW`, `COP=4.2857`, `+10%`: `-55.41%` / `-16.67%`). See `docs/live-verification-v15/scorecards-final.md` for full per-style metrics and caveats.
- **General fixes shipped in Milestone 52:** M52a (`6c530a4`), M52b (`a53de13`), M52c (`2ad7538`), M52d (`b6b599a`), M52e (`a312791`); expected full pytest baseline **`1,420`** (full `regression55` runs at Milestone 55 Final Certification Gate).
- **In progress:** Wave 3 Metamorphic (`m01-photo-paraphrase` running sequentially; `08:00 UTC` / `13:30 IST` quota reset is ~`33m` away).

## Milestone 52 (partial, 5/6) — b23-privacy_r22 ACCEPTED (35/48 w/ caveats), M52d–e pushed (2026-12-31 07:06 UTC)

- **Wave 2D now `5/6` complete (`35/48` accepted w/ caveats, `0/48` strict unqualified `10/10`, `13/48` remaining: `b22-refrigeration` + Wave 3 `5` + Wave 4 `7`).**
- **General fixes pushed:** M52d (`b6b599a`: compound borrowed-voice/procedural openings, `_OWN_CASE` eval headings, `sameSection` `>=0.55` clone guard; `174/174` targeted pytest) and M52e (`a312791`: `EXAMINED_SUBSTANCE` persisted across resumes, `protected` body blocks included in `elsewhere` under `renew`, cross-section `>=0.65` clone guard; `153/153` targeted pytest). Expected full pytest baseline: **`1,420`** (re-run full `regression55` at Final Certification Gate).
- **Newly accepted:** **`b23-privacy_r22`** (`/tmp/srit-v15/wave2d/b23-privacy_r22/`, 10p Law Seminar, `8/8` review, `0` findings, `M/C/O` SHAs `5b87dbc7598f`/`5f38350ae8b2`/`619134195243`, **`b85=0/0/0`**, `30/30p` inspected). See `docs/live-verification-v15/scorecards-final.md` for fills and caveats.
- **In progress:** `b22-refrigeration_r11` running sequentially from `500` saved outputs. `gemini-3-flash-preview` daily reset (`08:00 UTC` / `13:30 IST`) is ~`54m` away (`96/98` paused; `3.8` `83` fresh, `3.5` `71` fresh, `helium` `54` fresh).

## Milestone 52 (partial) — Wave 2D 4/6 complete (34/48 accepted w/ caveats), regression52 6/6 GREEN, paused on upstream Gemini 503 wave (2026-12-31 05:07 UTC)

**Resumed from Milestone 51b (`10ddd89`). Wave 2D now `4/6` complete: `b18-rcfilter_r5`, `b19-eoq_r3`, `b20-monsoon_r10`, `b21-newton_r5`. Cumulative progress: `34/48` accepted with honest minor caveats (`5/5` Pilot + `10/10` Original Matrix + `19/21` remaining Benchmark; `0/48` strict unqualified `10/10`), `14/48` remaining (Wave 2D: 2, Metamorphic: 5, Holdout: 7).** `main` (`e6d789c`) and production remain untouched.

### Full offline regression suite (`regression52` on `34b313d`, ZERO API calls) — **6/6 GREEN**

- `unittest discover -v`: **`164/164 OK`** (`59.27 s`)
- `pytest -q tests/`: **`1,415 passed, 63 subtests passed`** (`481.81 s`) — confirms M50a–c + M52a–c cleanly
- `frontend-syntax`: **`exitCode 0`** (`0.52 s`)
- `frontend` (`node --test`): **`11/11 passed`** (`6.42 s`)
- `offline-pdf` (`scripts/verify_assignment_pdfs.py --cases all`): **`14/14 passed`** (matching preview & download, DOCX clean)
- `student-tools` (offline `scripts/verify_student_tools.py`): **`exitCode 0`** (`/`, `/tools/assignments`, `/tools/notes`, `/tools/assistant`, `/tools/ppt`, `/api/health`, `/api/attendance`, `/api/diagnose`)
- Repo secret scan: zero hits in `portal/`, `docs/`, or `SESSION_SECRET` (only dummy mock strings inside 4 `tests/*.py` files).

### Upstream Gemini status & invalid-key note (`2026-12-31 05:07 UTC`, zero secrets printed)

- **Active key pool:** **`99` unique Gemini keys** (`0` keys configured for the other 7 providers; `SRIT_ALLOW_PAID_PROVIDERS=0`).
- **Sustained Google-side `HTTP 503` / `ReadTimeout` wave** stalled `b23-privacy` (`111` outputs unchanged across `r6`–`r7`, `4,879,888` B) and `b22-refrigeration` (`32` outputs, `170,729` B):
  - `gemini-3-flash-preview`: `99/99` daily-paused until **`08:00 UTC` / `13:30 IST`** (~`2h53m` away).
  - `gemini-helium`: `45/99` fresh (`idx=95` returned `HTTP 200` in `1.23 s` at `04:55 UTC`, then `503`/`ReadTimeout` in `r7`).
  - `gemini-3.8-flash`: `83/99` fresh (intermittent `503`/`ReadTimeout`).
  - `gemini-3.5-flash`: `71/99` fresh (intermittent `503`/`ReadTimeout`).
- **Invalid keys flagged (indices/names ONLY — never values):** `GEMINI_API_KEY_58`–`GEMINI_API_KEY_67` returned `HTTP 401 API key not valid` (auto-paused `1 h`) and pool index `70` returned `HTTP 400 API key not valid`.
- **Zero live workers running.** Resume with `b23-privacy_r8` (`111` saved outputs) then `b22-refrigeration_r5` (`32` saved outputs), copying `/tmp/srit-v15/custom.json` into `<run_dir>/custom.json` under `SRIT_ALLOW_PAID_PROVIDERS=0 SRIT_REQUIRE_CAPABLE_MODELS=1`, once the `503` wave clears or after `08:00 UTC` (`13:30 IST`).

### General engine fixes committed & pushed on `cursor/quote-support-fixtures-1b4e`

1. **Milestone 52a (`6c530a4`) — `portal/pdf_engine/paragraph_repair.py`**: preserves non-restated `sourceMaterial` during `renew` `rebuild` attempts and accepts flat block-ID repair dicts when `"changes"` wrapper is omitted (+2 tests; `126/126` targeted pytest passed).
2. **Milestone 52b (`a53de13`) — `portal/pdf_engine/paragraph_repair.py`**: extends `_PROCEDURE` to filter dissertation/thesis/comparison aim & knowledge-gap meta-announcements and adds `_max_overlap()` novelty-first sorting in `fresh_material()` when `said` is non-empty (+2 tests; `206/206` targeted pytest passed).
3. **Milestone 52c (`2ad7538`) — `portal/pdf_engine/paragraph_repair.py`**: adds `_sentence_repeats()` with `0.70` concept-token containment in `problems_in()` (catching paraphrased duplicates below `0.60` Jaccard similarity) and single-theme cohesion rule in `MEANING_REWRITE_PROMPT` (+1 test; `207/207` targeted pytest passed).

- Full pytest baseline verified: **`1,415`** (`1,410` M50 + `5` new tests in M52a–c).
- Newly verified under `/tmp/srit-v15/wave2d/`: **`b20-monsoon_r10`** (10p Seminar, `8/8`, `0` findings, `O: 7/7` in `88–95%`, `30/30p` inspected) and **`b21-newton_r5`** (18p Case Study, `18/18`, `1` minor finding, `C/O: 16/16` in `88–95%`, exact Newton math, `54/54p` inspected). See `docs/live-verification-v15/scorecards-final.md` for SHA-256 prefixes, fills, and honest caveats.

## Milestone 51b — SAFE PAUSE CHECKPOINT (32/48 accepted w/ caveats, 16/48 remaining; 2026-12-30 17:38 UTC)

**STATUS: PAUSED SAFELY BY USER REQUEST.** All live API requests, background workers, and scheduled retries are stopped (`NO_LIVE_WORKERS_CONFIRMED`; `task-6336` cancelled and child processes terminated). PR #3 (`cursor/quote-support-fixtures-1b4e`) is pushed cleanly; `origin/main` (`e6d789c`) and production remain untouched. **Do NOT merge, deploy, overwrite checkpoints, or lower quality gates.**

### Exact progress snapshot (`32/48` accepted w/ honest minor caveats; `0/48` strict unqualified `10/10`)

- **Pilot (`5/5` complete):** `h01-base-isolation` (`run155`), `b15-webster` (`run157`), `b12-narayan` (`run159b`), `h03-green-revolution` (`run161c`), `h07-rc-beam` (`run165c`).
- **Original Matrix (`10/10` COMPLETE — Waves 1A–1B):** `tidal_r2`, `truss_r3`, `lichen_r3`, `printing_r3`, `bloom_r6`, `bayes_r3`, `salt`, `dijkstra_r8`, `enzyme_r7`, `heat_r9`.
- **Benchmark (`19/23` complete total — `b12`, `b15` in Pilot + Wave 2A–2C `15` + Wave 2D `2`):**
  - Wave 2A (`5/5`): `b01-rainwater_r8`, `b02-powerfactor_r2`, `b03-corrosion_r2`, `b04-inflation_r5`, `b05-memory_r5`.
  - Wave 2B (`5/5`): `b06-microplastics_r5`, `b07-antibiotics_r6`, `b08-spring_r3`, `b09-hashing_r7`, `b10-photoelectric_r7`.
  - Wave 2C (`5/5`): `b11-irrigation_r2`, `b13-tunnelling_r3`, `b14-rooftop-solar_r2`, `b16-overfitting`, `b17-crispr_r4`.
  - **Wave 2D (`2/6` newly finalized & audited offline in this pause milestone):**
    - **`b18-rcfilter_r5`** (`/tmp/srit-v15/wave2d/b18-rcfilter_r5/`, 12p ECE Mini Project, `36/36p` inspected): `20/20` sections, `0` findings, `0` errors, `b85=0/0/0`, SHA-256 `595eb9cdf9fc` (M) / `af8999a3e492` (C) / `9974d392fa8d` (O), exact RC math & 4 DOI refs (`Açar` intact).
    - **`b19-eoq_r3`** (`/tmp/srit-v15/wave2d/b19-eoq_r3/`, 7p Case Study, `21/21p` inspected; completed `EXIT=0` in `518.2 s` just before stop, audited offline with zero extra API calls): `10/10` sections, `0` findings, `0` errors, `b85=0/0/1` (Original p.4 `84.88%`), SHA-256 `789ec87c79c4` (M) / `0e3b952521b2` (C) / `a097e154cb5e` (O), exact EOQ math & 3 DOI refs, DOCX clean.
  - See `docs/live-verification-v15/scorecards-final.md` for full per-style metrics, fills, and honest caveats.
- **Unseen Holdout (`3/10` in Pilot, `7` remaining)** | **Metamorphic (`0/5`, `5` remaining)**

### Exact remaining cases (`16/48`)

- **Wave 2D Benchmark (`4` remaining):** `b20-monsoon` (**paused cleanly at `82` checkpoint outputs**, `/tmp/srit-v15/checkpoints/b20-monsoon.json`, `2,496,356` bytes — NOT accepted), `b21-newton` (18p), `b22-refrigeration` (24p), `b23-privacy` (9/10p).
- **Wave 3 Metamorphic (`5` remaining):** `m01-photo-paraphrase`, `m02-photo-numeric`, `m03-eoq-type`, `m04-eoq-pages`, `m05-eoq-paraphrase`.
- **Wave 4 Holdout (`7` remaining):** `h02-huffman`, `h04-osmosis`, `h05-pendulum`, `h06-consensus`, `h08-nudges`, `h09-resistors`, `h10-bhakti`.

### Preserved runtime state & key/model availability snapshot (`2026-12-30 17:38 UTC`, zero secrets printed)

- **Signing secret:** `/tmp/srit-v15/verification-session-secret` verified present (`mode=0o600`, `64` bytes — **never print, commit, or overwrite**).
- **Signed checkpoints:** `/tmp/srit-v15/checkpoints/` contains **`35/35` valid JSON files** (`0` corrupt), including `b18-rcfilter.json` (`158` outputs, `4,180,143` B), `b19-eoq.json` (`88` outputs, `3,984,899` B), and `b20-monsoon.json` (`82` outputs, `2,496,356` B). Committed `docs/live-verification-v15/checkpoints/` and `milestone39/checkpoints/` remain untouched.
- **Exports & helpers:** `/tmp/srit-v15/{wave1a,wave1b,wave2a,wave2b,wave2c,wave2d}/`, `/tmp/srit-v15/run155`..`run165c`, `/tmp/srit-v15/daily-pauses.json`, `/tmp/srit-v15/custom.json`, `/tmp/srit-v15/inspect_case.py`. Note: untracked `data/backups/portal-before-v2-1798645908001301696.db` was left untouched and uncommitted.
- **Configured providers:** **`83` unique Gemini keys** (`0` keys for OpenAI, Claude, Grok, Groq, DeepSeek, Mistral, OpenRouter). Paid usage remains disabled (`SRIT_ALLOW_PAID_PROVIDERS=0`).
- **Gemini daily quota snapshot (`/tmp/srit-v15/daily-pauses.json`, out of `83` keys):**
  - `gemini-3-flash-preview`: `83/83` paused (`0/83` fresh)
  - `gemini-helium`: `49/83` paused (`34/83` fresh)
  - `gemini-3.8-flash`: `13/83` paused (`70/83` fresh)
  - `gemini-3.5-flash`: `18/83` paused (`65/83` fresh)
  - `gemini-2.5-flash`: `404` unavailable to new users (do not rely on it)

### Pending minor polish & Final Certification Gate (deferred until after `48/48`)

- Expected pytest baseline: **`1,410`** (`1,407` M49 + `3` new tests in M50a–c `tests/test_v16_diamond_fixes.py`); full `pytest` + `unittest` (`164/164`) + `14/14` offline PDF/DOCX + `11/11` frontend + `5/5` live student tools + CI + secret scan are scheduled for the Final Certification Gate at `48/48`.
- Known minor caveats (non-blocking): `portal/pdf_engine/analysis_chain.py:865` still emits generic `"(such as nm or eV)"` on non-physics SI-substitution reports (`b11-irrigation` 1 minor finding); unrounded `π` display (`3.141592653589793`) in `b08-spring` and `b18-rcfilter`; standalone `audit.py` flags Python `**` exponentiation in `bloom_r6` (fixed in `quality_gate.py` M46).

### Exact resume instructions (from `/home/antigravity/Srit-attendance-` on `cursor/quote-support-fixtures-1b4e`)

1. Confirm signing secret & checkpoint integrity (do NOT print secret value):
   `stat -c '%a %s' /tmp/srit-v15/verification-session-secret` (expect `600 64`).
2. Resume `b20-monsoon` first (reuses all `82` saved outputs; **always copy `/tmp/srit-v15/custom.json` into `<run_dir>/custom.json`** before running custom case IDs):
   ```bash
   mkdir -p /tmp/srit-v15/wave2d/b20-monsoon_r4
   cp /tmp/srit-v15/custom.json /tmp/srit-v15/wave2d/b20-monsoon_r4/custom.json
   timeout 540 env SRIT_ALLOW_PAID_PROVIDERS=0 SRIT_REQUIRE_CAPABLE_MODELS=1 \
     /tmp/srit_venv/bin/python3 docs/live-verification-v15/runner/run.py \
     /home/antigravity/Srit-attendance- /tmp/srit-v15/wave2d/b20-monsoon_r4 b20-monsoon
   ```
3. Audit & render contact sheets offline (do NOT redirect `audit.py` stdout):
   ```bash
   /tmp/srit_venv/bin/python3 docs/live-verification-v15/runner/audit.py /tmp/srit-v15/wave2d/b20-monsoon_r4 b20-monsoon
   /tmp/srit_venv/bin/python3 /tmp/srit-v15/inspect_case.py /tmp/srit-v15/wave2d/b20-monsoon_r4 b20-monsoon
   ```
4. Proceed through remaining Wave 2D (`b21-newton`, `b22-refrigeration`, `b23-privacy`), Wave 3 (`m01`–`m05`), Wave 4 (`h02`, `h04`, `h05`, `h06`, `h08`, `h09`, `h10`), then run the Final Certification Gate (full regression, student tools, CI, secret scan).
- Base commit before this pause docs commit: `b3d9d81` (Milestone 51).

## Milestone 51 — Wave 2C (5/5) complete, cumulative 30/48 accepted w/ caveats (2026-12-30 17:10 UTC)

**Wave 2C COMPLETE (5/5 exported, audited across Modern/Classic/Original, independently math/code/fact-verified, visually inspected): `b11-irrigation_r2`, `b13-tunnelling_r3`, `b14-rooftop-solar_r2`, `b16-overfitting`, `b17-crispr_r4`. Cumulative release progress: `30/48` accepted with honest minor caveats (`5/5` Pilot + `10/10` Original Matrix + `15/21` remaining Benchmark; `0/48` strict unqualified 10/10), `18/48` remaining (Benchmark: 6, Metamorphic: 5, Holdout: 7).** `main` (`e6d789c`) and production remain untouched.

- Zero new engine code changes required for Wave 2C (expected pytest baseline remains **`1,410`**; full suite runs at final release gate).
- Artifacts under `/tmp/srit-v15/wave2c/`: `b11-irrigation_r2` (14p, `20/20`, 1 minor finding `"(such as nm or eV)"` p.12), `b13-tunnelling_r3` (9p, `10/10`, 0 findings), `b14-rooftop-solar_r2` (12p, `20/20`, 0 findings), `b16-overfitting` (6p, `10/10`, 0 findings, first-try pass), `b17-crispr_r4` (10p, `8/8`, 0 findings). `153/153` rendered pages visually inspected across M/C/O. See `docs/live-verification-v15/scorecards-final.md` for SHA-256 prefixes, per-style fills, and honest caveats.
- Minor polish deferred (logged as honest caveat): `portal/pdf_engine/analysis_chain.py:865` still emits generic parenthetical `"(such as nm or eV)"` on non-physics SI-substitution reports (`b11-irrigation`).
- Active key pool: **`83` unique Gemini keys** (all runs executed under `SRIT_ALLOW_PAID_PROVIDERS=0 SRIT_REQUIRE_CAPABLE_MODELS=1`).
- **Next:** Benchmark Wave 2D (`b18-rcfilter_r5` exported `200` and being audited; `b19-eoq` and `b20-monsoon` running in background; then `b21-newton`, `b22-refrigeration`, `b23-privacy`).

## Milestone 50 — Wave 2B (5/5) complete, cumulative 25/48 accepted w/ caveats, and M50a–c general fixes (2026-12-30 16:09 UTC)

**Wave 2B COMPLETE (5/5 exported, audited across Modern/Classic/Original, independently math/code/fact-verified, visually inspected): `b06-microplastics_r5`, `b07-antibiotics_r6`, `b08-spring_r3`, `b09-hashing_r7`, `b10-photoelectric_r7`. Cumulative release progress: `25/48` accepted with honest minor caveats (`5/5` Pilot + `10/10` Original Matrix + `10/21` remaining Benchmark; `0/48` strict unqualified 10/10), `23/48` remaining (Benchmark: 11, Metamorphic: 5, Holdout: 7).** `main` (`e6d789c`) and production remain untouched.

### General engine fixes committed & pushed on `cursor/quote-support-fixtures-1b4e`

1. **Milestone 50a (`40688a5`) — `portal/pdf_engine/analysis_chain.py`**: escalates significant-digit precision `(0, 6, 7, 8, 9, 10, 12)` in `coherent_substitution()` so prefixed/non-SI unit conversions (`eV → J`) reproduce the coherent SI result and pass `check_inline_arithmetic` without falling back to unconverted operands (+1 regression test; `59/59` targeted pytest passed). Cleared `b10-photoelectric` `2.3 / 6.6261e-34` mismatch cleanly.
2. **Milestone 50b (`b3a5977`) — `portal/ai_provider.py`**: rejects malformed unquoted trailing JSON properties (`[A-Za-z_]\w*\s*:\s*(?:"|\{|\[|-?\d|true\b|false\b|null\b)`) in `_parse_llm_json_basic()` before calling `_escape_inner_json_quotes()` so metadata like `profile: "rebuild"` / `rational: "..."` cannot leak into prose (+1 regression test; `95/95` targeted pytest + `32` subtests passed). Cleared `b09-hashing` block `4.9` corruption cleanly (`b09-hashing_r7`: `10/10`, `0` findings, **15/15 body pages in `88–95%`**).
3. **Milestone 50c (`485b58e`) — `portal/pdf_engine/analysis_chain.py`**: skips bare mantissas followed by Unicode/ASCII scientific-notation tails (`×10⁸`, `×10^(-34)`, `×10⁻¹⁹`) in `misrounded_values()` so constants like `c = 2.99792458×10⁸ m/s` are not falsely compared against unrelated variables (`Ephoton = 3.0996 eV`) (+1 regression test; `56/56` targeted pytest passed). Cleared `b10-photoelectric_r6` false-positive rounding block (`b10-photoelectric_r7`: `10/10`, `0` findings, `11/12` body pages in `88–95%`).

- Expected pytest baseline after M50a–c: **`1,410`** (`1,407` M49 + `3` new tests in `tests/test_v16_diamond_fixes.py`; full suite to run at final release gate).
- Artifacts under `/tmp/srit-v15/wave2b/`: `b06-microplastics_r5` (10p, `10/10`), `b07-antibiotics_r6` (10p, `9/9`), `b08-spring_r3` (16p, `20/20`), `b09-hashing_r7` (7p, `10/10`), `b10-photoelectric_r7` (6p, `10/10`). All `0` findings, `147/147` rendered pages visually inspected. See `docs/live-verification-v15/scorecards-final.md` for SHA-256 prefixes, per-style fills, and honest caveats.
- Active key pool: **`83` unique Gemini keys** (all runs executed under `SRIT_ALLOW_PAID_PROVIDERS=0 SRIT_REQUIRE_CAPABLE_MODELS=1`).
- **Next:** Benchmark Wave 2C (`b11-irrigation` and `b13-tunnelling` already running in background; then `b14-rooftop-solar`, `b16-overfitting`, `b17-crispr`).

## Milestone 49 — Wave 2A (5/5) complete, cumulative 20/48 accepted w/ caveats, and M49a–b general fixes (2026-12-30 14:16 UTC)

**Wave 2A COMPLETE (5/5 exported, audited across Modern/Classic/Original, independently math/fact-verified, visually inspected): `b01-rainwater_r8`, `b02-powerfactor_r2`, `b03-corrosion_r2`, `b04-inflation_r5`, `b05-memory_r5`. Cumulative release progress: `20/48` accepted with honest minor caveats (`5/5` Pilot + `10/10` Original Matrix + `5/21` remaining Benchmark; `0/48` strict unqualified 10/10), `28/48` remaining (Benchmark: 16, Metamorphic: 5, Holdout: 7).** `main` (`e6d789c`) and production remain untouched.

### General engine fixes committed & pushed on `cursor/quote-support-fixtures-1b4e`

1. **Milestone 49a (`50d43ef`) — `portal/pdf_engine/paragraph_repair.py`**: adds `sensitiv|parametric|efficiency analysis` to `_OWN_CASE` so quantitative sensitivity/parametric/efficiency sections keep `sourceMaterial = []` in `rewrite()` (preventing `attempt == 2` literature injection), plus qualitative interpretation guidance in `MEANING_REWRITE_PROMPT` (+1 regression test; `197/197` targeted pytest passed). Cleared `b01-rainwater` `4.3` repetition loop cleanly (`b01-rainwater_r8`: `20/20`, `0` findings).
2. **Milestone 49b (`01d0f82`) — `portal/pdf_engine/paragraph_repair.py` & `portal/pdf_engine/independent_review.py`**: extracts `_covered_tokens()`/`_restates_text()`, filters restated statements from `spare` during `attempt == 2` rebuild (clearing stale non-`must` `sourceMaterial` during `renew`), and downgrades model-emitted `repetition` findings in `0.*` / `_SUMMARY_SECTION` headings to `minor` (+2 regression tests; `138/138` targeted pytest passed). Cleared `b04-inflation` loop cleanly (`b04-inflation_r5`: `8/8`, `0` findings, **21/21 body pages in `88–95%`**).

- Expected pytest baseline after M49a–b: **`1,407`** (`1,404` M48 + `3` new tests in `tests/test_v16_diamond_fixes.py`; full suite to run at final release gate).
- Artifacts under `/tmp/srit-v15/wave2a/`: `b01-rainwater_r8` (12p, `20/20`, 0 findings), `b02-powerfactor_r2` (6p, `10/10`, 0 findings), `b03-corrosion_r2` (10p, `9/9`, 0 findings), `b04-inflation_r5` (10p, `8/8`, 0 findings), `b05-memory_r5` (8p, `10/10`, 0 findings). See `docs/live-verification-v15/scorecards-final.md` for SHA-256 prefixes, per-style fills, and honest caveats.
- Active key pool expanded to **`83+` unique Gemini keys** (all runs executed under `SRIT_ALLOW_PAID_PROVIDERS=0 SRIT_REQUIRE_CAPABLE_MODELS=1`).
- **Next:** Benchmark Wave 2B (`b06-microplastics_r3` and `b07-antibiotics` already running in background; then `b08-spring`, `b09-hashing`, `b10-photoelectric`).

## Milestone 48 — Wave 1B (5/5) complete, Original Matrix 10/10, cumulative 15/48 accepted w/ caveats, and M48a–e general fixes (2026-12-30 12:28 UTC)

**Wave 1B COMPLETE (5/5 exported, audited across Modern/Classic/Original, independently math/fact-verified, visually inspected): `bayes_r3`, `salt`, `dijkstra_r8`, `enzyme_r7`, `heat_r9`. Cumulative release progress: `15/48` accepted with honest minor caveats (`5/5` Pilot + `10/10` Original Matrix; `0/48` strict unqualified 10/10), `33/48` remaining (Benchmark: 21, Metamorphic: 5, Holdout: 7).** `main` (`e6d789c`) and production remain untouched.

### General engine fixes committed & pushed on `cursor/quote-support-fixtures-1b4e`

1. **Milestone 48a (`b50b408`) — `portal/pdf_engine/paragraph_repair.py`**: `MEANING_REWRITE_PROMPT` adds uncited textbook/`verifiedResults` reasoning rule under `sectionDuty` when no source statement supports it.
2. **Milestone 48b (`b7d4e62`) — `portal/pdf_engine/paragraph_repair.py`**: `MEANING_REWRITE_PROMPT` adds thin-`mustCite` anti-filler anchor guidance (`63/63` targeted pytest passed).
3. **Milestone 48c (`25fdc7b`) — `portal/pdf_engine/paragraph_repair.py`**: adds non-results `renew` guidance and gates `payload["verifiedResults"]`/`verifiedAssumptions`/`verifiedSensitivity` behind `_quant_renew_section` when every chunk block is `strategy=="renew"` (+1 regression test; `142/142` targeted pytest passed). Cleared FC-054 renewal repetition loops on `dijkstra_r8` and `enzyme_r7`.
4. **Milestone 48d (`8bf15ac`) — `portal/pdf_engine/independent_review.py`**: adds `_effective_planned_objectives(academic, analysis)` and wires into `review_sections()` `scope` and `plannedObjectives` (+1 regression test; `82/82` targeted pytest passed).
5. **Milestone 48e (`55cee16`) — `portal/pdf_engine/independent_review.py`**: adds `_has_parametric_sensitivity(analysis)` (distinguishing true parametric/`%` sensitivity sweeps from two-case comparison ratios such as `Qthick / Qbase`) and single-sentence trailing-clause stripping for `method` (`82/82` targeted pytest passed). Cleared `heat_r8` deadlock cleanly on `heat_r9` (`20/20`, `0` findings, `6/6` Modern in `88–95%`).

- Expected pytest baseline after M48a–e: **`1,404`** (`1,402` M47 + `2` new tests in `tests/test_v16_diamond_fixes.py`; full suite to run at final release gate).
- Artifacts under `/tmp/srit-v15/wave1b/`: `bayes_r3` (7p, `10/10`, 0 findings), `salt` (10p, `8/8`, 3 minor), `dijkstra_r8` (8p, `10/10`, 0 findings), `enzyme_r7` (9p, `10/10`, 0 findings), `heat_r9` (14p, `20/20`, 0 findings). See `docs/live-verification-v15/scorecards-final.md` for SHA-256 prefixes, per-style fills, and honest caveats.
- Active key pool: **`68` unique Gemini keys** discovered (`GEMINI_API_KEY`..`GEMINI_API_KEY_67`, with new keys serving `gemini-3-flash-preview` cleanly in `0.6–11 s` under `SRIT_ALLOW_PAID_PROVIDERS=0 SRIT_REQUIRE_CAPABLE_MODELS=1`).
- **Next:** Benchmark Wave 2A (`b01-rainwater`–`b05-memory`; `b01-rainwater_r2` already running after first run caught a `meter**3 / year` vs `m^3` dimensional mismatch on `tankSize`).

## Milestone 47 — Wave 1A (5/5) complete, cumulative 10/48 accepted w/ caveats, and M44–M46 general fixes (2026-12-30 10:10 UTC)

**Wave 1A COMPLETE (5/5 exported, audited across Modern/Classic/Original, independently math/fact-verified, visually inspected): `tidal_r2`, `truss_r3`, `lichen_r3`, `printing_r3`, `bloom_r6`. Cumulative release progress: `10/48` accepted with honest minor caveats (`0/48` strict unqualified 10/10), `38/48` remaining (Wave 1B: 5, Benchmark: 21, Metamorphic: 5, Holdout: 7).** `main` (`e6d789c`) and production remain untouched.

### General engine fixes committed & pushed on `cursor/quote-support-fixtures-1b4e`

1. **Milestone 44 (`b8b47e9`) — `portal/pdf_engine/planner.py`**: extracted shared comma-aware `_norm_tokens()` regex (`[-+]?\d+(?:,\d{3})*(?:\.\d+)?`, stripping commas on non-citation tokens) for both Case 1 and Case 2 inside `repair_length_async()`, and added `(do not exceed N words)` to Case 2 prompt (+1 regression test in `tests/test_v16_diamond_fixes.py`).
2. **Milestone 45 (`daa370c`) — `portal/pdf_engine/semantic_v9.py` & `portal/pdf_engine/paragraph_repair.py`**: `performance_claim_issues()` now preserves table row citations and verifies cited quantities against the trusted signed `researchLedger` when `provenance.py` strips redundant model-supplied `basis=="cited"` records; `MEANING_REWRITE_PROMPT` overrides `"Change as little as needed"` under `renew`/`rebuild`; `fresh_material()` filters out restated statements unless sole uncovered `must` fallback and sorts non-restating candidates first (+2 regression tests; `148/148` targeted pytest passed). Cleared `printing` repetition loop and `bloom` `15%` false semantic rejection on first live retry.
3. **Milestone 46 (`2df1981`) — `portal/pdf_engine/quality_gate.py`**: `audit_pdf_bytes()` strips planned code blocks *before* URL/email scrubbing so code literals (e.g., `"http://test.com"`) do not break stripping and expose Python `**` to prose markup checks (+1 regression test; `44/44` targeted pytest passed). Cleared `bloom_r5` false positive on `bloom_r6`.

- Expected pytest baseline after M44–M46: **`1,402`** (`1,398` M43 + `4` new tests in `tests/test_v16_diamond_fixes.py`; full suite to run at final release gate).
- Artifacts under `/tmp/srit-v15/wave1a/`: `tidal_r2` (12p, `20/20`, 0 findings), `truss_r3` (17p, `20/20`, 1 minor), `lichen_r3` (6p, `10/10`, 0 findings), `printing_r3` (10p, `8/8`, 1 minor), `bloom_r6` (6p, `10/10`, 1 minor). See `docs/live-verification-v15/scorecards-final.md` for SHA-256 prefixes, per-style fills, and honest caveats.
- Active daily pauses on `gemini-3-flash-preview` after `bloom_r6`: **`12/58`** (`46/58` fresh free-tier keys remaining; `SRIT_ALLOW_PAID_PROVIDERS=0 SRIT_REQUIRE_CAPABLE_MODELS=1`).
- **Next:** Wave 1B (`dijkstra`, `bayes`, `enzyme`, `salt`, `heat` from `docs/live-verification-v15/custom.json`).

## Milestone 43 — 5/5 pilot gate PASSED, post-reset model inventory, and 2 general engine fixes (2026-12-30 08:58 UTC)

**Pilot Gate PASSED: 5/5 pilot cases exported, audited across Modern/Classic/Original, independently verified, and accepted with honest minor caveats (`0/48` strict unqualified 10/10; `43/48` remaining cases ready for Wave 1A).** `main` (`e6d789c`) and production remain untouched. Base commit: `60ba1c34fde510c56db89c43a22b372bbe2593e5`.

### Post-reset model readiness (Packet 02: 1 minimal request per model on `GEMINI_API_KEY`, zero secrets)

| Model | Tier (`model_tiers.is_light`) | Status | Latency | Post-reset state |
| --- | --- | --- | ---: | --- |
| `gemini-3-flash-preview` | capable | `200` | 0.61 s | serving (served 52/52 succeeded calls in `run165c`) |
| `gemini-helium` | capable | TIMEOUT (>15 s probe) | 15.90 s | works under 55 s live timeout |
| `gemini-3.8-flash` | capable | TIMEOUT (>15 s probe) | 15.03 s | works under 55 s live timeout (used in `run165`) |
| `gemini-3.5-flash` | capable | TIMEOUT (>15 s probe) | 15.02 s | probe timeout |
| `gemini-2.5-flash` | capable | `404` | 0.06 s | unavailable (`no longer available to new users`) |
| `gemini-3.1-flash-lite` | light | `200` | 0.31 s | serving |
| `gemini-3.5-flash-lite` | light | `200` | 11.86 s | serving |

- Active daily pauses at `08:56 UTC`: **`ACTIVE PAUSES: {}`** (all 58 unique Gemini keys fresh post-reset; 0 keys configured for Groq, OpenAI, Claude, Grok, DeepSeek, Mistral, OpenRouter). Always run with `SRIT_ALLOW_PAID_PROVIDERS=0 SRIT_REQUIRE_CAPABLE_MODELS=1`.

### `h07-rc-beam` (`run165c`, 18p, ACI 318 Whitney stress block)

- `audit.py`: **0 findings (`FINDINGS: []`), 20/20 sections passed, 0 errors, 0 issues, 0 sparse pages, 0 unembedded fonts, 0 missing DOCX paragraphs.**
- Scores (Modern / Classic / Original): `9.5 / 9.5 / 9.5 / 9.0 / 9.5 / 9.5 / 9.5`.
- Body fill: Modern `91.40%–96.32%`, Classic `89.93%–96.89%`, Original `90.91%–97.49%` (`8/10` in 88–95%, `0` below 85% across all 3 styles).
- Independent ACI 318 check: `T=630,000 N`, `a=0.088235 m`, `c=a/β1=0.103806 m` (`c/d=0.2076 ≤ 0.375`, `ε_t=0.01145 ≥ 0.005`), `M_n=287,206 N·m`, `φM_n=258,485 N·m`, sensitivities `d+10%: +11.0%`, `As+10%: +8.9%`, `fc+10%: +0.9%` — exact match, zero double-counted safety factors.
- Pure flexure references (`[1]` Hibbeler, `[2]` Barros 2004, `[3]` Luévanos Rojas 2016, `[4]` Liu & Zon Gang Gu 2013); zero unperformed diagram checks; zero unlinked eqs in `1.4`/`1.5`; `≤`/`≥`/`φ`/`Luévanos` intact in PDF & DOCX (`<=`/`>=` absent); 54/54 rendered pages visually inspected.
- Honest minor caveats: units printed in `J`/`Pa` (dimensionally exact); ductility check prints `a/d=0.176 ≤ 0.375` instead of `c/d=0.208 ≤ 0.375`; `Table 1` under Abstract p.6 & `Table 2` overlaps; `Fig 3` legend `"Load"`/`"Relation"` & `"Mu = phi × Mn"` label; `[1]` omits edition/year/publisher & `[4]` `"Liu, Zon Gang Gu"` Crossref metadata.

### Milestone 43 general engine fixes (+2 regression tests in `tests/test_v16_diamond_fixes.py`)

1. **`portal/pdf_engine/independent_review.py` (`fit()`)**: defers pre-emptive `balance_pages()` until `rerender()` actually raises `SparseLayout` when `entailment` is active and no required closing limitation was dropped (eliminated all `page-balance` filler oscillation calls: 4 → 0 in `run164j` and `run165c`).
2. **`portal/pdf_engine/research_expansion.py` (`budget()`)**: raises quantitative long Mini-Project (`body_pages >= 8`) budget to `count = 5` and `words = min(1600, max(600, body_pages * 130))` so 16–24 page technical reports do not recycle 1–2 abstracts.

## Milestone 42 — 5/5 pilot exported, independent EC2 catch, and 5 general engine fixes (2026-12-30 07:20 UTC)

**Pilot status: 5/5 exported & audited across Modern, SRIT Classic, and SRIT Original; 4/5 accepted with honest minor caveats (`h01-base-isolation`, `b15-webster`, `b12-narayan`, `h03-green-revolution`); 1/5 (`h07-rc-beam`) held back pending ACI 318 re-export (`6.4 MB` checkpoint saved).** Remaining 43 release cases have **not** started yet. `main` (`e6d789c`) and production remain untouched. Base commit: `17fede2d23a0da7988591b4b07471ecec8811a80`.

### Full offline certification (all green on Milestone 42 code)

- `python -m unittest discover -v`: **164/164 OK** (69.84s)
- `python -m pytest -q --tb=short --disable-warnings -p no:cacheprovider tests/`: **1,396 passed, 63 subtests passed, 0 failed** (452.39s, 1 Starlette deprecation warning) — preserves all 1,391 Milestone 41 tests + **5** new regression tests in `tests/test_v16_diamond_fixes.py`
- Offline PDF/DOCX matrix (`scripts/verify_assignment_pdfs.py --cases all /tmp/srit-v15/offline-m42`): **14/14 passed** (Modern, SRIT Classic, SRIT Original; matching preview, download, and DOCX exports)
- Secret scan (`portal/`, `tests/`, `HANDOFF.md`, `docs/v15.1-traceability.md`, `docs/live-verification-v15/scorecards-final.md`): **0 real secret hits** (only regex redaction patterns, prefix mentions in docs, and synthetic test fixtures)

### 5-case controlled pilot summary (see `docs/live-verification-v15/scorecards-final.md`)

- **Accepted with honest minor caveats (4/5):**
  - `h01-base-isolation` (`run155`, 13p): `audit.py` `9.0–9.5`, `min=94.09%`, `below85=[]` (M/C/O), 0 errors, 0 missing DOCX paragraphs (`Öztürk` intact).
  - `b15-webster` (`run157`, 8p): `audit.py` `9.1–9.5`, `min=89.55%`, `in88–95%=6/6`, `below85=[]` (M/C/O), 0 errors, 0 missing DOCX paragraphs.
  - `b12-narayan` (`run159b`, 10p): `audit.py` `7.9–9.5` (num N/A), `min=90.46%`, `in88–95%=7/7`, `below85=[]` (M/C/O), 0 errors, 4 DOI-backed R.K. Narayan / *Malgudi Days* refs.
  - `h03-green-revolution` (`run161c`, 10p): `audit.py` `9.0–9.5` (num N/A), `min=90.74%`, `in88–95%=6/7`, `below85=[]` (M/C/O), 0 errors, 5 DOI-backed refs incl. Cambridge Univ. Press `Kumar 2025`.
- **Held back (1/5):**
  - `h07-rc-beam` (`run163b`, 18p): `audit.py` `9.0–9.5`, 0 errors, flexure refs & clean diagrams, `below85` = p.12 in Classic (`83.23%`) & Original (`81.89%`). Independent EC2 derivation caught double-counted `γc = 1.5` (`kFactor = M/(fcd·b·d²) = 0.16667` fed into `fck`-based `3.53` lever arm, inflating `As` from true EC2 `1292.4 mm²` to `1401.1 mm²`, `+8.4%`), plus 2 minor unlinked `σ=My/I` equations (p.11 `1.5 SDG`, p.14 `3.1`), `M=FL/4` on p.11 (`1.4 Applications`), and ASCII `<=`/`>=` in Table 3. Rebuilt cleanly onto ACI 318 Whitney stress block in `run164` (`0` hits for `kFactor`/`leverZ`/`3.53`); latest `6.4 MB` checkpoint saved at `/tmp/srit-v15/checkpoints/h07-rc-beam.json` (old `run163b` checkpoint backed up at `h07-rc-beam.run163b.bak.json`).

### Milestone 42 general engine fixes (no hardcoded topic exceptions)

1. **`portal/pdf_engine/analysis_validity.py` (`METHOD_PROMPT`)**: checks for double-counted partial safety, load, or code reduction factors (verified live in `run164`, which rebuilt `h07-rc-beam` onto ACI 318 Whitney stress block after catching an invalid `kConv` factor).
2. **`portal/pdf_engine/display_consistency.py` (`display_notation`)**: normalizes standalone ASCII `<=`/`>=` → `≤`/`≥` while leaving URLs, `<=>`, `=>`, and `code` blocks untouched.
3. **`portal/pdf_engine/planner.py` (`_NON_EQUATION_SECTION`, `_equation_norm_key`, `_should_emit_optional_equation`, `seen_display_eqs`)**: skips optional display equations in non-equation sections (`SDG`, `Applications`, `Need for the study`, `Advantages and limitations`, `Conclusion`, `References`, `Literature survey`) and suppresses duplicate display equations across pages (verified live in `run164d`: `1.4 Applications` equation finding cleared).
4. **`portal/pdf_engine/paragraph_repair.py` (`SUBSTANCE_PROMPT` & `_only_cites_abstract_or_summary`)**: allows dedicated results/performance/sensitivity sections to interpret `fixedBlocks` and develop points previewed in the abstract, and deterministically ignores `repetition` findings on body blocks that blame only abstract (`0.x`) or summary/conclusion blocks while preserving genuine body-vs-body repetitions (verified live in `run164f`: abstract-only repetition finding cleared).
5. **`portal/pdf_engine/paragraph_repair.py` (`rewrite` `renew` strategy)**: stops recycling exhausted `sourceMaterial` via `or local` when `fresh_material()` returns `[]` and no `must`/`keep` citation requires it.

### Quota & resume state (58 unique Gemini keys; 0 paid providers enabled)

- At `2026-12-30 07:07 UTC`: **`56/58` keys paused** on `gemini-3-flash-preview` until **`2026-12-30 08:00 UTC` (`13:30 IST`)**, **`6/58` paused** on `gemini-helium` (`52/58` fresh).
- Live commands always use `SRIT_ALLOW_PAID_PROVIDERS=0 SRIT_REQUIRE_CAPABLE_MODELS=1`.
- Next step: after `08:00 UTC` reset (or using `gemini-helium`), export `h07-rc-beam` from `/tmp/srit-v15/checkpoints/h07-rc-beam.json` (verifying ACI 318 math/refs/diagrams/DOCX/contact sheets), close the 5/5 pilot gate, and expand to the remaining 43 cases in waves.

## Milestone 41 — live multi-provider activation, root-cause fixes, and 5-case controlled pilot (2026-12-30 05:47 UTC)

**4/5 pilot cases exported & audited across all 3 styles (Modern, Classic, Original); 0/48 independently accepted without caveats yet (see honest per-case critiques below).** Remaining 43 cases have **not** started. `main` (`e6d789c`) and production remain untouched. Base commit: `e1b2b27e3c3243bf48ca81452f1a43d914b10dd7`.

### Full offline verification (all green on Milestone 41 code)

- `python -m unittest discover -v`: **164/164 OK** (57.3s)
- `python -m pytest -q --tb=short --disable-warnings -p no:cacheprovider tests/`: **1,391 passed, 63 subtests passed, 0 failed** (437.89s, 1 Starlette deprecation warning) — preserves all 1,382 Milestone 40 tests + **9** new tests in `tests/test_v16_diamond_fixes.py`
- Offline PDF/DOCX matrix (`scripts/verify_assignment_pdfs.py --cases all`): **14/14 passed** (Modern, SRIT Classic, SRIT Original; matching preview, download, and DOCX exports)
- Secret scan on modified files: **0 hits**

### Live provider capacity (never exposing key values)

- **58 unique Gemini keys** detected: `GEMINI_API_KEY` and `GEMINI_API_KEY_1` through `GEMINI_API_KEY_57` (0 keys configured for Groq, OpenAI, Claude, Grok, DeepSeek, Mistral, OpenRouter).
- Initial `key_inventory.py gemini-3-flash-preview` (at 26 keys): **26/26 HTTP 200** (0x 401/403/429/503).
- Current `daily-pauses.json` on `gemini-3-flash-preview`: **41/58 paused** until `2026-12-30 08:00 UTC` (`13:30 IST`), **17/58 fresh/active** right now.
- Observed: all free-tier Gemini keys returned HTTP 429 on `google_search` grounding; `gemini-2.5-flash` returned HTTP 404 (`"no longer available to new users"`).
- All live runs used `SRIT_ALLOW_PAID_PROVIDERS=0` and `SRIT_REQUIRE_CAPABLE_MODELS=1`.

### Live student tools (`scripts/verify_student_tools.py --live /tmp/srit-v15/student-tools-live`)

- **5/5 PASSED**: `authentication`, `notes`, `attendance`, `assistant`, `presentations` (~73s).
- **Assistant:** verified `0.5 * 4 * 3^2 = 18 J`, doubled speed → `72 J` (`4×`), and honestly declined to invent the next SRIT semester exam date (`contentType: "unconfirmed"`).
- **Tidal stream turbines deck:** clean of unsourced `10–15%` ranges and hyperbolic buzzwords (`"stabilizing cornerstone"`, `"unmatched predictability"`, etc.); closing speaker notes caveat daily cyclic intermittency. Minor note: Slide 2's `20 m @ 2.5 m/s` water vs `80 m @ 12 m/s` wind comparison is ~1:2.1 in raw ρD²v³ power; Slide 4 repeats part of Slide 2's conversion chain.
- **Printing press deck:** historically sound overall; minor nuance that Luther's 1522 translation was the New Testament (complete Bible 1534) and 1470 Sorbonne printers wording is slightly loose.

### Milestone 41 engine & runner fixes (general, no hardcoded topic exceptions)

- **`docs/live-verification-v15/runner/run.py` & `audit.py`**: OS-aware default paths via `SRIT_RUN_ROOT` / `SRIT_SECRET_FILE` (`0o600` secret creation, dynamic repo root) preserving Windows compatibility.
- **`portal/pdf_engine/independent_review.py`**: avoid assigning `uncited reference` findings to `Objective`/`Aim` or computed `_OWN_CASE` sections when normal body sections exist; keep `Benefits`/`Limitations` subsections eligible even under combined `Results & Benefits` chapters; route final-attempt `repetition` findings through `paragraph_repair.rewrite(..., strategy="renew")` instead of single-sentence deletion.
- **`portal/pdf_engine/paragraph_repair.py`**: refined `REWRITE_PROMPT` and `FIDELITY_PROMPT` guarantee rules (judge **only** repaired `Paragraph`, never raw `Sources` wording); guarded `_unfaithful()` against rejecting candidates whose `evidence` appears only in `Sources` and not in `Paragraph`; cleared `_ROLE_AIM` `sectionDuty` when `mustCite` is required; kept `Benefits`/`Limitations` `sourceMaterial` under combined chapters; instructed `renew` not to re-list already-stated numbers; clarified `SUBSTANCE_PROMPT` that brief prose framing `fixedBlocks` calculations/tables is legitimate academic framing; updated `_in_scope()` `offRole` check to allow combined `"Advantages and limitations"` headings.
- **`portal/gemini_router.py` & `portal/ai_provider.py`**: grounded-search HTTP 429 no longer consumes the model-switch budget (verified live walking all 6 active Gemini models); `_grounding_unavailable_until` only engages when the final fallback response is non-200.
- **`portal/pdf_engine/research.py`**: general possessive author/work anchor query & ranking in `broader_scholarly_sources()` (queries Crossref for `queries[:3]` and boosts/exempts anchor heading matches from context penalty even when OpenAlex returns 429). Verified live on `b12-narayan` — flipped from 10 s zero-source failure to 5 relevant R.K. Narayan / *Malgudi Days* Crossref sources.
- **`scripts/probe_providers.py`**: clean `TimeoutError` / `httpx.HTTPError` handling in `--live`.
- **`tests/test_v16_diamond_fixes.py`**: +9 regression tests covering every fix above.

### 5-case controlled pilot results (`/tmp/srit-v15/`)

| Case | Run ID | Status | Pages | `audit.py` (Modern/Classic/Original) | DOCX parity | Independent manual & visual review (honest caveats) |
| --- | --- | --- | ---: | --- | --- | --- |
| `h01-base-isolation` | `run155` | **Exported (200)** | 13 | 0 errors, 0 issues, 0 sparse, 0 unembedded (`9.0–9.5`) | 0 missing (`Öztürk` intact) | Exact math (`T_iso=3.1416 s`, `F_base=1,962,000 N`, `d_iso=0.981 m`; `+10.0%` `mTotal`, `-9.1%` `kIso`), 4 DOI refs, crisp visuals. Caveats: unhedged `"ensuring"` p.13; minor physics overstatement on stiffness degradation raising force transmission; `"superior story displacement"` phrasing; `Table 1` under Abstract p.6; `Fig 3` legend `"Relation"`. |
| `b15-webster` | `run157` | **Exported (200)** | 8 | 0 errors, 0 issues, 0 sparse, 0 unembedded (`9.1–9.5`) | 0 missing | Exact Webster math (`Y=0.55`, `C0=44.444 s`, `gTot=34.444 s`, `g1=18.788 s`, `g2=15.657 s`; `+7.5%`/`+7.1%`/`+5.9%`), clean `4. Objective`, 3 DOI refs (Xi'an figures properly attributed), crisp visuals (`Original` p.2 `Course details` intact, `Fig 3` exact). Caveats: abrupt trailing `[2]` sentence in `8. Challenges & Solutions`; `Fig 1` 2×2 grid; `"15.657 / s."` wrap p.6. |
| `b12-narayan` | `run159b` | **Exported (200)** | 10 | 0 errors, 0 issues, 0 sparse, 0 unembedded (`7.9–9.5`, num N/A) | 0 missing | 4 genuine DOI-backed R.K. Narayan / *Malgudi Days* refs, zero abstract-meta filler, crisp visuals. Caveats: thematic analysis without naming individual stories/characters (reflecting Crossref abstracts); `"pleasure and sadness"` / sacralization motifs recur p.3/5/7/8; `6.1` loosely paraphrases `[3]` (flagged minor by `audit.py`); p.9 synthetic seminar attachment placeholder (labeled); `[3]` `"Dr."` prefix. |
| `h03-green-revolution` | `run161c` | **Exported (200)** | 10 | 0 errors, 0 issues, 0 sparse, 0 unembedded (`9.0–9.5`, num N/A) | 0 missing | 5 DOI-backed refs incl. Cambridge Univ. Press `Kumar 2025`, zero era-mismatched stats, coherent narrative (*Famine 1975*, Gaud, CIMMYT/IRRI, *arhtiyas*), on-role `Advantages`/`Disadvantages`, crisp visuals. Caveats: secondary-abstract disclosure repeats p.4/5/8; p.5 `83%`/`22% GSDP [4]` omits year; p.9 labeled synthetic attachment; minor typos (`"expenses manifolds"`, `"develop development models"`). |
| `h07-rc-beam` | `run162b` | **HTTP 503** (`8.9 MB` ckpt) | — | Not exported | — | Cleared Eurocode 2 `leverZ` check, `2.3`, and `3.1` elastic-vs-ULS finding. **1 residual finding:** `Page 17, 4.3 Sensitivity and Performance Analysis` repetition of Heaviside/equilibrium points from `2.6`, `6.1`, `7.2`. |

### Saved checkpoints (`/tmp/srit-v15/checkpoints/`) & next steps

- Saved: `b12-narayan.json` (13M), `b15-webster.json` (4.6M), `h01-base-isolation.json` (2.7M), `h03-green-revolution.json` (18M), `h07-rc-beam.json` (8.9M).
- Do **not** overwrite `docs/live-verification-v15/checkpoints/` or `milestone39/checkpoints/`.
- Next: finish exporting `h07-rc-beam` (1 finding left, 17/58 keys active now; full reset at `2026-12-30 08:00 UTC` / `13:30 IST`), review the 5-case pilot decision gate, then run the remaining 43 cases in waves.

## Milestone 40 — multi-provider readiness, general root-cause fixes, and offline certification (2026-12-29 18:19 UTC)

**NOT ACCEPTED (0/48 live cases).** No live generation is running. Nothing has been merged or deployed, and `main` (`e6d789c`) and production remain untouched. Base commit: `00a460bdd9f78ede167dcc6a59c37cb1d6bfcac9`.

### Offline verification (all green on final code)

- `python -m unittest discover -v`: **164/164 OK** (55.9s)
- `python -m pytest -q --tb=short --disable-warnings -p no:cacheprovider tests/`: **1,382 passed, 63 subtests passed, 0 failed** (420.05s, 1 Starlette deprecation warning) — preserves all 1,366 baseline tests + 16 new tests (`tests/test_multi_provider_adapters.py`, `tests/test_v16_diamond_fixes.py`)
- Frontend JS syntax check (`static/tools/*.js`): **PASS** (0.5s)
- Frontend tests (`assignment_preview`, `draft_recovery`, `notes_assistant_ui`): **11/11 PASS** (6.3s)
- Offline PDF/DOCX matrix (`scripts/verify_assignment_pdfs.py --cases all`): **14/14 passed** (Modern, SRIT Classic, SRIT Original; matching preview, download, and DOCX exports)
- Offline student tools (`scripts/verify_student_tools.py`): **authentication, notes, attendance passed**
- Visual sheet inspection: inspected `orders-modern-2.jpg` (Mini Project), `policy-classic-1.jpg` (Case Study), and `archive-original-1.jpg` (Seminar) — clean typography, balanced vertical fill, sharp ER/MDP/comparison/flow diagrams, zero clipping, `Course details` heading intact
- Secret scan across 1,837 tracked/new text and `.gz` files: **0 unexpected secret hits**

### Checkpoints and signing secret

- Read-only audit across all **16/16** `docs/live-verification-v15/checkpoints/*.json.gz` and **5/5** `docs/live-verification-v15/milestone39/checkpoints/*.json.gz`: all 21 decompress cleanly and pass SHA-256 checksums (`badChecksums=0`).
- Original signing secret (`PORTAL_SESSION_SECRET`, `ADMIN_SECRET`, `/cursor/stores/user/srit-v15/verification-session-secret`) is **absent on this VM**. Signature verification was **not** weakened and no checkpoint was overwritten or re-signed.

### Multi-provider readiness (`portal/providers.py`, `scripts/probe_providers.py`)

All 8 adapters are implemented through one extensible interface with dynamic numbered key discovery, deduplication, owner-only variable-name reporting, secret redaction (`sk-ant-`, `xai-`, `gsk_`, `sk-or-v1-`), process-level call/token budget guards (`SRIT_MAX_PROVIDER_CALLS`, `SRIT_MAX_PROVIDER_TOKENS`), strict capable-model routing, 429 key rotation, and paid-provider opt-in gating (`SRIT_ALLOW_PAID_PROVIDERS=1` required for new paid providers; `=0` disables all paid fallback; legacy `openai` backup preserved when unset).

| Provider | Protocol | Adapter | Live keys on this VM | Paid | Auto-authorized |
| --- | --- | --- | ---: | --- | --- |
| `gemini` | Gemini REST / router | Verified (unit) | 0 | No | Yes |
| `groq` | OpenAI-compatible | Verified (unit) | 0 | No | Yes |
| `openai` | OpenAI-compatible | Verified (unit) | 0 | Yes | Legacy backup unless `=0` |
| `claude` | Anthropic Messages | Verified (unit) | 0 | Yes | Requires `SRIT_ALLOW_PAID_PROVIDERS=1` |
| `grok` | OpenAI-compatible | Verified (unit) | 0 | Yes | Requires `SRIT_ALLOW_PAID_PROVIDERS=1` |
| `deepseek` | OpenAI-compatible | Verified (unit) | 0 | Yes | Requires `SRIT_ALLOW_PAID_PROVIDERS=1` |
| `mistral` | OpenAI-compatible | Verified (unit) | 0 | Yes | Requires `SRIT_ALLOW_PAID_PROVIDERS=1` |
| `openrouter` | OpenAI-compatible | Verified (unit) | 0 | Yes (unless `:free`) | Free models yes; paid requires `=1` |

### General Phase 3 & Phase 8 root-cause fixes (tested on unrelated subjects)

- **`research_expansion.py`**: added central-principle weighting in `rank(..., central=central)`, broader `centralQuery` search trigger when core-on-central sources are insufficient for technical reports, and interpretive/literary primary-work query guidance in `PLAN_PROMPT`.
- **`diagram_semantics.py`**: extended `unperformed_check()` to inspect `architecture` node/edge labels and non-limitation `compare` sides (preserving generic check labels and `Model Limitations` exclusions), and added `contradicted_compare_points()`.
- **`analysis_validity.py` & `analysis_chain.py`**: added applicability-limit & optimization-objective guidance in `METHOD_PROMPT`, deterministic `coupled_sensitivity_inputs()` (automatically excluded in `with_sensitivity()`), `tautological_check()`, and uncomputed baseline-comparison detection in `unperformed_bound_check()`.
- **`substance_audit.py`**: added intra-section repetition, incoherent contrast transitions (`Conversely,` / `In contrast,`), repeated abstract-availability meta-filler, Results-vs-Benefits vocabulary overlap, repeated verbatim input dumps, and official-statistics era-mismatch detection.
- **`portal/claim_checks.py`**: extended `_RANGE` to catch `"between X% and Y%"` unsupported percentage ranges and `_ABSOLUTE` to catch hyperbolic presentation overstatements (`"unmatched predictability"`, `"stabilizing cornerstone"`, `"non-stochastic"`, `"unparalleled reliability"`, `"transformative breakthrough"`, `"guaranteed baseload"`).
- **`docs/live-verification-v15/runner/regression.py`**: scrubs all 8 provider key families during offline regression runs.

### Remaining blockers & exact resume steps

1. **Signing secret:** Restore the original `verification-session-secret` (`PORTAL_SESSION_SECRET`) before resuming the 12 older checkpoints whose signatures failed without it.
2. **Live capacity:** This VM has **0** configured AI API keys; Gemini daily quota reset was last reported as `2026-12-30 08:00 UTC` (`13:30 IST`).
3. **Resume from `run145` once credentials are provided:**
   - Run `python scripts/probe_providers.py --live` to verify minimal authorized capacity without exposing key values.
   - Resume the 5-case controlled pilot starting with `b15-webster`, then re-run `h07-rc-beam`, `h01-base-isolation`, `h03-green-revolution`, and `b12-narayan` with independent review before starting the remaining 43 cases.
   - Acceptance remains **0/48** until live exports pass independent factual, numerical, citation, technical, visual, and document-integrity reviews.

## Milestone 39 — recovery pilot on capable models (2026-12-29 16:40 UTC)

**NOT ACCEPTED (0/48).** No live work is running. Nothing has been merged or deployed, and `main` and the production configuration are unchanged. The requirement matrix is `docs/v15.1-traceability.md`.

### Commit and checks

- Application head `96726c0`. Commits since `5db2b94`: `b735907`, `cb5766d`, `32555f8`, `4e0b911`, `6d0ce23`, `971f7e4`, `1337690`, `56d467a`, `1056386`, `ac70119`, `62fb403`, `493c737`, `cb6b4d6`, `96726c0`.
- Offline regression on `96726c0` (`regression42/`): unittest 164 OK, pytest 1366 passed and 63 subtests, frontend 11/11, offline PDF/DOCX 14/14, offline student tools passed.
- CI: see pull request #3.
- Keys: 22 unique, `GEMINI_API_KEY` and `GEMINI_API_KEY_1` through `GEMINI_API_KEY_21`. 16 had `gemini-3-flash-preview` capacity at 15:15 UTC.
- Restored checkpoints: only b15, h01, h03 and h07 carry valid signatures. The other 12 were signed with a different secret (`milestone39/checkpoint-restore.json`).
- Live student tools on `96726c0`: 5/5. The assistant gave 18 J and 72 J, called the relation quadratic and declined to invent an exam date. The printing deck is mostly sound, though its notes tie Strasbourg's press to the 1462 sack of Mainz. The tidal deck has an unsourced 10–15% learning rate and calls tidal turbines "a stabilizing cornerstone".

### Acceptance

| Set | Attempted | Exported | Accepted | Not attempted |
| --- | --- | --- | --- | --- |
| Ten-case matrix | 0 | 0 | 0/10 | 10 |
| Benchmark | 2 | 0 | 0/23 | 21 |
| Metamorphic | 0 | 0 | 0/5 | 5 |
| Holdout | 3 | 3 | 0/10 | 7 |
| **Total** | **5** | **3** | **0/48** | **43** |

12 attempts, 3 exports, 0 accepted. First attempts: 1 of 5 exported (h01), 0 of 5 accepted. Details are in `scorecards-final.md` and `execution-ledger.md`. The substance audit flags 35 of 48 earlier exports and none is reused (`milestone39/earlier-exports-reaudit.json`).

### What changed

- `portal/model_tiers.py` sends writing, repair and review to capable models and records usage by stage. `SRIT_REQUIRE_CAPABLE_MODELS=1` forbids fallback to light models; `run.py` sets it.
- `entailment.py` judges citations by meaning and carries signed verdicts for later audits.
- `paragraph_repair.py` adds a whole-report substance review, section duties and a change of strategy after repeated failure. Open defects now survive a resumed review.
- `research_expansion.py` and `background_sources.py` add open textbooks, a broader second search and screening against the central principle.
- `analysis_chain.py` computes sensitivity; `analysis_validity.py` checks the model against the declared method and drops coupled inputs.
- `diagram_semantics.py` and `substance_audit.py` check diagrams and lower scores for content flaws.
- New behaviour applies only to contracts with `entailment` (research expansion 4). No threshold was lowered.

### Open defects and blockers

1. **Capacity.** `gemini-3-flash-preview` and `gemini-helium` are daily-limited on all 22 keys until **08:00 UTC on 30 Dec 2026**. `gemini-3.5-flash` and `gemini-3.8-flash` succeeded 31 times in 153 calls. A fresh attempt used 24–91 successful calls. At this rate the roughly 880 daily calls on the two working models cover about ten cases, so the full gate needs several quota days or paid capacity.
2. **Thin evidence.** Nearly every source is an abstract, and no open textbook was admitted. Fixed-length sections then fill with repetition or with remarks about the missing evidence. The next step is to size sections to the evidence retrieved and to find a dependable full-text and textbook supply.
3. **Lenient, inconsistent review.** The same capable models pass defects they flagged earlier. Uncited claims and misplaced but faithful citations are not caught.
4. **Crowded mini-project pages.** Four fixed sections share one page with the calculation in a 13-page report.
5. **Model validity.** Nothing requires the applicability limit of a method, such as the ductility limit behind φ = 0.9. h01 was budgeted as qualitative research.
6. The engine exports pages between its hard floor and 85%.
7. Fixes from `62fb403` onward, and the central-principle screen on h07, have no completed live run.
8. h01, h03 and h07 have shaped development, so a claim about unseen topics needs fresh holdout cases.

### Resume

Follow the restore steps in the milestone 38 section below, then overlay the newer checkpoints:

```powershell
python -c "import gzip, pathlib; [(pathlib.Path(r'C:\tmp\srit-v15\checkpoints') / p.stem).write_bytes(gzip.open(p).read()) for p in pathlib.Path('docs/live-verification-v15/milestone39/checkpoints').glob('*.json.gz')]"
```

After 08:00 UTC, start at run145:

1. Resume `b15-webster` as it is, to confirm the chart fix.
2. Move the h07, h01, h03 and b12 checkpoints aside so research and writing run again. `runner/keep_plan.py` keeps research and plan when only the body should change.
3. Audit with `runner/audit.py` and expand only if the pilot is accepted.

```powershell
New-Item -ItemType Directory -Force C:\tmp\srit-v15\run145 | Out-Null
Copy-Item C:\tmp\srit-v15\custom.json C:\tmp\srit-v15\run145\custom.json
python -u C:\tmp\srit-v15\run.py C:\agent\repos\Srit-attendance- C:\tmp\srit-v15\run145 b15-webster
```

## Milestone 38 — stopped until a fresh environment has the new Gemini keys (2026-12-29 15:05 UTC)

No live work is running and none was started. Nothing has been merged or deployed. **The release is not accepted (0/48).**

- At 15:05 UTC the old VM still discovered 13 unique nonempty keys: `GEMINI_API_KEY` and `GEMINI_API_KEY_1` through `GEMINI_API_KEY_12`. The user has added up to 21 credentials, which this VM cannot see.
- Code head `4b05a5b`; evidence in `c9b5748`. CI run 52542511766 on `c9b5748` passed Ubuntu tests, Windows tests and `reports`.
- All 16 checkpoints in `docs/live-verification-v15/checkpoints/` match the VM copies byte for byte. None was changed. Older backups (`h03.run121.json`, `h03.run130.json`, `h07.run124.json`, `h07.run127.json` and earlier) stay only on the old VM.
- The signing secret is in the user's personal store at `/cursor/stores/user/srit-v15/verification-session-secret`.

### Restore on a fresh Windows VM

The runner scripts expect `C:\tmp\srit-v15` and `C:\agent\repos\Srit-attendance-`.

1. Check out `cursor/quote-support-fixtures-1b4e` (pull request #3) and keep working on that branch. Install `requirements.txt` if needed.
2. Count unique nonempty keys with `portal.ai_provider.provider_key_sources("gemini")`. Report only the count and variable names.
3. Restore the secret, runner and checkpoints. Copy the secret first, because `run.py` otherwise creates a new one. Never overwrite an existing checkpoint.

```powershell
$env:PYTHONIOENCODING = 'utf-8'
$ev = 'docs\live-verification-v15'
New-Item -ItemType Directory -Force C:\cursor\stores\self\srit-v15, C:\tmp\srit-v15\checkpoints | Out-Null
$secret = 'C:\cursor\stores\self\srit-v15\verification-session-secret'
if (-not (Test-Path $secret)) { Copy-Item C:\cursor\stores\user\srit-v15\verification-session-secret $secret }
Copy-Item "$ev\runner\*.py" C:\tmp\srit-v15\
Copy-Item "$ev\benchmark\custom.json" C:\tmp\srit-v15\custom.json
python -c "import gzip, pathlib; [(o.open('xb').write(gzip.open(p).read())) for p in pathlib.Path('docs/live-verification-v15/checkpoints').glob('*.json.gz') for o in [pathlib.Path(r'C:\tmp\srit-v15\checkpoints') / p.stem] if not o.exists()]"
```

If the personal-store secret is unavailable, stop and report it. `run.py` ignores that file when `PORTAL_SESSION_SECRET` or `ADMIN_SECRET` is set in the environment; neither was set on the old VM.

### Next work, in order

1. Check capacity with minimal requests: `python docs\live-verification-v15\runner\key_inventory.py gemini-3-flash-preview`. The original 13 keys are exhausted on that model until 08:00 UTC on 30 Dec 2026. Keys in one Google project share quota.
2. Route substantive generation, repair and review to stronger models. Use lighter models only for tasks they handle reliably. Respect project and model quotas.
3. Fix the root causes of academic distortion, weak research, contradictory diagrams, repetition and inaccurate scorecards.
4. Prove the pipeline on a small, diverse pilot, starting at run133. `run.py` overwrites the working checkpoint and `pack_checkpoints.py` overwrites the committed one. Back up `C:\tmp\srit-v15\checkpoints` before the first run and store new checkpoints in a separate folder in the repository. The saved h03, h07 and b15 drafts predate the latest fixes.

```powershell
Copy-Item C:\tmp\srit-v15\checkpoints C:\tmp\srit-v15\checkpoints-restored -Recurse
New-Item -ItemType Directory -Force C:\tmp\srit-v15\run133 | Out-Null
Copy-Item C:\tmp\srit-v15\custom.json C:\tmp\srit-v15\run133\custom.json
python -u C:\tmp\srit-v15\run.py C:\agent\repos\Srit-attendance- C:\tmp\srit-v15\run133 h03-green-revolution
```

5. Only after the pilot succeeds, complete every Diamond Elite requirement across all 48 cases. See `docs/v15.1-traceability.md`.

No merge or deployment.

## Milestone 38 (continued) — expanded research and whole-paragraph repair (2026-12-29)

No live generation is running. Nothing has been merged or deployed, and `main` is untouched. **The release is not accepted.** The requirement-by-requirement record is `docs/v15.1-traceability.md`.

### Commit and checks

- Application head `4b05a5b`. Commits in this continuation: `ca1397d`, `43f8112`, `7db8159`, `bcbb5de`, `95c59c7`, `75667ba`, `3036798`, `a3384c6`, `3852c8f`, `7ef28d8`, `4b05a5b`.
- Offline regression: on `4b05a5b` (`regression41/`): unittest 164 OK, pytest 1215 passed and 63 subtests, frontend 11/11, offline PDF/DOCX 14/14, offline student tools passed.
- CI was green on `ca1397d`. See pull request #3 for CI on the final commit.
- Live student tools on `3852c8f` (06:20–06:22): 5/5. The assistant answered 18 J and 72 J and declined to invent an exam date. Both decks exported. The tidal deck overstates some points ("non-stochastic", "unmatched predictability"). Later commits touch only report repair.
- Keys: the same 13, all valid at 13:06 UTC. No additional keys were visible on this VM.

### Acceptance

| Set | Audited | Accepted | Not accepted | Not re-verified |
| --- | --- | --- | --- | --- |
| Ten-case matrix | 0 | 0/10 | 0 | 10 |
| Benchmark | 2 | 0/23 | b15, b12 | 21 |
| Metamorphic | 0 | 0/5 | 0 | 5 |
| Holdout | 3 | 0/10 | h01, h03, h07 | 7 |
| **Total** | **5** | **0/48** | **5** | **43** |

First attempts in this continuation: 0/1 benchmark and 0/3 holdout. Of 13 attempts, 5 exported and none was accepted.

The earlier h01 acceptance is withdrawn. The current checks flag four copied sentences and an assured-safety claim in run116, and the repaired run123 is worse. The current checks find 358 blocking findings in 47 of 48 earlier exports (`milestone38/earlier-exports-scan-4b05a5b.json`). The one clean export, b12 (run46), was read in full and rejected: its sources are a breast-cancer narrative and a general theory chapter, it names no story, and it treats the Talkative Man's first-person stories as third-person narration. No earlier export can be reused.

### Cases

- **h01** (run123, 13 pages): calculations correct; distorted and empty literature sentences, repetition. See `scorecards-final.md`.
- **b15** (run129, 8 pages, fill ≥ 88.9%): Benefits fixed. Objective has no aim, results precede Methodology, false feedback loop, weak citations, repetition.
- **h03** (run130, 10 pages): official figures correct. Page 4 below 85% in two styles, padded uncited prose, overstatement. run132, with better sources, failed to fit page 5. Its draft (`milestone38/h03-run132-draft.txt`) reverses a transition and contradicts 44.8% withdrawals with "far outpace natural replenishment".
- **h07** (run131, no export): the rebuilt model is sound (T = 630 kN, a = 0.0824 m, Mn = 289.1 kN·m). The unreviewed draft (`milestone38/h07-run131-draft.txt`) has 20 blocking findings and relies on three narrow abstracts.

### What changed

- `research_expansion.py` plans several queries, screens relevance and credibility, adds open full-text excerpts from allowlisted hosts and World Bank statistics, and rebuilds old drafts whose sources fail screening.
- `paragraph_repair.py` checks copying, dangling references, section roles and coherence, spreads evidence across sections, and rewrites affected paragraphs whole with a fidelity check.
- `analysis_validity.py` rejects misleading calculations and implausible assumed inputs, and re-examines objections that restate the same formula.
- Also fixed: full text unreachable behind proxy DNS, unsupported unitless table values, surname and "n.d." citations, sentences split at "et al.", exact figures stripped because the writer omitted the citation, calculations placed before Methodology, and repeated failed balance attempts.
- Tests: `tests/test_v15_paragraph_repair.py`, `tests/test_v15_research_expansion.py`. No threshold was lowered.

### Open defects and blockers

1. **Capable model capacity is exhausted.** `gemini-3-flash-preview` is daily-limited on all 13 keys until **08:00 UTC on 30 Dec 2026**. Other flash models mostly returned 503 or timed out. Flash-lite capacity remains, but 84% of successful calls went to flash-lite and every export was rejected. More runs on it were unlikely to help, so live generation stopped.
2. **Repairs distort meaning.** Lexical support and the fidelity check, when served by flash-lite, pass reversed or empty sentences. Uncited filler and repetition persist.
3. **Thin evidence for textbook topics.** For h07 the retrieved literature is mostly specialised variants.
4. **Diagram semantics.** Nothing rejects a feedback loop that contradicts the method.
5. The fixes in `a3384c6`–`4b05a5b` have not been exercised live.
6. h01, h03 and h07 have shaped development. A claim about unseen topics needs fresh holdout cases.

### Checkpoints and resume

`C:\tmp\srit-v15\checkpoints\` holds the latest checkpoints, also committed for h01, h03, b15 and h07. Backups: `h03.run121.json`, `h03.run130.json`, `h07.run124.json`, `h07.run127.json` in `C:\tmp\srit-v15`. The signing secret is unchanged.

After 08:00 UTC, or once new keys are available to the VM:

1. Check out the latest `cursor/quote-support-fixtures-1b4e` and validate the keys without printing them.
2. The saved h03, h07 and b15 drafts were written before the latest fixes. Move each checkpoint aside as a backup so that the body is generated again.
3. Start at run133 with `h03-green-revolution`, then b15, h07 and h01. Continue to other cases only if these are accepted.

```powershell
New-Item -ItemType Directory -Force C:\tmp\srit-v15\run133 | Out-Null
Copy-Item C:\tmp\srit-v15\run132\custom.json C:\tmp\srit-v15\run133\custom.json
python -u C:\tmp\srit-v15\run.py C:\agent\repos\Srit-attendance- C:\tmp\srit-v15\run133 h03-green-revolution
```

## Milestone 38 — facts repaired before page balance; h03 blocked on thin evidence (2026-12-29)

Live calls are stopped. No generator is running. Nothing has been merged or deployed, and `main` is untouched. **The release is not accepted.**

### Latest commit and checks

- Application and test head: `8b27ed7` on `cursor/quote-support-fixtures-1b4e`. Commits since milestone 37: `8fcbe1d`, `1487b85`, `1ab8fec`, `0ef26f7`, `d0a9792`, `c2b5045`, `8b27ed7`.
- Full offline regression on `8b27ed7` (`docs/live-verification-v15/regression38/`): unittest 164 OK, pytest 1130 passed and 63 subtests passed, frontend syntax, frontend tests 11/11, offline PDF/DOCX matrix 14/14, offline student tools. All exit 0.
- CI on `8b27ed7` (run 52521159876): Windows and Ubuntu tests each 1130 passed and 63 subtests passed; `reports` succeeded.
- Live student tools (`scripts/verify_student_tools.py --live`, 04:10–04:13): 5/5 passed. Results replaced `docs/live-verification-v15/student-tools-live/`.
- Secret scan: 1,876 files under `docs/` and every tracked text file, 14 secret values, no hits.
- Pull request #2 remains open at `c21240b`, where 5 tests fail. Pull request #3 remains open.

### Fresh acceptance counts

An output with an open major defect is not accepted. Only exports produced and audited in this milestone count.

| Set | Audited fresh | Accepted | Not accepted | Not re-verified |
| --- | --- | --- | --- | --- |
| Ten-case matrix | 0 | 0 | — | 10 |
| Benchmark | 1 | 0 | b15 | 22 |
| Metamorphic | 0 | 0 | — | 5 |
| Holdout | 3 | 1 (h01) | h03, h07 | 7 |
| **Total** | **4** | **1** | **3** | **44** |

The earlier 46/48 is not a current result. Applying the current deterministic checks to the 38 earlier exports in `scorecards-final.md` finds 262 blocking findings in 37 of them; only b12 is clear (`milestone38/earlier-exports-scan.json`). 232 are cited sentences that the cited passage does not establish. In b02 and h02 most of these are genuine loose citations; some, such as the m03 direction finding, are false positives. The scan is a screen and has not been adjudicated case by case.

### Results by case

| Case | Latest result | Accepted |
| --- | --- | --- |
| h03 | run117 on `d0a9792` failed review with 3 major findings, down from 19. No export. | No, blocked |
| h01 | run116 on `d0a9792`, 13 pages in three styles. | Yes, with minors |
| b15 | run119 on `c2b5045`, 8 pages in three styles. | No |
| h07 | run120 on `8b27ed7`, 18 pages in three styles. | No |
| b02, h02 | Offline re-render of the saved plans. Original page 2 layout passes. | Layout only |

The h01 and b15 exports have no blocking finding under the checks on `8b27ed7`. `audit.json` in run116, run119 and run120 shows no audit errors, no unembedded fonts and matching DOCX text.

**h03.** run111 resumed 2185 checkpoints from the run110 file. Four attempts followed (run111, run112, run114, run117). In the saved draft (`milestone38/h03-draft-audit.json`):

- The unsupported statistics are gone, including the 4–7× Malwa cancer figure. None of the 19 earlier findings remains.
- The method is interpretive only. The proposed field-monitoring protocol and its seven protocol sentences are gone.
- All five references are cited and keep their DOIs. "Citation 3" prose is gone.
- Intermediate renders in run117 have 10 pages (9 plus the exhibit) and print "Department of History". The Original cover prints that department twice. These renders are not an accepted export.

The three remaining findings all concern source [5], a paper on root architecture for a "second Green Revolution", which now fills the summary, the Objectives page and the conclusion. My own reading also found repeated sentences on debt, monoculture and the same historical actors, disadvantages listed under Advantages, "genetic modification" for conventional breeding, and "soil salinisation" in the conclusion without support in the body.

**h01.** Closed: Civil Engineering cover; units table m, Vb, T, kEff with no duplicates; legend "Flow"; damping is stated as outside the model; [3] is cited; body fill 90.6–97.6%. T = 2π√(5×10⁶/1.25×10⁷) = 3.974 s, Vb = 5.886 MN and ratio 0.12 are correct, and the abstract says T and Vb are independent. Minors: "viscous damping" for lead rubber bearings; "these examined codes" has no antecedent; "storeys shear"; the conclusion repeats source [3]'s unqualified claim that isolation increases storey drift and turns its "usually" into "Designers must verify"; "prevents major structural damage"; the code-differences sentence appears three times; the ratio step is tautological; "Flow" is a weak legend for a structural stack.

**b15.** C0 = 44.444 s, g1 = 18.788 s, g2 = 15.657 s are correct. The 21.8% delay reduction is now attributed to the cited four-phase simulation, and a limitation statement was restored (depth 7.2 → 8.0). Open major: section 7.2 Benefits contains only two sentences about traffic counts and states no benefit. Also: "To mitigate the issues" and "A secondary challenge" follow a deleted first challenge; "These plans must rely on the sampling interval of counts" is unrelated to its paragraph; Modern page 6 is 83.9% (Classic 91.7, Original 91.4). Page 7 (82.1–84.0%) is the exempt final body page.

**h07.** M = 50 kN·m, I = 0.003125 m⁴, σ = 4000 kPa are correct. Blast material left the conclusion, the sensitivity heading was renamed, and fill is 89.6–97.1%. Open majors: sections 2.1 and 2.3 copy abstract sentences verbatim, including their errors; section 2.2 opens "By addressing these gaps" after the gaps were deleted; the conclusion says "the investigation confirmed that structural performance is highly sensitive to total depth variations" and the abstract table lists "Parametric Scaling", although one case was calculated. Minors: 50 MPa allowable stress, "uncracked transformed section", "I = b times h to the power of 3". Most of run120's calls were served by `gemini-3.1-flash-lite`.

**b02 and h02.** Their checkpoints were signed with an earlier secret, so a live run would rebuild them. The saved plans were re-rendered offline (`milestone38/b02-h02-rerender.json`). All six renders pass the strict audit and show "Course details". Original page 2: b02 89.45% (was 83.3), h02 85.2% (was 79.0). The current checks flag 3 cited sentences in b02 and 9 in h02, so their content is not re-accepted.

### What changed

Each change has a regression test on another subject in `tests/test_v15_grounded_repair.py`, `tests/test_v15_claim_scope.py` or `tests/test_v15_effect_claims.py`. No threshold was lowered and no topic answer is hard-coded.

- **Repair and layout are separate.** Repair used to correct facts and keep page length in one rewrite, and a layout failure discarded the correction. Facts are now corrected first. Lost length is then restored by appending checked sentences. A corrected draft survives a layout failure, and an accepted correction is kept for the next run.
- **Failing material is not regenerated.** Withdrawn sentences are remembered across runs, rejected figures are removed from the passages offered to repair, new repair sentences that would fail again are dropped, and the last attempt withdraws flagged sentences. A source withdrawn repeatedly is not used to fill space.
- **Balance content.** Summaries, objectives, conclusions and reports with a verified analysis are balanced by reasoning about their own content. If a correction removes the only limitation statement, one is developed again.
- **Method.** Humanities courses keep historical topics interpretive, and saved experimental framing is removed in place.
- **Claims.** Every cited sentence needs support in its passage. Also flagged: sensitivity claims without a varied case, a period compared with a frequency, assured freedom from damage, a study's percentage applied to this report's case, and cited statements of the report's own aims. Official shares written with "%" are now caught.
- Saved diagrams are redrawn after an engine change, which also pruned stale entries from checkpoints. Humanities verification cases get their own department, and the harness carries a checkpoint across that change.

### Blockers

1. **h03 needs more evidence.** Its five sources are abstracts. Source [3] is a Zenodo compilation whose statistics cannot be used, [4] is mostly statistics, and [5] is peripheral. The usable material cannot fill about 2,000 words, so each repair repeats or imports off-topic text. Fixing this requires retrieving more on-topic sources, including an official statistical source, and regenerating the plan and body. That restarts completed stages, which this continuation was told not to do. **Decision needed:** allow a fresh h03 generation with broader retrieval.
2. **Sentence-level repair degrades coherence.** Deleting single sentences leaves dangling references, and the lexical support check rewards copying source wording. b15 and h07 show both. The next general fix should rewrite an affected paragraph as a whole under the same support checks, reject verbatim copying, and check that a section answers its heading.
3. **Re-verifying the other 44 cases exceeds the available quota.** Runs 111–120 made 308 calls for four cases. `gemini-3-flash-preview` served 211 of about 260 daily requests (20 per project, 13 keys), and two keys reached their daily limit in run119. The reset is 08:00 UTC. Other models often returned 503 or timed out. Most earlier checkpoints predate the current secret and would rebuild.

### Checkpoints

- `C:\tmp\srit-v15\checkpoints\`. h03 is 20,532,334 bytes, written 04:23:41 by run117. It is smaller than the run110 file because stale diagram entries were pruned.
- Backups: `h03-green-revolution.run110.json`, `b15-webster.run118.json`, `C:\tmp\srit-v15\checkpoints-before-m38\`.
- `docs/live-verification-v15/checkpoints/` now holds the current h01, h03, b15 and h07 checkpoints.
- The signing secret is unchanged at `C:\cursor\stores\self\srit-v15\verification-session-secret` and `C:\cursor\stores\user\srit-v15\verification-session-secret`.

### Resume

Do not merge or deploy. Do not retry h03 on the same evidence.

1. `git fetch origin cursor/quote-support-fixtures-1b4e` and check out that branch. Restore the signing secret if it is missing, without printing it.
2. Get the user's decision on regenerating h03, and address blocker 2 before spending more quota.
3. After the 08:00 UTC reset, start at run121:

```powershell
New-Item -ItemType Directory -Force C:\tmp\srit-v15\run121 | Out-Null
Copy-Item C:\tmp\srit-v15\run120\custom.json C:\tmp\srit-v15\run121\custom.json
python -u C:\tmp\srit-v15\run.py C:\agent\repos\Srit-attendance- C:\tmp\srit-v15\run121 <case>
```

## Milestone 37 — paused at a safe checkpoint (2026-12-28 late evening)

Work is paused. The live request that was already running, h03 run110, finished at 22:52:39 and failed. No later retry was started. No Python generator is running. Nothing has been merged or deployed, and `main` is untouched. The release is not accepted.

### Latest commit

- Application and test head before this handoff note: `2374544` (`Recover a published citation when the reviewer omits the citation field`) on `cursor/quote-support-fixtures-1b4e`.
- That commit is pushed. The branch head after this note is the commit that adds milestone 37.
- `2374544` keeps a supported three-part paraphrase, corrects citation fixtures so they review sentences the passages state, tells repair to drop an unrecovered study attribution, and recovers a published citation when the reviewer omits the citation field. A quotation copied from the report still fails.
- Local pytest on `2374544`: 1097 passed, 63 subtests passed.
- CI on `2374544`: Ubuntu tests 1097 passed, Windows tests 1097 passed, 63 subtests passed on each, and `reports` succeeded.
- Pull request #2 remains open on `cursor/student-tools-reliability-895f` at `c21240b`. CI on `c21240b` failed: Ubuntu and Windows tests each reported 1089 passed, 5 failed, 63 subtests passed. `reports` succeeded. Pull request #2 is not merged.
- Pull request #3 remains open on `cursor/quote-support-fixtures-1b4e`, based on `c21240b`. It is not merged.

### Runtime secrets and keys

Values are not written here.

- `GEMINI_API_KEY` and `GEMINI_API_KEY_1` through `GEMINI_API_KEY_12` remain the serving key labels. Refer to keys only by label or 8-character SHA-256 prefix. `GEMINI_API_KEY_13` and higher were absent earlier in this continuation.
- During run110, `gemini-3-flash-preview` returned daily quota errors with a retry hint of about 1 hour 10 minutes, and `gemini-3.5-flash` returned HTTP 503 for high demand. `gemini-3.1-flash-lite` returned HTTP 200. Not every serving key was exhausted.
- The verification signing secret is present (64 bytes) at `C:\cursor\stores\self\srit-v15\verification-session-secret` and at `C:\cursor\stores\user\srit-v15\verification-session-secret`. It is not in git. The VM was left intact.

### Checkpoints and evidence

- Live checkpoints remain in `C:\tmp\srit-v15\checkpoints`. The newest h03 checkpoint is `C:\tmp\srit-v15\checkpoints\h03-green-revolution.json`, rewritten by run110 at 22:52:39 on 2026-12-28, 451,802,713 bytes. A same-size copy is `C:\tmp\srit-v15\checkpoints\h03-green-revolution.run110.json`.
- The run104 copy remains `C:\tmp\srit-v15\checkpoints\h03-green-revolution.run104.json` (401,097,980 bytes). The run109 checkpoint was overwritten by run110. run109 result files remain in `C:\tmp\srit-v15\run109`.
- `docs/live-verification-v15/checkpoints/h03-green-revolution.json.gz` is an older archive. Do not replace the VM checkpoint with that gzip. The run110 checkpoint is above GitHub's 100 MB file limit and was not committed.
- Small run109 and run110 records: `docs/live-verification-v15/pause-2026-12-28-late/`.
- Other case checkpoints were not rewritten in this pause. h01 remains 43,284,411 bytes, last written 09:42:44. b15 and h07 checkpoints remain the morning files.

### Latest live results

Automated export success is not acceptance. Do not report 46/48 as the present result.

| Case | Latest live result | Accepted |
| --- | --- | --- |
| h03 | run109 on `1198809` resumed 2131 checkpoints and failed HTTP 503 at 22:43:18. The saved review then had 22 major findings, including a Malwa cancer-incidence claim attributed through source 3 to unrecovered PGI Chandigarh studies, and published claims whose reviewer left the citation field empty. run110 on `2374544` resumed 2150 checkpoints and failed HTTP 503 at 22:52:39. The saved review has 19 major findings. The first three printed findings are the unrecovered cancer-incidence attribution on page 7 and two unsupported published claims on page 2. Both repair attempts were rejected for sparse pages: original page 6 span 80.5%, and modern page 5 fill 57.3%. The export, History cover, and page count are not accepted. The saved draft still needs an independent audit for proposed-protocol wording and citation prose after a passing review. | No |
| h01 | Latest export remains run75, HTTP 200, 13 pages. It has not been re-exported on `2374544`. Open defects on that export: CAD cover for a Civil Engineering course, duplicated unit rows, `FLOW` legend, unsupported damping claim, reference [3] never cited by number, and low fill. | No |
| b15 | Last export remains run66, HTTP 200. Not re-audited on `2374544`. Earlier notes recorded modern page 7 fill at 84.0 and a 21.8% delay claim. | Not re-accepted |
| h07 | Last export remains run66, HTTP 200. Not re-audited on `2374544`. Earlier metrics included fill pages at 74.43, 83.94 and 70.57. | Not re-accepted |
| b02, h02 | Original page 2 was not rechecked in this continuation. Earlier h02 Original page 2 fill was 85.2. | Not rechecked |

Live student tools were not run in this continuation. Scorecards were not refreshed from these failed h03 reviews.

### Outstanding defects

1. h03 academic review is unresolved on the run110 checkpoint. The cancer-incidence sentence still relies on a figure that source 3 attributes to unrecovered PGI Chandigarh studies. Nineteen saved findings remain, and the last repairs failed the page-fill check.
2. h03 History cover and requested page count cannot be accepted until a fresh export is audited. Changing the job department invalidates the checkpoint.
3. h01 department, units, Flow legend, damping, reference citation, and fill remain unverified on a fresh export.
4. b15, h07, b02 Original page 2, and h02 Original page 2 still need re-audit.
5. Live student tools, secret scans, and the seven-category assessment have not been rerun on `2374544`.
6. Pull request #2 is still at `c21240b`, where 5 citation-review tests fail. The passing suite is on pull request #3.

### Resume

Do not merge or deploy. Do not restart cases whose checkpoints restore. Do not start this resume until the user asks to continue. Do not start run111 or any other live retry before that request.

1. `git fetch origin cursor/quote-support-fixtures-1b4e` and check out that branch. Confirm the head is the milestone 37 commit or a later descendant. Do not resume h03 from `c21240b`.
2. If `C:\cursor\stores\self\srit-v15\verification-session-secret` is missing, copy it from `C:\cursor\stores\user\srit-v15\verification-session-secret`. Do not print it or commit it.
3. Confirm `GEMINI_API_KEY` and `GEMINI_API_KEY_1` through `GEMINI_API_KEY_12` are set. If every serving key returns a daily 429, stop live calls and record the reset.
4. Confirm `C:\tmp\srit-v15\checkpoints\h03-green-revolution.json` is the run110 file, 451,802,713 bytes, written 2026-12-28 22:52:39. The run110 copy is the backup. Do not restore the older gzip, the run104 copy, or a run109 checkpoint. run109 results stay in `C:\tmp\srit-v15\run109`.
5. Resume h03 only:

```powershell
New-Item -ItemType Directory -Force C:\tmp\srit-v15\run111 | Out-Null
Copy-Item C:\tmp\srit-v15\run110\custom.json C:\tmp\srit-v15\run111\custom.json
python -u C:\tmp\srit-v15\run.py C:\agent\repos\Srit-attendance- C:\tmp\srit-v15\run111 h03-green-revolution
```

The runner prints `RESUMED h03-green-revolution` and a stage count when the saved checkpoint matches. If the secret differs, stages rebuild.

6. After h03 is independently accepted, re-export h01, re-audit b15, h07, b02 and h02, then run live student tools, full regression, CI, and secret scans.

## Milestone 36 — paused at a safe checkpoint (2026-12-28 evening)

Work is paused. No live generation, no automatic retry, and no background render is running. Nothing has been merged or deployed, and `main` is untouched. The release is not accepted.

### Latest commit

- Application and test head before this handoff note: `53b4440` (`Keep a refreshed reference linked to its ledger passage and require official passages for board figures`) on `cursor/student-tools-reliability-895f`.
- That commit is pushed. The branch head after this note is the commit that adds milestone 36.
- `53b4440` keeps the ledger URL when an initial-only author is refreshed, restores a missing reference URL on resume, matches a saved reference to its ledger passage when the printable line lost the URL, and rejects a measured figure attributed to a named board, bureau, authority, or commission unless a cited official passage states that figure. Regression tests: canal seepage (URL and passage restored) and a River Basin Authority reservoir drawdown.
- Local targeted pytest on `53b4440`: 57 passed (`tests/test_v15_saved_research_width.py`, `tests/test_v15_statistic_check.py`, `tests/test_v15_missing_quote.py`, `tests/test_v15_named_citation.py`). That suite is not release acceptance. A full local pytest was not re-run for this pause.
- CI on `53b4440`: `reports` succeeded. Ubuntu tests and Windows tests each failed the same 3 tests: 1075 passed, 3 failed, 63 subtests passed. The failures are `test_review_retry_uses_indexed_report_statements`, `test_grouped_review_citations_check_each_source`, and `test_inferred_published_claim_still_needs_a_supporting_quote`. Each expects an unsupported reviewer quote to fail, and the current review returns pass. The same 3 failures were already present on `e63413d` (1073 passed, 3 failed, 63 subtests passed). The last successful CI run on this branch is `0e1be2a`.

### Runtime secrets and keys

Values are not written here.

- `GEMINI_API_KEY` and `GEMINI_API_KEY_1` through `GEMINI_API_KEY_12` are present. Each value is length 53. SHA-256 prefixes: `044cc0f0`, `5ee8d98a`, `05680534`, `c5f4a248`, `21841c72`, `5b17f241`, `e2dd7393`, `686771b9`, `09161122`, `dcc3aa10`, `3783a7f1`, `54840101`, `72313d9e`. `GEMINI_API_KEY_13` and higher are absent.
- During run94, `gemini-3.5-flash-lite` and `gemini-3.1-flash-lite` returned HTTP 200. `gemini-helium` and `gemini-3.8-flash` returned some HTTP 200 responses and some timeouts. `gemini-3-flash-preview` returned daily quota errors. `gemini-2.5-flash` returned 404. Not every serving key is exhausted.
- The verification signing secret is present (64 bytes) at `C:\cursor\stores\self\srit-v15\verification-session-secret` and at `C:\cursor\stores\user\srit-v15\verification-session-secret`. It is not in git. Secret scan of `docs/live-verification-v15/pause-2026-12-28-evening/`: 6 files, no key or signing-secret value.

### Checkpoints and evidence

- Live checkpoints remain in `C:\tmp\srit-v15\checkpoints`. h03 was rewritten by run94 at 19:08 on 2026-12-28 and is 274,760,457 bytes. The other 15 checkpoint files were not rewritten in this continuation.
- The gzip archive of that h03 checkpoint is 187,126,292 bytes, above GitHub's 100 MB file limit, so it was not committed. `docs/live-verification-v15/checkpoints/h03-green-revolution.json.gz` is still the earlier milestone 35 archive (99,377,368 bytes). Resume on this VM from `C:\tmp\srit-v15\checkpoints\h03-green-revolution.json`. Do not replace that file with the older gzip.
- Small run records: `docs/live-verification-v15/pause-2026-12-28-evening/`.
- Full run93 PDFs remain under `C:\tmp\srit-v15\run93`. run75 h01 PDFs remain under `C:\tmp\srit-v15\run75`.

### Latest live results

Automated export success is not acceptance. Do not report 46/48 as the present result.

| Case | Latest live result | Accepted |
| --- | --- | --- |
| h03 | run93 on `e63413d` exported 10 pages in all three styles: the 9-page seminar plus 1 exhibit page. Reference [1] prints `Rajanna K (2026)` and is never cited. The printed reference omitted the DOI. The cover prints CAD / Computer Science and Engineering (AI&DS); the case course is History, and the harness left the synthetic default branch because History is not in the live course map. Modern body fill: page 2 91.58, page 3 88.21, page 4 91.93, page 5 87.96, page 6 91.93, page 7 87.96, page 8 90.75. Classic fill includes 87.6, 87.4 and 87.4. Original fill includes 86.3, 86.0 and 86.0. The export still states dated claims without a retrieved official passage, including 1965 foodgrain stagnation, India as a major exporter, groundwater falling 0.5 to 1 meter a year with exhaustion by 2039, and elevated Malwa cancer rates. Pages 3 and 4 propose an experimental field-monitoring protocol that the seminar did not carry out. run94 on `53b4440` resumed 1438 stages and failed HTTP 503. The saved draft has 2 blocking findings on page 2: citation [1] is attached to a statement about the report's own aims, and "making India a major agricultural exporter" is not established by the cited passages. The saved draft still contains the 0.5 to 1 meter and 2039 groundwater sentence, cited to [3], the exporter claims, and the proposed field protocol. Reference [1] in that saved draft again includes `https://doi.org/10.37648/ijrssh.v16i01.014`. | No |
| h01 | Latest export remains run75. It has not been re-exported on `53b4440`. The earlier audit defects are still open on that export: CAD cover for a Civil Engineering course, duplicated unit rows, `FLOW` legend, unsupported damping claim, reference [3] never cited by number, and low fill on the lists page. Code checks for units, the Flow legend, undeclared damping claims, and the Civil Engineering course map are already on the branch and have not been verified on a fresh h01 export. | No |
| b15 | Last export remains run66. Not re-exported in this continuation. | Not re-accepted |
| h07 | Last export remains run66. Not re-exported in this continuation. | Not re-accepted |
| b02, h02 | Original page 2 was not rechecked in this continuation. | Not rechecked |

Live student tools were not run in this continuation. The full offline regression was not re-run for this pause.

### Completed in this continuation

Pushed on the branch: `3846437`, `cbb66c1`, `0e1be2a`, `f85b48a`, `ad69bd3`, `42974aa`, `e63413d`, `53b4440`. Those commits reject unsourced national shares, refresh an initial-only author, recover a cited claim from its passage, drop unofficial national figures from mixed interpretive summaries, ignore fiscal-year suffixes, keep a refreshed reference linked to its ledger passage, and require an official passage for a figure attributed to a named board or authority.

Stopped: h03 run94. The saved review is unresolved. No retry was started after the pause request.

### Remaining

1. Fix the 3 review tests that currently accept an unsupported quote. Do not lower the quote requirement.
2. Resume h03 from `C:\tmp\srit-v15\checkpoints\h03-green-revolution.json`. Do not accept it while a dated national or official figure lacks a retrieved official passage, while the page 2 findings remain, while the field protocol remains unsupported, or while the History cover still prints the CAD department.
3. Re-export h01 on the current head and finish the independent audit.
4. Re-export or re-audit b15 and h07. Recheck b02 and h02 Original page 2.
5. Run live student tools, the full offline regression, Windows and Ubuntu CI, and secret scans on the final candidate.
6. Update scorecards, the execution ledger, and this handoff from the new evidence.

### Resume

Do not merge or deploy. Do not restart cases whose checkpoints restore. Do not start this resume until the user asks to continue.

1. `git fetch origin cursor/student-tools-reliability-895f` and check out that branch. Confirm the head is the milestone 36 commit or a later descendant.
2. If `C:\cursor\stores\self\srit-v15\verification-session-secret` is missing, copy it from `C:\cursor\stores\user\srit-v15\verification-session-secret`. Do not print it or commit it.
3. Confirm `GEMINI_API_KEY` and `GEMINI_API_KEY_1` through `GEMINI_API_KEY_12` are set. Refer to keys only by label or 8-character SHA-256 prefix.
4. Confirm `C:\tmp\srit-v15\checkpoints\h03-green-revolution.json` is the run94 file. If that file is missing, the gzip in `docs/` is older than run94 and will not restore the latest saved review.
5. Resume h03 only:

```powershell
New-Item -ItemType Directory -Force C:\tmp\srit-v15\run95 | Out-Null
Copy-Item C:\tmp\srit-v15\custom.json C:\tmp\srit-v15\run95\custom.json
Copy-Item docs\live-verification-v15\runner\run.py C:\tmp\srit-v15\run.py
python -u C:\tmp\srit-v15\run.py C:\agent\repos\Srit-attendance- C:\tmp\srit-v15\run95 h03-green-revolution
```

The runner prints `RESUMED h03-green-revolution` and a stage count when the saved checkpoint matches. If the secret differs, stages rebuild.

## Milestone 35 — paused at a safe checkpoint (2026-12-28)

Work is paused. No live generation, no automatic retry, and no background render is running. Nothing has been merged or deployed, and `main` is untouched. The release is not accepted.

### Latest commit

- Application and test head before this handoff note: `1a18588` (`Complete an omitted citation review from the cited passage`) on `cursor/student-tools-reliability-895f`.
- That commit is pushed. The branch head after this note is the commit that adds milestone 35.
- `1a18588` judges a citation the reviewer omitted, after retries, from the cited passage. A supporting passage sentence is recorded. A passage that does not support the sentence is a major finding. Regression tests: glacier (supported omitted citation) and canal (unsupported omitted citation).
- The same commit lengthens the background-render poll in `tests/test_pdf_contracts.py` because Windows CI on `a8ed37a` failed `test_async_background_render_job_and_privacy` after a 2-second poll. Ubuntu tests and `reports` on `a8ed37a` succeeded.
- Local pytest on `1a18588`: 1060 passed, 63 subtests passed. That suite is not release acceptance.
- CI on `1a18588` at pause time: Ubuntu tests succeeded, `reports` succeeded, and Windows tests were still running. The resume should read the finished Windows result for `1a18588` and the checks for the milestone 35 commit.

### Runtime secrets and keys

Values are not written here.

- `GEMINI_API_KEY` and `GEMINI_API_KEY_1` through `GEMINI_API_KEY_12` are present in this environment. Each value is length 53. SHA-256 prefixes: `044cc0f0`, `5ee8d98a`, `05680534`, `c5f4a248`, `21841c72`, `5b17f241`, `e2dd7393`, `686771b9`, `09161122`, `dcc3aa10`, `3783a7f1`, `54840101`, `72313d9e`. `GEMINI_API_KEY_13` and higher are absent.
- No new provider request was sent for this pause. Earlier live runs received HTTP 200 from `gemini-3.5-flash-lite`, `gemini-3.1-flash-lite`, `gemini-3.5-flash`, and `gemini-helium`. `gemini-3-flash-preview` mostly returned daily quota errors. `gemini-2.5-flash` returned 404. Several models returned 503 or timed out. Not every key is exhausted for the models that served requests.
- The verification signing secret is present (64 bytes) at `C:\cursor\stores\self\srit-v15\verification-session-secret` and was copied, without printing, to `C:\cursor\stores\user\srit-v15\verification-session-secret` so a later session can restore the same signatures. It is not in git. Secret scan of `docs/` after packing checkpoints: no key or signing-secret value.

### Checkpoints and evidence

- Live checkpoints: `C:\tmp\srit-v15\checkpoints\<case>.json`. h03 was last written by run80. h01 was last written during run75.
- Portable copies: `docs/live-verification-v15/checkpoints/<case>.json.gz` for all 16 saved cases, packed from those files at this pause. h03 archive is about 94.8 MiB.
- Small run records: `docs/live-verification-v15/pause-2026-12-28/`.
- Full PDFs remain under `C:\tmp\srit-v15\run66`, `run75`, `run79`, and `C:\tmp\srit-v15\rerender-heading` on this VM. If that directory is gone, resume from the gzipped checkpoints. Signed stages resume only when the same signing secret is restored.
- `docs/live-verification-v15/runner/run.py` is the runner. The scratch copy is `C:\tmp\srit-v15\run.py`. Case map: `C:\tmp\srit-v15\custom.json` and `docs/live-verification-v15/benchmark/custom.json`.

### Latest live results

Automated export success is not acceptance.

| Case | Latest live result | Accepted |
| --- | --- | --- |
| h01 | run75 on `0330dff` exported 13 pages in all three styles. Review passed. T = 3.9738 s, shear ratio 0.12, Vb = 5886000 N. Cover prints CAD / CSE (AI&DS); the case course is Civil Engineering. Page 8 units list both `m kg` and `kg kilograms` for structural mass. Figure 3 legend prints `FLOW`. Section 4.3 says damping changes peak displacement, and the model has no damping input. Warning: reference [3] is never cited by number. Modern fill: page 2 74.43 (front matter), page 6 84.34, page 8 54.97, page 12 95.70. Independent audit is not closed. | No |
| h03 | run79 on `25234dd` exported 10 pages; the case requests 9. Original page 2 prints Course and presentation details, and the course title is History. The cover department is Computer Science and Engineering (AI&DS). Summary still says India produced approximately 72 million tonnes of foodgrain in the mid-1960s, with no retrieved official passage. Reference [1] prints `K (2026)`. run80 on `a8ed37a` failed HTTP 503: citation review missing for block 5.2 citations 1, 3 and 4. The decade check in `a8ed37a` did not run. `1a18588` has not been live-retried. | No |
| b15 | Last export is run66 on `591b0d6`. Original page 2 shows Course details. Modern page 7 fill is 84.0. The text says models reduce average vehicle delay by up to 21.8% compared with the classical baseline, and the worked case is a two-phase junction. Not re-exported on `1a18588`. | Not re-accepted |
| h07 | Last export is run66 on `591b0d6`. M = 50 kN·m, I = 0.003125 m^4, sigma = 4000 kPa. The text calls the section an uncracked transformed section and compares 4000 kPa with an assumed allowable of 50000 kPa. `unsupported-h07-rc-beam.txt` records missing sensitivity figures. Not re-exported on `1a18588`. | Not re-accepted |

b02 and h02 Original page 2 re-renders in `C:\tmp\srit-v15\rerender-heading\summary.json` show Course details. That is not a finished layout pass for the final candidate. h02 re-render prints `B1 = U × N = 8 × 1000 = 8000` and `B2 = L × N = 4.8 × 1000 = 4800`.

Last recorded set in milestone 34 is matrix 10/10, benchmark 23/23, metamorphic 5/5, holdout 8/10. That is 46/48 only as that older record. It is not a current acceptance count. h01 and h03 are not accepted. Do not report 46/48 as the present result.

### Completed, stopped, and remaining

Completed and pushed: Course Details heading on SRIT Original page 2; statistic, effect, citation, quote, decade, and omitted-citation review fixes listed in the git log from `ca24f71` through `1a18588`.

Stopped at this pause: live retry of h03 on `1a18588`. It was not started.

Remaining:

1. Resume h03 from the saved checkpoint on the pause head. Do not accept it while 72 million tonnes, or any dated national figure, lacks a retrieved official passage.
2. Finish the independent audit of h01 run75, then re-export if a content major remains.
3. Re-export or re-audit b15 and h07 on the final candidate. Re-check b02 and h02 page 2.
4. Run live student tools: `python scripts/verify_student_tools.py <out> --live`.
5. Full offline regression, Windows and Ubuntu CI, and secret scans on the final candidate.
6. Update scorecards, ledger, and this handoff from the new evidence.

### Resume tomorrow

Do not merge or deploy. Do not restart cases whose checkpoints restore.

1. `git fetch origin cursor/student-tools-reliability-895f` and check out that branch. Confirm the head is the milestone 35 commit or a later descendant.
2. If `C:\cursor\stores\self\srit-v15\verification-session-secret` is missing, copy it from `C:\cursor\stores\user\srit-v15\verification-session-secret`. Do not print it or commit it.
3. Confirm `GEMINI_API_KEY` and `GEMINI_API_KEY_1` through `GEMINI_API_KEY_12` are set. Refer to keys only by label or 8-character SHA-256 prefix.
4. If `C:\tmp\srit-v15\checkpoints` is missing, recreate it and decompress:

```powershell
New-Item -ItemType Directory -Force C:\tmp\srit-v15\checkpoints | Out-Null
Get-ChildItem docs\live-verification-v15\checkpoints\*.json.gz | ForEach-Object { python -c "import gzip,shutil,sys; shutil.copyfileobj(gzip.open(sys.argv[1]), open(sys.argv[2],'wb'))" $_.FullName ("C:\tmp\srit-v15\checkpoints\" + $_.Name -replace '\.gz$','') }
Copy-Item docs\live-verification-v15\runner\run.py C:\tmp\srit-v15\run.py
Copy-Item docs\live-verification-v15\benchmark\custom.json C:\tmp\srit-v15\custom.json
```

5. Resume h03 only:

```powershell
New-Item -ItemType Directory -Force C:\tmp\srit-v15\run81 | Out-Null
Copy-Item C:\tmp\srit-v15\custom.json C:\tmp\srit-v15\run81\custom.json
python -u C:\tmp\srit-v15\run.py C:\agent\repos\Srit-attendance- C:\tmp\srit-v15\run81 h03-green-revolution
```

The runner prints `RESUMED h03-green-revolution` and a stage count when the saved checkpoint matches. If the secret differs, stages rebuild. Do not delete `C:\tmp\srit-v15\checkpoints` or the gzipped copies before that resume.

## Milestone 34 — statistic and effect-claim fixes landed; live re-export blocked (no Gemini keys)

Application code: `ca24f71`. Branch head is the commit that adds this milestone. Nothing has been merged or deployed, and `main` is untouched. pytest on `ca24f71`: 1020 passed, 63 subtests passed. Full offline regression (`runner/regression.py`, regression10) on `ca24f71`: unittest 162 OK, pytest 1020 passed, frontend syntax, frontend tests (11/11), offline PDF/DOCX matrix 14/14, and offline student tools, all exit 0. CI on `ca24f71` is green (`tests` on Windows and Ubuntu, and `reports`). Secret scan of `docs/`: 1,740 files, no key or signing-secret value.

This VM defines no `GEMINI_API_KEY` or `GEMINI_API_KEY_<n>`. The key check therefore sent no request. Live re-export, the live student-tools run, and any resume from the old checkpoints did not start. The previous signing secret is also absent; a new secret was created in this agent's store and was not printed or committed. Checkpoints signed with the old secret will rebuild from earlier stages once keys are present.

### Fixes in `ca24f71` (each with a regression test on a different subject)

- The statistic check compares figures after number and unit-scale normalization. "4.2 million tonnes" agrees with 4,200,000 tonnes. A wrong figure on the same scale still fails. Bare 12 and 12,000 are not treated as a scale match when no scale is written. Test: `tests/test_v15_statistic_check.py` (Brazil coffee production, 2020).
- A national total cited only to a preprint is a major finding when the report also holds an official statistical source. Official sources rank ahead of preprints, and a saved ledger that still holds a preprint from before this rule is rebuilt. Test: `tests/test_v15_saved_research_width.py`.
- A parameter-effect claim is checked when one content word identifies a single analysis input. "Increasing the stiffness typically … increases the transmitted force" is rejected when the verified chain's force does not depend on stiffness. A claim that stiffness changes a result the chain does compute still passes. Test: `tests/test_v15_effect_claims.py` (laboratory shaker mounts).

No quality threshold was lowered, and no topic answer is hard-coded.

### Counts (unchanged: the saved exports were not regenerated)

| Set | First attempt | After fixes | Not accepted |
| --- | --- | --- | --- |
| Ten-case matrix | — | **10/10** on the saved exports | — |
| Benchmark | 7/23 (run42) | **23/23** | — |
| Metamorphic | 2/5 (run50) | **5/5** | — |
| Holdout | 5/10 (run54) | **8/10** | h01, h03 |

An offline re-read of the saved PDFs and DOCX files (48 cases, three styles, 144 PDFs) found no clipping by the page-box check and a DOCX beside every PDF. The open majors are still in those files: h03 run54 prints 291 million tonnes, and h01 run65 section 4.3 says increasing stiffness increases the base shear force. T = 3.9738 s and the units table on that h01 export are still correct. Those two cases are not accepted. The new checks have not been verified on a fresh export.

### Low-fill pages still on the saved exports

| Case and page | Modern | Classic | Original | Status |
| --- | --- | --- | --- | --- |
| b02 page 2 | 92.0 | 91.3 | 83.3 | Original page 2 has no "Course details" heading. Proposal below; layout not changed |
| h02 page 2 (run64) | 87.7 | 87.1 | 79.0 | Same cause |
| b15 page 6 | 85.0 | 84.4 | 91.7 | `64a3335` not re-exported |
| h07 page 10 (run64) | 88.0 | 84.8 | 83.5 | `7a45f98` not re-exported |
| h05 last body page | 84.0 | 83.4 | 82.1 | Exempt: page 7 ends with the conclusion where the content ends |

### Original style, page 2 — decision needed

SRIT Original page 2 starts the course table with no "Course details" heading and no header band. Modern and Classic print that heading, so the same text fills about 8 points less in Original (b02 83.3%, h02 79.0%). The proposed general fix is to draw the "Course details" heading on Original page 2, matching the other styles, without stretching text. The institutional layout was not changed.

### Resume

1. Set `GEMINI_API_KEY` and/or `GEMINI_API_KEY_<n>` in the environment. Never write the values to a file.
2. One minimal `generateContent` request per key, key in the `x-goog-api-key` header. Report label, status and model only.
3. Re-export h03, h01, b15 and h07 from `C:\tmp\srit-v15` with `run.py`. Expect earlier stages to rebuild because the old signing secret is not on this account.
4. Then live student tools, then refresh the scorecards and this handoff from the new exports.

## Milestone 33 — handoff: holdout 8/10 after fixes (h01 and h03 open); live calls stopped

Branch head: the last application-code commit is `64a3335`. The commit that adds this milestone and the run62–65 evidence sits directly on top of it (`git log -1` on the branch). Nothing has been merged or deployed, and `main` is untouched. pytest on `64a3335`: 1009 passed. The full offline regression (`runner/regression.py`) last ran on `29612c9` (regression9, all green) and was not rerun before the handoff. Secret scan of `docs/`: 1,740 files, no key or signing-secret value. Full detail for every run is in `docs/live-verification-v15/execution-ledger.md` under "Correction" and "runs 62–65".

### Counts (an output with an open major defect is not accepted)

| Set | First attempt | After fixes | Not accepted |
| --- | --- | --- | --- |
| Benchmark | 7/23 (run42) | **23/23** | — |
| Metamorphic | 2/5 (run50) | **5/5** | — |
| Holdout | 5/10 (run54) | **8/10** | h01, h03 |

Milestone 32's "holdout 10/10 after fixes" was wrong: h01, h02 and h03 still held majors, and h07's 50 N load is reclassified as major. Since then, h02 and h07 were fixed and accepted in run64. Retry results: run62 0/3 accepted (two exports with majors), run63 0/4 (all recoverable), run64 2/4 (h07, h02), run65 0/2. Calls per key label are in `execution-ledger.json` (runs 39–65).

run63 (h01, h02, h03 and h07 on `3b00961`) finished: all four returned recoverable 503s (a unit-less check limit, a citation outside the list, missing citation reviews, and a `<=` check that failed on rounding, fixed in `69e4f5e`). Its cases were resumed in run64 and run65.

### Commits since milestone 32 (each with a regression test on a different subject)

`94749d0`, `c54d8b6`, `9d75e09`, `f86c855`, `2369fa6`, `968cda4`, `b9ca34b`, `b2591ab` (also adds service stress, strain and utilisation to the realism prompt; its message omits this), `3b00961`, `e59cf5f`, `69e4f5e`, `7a45f98`, `5b455b6` (fixes a regression from `69e4f5e`: its absolute tolerance made 4.97e-19 J equal 0), `64a3335`. No quality threshold was lowered, and no topic answer is hard-coded.

### Open defects by case

Major (not accepted):
- h01 (run65 export): T = 3.97 s and the units table are now right, but section 4.3 says higher stiffness "increases the base shear force" and the abstract says the 0.12 ratio confirms "calibrating stiffness", while the model gives Vb = SDa × m × g. The effect-claim check (`94749d0`) misses the hedged "typically increases". Fix idea: make the chain's base shear depend on T (for example a spectral coefficient from T), or extend the effect check to hedged claims.
- h03 (run54 export still prints 291 Mt from a Zenodo preprint; about 330 Mt officially). The resume in run65 was blocked by a **false positive in my statistic check**: the model read "72" (million tonnes) for 1965 and an established 72 350 000 (tonnes), and `statistic_verdict` compares bare numbers. Fix idea: ask for both values in one stated unit, or accept an exact power-of-1000 rescale before comparing; then resume h03.

Minor:
- h01: the ratio step is tautological (ratio = SDa).
- h02 (run64): sizes 8000 and 4800 printed without "bits".
- h07 (run64): allowable stress 50 MPa is high for concrete (not binding). The run60 minors (vacuous check label, code without an assertion) were not re-audited on run64.
- h05: three references, a vacuous check (err > 0), one padding sentence.
- h06: "probability per reference time" mislabel; H without a unit; e-notation results; "tenant" for "tenet"; two references.
- h04 one reference; h08 one sentence that can read as the student's own data work; b16 z = 1.96 where t₂₄ = 2.064 applies; b18 π printed as 3.1415926535; b19 and m03 currency among the inputs.

### Low-fill pages (below 85%)

| Case and page | Modern | Classic | Original | Status |
| --- | --- | --- | --- | --- |
| b02 page 2 | 92.0 | 91.3 | 83.3 | The Original style's page 2 has no "Course details" heading or header band and a wider measure, so it runs about 8 points below the other styles. `64a3335` now aims for 86% when the 89% aim is out of reach; not re-exported |
| h02 page 2 (run64) | 87.7 | 87.1 | 79.0 | Same cause; no common text fits all styles. Needs a decision on the Original template (for example adding the heading) |
| b15 page 6 | 85.0 | 84.4 | 91.7 | `64a3335` makes it reachable (86% target); not re-exported |
| h07 page 10 (run64) | 88.0 | 84.8 | 83.5 | `7a45f98` asks for the words to add; offline the same page gained 13 words and was accepted; not re-exported |
| h05 last body page | 84.0 | 83.4 | 82.1 | Exempt: the final body page ends where the content ends |

### Checkpoints to resume from

`docs/live-verification-v15/checkpoints/<case>.json.gz` as of the end of run65: `h01-base-isolation`, `h03-green-revolution` (open majors), `h02-huffman`, `h07-rc-beam`, `b02-powerfactor`, `b15-webster` (low-fill re-exports). They are signed with the local verification session secret.

### Resume on a fresh Windows VM

```powershell
# 1. Visual C++ 2015-2022 x64 runtime (PyMuPDF, lxml, cryptography and pypdfium2 load it); elevated
Invoke-WebRequest https://aka.ms/vs/17/release/vc_redist.x64.exe -OutFile $env:TEMP\vc_redist.x64.exe
Start-Process $env:TEMP\vc_redist.x64.exe -ArgumentList '/install','/quiet','/norestart' -Verb RunAs -Wait
# 2. Python 3.12 and the requirements
git clone https://github.com/The-NK/Srit-attendance-; cd Srit-attendance-; git checkout cursor/student-tools-reliability-895f
python -m pip install -r requirements.txt pytest
python -m pytest -q
# 3. Runner and checkpoints (the runner reads C:\tmp\srit-v15)
New-Item -ItemType Directory -Force C:\tmp\srit-v15\checkpoints, C:\tmp\srit-v15\run66 | Out-Null
Copy-Item docs\live-verification-v15\runner\run.py C:\tmp\srit-v15\run.py
Copy-Item docs\live-verification-v15\benchmark\custom.json C:\tmp\srit-v15\run66\custom.json  # all 38 V15 cases
Get-ChildItem docs\live-verification-v15\checkpoints\*.json.gz | ForEach-Object { python -c "import gzip,shutil,sys; shutil.copyfileobj(gzip.open(sys.argv[1]), open(sys.argv[2],'wb'))" $_.FullName ("C:\tmp\srit-v15\checkpoints\" + $_.Name -replace '\.gz$','') }
# 4. Signing secret: the checkpoints only verify with the same secret. Its value is in the user's
#    agent store at /cursor/stores/user/srit-v15/verification-session-secret (never commit or print it).
$env:PORTAL_SESSION_SECRET = (Get-Content C:\cursor\stores\user\srit-v15\verification-session-secret -Raw).Trim()
# 5. Provider keys come from the environment only (GEMINI_API_KEY and/or GEMINI_API_KEY_<n>), set as Cloud Agent secrets.
python C:\tmp\srit-v15\run.py (Get-Location).Path C:\tmp\srit-v15\run66 h03-green-revolution,h01-base-isolation
```

Without that secret, the saved stages fail verification and the cases start over; `run.py` then creates a new secret in the agent's own store. Afterwards: `runner/collect_evidence.py`, `runner/ledger.py`, `runner/scorecards.py` and `runner/secret_scan.py docs`, as in milestone 32's "Reproduce". The current case map for the scorecards is in the scorecards table (h01 run65, h02 and h07 run64).

The flash-preview model's daily quota (20 requests per project) resets at 08:00 UTC; flash-lite serves the rest.

## Milestone 32 — scalable keys and router; benchmark 23/23, metamorphic 5/5, holdout 10/10 after fixes; open defects listed

Final code commit: `d4007f2`. Every run, failure reason and fix is in `docs/live-verification-v15/execution-ledger.md`. Per-key call counts (labels only) are in `execution-ledger.json`. The scorecards are in `scorecards-final.md`. The final exports (PDF and DOCX, three styles) are under `docs/live-verification-v15/runNN/<case>/reports/` for the run named in the scorecard table.

### Credentials and router

- `ddc8b7c`: provider keys are discovered from the environment. `GEMINI_API_KEY`, `GOOGLE_API_KEY`, `GEMINI_API_KEYS` (comma, semicolon or newline separated) and `GEMINI_API_KEY_<n>` for any n are supported. Numbered keys are ordered numerically, gaps are allowed, empty and duplicate values are dropped, and malformed names are ignored. Logs name keys by the first 8 hex characters of their SHA-256. Tests: `test_provider_key_discovery.py` (20 numbered keys, numbers beyond 20, gaps, letter case, empty, duplicate, quoted and malformed values).
- `c3fd49e`: the router keeps health per key and per model, and classifies each failure as a per-minute rate limit, daily quota, invalid credential, model unavailability or overload. A daily 429 pauses only that key's project for that model until the 00:00 Pacific reset. A 404 marks the model unavailable. A 503 cools the model with backoff (60, 120 and 300 s). At most four key switches are made per request, and exhausted keys are not retried. Saved generation stages are keyed by content, so failover resumes from the exact checkpoint. Tests: `test_router_capacity.py` (20 keys with a duplicate, model fallback, concurrent requests against exhausted keys, the shared provider call, all capacity exhausted and recovery) and `test_router_key_failover.py`.
- 14 keys were inventoried with one minimal request each (`key-inventory-*.json`, labels and fingerprints only).

### Live results (numerator/denominator per attempt)

| Set | First attempt | Retries | Accepted |
| --- | --- | --- | --- |
| Benchmark (23) | run42 7/23 | run43 2/16; runs 44–49 14/15 (b16 reopened); run50 b16, run51 b19 (reopened: no calculation) | **23/23** |
| Metamorphic (5) | run50 2/5 | run51 2/3 (+ m03 with a display defect), run52 0/1, run53 1/1 | **5/5** |
| Holdout (10, untouched until fixes were finished) | run54 5/10 | run55 2/5, run56 0/3, run57 1/3, run58 2/3, run59 1/2, run60 2/2, run61 1/1 | **10/10** |

The benchmark and metamorphic EOQ results agree across document type, page count and paraphrase (EOQ 774.6, 15.492 orders a year, Rs. 15,492 a year). b16's interval was recomputed independently (0.1241/√25 = 0.02482; 0.8172 + 1.96 × 0.02482 = 0.86585).

### Fixes after milestone 31 (each with a regression test on a different subject)

Runs 44–53: `6f9256e`, `9626510`, `d4970e0`, `6146c41`, `6b45126`, `efd4b62`, `b0bfbc1`, `5e8247f`, `6ca1bf1`, `38c335c`, `2b33410`, `39c20e9`, `779bbfc`, `feba117`, `e84b165`, `e799014`, `20502e3`. Holdout: `df9a4cf`, `4315438`, `1f32dc9`, `84bf968`, `195382a`, `a95b7f1`, `fe2dea0`, `28d8596`, `0254feb`, `80fded1`, `985a238`, `89271f7`, `3e3359b`, `a9f40fc`, `d4007f2`. No quality threshold was lowered, and no topic answer is hard-coded.

### Audit of the 38 final exports (114 PDFs)

- Fill (`runner/fill_report.py`): 750 body pages; 620 in the 88–95% band, 85 above 95%, 9 below 85%. Those are b15 page 6 (84.4% and 85.0%, a keep-with-next break), b02 page 2 Original (83.3%), h07 page 10 (78.0–82.5%: review repairs shortened section 1.3 after page planning) and h05's last body page (82.1–84.0%).
- `pagecheck.py`: no clipping or font flags.
- `secret_scan.py` over `docs/`: 1,648 files, no key value. Across the whole repository, only the redaction patterns and the synthetic `AIzaSynthetic…` test values contain the key prefix.
- Scorecard minimums: presentation 8.4 (b17), typography 9.5, pages 9.5, diagrams 9.0, numerical 9.5, depth 8.0 (b02, h04), references 7.3 (h05). These are automated and lenient on fill (see the note in `scorecards-final.md`). They are not a claim of 10/10.

### Open defects (not fixed)

Major:
- h03: 291 Mt of food grain for 2022-23 from a Zenodo preprint; official figures are about 330 Mt.
- h01: the Sensitivity paragraph says softer isolators reduce base shear "proportionally", while the report's own model Fs = m × a does not depend on stiffness. The isolated period of 0.89 s is unrealistic.

Minor:
- h07: page 10 fill below 85%; a 50 N load; a vacuous check label; code without an assertion.
- h05: last-page fill; three references; a vacuous check; one padding sentence.
- h06: "probability per reference time" mislabel; H printed without a unit; e-notation results (1.6667e-11, 6e+10); "tenant" for "tenet"; two references.
- h04: one reference.
- h08: one sentence that can read as the student's own data analysis.
- b16: z = 1.96 where t₂₄ = 2.064 applies; one padding sentence.
- b02 and b15: a page below 85%.
- b18: π printed as 3.1415926535.
- b19 and m03: currency shown among the inputs.

Because two majors remain open, the Platinum Elite contract ("zero unresolved critical or major defects") is **not met**.

### Reproduce

1. Set `GEMINI_API_KEY` and/or `GEMINI_API_KEY_<n>` in the environment. Never write the values to a file.
2. Run `python docs/live-verification-v15/runner/run.py <repo> C:\tmp\srit-v15\runNN <case,case>` with full case names from `benchmark/*.json`. Copy `custom.json` into the run folder first. Cases resume from `C:\tmp\srit-v15\checkpoints\<case>.json`.
3. Collect evidence with `python runner/collect_evidence.py <repo> <first> <last> <case=runNN,...>`, then build the ledger with `python runner/ledger.py docs/live-verification-v15 runNN ...` and the scorecards with `python runner/scorecards.py <case=runNN,...> --md scorecards-final.md`.
4. Run the offline release check with `python runner/regression.py <repo> <out>`; it removes provider keys from the environment of every check.

### Next steps (need a decision)

- The two majors need content fixes: a source-plausibility check for national statistics (h03) and a check that a sensitivity claim follows from the chain (h01). Neither is implemented.
- None of the earlier accepted exports were regenerated on `d4007f2`. A fresh full export of all 38 cases would take about 3,000 calls.

## Milestone 31 — benchmark rerun (run43) 2/16; eleven more general fixes; 9/23 accepted so far

run43 reran the 16 failed benchmark cases on `f332b39`, which already included the eight fixes from milestone 30: **2/16 accepted** (b14-rooftop-solar, b15-webster). With run42's 7, **9/23 benchmark cases are accepted**, and 14 are still open. run43 ran before the fixes below, which address its failures. Each case and its reason is in `docs/live-verification-v15/execution-ledger.md`.

### Fixes (each with a regression test not tied to a benchmark topic)

| Commit | Defect (case) | Test |
| --- | --- | --- |
| `e234f3c` | `asin`, `acos` and `atan` were unsupported analysis operations (b02). Saved plans are re-checked against the current analysis rules on resume and rebuilt when they fail (b06's saved plan predated the double-conversion check). | `test_v15_saved_plan_recheck.py` |
| `fc76b41` | Incompatible-unit errors name the extra or missing physical factor, for example "an extra factor of electric charge", so the planning repair can correct it (b10). | `test_v15_dimension_gap.py` |
| `31822a8` | The polisher writes `delta=` as `δ=`, and the gate then reported the verified analysis table as altered (b08). | `test_v15_polished_analysis_table.py` |
| `b31c0af` | Density repair expanded a 175-word page to 386 words and was rejected, and its cached retry was identical (b01). It now gets a word target per page and one corrective retry that is told why the first attempt was rejected. Acceptance bounds are unchanged. | `test_v15_density_retry.py` |
| `6900238` | The runner keeps renders that fail the page-balance audit, so a sparse page can be inspected (b07). | runner only |
| `78e398a` | The technical check marked a sentence reporting a cited study's finding as incorrect because other evidence disagreed (b05). Such sentences are left to source review; presenting the finding as general fact is still incorrect. | `test_v15_technical_check.py` |
| `0aee98c`, `70539b9` | A quotation from a line-broken scanned page did not match because of hyphenation and spacing (b04, b11). | `test_v15_hyphenated_quotes.py` |
| `61adaa7` | b12's saved research held a 290-character reference from before `4a7a3cc`. Saved research is now re-checked against the printable width and rebuilt. | `test_v15_saved_research_width.py` |
| `3d03cc3` | A tunnelling energy printed as "0 J" because of fixed-precision formatting, and the gate rejected scientific notation (b13). | `test_v15_small_quantities.py` |
| `0400751` | `\frac{1}{1 + j\omega RC}` became `(1/1 + jω RC)`, a different equation. b18's contract stored that form, so the reviewer's correct equation was rejected as undocumented. Compound numerators and denominators are now grouped, `(1/(1 + jω RC))`. Saved plans carry a text version and are rebuilt from cached responses when it is older. | `test_v15_latex_fraction.py` |

Full pytest on `0400751`: 832 passed.

### Still open after run43 (content, not yet fixed)

- b07: page 6 of the Modern export was imbalanced (bands 44.8%) after two accepted density expansions. The cause is not yet known; the runner now saves the PDF for inspection.
- b11: a citation of source [1] for drip-system components that source does not describe.
- b13: source [2] gives T ≈ 2.38 × 10⁻² (with prefactor) against the verified 5.94 × 10⁻³, and the report states a thermal-oscillation claim.
- b18: a claim that a first-order RC filter gives high immunity to electromagnetic interference.
- b20: two direction errors (positive IOD and La Niña against northeast-monsoon rainfall) and an example reused from Objectives.
- b21: Gemini returned 503 and timeouts for the final recovery step; no content verdict yet.

### Audit of the 9 accepted benchmark exports (27 PDFs)

- Fill (`runner/fill_report.py`): 186 body pages; 150 in the 88–95% band, 26 above 95%, 2 below 85%. Both low pages are b15-webster page 6, at 84.4% (Classic) and 85.0% (Modern). The page ends chapter 7, and chapter 8's heading and first paragraph, which are kept together, need more space than is left. This is a keep-with-next break, not missing content.
- No clipping or font flags (`pagecheck.py`). Cross-style word similarity is 0.95–0.99.
- `student_scan.py`: the b23 hits are the synthetic cover fields ("Name of the Student"). b16's Results opens "The experimental results demonstrate…", which refers to the cited comparison in [2] in the next sentence; the wording is borderline.
- b16's illustrative analysis adds a bias term to a variance (`cvvar = sigma2 / v + biasapprox`). It is labelled illustrative, but the formula is questionable. This is open for the final independent review.
- `secret_scan.py`: 1066 files and 9 secret values checked; no hits.

### Resume

1. After 00:00 VM time (08:00 UTC), rerun the 14 open benchmark cases on `0400751` or later. Report that rerun separately from 7/23 (first attempt) and 2/16 (run43).
2. Then run the metamorphic set, then the holdout last, then `runner/regression.py`.

## Milestone 30 — benchmark first attempt 7/23; eight general fixes; rerun pending

run42 ran the 23 benchmark cases once on `e062fa5`: **7/23 accepted on the first attempt** (b03, b09, b16, b17, b19, b22, b23). Each failure and its fix is listed in `docs/live-verification-v15/execution-ledger.md`. None of the fixes uses a benchmark topic, and each has a regression test on another subject.

### Fixes

| Commit | Defect (benchmark case) | Test |
| --- | --- | --- |
| `15ff888` | A writer redraft copied the server analysis paragraph verbatim; the near-duplicate gate stopped the report (b01). Echoed sentences are dropped. | `test_v15_analysis_echo.py` |
| `dfbf131` | `kVAR`, `VAh`, `varh`, Ω/Ohm and µ/μ prefixes were unknown analysis units (b02). | `test_v15_electrical_units.py` |
| `25c4408` | Analysis errors were too vague for the planning repair: over-long symbols (b07, b14), J/C declared as eV (b10). A bare conversion factor in a step whose declared unit also converts was applied twice, 2985601 t/a against 94.608 (b06); such steps are now rejected with guidance. The planning prompt states the symbol limit and the conversion-factor rule. | `test_v15_analysis_errors.py`, `test_v15_double_conversion.py` |
| `4a7a3cc` | Citation and URL together exceeded the 260-character reference width (b12). Citations are budgeted against the width minus the URL. | `test_v15_reference_width.py` |
| `ce4d8ce` | ₗ (U+2097) and other subscript letters missing from the fonts stopped the render (b15). | `test_v15_subscript_glyphs.py` |
| `96400ee` | A table cell kept an unsupported limit through claim recovery (b08). Its data row is removed; header cells and figure labels still fail closed. | `test_v15_cell_recovery.py` |
| `b02990f` | A cited measurement whose numbers are not in the source was fatal instead of recoverable (b13). First-person measurements still need a documented method, dataset and results. | `test_v15_attributed_measurements.py` |
| `0ee952d` | The academic repair was not told why its previous attempt was rejected, so it repeated it (b18). The repair prompt also asks for a source's result that differs from the textbook account to be attributed to that source (b05). Page-fit passes are logged (b11). | `test_v15_repair_feedback.py` |

Full pytest on `0ee952d`: 796 passed.

### Quota and projects

- `gemini-3-flash-preview` (20 requests a day per project) was exhausted on all eight keys by 22:27. Later cases ran on `gemini-helium`, `gemini-3.8-flash`, `gemini-3.5-flash` and the flash-lite models.
- For all 28 key pairs, one key succeeded after the other's daily 429 (`runner/project_pairs.py`), so the eight keys are in eight different projects.
- Quotas reset at 00:00 VM time (08:00 UTC).

### Resume

1. Rerun the 16 failed benchmark cases on `0ee952d` or later: b01, b02, b04–b08, b10–b15, b18, b20, b21. Report the after-fix rate separately from the 7/23 first attempt.
2. Then run the metamorphic set, then the holdout last. Run `ledger.py docs\live-verification-v15 runNN` after each run.

## Milestone 29 — multi-key failover; Dijkstra and printing accepted (10/10 matrix cases)

A fresh VM with eight configured Gemini keys took over from `a8b4130`. The sanitized key inventory, failover rules and per-call ledger are in `docs/live-verification-v15/execution-ledger.md` and `execution-ledger.json`.
- **Inventory** (one request per key): `GEMINI_API_KEY` is 429 (free-tier daily flash-lite quota until 00:00 / 08:00 UTC). Keys `_1` to `_7` return 200, so they are in other projects. Whether keys 1–7 share projects is unknown.

### Fixes (each with a regression test not tied to the sample topics)

- `ac94e1e`, per-key quota pauses. The router cooled a model for every key when one key returned 429, so one exhausted project stopped all keys for hours; this also caused run38's fallbacks to overloaded models. A 429, 401 or 403 now pauses only that key for that model. The router tries the next ready key and cools the model only when every key is paused. Logs show key fingerprints only. Tests: `tests/test_router_key_failover.py`; `test_gemini_three_keys_429_falls_back_to_next_model` now expects each key to be tried once.
- `d7a0f7f`, runner. Redacts every key variable and labels each traced API call with its key label. Adds `runner/key_inventory.py`.
- `3250b07`, review.
  - A citation on a sentence about the report's own aims, synthesis or limitations (printing blocks 3.3, 7.0 and 7.3, "[1, 2, 3]") can never be reviewed as published. When the reviewer classes every sentence carrying the unreviewed citations as scope, that is now a major citation-placement finding for the repair loop, instead of an endless "citation review missing" retry.
  - A reviewer quote that is exact apart from a leading or trailing "..." was rejected as unsupported (Dijkstra block 4.1; 12 of 1,542 saved quotes). Edge ellipses are stripped, and the rest must still appear contiguously in the source passage.
  - Tests: `tests/test_v15_citation_placement.py` (coral reefs) and `tests/test_v15_quote_excerpts.py` (drought physiology).
- Full pytest on `3250b07`: 762 passed.

### Live

| Run | Commit | Case | Result |
| --- | --- | --- | --- |
| run39 | `d7a0f7f` | dijkstra, printing | 0/2: the two review defects above |
| run40 | `3250b07` | printing | 200 (69.3 s) |
| run40 | `3250b07` | dijkstra | 200 (43.4 s) |

run40 is 2/2. No clipping or student-data credit; style similarity 0.957–0.979; scorecards pass with no audit errors (printing numerical accuracy N/A).
- Fill: printing has 21 body pages at 87.7–89.7%.
- Dijkstra's ordinary pages are in band. Its final body page (the conclusion, page 7) is 82.1–84.0%. The product's gate exempts the final body page from the 85% check (hard minimum 76%), and the contract measures ordinary body pages. Padding the conclusion would breach "never stretch paragraphs", so it is reported rather than changed.
- In run40 the reviewer reviewed printing's "[1, 2, 3]" sentences as published, with exact quotes showing each source's part in the synthesis, which is acceptable citation practice. The citation-placement repair applies when a reviewer classes them as scope.

run41 (`e6a1b82`, code as `3250b07`) re-exported Bayes, enzyme and truss on the latest layout: **3/3 returned 200** (42.9 s, 28.0 s, 51.7 s), with no clipping and scorecards passing.
- Fill: 58 of 63 body pages in band, 2 above 95%, 1 below 85%. The one below is truss classic page 9 at 84.4%, the same page and value as before. The page plan fixes the break before "1.3 Types and Structural Components", and Modern and Original render that page in band, so filling it in Classic would require stretching text.
- Enzyme's single student-data match is the disclaimer "this protocol does not report collected experimental measurements".

Matrix: **10/10 accepted, all with exports on `b92fc7a` or later**. Later changes touch only the provider router and the review validator, so earlier exports were not regenerated.

### Resume

1. Benchmark: copy `benchmark/benchmark-cases.json` to `run42\custom.json` and run its 23 IDs; then the metamorphic set; the holdout last.
2. After each run, run `ledger.py docs\live-verification-v15 runNN`.

## Milestone 28 — Bloom reviewer fix, fill-band layout fix; waiting for the quota reset

A single minimal `generateContent` request at 20:51 VM time on 27 Dec returned HTTP 200 (`gemini-3.5-flash-lite`, key length 53). The VM defines `GEMINI_API_KEY` and `GEMINI_API_KEY_1`, `_2` and `_3`, four distinct 53-character values. At 21:14:47 `gemini-3.5-flash-lite` returned 429: "Generate content requests per day limit exceeded on Free Tier", limit 500, "retry in 2h45m12s". Live calls stopped at 21:16 (run38 was stopped during bayes). **The quota resets at 00:00 VM time (UTC−8) on 28 Dec, which is 08:00 UTC.** One key check is scheduled for about 00:10 VM time (08:10 UTC). Application code: `b92fc7a`.

### Fixes (each with a regression test not tied to the sample topics)

- `b2da3dd`, focused absolute-claim check. Sentences that pair an absolute claim (never, always, guarantees, cannot, every) with an exception (may, can, occasionally, sometimes) get a narrow prompt. It names the outcome the claim rules out, the event the exception allows, what the system then does, and whether that is the same outcome. Each candidate is judged in two independent passes, and any incorrect verdict is a major finding for the repair loop. There are at most one or two candidates per report.
  - Live probes: the earlier reason-first prompt scored 21/24 on mixed sentences and missed the Bloom sentence in 3/3 rounds. The final prompt scored 23/24 (`runner/absolute_probe.py`). On the real plans the Bloom contradiction was flagged in 3/3 trials, while the enzyme and truss candidates were never flagged (`runner/absolute_cases_probe.py`).
  - Tests: `tests/test_v15_absolute_claims.py` (write-back cache and sorting examples).
- `b92fc7a`, fill band.
  - The layout chose the spacing whose last line landed nearest y = 754. On the audited frame that is about 94% for Modern but 95–96% for Classic and Original, because their content starts higher, so most overfull pages were Original. Each style now records where its content starts, and the layout aims the last line at 92% of the frame from there, never below the earlier target. Line spacing only gets tighter, so nothing is stretched to fill.
  - Offline 14-case matrix, 321 body pages (`fill-offline-matrix/`): above 95% fell from 53 to 10, in band rose from 182 to 225, below 85% unchanged at 53 (sparse offline fixtures).
  - Saved PDF renders were keyed by style and plan only, so resumed jobs kept layouts from older code. The key now includes a fingerprint of the PDF engine source.
  - Tests: `tests/test_v15_render_fill.py`.

### Live runs

| Run | Commit | Case | Result |
| --- | --- | --- | --- |
| run37 | `b2da3dd` | Bloom | 200 (80.8 s). Now reads "While this design avoids false negatives—ensuring that every visited URL is identified as such—false positives can occur, leading a crawler to skip unvisited resources" |
| run37 | — | Dijkstra | Stopped before it rendered: the uncommitted layout change was entering the working tree |
| run38 | `b92fc7a` | salt, Bloom, tidal, heat, lichen | 200 each (34.4 s, 38.2 s, 11.5 s, 98.1 s, 24.7 s) |
| run38 | `b92fc7a` | Dijkstra | 503: "9. Conclusion: Source 2 discusses approximate all-pairs shortest paths … not exact single-source path maintenance" (a real citation mismatch, not repaired within one request) |
| run38 | `b92fc7a` | printing | 503: the reviewer omitted required citation reviews (provider compliance) |
| run38 | `b92fc7a` | bayes | Stopped by the quota rule; enzyme and truss not run |

run38 completed 5/7 attempts. Fill on its exports: 78 body pages, 69 in the 88–95% band, 9 above, 0 below 85%. No clipping or font flags; style similarity 0.94–0.98. No student-data credit (heat's only match is the disclaimer). Scorecard: all seven categories pass with no audit errors (`run38/audit.json`).

### Acceptance status

8/10 matrix cases accepted:
- Fresh on `b92fc7a`: salt, Bloom, tidal, heat, lichen.
- Accepted on earlier commits whose content checks are unchanged: Bayes (`1db2a17`), enzyme (`ab4ee78`) and truss (`ab4ee78`). They are not yet re-exported with the new layout. Bayes has no absolute-claim candidate, and the enzyme and truss candidates passed 3/3 live trials.

Pending: Dijkstra and printing retries; Bayes, enzyme and truss re-exports on the final commit; then the benchmark, the metamorphic set and the holdout.

### Resume (after 00:00 VM time / 08:00 UTC)

1. `python C:\tmp\srit-v15\key_check.py` (one request).
2. `python -u C:\tmp\srit-v15\run.py C:\agent\repos\Srit-attendance- C:\tmp\srit-v15\run39 dijkstra,printing,bayes,enzyme,truss`.
3. Benchmark: copy `docs/live-verification-v15/benchmark/benchmark-cases.json` to `C:\tmp\srit-v15\bench1\custom.json` and run its case IDs with the same runner; then `metamorphic-cases.json`; `holdout-cases.json` last.

## Milestone 27 — updated key; stopped again by the shared daily quota

The updated `GEMINI_API_KEY` passed a single minimal `generateContent` check at 19:56 VM time on 27 Dec: HTTP 200 from `gemini-3.5-flash-lite`, key length 53. It shares its Google project's free-tier daily quota with the earlier key. From 20:03 `gemini-3.5-flash-lite` returned 429 again: "Generate content requests per day limit exceeded on Free Tier", limit 500. `gemini-3-flash`, `gemini-3.6-flash`, `gemini-3.8-flash` and `gemini-helium` returned 429 at their limit of 20. Only `gemini-3.1-flash-lite` still answered, and about one call in five timed out after 25 s. The provider's retry delays (for example "retry in 3h53m14s" at about 20:06) point to a **reset at 00:00 VM time (UTC−8) on 28 Dec 2026, which is 08:00 UTC**. All live requests stopped at 20:42; no live process is running. Application code is unchanged since `145fb9b`. `1db2a17` changed only tests and scripts.

### What ran (all synthetic, key from the environment only)

| Step | Result |
| --- | --- |
| Technical check recheck, real plans, batches of 8 (`tech_batch_probe.py`) | Dijkstra dense-graph error caught 2/2 rounds (fixed). Bloom "never misses an unvisited resource" missed 2/2 rounds |
| Bloom paragraph sent whole and as sentences (`tech_sentence_probe.py`) | Caught 1/2 rounds either way; a reason-first prompt variant (`tech_prompt_variant.py`) caught 0/3, so it was not adopted |
| run34 enzyme, truss (`ab4ee78`) | enzyme 200 (120.95 s); truss 503, technical finding (wind force against velocity) not repaired within one request |
| run35 truss retry (`ab4ee78`) | 200 (126.78 s); the wind sentence now reads "increase as a function of the projected area and wind velocity" |
| Live student tools (`ab4ee78`) | 5/5 passed: authentication, notes, attendance, assistant (54.4 s), presentations (85.2 s) |
| run36 final ten-case run (`1db2a17`) | 5/10 exported: bloom, tidal, heat (393.0 s), lichen, bayes. Dijkstra and salt: unsupported citation findings. Printing: technical check incomplete (timeouts). Enzyme and truss: the provider circuit breaker was open after the quota and timeouts, so repairs could not run |
| Regression 7 (`ab4ee78`) | pytest failed 5 tests: the VM defines `GEMINI_API_KEY_1`, which the tests did not clear, so they reached the live provider. Fixed in `1db2a17` |
| Regression 8 (`1db2a17`) | unittest, pytest, frontend-syntax, frontend, offline PDF/DOCX matrix and student tools all exit 0 |

### Accepted outputs on the current application code

6/10 matrix cases have a fresh export with no unresolved critical or major defect: tidal, heat, lichen and Bayes (run36), enzyme (run34) and truss (run35).

Not accepted:
- **Bloom** (run36 export): still contains "guarantees no false negatives, meaning the crawler never misses an unvisited resource". This is a major technical error that the flash-lite reviewer misses in most rounds. Catching it reliably needs a stronger reviewer model; a topic-specific rule is not allowed.
- **Dijkstra and salt:** their last exports are from run32, on `57b7efd`. Dijkstra's contains the dense-graph error, which the current check now catches.
- **Printing:** last export is run33, on `7fdcc78`.

Audit of the run34–36 exports:
- No clipping or font flags; cross-style word similarity 0.94–0.98.
- No report credits student data (heat's only match is the disclaimer "distinct from supplied data").
- Fill: 120 body pages; 70 in the 88–95% band, 47 above 95%, 1 below 85%. That page is truss Classic page 9 at 84.4%; the next heading and its first paragraph do not fit, and splitting them would orphan the heading.
- Scorecard (`run3x/audit.json`): every exported case passed all seven categories, with no audit errors and no unembedded fonts, and the Word text matched. Scores are 9.0–9.5, except research and references (7.2–9.2) and truss technical depth (8.0); numerical accuracy is N/A for lichen, Bloom and enzyme. The automated scorecard gives Bloom 9.5 for technical depth despite its error, so the manual audit decides acceptance.

### Not started (quota)

The 23-case benchmark, the metamorphic set and the 10-case holdout. Planning estimate (not measured): with about 40–100 requests per case, the 500-request daily flash-lite quota covers roughly 5–10 cases a day.

### Resume after 00:00 VM time (08:00 UTC) on 28 Dec

1. Restore as in milestone 26. The signing secret is read from `C:\cursor\stores\self\srit-v15\verification-session-secret`; on a new agent, copy it from the previous agent's store without printing it. Check the key with `python C:\tmp\srit-v15\key_check.py`.
2. Retry the failed cases from their checkpoints: `python -u C:\tmp\srit-v15\run.py C:\agent\repos\Srit-attendance- C:\tmp\srit-v15\run37 dijkstra,salt,printing`. Enzyme and truss need no rerun unless the application code changes.
3. Then the benchmark, the metamorphic set and the holdout, as in milestone 26.

## Milestone 26 — V15.1 resumed; stopped by the Gemini daily quota

Resumed from milestone 25 under the Platinum Elite contract (`docs/v15.1-acceptance-contract.md`). Application code: `145fb9b`. Stopped at about 19:16 VM time on 27 Dec 2026, when every Gemini model returned 429: `gemini-3.5-flash-lite` hit its free-tier limit of 500 requests a day, and `gemini-3-flash`, `gemini-3.6-flash`, `gemini-3.8-flash` and `gemini-helium` their limit of 20. The provider asked for a retry after about 4 h 46 min, around 00:05 VM time on 28 Dec. Nothing further can run live until then. No live process is running.

The VM was re-provisioned during this milestone (about 18:50). The checkout returned to the last pushed commit and `C:\tmp` was wiped, so the evidence for runs 28–31 is lost. Every fix was re-applied and pushed, and runs 32–33 were made after the reset. The signing secret now lives in the agent store (`C:\cursor\stores\self\srit-v15\verification-session-secret`, never committed).

### Live results (runs 32–33, synthetic inputs, key from the environment only)

| Case | Run | Commit | Result | Time |
| --- | --- | --- | --- | --- |
| Dijkstra (case study) | run32 | `57b7efd` | 200, 3 styles | 62.4 s |
| Bloom filters (case study) | run32 | `57b7efd` | 200 | 13.7 s |
| Tidal turbines (mini) | run32 | `57b7efd` | 200 | 27.3 s |
| Heat transfer (mini) | run32 | `57b7efd` | 200 | 109.2 s |
| Salt March (seminar) | run32 | `57b7efd` | 200 | 49.5 s |
| Lichen (case study) | run32 | `57b7efd` | 200 | 100.1 s |
| Bayes (case study) | run32 | `57b7efd` | 200 | 107.3 s |
| Printing press (seminar) | run33 | `7fdcc78` | 200 (run32: 503, opening summary too long; fixed in `729d957`) | 46.2 s |
| Catalase enzyme (case study) | run33 | `7fdcc78` | 503: "7.2 Benefits: The cited source passage does not establish this published claim" (run32: "invalid claim basis", fixed in `7fdcc78`) | 126.4 s |
| Truss (mini, 17 pages) | run32, run33 | `57b7efd`, `7fdcc78` | 503 both times: an absolute conclusion claim, heading "3.1 Trigonometric and Geometric Truss Models" not matching its section, an unsupported citation on page 9 | 127.3 s, 33.3 s |

Matrix success: 8/10 cases exported. Every failure is a recoverable 503 with work saved, refused by the review gate rather than exported with the defect.

Fill (`runner/fill_report.py`, the seven run32 exports, three styles each): 111 body pages; 69 in the 88–95% band, 40 at 95.0–97.2%, 0 below 85% (lowest 86.2%, Dijkstra Original). No clipping or font flags; cross-style word similarity 0.94–0.98.

### Defects found and fixed generally (each with a non-sample regression test)

- `0c59e41`: spelled-out decimals ("zero point eight") in prose are written as digits so the number gates can check them.
- `17aa186`: unsupported quantities in diagram labels and captions are sent to targeted claim recovery instead of failing the report (truss).
- `5695dad`: the review no longer caps claims at six when a section has more required citations (nine-citation sections).
- `7222490`, `57b7efd`: a dedicated technical-correctness check sends wrong complexity, physical behaviour and error-type claims into the repair loop as major findings. Numbers, arithmetic and server-verified results such as tension or compression are left to the server. A verdict whose boolean is omitted is read from its explanation.
- `729d957`: an overlong opening summary found after the independent review is repaired, as it already was before the review (printing).
- `7fdcc78`: a cited claim without a stated basis is reviewed as published, under the strictest source and quotation checks (enzyme).
- `145fb9b`: the run32 Dijkstra and Bloom exports still contained wrong sentences inside otherwise correct paragraphs: "For dense graphs where E approaches V², the efficiency advantage of the heap remains robust" and "no false negatives, meaning the crawler never misses an unvisited resource". Rerunning the check on the real plans in batches of 16 paragraphs (9000 characters) missed both sentences in every round (`runner/tech_batch_probe.py`), while batches of about eight short statements caught them (`runner/tech_probe.py`, 24/24). Batches are now limited to 8 statements and 3000 characters, and the prompt marks a statement incorrect when any one sentence is wrong. **Not yet verified live**: the quota ran out first.

### Tests

- `python -m pytest -q -p no:cacheprovider` on `145fb9b`: 731 passed, 61 subtests passed (229.8 s).
- Full offline regression (`regression6/`, on `57b7efd`): unittest, pytest, frontend-syntax, frontend, offline-pdf and student-tools all exit 0. It has not been rerun on `145fb9b`.
- Live student tools (`scripts/verify_student_tools.py --live`): not run yet; needs quota.

### Contract status

Not complete. Still to do: the live recheck of the technical-check fix (`tech_batch_probe.py dijkstra` and `bloom`, then rerun both cases); enzyme and truss retries; a final ten-case run on one commit; live student tools; the full regression on the final commit; the scorecard; the 23-case benchmark (`benchmark/benchmark-cases.json`); the metamorphic set (`metamorphic-cases.json`); then the 10-case holdout (`holdout-cases.json`). The run32 Dijkstra and Bloom exports contain the two technical errors above and do not count as accepted.

### Evidence

`run32/`, `run33/` (logs, responses, metrics, final reports for the eight exported cases), `regression6/`, refreshed `checkpoints/*.json.gz` for all ten cases, `attempts.json` (now 108 attempts), and the new helpers `runner/fill_report.py`, `runner/tech_probe.py` and `runner/tech_batch_probe.py`. `secret_scan` found no key or secret in 592 evidence files.

### Resume (after the quota resets)

1. Copy `docs/live-verification-v15/runner/*.py` and `custom.json` to `C:\tmp\srit-v15\`; decompress `checkpoints/*.json.gz` into `C:\tmp\srit-v15\checkpoints\<case>.json`. The signing secret is read from `C:\cursor\stores\self\srit-v15\verification-session-secret`.
2. Verify the technical check live: `python C:\tmp\srit-v15\tech_batch_probe.py dijkstra "Case Study" 2` and the same for `bloom`; both wrong sentences should be reported.
3. Rerun the matrix on the final commit: `mkdir C:\tmp\srit-v15\run34; copy C:\tmp\srit-v15\custom.json C:\tmp\srit-v15\run34\`, then `python -u C:\tmp\srit-v15\run.py C:\agent\repos\Srit-attendance- C:\tmp\srit-v15\run34 dijkstra,bloom,tidal,heat,salt,lichen,bayes,printing,enzyme,truss`.
4. Audit: `python C:\tmp\srit-v15\pagecheck.py C:\tmp\srit-v15\run34 <case>` and `python C:\tmp\srit-v15\fill_report.py C:\tmp\srit-v15\run34:<case> ...`.
5. Live student tools: `python scripts/verify_student_tools.py C:\tmp\srit-v15\tools --live`. Full regression: `python -u C:\tmp\srit-v15\regression.py C:\agent\repos\Srit-attendance- C:\tmp\srit-v15\regression7`.
6. Benchmark: copy `docs/live-verification-v15/benchmark/benchmark-cases.json` as `custom.json` into a new run folder and run its case IDs; then the metamorphic set; the holdout last.

## Milestone 25 — V15.1 live verification paused at a safe checkpoint

Paused on the user's request after run 27. No live process is running and no new live test was started after the pause. Application code: `c233aad`. All code changes are committed and pushed; this milestone adds only evidence and documentation.

### Live results (runs 16–27, `GEMINI_API_KEY` from the environment only)

51 live attempts through the real HTTP routes; 30 produced exports (status 200, all three styles, preview matches download). Every non-200 attempt was a recoverable 503 with work saved. Per-attempt records with commit, status, seconds and error: `docs/live-verification-v15/attempts.json`.

Final exports kept in the evidence folder (reports, `metrics.json`, `summary.json`):

| Case | Run | Commit | Result | Time |
| --- | --- | --- | --- | --- |
| Tidal turbines (mini, title only) | run26 | `c233aad` | 200, 12 pages × 3 styles | 74.02 s |
| Heat transfer (mini, title only) | run26 | `c233aad` | 200, 14 pages × 3 styles | 262.7 s (provider 503s and timeouts during the run) |
| Bloom filters (case study, title only) | run26 | `c233aad` | 200, 6 pages × 3 styles | 224.44 s |
| Catalase enzyme (case study, title only) | run26 | `c233aad` | 200, 9 pages × 3 styles | 44.92 s |
| Salt March (seminar, topic only) | run26 | `c233aad` | 200, 10 pages × 3 styles | 64.59 s |
| Dijkstra (case study, title only) | run25 | `c69429a` | 200, 8 pages × 3 styles | 88.93 s |

On the final commit `c233aad`, after every plan was reassembled with current code: run 26 passed 5/6 on the first attempt; Dijkstra failed in run 26 (164.3 s) and in its retry, run 27 (141.79 s), each time with the recoverable finding "Page 5, 5. Scope: The cited source passage does not establish this published claim." Dijkstra's last passing export is run 25 on `c69429a`; `c233aad` changes only positional references, multiplication signs and stale-plan handling, none of which affected its previous export. Earlier passes: run 20 on `10fec0f` passed 6/6.

Provider-side failures separated from defects: `gemini-3-flash` free-tier quota was exhausted (429, about 20 requests a day); 503 "high demand" and read timeouts on `gemini-3.8-flash`, `3.5-flash`, `3.5-flash-lite` and `3.1-flash-lite` (heat in run 26); 404 for retired `gemini-2.5-flash`. Reviews therefore ran mostly on flash-lite models.

### Defects found live and fixed generally (each with a non-sample regression test)

- `721b5ec`, `0906f8b`, `7302811`, `368e8f7`: compound engineering units after a solidus, restricted demonstrations with realistic arrays, template-slot placeholders in code, computed-claim labels in interpretive summaries (runs 16–17).
- `090543d`, `d3b0520`: one shared code-markup detector for planner and page audit; paragraphs that repeat a section's code listing are dropped.
- `55f858c`, `10fec0f`: review retries explain empty claim lists; section-prefixed statement IDs and omitted empty findings are accepted (runs 16–18).
- `6fb1621`: heading numbers such as "2.4" are no longer read as quantities ("Unsupported quantity 2.4 s", heat runs 17–18).
- `1d1461e`: Dijkstra lost its "7. Results & Benefits" chapter heading; a chapter heading followed by its own N.1 subsection is now valid.
- `93e3b6d`: one intermediate value was printed as 78.53975 and 78.5397 in the same worked analysis; reused values keep one precision.
- `b93ec04`: saved reviews are keyed by the review prompt, so changed criteria re-review; the prompt now asks for regime-correct performance claims, correct error-type consequences and conclusions limited to what was computed.
- `cc90d1c`: resumed jobs failed with an unrepairable "analysis missing or altered" after analysis notation changed; such saved plans are reassembled.
- `40ecec0`: tidal had two chapters titled "Operation and Analysis"; a model chapter title that repeats another chapter falls back, and saved plans with repeated titles are reassembled.
- `c69429a`: prose printed "C = E * ln(V) / ln(2)"; binary-operator asterisks become ×.
- `c233aad`: Bloom said "implementation provided below" with the code above; unnumbered "below/above" references to code, figures and tables point to the actual side.

### Tests

- `python -m pytest -q -p no:cacheprovider` on `c233aad`: 695 passed, 61 subtests passed (233.16 s).
- Not run on `c233aad` (pending): the full offline regression `python -u C:\tmp\srit-v15\regression.py C:\agent\repos\Srit-attendance- C:\tmp\srit-v15\regression5` (last full pass: `a911cd0`, milestone 24) and the live student-tools check `python scripts/verify_student_tools.py <out> --live`.

### Page review of the final exports

Every page of the final exports was rendered to images (`pagecheck.py`, contact sheets) and the text extracted for all three styles. No clipping or font flags; cross-style word similarity 0.94–0.98. Numbers agree between code, analysis, tables, diagrams and prose (tidal 78.53975 m², 628932 W, 251573 W, 201258 N; heat q1 6.9204 W/m², q2 4.8309 W/m², ratio 0.69807; Bloom P1 0.0081937, P2 0.00019587 with code m = 10000, k = 7; Dijkstra C1 1000000, C2 49829, ratio 20.069). All six inputs are title or topic only; no report credits student data (the only pattern matches are disclaimers: enzyme "does not report collected experimental measurements", heat "distinct from supplied data").

### Remaining defects (not fixed)

- Factual errors the flash-lite reviewer passed even with the stricter prompt. Dijkstra: "For dense graphs where E approaches V², the efficiency advantage of the heap remains robust" and "optimal performance bounds in sparse and dense graphs alike" (a binary heap is O(V² log V) on dense graphs). Bloom: "no false negatives, meaning the crawler never misses an unvisited resource", and a conclusion claiming the analysis demonstrated memory compression (it computed false-positive rates). Tidal conclusion: promotional wording ("thermodynamically sound"). A deterministic fix would need topic-specific rules, which are not allowed; this needs a stronger reviewer model when `gemini-3-flash` quota is available.
- Dijkstra needs more than one request after reassembly: its Scope paragraph citing source [2] takes three repair rounds, and `enforce` allows two per request (`max_repairs=2`). Retrying continues from the saved repair state (passed in runs 23 and 25, failed in 26 and 27).
- Heat: Chapter 2 literature review has four one-sentence subsections with generic headings ("First Source Comparison"), leaving page 10 about 40% empty.
- A sentence quoting a published measurement without its own citation fails the measured-claims gate (tidal run 22: "± 2.5% during 90 second test durations"); a retry redrafts it.

### Evidence (`docs/live-verification-v15/`, no keys, no signing secret, synthetic inputs only)

- `run16/` … `run27/`: `run.log`, `revision.json`, gzipped HTTP responses and model responses, per-case `summary.json`, `failures.json`, `error.txt`, `metrics.json`, `unsupported-*.txt` diagnostics; final PDF/DOCX reports in `run26/{tidal,heat,bloom,enzyme,salt}/reports` and `run25/dijkstra/reports`.
- `checkpoints/*.json.gz`: resumable checkpoints after run 27 for all six cases. Dijkstra's holds the unresolved review state for the next retry.
- `runner/`: `run.py` and the audit helpers used here (`pagecheck.py`, `student_scan.py`, `collect_evidence.py`, `pack_checkpoints.py`, `drop_assembled.py`, `review_trace.py` and others). `secret_scan` found no key or secret in 454 files.

### Resume

1. Copy `docs/live-verification-v15/runner/*.py` and `custom.json` to `C:\tmp\srit-v15\`; decompress `checkpoints/*.json.gz` into `C:\tmp\srit-v15\checkpoints\<case>.json`. Signed checkpoints need the same signing secret (`C:\tmp\srit-v15\verification-session-secret`, never committed); on another machine, reports are reassembled from earlier stages.
2. Retry Dijkstra: `mkdir C:\tmp\srit-v15\run28; copy custom.json C:\tmp\srit-v15\run28\`, then `python -u C:\tmp\srit-v15\run.py C:\agent\repos\Srit-attendance- C:\tmp\srit-v15\run28 dijkstra`.
3. Review pages: `python C:\tmp\srit-v15\pagecheck.py C:\tmp\srit-v15\run28 dijkstra` and `python C:\tmp\srit-v15\student_scan.py run28 dijkstra`.
4. Live student tools: `python scripts/verify_student_tools.py C:\tmp\srit-v15\tools --live`.
5. Offline regression: `python -u C:\tmp\srit-v15\regression.py C:\agent\repos\Srit-attendance- C:\tmp\srit-v15\regression5`.
6. Collect evidence: `python C:\tmp\srit-v15\collect_evidence.py C:\agent\repos\Srit-attendance- 28 28 dijkstra=run28` and `python C:\tmp\srit-v15\pack_checkpoints.py C:\agent\repos\Srit-attendance- dijkstra`.

## Milestone 24 — custom cases in the HTTP-route verifier (V15.1 phase 8, offline part)

Commit `a911cd0` lets `scripts/verify_assignment_pdfs.py` run arbitrary titles or topics, notes, report types, page counts and branches through the real HTTP routes.

- JSON file or inline JSON, repeatable: `--custom cases.json` or `--custom '[{"name": "glacier", "kind": "mini", "pages": 14, "topic": "...", "notes": "...", "mode": "title", "course": "...", "branch": "CIVIL"}]'`. An object keyed by case name is also accepted.
- One case from flags: `--topic "..." [--name custom] [--kind mini|caseStudy|seminar] [--pages N] [--course ...] [--mode title|topic] [--notes ...] [--branch ...]`.
- Validation matches the route: mini 12–24 pages, case study 6–18, seminar 9; topic 3–240 characters; notes up to 4,000 characters; unknown fields, duplicate names and built-in names are rejected. Custom cases need `--live`, because offline content exists only for the bundled fixtures. They can be mixed with built-in cases through `--case`.
- Each run writes `summary.json` with `successRate` as passed/attempted cases, the failed case names and the custom inputs.
- `python -m pytest -q tests/test_assignment_verification_cli.py`: 22 passed.
- Full offline regression on `a911cd0` (`python -u C:\tmp\srit-v15\regression.py C:\agent\repos\Srit-attendance- C:\tmp\srit-v15\regression4`) passed all six checks: unittest 139 tests OK in 30.2 s; pytest 589 passed and 61 subtests passed in 242.06 s; frontend syntax; frontend 11 of 11; offline PDF/DOCX matrix 14/14 cases in all three styles with matching preview and download (137.66 s); offline student tools.
- Not yet done: the live ten-case matrix, 20+ subject benchmark, holdout and metamorphic runs need `GEMINI_API_KEY`, which is not present in this VM's environment.

## Milestone 23 — run 15 failures and Bloom defects fixed offline (V15.1 phase 1)

Commits `e189412`, `c944555`, `c04b385`, `2a8c2ca`, `a331cc9` and `17b124c`. None has been verified live yet, because `GEMINI_API_KEY` is unavailable in this VM.

- Dijkstra (`e189412`): the restricted interpreter now evaluates lambdas, dict comprehensions, f-strings, key functions, map and filter, bit operations and allow-listed `heapq`, `math` and `collections` members, still without compiling or executing generated code. Unsupported syntax is rejected statically, including in branches that never run. Test: `tests/test_v15_algorithm_sandbox.py`.
- Heat transfer, title only (`c944555`, `c04b385`): statements that describe the report itself are scope claims, not user-supplied data; text crediting student, survey, field or measured data without notes remains blocking. Quantitative topics need verified analysis even when notes exist (the planning loophole is removed), and effect or comparison topics must recalculate a changed case. Tests: `tests/test_v15_claim_basis.py`, `tests/test_v15_quantitative_requirements.py`.
- Tidal page 11 (`2a8c2ca`): a page holding a verified calculation and its table fits about 30 prose words per section beside a diagram and about 120 without one. Such pages now drop the diagram, and the sentence-safe overflow fallback removes the measured shortfall in one pass. A synthetic overlong analysis page recovers in one repair at 93–95% fill in all three styles, keeping the calculation and table. Test: `tests/test_v15_analysis_page_capacity.py`.
- Bloom filters (`a331cc9`): prose decimals that quote a verified value must be correctly rounded (the saved export's 0.00019 for 0.00019587 is now a major finding; published values in notes or sources are exempt); code may not loop a different number of times than an analysis parameter (the saved code's three hashes against k = 7 is detected); feedback edges the page never explains are removed from architecture diagrams; indexed symbols display as m₂ instead of `mIndex2`. Test: `tests/test_v15_bloom_consistency.py`.
- Offline audit of the enzyme and Salt March exports (`17b124c`): a dated episode retold with the same people or places is now a repetition finding; proposed experiments may not claim that variation stems strictly from the studied factor or that the design eliminates ambiguity; analysis inputs and steps need descriptive names; the planning prompt limits keyword-sharing sources from other fields (such as the modern sodium-intake source in Salt March) to one brief legacy point. Test: `tests/test_v15_historical_repetition.py`.
- Remaining audit findings, left to the AI reviewer because bag-of-words similarity cannot separate them from legitimate overlap: paraphrased repetition in Salt March (word overlap about 0.23) and the repeated antioxidant description and practicum framing in the enzyme report. Salt March also omits core events (Dandi, the arrests). These saved exports predate the fixes and must be regenerated live.
- Offline audit commands use `C:\tmp\srit-v15\auditall.py`, which replaces the evidence-signature check because the original signing secret was not transferred; it is never used for live runs.

## Milestone 22 — completed run 15

Previous handoff commit: `7457db2`. Live application code remains `7c30506`; run 15 used `072dcb2`, which differs only in review-response recovery and documentation.

- Command: `python -u C:\tmp\srit-v15\run.py C:\tmp\srit-v15\live C:\tmp\srit-v15\run15 bloom,enzyme,tidal,heat,dijkstra,salt`. The process has finished.
- Bloom filters: 200, 83.08 s. Catalase enzyme experiment: 200, 451.88 s. Salt March: 200, 34.2 s, 10 pages in all three styles with matching preview and download. Enzyme and Salt March exports have not yet received a detailed content or visual review.
- Tidal turbine: 503, 69.11 s. Page 11 content is too long; this also failed in run 14.
- Heat transfer: 503, 110.1 s. The abstract on page 6 and conclusion on page 14 attributed claims to student data although the input contained only a title.
- Dijkstra: 503, 2.71 s. The executable example failed with `Unsupported expression`.
- Evidence and latest checkpoints are saved in `docs/live-verification-v15/`. Seven of ten cases now have exports.
- Next: fix the three failures generally, add regression tests, retry tidal, heat and Dijkstra, reassess earlier reports, verify live presentations and assistant, audit every page, run full regression and CI, and prepare the final scorecard. Do not merge or deploy.

## Milestone 21 — paused for transfer to another agent

The user requested a status update to continue on another agent. Latest application commit: `7c30506`. The following commit saves verification evidence in `docs/live-verification-v15/`, including exported PDFs and DOCX files, metrics, responses, failure records, regression results and compressed checkpoints. No API key or signing secret is included. Signed evidence may need to be regenerated on another machine because the original local signing secret was not transferred.

- Run 15 (`072dcb2`, `C:\tmp\srit-v15\run15`) completed Bloom filters in 83.08 s: six pages in all three styles. Visual inspection of all 18 pages found readable layouts. Remaining content issues: the Benefits section truncates 0.00019587 to 0.00019 instead of rounding to 0.00020; the code uses three hash functions while the diagram and analysis use seven; the architecture diagram adds an unexplained feedback loop; several sections are brief or repetitive.
- Run 15 continued with enzyme, tidal, heat, dijkstra and salt. Gemini returned temporary 503 errors and timeouts. Check the latest process state before starting another run on the same machine.
- Five of ten live cases have produced exports: bridge (run 7), printing (run 8), lichens (run 9), Bayes (run 14) and Bloom filters (run 15). Printing, lichens and Bayes still have known content defects; the bridge also has some repetitive prose.
- Remaining cases without exports: tidal turbine, heat transfer, Dijkstra, catalase enzyme experiment and Salt March.
- Next: finish those five cases, repair and revalidate earlier reports, run live presentation and assistant checks with `python scripts/verify_student_tools.py <path> --live`, audit every page, run the full regression and CI, and publish the final before/after scorecard. Do not merge or deploy.
- To resume on another machine, copy `docs/live-verification-v15/runner/*.py` and `custom.json` into `C:\tmp\srit-v15\`, decompress checkpoints into `C:\tmp\srit-v15\checkpoints\`, and copy `custom.json` into a new output directory. Adjust Windows paths if needed. Command: `python -u C:\tmp\srit-v15\run.py <repo> <output> <comma-separated cases>`. Full offline regression: `python C:\tmp\srit-v15\regression.py <repo> <output>`. The last full regression, on `078b7ed`, passed all six checks.

## Milestone 20

Commit `7c30506` recovers complete review responses in which the reviewer wrote a malformed statement field. Truncated responses remain rejected.

- Run 14 (`078b7ed`, `C:\tmp\srit-v15\run14`) finished with only Bayes successful. Salt failed after 39.21 s because the reviewer used a prefixed statement identifier; two earlier Salt review responses also contained malformed statement fields.
- `python -m pytest -q tests/test_v15_review_identifiers.py --disable-warnings --tb=short -p no:cacheprovider`: 3 passed.
- Run 15 started on `072dcb2` in `C:\tmp\srit-v15\run15`: bloom, enzyme, tidal, heat, dijkstra, salt, resuming saved checkpoints.
- Next: inspect run 15, reassess earlier reports, and run live presentation and assistant checks.

## Milestone 19

Commit `8b88145` resolves reviewer references such as `statement:2.1#1` to the exact statement in the same section, preserving the reviewer's findings.

- Run 14 (`078b7ed`, `C:\tmp\srit-v15\run14`): heat failed after 288.67 s because independent review remained incomplete. The retry response prefixed statement identifiers with `statement:`.
- `python -m pytest -q tests/test_v15_review_identifiers.py tests/test_v15_review_consistency.py tests/test_v15_academic.py --disable-warnings --tb=short -p no:cacheprovider`: 49 passed, 5 subtests passed.
- Next: finish run 14 and retry failed cases from checkpoints. Live presentation and assistant checks remain.

## Milestone 18

Commit `f208b67` reduces scorecard ratings when the independent review records content defects. The offline export audit also reruns current deterministic checks and includes newly detected defects.

- `python scripts/audit_academic_exports.py C:\tmp\srit-v15\run14`, with the local verification signing secret: the saved Bayes report's academic presentation and technical depth scores changed from 9.5 to 5.0 because of three newly detected major findings. All three styles retained embedded fonts and matching DOCX paragraphs.
- `python -m pytest -q` on the test files referencing the scorecard and `tests/test_v15_integration.py`: 7 passed.
- Full regression on `078b7ed` (`C:\tmp\srit-v15\regression3`) completed with all six checks passing.
- Next: finish run 14 and retry failed cases from checkpoints. Live presentation and assistant checks remain.

## Milestone 17

Commit `709d613` requires archival excerpts to discuss the main subject and, for later accounts, the requested historical period. It also discloses when only a later archival account was retrieved.

- `python -m pytest -q tests/test_v15_evidence_regressions.py tests/test_v15_academic.py --disable-warnings --tb=short -p no:cacheprovider`: 49 passed, 12 subtests passed.
- `python C:\tmp\srit-v15\archive_check.py`: the previous printing and Salt March archival results were rejected; a French Revolution archival text was returned, with poor optical character recognition.
- An experimental Wikisource fallback returned unsuitable or incomplete metadata and was removed before this commit.
- Next: finish run 14 and retry failed cases from checkpoints. Gemini is returning per-minute rate limits and temporary unavailability. Live presentation and assistant checks remain.

## Milestone 16

Commit `5f794ce` flags interpretive sections that retell a named example from an earlier section and proposed studies that claim their controls ensure the isolation of confounding variables.

- `python -m pytest -q tests/test_v15_historical_repetition.py tests/test_v15_protected_layout.py tests/test_v15_academic.py tests/test_v15_integration.py --disable-warnings --tb=short -p no:cacheprovider`: 49 passed, 5 subtests passed.
- The saved printing checkpoint was checked with `python C:\tmp\srit-v15\debugprint.py`; the repeated example on page 8 was detected.
- Next: finish run 14 and retry failed cases from checkpoints. The earlier printing report also retained an irrelevant archival source that planning had rejected; current code removes rejected sources before writing. Live presentation and assistant checks remain.

## Milestone 15

Commit `a9c6afe` makes concurrent Gemini requests wait for an ongoing model recovery check before retrying.

- Run 14 (`078b7ed`, `C:\tmp\srit-v15\run14`): enzyme failed after 88.98 s with a recoverable provider error. Concurrent requests returned immediately while another request was checking a model.
- `python -m pytest -q tests/test_v15_provider_probe.py tests/test_resume_router.py --disable-warnings --tb=short -p no:cacheprovider`: 15 passed.
- Next: finish run 14 and retry failed cases from checkpoints. Earlier reports still contain repetitive prose. Live presentation and assistant checks remain.

## Milestone 14

Commit `5e4fea2` requires planned Python examples to call their functions and assert a result, repairs saved code examples that fail this check, retains permitted repairs when a response also proposes changes to protected or unrelated blocks, and flags duplicate calculation tables.

- Run 14 (`078b7ed`, `C:\tmp\srit-v15\run14`): Dijkstra failed after 149.63 s. Its code defined a function that was never called and contained an unsupported lambda. The reviewer questioned the complexity analysis, and a repair was discarded because it also changed protected or unrelated content.
- `python -m pytest -q tests/test_v15_code_demonstration.py tests/test_v15_academic.py tests/test_v15_protected_layout.py tests/test_v15_integration.py tests/test_v15_review_consistency.py --disable-warnings --tb=short -p no:cacheprovider`: 60 passed, 1 failed, 5 subtests passed. The new test used an identical copy of the protected table.
- After changing that test to a table with different labels, `python -m pytest -q tests/test_v15_code_demonstration.py --disable-warnings --tb=short -p no:cacheprovider`: 6 passed.
- Next: finish run 14 and retry failed cases from checkpoints. Earlier reports still contain repetitive prose. Live presentation and assistant checks remain.

## Milestone 13

Commit `98fc2b4` gives verified calculations their own heading when they follow an introductory, objective, scope or background section. Independent review now flags paragraphs that repeat several verified calculations and Benefits sections that do not explain a benefit.

- Run 14 (`078b7ed`, `C:\tmp\srit-v15\run14`): Bayes completed in 129.17 s and rendered seven pages in all three styles, with matching preview and download. Artifacts: `C:\tmp\srit-v15\run14\bayes`. Its calculations were correct, but they appeared under Scope, and the Results and Benefits sections repeated them.
- `python -m pytest -q tests/test_v15_protected_layout.py tests/test_v15_integration.py`: 8 passed.
- `python C:\tmp\srit-v15\checkbayes.py` detected the repeated calculations and the unanswered Benefits section in the saved Bayes report.
- Next: finish run 14, then retry tidal and Bloom filters from checkpoints. The saved Bayes, bridge, printing and lichen reports still contain repetitive prose. Live presentation and assistant checks remain.

## Milestone 12

Commit `1aa40ae` preserves verified calculations during overflow and density repairs, recomputes saved analyses when resuming, verifies grouped review citations against each attributed source, and flags proposed studies that claim their controls guarantee attribution.

- Run 14 (`078b7ed`, `C:\tmp\srit-v15\run14`): tidal failed after 64.07 s because page 11 overflowed; the shortening responses also removed calculation substitutions. Bloom failed after 10.82 s because a saved analysis retained the old variable `m2`, which was interpreted as square metres.
- `python -m pytest -q tests/test_v15_protected_layout.py tests/test_v15_academic.py tests/test_v15_integration.py tests/test_v15_review_consistency.py tests/test_claim_recovery.py --disable-warnings --tb=short -p no:cacheprovider`: 63 passed, 5 subtests passed.
- Full regression on `078b7ed` started in `C:\tmp\srit-v15\regression3`; unittest passed in 29.16 s.
- Next: finish run 14, then retry tidal and Bloom filters from checkpoints. Earlier bridge, printing and lichen reports still contain academic weaknesses. Live presentation and assistant checks remain.

## Milestone 11

Commit `32882f8` supports natural and binary logarithms, parenthesized compound units and Celsius input conversion, combines intermediate calculations when an analysis exceeds five steps, removes the redundant parent heading in case studies, removes an unsupported sentence when its repair fails and other sentences remain, and expands reviewer excerpts containing ellipses into the exact contiguous report text.

- Run 13 (`a68a8a1`, `C:\tmp\srit-v15\run13`) failed for all seven attempted cases: tidal 110.92 s and salt 69.7 s (incomplete review), bloom 113.0 s (Gemini unavailable), bayes 88.79 s (orphaned heading), dijkstra 8.39 s (unsupported logarithm), enzyme 37.86 s (claim repair), heat 14.86 s (compound units).
- `python -m pytest -q tests/test_v15_compound_analysis.py tests/test_v15_logarithms.py tests/test_claim_recovery.py tests/test_v15_integration.py tests/test_v15_review_consistency.py tests/test_v15_notation_units.py tests/test_v15_academic.py`: 76 passed, 1 failed because removing a middle sentence left a double space; 5 subtests passed.
- After fixing that spacing, `python -m pytest -q tests/test_v15_compound_analysis.py tests/test_claim_recovery.py -p no:warnings`: 18 passed.
- Next: resume the live matrix in `C:\tmp\srit-v15\run14`. The saved salt history draft contains repetitive prose and an unrelated discussion of salt fortification. Earlier bridge, printing and lichen reports also need content reassessment. Live presentation and assistant checks remain.

## Milestone 10

Commit `57d9d89` replaces the trigonometry example's chapter title during planning for other subjects, uses planned subject-specific subsection headings, repairs specialized headings that do not match their sections, accepts exact statement identifiers returned in the reviewer's claim field, and treats reviewer findings about missing source support as major.

- Run 13 (`a68a8a1`, `C:\tmp\srit-v15\run13`): tidal generated a rendered draft, but independent review was incomplete after 110.92 s. The reviewer placed statement identifiers in the claim field. The draft also used the unrelated chapter title "Trigonometric Models in Engineering", and the reviewer marked insufficient citation support as minor.
- `python -m pytest -q tests/test_v15_review_consistency.py tests/test_v15_academic.py tests/test_v15_integration.py tests/test_v15_live_regressions.py tests/test_v15_foundational_equations.py --tb=short --disable-warnings -p no:cacheprovider`: 63 passed, 5 subtests passed.
- Full regression on `a68a8a1`: `python -m unittest discover -v` passed.
- Next: continue the live matrix, then regenerate saved drafts that contain the earlier heading problem. Gemini requests are experiencing timeouts, 503 responses and daily quota limits.

## Milestone 9

Commit `a68a8a1` compares verified analysis tables using equivalent display notation, distinguishes indexed variables from physical units, supports labeled count units, returns repairable errors for unknown units, and uses planned captions to separate compact figure captions from following paragraphs.

- Run 12 (`c8d6fa3`, `C:\tmp\srit-v15\run12`): tidal failed after 55.37 s because display conversion changed `v^3` to `v³`; bloom failed after 22.42 s because the variable `m2` was read as square metres; bayes and dijkstra failed with HTTP 500 on count units. Interrupted during enzyme.
- `python -m pytest -q tests/test_v15_notation_units.py tests/test_caption_wrap.py tests/test_v15_live_regressions.py tests/test_v15_academic.py tests/test_v15_evidence_regressions.py tests/test_v15_integration.py --tb=short --disable-warnings -p no:cacheprovider`: 75 passed, 2 failed because of errors in new tests; 8 subtests passed.
- After correcting those tests, `python -m pytest -q tests/test_v15_notation_units.py tests/test_caption_wrap.py --tb=short --disable-warnings -p no:cacheprovider`: 15 passed.
- Offline normalization and algorithm cases passed in all three styles, with matching preview and download. Artifacts: `C:\tmp\srit-v15\capture2`.
- Gemini provider identity was confirmed, and the Gemini models endpoint returned HTTP 200.
- Next: run 13 live matrix in `C:\tmp\srit-v15\run13` and full regression in `C:\tmp\srit-v15\regression2`. Remaining limitations: earlier bridge, printing and lichen reports contain repetition; several live topics, live presentation and assistant checks remain.

## Milestone 8

Commit `c7357a3` renders flow diagrams vertically when a page has spare room, restoring page utilization lost when horizontal flow diagrams became more compact. Commit `c8d6fa3` displays large calculated integers with full precision, accepts correctly converted percentages of verified fractions, retries invalid numerical-claim repairs once, lets reviewers select exact report statements, requires probability analysis for probabilistic software, and separately reviews foundational symbolic equations.

- `python -m pytest -q tests/test_v15_live_regressions.py tests/test_claim_recovery.py tests/test_v15_evidence_regressions.py tests/test_v15_academic.py tests/test_v15_integration.py --tb=short --disable-warnings -p no:cacheprovider`: 70 passed, 1 failed because the new test assumed review dictionary order; 8 subtests passed.
- After correcting that test, `python -m pytest -q tests/test_v15_foundational_equations.py tests/test_v15_live_regressions.py tests/test_v15_integration.py tests/test_pdf_contracts.py::test_trignometry_topic_vs_exact_title_and_long_titles tests/test_pdf_contracts.py::test_invalidation_on_edit_cross_owner_privacy_and_special_chars tests/test_tools_full.py::test_ai_key_missing_mocked_privacy_and_edit_rerender --tb=short --disable-warnings -p no:cacheprovider`: 19 passed.
- `python -m pytest -q tests/test_v10_upgrades.py --tb=short --disable-warnings -p no:cacheprovider`: 9 passed.
- Full regression on `8069c50` (`python -u C:\tmp\srit-v15\regression.py C:\tmp\srit-v15\work C:\tmp\srit-v15\regression1`): unittest 138 tests, 3 failures; pytest 431 passed, 6 failed; frontend syntax and 11 frontend tests passed; offline PDF matrix failed for archive, normalization and algorithm; offline student tools passed.
- Run 11 (`917abca`, `C:\tmp\srit-v15\run11`): tidal failed after 56.16 s (rounded large result); bloom failed after 62.0 s (reviewer copied source text into the claim field); bayes failed after 27.45 s (percentage conversion and invalid repair); dijkstra failed after 166.2 s (standard symbolic equation). Interrupted during enzyme to apply fixes.
- Run 12 started on `c8d6fa3` in `C:\tmp\srit-v15\run12`.

## Milestone 7

Commit 9b23598 accepts published quantities when the same statement cites the verified source, distinguishes numeric lists in code from citations, requires archival sources to match the main subject, removes rejected sources before writing, and returns recoverable errors for failed AI generation. Commit 917abca accepts correctly rounded calculated values, preserves mathematical functions and Greek letters during cleanup, recognizes verified analysis equations, removes unsupported extra equations, and preserves intermediate precision in displayed calculations.

- python -m pytest -q tests/test_v15_evidence_regressions.py tests/test_v15_academic.py tests/test_v15_integration.py --tb=short --disable-warnings -p no:cacheprovider: 50 passed, 8 subtests passed in 10.93 s.
- Run 9 (d2da64c): tidal failed after 23.58 s; bloom failed after 46.7 s; lichen completed and rendered in all three styles. The lichen report resumed an older draft and still contains repetition and overly strong statements about controls.
- Run 10 (9b23598): tidal failed after 26.1 s; bloom failed after 31.08 s because arithmetic repair changed a verified calculation.
- Run 11 started on 917abca in C:\tmp\srit-v15\run11: tidal, bloom, bayes, dijkstra, enzyme, salt, heat.

## Milestone 6

Commit d2da64c supports subscript-style calculation symbols and inequality checks, reports specific reasons for unsupported code, preserves verified analysis during planning repairs, separates truss arrows from legends, reduces unused space in flow diagrams, and uses one color for single-series charts. It also numbers case-study results and benefits, names the final seminar page as a conclusion, accepts exact ordered source fragments separated by ellipses, and flags proposed studies that present projected results as findings.

- python -m pytest -q tests/test_v15_academic.py tests/test_v15_integration.py --tb=short --disable-warnings -p no:cacheprovider: 41 passed, 5 subtests passed in 10.98 s.

## Additional live attempts

- Run 7 completed the bridge in 27.3 s from saved checkpoints: 17 pages in each of the three styles.
- Run 8 on `aa39a91`: tidal failed after 18.41 s (calculation symbols and inequality); bloom failed after 29.88 s (unsupported code); lichen failed after 179.4 s (independent review). Printing completed in 62.27 s in all three styles, but its prose is repetitive and largely lacks primary-source analysis. The run was interrupted during heat transfer to apply the fixes.
- Run 9 started on d2da64c for tidal, bloom and lichen in C:\tmp\srit-v15\run9.
- Probes of additional stronger Gemini models returned quota errors, unavailability or timeouts. Live generation currently depends on lite models.

## Milestone 5

Commit `d4473d5` gives the independent reviewer an explicit list of citations required for each block and allows one additional review attempt when the preceding attempt completed some sections.

- `python -m pytest -q tests/test_v15_academic.py tests/test_v15_integration.py --tb=short --disable-warnings -p no:cacheprovider`: 37 passed, 5 subtests passed in 10.75 s.

## Milestone 4

Commit `26fd11a` rebuilds a resumed report from earlier checkpoints when its saved evidence signature is no longer valid after a process restart. The live runner now keeps a stable local signing secret across verification processes.

- `python -m pytest -q tests/test_v15_integration.py --tb=short --disable-warnings -p no:cacheprovider`: 2 passed in 10.39 s, including an interrupted generation and recovery test.

## Milestone 3

Commit `b44761b` saves each completed section review when another section's review is incomplete, detects paragraphs that repeat earlier content, and rejects additional unsupported assurances of safety.

- `python -m pytest -q tests/test_v15_academic.py tests/test_v15_integration.py tests/test_ppt_reliability.py --tb=short --disable-warnings -p no:cacheprovider`: 62 passed, 5 subtests passed in 23.12 s.

## Milestone 2

Commit `5ec2558` preserves verified analysis tables, records table quantities with their units, keeps replacement tables consistent with column widths, and compares calculated content independently of whitespace. Plans with malformed or altered analysis tables are rejected before checkpointing, and invalid saved plans are rebuilt from earlier stages. PDFs use an embedded font as the initial font. `scripts/audit_academic_exports.py` audits exported files.

- `python -m pytest -q tests/test_v15_academic.py tests/test_v15_integration.py --tb=short --disable-warnings -p no:cacheprovider`: 35 passed, 5 subtests passed in 8.89 s. Both offline integration cases now render successfully through independent review.

## Milestone 1

Commit `38b16db` adds prewriting objectives, a verified research ledger, multi-step calculations, truss analysis and diagrams, independent report review with targeted repairs, presentation and assistant claim checks, and an explicit seminar exhibit-page policy.

- `python -m pytest -q tests/test_v15_academic.py tests/test_ppt_reliability.py tests/test_pdf_contracts.py::test_ai_min_max_page_boundaries_and_overflow_repair --tb=short --disable-warnings -p no:cacheprovider`: 56 passed, 5 subtests passed.
- `node --check static/tools/assignments.js`: passed.
- Existing tests retain coverage of the previous pipeline through `tests/legacy_pipeline.py`; `tests/test_v15_academic.py` and `tests/test_v15_integration.py` enable V15.

## Live attempts

All attempts below are for the 17-page steel truss bridge:

| Attempt | Time | Result |
| --- | --- | --- |
| `C:\tmp\srit-v15\run1` | 69.26 s | Failed: the planning model omitted the required truss analysis. Planning now retains valid objectives and repairs only the missing analysis. |
| `C:\tmp\srit-v15\run2` | 83.39 s | Failed: a chart based on calculated member forces lacked supporting prose on its page. Charts can now be rebuilt from verified analysis. |
| `C:\tmp\srit-v15\run3` | 65.36 s | Failed: recovery replaced the verified truss table and left incompatible column widths. Fixed in `5ec2558`. |
| `C:\tmp\srit-v15\run4` | 105.7 s | Failed with recoverable HTTP 503: independent review was incomplete. The verified truss table was preserved and all three styles rendered. Some Gemini requests timed out or returned 503. |
| `C:\tmp\srit-v15\run5` | 0.05 s | Failed because the new verification process could not verify the previous process's evidence signature. The runner now preserves its signing secret. |
| `C:\tmp\srit-v15\run6` | 70.58 s | Failed with recoverable HTTP 503: the reviewer omitted one citation in the conclusion. Completed section reviews were saved. |
| `C:\tmp\srit-v15\run7` | — | Started on `d4473d5`. |

Google Search grounding returned quota errors, and some Gemini models timed out or returned 503.

## Next step

Check `C:\tmp\srit-v15\run12\run.log`. The resumable runner is `python -u C:\tmp\srit-v15\run.py C:\agent\repos\Srit-attendance- <new-output-directory> <cases>`; it stores per-case checkpoints in `C:\tmp\srit-v15\checkpoints`. Copy `C:\tmp\srit-v15\custom.json` into `custom.json` in the output directory. Continue with remaining live cases, then presentations and the assistant.

## Remaining limitations

Full live acceptance, visual auditing, full regression testing and CI for V15 have not been completed.

---

# SRIT V14 Elite — live verification

Integration branch: `cursor/student-tools-reliability-895f`, pull request #2. Nothing has been merged or deployed. `GEMINI_API_KEY` was available in the process environment and was used for live generation; its value was not printed. Live generation now works across all three report types and all three PDF styles. The reports still require academic editing before submission, so this verification does not establish an ELITE or 10/10 rating.

## Final regression checks

Run on Windows after the fixes in `7534c11`.

| Check | Result |
| --- | --- |
| `python -m unittest discover -v` | 90 tests passed in 27.071 s |
| `python -m pytest -q --tb=short --disable-warnings tests/` | 387 passed, 1 warning, 49 subtests passed in 206.69s |
| `node --test tests/assignment_preview.test.js tests/draft_recovery.test.js tests/notes_assistant_ui.test.js` | 11 passed |
| `python scripts/verify_assignment_pdfs.py --cases all <output-directory>` | 42 PDFs, 498 pages, 42 DOCX files; 129.71 s |
| `python scripts/verify_student_tools.py <output-directory>` | authentication: passed, notes: passed, attendance: passed, assistant: skipped, presentations: skipped |

`.github/workflows/ci.yml` runs Python and frontend regression tests on Ubuntu and Windows, plus offline report verification in all PDF styles and offline student-tool checks on Ubuntu. It runs for pull requests, pushes to `main`, and manual dispatch. It does not deploy.

## Live artifacts

The latest successful live report for each topic is saved in the repository with synthetic student details. Each live generation was rendered in Modern, SRIT Classic and SRIT Original.

- Steel Truss Bridge — Mini Project: [Modern](docs/live-verification/truss/truss-modern.pdf), [Classic](docs/live-verification/truss/truss-classic.pdf), [Original](docs/live-verification/truss/truss-original.pdf), [Word](docs/live-verification/truss/truss-modern.docx)
- Tidal Stream Turbines — Mini Project: [Modern](docs/live-verification/tidal/tidal-modern.pdf), [Classic](docs/live-verification/tidal/tidal-classic.pdf), [Original](docs/live-verification/tidal/tidal-original.pdf), [Word](docs/live-verification/tidal/tidal-modern.docx)
- Bloom Filters — Case Study: [Modern](docs/live-verification/bloom/bloom-modern.pdf), [Classic](docs/live-verification/bloom/bloom-classic.pdf), [Original](docs/live-verification/bloom/bloom-original.pdf), [Word](docs/live-verification/bloom/bloom-modern.docx)
- Lichens — Case Study: [Modern](docs/live-verification/lichen/lichen-modern.pdf), [Classic](docs/live-verification/lichen/lichen-classic.pdf), [Original](docs/live-verification/lichen/lichen-original.pdf), [Word](docs/live-verification/lichen/lichen-modern.docx)
- Movable Type Printing — Seminar: [Modern](docs/live-verification/printing/printing-modern.pdf), [Classic](docs/live-verification/printing/printing-classic.pdf), [Original](docs/live-verification/printing/printing-original.pdf), [Word](docs/live-verification/printing/printing-modern.docx)
- Presentations: [Tidal stream turbines](docs/live-verification/presentations/presentation-1.pptx), [Printing press](docs/live-verification/presentations/presentation-2.pptx)
- [All attempts, scorecards, page-fill measurements, DOI checks and file hashes](docs/live-verification/results.json)

## Live report attempts

The first attempt was the 17-page **Design and Analysis of a Steel Truss Bridge** Mini Project. Failed attempts led to general fixes before the next run. The interrupted `matrix` run produced no report and is not counted.

| Run | Commit | Case | Generation time (s) | Result |
| --- | --- | --- | ---: | --- |
| initial | before live fixes | truss | 36.62 | HTTP 422: Display equation is not documented in the notes or verified sources. |
| second | before live fixes | truss | 56.90 | HTTP 422: The AI returned an incomplete section. Click Generate again to resume. |
| third | 4a539de | truss | 121.33 | Passed |
| live | 2987d6d | bloom | 11.15 | HTTP 422: Automatic research could not verify enough relevant sources after retries. Please try again later. No manual references are required. |
| live | 2987d6d | lichen | 126.18 | HTTP 422: The AI returned an incomplete section. Click Generate again to resume. |
| live | 2987d6d | printing | 9.22 | HTTP 422: Automatic research could not verify enough relevant sources after retries. Please try again later. No manual references are required. |
| live | 2987d6d | tidal | 79.22 | Passed |
| live | 2987d6d | truss | 105.96 | Passed |
| final | 73d583d | bloom | 128.31 | Passed |
| final | 73d583d | lichen | 68.20 | Passed |
| final | 73d583d | printing | 64.76 | HTTP 422: Missing paragraphs for Introduction. Regenerate this section. |
| final | 73d583d | tidal | 31.99 | HTTP 422: Content on page 10 is too long. Shorten it and regenerate. |
| latest | 8fb53b8 | printing | 131.80 | Passed |
| latest | 8fb53b8 | tidal | 74.00 | Passed |
| latest | 8fb53b8 | truss | 176.48 | Passed |
| postfix | 32848f0 | truss | 178.93 | Passed |

## Root causes fixed

- Equivalent equations and verified quantities were rejected or replaced incorrectly. Equation matching now accepts equivalent notation, and table rows containing unsupported values are removed as complete rows.
- Google Search grounding quota errors disabled models for ordinary generation. Grounding failures are now separated from text-generation availability, and model failover handles timeouts and service outages.
- Research returned too few or poorly focused sources for unfamiliar topics. Source discovery was broadened, and ranking now favors the requested subject, context and historical period.
- Malformed JSON delimiters and misplaced pages caused otherwise usable reports to fail. Bounded recovery now repairs these structures while rejecting incomplete content.
- Overflow recovery discarded useful shortened paragraphs or failed entirely. It now retains valid shortened paragraphs and removes unrequested supplementary code when necessary.
- Subject classification, code-language labels and diagram legends were inconsistent. These now follow the requested subject, and passive structures no longer receive unrelated process diagrams.
- Summaries could disagree with the body. Mini-project summaries are rewritten from the completed body, and rewritten summaries are retained across a wider range of paragraph lengths.
- Academic review was marked incomplete when the reviewer also returned findings for context blocks. Extra findings for known context blocks are ignored; every requested block is still required.
- Generated units and exponents now use consistent superscripts. Claims that an illustrative result satisfies an undocumented acceptance limit are replaced with a statement that the limit must still be checked.
- Offline report verification called the live AI provider when credentials were present. Offline verification now stays offline.

## Independent content and visual audit

The text of every successful live report was read, and rendered pages were inspected in all three styles. The three styles share the generated content.

- **Steel truss bridge, final live run:** 17 pages. The calculation 120,000 N / 1,500 mm² = 80 MPa is correct. The report explains global equilibrium, the method of joints and the method of sections, and notes that member counting alone does not establish stability. It does not calculate forces in individual members of a complete truss. The abstract and worked example claimed that the stress met an allowable limit without giving that limit; the subsequent general fix addresses this claim. Some unit notation was inconsistent and was also addressed afterward. Page 16 has more open space than the other body pages: measured fill was 84.7% Modern, 81.5% Classic and 80.1% Original. Other body pages were between 92.9% and 97.8%. The load-transfer diagram on page 13 does not show a clear single path from the deck to the bearings.
- **Tidal stream turbines:** 12 pages. The later report uses sources about tidal stream turbines; the earlier one focused too narrowly on breakwaters, used an unsuitable diagram and mislabeled Python as SQL. The later calculation, 0.5 × 1,025 × 20 × 2.5³ × 0.4 = 64,062.5 W, is correct. The later report still emphasizes specialized shallow-water modeling, and its body paragraphs are short. One diagram label was abbreviated to "Power Gen".
- **Bloom filters:** 6-page Case Study. The Python insertion and membership code is logically consistent and correctly labeled. The report omits the false-positive probability formula, overstates cache efficiency, and describes hash tables as slow. The conclusion discusses deletion and saturation instead of summarizing the study, and one diagram says "Hash Hashing".
- **Lichens:** 6-page Case Study with detailed notes. It proposes control sites and discusses weather, bark chemistry and sampling. It correctly states that no field measurements were collected. Some statements overstate how consistently the protocol removes confounding effects, and the proposed acid wash needs justification because washing can alter the measured metals.
- **Movable type printing:** Seminar requested as 9 pages; the PDF has 10 because of the exhibit page. It distinguishes primary evidence from later interpretations and compares printers, religious institutions and readers. It repeats the same Roman missal example, makes some broad generalizations, and has no dedicated conclusion. Its first source concerns Chinese movable type in 1715–1819; historical source ranking was changed afterward.
- **Citations:** All 19 distinct DOI references from the successful live reports resolve through Crossref or OpenAlex to matching titles. Existence of a publication does not establish that every cited sentence is supported by it. Some citations support only general statements, and the retrieved evidence is mainly abstracts.
- **Layout:** No overlapping or cut-off text was observed in the inspected PDFs. Institutional front matter, declarations and evaluation pages retain their template spacing. The final evaluation pages of Case Studies and Seminars have open space below the signature lines.

## Live scorecards

Automated scores are capped at 9.5. They measure layout and detectable content properties and are often higher than the separate academic review score. No report is rated 10/10.

| Run / report | Pages | Presentation | Typography | Utilization | Diagrams | Numerical | Depth | Research | Academic review |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| third / truss-modern | 17 | 9.5 | 9.5 | 9.5 | 9.0 | 9.5 | 9.5 | 8.3 | incomplete |
| third / truss-classic | 17 | 9.5 | 9.5 | 9.5 | 9.0 | 9.5 | 9.5 | 8.3 | incomplete |
| third / truss-original | 17 | 9.5 | 9.5 | 9.5 | 9.0 | 9.5 | 9.5 | 8.3 | incomplete |
| live / tidal-modern | 12 | 9.5 | 9.5 | 9.5 | 9.0 | unassessed | 8.8 | 8.0 | 7.7 |
| live / tidal-classic | 12 | 9.5 | 9.5 | 9.5 | 9.0 | unassessed | 8.8 | 8.0 | 7.7 |
| live / tidal-original | 12 | 9.5 | 9.5 | 9.5 | 9.0 | unassessed | 8.8 | 8.0 | 7.7 |
| live / truss-modern | 17 | 9.5 | 9.5 | 9.5 | 9.5 | 9.5 | 8.1 | 8.2 | 6.1 |
| live / truss-classic | 17 | 9.5 | 9.5 | 9.5 | 9.5 | 9.5 | 8.1 | 8.2 | 6.1 |
| live / truss-original | 17 | 9.5 | 9.5 | 9.5 | 9.5 | 9.5 | 8.1 | 8.2 | 6.1 |
| final / bloom-modern | 6 | 9.5 | 9.5 | 9.5 | 9.0 | unassessed | 8.5 | 8.0 | 7.4 |
| final / bloom-classic | 6 | 9.5 | 9.5 | 9.5 | 9.0 | unassessed | 8.5 | 8.0 | 7.4 |
| final / bloom-original | 6 | 9.5 | 9.5 | 9.5 | 9.0 | unassessed | 8.5 | 8.0 | 7.4 |
| final / lichen-modern | 6 | 9.5 | 9.5 | 9.5 | 9.0 | unassessed | 8.6 | 8.0 | 7.2 |
| final / lichen-classic | 6 | 9.5 | 9.5 | 9.5 | 9.0 | unassessed | 8.6 | 8.0 | 7.2 |
| final / lichen-original | 6 | 9.5 | 9.5 | 9.5 | 9.0 | unassessed | 8.6 | 8.0 | 7.2 |
| latest / printing-modern | 10 | 9.5 | 9.5 | 9.5 | 9.0 | unassessed | 7.3 | 8.2 | 4.6 |
| latest / printing-classic | 10 | 9.5 | 9.5 | 9.5 | 9.0 | unassessed | 7.3 | 8.2 | 4.6 |
| latest / printing-original | 10 | 9.5 | 9.5 | 9.5 | 9.0 | unassessed | 7.3 | 8.2 | 4.6 |
| latest / tidal-modern | 12 | 9.5 | 9.5 | 9.5 | 9.0 | 9.5 | 8.6 | 8.0 | 7.1 |
| latest / tidal-classic | 12 | 9.5 | 9.5 | 9.5 | 9.0 | 9.5 | 8.6 | 8.0 | 7.1 |
| latest / tidal-original | 12 | 9.5 | 9.5 | 9.5 | 9.0 | 9.5 | 8.6 | 8.0 | 7.1 |
| latest / truss-modern | 17 | 9.5 | 9.5 | 9.5 | 9.0 | 9.5 | 8.1 | 8.0 | 6.1 |
| latest / truss-classic | 17 | 9.5 | 9.5 | 9.5 | 9.0 | 9.5 | 8.1 | 8.0 | 6.1 |
| latest / truss-original | 17 | 9.5 | 9.5 | 9.5 | 9.0 | 9.5 | 8.1 | 8.0 | 6.1 |
| postfix / truss-modern | 17 | 9.5 | 9.5 | 9.5 | 9.0 | 9.5 | 9.5 | 8.2 | incomplete |
| postfix / truss-classic | 17 | 9.5 | 9.5 | 9.5 | 9.0 | 9.5 | 9.5 | 8.2 | incomplete |
| postfix / truss-original | 17 | 9.5 | 9.5 | 9.5 | 9.0 | 9.5 | 9.5 | 8.2 | incomplete |

## Live student tools

All five checks in `python scripts/verify_student_tools.py --live <output-directory>` passed at `edf4190`.

- **Authentication:** Registration, isolation between accounts, logout, rejection of revoked sessions, rejection of a wrong password, and login passed.
- **Notes:** PDF upload, search, shared download, preview, page rendering, rating, rejection of invalid uploads, and owner-only deletion passed.
- **Attendance:** Homepage, tool pages, origin protection, a synthetic college attendance response, and restricted diagnostics passed.
- **Academic assistant:** Calculated 18 J for a 4 kg object at 3 m/s and 72 J in the follow-up at doubled speed. It declined to invent an SRIT examination date. Private history and clearing passed.
- **PowerPoint:** Generated a six-slide Cobalt deck and a five-slide Emerald deck with live AI. Editing, slide regeneration, cross-account access denial, previews and editable exports passed. Both decks contain speaker notes, and all shapes are within the slide boundaries. The tidal deck overstates predictability as "100% predictability" and gives some numerical design ranges without sources.

## Remaining limitations

- The Gemini free tier returned quota errors for Google Search grounding. Several models timed out or returned 503 errors, so most successful generation used Flash-Lite models. Generation times varied from about 68 to 179 seconds for successful reports.
- Live coverage includes Mini Project, Case Study and Seminar reports on five topics. It does not include every topic in the default live verification matrix.
- The final live bridge report was generated at `32848f0`. The subsequent review, notation and acceptance-claim fixes were verified with automated tests, without another live generation.
- Generated prose can still be repetitive, and model-written sections can drift from their headings. Human academic review remains necessary.
- Attendance was tested with a synthetic college response. DOCX and PowerPoint files were checked programmatically; PowerPoint and LibreOffice were unavailable for visual rendering.
- Do not merge to `main` or deploy until the user has reviewed these results.

---

# Previous handoff: integrated offline verification

# SRIT Student Tools reliability — integrated verification

Integration branch: `cursor/student-tools-reliability-895f`, based on `e6d789cc2dff21549272eb50a18868d4aa5d23bd`. Nothing has been deployed. The portal has not been classified as ELITE because live AI generation and academic review remain outstanding.

## Integrated work

- Shared reliability framework: classified failures, safe errors, durable checkpoints, bounded retries, provider limits, metrics, privacy filtering, session revocation, and verified backup and restore.
- Accounts and templates: account recovery, login throttling, explicit guest-work transfer, transactional template publishing, and accessible account controls.
- Reports: subject-aware evidence, independent seven-category scorecards, PDF and editable DOCX exports, and recovery of report previews after reloading.
- Notes Sharing Hub, Academic AI Assistant, and editable PowerPoint generation: all parallel work is integrated.
- Browser fixes: report generation continues polling after clearing the previous preview; the account modal shows only the relevant sign-in or signed-in controls and keeps keyboard focus inside; assistant drafts persist for the current tab and are cleared on sign-out; mobile navigation shows every tool.

## Verification on Windows

| Check | Result |
| --- | --- |
| `python -m unittest discover -v` | 87 tests passed in 26.404 s |
| `python -m pytest -v tests/` | 356 passed, 49 subtests passed in 203.35 s |
| `node --test tests/assignment_preview.test.js tests/draft_recovery.test.js tests/notes_assistant_ui.test.js` | 11 passed |
| `python scripts/verify_assignment_pdfs.py C:\tmp\srit-final\offline` | 12 PDFs, 156 pages, and 12 DOCX files passed; 32.9 s including rendering and verification |
| Additional subject fixtures with `--cases` | 30 PDFs, 342 pages, and 30 DOCX files passed; 96.72 s including rendering and verification |
| `python scripts/verify_assignment_pdfs.py --live C:\tmp\srit-final\live` | Blocked: no configured AI provider |

A subsequent fix renders shared PDF notes as images with page navigation on narrow screens. After integrating it, 36 notes regression tests and 11 frontend tests passed. Browser checks confirmed PDF previews and navigation at 375, 900, and 1280 pixels.

Browser verification with fictional data covered report preview, download, reconnection after reload, account registration, password changes and recovery, guest-work transfer, assistant notices and draft persistence, notes, presentations, and the attendance homepage. Desktop and mobile layouts were checked.

## Live verification still required

`GEMINI_API_KEY` was checked again and is unavailable in the current process and in the Windows User and Machine environments. Its value was not printed. All progress is committed.

After resuming in an environment with the secret, check availability without printing the value, verify Gemini connectivity, and run `python scripts/verify_assignment_pdfs.py --live <output-directory>`. The default live matrix now starts with the 17-page Mini Project **Design and Analysis of a Steel Truss Bridge** and includes title-only and detailed-notes inputs across engineering, databases, algorithms, mathematics, experimental science, and humanities. Use `--case truss` to run only the bridge report.

## Offline scorecards

The following are Modern-style results. Every report was also generated in SRIT Classic and SRIT Original. Automated scores are capped at 9.5, and every scorecard requires human academic review. The additional subject reports use deterministic fixtures containing some repeated tables and generic comparison figures; they do not establish the quality of live AI writing. Some fixture pages have unused space, including page 16 of the Modern steel truss report. DOCX files were checked programmatically; they were not visually rendered in Microsoft Word or LibreOffice.

| Report | Pages | academic presentation | typography and alignment | page utilization | diagrams and charts | numerical accuracy | technical depth | research and references |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| orders-modern | 24 | 8.0 | 9.5 | 9.5 | 9.5 | 8.7 | 9.5 | 6.5 |
| policy-modern | 9 | 9.5 | 9.5 | 9.5 | 9.5 | 8.9 | 9.5 | 6.5 |
| survey-modern | 9 | 9.5 | 9.5 | 9.5 | 9.5 | 7.3 | 9.2 | 6.5 |
| archive-modern | 10 | 9.5 | 9.5 | 9.5 | 9.5 | unassessed | 8.0 | 6.5 |
| truss-modern | 17 | 9.5 | 9.5 | 9.5 | 9.5 | 9.5 | 9.5 | 7.1 |
| truss-detailed-modern | 17 | 9.5 | 9.5 | 9.5 | 9.5 | 9.5 | 9.5 | 7.1 |
| motor-modern | 16 | 9.5 | 9.5 | 9.5 | 9.5 | 9.5 | 9.5 | 6.9 |
| normalization-modern | 9 | 8.5 | 9.5 | 9.5 | 9.0 | unassessed | 9.5 | 6.5 |
| algorithm-modern | 12 | 9.5 | 9.5 | 9.5 | 9.5 | unassessed | 9.5 | 6.5 |
| mathematics-modern | 9 | 8.5 | 9.5 | 9.5 | 9.0 | 9.0 | 8.3 | 6.8 |
| experiment-modern | 9 | 8.5 | 9.5 | 9.5 | 9.5 | unassessed | 9.5 | 6.5 |
| humanities-modern | 10 | 9.5 | 9.5 | 9.5 | 9.0 | unassessed | 9.5 | 6.5 |
| title-only-modern | 6 | 8.5 | 9.5 | 9.5 | 9.0 | 9.0 | 8.3 | 6.9 |
| detailed-notes-modern | 9 | 8.5 | 9.5 | 9.5 | 9.0 | unassessed | 9.5 | 6.5 |

## Local response times

Ten sequential requests per path to the local server on Windows. These measurements exclude browser rendering and production network latency.

| Path | HTTP status | Median (ms) | Maximum (ms) |
| --- | ---: | ---: | ---: |
| `/` | 200 | 15.4 | 18.2 |
| `/tools/assignments` | 200 | 15.6 | 23.4 |
| `/tools/notes` | 200 | 15.8 | 19.2 |
| `/tools/assistant` | 200 | 14.1 | 16.0 |
| `/static/tools/shell.js` | 200 | 15.5 | 16.5 |
| `/static/tools/tools.css` | 200 | 15.5 | 16.7 |

Do not deploy without approval.

---

# Previous handoff (historical)

# SRIT V11 — Stable Named-ID Graphs & Bounded Local Recovery

Branch `fix/v11-graph-and-recovery` is based on `origin/main` (`068775d27e9b000bde591fffc04c4f9733c3f8b6`). `main` and the production deployment remain untouched pending review.

Implementation commits:

- `6012a17e73ef9c8cee2f79dc71b80a15f6be4843` — named-ID architecture graphs, coordinate-free routing, and bounded local recovery
- `d9ad36779c25b8a3b7717b498f60de9a2c0b2452` — outer-margin route detours so architecture edges stay off cards, plus Windows verification support

## Root cause fixed (`Page group 7: Invalid node index`)

- **`portal/pdf_engine/academic.py` (`graph`)**: Replaced fragile positional grid-index coupling with stable named node IDs (`nodes: [{"id": "...", "label": "..."}]`, `edges: [{"from": "...", "to": "...", "type": "power|data|feedback"}]`). Deterministically normalizes valid legacy zero-based string-node graphs to the same canonical named-ID structure (idempotent) while strictly rejecting 1-based, negative, out-of-range, float, boolean, missing, stringified-numeric (`"0"`), positional-int-on-named-nodes, mixed-mode, unknown, or ambiguous endpoints. Never blindly subtracts 1, clamps indices, drops edges, or invents components. Enforces full topology before layout (3–8 nodes, 1–14 typed edges, connected component, no self-loops, no duplicate or conflicting reverse non-feedback edges, and every `"feedback"` edge closing a directed forward loop). Removed the artificial 2D grid-adjacency rule so legitimate nonadjacent edges are valid.
- **`portal/pdf_engine/graphics.py`**: Separated graph semantics from render coordinates. Added a coordinate-free layout optimizer and 90° orthogonal edge router supporting adjacent edges (with parallel offset for antiparallel power+feedback pairs), same-row outer bypass tracks, cross-row center corridor lanes, outer-margin detours when corridor polylines would cross, `line()`-based `dashed_poly()` (compatible with the `checkpoints.py` replay whitelist without `setDash`), styled component cards, optional title, and legend. `architecture_route_conflicts()` reports crossings, collinear overlaps, and box hits.
- **`portal/pdf_engine/planner.py`**:
  - Updated the Step 3 `architecture` prompt schema and `_figure_repair_schema_hint()` to prefer stable named node IDs and remove grid-adjacency instructions.
  - Upgraded `_checked_figure()` to up to 2 bounded targeted local repairs (preserving page prose, caption, title, and chart series; passing exact `problem`, `attemptNumber`, `previousErrors`, `expectedSchema`, and `existingComponents`; failing closed on exhaustion without regenerating the report).
  - Moved `_polish_fig()` into `_parse_diagram()` so truncated diagram labels fail inside `_checked_figure()` and repair locally.
  - Added `_resolve_named_or_zero_based()` for ER/State diagrams and ER cardinality normalization (`1:M -> 1:N`, `M:1 -> N:1`, `M:N -> N:M`).
  - Hardened `_parse_optional_table()`, wrapped `_page_defect_reason()` table/equation/code checks in `try/except ValueError`, removed the stale 85s cutoff in `_regenerate_unique_table()`, raised the display equation limit to 135 chars, and excluded non-rendered graph identifier keys (`id`, `from`, `to`) from `RAW_LATEX_RE` scanning in `validate_plan_v4_guards()`.
- **`portal/pdf_engine/quality_gate.py`**: Updated `_polish_fig()` and `_audit_plan_content()` to polish and verify printed node labels for canonical named-ID architecture figures.
- **`portal/ai_provider.py`**: Hardened `_parse_llm_json_lenient()` (strips UTF-8 BOM, bounded missing-comma recovery, safe recovery of missing commas between JSON string array items, still rejecting truncated JSON).
- **`main.py`**: Skips the Unix-only `resource` import so Windows verification hosts can collect tests. `get_memory_rss_mb()` returns `0.0` when `resource` is unavailable.
- **`tests/test_academic.py` and `tests/test_v11_graph_and_recovery.py`**: Updated `test_graph` for coordinate-independent routing and added regression coverage for named-ID graphs, legacy normalization, antiparallel power+feedback, malformed endpoint rejections, Page group 7 bounded recovery, JSON/table/ER/state recovery, multi-style strict PDF audits, complex-route conflict checks, and FastAPI preview/download byte equality.

## Verification

Commands were run on the Windows verification host with Python 3.12.10 after commit `d9ad36779c25b8a3b7717b498f60de9a2c0b2452`.

- `node --check static/tools/assignments.js && node --test tests/draft_recovery.test.js`: **PASS (3/3)**
- `python -m unittest discover -s tests -v`: **PASS (87 tests in 28.050s, OK)**
- `python -m pytest -v tests/`: **PASS (173 passed, 49 subtests passed in 130.10s, 0 failures)**. One Starlette deprecation warning from `fastapi.testclient`.
- Offline portal verifier: `python scripts/verify_assignment_pdfs.py C:\tmp\v11_verify` (Windows path used for `/tmp/v11_verify`). Exit code 0. All 12 reports (156 pages) passed strict audit, printed SQL checks, PDFium preview match, and preview/download byte equality:
  - `C:\tmp\v11_verify\reports\orders-{modern,classic,original}.pdf` — Mini Project, 24 pages
  - `C:\tmp\v11_verify\reports\policy-{modern,classic,original}.pdf` — Case Study, 9 pages
  - `C:\tmp\v11_verify\reports\survey-{modern,classic,original}.pdf` — Case Study, 9 pages
  - `C:\tmp\v11_verify\reports\archive-{modern,classic,original}.pdf` — Seminar, 10 pages because two synthetic exhibit attachments add a page

## Automated 7-category scorecards

These are `score_pdf_v10` layout scores from the offline audits. Every portal PDF scored **10.0** in academic presentation, typography and alignment, page utilization, diagrams and charts, numerical accuracy, technical depth, and research and references, with 0 warnings. `academicPass` is `null` and `academicReview.status` is `unreviewed` on every audited PDF. A 10.0 layout score is not academic acceptance and is not a live-generation result.

| Report | Pages | Min ordinary span % | Mean ordinary span % |
| --- | ---: | ---: | ---: |
| orders-modern | 24 | 90.04 | 93.15 |
| orders-classic | 24 | 86.76 | 91.54 |
| orders-original | 24 | 85.43 | 90.69 |
| policy-modern | 9 | 89.13 | 92.11 |
| policy-classic | 9 | 88.52 | 92.02 |
| policy-original | 9 | 86.97 | 89.84 |
| survey-modern | 9 | 91.76 | 92.79 |
| survey-classic | 9 | 91.10 | 93.72 |
| survey-original | 9 | 88.47 | 92.85 |
| archive-modern | 10 | 88.17 | 90.56 |
| archive-classic | 10 | 87.57 | 90.22 |
| archive-original | 10 | 86.23 | 88.85 |

Sample renders under `C:\tmp\v11_figures\reports\` also audited `ok=true` with the same seven 10.0 category scores and 0 warnings. The coherent Induction Motor write-up is `motor12-{modern,classic,original}.pdf` (12 pages; min/mean ordinary span 93.47/93.99, 91.48/94.19, 94.01/95.19). Architecture figure PNGs are under `C:\tmp\v11_figures\arch-*.png`. Contact sheets are under `C:\tmp\v11_verify\sheets\`.

## Visual inspection

Rendered and inspected high-resolution PNGs for architecture figures in `modern`, `classic`, and `original`: 3-node, 4-node, 5-node, 6-node closed-loop Induction Motor with nonadjacent supply-to-motor bypass and PI-to-inverter feedback, 7-node, 8-node, and antiparallel power+feedback. After the outer detour, the 8-node Stage 1 to Stage 6 edge runs down the left margin and across the bottom channel without crossing the corridor edge. Motor and report pages show arrows stopping on card borders, readable labels, and no box-cutting routes.

Also inspected Mini Project, Case Study, and Seminar pages in all three styles, including `C:\tmp\v11_figures\pages\` and the portal contact sheets. Portal seminar page 10 is the evaluation and references page after the exhibit page; content sits in the upper half with open space below the signature lines, and the strict audit still passed. Local seminar sample renders without exhibit attachments are 9 pages. Original-style chapter titles that exceed the line width wrap onto a second underlined line; the wrapped words remain fully visible.

`mini-motor`, `case-motor`, and `seminar-motor` are layout fixtures: they keep the sample prose and swap in the Induction Motor title and architecture figure. Their body text still describes the original sample topic. They are not coherent Induction Motor reports. Use `motor12` for a topic-consistent motor report.

## Live Gemini blocker

`get_ai_provider_status()["configured"]` is `False` and `geminiKeyCount` is `0`. Runtime `GEMINI_API_KEY`, `GOOGLE_API_KEY`, `OPENAI_API_KEY`, and `GEMINI_API_KEYS` are unset. No app secrets are available to this workspace. Live generation was not run. No live PDFs, live scorecards, or live source-accuracy results exist for this milestone. `C:\tmp\v11_live` was not created.

## Remaining review items

- Keep `main` and production untouched until this branch is reviewed.
- Re-run `python scripts/verify_assignment_pdfs.py --live /tmp/v11_live` only after a development Gemini key is configured, then inspect those live pages independently, including unfamiliar topics and the Induction Motor report in Mini Project, Case Study, and Seminar across all 3 styles.
- Automated scores do not certify submission readiness.
- Earlier milestone notes remain in git history on `origin/main` and prior commits. They describe superseded graph-index behavior and must not be treated as the current V11 contract.
