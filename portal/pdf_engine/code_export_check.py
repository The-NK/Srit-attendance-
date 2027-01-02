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


# ------------------------------------------------------------------ production gates

def planned(plan, kind=None):
    """(source, label) of every code block an export of this plan prints, in order."""
    if not isinstance(plan, dict):
        return []
    groups = [plan.get("abstract") or []] if kind == "mini" else []
    groups += [page[2] or [] for page in plan.get("body") or [] if isinstance(page, (list, tuple)) and len(page) > 2]
    return [(str(b[1]), str(b[2]) if len(b) > 2 and b[2] else "")
            for blocks in groups for b in blocks if isinstance(b, (list, tuple)) and len(b) > 1 and b[0] == "code"]


def _lines(text):
    return [line.rstrip() for line in str(text).replace("\r\n", "\n").replace("\r", "\n").strip("\n").split("\n")]


def docx_plan_issue(doc, plan, kind=None):
    """Why a built Word document does not carry every planned listing and label, or ''.

    Word wraps long lines without losing them, so only lost or altered text counts here.
    """
    from portal.report_docx import clean

    wanted = planned(plan, kind)
    if not wanted:
        return ""
    paragraphs = doc.paragraphs
    at = 0
    for source, label in wanted:
        want = _lines(clean(source))
        hit = next((i for i in range(at, len(paragraphs)) if paragraphs[i].runs
                    and paragraphs[i].runs[0].font.name == "Consolas" and _lines(paragraphs[i].text) == want), None)
        if hit is None:
            return f"The Word document lost or altered a code listing: {want[0][:80]}"
        if label and (hit == 0 or paragraphs[hit - 1].text.strip() != clean(label).strip()):
            return f"The Word document lost the code label: {label[:80]}"
        at = hit + 1
    return ""


def pdf_label_issue(block, page_key, norm):
    """Why a PDF page lacks the label of a code block, or ''. `norm` is the audit's own normaliser."""
    label = str(block[2]) if len(block) > 2 and block[2] else ""
    if label and norm(label.upper()) not in page_key and norm(label) not in page_key:
        return f'code label missing or altered: "{label[:80]}".'
    return ""