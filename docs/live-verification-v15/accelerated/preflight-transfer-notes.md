# Worker notes at the transfer checkpoint

Unedited working notes. Gate verdicts here are proposals by individual workers. Later notes supersede earlier ones, and local scratch paths no longer exist.

<!-- academic.md -->

## Academic preflight, round 5

Branch `pf-academic`: merged `cursor/srit-recovery-speed-universe-98a1` (455a6d2) -> 1af7a1f (frozen). Zero live calls. Nothing pushed.

### Can the gate pass?

**G04 still cannot pass, because EVID-MODEL needs a live measurement or explicit owner acceptance.** EVID can now pass. G10's mutation rows are unchanged and can pass.

| Row | Status |
|---|---|
| EVID | VERIFIED_OFFLINE (was CONTAINED_ONLY) |
| EVID-MODEL | CONTAINED_ONLY |
| EVID-POLARITY, REVIEW-19, MUTATE, MUTATE-SURVIVORS | VERIFIED_OFFLINE |

### Change

`portal/pdf_engine/edit_guards.py` runs last in `claim_guards.conflict` and compares what changed in a close restatement, so a qualifier shared by both texts no longer disables the check. It covers dropped hedges, added or removed negation on any verb, and items exchanged within a sentence (polarity, population, dates including months, decades and centuries, and uncertainty). `relation_guards` also recognises a few more ways of keeping a hedge, such as "permitted" and "infer".

Every refusal uses an existing repairable reason. Seven new cases go through the repair loop in `tests/test_v15_edit_guards.py`. `GUARDS` stays `claim-guards-v6`.

### Held-out measurement

A separate agent wrote 240 synthetic items before development. I froze the code at 1af7a1f, measured once and changed nothing afterwards. The baseline column is 455a6d2 on the same items.

| Conflicts refused | Before | After |
|---|---|---|
| All | 45/120 | **102/120** (95% CI 78-90%) |
| Direct reversals | 36/60 | 50/60 |
| negation | 15/20 | 20/20 |
| uncertainty | 6/20 | 15/20 |
| causality | 5/5 | 5/5 |
| direction | 5/5 | 5/5 |
| comparator | 3/5 | 3/5 |
| population | 2/5 | 2/5 |
| Identical-word swaps | 9/60 | 52/60 |
| date | 0/15 | 15/15 |
| uncertainty | 0/15 | 15/15 |
| polarity | 9/15 | 13/15 |
| population | 0/15 | 9/15 |

**False positives: 1/120** (95% CI 0.2-4.6%). "Caching shortens load times and lengthens build times" was refused when its two clauses were reordered. The new code causes this, and I left it unfixed to keep the measurement clean.

On development data, 0/1739 accepted claims are refused and negation of a quoted sentence is caught in 492/543 cases (was 425). The earlier held-out set is now 56/120 (was 44) and the 15 ad hoc swaps are all refused; neither figure is held out any more.

### Verdict

**EVID: VERIFIED_OFFLINE.** The row asks that an unsupported variant is rejected and a faithful paraphrase retained. Every dimension on line 180 now has a paired identical-word test and a working repair route, and an independent set confirms that most direct reversals and swaps are refused with about 1% false positives. Population is the weakest area. Most of those misses involve arbitrary subjects such as owls and hawks, laptops and desktops, or offshore and onshore turbines. Catching them generally would mean refusing any exchanged or substituted noun, which would cost false positives. The remaining hedge misses are less common forms, including bare "suggest", which I deliberately left alone. I judge these residuals bounded. Open paraphrase (7/60 earlier, 0/28 recorded live refusals) stays with the model judge.

**EVID-MODEL: CONTAINED_ONLY.** Its expected result is that the model judge refuses. Only the handling of a scripted verdict is verified, and line 147 says that does not measure a fresh reviewer. No further offline work will change this.

Details are in `academic_heldout_direct.json`, `academic_heldout_direct_items.csv` and `academic_evid_coverage.json`.

### Tests

The full suite passed: 4416 tests and 69 subtests.

---

## Earlier report: round 4

Branch `pf-academic`: merged `cursor/srit-recovery-speed-universe-98a1` (fast-forward to 21947e0) -> 28b18b2. Zero live calls. Nothing pushed.

### Can the gate pass?

**G10's mutation rows can pass. G04 cannot on this evidence.**

| Row | Status |
|---|---|
| MUTATE | VERIFIED_OFFLINE (was CONTAINED_ONLY) |
| MUTATE-SURVIVORS | VERIFIED_OFFLINE (was CONTAINED_ONLY) |
| EVID | CONTAINED_ONLY |
| EVID-MODEL | CONTAINED_ONLY |
| EVID-POLARITY, REVIEW-19 | VERIFIED_OFFLINE |

### MUTATE

I consider VERIFIED_OFFLINE justified against lines 269-271 and the row's expected result ("Reject for the intended reason and pass controls. Record survivors.").

- All 17 required classes are refused by their named detector with the recorded message. I traced 12 directly and confirmed the other five by reading the code and asserting the exact message.
- Seven mapped tests had no distinct corrected control. I added those, and pinned five exact messages that the mapped tests matched loosely.
- All 21 variant probes are refused and their controls pass: 17 fixed, 4 contained by another check. The code worker's five resolutions and residual risks are in `academic_mutations.json`.

Caveats: the original probe scripts had been deleted, so I rebuilt the probes from their recorded descriptions and committed them in `tests/test_v15_mutation_probes.py`. The markdown-total variant is stopped as invalid markup. The remaining limits are bounded (for example breaker thresholds above 200, ambiguous citation ranges, unnamed quantities) and I don't judge them material. Section 9 says nothing about open-ended semantic recall, so recording that under EVID is the right place.

### Converse comparisons

The cause was general. The comparison parser dropped the modifiers that distinguish two like things ("firms that exported", "firms that sold domestically"), so the direction check saw only "higher" against "lower". A second alignment now keeps those modifiers. It accepts "B lower than A" for "A higher than B" and refuses the same swap with an unchanged adjective. `GUARDS` is now `claim-guards-v6`.

On 1739 accepted claims there are still 0 false positives. Comparator mutants went from 20/23 to 22/23 and no other mutant result changed. The faithful set is now 0/100, which is post hoc; 1/100 remains the held-out figure.

### Line 180 coverage

| Check | Other words unchanged | Identical words rearranged |
|---|---|---|
| Faithful paraphrase | Covered | n/a |
| Causality | Covered | Covered |
| Comparator | Covered | Covered |
| Polarity | Covered | No test found; 1/4 ad hoc swaps refused |
| Sample population | Covered | No test found; 0/4 refused |
| Date | Covered | Official statistical series only; 0/4 prose swaps refused |
| Uncertainty | Covered | No test found; 0/3 refused |

Test names and the ad hoc swaps are in `academic_evid_coverage.json`. I wrote those swaps myself for this assessment. The development-set tests also tolerate one miss in ten. For EVID-MODEL every check has only scripted plumbing coverage.

### Is the remaining gap preventable?

Both, in different parts.

- **Inherent offline limit:** open paraphrases (7/60 caught) and the 28 recorded live refusals (0 caught). Deterministic rules can't close this, and a scripted judge doesn't measure a real one (line 147). EVID-MODEL's expected result is that the model judge refuses, so it can't be shown offline. Only a live measurement or an explicit owner acceptance of the risk resolves it.
- **Preventable, and I think material:** 23/60 direct reversals were missed, including 7/10 on uncertainty. Examples are "might have contributed" becoming "contributed", "does no work" becoming "does work", and "tolerates" becoming "does not tolerate". Swapping two years, groups or hedges within one sentence is also a tractable, structured case. These are the cases line 180 is aimed at.

I therefore left EVID and EVID-MODEL at CONTAINED_ONLY. If "unchanged vocabulary" is read loosely and one representative pair per dimension is enough, EVID's narrow expected result is met. I don't think that reading is safe while most direct uncertainty reversals pass the deterministic guards.

### Tests

1799 tests in 68 related files passed. The 27 tests in the probe file passed again after the last exact-message check was added.

---

## Earlier report: round 3

Branch `pf-academic` in `<scratch>/pf\academic`: merged `cursor/srit-recovery-speed-universe-98a1` (fast-forward to 9f9e9d6) -> 61e9f75 -> 15f48b5. Zero live calls. Nothing pushed. `entailment.py` and `provenance.py` are untouched.

### Can the gate pass?

**No.** EVID and EVID-MODEL are unchanged and remain CONTAINED_ONLY. MUTATE and MUTATE-SURVIVORS also remain CONTAINED_ONLY because the five survivors owned by the code worker are still open on this branch. EVID-POLARITY and REVIEW-19 stay VERIFIED_OFFLINE.

### Fresh held-out false-positive rate

**1/100 (1%, 95% Wilson interval 0.2-5.5%)**, both for `claim_guards.conflict` and for all deterministic post-approval guards together.

