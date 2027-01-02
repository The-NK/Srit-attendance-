# Final free-provider and production readiness (2027-01-02)

**Verdict: NOT READY.** One live 9-page report completed on a single submission and passed the automated export checks, but an independent reading found academic defects. Generation took 421 s against a 60–120 s target. Do not merge or deploy without owner approval.

## Revisions

| Role | Commit |
|---|---|
| CI-green starting revision, first live run | `4029cd06abc67adee13982623b506f2bd7fd9038` |
| First corrections, second live run | `2644ddb03a4398b89e2d08c874ce588643f5668a` |
| Second corrections, offline evidence only | `eb000650d763ec002ed4210ac1110c8bd4c5e682` |

This record and `live-9cd-metrics.json` are in the documentation commit that follows `eb00065`. Its hash and hosted CI run are on PR #7. `2644ddb` was tested live before hosted CI ran on it, because CI runs only on pushes to the pull request and both corrections were pushed together.

## Providers

- Gemini: 19 unique keys. All 19 served `gemini-3-flash-preview`. The observed daily limit is 20 requests per project for that model. Six keys were exhausted early from earlier use. Project membership of the keys is not exposed, so 19 keys are not counted as 19 separate quotas.
- OpenRouter: 15 unique keys, all in one free-tier account that shares 50 requests a day. 48 remained after the second live run.
- Paid providers: `SRIT_ALLOW_PAID_PROVIDERS=0` and `SRIT_REQUIRE_CAPABLE_MODELS=1`. No paid provider was authorized or configured. The OpenRouter call in the live run cost 0.
- Gemini billing status cannot be read through the API. Every quota refusal that named a tier named the free tier.
- After a credential error the router can try the Vertex express endpoint. The test harness blocked that endpoint. The application code still allows it.

## Provider certification

- OpenRouter probe: four zero-priced models qualified. `z-ai/glm-5.3:free` is the only capable one and returned valid structured output. The light-tier probe was rate-limited. Ten other free models were rejected for capability, missing JSON mode, unavailable endpoints, specialisation or a moving alias.
- In live use `z-ai/glm-5.3:free` returned 429 once in the first run and produced the academic plan in 37 s in the second.
- Gemini probes: `gemini-3-flash-preview` 0.6–0.8 s, `gemini-helium` 2.5–38.7 s, `gemini-3.8-flash` and `gemini-3.5-flash` mostly timed out, `gemini-2.5-flash` 404.
- Grounded search was refused (429) in both runs. The search breaker opened and academic discovery took over.

## Live runs

Each run was one fresh submission of a previously unused case-study topic, with no manual Resume.

| | live9c | live9d |
|---|---|---|
| Revision | `4029cd0` | `2644ddb` |
| Topic | Flow measurement using a Venturi meter | Token bucket rate limiting in web APIs |
| Result | 503 `ACADEMIC_VERIFICATION_INCOMPLETE` | 200, all three styles verified |
| Elapsed | 365.38 s | 420.87 s |
| Provider calls (successful) | 90 (77) | 106 (96) |
| Failed calls | 10 × 429, 1 × 503, 1 timeout, 1 cancelled | 7 × 429, 1 × 503, 1 timeout, 1 cancelled |
| Automatic pipeline passes | 3 | 3 |
| Review retries | 7 (6 contradictory verdict, 1 quote) | 4 (all quote) |
| Plan rebuilds | 1 | 1 |
| Repair calls | 13 | 15 |

Wall seconds per stage. Stages nest and overlap, so they do not add up to the total.

| Stage | live9c | live9d |
|---|---|---|
| Independent review, total | 195.5 | 199.0 |
| Planning | 89.4 | 118.0 |
| Research expansion | 35.7 | 56.2 |
| Source screening | 32.9 | 43.7 |
| Section review | 79.5 | 57.6 |
| Entailment | 41.0 | 18.9 |
| Repair | 26.5 | 26.4 |
| Technical check | 7.8 | 26.9 |
| Coherence check | 10.2 | 14.6 |
| Writing | 12.9 | 14.6 |
| Analysis check | 10.0 | 8.3 |
| Whole-report check | 6.1 | 9.0 |

The harness set `SRIT_MAX_PROVIDER_CALLS` (150 and 120). That setting makes review checks run one after another. `render.yaml` does not set it, so production review can overlap up to three calls. The measured times are therefore likely higher than an uncapped run, by an amount that was not measured.

