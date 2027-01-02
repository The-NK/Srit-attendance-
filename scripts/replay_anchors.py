"""Run the reconstructed historical anchors through the production route, offline.

    python scripts/replay_anchors.py [--only NAME ...] [--sizes] [--out results.json] [--dump DIR] [--captures DIR ...]
"""

import argparse
import json
import logging
import os
import secrets
import sys
import tempfile
import time
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--only", nargs="*", default=[])
    parser.add_argument("--sizes", action="store_true", help="also run the other report sizes (size-*)")
    parser.add_argument("--out", type=Path)
    parser.add_argument("--dump", type=Path)
    parser.add_argument("--captures", type=Path, nargs="*", default=[], help="recorded capture folders")
    args = parser.parse_args(argv)
    for name in [n for n in os.environ if "API_KEY" in n or n == "AI_PROVIDER"]:
        del os.environ[name]
    data = Path(tempfile.mkdtemp(prefix="replay-"))
    os.environ.update(PORTAL_DATA_DIR=str(data), PORTAL_DB_PATH=str(data / "replay.db"),
                      ENABLE_STUDENT_TOOLS="true", SRIT_ALLOW_PAID_PROVIDERS="0", SRIT_ACADEMIC_PIPELINE="1",
                      PORTAL_SESSION_SECRET=secrets.token_hex(32))
    sys.path.insert(0, str(ROOT))
    logging.basicConfig(level=logging.INFO, filename=str(data / "replay.log"), encoding="utf-8", force=True)

    from fastapi.testclient import TestClient
    import main as app
    from scripts import replay_scenarios as sc

    app.runtime_config.student_tools_enabled = True
    runs = []
    enter = sc.Run.__enter__
    sc.Run.__enter__ = lambda self: (runs.append(self), enter(self))[1]
    results = []
    with TestClient(app.app, base_url="http://localhost:8000") as client:
        other = TestClient(app.app, base_url="http://localhost:8000")
        chosen = dict(sc.SCENARIOS, **(sc.SIZE_SCENARIOS if args.sizes or args.only else {}))
        for name, fn in chosen.items():
            if args.only and not any(name == o or (o.endswith("*") and name.startswith(o[:-1])) for o in args.only):
                continue
            start = time.monotonic()
            try:
                row = dict(fn(client, other), scenario=name, passed=True)
            except Exception as exc:
                row = dict(runs[-1].done() if runs else {}, scenario=name, passed=False,
                           error=f"{type(exc).__name__}: {exc}"[:3000], where=traceback.format_exc()[-900:])
                if runs:
                    row["why"] = runs[-1].why()
            row["wallSeconds"] = round(time.monotonic() - start, 2)
            row["evidenceClass"] = "reconstructed integration"
            if args.dump and runs:
                args.dump.mkdir(parents=True, exist_ok=True)
                run = runs[-1]
                (args.dump / f"{name}.json").write_text(json.dumps(dict(
                    calls=run.author.calls, events=run.flow.events, verdict=run.flow.verdict,
                    body=getattr(run.flow, "body", None)), default=str, indent=1), encoding="utf-8")
            results.append(row)
            print(("PASS " if row["passed"] else "FAIL ") + f"{name} {row['wallSeconds']}s "
                  f"{row.get('logicalCalls')} calls {row.get('submissions')}", flush=True)
            if not row["passed"]:
                print(row["where"], row.get("why"), sep="\n", flush=True)
        from scripts import replay_recorded

        for folder in args.captures:
            row = replay_recorded.recorded(client, folder)
            row["scenario"] = "recorded-" + folder.name
            if list((folder / "out" / "reports").glob("*.pdf")):
                row["exportAudit"] = replay_recorded.audit_files(folder / "out" / "reports")
            results.append(row)
            print(json.dumps(row), flush=True)
    if args.out:
        args.out.write_text(json.dumps(results, indent=1, default=str), encoding="utf-8")
    print("log:", data / "replay.log")
    return 0 if all(r.get("passed", True) for r in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
