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

## Key inventory — 28 Dec 08:00 UTC, after the daily reset (14 keys, one minimal request each, `gemini-3.5-flash-lite`)

Keys are discovered from `GEMINI_API_KEY`, `GOOGLE_API_KEY`, `GEMINI_API_KEYS` and any `GEMINI_API_KEY_<n>` (`ddc8b7c`). Details are in `key-inventory-2026-12-28T0800Z.json`.

| Label | Length | SHA-256 (8) | HTTP |
| --- | --- | --- | --- |
| `GEMINI_API_KEY` | 53 | 466175d3 | 200 |
| `GEMINI_API_KEY_1` | 53 | 05680534 | 200 |
| `GEMINI_API_KEY_2` | 53 | 5ee8d98a | 200 |
| `GEMINI_API_KEY_3` | 53 | 044cc0f0 | 200 |
| `GEMINI_API_KEY_4` | 53 | 8384caac | 200 |
| `GEMINI_API_KEY_5` | 53 | 54840101 | 200 |
| `GEMINI_API_KEY_6` | 53 | 3783a7f1 | 200 |
| `GEMINI_API_KEY_7` | 53 | dcc3aa10 | 200 |
| `GEMINI_API_KEY_8` | 53 | 09161122 | 200 |
| `GEMINI_API_KEY_9` | 53 | 686771b9 | 200 |
| `GEMINI_API_KEY_10` | 53 | e2dd7393 | 200 |
| `GEMINI_API_KEY_11` | 53 | 5b17f241 | 200 |
| `GEMINI_API_KEY_12` | 53 | 21841c72 | 200 |
| `GEMINI_API_KEY_13` | 53 | c5f4a248 | 200 |

All 14 values are distinct. Whether keys 8–13 share projects with each other or with keys 0–7 is not established; the router treats a daily 429 as exhausting only that key's project for that model.

## Failover

From `c3fd49e`, the router classifies each failure as a rate limit, daily quota, credential error, model unavailability or overload, and keeps separate health per key and per model. A daily 429 pauses that key for that model until the next 00:00 Pacific reset. A model 503 cools only that model (60, 120 and then 300 s) and defers it while another model is healthy. The model order is `gemini-helium`, `gemini-3.8-flash`, `gemini-3.5-flash-lite`, `gemini-3-flash-preview`, then the remaining flash models, so after a 503 from the first two most calls are served by `gemini-3.5-flash-lite`. At most four key switches are made per request.

Earlier behaviour, `portal/gemini_router.py` (`ac94e1e`):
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

### runs 44–49 — the 14 open benchmark cases, resumed from saved stages (14 keys)

Each run resumed every case from its saved checkpoints; a retry continues from the preserved review draft. Every listed fix has a regression test on a different subject. b16 (accepted in run42) was reopened because its illustrative analysis added a bias term to a variance (`cvvar = sigma2 / v + biasapprox`); the formula check from `5e8247f` rejects that step.

