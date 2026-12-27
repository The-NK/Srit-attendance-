import json, re, sys
sys.stdout.reconfigure(encoding="utf8")
rows = [json.loads(l) for l in open(sys.argv[1], encoding="utf8")]
print(len(rows), "responses")
pattern = re.compile(r"[^.\"]{0,200}\b(?:measured|observed|recorded|benchmark(?:ed)?)\b[^.\"]{0,200}", re.I)
for i, r in enumerate(rows):
    for m in pattern.finditer(str(r.get("response"))):
        if re.search(r"\d", m.group(0)):
            print(i, r["time"], r["model"], str(r["prompt"])[:40].replace("\n", " "), "||", m.group(0))