The 17-page and 24-page live gates were not run. The 9-page result did not pass independent checking, and about 100 Gemini calls remained against the 192 that the existing rule requires.

## Corrections in `2644ddb`

- A `fail` verdict with no blocking finding was carried into every retry, so the review could never settle. The retry now shows the conflict. An explicit pass settles it, and a repeated fail makes the reviewer's minor findings blocking.
- A rejected table row that survives repair is withdrawn when at least two body rows remain.
- After final cleanup only changed, open and summary sections are reviewed again, and a failed cleanup keeps settled reviews for the next pass.
- A sentence that refers to a deleted value is removed with it.
- New sensitivity analyses leave out inputs that a 10% rise would push past a bound of 1 or 100%.
- A model that is unproven or has timed out gets at most 40 s per attempt when an alternative of the same class exists. Time left unused by a failed fallback returns to Gemini.

## Independent check of live9d

Exports: classic, modern and original PDFs each have 9 pages. Each DOCX has 6 tables and 4 images. All six files contain the computed result and the code. DOCX files were inspected structurally and were not rendered in Word. Contact sheets of all 27 pages show no overlap or clipping.

Correct: 500 + 100 × 10 = 1500, 1500 / 10 = 150, 150 / 1.2 = 125, and the sensitivities 9.1%, 6.7% and 3.3%. The code's assertions hold.

Defects:

- References [2] and [5] are the same DOI.
- Section 7.1 Results holds one sentence that refers to deleted text. Page 7 is 78.5% filled.
- "Figure 3 shows the structure named in its caption." sits in the middle of a paragraph.
- A major finding on the conclusion disappeared when unchanged text was reviewed again. The conclusion treats requests per second as service availability.
- The code resets its timestamp when the clock moves backwards. The text wrongly says the count never drops below the request cost.
- Rates are printed as "1 / s". The consistency check `avgRPS ≥ rFill` is true by construction.
- Figure 1 labels a token flow as "Power".
- Some citations overstate their sources, for example presenting proposals as current practice. The objective promises a DDoS evaluation that the report does not perform.

## Corrections in `eb00065`

- Sources recovered by the fallback search were not deduplicated across services and queries. Every path now keeps one record per DOI, address or title.
- A reviewer's defect about the wording of one paragraph stays open while that paragraph is unchanged, including across automatic passes. Defects that depend on other sections can still clear.
- Deleting a sentence no longer leaves only its dependent follower. The paragraph is rewritten, dropped when the section has other prose, or replaced from a source.
- Page filling drops a sentence that depended on a rejected one and inserts text before a closing figure pointer.
- A repair answer without its enclosing `changes` field is accepted.
- When an input name such as "measured pressure" or "observed window" is the only reason a plan fails and the student gave no notes, the name becomes "assumed" and the same checks run again. Both live runs rebuilt the whole plan for this.

## Pocket Universe

No frontend file changed. The server code does not reference Pocket Universe, and the module loads only on request and is torn down before downloads render. The Node tests passed again. The earlier browser measurements in `pocket-universe.md` still apply. No new browser measurement was made.

## Offline verification

- `2644ddb`: pytest 2018 passed.
- `eb00065`: pytest 2027 passed with 69 subtests, including 27 in `tests/test_v15_live_recovery.py`. Node 35 passed.
- Offline reports 14/14, including the 24-page `motor` case in all three styles. This covers layout at the boundary only.
- `verify_student_tools` passed. Attendance, PPT generation, disabled-tool settings and `render.yaml` are unchanged.

## Unresolved risks

- `eb00065` has no live evidence. Holding defects open can lower the completion rate.
- 96 successful calls for one 9-page report is well above the earlier estimate of 56 for heavy repair. Three passes and repeated repair rounds dominate time and quota.
- Automated review still accepts overstated citations, weak checks, flawed edge-case code and unsuitable diagram edge types.
- The timeout cap does not apply to a model that has already succeeded, as happened with `gemini-helium` in live9d.
- OpenRouter has one capable free model and 50 requests a day, too few to carry a report alone.
- Gemini billing status is unobservable and the Vertex fallback remains in the code.
- Checkpoints stay on ephemeral disk under Render Free.

## Next step

The scheduled 9-page check after 2027-01-03 08:00 UTC is kept, because no live run has passed. It should run once, on the CI-green head of this branch. No other run was started.
