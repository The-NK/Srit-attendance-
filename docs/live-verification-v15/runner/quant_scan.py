import json, sys, re
sys.stdout.reconfigure(encoding="utf8")
path, start, end, pattern = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4]
rx = re.compile(pattern)
for i, line in enumerate(open(path, encoding="utf8")):
    r = json.loads(line)
    if not (start <= r["time"] <= end):
        continue
    print(f"## {i} {r['time']} {r['model']} {r['seconds']} :: {r['prompt'][:160]!r}")
    for field in ("prompt", "response"):
        for m in rx.finditer(r[field]):
            print(f"   {field} @{m.start()}: ...{r[field][max(0, m.start() - 200): m.end() + 120]!r}")