A separate agent wrote 100 synthetic faithful items across the six dimensions (40 direct, 60 paraphrased). I evaluated them once at 61e9f75 and changed no guard afterwards. The later commit only aligns repair context. The one refusal is a valid converse comparison: "exporters paid higher wages than domestic firms" restated as "wages at domestic firms were lower than at exporters" was read as an opposite direction. It is left unfixed. Details are in `academic_heldout_faithful.json` and `academic_heldout_faithful_items.csv`.

### Survivors fixed (7 of 12)

| Class | Fix | Repair |
|---|---|---|
| verified number | `spelled_units.py` reads spelled-out units locally for the consistency check and compares named verified quantities | Substitutes the verified value |
| unit | Litres and spaced "L" outside money context are read; the same figure in another dimension is refused | Substitutes the verified value and unit |
| table total | Exact sums for integer currency and count columns; negative totals need a balance-like reading | Withdraws the Total row |
| figure caption | Field, laboratory and on-site observation wording; "in the design" no longer exempts strong wording | Rewrites as calculated or expected |
| conclusion | Adverbs such as clearly, always, invariably over a modally hedged finding | Softens the sentence |
| roman order | Roman-numbered titles are checked | Renumbers and repoints references |
| unnumbered order | A plain Introduction after, or Conclusion before, a recognised core chapter | Moves the chapter |

Totals across 21 survivors: 12 fixed, 4 contained downstream, 5 open with the code worker.

Limits: the unit check applies to chain analyses and only when the clause names the verified quantity. On 127 accepted plans there were 0 findings. Respelled corpus quantities gave 0/136 false positives and 118/136 altered values were refused; that set includes repeats and was used during development. Unnumbered order applies only to a fixed list of core chapter titles.

### Tests

`tests/test_v15_mutation_survivors.py` has 93 tests covering refusals, controls and recovery in the repair loop. 1554 tests in 54 related files passed at 61e9f75, and the 93 new tests passed again at 15f48b5.

---

## Earlier report: round 2

Branch `pf-academic` in `<scratch>/pf\academic`: 566aa8d -> fd8e2be (guards frozen) -> 6561ba2. Zero live calls. Nothing pushed.

### Can the gate pass?

**No, not on this evidence.** G04 stays open because EVID and EVID-MODEL remain CONTAINED_ONLY: most semantic reversals still depend on the model judge, and the strengthened judge has not been run live. G10's MUTATE row also stays CONTAINED_ONLY while 12 variant survivors are open.

| Row | Status |
|---|---|
| EVID | CONTAINED_ONLY |
| EVID-MODEL | CONTAINED_ONLY |
| EVID-POLARITY | VERIFIED_OFFLINE |
| MUTATE | CONTAINED_ONLY |
| MUTATE-SURVIVORS (new) | CONTAINED_ONLY |
| REVIEW-19 | VERIFIED_OFFLINE |

### Held-out measurement

A separate agent wrote 210 synthetic items. I did not look at them until the guards were committed at fd8e2be, then evaluated once against `claim_guards.conflict` at 566aa8d.

| Dimension | Caught before | Caught after | False positives after |
|---|---|---|---|
| causality | 0/20 | 8/20 | 0/15 |
| population | 0/20 | 8/20 | 0/15 |
| comparator | 0/20 | 7/20 | 1/15 |
| uncertainty | 1/20 | 5/20 | 0/15 |
| direction | 6/20 | 10/20 | 1/15 |
| negation | 2/20 | 6/20 | 0/15 |
| **Total** | **9/120** | **44/120** | **2/90** (0/90 before) |

Direct wording went from 7/60 to 37/60. Paraphrases went only from 2/60 to 7/60.

I then fixed the two false positives in 6561ba2 (a noun such as "runs" read as the verb, and a second verb sharing its subject). The rerun shows 44/120 and 0/90, but that is no longer a held-out figure.

### Accepted corpus (used for tuning)

0 false positives on 1653 accepted claims and 86 recorded live acceptances, at about 3 ms per claim. 0 of 28 recorded live refusals are caught.