| Run | Commit | Case | HTTP | Seconds | Failure reason | Fix |
| --- | --- | --- | --- | --- | --- | --- |
| run44 | `ddc8b7c` | b01-rainwater | 503 | 107.3 | Repeated derivation sentence (4.1); citation not supporting a methodology claim | `9626510`; rerun |
| run44 | `ddc8b7c` | b02-powerfactor | 200 | 78.2 | Accepted | — |
| run44 | `ddc8b7c` | b04-inflation | 503 | 72.1 | Review incomplete: citation verdict missing for block 1.2 | `6f9256e` |
| run44 | `ddc8b7c` | b05-memory | 503 | 123.5 | Review: delay and recency direction; a methodology citation | rerun |
| run44 | `ddc8b7c` | b06-microplastics | 200 | 57.8 | Accepted | — |
| run44 | `ddc8b7c` | b07-antibiotics | 503 | 31.4 | Prose repeated the elimination-rate derivation | `9626510` |
| run44 | `ddc8b7c` | b08-spring | 200 | 74.8 | Accepted | — |
| run44 | `ddc8b7c` | b10-photoelectric | 503 | 5.3 | J/C against eV | `d4970e0` |
| run44 | `ddc8b7c` | b11-irrigation | 200 | 18.7 | Accepted | — |
| run44 | `ddc8b7c` | b12-narayan | 503 | 158.9 | Review: source [2] applied to Narayan, which it does not discuss | rerun |
| run44 | `ddc8b7c` | b13-tunnelling | 503 | 12.8 | Measured-claim check applied to a whole block, not the sentence with the figure | `efd4b62` |
| run44 | `ddc8b7c` | b18-rcfilter | 503 | 39.7 | Review: attenuation in dB and an inconsistent abstract | `6146c41` |
| run44 | `ddc8b7c` | b20-monsoon | 200 | 64.3 | Accepted (IOD, El Niño and La Niña directions now correct) | — |
| run44 | `ddc8b7c` | b21-newton | 200 | 235.5 | Accepted | — |
| run45 | `9626510` | b04-inflation | 200 | 20.0 | Accepted | — |
| run45 | `9626510` | b07-antibiotics | 503 | 109.3 | Review: source 1 reports antibiotic failure, not resistance | rerun |
| run45 | `9626510` | b10-photoelectric | 503 | 13.6 | Physical-constant input rejected as over the input cap | `6b45126` |
| run46 | `efd4b62` | b10-photoelectric | 503 | 54.4 | A wavelength conversion factor applied twice (Hz/nm/s) | `b0bfbc1` |
| run46 | `efd4b62` | b13-tunnelling | 503 | 96.0 | Citations to fringe sources (a "divine axioms" theory and an "acoustic-fluidic vacuum") | `5e8247f`, `6ca1bf1` |
| run46 | `efd4b62` | b18-rcfilter | 503 | 48.5 | Review: DC behaviour of the shunt capacitor; repair rejected for "1000 hz" | `b0bfbc1`; rerun |
| run46 | `efd4b62` | b05-memory | 200 | 77.5 | Accepted | — |
| run46 | `efd4b62` | b07-antibiotics | 503 | 33.7 | Review: an Objectives citation | rerun |
| run46 | `efd4b62` | b12-narayan | 200 | 23.8 | Accepted | — |
| run46 | `efd4b62` | b01-rainwater | 503 | 25.8 | Protected analysis restated the inputs | `b0bfbc1` |
| run47 | `5e8247f` | b18-rcfilter | 200 | 105.1 | Accepted | — |
| run47 | `5e8247f` | b01-rainwater | 503 | 144.0 | Formula check rebuilt a storage step (5% of harvest); review: an Abstract citation | rerun |
| run47 | `5e8247f` | b13-tunnelling | 503 | 120.5 | Saved plan predated the credibility check, so the fringe sources stayed cited | `6ca1bf1` |
| run47 | `5e8247f` | b10-photoelectric | 503 | 32.5 | Formula check treated values as bare numbers and rejected correct eV steps | `6ca1bf1` |
| run47 | `5e8247f` | b07-antibiotics | 503 | 92.3 | Review: Summary citation; abstracts cited for DOT and DDD metrics | rerun |
| run47 | `5e8247f` | b16-overfitting | 503 | 14.8 | Formula check rejected `cvvar`; the rebuilt code used `_`, rejected without naming it | `6ca1bf1` |
| run48 | `6ca1bf1` | b10-photoelectric | 503 | 65.6 | Stale saved formula verdict; printed substitution `/ 400` for 400 nm | `38c335c` |
| run48 | `6ca1bf1` | b16-overfitting | 503 | 82.1 | Formula check rejected a standard-error step (correct); review: a Conclusion citation | rerun |
| run48 | `6ca1bf1` | b13-tunnelling | 200 | 187.0 | Accepted; sources [2] and [3] excluded as not credible | — |
| run48 | `6ca1bf1` | b01-rainwater | 200 | 54.9 | Accepted | — |
| run48 | `6ca1bf1` | b07-antibiotics | 503 | 234.8 | Review: Summary citation; a citation on the report's own future work | rerun |
| run49 | `38c335c` | b10-photoelectric | 200 | 152.1 | Accepted | — |
| run49 | `38c335c` | b16-overfitting | 503 | 22.0 | Review: a LOOCV claim joined to another model's "higher variance" result from source [3] | open |
| run49 | `38c335c` | b07-antibiotics | 200 | 224.9 | Accepted | — |

Results: run44 6/14, run45 1/3, run46 2/7, run47 1/6, run48 2/5, run49 2/3. Of the 14 cases open after run43 plus the reopened b16, 14/15 are accepted; with the eight accepted earlier, **22/23 benchmark cases are accepted**, and b16 is open.

Most calls in runs 46–49 were served by `gemini-3.5-flash-lite` (500 requests a day per project) after 503 "high demand" responses from `gemini-helium` and `gemini-3.8-flash`, as the model order intends. After the 08:00 UTC reset, `gemini-3-flash-preview` returned a daily-quota 429 on all 14 keys between 00:56 and 01:14 VM time, after only 5–15 successful calls per key (156 in total). Either the free-tier preview limit is now below 20 a day, failed requests count toward it, or some of the new keys share projects; the logs cannot tell these apart. The router paused only that model on each key until the reset, and the other models continued. Per-minute 429s on `gemini-helium`, `gemini-3.8-flash` and `gemini-3.5-flash-lite` (five keys each) cleared after their retry delays. Per-key counts are in `execution-ledger.json`.

### runs 50–53 — b16, the metamorphic set, and b19 reopened

