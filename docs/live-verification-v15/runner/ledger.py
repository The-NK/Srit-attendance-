"""Build the sanitized execution ledger from labelled run logs and key inventories.

usage: ledger.py OUT_DIR run39 run40 ...
Writes OUT_DIR/execution-ledger.json. Only key labels appear; never key values.
"""
import json, re, sys
from collections import Counter, defaultdict
from pathlib import Path

out = Path(sys.argv[1])
runs = sys.argv[2:]
api = re.compile(r"^API (\d\d:\d\d:\d\d) (\S+) (text|search) (\S+) ([\d.]+)s (\S+)$")
render = re.compile(r"^RENDER (\S+) (\d+) ([\d.]+)$")
pause = re.compile(r"Gemini key (\w{8}) paused for (\S+) for (\d+) s")
ledger = json.loads((out / "execution-ledger.json").read_text(encoding="utf8")) if (out / "execution-ledger.json").exists() else {"runs": {}}
for run in runs:
    root = Path(r"C:\tmp\srit-v15") / run
    calls = defaultdict(Counter)
    cases, pauses, retries = [], [], Counter()
    revision = json.loads((root / "revision.json").read_text(encoding="utf8"))
    case = None
    for line in (root / "run.log").read_text(encoding="utf8", errors="replace").splitlines():
        if line.startswith("START "):
            case = line.split()[1]
        m = api.match(line)
        if m:
            _, model, kind, status, _, label = m.groups()
            calls[label][f"{model} {kind} {status}"] += 1
            continue
        m = render.match(line)
        if m:
            response = json.loads((root / f"{m[1]}-response.json").read_text(encoding="utf8"))
            detail = "" if m[2] == "200" else str(response.get("response", {}).get("detail", ""))[:240]
            cases.append(dict(case=m[1], http=int(m[2]), seconds=float(m[3]), failure=detail))
        m = pause.search(line)
        if m:
            pauses.append(dict(keySha256_8=m[1], model=m[2], seconds=int(m[3])))
        if "Independent review retry" in line and case:
            retries[case] += 1
    ledger["runs"][run] = dict(
        commit=revision["commit"], workingTreeDirty=revision["workingTreeDirty"], started=revision["started"],
        cases=cases, reviewRetries=dict(retries),
        apiCallsByKeyLabel={k: dict(v) for k, v in sorted(calls.items())},
        keyPauses=pauses,
    )
(out / "execution-ledger.json").write_text(json.dumps(ledger, indent=1), encoding="utf8")
for run in runs:
    r = ledger["runs"][run]
    print(run, r["commit"][:7], "dirty" if r["workingTreeDirty"] else "clean",
          [(c["case"], c["http"]) for c in r["cases"]],
          {k: sum(v.values()) for k, v in r["apiCallsByKeyLabel"].items()})
