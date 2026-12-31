import gzip, os, re, sys
from pathlib import Path

root = Path(sys.argv[1])
forbidden = [v.strip() for v in (
    *(part for name, value in os.environ.items()
      if re.fullmatch(r"(?:GEMINI|GOOGLE|OPENAI)_API_KEYS?(?:_\d+)?", name, re.I)
      for part in re.split(r"[,;\n]+", value)),
    Path(r"C:\cursor\stores\self\srit-v15\verification-session-secret").read_text(encoding="utf8").strip(),
) if len(v) >= 16]
hits, files, size = [], 0, 0
for path in root.rglob("*"):
    if not path.is_file():
        continue
    data = path.read_bytes()
    files += 1
    size += len(data)
    if path.suffix == ".gz":
        data = gzip.decompress(data)
    if any(s.encode() in data for s in forbidden) or b"AI" b"za" in data:
        hits.append(str(path))
print(f"{files} files, {size / 1e6:.1f} MB, {len(forbidden)} secret values checked, hits: {hits}")
