"""Show what the reviewer returned for one section/block in a run's model responses."""
import json, sys
sys.stdout.reconfigure(encoding="utf8")
run, sid, block = sys.argv[1], sys.argv[2], sys.argv[3]
for line in open(rf"C:\tmp\srit-v15\{run}\model-responses.jsonl", encoding="utf8"):
    r = json.loads(line)
    try:
        a = json.loads(r["response"])
    except Exception:
        continue
    rev = (a.get("reviews") or {}).get(sid) if isinstance(a, dict) else None
    if not rev:
        continue
    claims = [c for c in rev.get("claims", []) if isinstance(c, dict) and (c.get("block") == block or block in str(c.get("statement")))]
    print(r["time"], r["model"], "verdict", rev.get("verdict"))
    for c in claims:
        print("  CLAIM", json.dumps(c, ensure_ascii=False)[:700])
    for f in rev.get("findings") or []:
        if isinstance(f, dict) and f.get("block") == block:
            print("  FINDING", json.dumps(f, ensure_ascii=False)[:500])
