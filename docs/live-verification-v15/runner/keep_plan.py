"""Back up a checkpoint and keep only its verified research and planning stages."""
import json, shutil, sys, time
from pathlib import Path

KEEP = ("research", "verified-research", "expanded-research", "academic-plan", "analysis-", "source-credibility",
        "checked-outline", "classif", "subject")
backup = Path(r"C:\tmp\srit-v15\checkpoint-backups") / time.strftime("%H%M%S")
backup.mkdir(parents=True, exist_ok=True)
for case in sys.argv[1:]:
    p = Path(r"C:\tmp\srit-v15\checkpoints") / f"{case}.json"
    shutil.copyfile(p, backup / p.name)
    d = json.loads(p.read_text(encoding="utf8"))
    d["outputs"] = {k: v for k, v in d["outputs"].items() if k.startswith(KEEP)}
    p.write_text(json.dumps(d), encoding="utf8")
    print(case, "retained", [k[:24] for k in d["outputs"]])
