import sys, json
from pathlib import Path
sys.path.insert(0, r"C:\agent\repos\Srit-attendance-")
sys.stdout.reconfigure(encoding="utf8")
from portal.pdf_engine.checkpoints import unpack
o = json.loads(Path(r"C:\tmp\srit-v15\checkpoints", sys.argv[1] + ".json").read_text())["outputs"]
mode = sys.argv[2] if len(sys.argv) > 2 else "r"
get = lambda k: unpack(o[k][1])
if mode == "k":
    print([k[:50] for k in o if not k.startswith(("call", "render", "diagrams", "technical", "coherence", "independent-review-section"))])
if mode == "r":
    for k in o:
        if k.startswith(("call", "render", "diagrams", "technical", "coherence", "independent")):
            continue
        v = get(k)
        if isinstance(v, dict) and v.get("expansion"):
            print(k[:40], v.get("queries"), v.get("evidenceBudget"))
            for e in v["entries"]:
                print(f" [{e['citation']}] {e.get('type')} | {e.get('fit')} | {e.get('evidenceScope')} | {len(e.get('passage',''))} | {e.get('year')} {e.get('authors',[])[:1]} {e['title']}")
        if isinstance(v, dict) and "researchQuestion" in v:
            print("METHOD", v.get("method"))
            if v.get("analysis"):
                print(json.dumps(v.get("analysisSpec", {}).get("sensitivity")))
                print("\n".join(v["analysis"]["paragraphs"]))
if mode == "e" and "entailment-v1" in o:
    v = get("entailment-v1")
    rows = [(k, r) for s in v.values() for k, r in s.items()]
    print(sum(r["ok"] for _, r in rows), "/", len(rows))
    for k, r in rows:
        if not r["ok"]:
            print(" X", k[:220], "=>", r["reason"])
if mode in ("p", "f"):
    plan = None
    for k in o:
        if k.startswith(("call", "render", "diagrams", "technical", "coherence", "independent-review-section")):
            continue
        v = get(k)
        if isinstance(v, dict) and isinstance(v.get("plan"), dict) and v["plan"].get("body"):
            print("##", k)
            plan = v["plan"]
            if mode == "f":
                for h in v.get("history", []):
                    print("attempt", h.get("attempt"), h.get("repairError", "")[:500])
                    for f in h.get("findings", []):
                        if f["severity"] != "minor":
                            print("  ", f["block"], f["category"], "|", f["message"][:220], "|", str(f["evidence"])[:150])
                for f in v.get("findings", []):
                    print(" OPEN", f["block"], f["category"], "|", f["message"][:300], "|", str(f["evidence"])[:200])
        elif isinstance(v, dict) and v.get("body") and plan is None:
            plan = v
    if mode == "p" and plan:
        print(plan["title"])
        for b in plan.get("abstract", []):
            print(b[1])
        for i, (n, _, bl) in enumerate(plan["body"], 1):
            print(f"\n#### {i} {n}")
            for j, b in enumerate(bl):
                print(f"{i}.{j} {b[0]}:", b[1] if b[0] in "ph" else json.dumps(b[1:], ensure_ascii=False)[:900])
        print(plan.get("refs"))
