"""Copy live-run evidence into docs/live-verification-v15 without keys, secrets or app data.

Usage: python collect_evidence.py <repo> <first-run> <last-run> <case=runNN,...>
Reports (PDF/DOCX) are copied only for the final passing run named for each case.
"""
import gzip, json, os, re, shutil, sys
from pathlib import Path

repo, first, last = Path(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3])
final = dict(x.split("=") for x in sys.argv[4].split(",")) if len(sys.argv) > 4 else {}
scratch = Path(r"C:\tmp\srit-v15")
dest_root = repo / "docs" / "live-verification-v15"
forbidden = [v.strip() for v in (
    *(part for name, value in os.environ.items()
      if re.fullmatch(r"(?:GEMINI|GOOGLE|OPENAI)_API_KEYS?(?:_\d+)?", name, re.I)
      for part in re.split(r"[,;\n]+", value)),
    Path(r"C:\cursor\stores\self\srit-v15\verification-session-secret").read_text(encoding="utf8").strip()
    if Path(r"C:\cursor\stores\self\srit-v15\verification-session-secret").exists() else "",
) if len(v) >= 16]


def gz(src, dst):
    with open(src, "rb") as f, gzip.open(str(dst) + ".gz", "wb", compresslevel=9) as g:
        shutil.copyfileobj(f, g)


attempts_path = dest_root / "attempts.json"
attempts = json.loads(attempts_path.read_text(encoding="utf8"))
known = {(a["run"], a["case"]) for a in attempts}
written = []
for number in range(first, last + 1):
    run = f"run{number}"
    src = scratch / run
    if not src.exists():
        continue
    dst = dest_root / run
    dst.mkdir(parents=True, exist_ok=True)
    revision = json.loads((src / "revision.json").read_text(encoding="utf8"))
    for name in ["run.log", "revision.json", "audit.json"] + [p.name for p in src.glob("*-usage.json")]:
        if (src / name).exists():
            shutil.copy(src / name, dst / name)
            written.append(dst / name)
    for path in src.glob("unsupported-*.txt"):
        shutil.copy(path, dst / path.name)
        written.append(dst / path.name)
    for name in ["model-responses.jsonl", "invalid-responses.txt"] + [p.name for p in src.glob("*-response.json")]:
        if (src / name).exists():
            gz(src / name, dst / name)
            written.append(Path(str(dst / name) + ".gz"))
    for response in sorted(src.glob("*-response.json")):
        case = response.name[: -len("-response.json")]
        record = json.loads(response.read_text(encoding="utf8"))
        case_src, case_dst = src / case, dst / case
        case_dst.mkdir(exist_ok=True)
        for name in ("summary.json", "failures.json", "error.txt", "metrics.json"):
            if (case_src / name).exists():
                shutil.copy(case_src / name, case_dst / name)
                written.append(case_dst / name)
        exported = record.get("status") == 200 and (case_src / "reports").exists()
        if final.get(case) == run and exported:
            shutil.copytree(case_src / "reports", case_dst / "reports", dirs_exist_ok=True)
            written.extend((case_dst / "reports").iterdir())
        if (run, case) not in known:
            error = record.get("response") if record.get("status") != 200 else None
            attempts.append(dict(
                run=run, case=case, commit=revision["commit"], status=record.get("status"),
                seconds=record.get("seconds"), exported=exported,
                **({"error": error} if error else {}),
            ))
attempts_path.write_text(json.dumps(attempts, indent=1, ensure_ascii=False) + "\n", encoding="utf8")
written.append(attempts_path)

leaks = []
for path in written:
    data = path.read_bytes()
    if path.suffix == ".gz":
        data = gzip.decompress(data)
    if any(secret.encode() in data for secret in forbidden):
        leaks.append(str(path))
if leaks:
    sys.exit("Secret found in: " + ", ".join(leaks))
print(f"copied {len(written)} files; checked {len(forbidden)} secret values; no secret found")
