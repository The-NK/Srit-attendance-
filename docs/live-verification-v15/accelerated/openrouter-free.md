# Free OpenRouter fallback

Application revision `c54ca4006f4699c1d65f0c01bc1a70919fb8e577`. **Status: implemented and verified offline. Not active, because no OpenRouter credential is configured.** No live generation request was sent to OpenRouter.

## Models available on 2027-01-02

Read from the public `https://openrouter.ai/api/v1/models` catalog and each candidate's endpoint list. Full output: `openrouter-free-catalog.json`.

| Model | Use | Context | JSON support |
| --- | --- | --- | --- |
| `z-ai/glm-5.3:free` | Planning, writing, verification, citation review, repair | 1,048,576 | JSON mode and schema |
| `google/gemma-4-31b-it:free` | Light stages only | 262,144 | JSON mode |
| `google/gemma-4-26b-a4b-it:free` | Light stages only | 262,144 | JSON mode |
| `prime-intellect/intellect-4:free` | Light stages only (no published benchmark) | 1,048,576 | JSON mode and schema |

Rejected: `nvidia/nemotron-3.5-super-vl:free` (endpoint down at the time), three other Nemotron models (no JSON mode), `particle-ai/particle-1`, `recursive/flint-v1.1` and `scaledown/toolcall` (coding or tool specialists), `liquid/lfm-3-1.7b` (too small), two `~latest` aliases and the `openrouter/free` router (the model behind them can change).

## Behaviour

- `SRIT_ALLOW_PAID_PROVIDERS=0` with any of `OPENROUTER_API_KEY`, `OPENROUTER_API_KEY_<n>` or `OPENROUTER_API_KEYS` adds free OpenRouter after Gemini. Without a key nothing changes.
- A model needs a `:free` id and exactly zero for every price in both the catalog and all of its endpoints. Missing or unreadable prices are refused. Each request names one model, sets `provider.max_price` to zero and sends no fallback list or plugins. A reported nonzero cost turns the route off for 24 hours.
- Substantive and unrecognised stages use capable models only, whatever `SRIT_REQUIRE_CAPABLE_MODELS` says. A capable model needs 128k context, 16k output and either a reviewed family or a catalog benchmark score of at least 30. Light models serve only classification, research planning and indicator choice.
- Answers must be one complete JSON object. They return through the same `_call_llm_json` entry as Gemini answers, so review IDs, verified analysis, provenance and every academic gate apply unchanged.
- When Gemini's daily quota is known to be spent, Gemini is skipped. When a fallback is ready, Gemini gets 60% of the deadline.
- OpenRouter quota is read from `GET /api/v1/key` and capped locally at 20 requests a minute. Each request makes at most three attempts. Failing models cool down individually, and a route known to be out is not called again.
- OpenRouter counts free usage globally, so extra keys are used only when a key is rejected. They do not add quota.
- With the flag at `0` or any unrecognised value, paid providers are refused even when `AI_PROVIDER` names one, and again just before sending. An unset flag keeps the earlier behaviour.
- `OPENROUTER_MODEL` or `OPENROUTER_FREE_MODELS` can narrow the choice. Pinned models pass the same checks.
- Diagnostics appear under `providers.openrouter.freeRouting` in provider status: model ids, reason codes and counts only.

## Evidence

- `tests/test_v15_openrouter_free.py`: 69 cases covering fallback, missing credentials, unavailable models, malformed output, quota, timeouts, concurrency and paid rejection.
- Full offline suite: 2000 passed and 69 subtests. Node: 35 passed.
- Offline replay of the captured 9-page report: all three styles exported with PDF and DOCX.

## Limitations

- Only one capable free model qualifies today. If it is down or withdrawn, substantive stages wait as before.
- Capability comes from catalog metadata. Output quality and latency on real reports are unmeasured.
- Accounts that have bought fewer than 10 credits get 50 free requests a day. A 9-page report is estimated at 22 to 56 calls.
- Cooldowns and counters are per process and reset on restart.
- Some free endpoints retain prompts. SRIT applies the same redaction it uses for Gemini. If the account's privacy settings exclude free endpoints, OpenRouter answers 404 and the route is treated as unavailable.
- OpenRouter provides no grounded search. Source discovery uses the existing academic fallback.
- Gemini and Groq are still classed as free by provider. SRIT cannot see whether their accounts have billing enabled.

## To activate

Set `OPENROUTER_API_KEY` as a secret, keep `SRIT_ALLOW_PAID_PROVIDERS=0`, and run `python scripts/probe_openrouter_free.py --live`. It sends at most two one-line requests.
