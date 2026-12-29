"""Sum requests and model time by stage across runs. usage: usage_summary.py OUT.md run133 run134 ..."""
import json, sys
from collections import Counter
from pathlib import Path

total, runs = {}, []
for run in sys.argv[2:]:
    for f in (Path(r"C:\tmp\srit-v15") / run).glob("*-usage.json"):
        data = json.loads(f.read_text(encoding="utf8"))
        runs.append((run, f.name[:-len("-usage.json")], sum(r["requests"] for r in data.values()),
                     sum(r["succeeded"] for r in data.values()), sum(r["seconds"] for r in data.values())))
        for stage, r in data.items():
            t = total.setdefault(stage, dict(tier=r["tier"], requests=0, succeeded=0, failed=0, seconds=0.0, models=Counter()))
            for k in ("requests", "succeeded", "failed", "seconds"):
                t[k] += r[k]
            t["models"].update(r["models"])
lines = ["# Model usage by stage", "", "Seconds are summed request durations, including parallel requests.", "",
         "| Stage | Tier | Requests | Succeeded | Failed | Seconds | Models that answered |", "| --- | --- | --- | --- | --- | --- | --- |"]
for s, t in sorted(total.items(), key=lambda x: -x[1]["requests"]):
    lines.append(f"| {s} | {t['tier']} | {t['requests']} | {t['succeeded']} | {t['failed']} | {t['seconds']:.0f} | "
                 + ", ".join(f"{m} {n}" for m, n in t["models"].most_common()) + " |")
agg = [sum(t[k] for t in total.values()) for k in ("requests", "succeeded", "failed", "seconds")]
lines += [f"| **Total** | | {agg[0]} | {agg[1]} | {agg[2]} | {agg[3]:.0f} | |", "",
          "| Run | Case | Requests | Succeeded | Seconds |", "| --- | --- | --- | --- | --- |"]
lines += [f"| {a} | {b} | {c} | {d} | {e:.0f} |" for a, b, c, d, e in runs]
Path(sys.argv[1]).write_text("\n".join(lines) + "\n", encoding="utf8")
print("\n".join(lines))
