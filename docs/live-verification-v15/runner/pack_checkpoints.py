import gzip, os, shutil, sys
from pathlib import Path

repo = Path(sys.argv[1])
dest = repo / "docs" / "live-verification-v15" / "checkpoints"
forbidden = [v for v in (
    os.environ.get("GEMINI_API_KEY", ""),
    Path(r"C:\cursor\stores\self\srit-v15\verification-session-secret").read_text(encoding="utf8").strip(),
) if len(v) >= 16]
for case in sys.argv[2].split(","):
    src = Path(rf"C:\tmp\srit-v15\checkpoints\{case}.json")
    data = src.read_bytes()
    if any(s.encode() in data for s in forbidden):
        sys.exit(f"secret found in {case} checkpoint")
    with gzip.open(dest / f"{case}.json.gz", "wb", compresslevel=9) as g:
        g.write(data)
    print(case, len(data), (dest / f"{case}.json.gz").stat().st_size)
