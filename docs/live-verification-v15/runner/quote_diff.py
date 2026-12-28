"""Diff a reviewer quote (by run/time/block) against the cited source passage."""
import json, sys, difflib
sys.path.insert(0, r"C:\agent\repos\Srit-attendance-")
sys.stdout.reconfigure(encoding="utf8")
from pathlib import Path
from portal.pdf_engine import checkpoints, independent_review as ir

run, case, when, block = sys.argv[1:5]
d = json.loads((Path(r"C:\tmp\srit-v15\checkpoints") / (case + ".json")).read_text(encoding="utf8"))
for st, v in d["outputs"].items():
    o = checkpoints.unpack(v[1]) if isinstance(v, list) and len(v) == 2 else v
    if isinstance(o, dict) and "evidenceContract" in o:
        _, src, _ = ir.source_evidence(o, {"kind": "projectReport", "notes": "", "input": ""})
for line in open(rf"C:\tmp\srit-v15\{run}\model-responses.jsonl", encoding="utf8"):
    r = json.loads(line)
    if r["time"] != when:
        continue
    a = json.loads(r["response"])
    for sid, rev in a["reviews"].items():
        for c in rev["claims"]:
            if c.get("block") == block or str(c.get("statement", "")).startswith(block + "#"):
                p = src[str(c["citation"]).strip("[] ")]["passage"]
                q = c["quote"]
                print(repr(q))
                print("len quote", len(q), "passage", len(p), "matches", ir._quote_matches(q, p))
                sm = difflib.SequenceMatcher(None, ir._norm(q), ir._norm(p), autojunk=False)
                for op in sm.get_opcodes():
                    if op[0] != "equal":
                        print(op[0], repr(ir._norm(q)[op[1]:op[2]])[:200], "|", repr(ir._norm(p)[op[3]:op[4]])[:200])
