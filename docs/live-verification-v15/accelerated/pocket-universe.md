# Pocket Universe integration: offline verification

Offline only. The local app ran with no provider keys, and all render job endpoints were mocked with synthetic data. No live generation was performed.

## Implementation
- `static/tools/pocket-universe.js` adapts the V15.1 reader prototype: terrarium (rotation, tilt, zoom, oceans, ring toggle and tilt, trees, up to 8 fireflies), gravity (bounded bodies, circular trails, pull-to-aim with preview, up to 3 gravity wells), constellations (canonical edges, undo, closed-loop galaxy shaped by the pattern's axis and spread), and four ambient scenes.
- Three optional challenges, each untimed or 30 s, skippable and replayable: align three rings (buttons, keys, tap or drag), orbital flyby (five preset angles, keys or drag; each course has exactly one winning preset), and pattern match. Feedback uses symbols and text.
- The challenge clock stops in hidden or offscreen scenes and under the host pause hook. "Pause motion" stops animation only; "Hold clock" stops the clock. With motion paused, a flyby resolves instantly.
- Scene and mode changes crossfade for 400 ms from one still snapshot inside the single animation loop. There is no crossfade under reduced motion, paused motion or reduced quality.
- Escaping or invalid lights are removed. Submerged trees remain saved as dim dots and return when oceans fall.
- Devices reporting 2 GB memory or 2 cores or fewer start at reduced quality with a 400,000 pixel cap. Slow frames reduce quality and then pause motion.
- Automatic fallback: two consecutive frame gaps over 400 ms, or one control handler over 1 s, freeze motion. A repeat disables the scene for that job. The host also disables it when two consecutive status poll timers fire over 1.5 s late in a visible tab.
- The host offers "Open Pocket Universe" only after a `running` status and loads the module on click. Loads that finish after the operation ended are ignored.
- Teardown is synchronous on completion (before downloads render), cancel, error and draft switch. Load, mount and draw failures hide only the play area.
- Escape closes the panel. Focus moves to Close on open, back to the entry button on close, and to Download PDF on completion if it was inside the panel.
- The scene receives only a root, motion preference, pixel cap and random seed. It uses no storage or network. The existing `/static/tools/{filename}` route serves it.
- Progress is indeterminate until completion. Elapsed seconds appear in `#genProgressPct` outside live regions.
- `RECOVERY_EXHAUSTED` or `resumable: false` on a failed job hides Resume. `recoveryExhausted: true` suppresses Resume on reload.
- During network loss or transient server errors the status keeps the last confirmed stage. Completion is announced as "Your report is ready." A failed Word download offers an isolated retry.

## Defects fixed in this pass
- A draw failure or automatic disable dropped keyboard focus to the page body.
- In WebKit, clicking a scene button left focus outside the panel, so Escape did not close it.
- Keyboard selection in the pattern challenge and keyboard actions in gravity gave no text feedback, and the gravity slider went stale.
- The canvas blocked pinch zoom, and completion used smooth scrolling under reduced motion.
- Page-level axe findings: an invalid tablist role, low footer contrast and a scrollable preview without keyboard access.
- Terrain is now sampled once per mount. At 4x CPU slowdown, median active script time fell from 8.8% to 3.5% and median long tasks from 3 to 1.

## Results
- `node --check` passed for all six scripts. Node 22 frontend tests: 34 passed, including 18 in `tests/pocket_universe.test.js`.
- Headless Edge 159, Playwright Firefox 162 and Playwright WebKit 27.2 on Windows each passed the 18 original scenarios and 19 new ones.
- Original scenarios: never-open path, all modes and scenes, completion mid-drag and during module load, cancel, draft switch, failed load, missing canvas, failing draw, hidden tab, reduced motion, focus, and viewports 1350x900, 768x1024, 390x844, 320x780 and 844x390.
- New scenarios: new interactions, crossfade, axe audit, keyboard-only use, forced colors, 200/300/400% zoom, 320 px challenge layouts, two tabs on one job, expired session (401), network loss with reconnect and Resume, slow and missing status, completion at challenge expiry, completion while hidden, touch cancellation and scrolling, newer local edit, isolated Word retry, and automatic disable.
- 20 open/close cycles: tracked listeners, observers and pending frames were 22/0/0 before and after in every engine.
- No requests other than the host status poll and no storage writes during play.

## Accessibility checks
All accessibility results are automated. **No real screen reader or other assistive technology was used.**
- axe-core 4.14.1 (WCAG 2.0-2.2 A/AA and best practice) found no violations in six scene states, the progress area, or the whole page before and after completion in Edge. Some page-level contrast and ARIA checks were inconclusive.
- The Playwright accessibility tree exposed the region, named groups, pressed states, named controls and a status region.
- Keyboard-only: 18 tab stops with visible focus, after which focus left the panel.

## Measurements
| Asset | gzip before integration | gzip 1ab3b6f | gzip now |
|---|---|---|---|
| assignments.js | 23,997 | 25,352 | 25,595 |
| assignments.html | 8,853 | 9,023 | 9,033 |
| tools.css | 6,391 | 6,899 | 6,984 |
| Host total | 39,241 | 41,274 | 41,612 |
| pocket-universe.js (lazy) | - | 10,361 | 14,018 |

Sizes are bytes from Node zlib defaults. Host growth since before integration is 2,371 bytes, above the 2 KiB design target; it includes status, retry and accessibility changes. The lazy module is within 24 KiB.

Headless Edge 159 at 1350x900, median of 3 runs per state with about 4 s of observation. "Active" switches modes and launches lights every 400 ms. CPU is main-thread task time as a share of wall time.

| State | CPU % | Script % | Frame p95 / max ms | Draw callback p95 ms | Long tasks (max ms) | Max event ms | Peak / retained heap KiB | Poll ms | Response to DOM / frame ms |
|---|---|---|---|---|---|---|---|---|---|
| Disabled | 1.4 | 0.1 | 16.8 / 16.8 | - | 0 | <16 | 3196 / 2392 | 1004 | 7.2 / 8.7 |
| Open, idle | 8.5 | 0.4 | 16.8 / 33.3 | 0.3 | 1 (50) | 48 | 5113 / 2775 | 1004 | 7.0 / 15.5 |
| Active | 5.7 | 1.0 | 16.8 / 33.4 | 0.3 | 0 | 56 | 5386 / 2986 | 1004 | 7.1 / 8.4 |
| Reduced motion | 1.3 | 0.1 | 16.8 / 33.4 | - | 1 (50) | 48 | 4325 / 2699 | 1003 | 6.8 / 8.0 |
| Disabled, 4x slowdown | 6.3 | 0.2 | 16.8 / 16.8 | - | 0 | <16 | 3201 / 2392 | 1017 | 31.6 / 35.0 |
| Active, 4x slowdown | 21.9 | 3.5 | 16.7 / 233.3 | 0.8 | 1 (197) | 48 | 5247 / 2985 | 1013 | 29.2 / 34.6 |

- Retained heap follows forced garbage collection. Peak heap is sampled every 400 ms. The visible canvas held 226,800 pixels.
- Remounting took about 36 ms, or 147 ms at 4x slowdown. Long-task and frame windows include two mounts.
- After 5 warm-up cycles and then 20, 40 and 60 more: heap 2778, 2807, 2813, 2817 KiB; DOM nodes stayed at 1806 and listeners at 132.

## Remaining gaps
- No real screen reader, physical phone, real Safari or OS high-contrast testing. Phones, zoom, forced colors and hidden tabs were emulated.
- Touch cancellation used native touch input only in Edge; Firefox and WebKit used synthetic pointer events. Challenge expiry and stalls were accelerated by shifting frame timestamps.
- Profiling covers one Windows VM and Chromium only, with small samples. Mounting can cause one long task on slow devices.
- The fallback reacts to event-loop stalls. It does not measure download readiness directly.
- Touch drags on the canvas do not scroll the page; scrolling starts outside it.
- The host growth exceeds the 2 KiB design target. The full PX matrix and hosted CI were not run, and the browser harness is not in the repository.
- Section [09] items not built: monotonic clock interpolation between responses, reconciliation of a lost start response, and isolated retry of a failed PDF download. Stage wording still comes from the server.