An audit of the run42 b19 export found no calculation, although its notes asked for the EOQ, the number of orders and the total cost. The subject was classified as interpretive, which has no analysis chain. **b19 was reopened**, and the metamorphic EOQ variants failed the same way.

| Run | Commit | Case | HTTP | Seconds | Failure reason | Fix |
| --- | --- | --- | --- | --- | --- | --- |
| run50 | `2b33410` | m01-photo-paraphrase | 200 | 211.4 | Accepted | — |
| run50 | `2b33410` | m02-photo-numeric | 200 | 176.8 | Accepted | — |
| run50 | `2b33410` | m03-eoq-type | 503 | 113.0 | No analysis: notes asking for a calculation did not make the subject quantitative; review then found an unsupported sensitivity claim and a figure without the computed values | `779bbfc` |
| run50 | `2b33410` | m04-eoq-pages | 503 | 32.4 | The fonts have no ₹ (U+20B9) | `39c20e9` |
| run50 | `2b33410` | m05-eoq-paraphrase | 503 | 46.4 | The fonts have no ₹ (U+20B9) | `39c20e9` |
| run50 | `2b33410` | b16-overfitting | 200 | 49.6 | Accepted (rebuilt standard-error analysis) | — |
| run51 | `779bbfc` | m03-eoq-type | 200 | 245.8 | Accepted; money printed as "1" with "INR is not an SI unit" | `feba117`, `e84b165`; rerun |
| run51 | `779bbfc` | m04-eoq-pages | 200 | 408.1 | Accepted | — |
| run51 | `779bbfc` | m05-eoq-paraphrase | 200 | 293.8 | Accepted | — |
| run51 | `779bbfc` | b19-eoq | 200 | 165.3 | Accepted, now with the requested calculation | — |
| run52 | `e84b165` | m03-eoq-type | 503 | 93.0 | The model wrote "Figure 1." into a caption, so the List of Figures held "Figure 1." on the index page | `e799014` |
| run53 | `e799014` | m03-eoq-type | 200 | 206.9 | Accepted; money in INR and INR/year; a rate printed as "1/year" | `20502e3` (display only) |

Results: run50 3/6, run51 4/4, run52 0/1, run53 1/1. **Benchmark 23/23 accepted** (b16 in run50, b19 in run51). **Metamorphic 5/5 accepted** (m01 and m02 in run50, m04 and m05 in run51, m03 in run53).

Independent arithmetic for the EOQ cases (D = 12000 per year, S = Rs. 500, H = Rs. 20 per unit per year): EOQ = √(2DS/H) = 774.597, so 774.6 units; orders = D/EOQ = 15.492 per year; total cost = (D/EOQ)·S + (EOQ/2)·H = Rs. 15,492 per year. b19, m03, m04 and m05 print these values in all three styles. The document type (Mini Project against Case Study), the page count (7 against 12) and the paraphrased notes do not change the results.

b16 (run50): 0.1241/√25 = 0.02482, 0.8172 + 1.96 × 0.02482 = 0.86585 and 0.1241/0.8172 = 0.15186 are correct. The report notes that fold overlap makes a naive variance estimate too small. Two minor defects remain: it uses z = 1.96 where t₂₄ = 2.064 gives an upper bound of 0.8684, and one sentence about nitrogen and pH is padding.

Quota: runs 50–53 ran on the same quota day as runs 44–49. Each runner process starts with no pause state, so run51 sent 11 successful `gemini-3-flash-preview` calls and then one daily-quota 429 per key, 14 in total, before the router paused that model on every key until 08:00 UTC. A long-running server keeps this state in memory, so it pays the 429 once per key and model each day.

### run54 — untouched holdout, first attempt (`20502e3`, 10 cases): 5/10 accepted

The ten holdout topics were not used to develop any fix and had never been generated before this run. One exception: the offline subject classifier was run over all inputs, including h09, to measure the effect of `779bbfc`; that produces no document. The quota message confirms the `gemini-3-flash` preview limit of 20 requests a day per project.

| Case | Type | HTTP | Seconds | Result or failure reason | Fix |
| --- | --- | --- | --- | --- | --- |
| h01-base-isolation | Mini 13 | 503 | 129.6 | The formula check rejected a base-shear step (correct). The rebuilt chain used the code relation Sa = g·S1/T, which gives m/s³; the unit error said to multiply by an input in s, and the same expression came back three times | `df9a4cf` |
| h02-huffman | Case Study 7 | 200 | 187.7 | Accepted | — |
| h03-green-revolution | Seminar 9 | 200 | 256.8 | Accepted | — |
| h04-osmosis | Case Study 6 | 200 | 252.8 | Accepted | — |
| h05-pendulum | Case Study 8 | 503 | 152.3 | Review: citations attached to the standard period formula and to a series expansion the sources do not use | retry |
| h06-consensus | Seminar 9 | 503 | 35.7 | A one-step chain gave a two-row verified table, below the three-row table minimum, so a different table replaced it | `4315438` |
| h07-rc-beam | Mini 18 | 503 | 191.7 | A review finding concluded "The statement is actually technically correct" and still blocked the report | `1f32dc9` |
| h08-nudges | Case Study 9 | 503 | 225.9 | Review: a Methodology sentence attributes the report's own synthesis to sources [1]–[3] | retry |
| h09-resistors | Mini 12 | 200 | 196.5 | Accepted; units printed as "ohm" | `84bf968` (display) |
| h10-bhakti | Seminar 9 | 200 | 199.1 | Accepted | — |

