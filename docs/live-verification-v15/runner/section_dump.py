"""Print one review section of a case's newest assembled plan, as the reviewer sees it."""
import sys, json
sys.path.insert(0, r"C:\agent\repos\Srit-attendance-")
sys.stdout.reconfigure(encoding="utf8")
from pathlib import Path
from portal.pdf_engine import checkpoints, independent_review as ir

case, sid = sys.argv[1], sys.argv[2]
kind = sys.argv[3] if len(sys.argv) > 3 else None
d = json.loads((Path(r"C:\tmp\srit-v15\checkpoints") / (case + ".json")).read_text(encoding="utf8"))
plans = []
for stage, value in d["outputs"].items():
    obj = checkpoints.unpack(value[1]) if isinstance(value, list) and len(value) == 2 else value
    if isinstance(obj, dict) and "body" in obj and "title" in obj:
        plans.append((stage, obj))
stage, plan = plans[-1]
print("plan stage:", stage[:80], "of", len(plans))
for k in (kind,) if kind else ("projectReport", "caseStudy", "researchPaper", "labReport", "assignment", "seminarReport"):
    try:
        inv = ir.sections(plan, k)
    except Exception as exc:
        continue
    if sid in inv:
        print("kind", k)
        print(json.dumps(inv[sid], indent=1, ensure_ascii=False)[:6000])
        break
