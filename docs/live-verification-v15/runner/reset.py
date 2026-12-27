import json, sys, shutil, time
from pathlib import Path

root = Path(r"C:\tmp\srit-v15\checkpoints")
backup = Path(r"C:\tmp\srit-v15\checkpoint-backups") / time.strftime("%H%M%S")
backup.mkdir(parents=True, exist_ok=True)
for case in sys.argv[1:]:
    p = root / f"{case}.json"
    if not p.exists():
        continue
    shutil.copyfile(p, backup / p.name)
    d = json.loads(p.read_text(encoding="utf8"))
    d["outputs"] = {k: v for k, v in d["outputs"].items() if k == "research"}
    p.write_text(json.dumps(d), encoding="utf8")
    print(case, "retained", list(d["outputs"]))