### runs 55–61 — holdout retries after the fixes

Each retry resumed the case from its saved stages. Every fix has a regression test on a different subject. A re-export of an accepted case (h07 in run57, run59 and run60; h01 in run59 and run60) reruns review and rendering on the latest code, so it can fail.

| Run | Commit | Case | HTTP | Seconds | Result or failure reason | Fix |
| --- | --- | --- | --- | --- | --- | --- |
| run55 | `35f4494` | h06-consensus | 503 | 40.2 | "Shorten the code example": the analysis repair replaced verified plan code with code over the size limit | `195382a`, `28d8596` |
| run55 | `35f4494` | h01-base-isolation | 503 | 49.5 | "Consistency check compares incompatible units": a check compared a displacement with a bare number and the error did not say how to fix it | `a95b7f1` |
| run55 | `35f4494` | h05-pendulum | 503 | 61.0 | Review: a large-angle period formula garbled from the source (a root moved into the denominator) | `fe2dea0` |
| run55 | `35f4494` | h07-rc-beam | 200 | 62.2 | Accepted; units table in kN and MPa against an analysis in N and Pa | `0254feb` |
| run55 | `35f4494` | h08-nudges | 200 | 26.4 | Accepted | — |
| run56 | `fe2dea0` | h06-consensus | 503 | 63.8 | "Shorten the code example" again: the combined repair rewrote the analysis with the code | `28d8596` |
| run56 | `fe2dea0` | h01-base-isolation | 503 | 171.3 | "The verified analysis table is missing": the cell `Fs = m × a` was read as a truncated phrase ending in the article "a" | `80fded1` |
| run56 | `fe2dea0` | h05-pendulum | 503 | 30.4 | Review: the flash-lite repair kept the wrong formula and reattributed it | retry |
| run57 | `80fded1` | h01-base-isolation | 503 | 447.8 | Review: a Conclusion citation not supported by its passage | retry |
| run57 | `80fded1` | h06-consensus | 503 | 77.7 | False arithmetic mismatch: `1.6667e-11` at the end of a sentence lost its exponent | `985a238` |
| run57 | `80fded1` | h07-rc-beam | 200 | 74.2 | Re-export accepted; the units table was still in kN and MPa because a resumed job renders its saved plan | `89271f7` |
| run58 | `89271f7` | h06-consensus | 200 | 236.1 | Accepted | — |
| run58 | `89271f7` | h01-base-isolation | 200 | 29.5 | Accepted | — |
| run58 | `89271f7` | h07-rc-beam | 503 | 42.3 | Re-export: a technical verdict whose reason ends "The statement is actually technically correct" still blocked the report | `3e3359b` |
| run59 | `a9f40fc` | h07-rc-beam | 200 | 101.7 | Re-export accepted; the units table was still in kN and MPa | `d4007f2` |
| run59 | `a9f40fc` | h01-base-isolation | 503 | 74.1 | Re-export: review resumed from the unresolved run57 draft instead of the accepted plan (Conclusion: "the foundation" dissipates energy; an unsupported citation) | `d4007f2` |
| run60 | `d4007f2` | h07-rc-beam | 200 | 69.8 | Accepted; units table σ Pa, M N·m, F N | — |
| run60 | `d4007f2` | h01-base-isolation | 200 | 162.2 | Accepted; units table kg, N/m, m/s², s, m | — |
| run61 | `d4007f2` | h05-pendulum | 200 | 80.7 | Accepted; the large-angle relation is described in words and the series form T₀(1 + θ²/16) is computed | — |

Results: run55 2/5, run56 0/3, run57 1/3, run58 2/3, run59 1/2, run60 2/2, run61 1/1. **Holdout: 5/10 on the first attempt (run54); 10/10 accepted after the fixes** (h08 in run55, h06 in run58, h07 and h01 in run60, h05 in run61). h01 was first accepted in run58, failed its run59 re-export because of the stale draft, and was accepted again in run60.

