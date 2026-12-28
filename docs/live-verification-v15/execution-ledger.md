# V15.1 execution ledger (sanitized)

Keys appear only by environment label and an 8-character SHA-256 fingerprint. No key value, prefix or project identifier is recorded. Per-call detail, generated from the labelled run logs, is in `execution-ledger.json`. Times are VM time (UTC−8) unless marked UTC.

## Key inventory — 28 Dec 05:41 UTC (one minimal `generateContent` request per key, `gemini-3.5-flash-lite`)

| Label | Length | SHA-256 (8) | Result | Project availability |
| --- | --- | --- | --- | --- |
| `GEMINI_API_KEY` | 53 | 466175d3 | 429 `GenerateRequestsPerDayPerProjectPerModel-FreeTier` (limit 500), retry 8336 s | Free tier; daily flash-lite quota exhausted until 00:00 (08:00 UTC) |
| `GEMINI_API_KEY_1` | 53 | 05680534 | 200 | Available; not in the exhausted project |
| `GEMINI_API_KEY_2` | 53 | 5ee8d98a | 200 | Available; not in the exhausted project |
| `GEMINI_API_KEY_3` | 53 | 044cc0f0 | 200 | Available; not in the exhausted project |
| `GEMINI_API_KEY_4` | 53 | 8384caac | 200 | Available; not in the exhausted project |
| `GEMINI_API_KEY_5` | 53 | 54840101 | 200 | Available; not in the exhausted project |
| `GEMINI_API_KEY_6` | 53 | 3783a7f1 | 200 | Available; not in the exhausted project |
| `GEMINI_API_KEY_7` | 53 | dcc3aa10 | 200 | Available; not in the exhausted project |

- All eight values are distinct. `GEMINI_API_KEY_1` is defined as `Gemini_API_Key_1`; Windows environment names are case-insensitive, so the portal reads it as `GEMINI_API_KEY_1`.
- Project grouping: the API exposes no project identifier on success, and the 429 carries none either. `GEMINI_API_KEY` is in a different project from keys 1–7, because they succeeded on the same per-project, per-model quota while it was exhausted. Whether keys 1–7 share projects with each other is **unknown** until one of them is exhausted.
- Remaining quota cannot be read from the API. Free-tier limits observed: 500 requests a day for `gemini-3.5-flash-lite`, and 20 a day for `gemini-3-flash-preview`, `gemini-3.8-flash` and `gemini-helium`, each per project and model.

## Failover

`portal/gemini_router.py` (`ac94e1e`):
- A 429, 401 or 403 pauses only that key for that model, for the retry delay the API gives (3600 s for 401 and 403).
- The router moves to the next ready key, and cools the model only when every key is paused.
- Logs name keys by fingerprint.
- Saved generation stages are untouched by a key switch, because checkpoints are keyed by content, not by credential.

## Runs

| Run | Commit | Case | HTTP | Seconds | Notes |
| --- | --- | --- | --- | --- | --- |
| run39 | `d7a0f7f` | dijkstra | 503 | 67.5 | "5. Scope: The cited source passage does not establish this published claim". The reviewer's exact quote ended with "...", which the quote check rejected. |
| run39 | `d7a0f7f` | printing | 503 | 15.7 | Citation review missing for block 3.3: the reviewer classed "this seminar report synthesizes … [1, 2, 3]" as scope and gave no verdict for its citations. |
| run40 | `3250b07` | printing | 200 | 69.3 | Accepted. |
| run40 | `3250b07` | dijkstra | 200 | 43.4 | Accepted. |

Key pauses in runs 39–40: `466175d3` (`GEMINI_API_KEY`) for `gemini-helium` and `gemini-3-flash-preview` (daily quota, about 2 h). Keys 1–7 served every other request. Overload 503s from `gemini-3.8-flash` and `gemini-3.5-flash-lite` were absorbed by model fallback.
