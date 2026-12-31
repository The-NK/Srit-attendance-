import json, sys
from pathlib import Path
sys.stdout.reconfigure(encoding="utf8")
root = Path(sys.argv[1])
for case in sys.argv[2].split(","):
    m = json.loads((root / case / "metrics.json").read_text(encoding="utf8"))
    s = json.loads((root / case / "summary.json").read_text(encoding="utf8"))
    print("=====", case, s)
    for style, r in m.items():
        sc = r.get("scorecard") or {}
        fills = [p["vertical_fill_pct"] for p in r.get("page_metrics", []) if p.get("body")]
        print(f"  {style}: ok={r.get('ok')} pages={r.get('pages')} warnings={r.get('warnings')} "
              f"underutilized={r.get('underutilizedPages')} bodyFill=min {min(fills) if fills else None} "
              f"status={sc.get('status')} scores={sc.get('scores')}")
        if style.endswith("modern"):
            for name, cat in (sc.get("categories") or {}).items():
                for f in cat.get("findings", []):
                    print(f"     [{name}] {f}")
            for k in ("issues", "warnings", "notes"):
                if sc.get(k):
                    print("     ", k, sc[k])
