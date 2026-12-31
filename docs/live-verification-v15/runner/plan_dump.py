import sys, json
sys.path.insert(0, r"C:\agent\repos\Srit-attendance-")
sys.stdout.reconfigure(encoding="utf8")
from pathlib import Path
from portal.pdf_engine import checkpoints

case, prefix = sys.argv[1], sys.argv[2]
keys = sys.argv[3].split(",") if len(sys.argv) > 3 else None
d = json.loads((Path(r"C:\tmp\srit-v15\checkpoints") / (case + ".json")).read_text(encoding="utf8"))
for stage, value in d["outputs"].items():
    if not stage.startswith(prefix):
        continue
    obj = checkpoints.unpack(value[1]) if isinstance(value, list) and len(value) == 2 else value
    if keys and isinstance(obj, dict):
        obj = {k: obj.get(k) for k in keys}
    print("=====", stage)
    print(json.dumps(obj, indent=1, ensure_ascii=False, default=str)[:20000])
