import sys, json, re
from collections import Counter
from pathlib import Path
sys.stdout.reconfigure(encoding="utf8")
for r in sys.argv[1:]:
    d = Path(r"C:\tmp\srit-v15") / r
    log = (d / "run.log").read_text(encoding="utf8", errors="replace").splitlines()
    c = Counter(" ".join(l.split()[2:5:2]) for l in log if l.startswith("API "))
    print("==", r, dict(c))
    f = d / "model-responses.jsonl"
    if f.exists():
        rows = [json.loads(l) for l in f.read_text(encoding="utf8").splitlines()]
        print(dict(Counter(x["stage"] for x in rows)), "last:", rows[-1]["stage"], rows[-1]["time"])
    for l in log:
        if re.match(r"(START|RENDER|END|RESUMED|FAILED)", l) or re.search(r"rejected|retry|Excluding|unavailable|Error|Traceback", l) and "Gemini" not in l:
            print("  ", l[:400])
