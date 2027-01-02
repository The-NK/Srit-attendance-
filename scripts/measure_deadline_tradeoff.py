"""Measure what per-attempt deadlines would have done to recorded provider calls. Offline only.

usage: python scripts/measure_deadline_tradeoff.py OUT.json CALLS.jsonl [CALLS.jsonl ...]

`unnecessaryCutoffs` counts recorded successes an attempt limit would cut while a peer exists.
`lostSuccesses` counts those that no peer would then have answered, under three peer assumptions.
The recordings do not show what a peer would have done, so lost successes are modelled, not observed.
Output holds stage names, durations and counts only.
"""
import json
import statistics
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from portal import model_health, model_tiers, stage_budget  # noqa: E402

LIGHT = {s for s, t, _ in model_tiers._STAGES if t == model_tiers.LIGHT}
STALLS = ("ReadTimeout", "CancelledError", "TimeoutError", "ConnectTimeout")


def load(paths):
    rows = []
    for path in map(Path, paths):
        for line in path.read_text(encoding="utf-8").splitlines():
            r = json.loads(line)
            if not r.get("search") and r.get("prov") == "gemini":
                rows.append(dict(run=path.parent.name, t=r["t"], model=r["model"], stage=r["stage"],
                                 s=r["s"], sec=float(r["sec"])))
    return rows


def chain(stage, limit, delays):
    """(succeeded, seconds, attempts) for consecutive peers answering after `delays` (None = never)."""
    original = stage_budget._ATTEMPT.get(stage)
    stage_budget._ATTEMPT[stage] = limit
    try:
        call, spent = stage_budget.deadlines(stage, stage in LIGHT)[1], 0.0
        for i, delay in enumerate(delays):
            left = call - spent
            cap = model_health.attempt(stage, left, i < len(delays) - 1, stage in LIGHT, i)
            cap = left if cap is None else cap
            if delay is not None and delay <= cap:
                return True, round(spent + delay, 2), i + 1
            spent += cap
            if spent >= call:
                return False, round(spent, 2), i + 1
        return False, round(spent, 2), len(delays)
    finally:
        if original is None:
            stage_budget._ATTEMPT.pop(stage)
        else:
            stage_budget._ATTEMPT[stage] = original


def measure(rows):
    ok = defaultdict(list)
    for r in rows:
        if r["s"] == 200:
            ok[r["stage"]].append(r)
    stages = {}
    for stage, found in sorted(ok.items()):
        limit, call, _ = stage_budget.deadlines(stage, stage in LIGHT)
        times = [r["sec"] for r in found]
        stages[stage] = dict(n=len(times), median=statistics.median(times), slowest=max(times), attempt=limit,
                             call=call, cutoffs=sum(t > limit for t in times), beyondCall=sum(t > call for t in times))
    stalls = [dict(run=r["run"], stage=r["stage"], outcome=r["s"], seconds=r["sec"]) for r in rows if r["s"] in STALLS]

    stage = "source-screen"
    limit, call, _ = stage_budget.deadlines(stage)
    screen = ok.get(stage, [])
    slow = [r for r in screen if r["sec"] > 15]
    others = [r["sec"] for r in screen if r["model"] not in {s["model"] for s in slow}]
    fast = max(others) if others else None
    table = []
    for candidate in sorted({10, 15, 20, 25, 30, 35, 40, 55, limit}):
        cut = [r["sec"] for r in screen if r["sec"] > candidate]
        lost = {}
        for name, peer in (("recordedFastPeer", fast), ("peerEquallySlow", "same"), ("peerUnavailable", None)):
            lost[name] = sum(not chain(stage, candidate, [t, t if peer == "same" else peer])[0] for t in cut)
        table.append(dict(attempt=candidate, current=candidate == limit, unnecessaryCutoffs=len(cut),
                          lostSuccesses=lost,
                          slowCaseSeconds=[chain(stage, candidate, [r["sec"], fast])[1] for r in slow],
                          stallThenFastPeer=chain(stage, candidate, [None, None, fast])))
    return dict(source="recorded", calls=len(rows), stages=stages, stalls=stalls,
                screening=dict(successes=sorted(r["sec"] for r in screen), fastPeerSeconds=fast,
                               soleModelLost=sum(r["sec"] > call for r in screen), tradeoff=table))


if __name__ == "__main__":
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    report = measure(load(sys.argv[2:]))
    Path(sys.argv[1]).write_text(json.dumps(report, indent=1), encoding="utf-8")
    print(json.dumps(report["screening"], indent=1))
    print({s: v["cutoffs"] for s, v in report["stages"].items() if v["cutoffs"]}, report["calls"])
