# Capability-aware quota routing

Base revision `f7f15d8`. No live model calls were made for this change. All before/after figures come from a fake transport.

## Evidence

Two live runs (9 and 17 pages, six configured keys, revision `70c2d85`) each opened with 30 grounded-search calls answered 429 and one answered 404. The 429s carried only a generic "exceeded your current quota, please check your plan and billing details" message, with no metric and no retry delay. The general router treated each as a 45-second per-model rate limit and walked six models with five keys each. The 404 said `gemini-2.5-flash` is no longer available to new users, and the 17-page run later asked for that model again during generation.

| Run | Calls | 200 | Search 429 | Daily 429 | 404 | 503 | 55 s timeouts |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 9 pages | 86 | 45 | 30 | 3 | 1 | 6 | 1 |
| 17 pages | 150 (harness cap) | 81 | 30 | 10 | 2 | 11 | 16 |

In the 17-page run, successful calls on one model took up to 52.6 s, so the 55 s read timeout was kept.

## Search routing (`portal/capabilities.py`)

Grounded search now has its own router and an expiring cache keyed by provider, capability, model and project. A project is the one named in a provider error, one declared in `SRIT_GEMINI_KEY_PROJECTS` (for example `GEMINI_API_KEY=a,GEMINI_API_KEY_2=a`), or otherwise the single key.

| Search response | Scope | State | Expiry |
| --- | --- | --- | --- |
| 429 with no quota detail, project never served search | project, all models | exhausted | 15 min, 1 h, then 6 h |
| 429 with no quota detail, project has served search | project + model | rate_limited | 60 s |
| 429 with a quota id or retry hint | project + model | rate_limited | provider hint |
| Daily quota | project + model | exhausted | Pacific midnight reset |
| Search-specific quota without a per-model marker | project | as above | as above |
| Quota limit of 0 | project (or project + model) | unsupported | 6 h |
| 400 saying search is unsupported | model | unsupported | 6 h |
| 401, 403, invalid key | project, or project + model for a generic 403 | unsupported | 1 h |
| 404 saying the model is gone | model, both capabilities | unsupported | 24 h |
| Other 404 | model | unsupported | 6 h |
| 5xx or timeout | model | unavailable | 60 s |

- Until a route has succeeded, one caller probes and concurrent callers wait. A refused probe ends all of them. After a success, calls fan out on that route for up to an hour.
- One request makes at most 6 attempts and stops after 3 projects refuse without detail or after 2 transient failures.
- A failed round opens a breaker for that key set for 1, 5, then 15 minutes. The next round starts with projects not yet probed. Every block expires.
- Search refusals do not affect generation, except an explicit generation daily quota or a retired model. Generation's daily-quota, credential and retired-model state does apply to search.
- Only Gemini and OpenAI are used for search, and only from the existing authorized chain. Previously any non-Gemini backup led to OpenAI search if an OpenAI key existed. No paid fallback was added.
- `SRIT_GROUNDED_SEARCH=0` turns grounded search off.

## Academic fallback

An empty search result leads, as before, to the planner's scholarly lookup, registry verification and research expansion. While search is known to be blocked, two lookups are added on the existing Crossref service: books, reference entries, reports, standards and dissertations in `scholarly_sources`, and reports, standards and dissertations in expansion. If the plan named no overview, the core query is tried as an exact article name, used only to follow its cited works. All results pass the same relevance filters, screening, registry verification and ordering.

## Generation

- A model retired by a 404 stays out when model discovery refreshes, for 24 h.
- In report stages, a model with two timeouts in 15 minutes, or one that has never succeeded and has failed twice, is tried after a working model of the same class. Eligibility and `SRIT_REQUIRE_CAPABLE_MODELS` are unchanged, and the deferred model still serves when no alternative is ready.
- The single 503 retry is skipped when a concurrent request has already cooled that model, and avoids a key paused meanwhile.
- Retry hints such as `4h43m41s` are parsed.

## APIs

```python
# portal/ai_provider.py
preflight_capabilities(required=("generation", "search")) -> dict
# {"ready": bool, "capabilities": {name: {"state", "usable", "provider", "retryAfterSeconds"[, "fallback"]}}}
# Makes no network call. "unknown" counts as usable; the first real search is the probe.
grounded_search_blocked() -> bool
failure_class(exc) -> str  # "transport" | "quota" | "invalid_response" | "budget" | "other"

# portal/job_metrics.py
start() -> JobMetrics      # sets the context; call before spawning child tasks
stage(name)                # `with` context manager
record_call(status=200, *, kind=None, search=False, seconds=0.0, stage=None, provider=None)
metrics.snapshot() -> dict # version, wallSeconds, calls{total,byKind,byStatus,byProvider},
                           # stages{name: {runs, wallSeconds, callSeconds, calls}}, events
current(); stop(); event(name); timed(name)
```

`failure_class` walks `__cause__` before `__context__` and reads `provider_code`, `code` and `failure.code`. Budget, quota, transport and explicit provider codes outrank a wrapping `ValueError`. Any other `ValueError` is `invalid_response`.

Calls are counted at the HTTP send in `_metered_provider_call` and `ProviderAdapter.complete_json`. `model_tiers.scope` times each report stage, and research discovery and expansion are timed. Status classes are `ok`, `rate_limited`, `not_found`, `denied`, `client_error`, `server_error`, `timeout`, `network`, `cancelled` and `error`. Stage names must be short lowercase identifiers; others become `other`.

## Fake-transport measurements

`tests/test_v15_quota_routing.py` replays the observed pattern with six keys. "Before" is the unchanged general router.

| Scenario | Before | After |
| --- | --- | --- |
| First refused search | 31 calls | 3 calls |
| Next 10 searches | n/a | 0 calls |
| 8 concurrent searches, all refused | n/a | 3 calls, peak 1 in flight |
| Two keys declared as one project | n/a | 1 call |
| Working key, 4 concurrent searches after the probe | n/a | 4 calls, overlapping |
| Repeated 503 on search | up to 3 | 2 calls |

## Limitations

- The unexplained 429 is inferred to cover the whole project. A project that allows search on only some models, and refuses the first one this way, loses search until the block expires.
- A working key after three refused projects is found in a later round, at least a minute later. With more than six keys this takes longer.
- State is per process and is lost on restart. Keys sharing a project are grouped only when declared or named in an error.
- `preflight_capabilities` is not yet called by the job runner. Search checks the same state itself.
- The added Crossref lookups were exercised only with fake responses. The existing services have no general web index, so some official documentation and standards found through web grounding have no direct substitute.
- Deferring slow models was not measured live. The first timeout on a model still costs the full read timeout.
- Metrics follow `contextvars`. Work in a plain thread or executor without a copied context is not counted, and a cancelled call is recorded as `cancelled` even when an outer deadline caused it.
- The OpenAI search path caches refusals but has no single-probe gate.