`d4007f2`: a failed review saves its draft (`independent-review-unresolved-v15`) so a retry can resume from it, but nothing removed the draft after a later review passed. Every later resume reviewed that stale draft again. A passed review now removes the draft, and a resumed draft gets the unit-table alignment (`test_v15_review_draft.py`).

API calls (all outcomes, from `execution-ledger.json`): run55 54, run56 54, run57 90, run58 64, run59 27, run60 39, run61 15. Each run paid one daily-quota 429 per key for `gemini-3-flash-preview` before pausing it until 08:00 UTC; flash-lite models served the rest.

Independent checks of the new exports:

- h01 (run60): T = 2π√(10⁶/5×10⁷) = 0.8886 s, Fs = 10⁶ × 4.9 = 4.9 MN and δ = 4.9×10⁶/5×10⁷ = 0.098 m, all as printed. **Major, open:** the Sensitivity paragraph says softer isolators reduce base shear "proportionally", but the report's own model Fs = m × a does not depend on stiffness. The 0.89 s isolated period is unrealistic for a base-isolated building (typically 2–3 s).
- h05 (run61): T₀ = 2π√(1.2/9.81) = 2.1975 s and T₀(1 + 0.5236²/16) = 2.2352 s, as printed. The run55/56 formula is gone. Minor: the last body page is at 82.1–84.0% fill, only three references, a vacuous check (err > 0), and one padding sentence ("a critical evolution in structural dynamics").
- h07 (run60): the units table now matches the analysis. Page 10 is at 78.0–82.5% fill: review repairs shortened section 1.3 after page planning, and section 1.4 starts its own planned page. Minor and open: a 50 N load is unrealistic for an RC beam, a vacuous check label, and code without an assertion.
- h08 (run55): borderline: "By examining administrative data alongside survey results, the methodology distinguishes…" can read as the student's own data work; the neighbouring sentences attribute the methods to source [3].
- `pagecheck.py` on h01, h05, h06, h07 and h08: no clipping or font flags; cross-style word similarity 0.94–0.98.

**Correction (audit after milestone 32).** The 10/10 above counted exports that still held major defects. An output with an unresolved major is not accepted, so the after-fix holdout was **7/10**: h01 (0.89 s isolated period, stiffness-dependent base-shear claim), h02 (an audit of the run54 export found "Compression ratio = 41.25" where 8000/4700 ≈ 1.70; the number was a space saving under the wrong name) and h03 (291 Mt of food grain from a Zenodo preprint against about 330 Mt in official statistics) were reopened. h07's 50 N load is reclassified from minor to major by the same standard as h01: σ = 3750 Pa is far below any service stress in an RC beam.

### runs 62–65 — the reopened holdout cases

Fixes (each with a regression test on a different subject; no threshold lowered, no topic answer hard-coded):

- `94749d0`: a claim that a parameter changes a result is checked against the verified chain (h01 "softer isolators reduce base shear").
- `c54d8b6`, `2369fa6`: an archive text that only scatters a compound topic's words is rejected, and saved research that holds an archive chosen under the older rule is rebuilt.
- `9d75e09`, `3b00961`: dated real-world figures are checked against established records, and the server, not the model, compares the stated and established values (with "at least" and "at most" bounds).
- `f86c855`, `968cda4`, `b2591ab`: an analysis whose values fall well outside the typical range for the system is rebuilt; money amounts are skipped; saved plans screened before this check are rebuilt. `b2591ab` also adds service stress, strain and utilisation to the realism prompt (its commit message omits this).
- `b9ca34b`: the units table of the resumed plan that is rendered is aligned (the earlier call aligned a copy).
- `69e4f5e`, `5b455b6`: a value equal to its limit within rounding satisfies `<=` and `>=` (12 000 000 N/m² against 12 000 000 Pa failed); the tolerance is relative only, so 4.97e-19 J still differs from 0.
- `e59cf5f`, `7a45f98`, `64a3335`: the density polish is sized from the measured fill of every style, a nearly full page is asked for the words to add rather than a full rewrite, and styles too far apart for the 89% aim are lifted just past the 85% gate (86%).

Why a preprint outranked official statistics for h03: it did not outrank them. Research searches only scholarly indexes, so no official statistic was among the candidates. In addition, an irrelevant 1902 archive text had displaced the relevant Five-Year Plans article, and source review checks only that a sentence is faithful to its passage, not that the passage is right. `c54d8b6`/`2369fa6` restore the relevant article, and `9d75e09`/`3b00961` make review compare dated national figures with established records whatever the source.

