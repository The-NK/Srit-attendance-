# AI Agents live smoke — 2027-01-01

Isolated assignment-endpoint run for topic `AI Agents`, Mini Project, 17 pages, ORIGINAL style, with notes, equations, and optional references empty. Paid providers stayed disabled (`SRIT_ALLOW_PAID_PROVIDERS=0`). The archived 48-case benchmark was not restarted. No merge or deployment was performed.

Existing offline and archived verification under `docs/live-verification/` and `docs/live-verification-v15/` is unchanged.

## Credential inventory

Visible provider variables: `GEMINI_API_KEY`, `GEMINI_API_KEY_1`.

| Family | Unique nonempty keys |
| --- | ---: |
| Gemini | 2 |
| Groq, OpenAI, Claude, Grok, DeepSeek, Mistral, OpenRouter | 0 |

One minimal authorized Gemini request returned HTTP 200. No secret values are recorded here.

## Generation outcomes

The first submission created draft `fbb5842728204744` and stopped during code repair because the restricted interpreter rejected a dictionary lookup call (`tools[task](task)`).

A later resume reused the saved research and completed planning, writing, and page fit, then stopped at independent review. One review repair returned the flagged min-heap paragraph unchanged. A further resume stopped on a method sentence that the reviewer had labeled as a computed result.

Recovery changes on this branch:

- The educational interpreter accepts a user-defined function or lambda retrieved from a dictionary or list.
- A method or operation sentence with no calculated result is treated as report scope when the reviewer labels it computed.
- An unchanged paragraph rewrite is not treated as a completed repair, so targeted repair can still run.

After those changes, resume of the same saved draft completed in 120 seconds. Independent review passed 20/20 sections. Two minor findings remained: a repeated definition in section 1.1, and the SDG section discussing fault tolerance without naming an SDG.

## Export checks

All three styles downloaded as PDF and DOCX. Each PDF is exactly 17 pages, with no empty pages.

| Style | PDF SHA-256 | PDF pages | Citations | Code | References | DOCX tables |
| --- | --- | ---: | ---: | --- | --- | ---: |
| modern | `e26a03e43083dacfd2b742e586b49fcccc6578a754193d0ba7707903d073c593` | 17 | 50 | present | present | 12 |
| classic | `1401f6774d547d86b55518ed622c12a6b34e0c793845bd2885c43d85099f4389` | 17 | 50 | present | present | 12 |
| original | `e5b5e2bf28ad735a557ecbeea12345268f5abcf07e8f92983cb24b5481747c52` | 17 | 50 | present | present | 12 |

The ORIGINAL PDF includes the verified `heapq` dispatcher, four figures, four tables, the illustrative calculation `T = n * n = 10000`, and references [1]–[4]. Diagram QA scored 9.0 and noted that the prose does not explicitly refer to the figures.

## Local checks after the recovery changes

- `python -m pytest -q --tb=line tests/` — 1573 passed, 1 failed, 69 subtests passed. The failure is `tests/test_tools_full.py::test_cross_provider_failover_gemini_503_to_openai`. That mocked test expects OpenAI failover, and `SRIT_ALLOW_PAID_PROVIDERS=0` disables paid fallback. The same test passed when the paid gate was unset.
- `python -m unittest discover` — 179 tests, OK.
- `node --test` on the frontend suites — 16 passed.

## Release note

The saved live request recovered to complete 17-page exports in all three styles. The first submission did not finish without recovery. Human academic review remains advisable. This branch is not merged or deployed.

## Reliability gate — 2027-01-01

A later isolated submission on commit `943d3d2` used a new data directory and port. Topic `AI Agents`, Mini Project, 17 pages, ORIGINAL style, notes and references empty, SDG 9 selected. Paid providers stayed disabled. The archived records above are unchanged.

This session still saw two nonempty Gemini key names, `GEMINI_API_KEY` and `GEMINI_API_KEY_1`. Capable flash models returned daily-quota 429 responses. The run continued on flash-lite models, with intermittent 503 high-demand responses.

Draft `e4cc3fd9bcb046f1`, job `c052201a16e4fb3c6dd4b637f58ecfde`, finished in 328 seconds with no manual Resume. The server recovered once inside the same job after `ACADEMIC_VERIFICATION_INCOMPLETE`. Independent review then passed 20/20 sections with no remaining findings.

The generated example keeps one assertion. Independently, `check_policy` keeps an action only when it is absent from the constraint list. With actions `trade`, `query_db`, and `shutdown`, and policy `shutdown`, the result is `['trade', 'query_db']`. The restricted interpreter executed the program, and the assertion expects that same list. The worked calculation `P = T * A - (V * C)` with `T = 100`, `A = 0.9`, `V = 5`, and `C = 2` equals 80, matching the printed steps.

| Style | PDF SHA-256 | PDF pages | Citations | Code | Figure refs | SDG 9 | DOCX tables |
| --- | --- | ---: | ---: | --- | --- | --- | ---: |
| modern | `cd74f7ccdf07932a3d8f8370a04c5ae45a7e82591a8676ba4924c01ba7464eaa` | 17 | 52 | present | 1–4 | present | 12 |
| classic | `bcc86055097f0c11cf0d46f12ea52fee0bf24f9f102792284ec4373a10ef4b67` | 17 | 52 | present | 1–4 | present | 12 |
| original | `6dd71641615ab7701904a6b5d54504c0834bee9c64cca899554ad76c6fcd9133` | 17 | 52 | present | 1–4 | present | 12 |

Each PDF has no empty pages. Body pages meet the 76% fill gate, the 45% band gate, and the 100 pt gap gate. Page 15 is listed as underutilized at 82.0% fill on the original style, which remains above 76%.

Local checks on the code commit before this note:

- Full offline regression: unittest 179 OK, pytest 1609 passed and 69 subtests passed, frontend syntax, frontend 16 passed, offline PDF/DOCX 14/14, offline student tools.
- Hosted CI on `943d3d2` passed: Ubuntu tests, Windows tests, and report verification.

Human academic review remains advisable. This branch is not merged or deployed.

A later recovery is recorded in `docs/live-verification-v15/ai-agents-evidence-closure.md`. The original exports were reopened on the generating VM and rehashed. The checkpoint JSON files were unavailable after successful job completion. The report was not regenerated.

The later academic reliability certification is recorded in `docs/live-verification-v15/ai-agents-academic-certification.md`. That pass did not reuse the earlier 20/20 review.

A later saved-report repair requalified claims 3.1, 5.2, 6.5, 6.6, and 6.10 and re-exported all three styles from that saved response with zero language-model calls. The repaired hashes and the independent abstract comparison are in the evidence-closure note. This branch is not merged or deployed.
