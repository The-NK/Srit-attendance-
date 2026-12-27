import json, sys, re
sys.stdout.reconfigure(encoding="utf8")
path, needle = sys.argv[1], sys.argv[2]
idx = [int(x) for x in sys.argv[3].split(",")] if len(sys.argv) > 3 else None
for i, line in enumerate(open(path, encoding="utf8")):
    if idx is not None and i not in idx:
        continue
    r = json.loads(line)
    for field in ("prompt", "response"):
        s = r[field]
        for m in re.finditer(re.escape(needle), s):
            print(f"== {i} {r['time']} {r['model']} {field} @{m.start()}")
            print(s[max(0, m.start() - 300): m.end() + 200].replace("\n", " "))
