"""Print the text of an exported report. usage: export_dump.py <response.json>"""
import json, sys
sys.stdout.reconfigure(encoding="utf8")
plan = json.load(open(sys.argv[1], encoding="utf8"))["response"]["reportPlan"]
print(plan["title"])
for b in plan.get("abstract", []):
    print(b[1] if b[0] in "ph" else json.dumps(b, ensure_ascii=False))
for i, (n, _, bl) in enumerate(plan["body"], 1):
    print(f"\n#### {i} {n}")
    for j, b in enumerate(bl):
        print(f"{i}.{j} {b[0]}:", b[1] if b[0] in "ph" else json.dumps(b[1:], ensure_ascii=False))
print("\n" + "\n".join(map(str, plan.get("refs", []))))
