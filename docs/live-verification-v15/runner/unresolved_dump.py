"""Summarize a case's saved unresolved independent review: findings per repair attempt."""
import json, sys
sys.path.insert(0, r"C:\agent\repos\Srit-attendance-")
sys.stdout.reconfigure(encoding="utf8")
from pathlib import Path
from portal.pdf_engine import checkpoints

case = sys.argv[1]
d = json.loads((Path(r"C:\tmp\srit-v15\checkpoints") / (case + ".json")).read_text(encoding="utf8"))
for stage, value in d["outputs"].items():
    if "unresolved" not in stage:
        continue
    obj = checkpoints.unpack(value[1]) if isinstance(value, list) and len(value) == 2 else value
    print("=====", stage[:90])
    for h in obj.get("history", []):
        print("-- attempt", h.get("attempt"), "repairError:", h.get("repairError", "")[:200], "ignored:", h.get("ignoredRepairBlocks"))
        for f in h["findings"]:
            if f["severity"] in ("critical", "major"):
                print("   ", f["block"], f["category"], "|", f["message"][:150], "|", f["evidence"][:220])
    print("-- unresolved")
    for f in obj.get("findings", []):
        print("   ", f["block"], f["category"], "|", f["message"][:160], "|", f["evidence"][:300])
