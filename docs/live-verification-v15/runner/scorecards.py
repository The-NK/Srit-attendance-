"""Aggregate seven-category scorecards for the final accepted run of each case.

usage: scorecards.py case=runNN,... [--md OUT.md]
For each case, the lowest score across the three styles is reported per category.
"""
import json, sys
from pathlib import Path

root = Path(r"C:\tmp\srit-v15")
final = dict(x.split("=") for x in sys.argv[1].split(","))
out = sys.argv[sys.argv.index("--md") + 1] if "--md" in sys.argv else None
cats = ["academic_presentation", "typography_and_alignment", "page_utilization", "diagrams_and_charts",
        "numerical_accuracy", "technical_depth", "research_and_references"]
short = ["Pres.", "Typo.", "Pages", "Diag.", "Num.", "Depth", "Refs"]
rows, totals = [], {c: [] for c in cats}
for case, run in final.items():
    m = json.loads((root / run / case / "metrics.json").read_text(encoding="utf8"))
    lows, fills, pages, statuses = {}, [], [], set()
    audit = root / run / "audit.json"
    fresh = json.loads(audit.read_text(encoding="utf8")).get(case, {}).get("styles", {}) if audit.exists() else {}
    for style, r in m.items():
        sc = dict(r.get("scorecard") or {})
        if (fresh.get(style.rsplit("-", 1)[-1]) or {}).get("scores"):
            sc["scores"] = fresh[style.rsplit("-", 1)[-1]]["scores"]  # Re-scored with the current checks.
        statuses.add(sc.get("status"))
        pages.append(r.get("pages"))
        fills += [p["vertical_fill_pct"] for p in r.get("page_metrics", []) if p.get("body")]
        for c in cats:
            v = (sc.get("scores") or {}).get(c)
            if v is not None:
                lows[c] = min(lows.get(c, 99), v)
    for c in cats:
        if c in lows:
            totals[c].append(lows[c])
    band = sum(88 <= f <= 95 for f in fills)
    rows.append((case, run, pages[0], len(m), [lows.get(c) for c in cats], min(fills) if fills else None,
                 band, len(fills), sum(f < 85 for f in fills), "/".join(sorted(s or "-" for s in statuses))))
lines = ["| Case | Run | Pages | " + " | ".join(short) + " | Min fill | In 88–95% | Below 85% | Status |",
         "| --- | --- | --- | " + " | ".join("---" for _ in short) + " | --- | --- | --- | --- |"]
for case, run, pg, styles, lows, low_fill, band, n, below, status in rows:
    lines.append(f"| {case} | {run} | {pg} | " + " | ".join("—" if v is None else f"{v:.1f}" for v in lows)
                 + f" | {low_fill:.1f}% | {band}/{n} | {below} | {status} |")
lines.append("| **Lowest** | | | " + " | ".join(f"{min(v):.1f}" if v else "—" for v in totals.values())
             + " | | | | |")
lines.append("| **Mean** | | | " + " | ".join(f"{sum(v) / len(v):.2f}" if v else "—" for v in totals.values())
             + " | | | | |")
text = "\n".join(lines)
print(text)
if out:
    Path(out).write_text(text + "\n", encoding="utf8")
