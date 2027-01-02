# Pocket Universe integration: offline verification

Offline only. The local app ran with no provider keys, and all render job endpoints were mocked with synthetic data. No live generation was performed.

## Implementation
- `static/tools/pocket-universe.js` adapts the V15.1 reader prototype: terrarium (rotation, tilt, zoom, oceans, ring, trees), gravity (bounded bodies, circular trails, pull-to-aim with preview), constellations (canonical edges, undo, closed-loop galaxy, timed and untimed pattern), and four ambient scenes.
- The host offers "Open Pocket Universe" only after a `running` status and loads the module on click. Loads that finish after the operation ended are ignored.
- Teardown is synchronous on completion (before downloads render), cancel, error and draft switch. Load, mount and draw failures hide only the play area.
- Escape closes the panel. Focus moves to Close on open, back to the entry button on close, and to Download PDF on completion if it was inside the panel.
- Motion stops under reduced motion, in hidden tabs and offscreen. Slow frames lower quality and then pause motion.
- The scene receives only a root, motion preference, pixel cap and random seed. It uses no storage or network. The existing `/static/tools/{filename}` route serves it.
- Progress is indeterminate until completion. Elapsed seconds appear in `#genProgressPct` outside live regions.
- `RECOVERY_EXHAUSTED` or `resumable: false` on a failed job hides Resume. `recoveryExhausted: true` suppresses Resume on reload.

## Results
- Node frontend tests: 25 passed, including 9 in `tests/pocket_universe.test.js`.
- Headless Edge 159 via Playwright: 18 scenarios passed. These cover the never-open path, all modes and scenes, completion mid-drag and during module load, cancel, draft switch, failed load, missing canvas, failing draw, hidden tab, reduced motion, focus, and viewports 1350x900, 768x1024, 390x844, 320x780 and 844x390.
- 20 open/close cycles: tracked listeners, observers and pending frames were 22/0/0 before and after.
- No requests other than the host status poll and no storage writes during play.

## Measurements
| Asset | gzip before | gzip after | delta |
|---|---|---|---|
| assignments.js | 23,997 | 25,352 | +1,355 |
| assignments.html | 8,853 | 9,023 | +170 |
| tools.css | 6,391 | 6,899 | +508 |
| Host total | 39,241 | 41,274 | +2,033 |
| pocket-universe.js (lazy) | - | 10,361 | +10,361 |

Sizes are bytes from Node zlib defaults. The host delta includes the progress and Resume changes.

Readiness over 5 runs each (play = gravity with about 10 bodies):

| Measure | No play | Play |
|---|---|---|
| Response to downloads in DOM, median / max | 8.3 / 9.8 ms | 7.5 / 8.2 ms |
| Response to next animation frame, median | 13.8 ms | 12.6 ms |
| Mock completion to visible download, median | 797 ms | 789 ms |
| Status poll interval | 1004-1006 ms | 1003-1008 ms |

Latency was measured before a small, behavior-neutral trim of the host loader. The main browser scenarios were rerun after it.

## Not covered
- Only the pattern challenge exists. Ring alignment and orbital flyby challenges, extra gravity wells, scene crossfades and automatic disabling based on readiness delay were not built.
- CPU, heap and long-task profiling, real screen readers, high contrast, browser zoom, two tabs, expired sessions, network loss and completion at challenge expiry were not tested. The full PX matrix was not run.
- Only Chromium was tested. The canvas captures touch drags, so touch scrolling starts outside it.
- Other section [09] items (monotonic clock interpolation, lost start reconciliation, isolated download retry) were out of scope.
