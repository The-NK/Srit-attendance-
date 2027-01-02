"""Detect code that an exported PDF or DOCX lost, clipped or drew outside the page."""

import io
import re


def _squash(text):
    return re.sub(r"\s+", "", str(text))


def missing_lines(source, text):
    """Source lines absent from extracted text, in order. Wrapped lines still match."""
    flat, at, missing = _squash(text), 0, []
    for line in str(source).splitlines():
        want = _squash(line)
        if not want:
            continue
        found = flat.find(want, at)
        if found < 0:
            missing.append(line.strip())
        else:
            at = found + len(want)
    return missing


def pdf_issue(pdf, source, label=""):
    from .quality_gate import _page_texts_and_geometry

    pages = _page_texts_and_geometry(pdf)
    best = min(pages, key=lambda p: len(missing_lines(source, p["text"])), default=None)
    if best is None:
        return "The PDF has no pages."
    missing = missing_lines(source, best["text"])
    if missing:
        return f"The PDF lost {len(missing)} code line(s), first: {missing[0][:80]}"
    if label and _squash(label).casefold() not in _squash(best["text"]).casefold():
        return f"The PDF lost the code label: {label}"
    flat = _squash(source)
    for left, bottom, right, top, text in best["rects"]:
        piece = _squash(text)
        if len(piece) >= 8 and piece in flat and (left < 0 or bottom < 0 or right > best["w"] or top > best["h"]):
            return f"The PDF draws code outside the page: {text[:80]}"
    return ""


def docx_issue(data, source, label=""):
    from docx import Document

    doc = Document(io.BytesIO(data))
    want = [line.rstrip() for line in str(source).strip().splitlines()]
    blocks = [p for p in doc.paragraphs if p.runs and p.runs[0].font.name == "Consolas"]
    hit = next((p for p in blocks if [x.rstrip() for x in p.text.split("\n")] == want), None)
    if hit is None:
        missing = min((missing_lines(source, p.text) for p in blocks), key=len, default=want)
        return f"The DOCX listing differs from the source, first: {(missing or want)[0][:80]}"
    if label and label not in [p.text for p in doc.paragraphs]:
        return f"The DOCX lost the code label: {label}"
    section = doc.sections[0]
    room = (section.page_width - section.left_margin - section.right_margin) / 12700
    size = hit.runs[0].font.size.pt if hit.runs[0].font.size else 11
    widest = max(len(x.expandtabs(8)) for x in want)
    if widest * size * 0.55 > room:  # Consolas advances 0.55 em per character.
        return f"The DOCX wraps a {widest}-column code line."
    return ""
