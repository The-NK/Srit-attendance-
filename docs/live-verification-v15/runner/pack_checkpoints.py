import gzip, os, re, shutil, sys
from pathlib import Path

repo = Path(sys.argv[1])
dest = repo / "docs" / "live-verification-v15" / (sys.argv[3] if len(sys.argv) > 3 else "checkpoints")
dest.mkdir(parents=True, exist_ok=True)
forbidden = [v.strip() for v in (
    *(part for name, value in os.environ.items()
      if re.fullmatch(r"(?:GEMINI|GOOGLE|OPENAI)_API_KEYS?(?:_\d+)?", name, re.I)
      for part in re.split(r"[,;\n]+", value)),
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
