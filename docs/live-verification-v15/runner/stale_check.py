import json, sys
sys.path.insert(0, r"C:\agent\repos\Srit-attendance-")
from portal.pdf_engine import checkpoints as c
from portal.pdf_engine.academic_plan import stale_analysis_issue

for case in sys.argv[1].split(","):
    outputs = json.load(open(rf"C:\tmp\srit-v15\checkpoints\{case}.json", encoding="utf8"))["outputs"]
    saved = outputs.get("validated_plan")
    if not saved:
        print(case, "no validated_plan")
        continue
    plan = c.unpack(saved[1])
    contract = plan.get("evidenceContract") or {}
    print(case, repr(stale_analysis_issue(plan["academicPlan"], contract)), "spec" if contract.get("analysisSpec") else "no spec")
