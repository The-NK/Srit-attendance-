"""Count published-claim quotes rejected only because of a leading/trailing ellipsis."""
import gzip, json, re, sys
from pathlib import Path
sys.path.insert(0, r"C:\agent\repos\Srit-attendance-")
sys.stdout.reconfigure(encoding="utf8")
from portal.pdf_engine import independent_review as ir

root = Path(r"C:\agent\repos\Srit-attendance-\docs\live-verification-v15")
files = sorted(root.glob("run*/model-responses.jsonl.gz")) + [Path(r"C:\tmp\srit-v15\run39\model-responses.jsonl")]
total = failed = edge = 0
for f in files:
    opener = gzip.open if f.suffix == ".gz" else open
    with opener(f, "rt", encoding="utf8") as fh:
        for line in fh:
            try:
                a = json.loads(json.loads(line)["response"])
            except Exception:
                continue
            if not isinstance(a, dict) or not isinstance(a.get("reviews"), dict):
                continue
            for rev in a["reviews"].values():
                for c in (rev.get("claims") or []) if isinstance(rev, dict) else []:
                    if not isinstance(c, dict) or not isinstance(c.get("quote"), str) or len(c["quote"]) < 12:
                        continue
                    q = c["quote"]
                    total += 1
                    if re.search(r"(\.\.\.|…)\s*$|^\s*(\.\.\.|…)", q):
                        core = re.sub(r"^\s*(?:\.\.\.|…)\s*|\s*(?:\.\.\.|…)\s*$", "", q)
                        if not re.search(r"\.\.\.|…", core):
                            edge += 1
print("files", len(files), "quotes", total, "with only edge ellipses", edge)
