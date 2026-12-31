"""List body-page vertical fill per style; flag pages below 85% and count pages inside the 88-95% band.

Usage: python fill_report.py <root>:<case> [<root>:<case> ...]
"""
import json, sys
from pathlib import Path
sys.stdout.reconfigure(encoding="utf8")

total = low = in_band = above = 0
for spec in sys.argv[1:]:
    root, case = spec.rsplit(":", 1)
    m = json.loads((Path(root) / case / "metrics.json").read_text(encoding="utf8"))
    for style, r in m.items():
        pages = [p for p in r.get("page_metrics", []) if p.get("body")]
        final = max((p["page"] for p in pages), default=None)
        fills = [(p["page"], p["vertical_fill_pct"]) for p in pages]
        total += len(fills)
        in_band += sum(88 <= f <= 95 for _, f in fills)
        above += sum(f > 95 for _, f in fills)
        lows = [(n, round(f, 1), "final" if n == final else "ordinary") for n, f in fills if f < 85]
        low += len(lows)
        print(f"{case:18} {style:28} body={len(fills):2} min={min(f for _, f in fills):5.1f} below85={lows}")
print(f"body pages {total}: in 88-95% band {in_band}, above 95% {above}, below 85% {low}")
