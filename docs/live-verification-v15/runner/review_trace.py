import json, re, sys
sys.stdout.reconfigure(encoding="utf8")
path, start, end, section = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4]
for i, row in enumerate(json.loads(l) for l in open(path, encoding="utf8")):
    if not start <= row["time"] <= end:
        continue
    kind = "REPAIR" if "TARGETED ACADEMIC REPAIR" in str(row["prompt"]) else "REVIEW" if "INDEPENDENT ACADEMIC REVIEW" in str(row["prompt"]) else "OTHER"
    text = str(row["response"])
    try:
        data = json.loads(text)
    except ValueError:
        print(i, row["time"], kind, "unparsed", text[:200])
        continue
    if kind == "REVIEW":
        review = (data.get("reviews") or {}).get(section)
        if review:
            print(i, row["time"], kind, review.get("verdict"), json.dumps(review.get("findings"), ensure_ascii=False)[:700])
    elif kind == "REPAIR":
        changes = data.get("changes") or {}
        print(i, row["time"], kind, {k: str(v)[:400] for k, v in changes.items() if k.startswith(section[1:].split(".")[0])})
