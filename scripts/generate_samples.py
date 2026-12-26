"""Generate all 9 synthetic SRIT A4 PDF samples (Modern, SRIT Classic, SRIT Original) + PPTX samples and render PNG inspection pages."""
import io
import json
import math
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from PIL import Image, ImageDraw
import pypdfium2 as pdfium
from pypdf import PdfReader

from portal.ai_provider import build_deterministic_ppt_slides
from portal.pdf_engine.planner import build_offline_example
from portal.pdf_engine.quality_gate import audit_pdf_bytes
from portal.pdf_engine.report import STYLES, render as render_pdf_bytes
from portal.pptx_builder import build_deck_pptx

OUT_DIR = BASE_DIR / "samples_out" / "pdf_v2"
PAGES_DIR = OUT_DIR / "pages"


def _make_synthetic_photo(label: str, size: tuple[int, int], bg: tuple[int, int, int]) -> bytes:
    im = Image.new("RGB", size, bg)
    draw = ImageDraw.Draw(im)
    w, h = size
    draw.rectangle([16, 16, w - 16, h - 16], outline=(255, 255, 255), width=4)
    draw.text((40, h // 2 - 12), label, fill=(255, 255, 255))
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=90)
    return buf.getvalue()


def _rasterize_selected_pages(pdf_bytes: bytes, out_subdir: Path, page_indices: list[int]) -> int:
    out_subdir.mkdir(parents=True, exist_ok=True)
    doc = pdfium.PdfDocument(pdf_bytes)
    total = len(doc)
    try:
        for idx in page_indices:
            if 0 <= idx < total:
                pg = doc[idx]
                bmp = pg.render(scale=1.5)
                bmp.to_pil().save(out_subdir / f"page-{idx + 1:02d}.png", "PNG")
                bmp.close()
                pg.close()
    finally:
        doc.close()
    return total


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    PAGES_DIR.mkdir(parents=True, exist_ok=True)

    base = {
        "source": "sample",
        "modeInput": "topic",
        "input": "Trigonometry",
        "branch": "CAD",
        "year": "2026-2027",
        "student": "Example Student",
        "studentName": "Example Student",
        "roll": "TEST01",
        "rollNumber": "TEST01",
        "guide": "Example Guide",
        "designation": "Assistant Professor",
        "coordinator": "Example Coordinator",
        "hod": "Dr. C. Sasikala",
        "hodDesignation": "Associate Professor & Head of CSE (AI&DS)",
        "assessment": "CAA",
        "place": "Ananthapuramu",
        "date": "",
        "course": "Engineering Mathematics",
        "courseTitle": "Engineering Mathematics",
        "courseCode": "MATH101",
        "courseType": "Theory",
        "classLine": "II B.Tech, Semester I",
        "regulation": "SRIT R23",
        "presentationDate": "25-12-2026",
        "duration": "20 minutes",
        "mode": "Offline",
        "sdgs": "9",
        "rubric": None,
        "notes": "",
    }

    seminar_photos = [
        _make_synthetic_photo("Synthetic Seminar Photo 1 (Landscape)", (960, 640), (24, 78, 128)),
        _make_synthetic_photo("Synthetic Seminar Photo 2 (Portrait)", (640, 900), (28, 112, 92)),
        _make_synthetic_photo("Synthetic Seminar Photo 3 (Wide)", (1000, 620), (138, 66, 36)),
    ]

    jobs = [
        ("mini", "Mini_Project", 17, [], [0, 1, 2, 3, 4, 6, 7, 8, 14]),
        ("caseStudy", "Case_Study", 9, [], [0, 1, 5, 6, 8]),
        ("seminar", "Seminar", 9, seminar_photos, [0, 1, 8, 9, 10]),
    ]

    audits = {}
    for kind, prefix, pages, photos, inspect_indices in jobs:
        d_base = {**base, "kind": kind, "pages": pages, "photos": photos}
        plan = build_offline_example(d_base)
        for style in STYLES:
            pdf_bytes = render_pdf_bytes({**d_base, "style": style}, plan)
            style_cap = style.capitalize()
            out_pdf = OUT_DIR / f"{prefix}_{style_cap}.pdf"
            out_pdf.write_bytes(pdf_bytes)
            total = _rasterize_selected_pages(pdf_bytes, PAGES_DIR / f"{prefix.lower()}_{style}", inspect_indices)
            rd = PdfReader(io.BytesIO(pdf_bytes))
            audit = audit_pdf_bytes(pdf_bytes, expected_pages=pages + math.ceil(len(photos) / 2),
                                    kind=kind, photo_pages=math.ceil(len(photos) / 2))
            audits[out_pdf.name] = audit
            print(out_pdf.name, "minimum body fill", min(audit["fill"].values()), audit["errors"], audit["warnings"])
            print(f"{out_pdf.name:30s} -> {len(rd.pages):2d} pages ({len(pdf_bytes):7d} bytes, rasterized={total})")

    (OUT_DIR / "audit.json").write_text(json.dumps(audits, indent=2), encoding="utf-8")
    if not all(audit["ok"] for audit in audits.values()):
        raise ValueError("A generated sample failed the PDF audit.")

    # Keep synthetic PPTX sanity check too
    slides_6 = build_deterministic_ppt_slides(
        topic="Trigonometry in Engineering",
        course_title="Engineering Mathematics",
        slide_count=6,
        simplicity="Simple",
        tone="Simple",
    )
    ppt_out = OUT_DIR / "Deck_6_Simple.pptx"
    meta_ppt = build_deck_pptx(
        deck_data={
            "title": "Trigonometry in Engineering",
            "subtitle": "Engineering Mathematics",
            "presenter": "Example Student (TEST01)",
            "department": "Department of Computer Science and Engineering (AI&DS)",
            "theme": "cobalt",
            "slides": slides_6,
        },
        out_path=ppt_out,
    )
    print(f"{ppt_out.name:30s} -> {meta_ppt['slideCount']} slides (warnings={len(meta_ppt.get('layoutWarnings', []))})")


if __name__ == "__main__":
    main()