| Run | Commit | Case | HTTP | Seconds | Result or failure reason | Fix |
| --- | --- | --- | --- | --- | --- | --- |
| run62 | `2369fa6` | h01-base-isolation | 200 | 91.4 | Exported but **not accepted**: T = 0.89 s again and a units table printed as "dimensionless" | `f86c855`, `b9ca34b` |
| run62 | `2369fa6` | h02-huffman | 503 | 94.6 | Review: a Conclusion citation not supported by its passage | retry |
| run62 | `2369fa6` | h03-green-revolution | 200 | 204.0 | Exported but **not accepted**: the statistic check let the model rationalise 291 Mt | `3b00961` |
| run63 | `3b00961` | h01-base-isolation | 503 | 64.1 | Recoverable: a check compared Teff in s with a bare 10 (the error names the fix) | retry |
| run63 | `3b00961` | h02-huffman | 503 | 48.2 | Recoverable: a citation outside the reference list | retry |
| run63 | `3b00961` | h03-green-revolution | 503 | 80.1 | Recoverable: citation review missing for two blocks | retry |
| run63 | `3b00961` | h07-rc-beam | 503 | 124.9 | Check "σ ≤ limit" failed at 12 000 000 N/m² against 12 000 000 Pa | `69e4f5e` |
| run64 | `69e4f5e` | h07-rc-beam | 200 | 271.9 | **Accepted**: F = 40 kN, L = 5 m, b × h = 0.3 × 0.5 m; M = 50 kN·m, I = 0.003125 m⁴, σ = 4000 kPa; units table matches | — |
| run64 | `69e4f5e` | h01-base-isolation | 503 | 343.6 | The realism check rejected T = 9.93 s and the plan was rebuilt; review then found a Conclusion citation not supported by its passage | retry |
| run64 | `69e4f5e` | h02-huffman | 200 | 204.5 | **Accepted**: L = 4.8, B1 = 8000, B2 = 4800, R = 8000/4800 = 1.6667, named "compression ratio" | — |
| run64 | `69e4f5e` | h03-green-revolution | 503 | 365.7 | Recoverable: citation review missing for one block | retry |
| run65 | `5b455b6` | h01-base-isolation | 200 | 156.8 | Exported but **not accepted**: T = 3.97 s now, but section 4.3 says higher stiffness "increases the base shear force" while the model gives Vb = SDa × m × g | open |
| run65 | `5b455b6` | h03-green-revolution | 503 | 198.4 | **False positive of the statistic check**: "72" (million tonnes) for 1965 was compared with 72 350 000 (tonnes) without normalising the unit | open |

Results: run62 0/3 accepted (two exports with majors), run63 0/4, run64 2/4 (h07, h02), run65 0/2. API calls per key label are in `execution-ledger.json`. Live calls stopped here for the handoff.

### After milestone 33 — offline fixes on `ca24f71`; no live run

No Gemini key was present on the continuation VM, so no live call was made and no case was re-exported. The saved exports are unchanged: holdout remains 8/10 after fixes, with h01 and h03 not accepted.

- `ca24f71`: the statistic check normalizes number and unit scale before comparing a stated figure with the established value, so 4.2 million and 4,200,000 of the same unit agree. A national total cited only to a preprint is rejected when an official statistical source is also present. A parameter-effect claim is matched when one content word identifies a single analysis input.
- Offline regression on `ca24f71`: unittest 162 OK, pytest 1020 passed, frontend, offline PDF/DOCX 14/14, student tools. CI on `ca24f71` is green.
- Saved-file audit: 144 PDFs, no page-box clipping, DOCX present. h03 run54 still prints 291 million tonnes. h01 run65 section 4.3 still says increasing stiffness increases the base shear force. h05's last body page remains the justified fill exemption.

Independent checks of the new exports:

- h07 (run64): M = 40 kN × 5 m / 4 = 50 kN·m, I = 0.3 × 0.5³/12 = 0.003125 m⁴, σ = M(h/2)/I = 4.0 MPa, as printed; the 50 N load is gone. Minor: the allowable limit of 50 MPa is high for concrete (the check is not binding). Page 10 fill is 88.0% (Modern), 84.8% (Classic) and 83.5% (Original).
- h02 (run64): R = 8000/4800 = 1.6667, consistent with L = H + 0.3 ≥ H. Minor: the sizes 8000 and 4800 are printed without "bits". Original page 2 is at 79.0% (see below).
- h01 (run65): T = 2π√(5×10⁶/1.25×10⁷) = 3.974 s, Vb = 0.12 × 5×10⁶ × 9.81 = 5.886 MN and ratio = 0.12, as printed; units table m, N, s, kg, N/m. **Major, open:** section 4.3 says increasing stiffness "increases the base shear force" and the abstract says the 0.12 ratio confirms "calibrating stiffness", but the ratio equals the input SDa. Minor: the ratio step is tautological. The effect-claim check (`94749d0`) did not catch the hedged "typically increases".

Low-fill pages (below 85%) in the final exports:

