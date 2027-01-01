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
