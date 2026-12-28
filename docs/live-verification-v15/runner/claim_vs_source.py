"""For one block, print the reviewer's last published claims with their quotes and the cited passage."""
import json, sys
sys.path.insert(0, r"C:\agent\repos\Srit-attendance-")
sys.stdout.reconfigure(encoding="utf8")
from pathlib import Path
from portal.pdf_engine import checkpoints, independent_review as ir

run, case, block = sys.argv[1], sys.argv[2], sys.argv[3]
d = json.loads((Path(r"C:\tmp\srit-v15\checkpoints") / (case + ".json")).read_text(encoding="utf8"))
sources = None
for stage, value in d["outputs"].items():
    obj = checkpoints.unpack(value[1]) if isinstance(value, list) and len(value) == 2 else value
    if isinstance(obj, dict) and "evidenceContract" in obj:
        try:
            _, sources, _ = ir.source_evidence(obj, {"kind": "projectReport", "notes": "", "input": ""})
        except Exception as exc:
            print("source_evidence", exc)
if sources:
    for n, s in sources.items():
        print(f"[{n}] {s.get('metadataStatus')} :: {s.get('passage', '')[:900]}\n")
for line in open(rf"C:\tmp\srit-v15\{run}\model-responses.jsonl", encoding="utf8"):
    r = json.loads(line)
    try:
        a = json.loads(r["response"])
    except Exception:
        continue
    for sid, rev in ((a.get("reviews") or {}) if isinstance(a, dict) else {}).items():
        for c in rev.get("claims", []) if isinstance(rev, dict) else []:
            if isinstance(c, dict) and (c.get("block") == block or str(c.get("statement", "")).startswith(block + "#")):
                q = c.get("quote") or ""
                ok = None
                if sources and str(c.get("citation") or "").strip("[] ") in sources:
                    ok = ir._quote_matches(q, sources[str(c.get("citation")).strip("[] ")]["passage"]) if q else False
                print(r["time"], r["model"], sid, c.get("basis"), c.get("citation"), "quoteMatches=", ok)
                print("   claim:", str(c.get("claim"))[:300])
                print("   quote:", q[:300])
