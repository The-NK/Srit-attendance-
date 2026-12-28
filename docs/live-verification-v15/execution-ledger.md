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
- Project grouping: the API exposes no project identifier on success, and the 429 carries none either. `GEMINI_API_KEY` is in a different project from keys 1–7, because they succeeded on the same per-project, per-model quota while it was exhausted. Whether keys 1–7 shared projects was unknown at inventory time; run42 later showed all eight keys are in different projects (see run42 below).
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

| run41 | `e6a1b82` | bayes | 200 | 42.9 | Re-export on the latest layout; accepted. |
| run41 | `e6a1b82` | enzyme | 200 | 28.0 | Re-export on the latest layout; accepted. |
| run41 | `e6a1b82` | truss | 200 | 51.7 | Re-export on the latest layout; accepted. |

Key pauses in runs 39–40: `466175d3` (`GEMINI_API_KEY`) for `gemini-helium` and `gemini-3-flash-preview` (daily quota, about 2 h). Keys 1–7 served every other request. Overload 503s from `gemini-3.8-flash` and `gemini-3.5-flash-lite` were absorbed by model fallback.

### run42 — benchmark, first attempt (`e062fa5`, 23 cases): 7/23 accepted

| Case | HTTP | Seconds | Failure reason (first attempt) | Fix |
| --- | --- | --- | --- | --- |
| b01-rainwater | 503 | 109.9 | Near-duplicate prose: a writer redraft copied the server analysis text | `15ff888` |
| b02-powerfactor | 503 | 19.1 | Unknown analysis unit `kVAR` | `dfbf131` |
| b03-corrosion | 200 | 228.9 | Accepted | — |
| b04-inflation | 503 | 142.9 | Review: one disputed technical finding on discount and market rates left after two repairs | `0ee952d` (repair feedback); rerun |
| b05-memory | 503 | 154.5 | Review: the source-grounded and general technical checks disagreed on primacy and recency; repairs alternated | `0ee952d` (attribute source findings); rerun |
| b06-microplastics | 503 | 73.4 | Bare 31536000 factor in a step declared in t/a was converted twice (2985601 t/a against 94.608) | `25c4408` |
| b07-antibiotics | 503 | 45.8 | Symbols over ten characters; the repair saw only "Invalid analysis input symbol" | `25c4408` |
| b08-spring | 503 | 33.1 | Table cells kept unsupported limits through claim recovery | `96400ee` |
| b09-hashing | 200 | 94.2 | Accepted | — |
| b10-photoelectric | 503 | 25.0 | J/C declared as eV; the repair saw only "Incompatible units" | `25c4408` |
| b11-irrigation | 503 | 90.9 | Page 12 overflow not repaired within the page-fit passes | `0ee952d` (pass logging); rerun |
| b12-narayan | 503 | 77.0 | Archival citation plus URL was 273 characters, over the 260 width | `4a7a3cc` |
| b13-tunnelling | 503 | 40.6 | Cited measurement with numbers absent from the source stopped the report instead of being recovered | `b02990f` |
| b14-rooftop-solar | 503 | 33.9 | Symbols over ten characters (`AnnualYield`) | `25c4408` |
| b15-webster | 503 | 71.1 | Writer used ₗ (U+2097), missing from the server fonts | `ce4d8ce` |
| b16-overfitting | 200 | 39.5 | Accepted | — |
| b17-crispr | 200 | 172.7 | Accepted | — |
| b18-rcfilter | 503 | 360.4 | Review: both repairs added the same undocumented display equation and were discarded | `0ee952d` |
| b19-eoq | 200 | 167.7 | Accepted | — |
| b20-monsoon | 503 | 97.8 | Review incomplete: citation [2] in block 5.1 unreviewed after three reviewer attempts (served by `gemini-3.1-flash-lite`) | rerun |
| b21-newton | 503 | 201.4 | Claim recovery could not keep evidence markers | `96400ee` if a table cell; rerun |
| b22-refrigeration | 200 | 255.5 | Accepted | — |
| b23-privacy | 200 | 133.8 | Accepted | — |

API calls in run42 by key label: `GEMINI_API_KEY` 35, `_1` 102, `_2` 85, `_3` 80, `_4` 82, `_5` 87, `_6` 81, `_7` 92. Daily `gemini-3-flash-preview` quota (20 per project) was exhausted on all eight keys between 21:56 and 22:27. For each of the 28 key pairs, one key kept succeeding after the other's daily 429 (`runner/project_pairs.py gemini-3-flash-preview run39 run40 run41 run42`), so the eight keys are in eight different projects. Later cases were served by `gemini-helium`, `gemini-3.8-flash`, `gemini-3.5-flash` and the flash-lite models, with 45 s per-minute pauses. The daily quota resets at 00:00 VM time (08:00 UTC).

### run43 — benchmark rerun of the 16 failures (`f332b39`): 2/16 accepted

The run started at 22:57. Each case resumed from its saved stages. Fixes listed below were committed after this run started.

| Case | HTTP | Seconds | Failure reason | Fix |
| --- | --- | --- | --- | --- |
| b01-rainwater | 503 | 113.1 | Page 12 sparse after density repair (span 81.6%, bands 43.6%); the repair had overshot 175 to 386 words and was rejected | `b31c0af` |
| b02-powerfactor | 503 | 14.5 | `acos` unsupported in the analysis | `e234f3c` |
| b04-inflation | 503 | 92.1 | Review: an archival quotation broken by hyphenation did not match its passage | `0aee98c`, `70539b9` |
| b05-memory | 503 | 61.3 | Review: the technical check disputed a cited study's own finding on recency | `78e398a` |
| b06-microplastics | 503 | 63.1 | Saved plan predated the double-conversion check | `e234f3c` |
| b07-antibiotics | 503 | 46.0 | Page 6 imbalanced (bands 44.8%) | open; `6900238` saves the PDF |
| b08-spring | 503 | 82.3 | Polished `δ=` read as an altered analysis table | `31822a8` |
| b10-photoelectric | 503 | 8.7 | J/C against eV; the error did not name the extra charge factor | `fc76b41` |
| b11-irrigation | 503 | 702.5 | Review: source [1] cited for drip components it does not describe; a quotation with subscript spacing | `70539b9` (quotation); citation open |
| b12-narayan | 503 | 47.9 | Saved research held a 290-character reference | `61adaa7` |
| b13-tunnelling | 503 | 140.9 | Review: a small energy printed as 0 J; a source value with prefactor against the verified value | `3d03cc3` (0 J); source value open |
| b14-rooftop-solar | 200 | 104.0 | Accepted | — |
| b15-webster | 200 | 180.1 | Accepted | — |
| b18-rcfilter | 503 | 7.7 | Review: `\frac{1}{1 + jωRC}` was stored as `(1/1 + jω RC)`, so the corrected equation was undocumented; an EMI immunity claim | `0400751` (fraction); claim open |
| b20-monsoon | 503 | 297.9 | Review: IOD and La Niña rainfall directions reversed; example reused from Objectives | open |
| b21-newton | 503 | 114.5 | Gemini 503 and read timeouts in the last recovery step | rerun |

API calls in run43 by key label: `GEMINI_API_KEY` 23, `_1` 48, `_2` 37, `_3` 42, `_4` 34, `_5` 30, `_6` 34, `_7` 34. `gemini-3-flash-preview` returned 429 (daily) on all eight keys. The other models served the run with many 503 "high demand" responses and read timeouts, retried with bounded backoff of 4–60 s.
