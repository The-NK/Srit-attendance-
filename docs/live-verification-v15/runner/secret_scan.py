import gzip, os, sys
from pathlib import Path

root = Path(sys.argv[1])
forbidden = [v for v in (
    *(os.environ.get(n, "") for n in ("GEMINI_API_KEY", "GOOGLE_API_KEY", "OPENAI_API_KEY", *(f"GEMINI_API_KEY_{i}" for i in range(1, 11)))),
    *os.environ.get("GEMINI_API_KEYS", "").replace(";", ",").split(","),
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