| Case and page | Modern | Classic | Original | Cause | Status |
| --- | --- | --- | --- | --- | --- |
| b02 page 2 | 92.0 | 91.3 | 83.3 | Original page 2 has no "Course details" heading or header band and a wider measure, so the same text fills about 8 points less | Systematic in the Original style. `64a3335` now targets 86% when the 89% aim is out of reach (1.032× needed, 1.033× allowed), not re-exported; the lasting fix needs a template decision |
| h02 page 2 (run64) | 87.7 | 87.1 | 79.0 | Same as b02 | Open: even 86% needs 1.089× the words and Modern allows only 1.083×; needs the template decision |
| b15 page 6 | 85.0 | 84.4 | 91.7 | One text serves three styles: lifting Classic to the 89% aim overfills Original past 95% | `64a3335` targets 86% (1.019× needed, 1.036× allowed); not re-exported |
| h07 page 10 (run64) | 88.0 | 84.8 | 83.5 | The polish asked for 269–273 words from 253 and the model returned 390 and 316, both rejected | `7a45f98`: offline, the same page then gained 13 words and was accepted; not re-exported |
| h05 last body page | 84.0 | 83.4 | 82.1 | The final body page is exempt from the fill gate by design (the report ends where its content ends) | Exempt |

## Milestone 38 — 29 Dec 03:59–04:32 (runs 111–120)

All runs resumed saved checkpoints. 308 API calls: `gemini-3-flash-preview` 211 OK, `gemini-3.1-flash-lite` 17, `gemini-3.5-flash-lite` 15, `gemini-helium` 10, `gemini-3.5-flash` 5, `gemini-3.8-flash` 2. `GEMINI_API_KEY_3` (c5f4a248) and `GEMINI_API_KEY_6` (e2dd7393) reached the daily `gemini-3-flash-preview` limit in run119. Per-key counts are in `execution-ledger.json`.

| Run | Commit | Case | HTTP | Outcome |
| --- | --- | --- | --- | --- |
| run111 | `8fcbe1d` | h03 | 503 | Resumed 2185 checkpoints; review unresolved |
| run112 | `1487b85` | h03 | 503 | Review unresolved |
| run113 | `1487b85` | h01 | 200 | Exported; superseded by run116 |
| run113 | `1487b85` | h07 | 503 | Review unresolved |
| run113 | `1487b85` | b15 | 200 | Exported; superseded by run119 |
| run114 | `1ab8fec` | h03 | 503 | Objectives page 79.6%; corrected draft kept |
| run115 | `0ef26f7` | h01 | 503 | Review unresolved |
| run116 | `d0a9792` | h01 | 200 | **Accepted** with minors |
| run117 | `d0a9792` | h03 | 503 | 3 findings remain; blocked on thin evidence |
| run118 | `d0a9792` | h07 | 503 | Blast material reintroduced in the conclusion |
| run118 | `d0a9792` | b15 | 200 | No limitation statement; superseded by run119 |
| run119 | `c2b5045` | h07 | 503 | One blast sentence left |
| run119 | `c2b5045` | b15 | 200 | Not accepted: Benefits section states no benefit |
| run120 | `8b27ed7` | h07 | 200 | Not accepted: copied abstract text, dangling reference, unperformed sensitivity |

run120 is marked dirty only because evidence files under `docs/` were being written. Fresh acceptance: 1 of 4 audited cases; 44 not re-verified. Live student tools 5/5. Offline regression and CI on `8b27ed7` green. Details are in milestone 38 of `HANDOFF.md`.

## Milestone 38 continuation — 29 Dec 05:34–06:23 (runs 121–132)

Thirteen keys were configured and all returned 200 at 13:06 UTC (`milestone38/key-inventory-2026-12-29T1306Z.json`). No additional keys had reached the VM.

| Run | Commit | Case | HTTP | Outcome |
| --- | --- | --- | --- | --- |
| run121 | `ca1397d` | h03 | 503 | Uncited reference and copied wording left |
| run122 | `ca1397d` | b15 | 200 | Not accepted: in-place repair distorted the text |
| run122 | `ca1397d` | h07 | 200 | Not accepted: distorted repairs and a peripheral blast source |
| run123 | `ca1397d` | h01 | 200 | Not accepted: distorted literature repairs |
| run124 | `43f8112` | h07 | 503 | "verified by" wrongly read as an approval; fixed |
| run125 | `43f8112` | b15 | 503 | Computed results attributed to a source |
| run126 | `7db8159` | h03 | 503 | Review timed out |
| run127 | `7db8159` | h07 | 503 | Review failed; draft had a fabricated table |
| run128 | `bcbb5de` | b15 | 503 | False objection to the Webster formula; fixed |
| run129 | `95c59c7` | b15 | 200 | Not accepted |
| run130 | `95c59c7` | h03 | 200 | Not accepted |
| run131 | `75667ba` | h07 | 503 | Provider unavailable during review |
| run132 | `3036798` | h03 | 503 | Corrected draft left page 5 at 77.2% |

