import re, sys
from pathlib import Path
sys.path.insert(0, r"C:\agent\repos\Srit-attendance-")
sys.stdout.reconfigure(encoding="utf8")
from portal.pdf_engine.independent_review import _STUDENT_ATTRIBUTION

root = Path(sys.argv[1])
for case in sys.argv[2].split(","):
    for style in ("modern", "classic", "original"):
        path = root / case / "audit" / f"{style}.txt"
        if not path.exists():
            print(case, style, "no audit text")
            continue
        text = " ".join(path.read_text(encoding="utf8").split())
        hits = [text[max(0, m.start() - 90):m.end() + 60] for m in _STUDENT_ATTRIBUTION.finditer(text)]
        print(case, style, len(hits))
        for h in hits:
            print("   ", h)
