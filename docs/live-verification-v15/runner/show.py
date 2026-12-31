import sys, json
from pathlib import Path
sys.stdout.reconfigure(encoding="utf8")
r, stage = sys.argv[1], sys.argv[2]
n = int(sys.argv[3]) if len(sys.argv) > 3 else 1500
for l in (Path(r"C:\tmp\srit-v15") / r / "model-responses.jsonl").read_text(encoding="utf8").splitlines():
    x = json.loads(l)
    if stage in x["stage"] or stage in x["prompt"]:
        print(f"--- {x['time']} {x['model']} {x['seconds']}s {x['prompt'][22:60]}")
        print(x["response"][:n])