738 calls, 498 successful. Flash-lite models served 418 of the successes. `gemini-3-flash-preview` served 59 before all 13 keys reached its daily limit (reset 08:00 UTC 30 Dec). `gemini-3.5-flash`, `gemini-3.8-flash` and `gemini-helium` together succeeded 21 times in 131 calls. Current acceptance: 0/48. Live student tools 5/5.

## Milestone 39 — 29 Dec 07:40–08:35 (runs 133–144)

22 unique keys were discovered: `GEMINI_API_KEY` and `GEMINI_API_KEY_1` through `GEMINI_API_KEY_21`. At 15:15 UTC, 16 had `gemini-3-flash-preview` capacity and 6 were daily-limited (`milestone39/key-inventory.json`). One probe per model on `GEMINI_API_KEY_21` (`milestone39/model-probe.json`): `gemini-helium` and `gemini-4-hydrogen` answered; `gemini-3.8-flash`, `gemini-3.5-flash` and `gemma-4-31b-it` were overloaded; `gemini-4-helium`, `gemini-3.7-flash` and `gemini-3.6-flash` timed out; the pro, neon and carbon models had no quota; 2.5 and argon were unavailable.

All runs used `SRIT_REQUIRE_CAPABLE_MODELS=1`.

| Run | Commit | Case | HTTP | Seconds | Outcome |
| --- | --- | --- | --- | --- | --- |
| run133 | `b735907` | h03 | 503 | 776 | Review rejected repeated passages |
| run134 | `b735907` | h07 | 503 | 239 | Sensitivity lost in repair; fixed |
| run135 | `cb5766d` | h07 | 503 | 109 | Unsupported chart value; fallback added |
| run136 | `32555f8` | h03 | 503 | 297 | Provider overload |
| run137 | `32555f8` | h07 | 200 | 704 | Not accepted |
| run138 | `32555f8` | b15 | 503 | 707 | Server's own sensitivity text rejected; fixed |
| run139 | `6d0ce23` | b12 | 503 | 1004 | Review timed out during overload |
| run140 | `6d0ce23` | h01 | 200 | 879 | Not accepted |
| run141 | `56d467a` | b15 | 503 | 650 | Server chart sentence flagged and unrepairable; fixed |
| run142 | `56d467a` | h03 | 200 | 142 | Not accepted; resumed review dropped earlier findings |
| run143 | `493c737` | b12 | 503 | 314 | Capable models unavailable |
| run144 | `96726c0` | b15 | 503 | 515 | Capable models unavailable |

869 calls, 443 successful: `gemini-helium` 224/445, `gemini-3-flash-preview` 179/245, `gemini-3.5-flash` 25/83, `gemini-3.8-flash` 6/70, flash-lite 9/16, `gemini-2.5-flash` 0/10. Per-stage requests and time are in `milestone39/usage-by-stage.md` (853 calls; the rest fell outside a recorded stage). Both main models are daily-limited on all 22 keys until 08:00 UTC on 30 Dec. Current acceptance: 0/48. Live student tools 5/5 twice.

## Pause — 28 Dec 22:52 (milestone 37)

No live generation is running. The release is not accepted. Application head before the pause note: `2374544` on `cursor/quote-support-fixtures-1b4e`.

- h03 run109 on `1198809` failed HTTP 503. h03 run110 on `2374544` resumed 2150 checkpoints and failed HTTP 503 with 19 saved findings. The newest checkpoint is `C:\tmp\srit-v15\checkpoints\h03-green-revolution.json`.
- run109 records remain in `C:\tmp\srit-v15\run109`. The run109 checkpoint itself was overwritten by run110.
- h01 remains the run75 export. b15 and h07 remain the run66 exports.
- CI on `2374544`: Ubuntu and Windows tests each reported 1097 passed and 63 subtests passed; `reports` succeeded.
- Pull request #2 remains at `c21240b` with 5 failing tests. Pull request #3 is open and unmerged.

## Pause — 28 Dec 19:08 (milestone 36)

No live generation is running. The release is not accepted. Application head before the pause note: `53b4440`.

- h03 run93 on `e63413d` exported 10 pages and is not accepted. h03 run94 on `53b4440` resumed the checkpoint and failed HTTP 503 with 2 saved findings on page 2. The checkpoint is `C:\tmp\srit-v15\checkpoints\h03-green-revolution.json`.
- h01 remains the run75 export and is not accepted. b15 and h07 remain the run66 exports.
- CI on `53b4440`: `reports` succeeded; Ubuntu and Windows tests each failed 3 quote-support tests (1075 passed, 3 failed, 63 subtests passed).
- The run94 h03 checkpoint gzip is 187,126,292 bytes and was not committed. Resume from the VM checkpoint file.
