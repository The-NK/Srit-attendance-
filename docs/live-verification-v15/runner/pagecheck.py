"""Per-page layout and text audit for exported reports: fill, clipping, fonts and cross-style text."""
import sys, json, re
from pathlib import Path
import pymupdf

sys.stdout.reconfigure(encoding="utf8")
root = Path(sys.argv[1])
case = sys.argv[2]
reports = root / case / "reports"
out = root / case / "audit"
out.mkdir(exist_ok=True)
summary = {}
texts = {}
for pdf in sorted(reports.glob("*.pdf")):
    style = pdf.stem[len(case) + 1:]
    doc = pymupdf.open(pdf)
    pages = []
    lines = []
    for i, page in enumerate(doc):
        rect = page.rect
        blocks = page.get_text("dict")["blocks"]
        top, bottom, left, right = rect.height, 0, rect.width, 0
        outside = []
        for b in blocks:
            x0, y0, x1, y1 = b["bbox"]
            if b.get("type") == 0:
                for line in b["lines"]:
                    for span in line["spans"]:
                        if not span["text"].strip():
                            continue
                        sx0, sy0, sx1, sy1 = span["bbox"]
                        if sx0 < 0 or sy0 < 0 or sx1 > rect.width + 0.5 or sy1 > rect.height + 0.5:
                            outside.append(span["text"][:40])
            top, bottom = min(top, y0), max(bottom, y1)
            left, right = min(left, x0), max(right, x1)
        drawings = page.get_drawings()
        for d in drawings:
            r = d["rect"]
            if r.width < rect.width * 0.9 and r.height < rect.height * 0.9:
                top, bottom = min(top, r.y0), max(bottom, r.y1)
        fill = (bottom - top) / rect.height * 100 if bottom > top else 0
        fonts = page.get_fonts()
        unembedded = [f[3] for f in fonts if f[1] in ("", "n/a") or not f[0]]
        text = page.get_text()
        pages.append(dict(page=i + 1, fillPct=round(fill, 1), bottomPct=round(bottom / rect.height * 100, 1),
                          leftPt=round(left, 1), rightPt=round(rect.width - right, 1),
                          outside=outside, unembedded=unembedded, words=len(text.split()),
                          images=len(page.get_images())))
        lines.append(f"\n======== {style} page {i + 1} ========\n{text}")
    texts[style] = [p for p in lines]
    (out / f"{style}.txt").write_text("".join(lines), encoding="utf8")
    summary[style] = pages
(out / "pages.json").write_text(json.dumps(summary, indent=1), encoding="utf8")
for style, pages in summary.items():
    print(style, len(pages), "pages")
    for p in pages:
        flag = []
        if p["outside"]:
            flag.append("OUTSIDE " + "|".join(p["outside"][:3]))
        if p["rightPt"] < 20 or p["leftPt"] < 20:
            flag.append(f"margin L{p['leftPt']} R{p['rightPt']}")
        print(f"  p{p['page']:02d} fill {p['fillPct']:5.1f}% bottom {p['bottomPct']:5.1f}% words {p['words']:4d} img {p['images']} {' '.join(flag)}")


def body(style):
    words = []
    for chunk in texts[style]:
        words += re.findall(r"[A-Za-z0-9.,%²³·/()=×-]+", chunk.split("========", 2)[-1])
    return " ".join(words)


styles = list(texts)
if len(styles) > 1:
    import difflib
    base = re.findall(r"[A-Za-z]{4,}", " ".join(texts[styles[0]]))
    for s in styles[1:]:
        other = re.findall(r"[A-Za-z]{4,}", " ".join(texts[s]))
        ratio = difflib.SequenceMatcher(None, base, other, autojunk=False).ratio()
        print(f"word-sequence similarity {styles[0]} vs {s}: {ratio:.3f}")
