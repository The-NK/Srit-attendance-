import sys, json
sys.path.insert(0, r"C:\agent\repos\Srit-attendance-")
sys.stdout.reconfigure(encoding="utf8")
from pathlib import Path
from portal.pdf_engine import checkpoints

case = sys.argv[1]
d = json.loads((Path(r"C:\tmp\srit-v15\checkpoints") / (case + ".json")).read_text(encoding="utf8"))
value = d["outputs"]["validated_plan"]
plan = checkpoints.unpack(value[1]) if isinstance(value, list) and len(value) == 2 else value
for i, (name, ch, blocks) in enumerate(plan["body"]):
    print(f"[{i}] name={name!r} ch={ch!r}")
    for b in blocks:
        if b[0] in ("h", "chapter", "title"):
            print("     ", b[0], repr(b[1])[:90])
        else:
            print("     ", b[0], repr(str(b[1]))[:70])
print("academicPlan sections:", [s.get("heading") for s in (plan.get("academicPlan") or {}).get("sections", [])])
