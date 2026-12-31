import json, sys
sys.path.insert(0, r"C:\agent\repos\Srit-attendance-")
sys.stdout.reconfigure(encoding="utf8")
from portal.pdf_engine import checkpoints as c
from portal.pdf_engine.planner import repeated_chapter_title

for case in sys.argv[1].split(","):
    outputs = json.load(open(rf"C:\tmp\srit-v15\checkpoints\{case}.json", encoding="utf8"))["outputs"]
    plan = c.unpack(outputs["validated_plan"][1])
    labels = [(p[0], p[1]) for p in plan["body"]]
    print(case, repr(repeated_chapter_title(plan["body"])), labels)