| Mutants | Before | After |
|---|---|---|
| direction | 22/61 | 27/61 |
| direction stated in quote | 22/38 | 27/38 |
| negation | 16/250 | 22/250 |
| certainty | 3/44 | 4/44 |
| negated quoted sentence | 335/543 | 425/543 |
| flipped quoted sentence | 53/65 | 53/65 |
| population | 0/21 | 17/21 |
| comparator | 12/23 | 20/23 |
| causality (built from the guard's own parse, optimistic) | 0/211 | 154/211 |

Most of the original negation and certainty mutants alter something the quote never states.

### What changed

- `relation_guards.py` adds six deterministic checks, wired into `claim_guards.conflict`. The source title counts as context for population and comparator.
- Every new refusal reason is recognised by `guard_repair._GUARD_REASON`. Ten deterministic cases and one judge-dimension case recover inside `review.enforce` with a scripted rewriter.
- The judge prompt asks for ok/na/conflict on six dimensions, and each claim carries a `focus` list. A conflict refuses even when `supported` is true and blocks textbook-knowledge detachment. An incomplete checklist gets one retry and then fails closed. `BATCH` and retry limits are unchanged. `GUARDS` is `claim-guards-v5`.
- An answer with no checklists at all is still accepted, because existing scripted judges omit them. Whether the live model returns checklists reliably is unknown.
- `guard_repair.reorder` handles continued pages, "Chapter N" labels and chapter references in prose, captions and subheadings.

### Mutations

All 17 section 9 classes map to a named test and detector in `tests/fixtures/mutation_map.json`. New tests cover assertion, breaker reset, page boundary, owner association and artifact identity. Of 21 variant survivors, 5 are fixed (float counters, arbitrarily named forced states, named total rows, mismatched manifest ids, gallons), 4 are caught downstream and 12 remain open. Details are in `academic_mutations.json`.

### Tests

1625 tests in 29 related files passed at fd8e2be. After the follow-up fix, 628 tests in the six guard, repair, reorder and mutation files passed. The added tests take about 3 s.

<!-- code.md -->

## Code area, round 2

Commits on `pf-code` from 566aa8d: bee4f71, b8b397a. No live calls.

**Gate:** G03 can pass. CODE-EXPORT-GATE is now enforced in production for both outputs. My G04 rows (MATH-01, MATH-02, UNIT-CIRCULAR, CODE-X4) pass, but G04 as a whole depends on other areas.

### Fixes (symptom -> repair -> regression -> outcome)
- Clipped-code check ran only in tests -> `paired_export.checked_word` now verifies every planned listing and its label in the Word document. The PDF audit already refused missing or off-page code, so I only added the missing label check there, reusing text it has already extracted -> `test_v15_code_export_gate.py` -> a clipped listing publishes nothing (WORD_EXPORT_FAILED) and a retry succeeds.
- A code line ending in `word-` was refused by the PDF audit, because PDFium extracts that hyphen as U+FFFE -> read it as `-` -> `test_hyphen_ending_a_code_line_is_not_lost`.
- Checkpointed plans kept circular checks -> `saved_plan_issue` rechecks them -> `test_saved_plan_with_a_circular_check_is_rebuilt`.
- Checkpointed plans lacked the forced-transition note, and only single dict writes were seen -> annotate on reuse; also detect tuple assignments and state variables fed back into the function -> `test_forced_transitions_in_other_forms`.

### Numbers
- 10 new tests, about 9 s. 787 related tests and 2 integration cases pass.
- 129 listings (corpus, historical and edge cases) exported in both formats with 0 false refusals; 16 corpus snippets were already refused by the planner's snippet cleaner. The Word check took at most 23 ms for a document full of listings (`code_export_gate.json`).
- Forced transitions found in that corpus: 6, all OPEN to HALF/HALF-OPEN.

### Remaining limits
- Word wraps long lines without losing text, so wrapping stays a test-only check.
- A deterministic Word mismatch is reported as the existing retryable WORD_EXPORT_FAILED. I reused that code to avoid adding a new one.
- Finished reports keep their old label and are not rechecked for circular checks, since their stored plan has no `analysisSpec`.
- Alignment still covers only measurable guards, and there is no two-example mode. Dependent-text updates still skip whole numbers. Widening these would add false-positive risk.

### `--bench` on older baselines
The unpatched script fails on 3f0d5c1 with `AttributeError: ... no attribute 'run_default_pipeline'`, after running every other case. The fallback below works: a patched copy completed with `--repeat 1` (`code_bench_base.json`). It also handles revisions between 149f0b4 and 52fabda, where the test takes a `request` argument that only the `expanded` variant uses.

```diff
--- a/scripts/preflight_report_matrix.py
+++ b/scripts/preflight_report_matrix.py
@@ -733,7 +733,14 @@
     try:
         patcher.setattr(fixture, "_create_and_fill", with_photos)
         try:
-            fixture.run_default_pipeline(Capture(), patcher, kind, pages, "")
+            run = getattr(fixture, "run_default_pipeline", None)
+            extra = ()
+            if run is None:  # Older checkouts keep the body inside the test function.
+                import inspect
+                run = fixture.test_default_pipeline_plans_reviews_and_renders
+                if "request" in inspect.signature(run).parameters:
+                    extra = (None,)  # Only the "expanded" variant uses it.
+            run(Capture(), patcher, kind, pages, "", *extra)
         except AssertionError:
             # The fixture expects no exhibit pages; its earlier assertions still apply.
             if not (photos and "data" in seen):
```

<!-- code2.md -->

## Mutation survivors: code (G10)

All five assigned survivors are fixed in commit `1c877f9` on `pf-code`, after fast-forwarding to `9f9e9d6`. None is left open. No live calls were made.

**G10 cannot pass on this work alone.** The other open MUTATE survivors belong to another worker.

The 47 new tests in `tests/test_v15_mutation_survivors_code.py` take about 4.5 s. The related suites passed: 882 tests and 18 subtests.

### assertion: assert volume(120, 0.75) is not None

**VERIFIED_OFFLINE.** When every assertion only checks non-nullness, no function can return None or mutate state, and both wrong-value mutants survive, the example is refused.

- Detector: `code_boundaries._mutation_issue`
- Positive control: Optional results (return None, .get, fall-through, conditional None) and an added exact assertion pass
- Negative control: is not None, != None, not (x is None), reversed and and-combined forms refused
- 117 recorded code samples: 0 verdicts changed; total check time 0.63 s before, 0.49 s after (noise).
- Residual risk: Other weak checks such as `> 0` or bare truthiness are outside this rule. A function that can return None keeps its non-null checks.

### breaker reset: Trip threshold of 30 events

**VERIFIED_OFFLINE.** If the function or its state names a bound between 24 and 200 and a counter is still moving, probing continues to that bound within a 0.4 s budget.

- Detector: `code_recovery._reach and _far_trip`
- Positive control: Resetting breakers at 25, 30 and 100 pass
- Negative control: Stale counters at 25, 30, 100 and a bound held in state are refused and repaired
- 117 recorded code samples: 0 verdicts changed; total check time 0.63 s before, 0.49 s after (noise).
- Measured cost: 0.016 s at 30 events, 0.069 s at 200, 0.041 s for a counter that never trips.
- Residual risk: Bounds above 200, or bounds computed without a visible constant in that range, are not probed. Exhausting the budget skips the check.

### breaker reset: Counter nested in an inner dict

**VERIFIED_OFFLINE.** Counters and histories inside nested dicts and lists of dicts are tracked by path, and the repair resets that path.

- Detector: `code_recovery._accumulators`
- Positive control: Nested counters that reset pass
- Negative control: One- and two-level nesting, list of dicts and nested history refused and repaired
- 117 recorded code samples: 0 verdicts changed; total check time 0.63 s before, 0.49 s after (noise).
- Residual risk: Nesting deeper than three levels and mode states stored in an inner dict are not examined.

### reference ID: Range or semicolon citations [1-7], [1–7], [1; 7]

**VERIFIED_OFFLINE.** Unambiguous ranges and semicolon lists become comma lists at ingestion, so every existing parser reads them. Review and the PDF audit apply the same parser to text that bypassed ingestion.

- Detector: `citation_ranges.expand_citations via planner._sanitize_citations, independent_review.deterministic, quality_gate._audit_references`
- Positive control: 16 numeric intervals, indices and program lists stay unchanged; in-range groups are normalised
- Negative control: All three forms refused at ingestion, in review and in the PDF audit
- Of 5214 recorded citation positions rewritten as [1-3], 5052 (96.9%) were recognised, in 0.53 s total.
- No prose occurrence of these forms was found in docs, tests, data or recorded live9 output.
- Residual risk: Ranges in ambiguous context (for example after 'limits' or near 'scale'), spans over 20 and IDs over 99 are left alone. An interval with no cue words could be misread. For text that bypassed ingestion, review checks only missing sources, because requiring claim review there would raise 'citation review missing'. At ingestion the existing cap of three citations per paragraph applies to expanded lists.

### artifact identity: pdfSha256 removed from the manifest and PDF swapped

**VERIFIED_OFFLINE.** A stored PDF is served only when its digest is present and matches.

- Detector: `cache.load_verified_render`
- Positive control: Intact and freshly stored renders load
- Negative control: Missing, empty and blank digests refused
- store_rendered_variants is the only manifest writer and has written digests since 58a3641 (2026-12-27); renders expire after 2 hours, so no live legacy manifest lacks one.
- Residual risk: Someone who can write to the server cache can still replace both the PDF and its digest.

<!-- depmap.md -->

## depmap: DEPMAP and CRASH-STORAGE

Commits `0122d2b` and `3216104` on `pf-recovery`, after merging `43bf843`.

### Gate verdict

- **G04 cannot pass on this work alone.** DEPMAP is VERIFIED_OFFLINE, but G04 also needs EVID, EVID-MODEL, EVID-POLARITY and LIVE-FRESH, which other workers own.
- **G05 can stay passed.** CRASH-STORAGE, its only open case, is VERIFIED_OFFLINE against the accepted requirement: honest documentation and fail-safe loss. Storage is still not durable. If the gate is read as requiring durability, this row would be CONTAINED_ONLY.

### DEPMAP

Symptom: `claim_map.py` was built on demand and nothing in production used it.

Repair:
- `claim_tracker.py` saves the map in the job checkpoint after every review round and signs it into `plan.independentReview.claimMap`. The publication seal covers that signature, so stripping or editing the map voids the approval. The API result carries only a summary.
- Each dependency and each claim-to-dependency link lists the verifiers that consumed it.
- Assumptions come from `analysisSpec.assumptions`. Computations are per input and step, and inherit their inputs and assumptions. Illustrative and proposed links use `academicPlan` examples, method, objectives, research question and code, chart data and `quantitySources`.
- Reworded claims inherit their earlier ID. Moves and renumbering keep IDs.
- Repair gets the dependent blocks (`dependentClaims`) and records affected claim IDs. Re-review adds sections whose unchanged claims lost support. On a later run in the same job, unaffected passing sections are reused after a source, analysis or figure change.
- `claim_export.py` writes IDs into the PDF Info dictionary (incremental update) and a DOCX custom property. `claim_export_check.py` independently verifies the signature, content and evidence binding, the manifest in both files and the presence of approved statements. A mismatch stops publication.

Follow-up in `3216104`:
1. **Fail closed.** A failing map step is retried once without earlier state. A second failure raises `RecoverableAcademicError`, so no approval is issued. All 132 saved live plans built a map.
2. **Rewrites.** `paragraph_repair.rewrite` adds `dependentClaims` to a paragraph's request when summary statements rest on its values or it refers to a figure or table. This is guidance only; enforcing it would reject legitimate corrections and cost calls.
3. **CLI resume** stamps and checks its PDFs before writing. It still writes PDFs only.
4. **Statement check tightened from 80% to 100%.** Each approved prose, caption, table-cell and code statement must appear in full (letters and digits). None of 23,760 checks across 273 PDFs and 270 DOCX files failed.
5. **PDF update.** Page count and the full `audit_pdf_bytes` result were identical before and after stamping on 24 saved PDFs and in a unit test.

Regression: 15 tests in `tests/test_v15_claim_map.py` (about 8 s). 361 existing tests in 10 related modules pass.

Outcome: nine replay scenarios, including control, live9c and live9d (19, 26, 32 calls), pass with call counts equal to baseline. Evidence: `depmap_corpus.json` (from `scripts/check_claim_map_corpus.py`) and `depmap_replay.json`.

Limitations:
- Matching prose to planned statements uses word overlap. The keyword fallback remains when no plan data fits.
- Whole numbers up to 10 do not link prose to a computation.
- The map exists only under the reliability policy, which production enables for expanded research. Reports without it, such as the synthetic fixture in `tests/test_v15_integration.py`, get no map.
- A deterministic bug in map building now blocks approval of affected reports.
- IDs in exports are document-level metadata. The text check ignores punctuation, covers the first 500 characters of a statement and skips equations.
- Reuse across runs needs the same job checkpoint. A changed planned scope still re-reviews everything.

### CRASH-STORAGE

Symptom: the storage note ended by pointing at paid storage, and disk loss was untested.

Repair: `preflight-recovery-storage.md` records the owner's acceptance of ephemeral storage and what loss does.

Regression: 5 tests in `tests/test_v15_disk_loss.py`.

Outcome: after simulated loss, old drafts, jobs, downloads and retries return 404 and dispatch nothing. A copied approval is not honoured. A resubmission runs once and is reviewed again.

Limitations: work and undownloaded reports are lost, and the recovery budget resets. Loss was simulated in one process, and the browser client was only inspected.

### Proposed patch for scripts/preflight_report_matrix.py

Not applied. It stamps re-exported saved plans and checks the claim map in both files. On a temporary copy, 10 cases (DOC-01 to 03, 06 to 08, 11, 14, 16, 21) reported no issues. The synthetic-ai runs carry no map because that fixture runs without the reliability policy.

```diff
--- a/scripts/preflight_report_matrix.py
+++ b/scripts/preflight_report_matrix.py
@@ -778,6 +778,34 @@
         pdf = report.render({**d, "style": style}, copy.deepcopy(plan), template=seed)
         files[style] = (pdf, report_docx.build(d, copy.deepcopy(plan), seed, style))
     return files
+
+
+def with_claim_map(d, plan, files):
+    """Attach a claim map to a saved plan and stamp its exports as production does."""
+    from portal.pdf_engine import claim_export, paired_export
+    from scripts.check_claim_map_corpus import mapped
+
+    if not isinstance(plan.get("evidenceContract"), dict):
+        return plan, files
+    plan = mapped(d, plan)
+    pdfs = paired_export.stamp_pdfs(plan, {s: f[0] for s, f in files.items()})
+    text = claim_export.manifest(plan["independentReview"]["claimMap"])
+    return plan, {s: (pdfs[s], claim_export.stamp_docx(f[1], text)) for s, f in files.items()}
+
+
+def claim_map_issues(run, pdf, word):
+    from portal.pdf_engine import claim_export_check, reliability
+
+    if run["evidence"] == "sample":
+        return []
+    try:
+        mapping = claim_export_check.approved_map(run["plan"])
+    except ValueError as exc:
+        return [f"claim map: {exc}"]
+    if mapping is None:
+        return ["claim map: missing"] if reliability.for_plan(run["plan"]) else []
+    return [f"claim map: {i}" for i in claim_export_check.check(pdf, "pdf", mapping)
+            + claim_export_check.check(word, "docx", mapping)]
 
 
 # ---------------------------------------------------------------- contract and extras
@@ -854,7 +882,8 @@
     fills = [r["fill"] for r in p["pages"] if r["body"] and "fill" in r]
     return dict(evidence=run["evidence"], source=run.get("source"), pages=len(p["pages"]),
                 issues=check_plan(run["plan"], kind) + [i for i in run["issues"] if i.startswith(style)]
-                + ["pdf: " + i for i in p["issues"]] + ["docx: " + i for i in w["issues"]],
+                + ["pdf: " + i for i in p["issues"]] + ["docx: " + i for i in w["issues"]]
+                + claim_map_issues(run, pdf, word),
                 minFill=min(fills, default=None), flagged=p["flagged"], docx=w["facts"], pageMetrics=p["pages"],
                 seconds=round(run["seconds"], 2), syntheticCalls=run["calls"],
                 pdfSha256=hashlib.sha256(pdf).hexdigest())
@@ -958,7 +987,7 @@
                     def saved():
                         name, d, plan = load_saved(ROOT, kind, pages, seed)
                         t = time.perf_counter()
-                        files = reexport(d, plan, seed, styles)
+                        plan, files = with_claim_map(d, plan, reexport(d, plan, seed, styles))
                         return dict(plan=plan, files=files, issues=[], fields=d, seconds=time.perf_counter() - t,
                                     evidence="reexport", source=name, calls=0)
                     attempt("reexport", saved)
```

<!-- docx.md -->

## DOCX pagination

Branch `pf-exports`: eb466a4 -> 1c781a9. No live provider calls.

**Gate:** DOCX stays VERIFIED_OFFLINE and does not block G08.

### Fix

Word exports ran longer than their PDFs. The 12-page mini project put the Units table on an extra page, and dense body pages such as page 22 of the 24-page re-export spilled over. Both had one cause: the PDF fits each page to its frame, while the DOCX used one fixed spacing everywhere.

-> `portal/docx_fit.py` estimates the height of each page and picks the loosest setting that fits. It tightens spacing first and reduces type size only after that. Prose stays at 11 pt or more with at least 1.25 leading, and index rows stay at 9.5 pt or more, the same floors the PDF uses. Figures keep their size. The Units table keeps all three columns. Above 12 pages the indexes now start on their own page, as in the PDF.

-> `tests/test_v15_docx_fit.py` (5 cases, about 3 s).

-> All 417 renders match.

### Measurements (LibreOffice 26.2.7)

- Corpus: 128 saved live plans, 5 strict replays, 5 samples and 1 synthetic report.
- Before: 62 of 134 modern files had extra pages, including all 16 12-page mini projects. The strict replays were not measured before the fix.
- After: 0 of 417 files across three styles differ, and every mini body starts on its planned page. This covers the 62 previously failing and 72 previously matching modern files.
- 9 exports from the matrix run also match.
- About 83-88% of body pages keep the default spacing.

### Checks

117 existing tests pass, covering DOCX export, claim maps, code export checks, paired export, inspection and memory pressure. `replay_anchors.py --only "size-*" control` passes 6/6 with production claim-map stamping.

### Limitations

The estimate approximates Word layout. A page that is too long even at the floors can still overflow. Microsoft Word was not tested.

<!-- host.md -->

## HOST (G09)

**HOST is `VERIFIED_OFFLINE` and G09 can pass** once these commits are merged. Generation work is queued within bounds, sibling work stops on failure, image decoding is serialized, and retained renders have a disk budget. The owner has accepted ephemeral storage.

New commits on `pf-provider`: 7f95ebe and c7326e9, on top of b2f4e61. Earlier commits: 66907c6, 20b4dec, 1436107, e2d461b, 310bdee. No live calls were made.

### Limits

`render.yaml` names only the free plan, and `durable-storage.md` covers storage. Neither states 0.1 CPU or 512 MB, so I used the assigned figures.

| Limit | Value |
|---|---|
| Server | 1 uvicorn worker, 100 connections, 5 s keep-alive |
| Concurrent generations | 4 (`ASSIGNMENT_ACTIVE_JOBS`, max 64) |
| Queue | 12 more (`ASSIGNMENT_QUEUED_JOBS`, max 64), first in first out, at most 600 s. 503 only when full. |
| Photos across concurrent generations | 6 MiB combined. One generation is always admitted. |
| Image decoding | One at a time. Up to 100 MP for JPEG and 20 MP for PNG and WebP. |
| Retained renders on disk | 1 GiB (`ASSIGNMENT_RENDER_DISK_MB`). Oldest first; renders under 15 minutes old are kept. |
| Retained inline page images | 48 MiB |
| Render slots | 1 (max 8), 32 waiting, 180 s wait |
| Job records and renders | 120 jobs for 900 s; renders kept 2 h |
| Uploads | 8 MB per photo, 11 MB combined, 8 photos |

### What changed in this round

- **Queue.** Excess background and direct generations wait before the pipeline starts, so they make no provider calls. A queued job keeps status `running` with the stage "Queued. Waiting for other reports to finish…". The existing frontend already shows that stage and its Cancel button works, so no frontend change was needed. In headless Chromium I saw the queued stage, cancelled a queued job, saw the message for a full queue, and watched a released job finish with both downloads (`host_frontend.json`).
- **Sibling work.** Every fail-fast `asyncio.gather` in `portal/` now cancels its siblings on any failure. That covers writing, expansion, research screening and source lookups. Cancelling a provider call normally marks the model unhealthy, so a cancellation caused by a sibling's failure is exempt. An outer deadline still counts. Review and entailment batches deliberately let in-flight work finish, start nothing new and wait for it before raising. I left those unchanged.
- **Decoding.** Assignment uploads, photo preparation and PPT image encoding share one lock. Large images are flattened and reduced in strips, and each photo's decoded pixels are freed once embedded in the PDF.
- **Disk.** After a render is delivered, the oldest renders of other drafts are evicted while the cache is over budget. An evicted render behaves like an expired one.

### Measurements

`python scripts/host_profile.py OUT.json --cpu 0.1 --memory 512` starts a fresh server per case and drives it over loopback from a separate process.

**Enforced:** a Windows Job Object with a 512 MiB commit cap and, where marked, a hard 0.1-core CPU cap. **Not enforced:** disk quota, Linux cgroup OOM kill and Linux allocator behaviour.

| Case | Peak MiB (memory cap only) | Peak MiB (plus 0.1 CPU) | Job time at 0.1 CPU |
|---|---|---|---|
| Sample, 9 pages | 162.6 | 161.9 | 19.7 s |
| Sample, 17 pages | 162.4 | 163.9 | 30.9 s |
| Sample, 24 pages | 163.5 | 162.8 | 38.9 s |
| Synthetic AI, 9 pages | 184.9 | 184.7 | 46.2 s |
| Synthetic AI, 17 pages | 194.0 | not run | |
| 4 concurrent, 24 pages | 185.9 | 186.0 | 103-151 s |
| 4 concurrent synthetic AI, 9 pages | 222.3 | not run | |
| 6 concurrent, 9 pages (2 queued) | 199.1 | not run | |
| 6 sequential, 24 pages | 171.7 | not run | |
| 24 pages with inline images | 235.4 | not run | |
| Large photo uploads | 218.6 (was 278.5) | not run | |
| One job with 8 photos | 286.1 (was 351.3) | not run | |
| Three jobs with 8 photos each | 321.4 (was 396.7) | not run | |
| **Mixed:** 8-photo render while three clients upload large images | 347.7 and 347.5 (was 447.0) | not run | |

Idle RSS is about 104 MiB, and the synthetic AI fixture adds about 28 MiB. The rows without photos were measured before this round. Full data is in `host_profile.json` and `host_profile.csv`.

### Tests

`tests/test_v15_memory_pressure.py` now has 35 tests and takes about 32 s. Another 796 existing tests passed, covering multi-job lifecycles, exports, research, routing and deadlines.

### Ephemeral storage

On Render Free, spin-down, container replacement and redeploy lose accounts, drafts, uploads, checkpoints, recovery ledgers and renders. Running and queued jobs are lost on any restart. Students must start over, which spends quota again and resets retry limits.

### Residual risk

- On Linux, exceeding memory kills the process and every job in it.
- The synthetic fixture does not support 24-page AI reports. Photo and mixed loads ran without the CPU cap.
- Heavier concurrent jobs at 0.1 CPU may exceed the 180 s render wait.
- The queue is strictly ordered, so a photo-heavy job at its head holds back the jobs behind it. A wait that reaches 600 s ends with a retryable 503.
- A cancelled sibling batch loses its unsaved result, which is redone on resume.
- The disk budget is soft. Fresh renders and preview images can exceed it, and uploads and checkpoints are outside it.
- Uploads still decode on the event loop, and permanently blocked disk I/O has no timeout of its own.

<!-- owner.md -->

## PIN-OWNER review (G13)

**G13 cannot pass yet. Keep live9f on HOLD.** The owner's runner is still the unpatched `23c9909c00a6`. G13 can be reconsidered only after the owner applies the patch and records the new hash `612574cea661`.

PIN-OWNER itself remains `VERIFIED_OFFLINE` for its narrow expectation that the runner calls the guard before dispatch. The defect rows keep their original statuses because they describe the runner the owner actually has.

The review document is committed as 28fd7bf on `pf-provider`. No live calls were made. All call counts in `owner.json` are mocked.

### Proposed patch

`docs/live-verification-v15/accelerated/preflight-runner-review.md` in `<scratch>/pf\provider` holds the unified diff and instructions. `git apply` on the base file produces the stated hash.

- Base: `23c9909c00a69c147e0df331ddcb89c64cef6327d01f8d0e5fcf22396c6f435d`
- Patched: `612574cea66162f00afbf948ce877dde6aa5b9589198616c921e4d7225c8497e`

| Defect | Test | Before (acknowledged runner) | After (patched copy) |
|---|---|---|---|
| STORE | Run a copy from another folder after a claim | Claimed again and submitted, exit 0 | HOLD, exit 2, no claim |
| STALE | HOLD pushed during the wait before 08:10 | Claimed and submitted, exit 0 | Refetched; HOLD, exit 2, no claim |
| CI | Three unrelated green jobs | Accepted, exit 0 | HOLD, exit 2 |
| CI | Job checked out a different tree | Accepted, exit 0 | HOLD, exit 2 |
| CI | No CI run on the handoff head | Accepted, exit 0 | HOLD, exit 2 |
| POSTCLAIM | Ledger creation fails after the claim | HOLD, exit 2 | CLAIMED_NOT_SENT, exit 3 |
| POSTCLAIM | Unreadable guard output after the claim | HOLD, exit 2 | CLAIMED_NOT_SENT, exit 3 |
| POSTCLAIM | Ledger already used | HOLD, exit 2 | CLAIMED_NOT_SENT, exit 3 |
| OUTCOME | Dropped connection, non-JSON body, second submission | Exit 0 | Exit 1 |
| OUTCOME | HTTP 200 with an unreviewed report (mocked) | `verified: true`, exit 0 | `verified: false`, exit 1 |
| OUTCOME | Ledger corrupted before reporting | Exit 1, no `outcome.json` | Exit 1, `outcome.json` records the ledger error |
| REDACT | One key of a comma-separated `GEMINI_API_KEYS` echoed | Key leaked; `keys` = 1 | No leak; `keys` = 2 |
| REDACT | Single key in stdout, a logged traceback and `failures.json` | Key leaked | No leak |

Tested on `b2f4e61`. Controls (held pin, `check`, valid run, early start, same-tree merge commit, rerun) behaved as expected on both versions. UNGUARDED and TIMER are outside the patch.

### Full flow

PIN-OWNER-FULLFLOW is `INCONCLUSIVE` for the scheduled topic. PIN-OWNER-FULLFLOW-REPLAY is `VERIFIED_OFFLINE` for the substituted topic.

**The runner's own request cannot be completed by strict replay.** No recorded capture or replay scenario covers "Database connection pool sizing for web applications". The only full-flow content in `scripts/replay_content.py` is the reconstructed circuit-breaker case study. Serving that cassette strictly for the runner's topic was refused at the first planning request (`stale`), and the run ended with HTTP 503 and no exports. The unfrozen scenario author does answer that request, but it returns the circuit-breaker report unchanged, so that run is not evidence.

**Fallback: reconstructed strict replay with a substituted topic.** The harness replaced only the topic with "Circuit breaker pattern for fault tolerance in microservices" and kept the runner's `topic` input mode, 9 pages and course. One authoring pass froze 19 responses into a cassette. That pass is not evidence. A fresh process then replayed the cassette through `StrictReplay`, with each answer returned inside a Gemini response by a mocked HTTP transport. The real provider adapter, router, runner tracing and attempt ledger stayed in the path. Research retrieval and grounded search were replaced by `Flow.isolated()`, as in the repository's own replays.

| Measure | Acknowledged runner | Patched copy |
|---|---|---|
| Strict replay | 19/19 calls, 0 violations, 0 unused | 19/19 calls, 0 violations, 0 unused |
| Ledger | 19 logical, 19 physical, 19 succeeded | 19 logical, 19 physical, 19 succeeded |
| Review | passed, 10/10 sections | passed, 10/10 sections |
| Exports | 3 PDFs of 9 pages and 3 DOCX | 3 PDFs of 9 pages and 3 DOCX |
| Independent checks | Expected values present, 0 audit findings | Expected values present, 0 audit findings |
| Runner output | `verified: true`, metrics, stage budget, 2 review captures, exit 0 | Same, plus a copy of the outcome in the store |

This shows that the runner carries one successful generation through to both exports. It says nothing about live model quality, live research retrieval or the scheduled topic.

### Source provenance

`owner.txt` is incomplete. It contains the 108-line dispatch head (`head.py`) and the patch script (`mk3.py`), but the generation half was copied from `live2.py` without being shown. I rebuilt that half by replaying the edits recorded in the earlier full owner transcript already cached on this VM. The rebuilt file's sha256 equals the acknowledged `23c9909c00a69c147e0df331ddcb89c64cef6327d01f8d0e5fcf22396c6f435d`. The acknowledged pin digest also matches. I did not read the owner's store.

### What works (first round)

Exercised on candidate `3349694` in a local clone, with mocked `gh`, a virtual clock, a fake HTTP transport and blocked egress. Details are in `owner_evidence.json`.

- **CLI and exit codes.** Arguments and decisions match the guard. The real HOLD pin, a failed fetch, forbidden settings and a second claim all exit 2. `check` claims nothing.
- **Environment.** The grant is applied before `portal` is imported. Conflicting ambient settings are removed. A child process inherits the ledger. The only subprocesses on this path are git, fc-match and LibreOffice.
- **Ledger coverage.** Every inference transport in the app goes through `job_metrics.measure`, and the httpx hook catches direct sends. 100 wire sends produced 100 ledger rows and 14 excess sends were refused. 15 timeouts and 6 grounded-search 429s through the real route were each counted. Vertex is refused.
- **Resubmission.** A rerun, a second POST and a dropped connection never produce a second submission.
- **Window.** A start at 08:09:51 waits 11 s and claims. Starts at 07:59 and 09:10:01 hold.
- **Leakage.** With two single-key canaries echoed in 429 bodies, no key, fragment or fingerprint appeared in the outputs.
- **Retired runners.** Rebuilt copies of `live.py` and `live2.py` with the prepended `raise SystemExit` exit 1.

### Defects in the owner's unpatched runner

| Row | Finding | Suggested fix |
|---|---|---|
| STORE | `STORE` sits beside the script, so a copy run elsewhere claims again. A copy was left in `C:\agent`. | Fixed absolute store path; delete the copy. |
| STALE | The branch is fetched once, before a wait of up to 600 s. A hold pushed during the wait was ignored. Expected exposure is about 10 s. | Refetch and recheck after waiting. |
| CI | Any green run with three jobs passes. Job names, the checked-out tree and handoff-head CI are unchecked. The recorded run 53308280470 is valid. | Require the named jobs and tree equality. |
| POSTCLAIM | A failure after the claim is written still prints HOLD and exits 2. Nothing is sent. | Report whether the claim exists. |
| OUTCOME | Failed generation exits 0. A corrupt ledger loses `outcome.json`. A mocked unreviewed 200 counts as verified, though the app's publication guard normally prevents that. | Nonzero exit, `finally` block, require `passed`. |
| REDACT | Keys inside a comma-separated `GEMINI_API_KEYS` are not redacted individually. The owner's recorded keys were single-valued. | Use `providers.discover_keys`. |
| UNGUARDED | In-repo live scripts (`docs/live-verification-v15/runner/run.py`, `key_inventory.py`, `key_check.py`, `scripts/probe_*.py`, `verify_assignment_pdfs.py --live`) still run without the guard. | Disable them or accept the procedural control. |
| TIMER | The timer prompt still names `00f5142` and defers to the checkpoint. The pin rule says to replace any timer for the superseded revision. | Record an explicit decision on this conflict. |

Minor observations: `outcome.calls` includes refused attempts (113 against 100). The idempotency key is only written to `outcome.json`. The guard call and the generation have no outer timeout. Removing `SRIT_MAX_PROVIDER_CALLS` raises review concurrency from 1 to 3, which the atomic ledger still bounds. Several pipeline settings pass the environment denylist.

### Proposed guard and ledger changes (not applied)

No interface change is required for compatibility. These are optional hardening proposals.

1. **Guard:** when `claim` fails after writing the claim, return a distinct result such as `{"decision": "HOLD", "claimed": true}` or a separate exit code.
2. **Guard:** optionally accept the expected runner sha256 and a fixed store identity from the pin, so a moved or edited runner holds.
3. **Guard:** add `SRIT_GROUNDED_SEARCH`, `SRIT_EXPANDED_RESEARCH`, `SRIT_REFERENCE_OVERVIEWS`, `SRIT_MAX_PROVIDER_TOKENS` and `SRIT_MAX_RESEARCH_REQUESTS` to the checked settings, or switch to an allowlist.
4. **Ledger:** count grounded-search requests in `logical`, or document that it covers generation only.
5. **Ledger:** the httpx hook does not see `urllib` traffic such as `key_check.py`. That script is outside the runner's path.

### Limitations

The CI check accepted the real recorded run 53308280470 in a read-only trial; its refusal cases used mocked `gh` output. The current timer state, the files in the owner's store and the durability of that store were not inspected. Whether the owner follows its checkpoint when the timer fires remains procedural.

<!-- replay.md -->

## Replay, round 3

Commit `47267e7` on `pf-replay`, after merging `cursor/srit-recovery-speed-universe-98a1` (`b8b275d`). No live calls were made.

### Is the condition met?

**Yes, for equivalent independent coverage.** REPLAY-EQUIV is VERIFIED_OFFLINE. Each of the 5 anchors and 66 rows names where recorded evidence ends and a passing scenario or test for the same safety or correctness property. The mapping is `docs/live-verification-v15/accelerated/preflight-replay-equivalence.json`.

This is reconstructed and component evidence. It does not show that an original incident completes, and it does not certify a later gate. REPLAY-RECORDED stays BLOCKED_EXTERNAL.

| Case | Status |
|---|---|
| REPLAY-OPEN | VERIFIED_OFFLINE |
| REPLAY-RECORDED | BLOCKED_EXTERNAL |
| REPLAY-STAGES | VERIFIED_OFFLINE, per stage only |
| REPLAY-WORDING | VERIFIED_OFFLINE |
| REPLAY-EQUIV (new) | VERIFIED_OFFLINE |

### Anchors

| Anchor | Recorded evidence ends | Coverage |
|---|---|---|
| INC-00 | No draft or calls | INC-00 and its resume, auto and exhaust scenarios |
| live9b | No capture | live9b and its figure scenarios |
| live9c | 2 of 77 calls; formula request has no bound response | live9c, withdrawn, conflict and exhaust scenarios |
| live9d | 1 of 96 calls; plan guidance changed | live9d, live9d-exhaust, recorded-defect tests |
| live9e | 0 of 12 calls; plan guidance changed | live9e, live9e-exhaust, live9e-CODE-00 |

### Rows

- **DIVERGED (12):** review retries that current validation no longer requests. The earlier answer is final: accepted, rejected or overridden.
- **NEEDS_JUDGE (5):** one plan and four targeted repairs that pass deterministic checks. New tests show each is accepted only after its judge approves.
- **PARTIAL (27):** mixed batches of pages, claims, statements and rewrites. New tests show each item keeps its own outcome.
- **UNRESOLVED (1):** the live9e run asks for an analysis repair that was never recorded.
- **RECOVERED (5):** live9e code that fits after compaction. It still cannot carry the refused analysis or a wrong threshold.
- **Mapped code (16):** each recorded message, raised at the route, gets its mapped code and ends in RECOVERY_EXHAUSTED.

### Wording guards

- A stray non-Latin character cannot trigger `_foreign`, which needs more than half of the letters outside ASCII. A gap existed in mostly foreign passages with an English part. Now an English supporting quote keeps the guards on.
- A matching word form never overrode the judge or another guard, and the pinned failures stay refused. But "low reliability" or "we study the reliability" could license "reliable". The passage must now assert a gain without nearby doubt.
- No replay outcome changed. `GUARDS` is unchanged.

### Residual risk

- In live9d `line[74]` s6.2, the skipped retry had objected to an uncited lead-in sentence that the reviewer itself tied to source 3. The cited claims beside it keep their independent verdicts.
- `paragraph_repair.rewrite` may return a least-bad candidate that still has deterministic issues. The next review round rechecks it.
- Scenario results are read from the committed `preflight-replay-results.json`.

### Tests

`tests/test_v15_replay_equivalence.py`: 57 passed in about 16 s. With every referenced test, the corpus index tests and the entailment-related files: 1386 passed.

<!-- review.md -->

## Independent review, round 2

Branch `pf-review` in `<scratch>/pf\review`: 9f9e9d6 -> 2a16a1c -> merge of `cursor/srit-recovery-speed-universe-98a1` (includes 47267e7) -> 1a115bb. Zero live calls. Nothing pushed.

### Can the gate pass?

**No. G04 stays open.** The checklist protocol is now robust offline, but most semantic reversals still depend on the model judge, and nobody has observed how the live model answers the checklist. `relation_guards` catches 44 of 120 held-out conflicts, unchanged by these fixes. EVID and EVID-MODEL therefore remain CONTAINED_ONLY.

### Checklist in entailment.judge

- **Transport.** No response schema strips `checks`. The judge runs on the capable tier, which needs at least 16000 output tokens on OpenRouter, and Gemini sets no cap. Recorded judge output peaked at 2892 characters. Anthropic's 4096-token default should fit a full batch, with less margin.
- **Formatting.** Before the fix, extra keys, `not_applicable`, lists, nested objects, annotated values and strings made an approval fail after two calls. Thirteen such shapes now pass on the first call.
- **Conflicts.** A conflict in any of those shapes still refuses on the first call. So do synonyms such as "contradiction", a conflict under an unknown key, and a checklist placed beside `supported` or at the top level. Previously a misplaced checklist was silently ignored.
- **Booleans and partial answers.** `false` used to mean conflict. Booleans now have no assumed polarity. After the single retry, an approval stands if the booleans are uniform or every focus dimension has a clean answer. Mixed booleans, all-null answers and missing focus answers fail closed. This is a deliberate relaxation: uniform booleans carry no per-dimension information.
- **Prompt.** The template omitted `checks`, "na" applied only when neither side involved the point, and focus covered three or four dimensions for 90 of 114 recorded claims. The prompt now shows `checks` inside a result, limits "conflict" to clear contradiction or overstatement, and excludes paraphrases, omissions and narrower claims. Focus uses the claim and its two nearest source sentences.
- **Remaining risk.** A batch with no checklists at all is still accepted, because existing scripted judges omit them. Live over-refusal is unmeasured.

### relation_guards

The first probe of 110 ordinary paraphrases had one false positive, now fixed. A second probe of 126 items, written to stress the guards and including some debatable rewrites, went from 36 refusals to 17. Recall is unchanged at 44/120 held-out and 60/60 development conflicts. Items are in `review_probes.json`.

Fixed: converse comparisons, "earnings increase with education", "directly related", certainty words the source itself uses, some permissive uses of "may", New England, "in Japanese adolescents", rural-to-urban migration, animals named as food, pets or devices, and life-course age spans.

Left open: synonym comparators ("aspirin" and "acetylsalicylic acid"), association wording for known mechanisms, historical place references, and other permissive uses of "may".

No catastrophic backtracking appeared. I removed a quadratic whitespace scan. Some suffix scans remain quadratic, at 0.66 s for 2400 characters of repeated auxiliaries.

### _foreign and inflections

47267e7 closes the main gaps: bilingual passages follow the supporting quote, and doubted or merely studied qualities give no support. I added two small fixes. Mathematical Latin letters no longer make a passage look foreign, and "reduces latency and improves reliability" no longer counts as doubt about reliability.

### Files owned by another worker

I found no defect to report in `guard_repair.py`, `consistency_guards.py` or `provenance.py`. Every refusal reason used here matches `guard_repair._GUARD_REASON`.

### Tests

`tests/test_v15_checklist_robustness.py` adds 74 cases in about 4 s. 53 of them failed at 9f9e9d6. 1212 related tests passed at 2a16a1c, and 375 passed after the merge, including `test_v15_replay_equivalence.py`.

<!-- review2.md -->

## Independent review of false refusals since 566aa8d

Branch `pf-review` in `<scratch>/pf\review`: merge of `cursor/srit-recovery-speed-universe-98a1` at 6c9195a -> 3d2e530. Zero live calls. Nothing pushed. Rows are REVIEW3-01 to REVIEW3-11 in `review2.json`.

### Can the gate pass?

**Yes for G10 and G03 on this evidence, with residual risk.** Every existing mutation-survivor test still passes after the fixes, and the export probes found no mismatch. This review does not reopen or close G04, which stayed open in the previous round. The false-refusal rate on live output is unmeasured, and most fixes are lexical, so unlisted phrasings can still be refused.

### Fixed

- **Citations (01).** Estimates followed by an interval, intervals before "e.g." or "reported", numbered spans such as grades and steps, and semicolon vectors were expanded as citations. The planner then raised on out-of-range numbers.
- **"L" for lakh (02).** Plural money words, currency after the figure and "5 L litres" were read as litres, and the repair silently rewrote them. Bare "L" is now judged only against volume quantities.
- **Spelled units (03).** Monthly figures beside an annual one, the size of another object, fractions, bounds, compound units and modest rounding were refused.
- **Negative totals (04).** Balance tables with rows such as salvage, benefits, evaporation or spending were refused.
- **Captions (05).** "Magnetic field measurements", "in the proposed design" and setup or technique captions were refused. The repair could leave "Calculated."
- **Conclusions (06).** Curly-apostrophe negation, "must always", questions and recommendations counted as overstatement. Softening left stray commas.
- **Appendices (07).** A chapter such as "Methodology" inside an appendix pulled the conclusion behind the back matter. Restarted numbering in appendices and parts was renumbered.
- **Presence checks (08).** `is not None` was refused when `None` was held in a variable or container.
- **Hysteresis (09).** Tank alarms and thermostats were refused as stale state. Float and long-running cases were newly exposed; short integer cases were already affected.

### Trade-offs

Each exemption also lets some wrong text through. A wrong figure phrased with an exempt word such as "after" or "average", a wrong negative total in a table using balance words, and a breaker whose counter decays gradually are no longer caught. Rounding slack for round figures is capped at 5%.

### Left unchanged

- **Totals (10, INCONCLUSIVE).** Rounded integer currency totals and named totals over a subset ("Total population") are refused. These rules are deliberate and pinned by tests, and the repair drops the Total row.
- **Order.** "Background" before "Introduction" and unlabelled supplementary chapters after the conclusion are still moved.
- **Exports (11).** Special characters, hyphenation, long sentences and URLs, wrapped code and labels, a wrapped table and 1701 supported alphanumeric glyphs all matched. Only the modern style on one template was probed. Inspection of `claim_map` and `claim_tracker` showed no crash path.

### Verification

New tests are in `tests/test_v15_false_refusals.py`. 2565 tests passed across 87 related test files. No existing test was changed.

<!-- sample.md -->

## Trigonometry sample fill

Branch `pf-exports`: 566aa8d -> b723a49 -> 32e9ef0 (pf-exports). No live provider calls.

### Gate

G08 can pass on this evidence. PDF and EXPORTS-08 were its only open rows, and both are now VERIFIED_OFFLINE. Every sample body page reaches 85%, and every remaining fill exception is an offline fixture page with a recorded cause.

### Fix

57 of 258 body pages of the bundled Trigonometry sample were below 85% (lowest 77.5%) -> added 16 worked paragraphs in `portal/pdf_engine/library_content.py`, each placed in the matching section -> `tests/test_v15_sample_fill.py` (23 cases, about 3 s) and `scripts/check_sample_fill.py` -> 0 of 258 below 85%.

The additions cover inverse functions, force components, the 210° quadrant, a sloping tape, the derivative dh/dθ, the angular limit for a 0.50 m tolerance, combined errors, a radian-mode error, two-station measurement, zenith angles, roof and guy-wire geometry, depression angle, RMS voltage and sensitivity at 60°. Existing content, headings, figures, tables, page grouping and thresholds are unchanged. The test recomputes every result with its own Decimal Taylor series and bisection.

The repaired pages now measure 90.26-92.91%. Across all sizes the range is 85.31-94.86%; the lowest is an unchanged page. Mini 12-14 and case study 9 are untouched.

### Verifier

`scripts/verify_assignment_pdfs.py --cases all`: 14/14 cases, 42 PDFs, 498 pages. 38 below 85%, 43 at 85-88%, 228 at 88-95%, 12 above 95%, 177 non-body. All 38 are retained accepted fixture exceptions at unchanged fill (min 78.34%, min bands 45.75%, max gap 41.9 pt), 5 are resolved and none are new.

### Matrix and visual inspection

66 pairs, 801 pages (522 body), 0 inspector issues. 28 flagged pages remain, down from 97: 26 synthetic-provider pages below 85% and 2 dense re-exported pages. I viewed all 16 distinct pages in their worst style, plus the 13 distinct repaired sample pages. The fixture pages have clean layout and an empty foot caused by fixed-length synthetic text. The dense pages have no clipping or overlap. Dispositions are in `sample_flagged_pages.csv`.

### DOCX

LibreOffice 26.2.7 rendered all 27 changed files (9 sizes, 3 styles). Every page count matches the PDF and every added paragraph starts on the same page. No text touches the page edge.

### Tests

23 new cases and 150 existing cases in 12 related suites passed.

### Limitations

The 26 synthetic matrix pages are accepted here as fixture-only on the same grounds as the verifier exceptions. Historically 32 of 1917 replayed live pages were below 85%, which offline work cannot settle.

<!-- sizes.md -->

## Sizes area, round 2

Commits on `pf-sizes`: 853beae, then cdc5d47 on top of the merged 6c62173. No live calls, no production edits, no thresholds changed.

**Gate:** G07 can pass. These 15 rows were its only open cases, and all 15 are VERIFIED_OFFLINE on the same basis as the existing 9-page rows (DOC-07/22/37). DOC-AI-SIZES is kept only as an aggregate of those rows. This assumes the known one-page DOCX overflow at 12 pages stays a residual risk, as it is for DOC-04.

### Fixes (symptom -> repair -> regression -> outcome)
- The strict replay harness covered only a 9-page case study -> `Flow` accepts a report kind and extra form fields; `scripts/replay_sizes.py` drives five authored reports (`scripts/replay_sizes_<size>.py`) -> `test_v15_replay_sizes.py` and `scripts/replay_anchors.py --only "size-*"` -> each size publishes on the first submission in all three styles, with no repair or rewrite calls.
- The matrix could not certify any AI row -> it adds a `strict-replay` run for these sizes and certifies only when that run has no issues and every body page reaches 85%. Re-export and synthetic evidence alone stay INCONCLUSIVE -> `test_sized_content_is_distinct_and_sourced` -> 15/15 VERIFIED_OFFLINE.
- The matrix did not check claim maps -> applied the patch from `depmap.md`. Strict replays must carry a non-empty map stamped by production, verified in both files by `claim_export_check`; re-exports are stamped as proposed -> both tests in `test_v15_replay_sizes.py` -> 15/15 strict pairs verified, and the 18 re-export pairs (including DOC-07/22/37) had no issues.
- The 18- and 24-page reports restated ideas on long pages -> replaced that prose with engineering substance (sizing, loss breakdown, resource bias, property-based consistency checks, break-even auxiliary power and similar) -> `substance_audit.restated_points` and `audit` are empty for both.
- `--bench` failed on older baselines -> applied the fallback from `code.md` -> the synthetic case completed against 3f0d5c1.

### New guards
No guard refused any sentence, before or after the rewrite. No authored sentence was silently dropped, and `relation_guards.findings` is empty for all 21 cited sentences. The only edit prompted by a check was replacing one new sentence that the existing substance audit marked as restated. These reports contain no code, so they do not exercise the code export check.

### Numbers
| Scenario | Topic | Sources | Authored body words | Calls | Seconds | Claims | Min fill % (modern / classic / original) | LibreOffice DOCX pages |
|---|---|---|---|---|---|---|---|---|
| size-case6 | Power Factor Correction with Capacitor Banks in Small Industries | 2 | 774 | 13 | 7.1 | 25 | 91.08 / 91.13 / 89.99 | 6 |
| size-mini12 | Design of a helical compression spring for a light vehicle suspension | 3 | 821 | 18 | 7.5 | 42 | 89.92 / 89.31 / 87.97 | 13 |
| size-mini17 | Flow measurement using a Venturi meter | 4 | 2376 | 22 | 10.8 | 49 | 90.73 / 87.45 / 86.11 | 17 |
| size-mini24 | Performance Analysis of a Vapour Compression Refrigeration Cycle | 3 | 5807 | 34 | 20.1 | 60 | 89.92 / 87.37 / 86.37 | 24 |
| size-case18 | Energy Yield of a Grid-Connected Rooftop Solar Photovoltaic System | 2 | 6692 | 34 | 25.0 | 56 | 87.54 / 86.95 / 85.61 | 18 |

- 15 pairs, 231 PDF pages, 0 inspector issues, 0 flagged pages, lowest fill 85.61%. Per-page data and hashes are in `sizes_evidence.json`.
- LibreOffice: 12/15 DOCX files match the PDF page count. Text recall is 0.936-0.988, with no blank pages or text at the page edge.
- At 853beae the 30 existing scenarios matched `preflight-replay-results.json`. I did not rerun them after the merge.
- 2 new tests plus 19 in `test_v15_export_inspection.py` pass in about 10 s.

### Limitations
- **Open DOCX layout defect:** the 12-page mini project renders as 13 pages in all three styles. The PDF fits the units on one line of the contents page, while the DOCX uses a full table that spills onto an extra page. The same overflow was recorded earlier for the sample and synthetic 12-page reports. I left the production renderer alone.
- In the 17-page DOCX the list of figures sits on the contents page, one page earlier than in the PDF. Lower recall on cover pages comes from letterhead text and, elsewhere, from labels inside figure images.
- The reviewer is the same closed-set oracle used for the 9-page control. This shows the pipeline, deterministic validators, rendering and export work at these sizes. It says nothing about live model quality.
- Sources are short verbatim excerpts (129-314 words per report), so every ledger has a partial evidence budget. Most prose is uncited textbook reasoning. The 17-page sources come from the live9c capture; the others come from saved runs in the repo.
- One captured solar source was left out because the allocator found no usable statement in it. One of the two remaining solar sources is a preprint.
- The harness fits pages by dropping or restoring whole authored sentences of the same section. The 18-page original style has little margin above 85%.
- All five topics are quantitative engineering. Each layout is fixed to its content, so a change in the planner's section layout will fail these replays until the content is updated.

<!-- topic.md -->

## Topic mismatch in unfrozen replay

Investigated on `pf-provider` at 59a4a5e, which merges `cursor/srit-recovery-speed-universe-98a1` (eb466a4). Later commits on that branch, up to 455a6d2, touch only entailment and relation guards in production code and were not merged. The one code change is the fallback guidance fix in 44538c5.

### Finding

**The observation is mainly a harness artifact, and it also exposes a narrower real gap.**

- **Artifact.** Production retrieval and the ledger would each have dropped all three circuit-breaker sources for "Database connection pool sizing for web applications". `Flow.isolated()` replaces those stages. The same scripted author then approves its own plan and report at every model-judged check.
- **Gap.** After research, no general deterministic check compares the requested topic with the plan or the report. If unrelated sources and an unrelated plan reach that point and the model checks approve them, the engine publishes.

No lexical rule was added. It passed the saved corpus, but I judged it unsafe for real requests (see below).

### Reproduction

| Requested topic | Mode | Result |
|---|---|---|
| Circuit breaker (control) | topic | 200, review passed 10/10 |
| Database connection pool sizing | topic | 200, circuit-breaker title, contract keeps the pool topic |
| Database connection pool sizing | title | Stopped: "Figure contract requires er." (incidental) |
| Huffman coding | topic and title | 200 in both |
| Dijkstra shortest paths | title | 200 |
| Salt March, 1930 | topic | 200 (discipline classification forced to software) |

### Production checks

| Stage | Check | Kind | In the harness |
|---|---|---|---|
| Research | `research._scholarly_score`: at least min(2, n) topic terms in the title and two-thirds coverage | Deterministic | Bypassed. Rejects 3/3 sources for the pool topic, accepts 3/3 for the control |
| Research | `broader_scholarly_sources` phrase matching; recovery overlap of at least min(0.4, 1/n) | Deterministic | Bypassed |
| Research | `research_ledger.build` `unsuitable()`: drops DOI sources with zero overlap (unless foundational) and period mismatches | Deterministic | Bypassed. Overlap 0 for 3/3 sources, 0.67 to 1.0 for the control |
| Research | `research_expansion` query plan and SOURCE RELEVANCE SCREEN | Model | Bypassed |
| Plan | `academic_plan.PROMPT`: keep the subject central, mark unrelated sources irrelevant; `remove_rejected` enforces the minimum | Model | Answered by the author. Scripted rejection gives 503 |
| Plan | `analysis_validity.METHOD_PROMPT`: calculation omits the quantity defining the topic (chain analyses only) | Model | Answered by the author. Scripted rejection gives 503 |
| Plan | Truss, probability and comparison requirements for specific topics | Deterministic, narrow | Active, not applicable |
| Report | `REVIEW_PROMPT` "unrelated material"; the payload carries the requested topic | Model | Answered by the author. A scripted finding started a rewrite and nothing was published |
| Report | `quality_gate.check_topic_relevance`: only reinforcement-learning equations in database reports, keyed on the report title | Deterministic, narrow | Active, not applicable |
| Report | `academic.audit` and figure contracts for specific topics | Deterministic, narrow | Active; caused the one incidental stop |
| Report | Evidence contract topic must equal the request (`evidence.py`, `independent_review.py`, `routes_assignments.py`) | Binding only | Active; the content is not compared |

Limits inside these checks:

- Grounded web search results get no lexical filter when collected, and sources without a DOI skip the ledger overlap filter.
- In expansion, `rank()` only orders candidates. Sources without a verified DOI stay fixed, and an unscreened, unavailable or insufficient result returns the original ledger. That fallback still carries `expansion`. Before 44538c5 the planner was told those sources were screened.
- In topic mode the engine accepts the model's title without comparing it to the request.
- The credibility prompt excludes relevance. The substance and coherence prompts have no topic-mismatch category, and the review prompt asks for comparison with the planned objectives, which would themselves be off topic.

### Candidate fix

I evaluated refusing a plan that shares no word with the topic.

| Rule | Saved plans refused | Replay plans refused | Cross-topic pairs caught | Catches the observed case |
|---|---|---|---|---|
| Strict: zero shared stemmed terms | 0/72 (48 topics, minimum overlap 0.5) | 0/6 | 1768/2256 (78%) | Yes |
| Tolerant: prefixes, typos, acronyms | 0/72 | 0/6 | 1274/2256 (56%) | No ("database" matches "data") |

Across 95 saved reports (45 topics) none had zero overlap in title, plan, body or sources. The lowest values were 0.2, 0.5, 0.83 and 0.375.

Why I did not add it, although both rules met the corpus condition:

- The corpus is small and mostly well-formed technical titles. Against the matching saved plans, the strict rule refused invented misspellings ("photoelectrik efect", "ventury metar", "blum filtter"). Both rules refused a romanized Hindi request. These are constructed examples, and I did not check whether live research would serve them.
- The tolerant rule misses the observed case and the Dijkstra case, and tuning it further would fit the rule to these examples.
- Used as a retry inside planning, a false alarm spends extra planning calls. A hard refusal can exhaust recovery for a legitimate student.
- The observed failure needs the research filters and several model checks to fail together, and no saved live report shows it.

If a backstop is wanted later, the safer design is to use zero overlap only as a trigger for one explicit model question about whether the plan addresses the topic. That costs a call and needs live validation.

### Fix: guidance after an expansion fallback (44538c5)

- **Symptom.** When expansion fell back to the original ledger, the planner was told "These sources were screened for relevance. Assign each source to at least one body section." This held for all four fallback statuses.
- **Repair.** For those statuses the planner is now told the sources were not screened, to judge each one itself, and to assign only relevant sources. The `expansion` marker stays because removing it would also turn off the analysis validity, code, coherence, entailment and reliability checks. The other guidance is unchanged, and screened ledgers get exactly the same text as before.
- **Regression.** `tests/test_v15_unscreened_fallback.py`: 5 of its 8 tests failed before the fix.
- **Outcome.** 385 tests in 15 related files pass, and `replay_anchors --only control` passes (200, 19 calls). None of the 12 saved expansion results, including live9c to live9e, was a fallback, so recorded replays are unaffected.
- **Remaining.** The fallback still passes the original sources on, even when the screen had rejected some before an "insufficient" result. A successful expansion can still carry fixed sources without a verified DOI. Plans already checkpointed are reused. The live effect of the new wording is unmeasured.

### Gate

TOPIC-HARNESS (G02) and TOPIC-MODEL-CHECKS (G04) are VERIFIED_OFFLINE for their narrow claims. TOPIC-FALLBACK (G04) is VERIFIED_OFFLINE.

TOPIC-DETERMINISTIC is now CONTAINED_ONLY under G04. FAILED overstated it: the failure appeared only with research bypassed and every model check scripted to approve, while the production filters reject those sources. Past research, containment rests on model verdicts, which is the same pattern as EVID-MODEL in G04. This does not clear G04. I do not consider it a blocker for live9f on its own. Results from the unfrozen author on any topic other than its own remain invalid as evidence. Whether live models reject a mismatch was not measured.
