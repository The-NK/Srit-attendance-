"""Offline report matrix (DOC-01..DOC-45) with independent PDF and DOCX inspection.

Usage:
  python scripts/preflight_report_matrix.py OUT [--cases DOC-04,DOC-05] [--quick] [--skip-ai]
  python scripts/preflight_report_matrix.py OUT --recount VERIFY_DIR
  python scripts/preflight_report_matrix.py OUT --bench REPO_ROOT [--repeat 3]

No provider is contacted: credentials are removed and outbound sockets are refused.
The inspectors below do not call the generator's quality gate. Expectations come from
the contract table in this file, the approved plan and the template seed.

Evidence per case:
  sample        the real HTTP workflow with the bundled sample content.
  synthetic-ai  the production V15 route with the synthetic provider of tests/test_v15_integration.py.
                Its reviewer always passes, so this is structural evidence only.
  strict-replay the production V15.1 route with authored content and the closed-set oracle of
                scripts/replay_sizes.py. Only this evidence certifies an AI case, and only when
                every body page reaches SPARSE_TARGET.
  reexport      a saved live plan re-rendered by the current renderers, without generation,
                review or the download route.
"""

import argparse
import collections
import copy
import csv
import gzip
import hashlib
import io
import json
import logging
import math
import os
import posixpath
import re
import secrets
import shutil
import socket
import statistics
import subprocess
import sys
import tempfile
import time
import unicodedata
import warnings
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
STYLES = ("modern", "classic", "original")
# Contract written down independently of portal.routes_assignments.
CONTRACT = {("mini", "ai"): (12, 24), ("mini", "sample"): (12, 17),
            ("caseStudy", "ai"): (6, 18), ("caseStudy", "sample"): (6, 11),
            ("seminar", "ai"): (9, 9), ("seminar", "sample"): (9, 9)}
MAX_PHOTOS = 8
SPARSE_TARGET = 85.0
HARD_FLOOR = 76.0
FRAMES = {"modern": (60, 778), "classic": (48, 778), "original": (48, 778)}
MINI_FRONT = ("vision", "certificate", "declaration", "acknowledg", "abstract", "contents")
LIVE = "docs/live-verification-v15"
# Saved live plans used for re-export, newest first where several exist.
SAVED = {
    ("mini", 12): ["run54/h09-resistors", "run53/m03-eoq-type"],
    ("mini", 17): ["run41/truss", "run35/truss"],
    ("mini", 24): ["run42/b22-refrigeration"],
    ("caseStudy", 6): ["run54/h04-osmosis", "run50/b16-overfitting"],
    ("caseStudy", 9): ["run55/h08-nudges", "run48/b13-tunnelling"],
    ("caseStudy", 18): ["run44/b21-newton"],
}
# Sizes at which the synthetic fixture is known to complete. At 24 pages its filler fails the fill gate.
SYNTHETIC_AI = {("caseStudy", 6), ("caseStudy", 9), ("caseStudy", 18), ("mini", 12), ("mini", 17),
                ("seminar", 9)}


def cases():
    out, n = [], 0
    rows = [("ai", "mini", 12, 0), ("ai", "mini", 17, 0), ("ai", "mini", 24, 0),
            ("sample", "mini", 12, 0), ("sample", "mini", 17, 0),
            ("ai", "caseStudy", 6, 0), ("ai", "caseStudy", 9, 0), ("ai", "caseStudy", 18, 0),
            ("sample", "caseStudy", 6, 0), ("sample", "caseStudy", 11, 0)]
    rows += [("sample", "seminar", 9, p) for p in (0, 1, 2, 3, 8)]
    for style in STYLES:
        for mode, kind, pages, photos in rows:
            n += 1
            out.append(dict(id=f"DOC-{n:02d}", mode=mode, kind=kind, pages=pages, photos=photos, style=style))
    return out


def expected_pages(kind, pages, photos=0):
    return 9 + math.ceil(photos / 2) if kind == "seminar" else pages


def body_start(kind, pages):
    return (8 if pages == 12 else 9) if kind == "mini" else 2


# ---------------------------------------------------------------- isolation

BLOCKED = []


def isolate(data_dir, root=ROOT):
    for name in list(os.environ):
        upper = name.upper()
        if "API_KEY" in upper or upper.startswith(("GEMINI", "OPENROUTER", "OPENAI", "SRIT_", "ECAP_")) \
                or upper in ("AI_PROVIDER", "ADMIN_SECRET"):
            del os.environ[name]
    Path(data_dir).mkdir(parents=True, exist_ok=True)
    os.environ.update(PORTAL_DATA_DIR=str(data_dir), PORTAL_DB_PATH=str(Path(data_dir) / "matrix.db"),
                      ENABLE_STUDENT_TOOLS="true", SRIT_ALLOW_PAID_PROVIDERS="0",
                      SRIT_REQUIRE_CAPABLE_MODELS="1", SRIT_ACADEMIC_PIPELINE="1",
                      PORTAL_SESSION_SECRET=secrets.token_hex(32))
    sys.dont_write_bytecode = True
    warnings.filterwarnings("ignore", message=".*httpx.*")
    sys.path.insert(0, str(root))

    def local(address):
        host = address[0] if isinstance(address, tuple) else ""
        return host in ("127.0.0.1", "::1", "localhost")

    connect, connect_ex, resolve = socket.socket.connect, socket.socket.connect_ex, socket.getaddrinfo

    def guard(real):
        def call(self, address):
            if not local(address):
                BLOCKED.append(str(address[0] if isinstance(address, tuple) else address))
                raise OSError("Outbound network access is blocked in the offline matrix.")
            return real(self, address)
        return call

    def lookup(host, *a, **k):
        if host not in ("127.0.0.1", "::1", "localhost", None):
            BLOCKED.append(str(host))
            raise socket.gaierror("Name resolution is blocked in the offline matrix.")
        return resolve(host, *a, **k)

    socket.socket.connect, socket.socket.connect_ex, socket.getaddrinfo = guard(connect), guard(connect_ex), lookup


def blocked():
    """Attempts refused here or by the test suite's own guard, which newer checkouts install on import."""
    guard = sys.modules.get("tests.egress_guard")
    if guard is not None:
        BLOCKED.extend(guard.drain())
    return sorted(set(BLOCKED))


# ---------------------------------------------------------------- text helpers

def squash(text):
    """Letters and digits only, so wrapping, hyphenation and spacing do not matter."""
    return "".join(ch for ch in unicodedata.normalize("NFKC", str(text)).casefold() if ch.isalnum())


def plan_pages(plan, kind, pages):
    start = body_start(kind, pages)
    groups = [(6, plan.get("abstract") or [])] if kind == "mini" else []
    return groups + [(start + i, blocks) for i, (_, _, blocks) in enumerate(plan["body"])]


def all_blocks(plan):
    return list(plan.get("abstract") or []) + [b for _, _, blocks in plan["body"] for b in blocks]


def citations(text):
    found = set()
    for group in re.findall(r"\[(\d+(?:\s*[,–-]\s*\d+)*)\]", str(text)):
        for part in group.split(","):
            ends = [int(x) for x in re.findall(r"\d+", part)]
            found.update(range(ends[0], min(ends[-1], ends[0] + 50) + 1))
    return found


def reference_ids(plan, kind):
    if kind == "mini":
        return {int(n) for b in all_blocks(plan) if b[0] == "ref" for n in re.findall(r"\d+", str(b[1]))[:1]}
    return set(range(1, len(plan.get("refs") or []) + 1))


def check_plan(plan, kind):
    issues = []
    known = reference_ids(plan, kind)
    used = set()
    for b in all_blocks(plan):
        if b[0] == "p":
            used |= citations(b[1])
    if used - known:
        issues.append(f"citations without references: {sorted(used - known)}")
    return issues


def numbers(text):
    return re.findall(r"\d+(?:\.\d+)?", unicodedata.normalize("NFKC", str(text)))


def covered(expected, haystack, size=24):
    """Share of fixed-length chunks of `expected` present in `haystack`."""
    key = squash(expected)
    if not key:
        return 1.0
    chunks = [key[i:i + size] for i in range(0, len(key), size)]
    chunks = [c for c in chunks if len(c) >= 8] or [key]
    return sum(c in haystack for c in chunks) / len(chunks)


# ---------------------------------------------------------------- PDF inspection

def raster_rows(page):
    """Rows (1 px per point) that carry ink inside the text column."""
    import pymupdf
    from PIL import Image

    pix = page.get_pixmap(matrix=pymupdf.Matrix(1, 1), colorspace=pymupdf.csGRAY, alpha=False)
    image = Image.frombytes("L", (pix.width, pix.height), pix.samples)
    column = image.crop((40, 0, pix.width - 40, pix.height))
    width, data = column.width, column.tobytes()
    return [min(data[y * width:(y + 1) * width]) < 245 for y in range(column.height)], image


def inspect_pdf(binary, plan, kind, pages, style, photos=0, fields=None, seed=None, save=None):
    import pymupdf

    issues, flagged, rows = [], [], []
    total = expected_pages(kind, pages, photos)
    if not binary.startswith(b"%PDF-") or not binary.rstrip().endswith(b"%%EOF"):
        return dict(issues=["not a complete PDF"], pages=[], flagged=[])
    start = body_start(kind, pages)
    body = set(range(start, start + len(plan["body"])))
    if len(plan["body"]) != (pages - start + 1 if kind == "mini" else pages - 2):
        issues.append(f"plan has {len(plan['body'])} body pages for a {pages}-page {kind}")
    content = dict(plan_pages(plan, kind, pages))
    top, bottom = FRAMES[style]
    figure = 0
    texts = []
    with pymupdf.open(stream=binary, filetype="pdf") as doc:
        if len(doc) != total:
            issues.append(f"page count {len(doc)} != {total}")
        for index, page in enumerate(doc, 1):
            width, height = page.rect.width, page.rect.height
            if abs(width - 595.3) > 1.5 or abs(height - 841.9) > 1.5:
                issues.append(f"p{index}: not A4")
            # Unclipped extraction also returns text drawn outside the page.
            raw = page.get_text("text", flags=pymupdf.TEXTFLAGS_TEXT & ~pymupdf.TEXT_MEDIABOX_CLIP,
                                clip=pymupdf.INFINITE_RECT())
            texts.append(raw)
            flat = squash(raw)
            if "\ufffd" in raw or "\x00" in raw:
                issues.append(f"p{index}: missing glyph")
            if "{{" in raw:
                issues.append(f"p{index}: unfilled template field")
            ink, image = raster_rows(page)
            if sum(ink) < 10:
                issues.append(f"p{index}: blank raster")

            lines, sizes = [], collections.Counter()
            for block in page.get_text("dict", flags=pymupdf.TEXTFLAGS_DICT & ~pymupdf.TEXT_MEDIABOX_CLIP
                                       & ~pymupdf.TEXT_PRESERVE_IMAGES, clip=pymupdf.INFINITE_RECT())["blocks"]:
                for line in block.get("lines", []):
                    text = "".join(s["text"] for s in line["spans"]).strip()
                    if text:
                        lines.append((pymupdf.Rect(line["bbox"]), text))
                        for s in line["spans"]:
                            sizes[round(s["size"], 1)] += len(s["text"])
            for rect, text in lines:
                if rect.x0 < 20 or rect.x1 > width - 20 or rect.y0 < 12 or rect.y1 > height - 12:
                    issues.append(f"p{index}: text clipped or at page edge: {text[:40]!r}")
                    break
            overlaps = 0
            ordered = sorted(lines, key=lambda item: item[0].y0)
            for i, (a, _) in enumerate(ordered):
                for b, _ in ordered[i + 1:]:
                    if b.y0 >= a.y1:
                        break
                    cut = a & b
                    if not cut.is_empty and cut.height > 0.5 * min(a.height, b.height) \
                            and cut.width > 0.3 * min(a.width, b.width) and cut.width > 4:
                        overlaps += 1
            if overlaps:
                issues.append(f"p{index}: {overlaps} overlapping text lines")

            footer = " ".join(t for r, t in lines if r.y0 > 785)
            if index > 1:
                pattern = rf"\b0*{index}\s*/\s*0*{total}\b" if style == "modern" else rf"(?:^|\s)0*{index}(?:\s|$)"
                if not re.search(pattern, footer):
                    issues.append(f"p{index}: page number missing in footer {footer[-20:]!r}")

            inner = [r for r, _ in lines if top - 6 <= r.y0 and r.y0 <= 785]
            shapes = [d["rect"] for d in page.get_drawings()
                      if d["rect"].width >= 35 and 15 <= d["rect"].height <= 265 and d["rect"].y0 >= top - 6]
            spans = sorted((max(r.y0, top), min(r.y1, bottom)) for r in inner + shapes if r.y0 < bottom)
            row = dict(page=index, body=index in body, words=len(raw.split()), overlaps=overlaps)
            if spans:
                first, last, gap = spans[0][0], spans[0][1], 0.0
                for a, b in spans[1:]:
                    gap = max(gap, a - last)
                    last = max(last, b)
                inked = [y for y in range(top, bottom) if ink[y]]
                row.update(bounds=[round(min(r.x0 for r in inner), 1) if inner else None, round(first, 1),
                                   round(max(r.x1 for r in inner), 1) if inner else None, round(last, 1)],
                           fill=round(100 * (last - first) / (bottom - top), 2), gap=round(gap, 1),
                           rasterFill=round(100 * (inked[-1] - inked[0]) / (bottom - top), 1) if inked else 0.0,
                           font=sizes.most_common(1)[0][0] if sizes else None)
            if index in body:
                if any(r.y1 > bottom + 8 for r in inner):
                    issues.append(f"p{index}: body text below the frame")
                if any(r.x0 < 50 or r.x1 > width - 50 for r in inner):
                    issues.append(f"p{index}: body text outside the margins")
                if row.get("fill", 0) < HARD_FLOOR - 0.5:
                    issues.append(f"p{index}: fill {row.get('fill', 0)}% below the {HARD_FLOOR:.0f}% floor")
                if row.get("fill", 0) < SPARSE_TARGET:
                    flagged.append(dict(page=index, fill=row.get("fill", 0), gap=row.get("gap"),
                                        reason="below 85%"))
                    if save:
                        image.save(f"{save}-p{index:02d}.png")
                elif row["fill"] > 97:
                    flagged.append(dict(page=index, fill=row["fill"], gap=row.get("gap"), reason="dense"))
                name = plan["body"][index - start][0]
                if covered(name, flat) < 0.6:
                    issues.append(f"p{index}: heading {name!r} missing")

            cursor = 0
            for b in content.get(index, []):
                kind_b = b[0]
                if kind_b in ("p", "h"):
                    if covered(b[1], flat) < 0.8:
                        issues.append(f"p{index}: {kind_b} text missing: {str(b[1])[:50]!r}")
                        continue
                    if kind_b == "p":
                        at = flat.find(squash(b[1])[:24], cursor)
                        if at < 0 and squash(b[1])[:24] in flat:
                            issues.append(f"p{index}: paragraph out of reading order")
                        cursor = max(cursor, at)
                        missing = collections.Counter(numbers(b[1])) - collections.Counter(numbers(raw))
                        if missing:
                            issues.append(f"p{index}: numbers missing {sorted(missing)[:5]}")
                elif kind_b == "table":
                    for cells in b[1]:
                        for cell in cells:
                            if covered(cell, flat, 12) < 0.6:
                                issues.append(f"p{index}: table cell missing: {str(cell)[:40]!r}")
                elif kind_b == "code":
                    for code_line in str(b[1]).splitlines():
                        if squash(code_line) and squash(code_line) not in flat:
                            issues.append(f"p{index}: code line missing: {code_line[:40]!r}")
                            break
                elif kind_b == "eq":
                    if collections.Counter(numbers(b[1])) - collections.Counter(numbers(raw)):
                        issues.append(f"p{index}: equation numbers missing: {str(b[1])[:40]!r}")
                elif kind_b == "fig":
                    figure += 1
                    if not re.search(rf"Fig(?:ure)?\.?\s*{figure}\b", raw):
                        issues.append(f"p{index}: caption of figure {figure} missing")
                    if covered(b[2], flat) < 0.8:
                        issues.append(f"p{index}: figure caption text missing")
                elif kind_b == "ref":
                    if covered(b[2], flat) < 0.8:
                        issues.append(f"p{index}: reference {b[1]} missing")
            if kind == "seminar" and 9 <= index < total:
                want = min(2, photos - 2 * (index - 9))
                if len(page.get_image_info()) != want:
                    issues.append(f"p{index}: {len(page.get_image_info())} photos, expected {want}")
            rows.append(row)

    flat_pages = [squash(t) for t in texts]
    if flat_pages:
        if covered(plan["title"], flat_pages[0], 16) < 0.8:
            issues.append("title missing on cover")
        if fields:
            for key in ("student", "roll"):
                if squash(fields[key]) not in flat_pages[0]:
                    issues.append(f"{key} missing on cover")
        if kind == "mini":
            for offset, word in enumerate(MINI_FRONT, 2):
                if len(flat_pages) >= offset and word not in flat_pages[offset - 1]:
                    issues.append(f"p{offset}: expected {word}")
            if fields and len(flat_pages) > 3:
                for key in ("hod", "coordinator"):
                    if squash(fields[key]) not in flat_pages[2]:
                        issues.append(f"{key} missing on certificate")
            if fields and seed and fields.get("branch") in seed["branches"] and len(flat_pages) > 2:
                for entry in (seed["institution"], seed["branches"][fields["branch"]]):
                    for text in [entry["vision"], *entry["mission"].values()]:
                        if squash(text) not in flat_pages[1]:
                            issues.append(f"vision/mission text differs: {text[:40]!r}")
        else:
            if "evaluation" not in flat_pages[-1]:
                issues.append("evaluation is not the last page")
            for i, ref in enumerate(plan.get("refs") or [], 1):
                if covered(re.sub(r"https?://\S+", "", str(ref)), flat_pages[-1], 16) < 0.6:
                    issues.append(f"reference [{i}] missing")
            if fields and kind == "caseStudy" and squash(fields["coordinator"]) not in "".join(flat_pages[:2]):
                issues.append("coordinator missing")
    return dict(issues=issues, pages=rows, flagged=flagged)


# ---------------------------------------------------------------- DOCX inspection

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
M = "{http://schemas.openxmlformats.org/officeDocument/2006/math}"
R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
REL = "{http://schemas.openxmlformats.org/package/2006/relationships}"
CT = "{http://schemas.openxmlformats.org/package/2006/content-types}"


def para_text(p):
    out = []
    for node in p.iter():
        if node.tag in (W + "t", M + "t"):
            out.append(node.text or "")
        elif node.tag == W + "br":
            out.append("\n")
        elif node.tag == W + "tab":
            out.append("\t")
    return "".join(out)


def inspect_docx(binary, plan, kind, pages, style, photos=0, fields=None, seed=None, pdf_text=None):
    from PIL import Image

    issues, facts = [], {}
    try:
        package = zipfile.ZipFile(io.BytesIO(binary))
        if package.testzip() is not None:
            return dict(issues=["corrupt zip member"], facts=facts)
    except zipfile.BadZipFile:
        return dict(issues=["not a zip package"], facts=facts)
    names = set(package.namelist())
    for need in ("[Content_Types].xml", "_rels/.rels", "word/document.xml", "word/styles.xml",
                 "word/_rels/document.xml.rels"):
        if need not in names:
            issues.append(f"missing part {need}")
    if issues:
        return dict(issues=issues, facts=facts)
    xml = {}
    for name in names:
        if name.startswith("/") or ".." in name.split("/"):
            issues.append(f"unsafe member {name}")
        if "vbaProject" in name or name.endswith(".bin"):
            issues.append(f"active content {name}")
        if name.endswith((".xml", ".rels")):
            try:
                xml[name] = ET.fromstring(package.read(name))
            except ET.ParseError:
                issues.append(f"malformed xml {name}")
    if issues:
        return dict(issues=issues, facts=facts)

    types = xml["[Content_Types].xml"]
    defaults = {e.get("Extension", "").lower() for e in types.iter(CT + "Default")}
    overrides = {e.get("PartName", "").lstrip("/") for e in types.iter(CT + "Override")}
    for name in names - {"[Content_Types].xml"}:
        if name not in overrides and name.rsplit(".", 1)[-1].lower() not in defaults:
            issues.append(f"no content type for {name}")

    rels = {}
    for name, root in xml.items():
        if not name.endswith(".rels"):
            continue
        base = posixpath.dirname(posixpath.dirname(name))
        source = posixpath.join(base, posixpath.basename(name)[:-5])
        table = rels.setdefault(source, {})
        for rel in root.iter(REL + "Relationship"):
            rid, target = rel.get("Id"), rel.get("Target", "")
            if rid in table:
                issues.append(f"duplicate relationship {rid} in {name}")
            if rel.get("TargetMode") == "External":
                table[rid] = target
                if not target.startswith("https://") or not rel.get("Type", "").endswith("/hyperlink"):
                    issues.append(f"unexpected external relationship {target[:60]}")
            else:
                resolved = target.lstrip("/") if target.startswith("/") else \
                    posixpath.normpath(posixpath.join(base, target))
                table[rid] = resolved
                if resolved not in names:
                    issues.append(f"dangling relationship {name} -> {target}")
    for name, root in xml.items():
        if name.endswith(".rels"):
            continue
        for node in root.iter():
            for attr, value in node.attrib.items():
                if attr.startswith(R) and value not in rels.get(name, {}):
                    issues.append(f"{name} uses unknown relationship {value}")
    media = [n for n in names if n.startswith("word/media/")]
    for name in media:
        try:
            with Image.open(io.BytesIO(package.read(name))) as im:
                im.load()
        except Exception:
            issues.append(f"unreadable media {name}")

    doc = xml["word/document.xml"]
    body = doc.find(W + "body")
    styles = {s.get(W + "styleId"): s for s in xml["word/styles.xml"].iter(W + "style")}
    used = {s.get(W + "val") for s in doc.iter() if s.tag in (W + "pStyle", W + "tblStyle", W + "rStyle")}
    if used - set(styles):
        issues.append(f"undefined styles {sorted(used - set(styles))}")
    font = styles["Normal"].find(f"{W}rPr/{W}rFonts") if "Normal" in styles else None
    want_font = "Calibri" if style == "modern" else "Times New Roman"
    if font is None or font.get(W + "ascii") != want_font:
        issues.append(f"body font is not {want_font}")

    section = body.find(W + "sectPr")
    size = section.find(W + "pgSz") if section is not None else None
    if size is None or abs(int(size.get(W + "w")) - 11906) > 20 or abs(int(size.get(W + "h")) - 16838) > 20:
        issues.append("section is not A4")
    if not any(f.get(W + "instr", "").strip() == "PAGE" for n, x in xml.items() if "footer" in n
               for f in x.iter(W + "fldSimple")):
        issues.append("no page number field")

    paragraphs = [para_text(p) for p in body.findall(W + "p")]
    headings = [para_text(p) for p in body.findall(W + "p")
                if (s := p.find(f"{W}pPr/{W}pStyle")) is not None and s.get(W + "val") == "Heading1"]
    tables = [[["\n".join(para_text(p) for p in tc.findall(W + "p")) for tc in tr.findall(W + "tc")]
               for tr in tbl.findall(W + "tr")] for tbl in body.findall(W + "tbl")]
    equations = [para_text(e) for e in doc.iter(M + "oMath")]
    drawings = list(doc.iter(W + "drawing"))
    breaks = sum(1 for _ in doc.iter(W + "pageBreakBefore"))
    everything = "\n".join(para_text(p) for p in body.iter(W + "p"))
    flat = squash(everything)

    blocks = all_blocks(plan)
    count = collections.Counter(b[0] for b in blocks)
    if len(equations) != count["eq"]:
        issues.append(f"{len(equations)} equations, expected {count['eq']}")
    if len(drawings) != count["fig"] + 1 + photos:
        issues.append(f"{len(drawings)} images, expected {count['fig'] + 1 + photos}")
    least = len(plan["body"]) - (0 if kind == "mini" else 1) + math.ceil(photos / 2)
    if breaks < least:
        issues.append(f"{breaks} page breaks, expected at least {least}")

    cursor, eq, fig = 0, 0, 0
    for b in blocks:
        t = b[0]
        if t in ("p", "h", "code"):
            try:
                cursor = paragraphs.index(str(b[1]), cursor) + 1
            except ValueError:
                where = "out of order" if str(b[1]) in paragraphs else "missing"
                issues.append(f"{t} {where}: {str(b[1])[:50]!r}")
        elif t == "table":
            if [[str("" if c is None else c) for c in row] for row in b[1]] not in tables:
                issues.append("table missing or changed")
        elif t == "eq":
            if eq < len(equations) and squash(b[1]) != squash(equations[eq]):
                issues.append(f"equation changed: {str(b[1])[:40]!r}")
            eq += 1
        elif t == "fig":
            fig += 1
            if f"Figure {fig}. {b[2]}" not in paragraphs:
                issues.append(f"caption of figure {fig} missing")
        elif t == "ref":
            if not any(p.startswith(f"{b[1]}  {b[2]}") for p in paragraphs):
                issues.append(f"reference {b[1]} missing")
    if kind != "mini":
        for i, ref in enumerate(plan.get("refs") or [], 1):
            if squash(f"[{i}]{ref}") not in flat:
                issues.append(f"reference [{i}] missing")

    order = [squash(h) for h in headings]
    at = 0
    lead = ["visionmission", "certificate", "declaration", "acknowledgement", "abstract", "contents"] \
        if kind == "mini" else []
    for want in lead + [squash(name) for name, _, _ in plan["body"]] + ([] if kind == "mini" else ["evaluation"]):
        hit = next((i for i in range(at, len(order)) if want in order[i]), None)
        if hit is None:
            issues.append(f"heading missing or out of order: {want[:40]}")
            break
        at = hit + 1
    if plan["title"] not in paragraphs:
        issues.append("title missing")
    if fields:
        for key in ("student", "roll") + (("hod", "coordinator") if kind == "mini" else ()):
            if squash(fields[key]) not in flat:
                issues.append(f"{key} missing")
        if kind == "mini" and seed and fields.get("branch") in seed["branches"]:
            cells = {c for t in tables for row in t for c in row}
            for entry in (seed["institution"], seed["branches"][fields["branch"]]):
                for text in [entry["vision"], *entry["mission"].values()]:
                    if text not in cells:
                        issues.append(f"vision/mission text differs: {text[:40]!r}")
    if pdf_text is not None:
        cited = set().union(*[citations(b[1]) for b in blocks if b[0] == "p"] or [set()])
        lost = cited - citations(pdf_text)
        if lost:
            issues.append(f"citations absent from PDF: {sorted(lost)}")
    facts.update(parts=len(names), media=len(media), images=len(drawings), tables=len(tables),
                 equations=len(equations), code=count["code"], headings=len(headings), pageBreaks=breaks,
                 externalLinks=sum(v.startswith("https://") for v in rels.get("word/document.xml", {}).values()))
    return dict(issues=issues, facts=facts)


def office_renderer():
    for name in ("soffice", "libreoffice"):
        if shutil.which(name):
            return shutil.which(name)
    for path in (r"C:\Program Files\LibreOffice\program\soffice.exe",
                 r"C:\Program Files (x86)\LibreOffice\program\soffice.exe",
                 "/Applications/LibreOffice.app/Contents/MacOS/soffice"):
        if Path(path).exists():
            return path
    return None


def office_pages(renderer, path, out):
    import pymupdf

    out.mkdir(parents=True, exist_ok=True)
    subprocess.run([renderer, "--headless", "--convert-to", "pdf", "--outdir", str(out), str(path)],
                   check=True, timeout=180, capture_output=True)
    with pymupdf.open(out / (path.stem + ".pdf")) as doc:
        return len(doc)


# ---------------------------------------------------------------- workflow drivers

FORM = {
    "contentSource": "sample", "inputMode": "topic", "topicInput": "Trigonometry", "branchCode": "CAD",
    "academicYear": "2026-2027", "studentName": "Example Student", "rollNumber": "TEST01",
    "guideName": "Dr. G. Rao", "guideDesignation": "Assistant Professor", "hodName": "Dr. L. Kumar",
    "coordinatorName": "Dr. K. Coordinator", "assessmentLabel": "CAA", "place": "Ananthapuramu", "date": "",
    "courseTitle": "Engineering Mathematics", "courseCode": "MATH101", "courseType": "Theory",
    "classLine": "II B.Tech, Semester I", "regulation": "SRIT R23", "presentationDate": "2026-12-25",
    "durationValue": "20", "duration": "20 minutes", "mode": "Offline", "sdgs": ["9"],
}
API = "/api/tools/assignments/drafts"


def photo(i):
    from PIL import Image, ImageDraw

    im = Image.new("RGB", (640, 420) if i % 2 else (420, 560), (40 + 20 * i, 90, 150))
    ImageDraw.Draw(im).rectangle((60, 60, 300, 300), fill=(230, 200 - 15 * i, 80))
    out = io.BytesIO()
    im.save(out, "JPEG", quality=85)
    return out.getvalue()


def draft(client, kind, pages, **extra):
    did = client.post(API, json={"reportType": kind}).json()["id"]
    base = f"{API}/{did}"
    r = client.put(base, json={**FORM, "totalPages": pages, **extra})
    if r.status_code != 200:
        raise RuntimeError(f"draft rejected: {r.status_code} {r.text[:200]}")
    return did, base


def upload(client, base, n):
    for i in range(n):
        r = client.post(base + "/files", files={"file": (f"p{i}.jpg", photo(i), "image/jpeg")})
        if r.status_code != 200:
            raise RuntimeError(f"upload rejected: {r.status_code}")


def render_fields(did):
    from portal import routes_assignments as routes
    from portal.db import db_session

    with db_session() as conn:
        owner = conn.execute("SELECT owner_id FROM assignment_drafts WHERE id=?", (did,)).fetchone()[0]
    return routes._prepare_render_input(routes._load_owned_draft(did, owner), None)


def download(client, data, styles):
    files, issues = {}, []
    for style in styles:
        v = data["variants"][style]
        pdf, inline, word = client.get(v["downloadUrl"]), client.get(v["openUrl"]), client.get(v["docxUrl"])
        if pdf.status_code != 200 or word.status_code != 200:
            issues.append(f"{style}: download status pdf={pdf.status_code} docx={word.status_code}")
            continue
        if pdf.content != inline.content:
            issues.append(f"{style}: preview and download differ")
        if "attachment" not in pdf.headers.get("content-disposition", "") or \
                pdf.headers.get("x-srit-style") != style or word.headers.get("x-srit-style") != style:
            issues.append(f"{style}: wrong download headers")
        if data["renderId"] not in v["docxUrl"] or data["renderId"] not in v["downloadUrl"]:
            issues.append(f"{style}: downloads name different renders")
        files[style] = (pdf.content, word.content)
    return files, issues


def run_sample(client, kind, pages, photos, styles=STYLES, **extra):
    did, base = draft(client, kind, pages, **extra)
    upload(client, base, photos)
    began = time.perf_counter()
    r = client.post(base + "/render-pdf", json={"action": "generate", "style": "modern", "includeAll": True})
    took = time.perf_counter() - began
    if r.status_code != 200:
        raise RuntimeError(f"HTTP {r.status_code}: {r.text[:300]}")
    data = r.json()
    files, issues = download(client, data, styles)
    return dict(plan=data["reportPlan"], files=files, issues=issues, fields=render_fields(did),
                seconds=took, evidence="sample", calls=0)


def run_synthetic(client, kind, pages, photos=0, styles=STYLES):
    """Drive the existing V15 integration fixture and keep its exports."""
    import pytest
    from tests import test_v15_integration as fixture

    seen = {"calls": 0}
    create = fixture._create_and_fill

    class Capture:
        def __getattr__(self, name):
            return getattr(client, name)

        def post(self, url, **kwargs):
            r = client.post(url, **kwargs)
            if str(url).endswith("/render-pdf") and r.status_code == 200:
                seen["data"] = r.json()
            return r

    def with_photos(c, k, **kw):
        did = create(client, k, **kw)
        seen["did"] = did
        upload(client, f"{API}/{did}", photos)
        return did

    from portal.pdf_engine import planner

    class Counting(pytest.MonkeyPatch):
        def setattr(self, target, name, value=None, *a, **k):
            if target is planner and name == "provider_call":
                inner = value

                async def counted(*args, **kwargs):
                    seen["calls"] += 1
                    return await inner(*args, **kwargs)
                value = counted
            return super().setattr(target, name, value, *a, **k)

    patcher = Counting()
    began = time.perf_counter()
    try:
        patcher.setattr(fixture, "_create_and_fill", with_photos)
        try:
            run = getattr(fixture, "run_default_pipeline", None)
            extra = ()
            if run is None:  # Older checkouts keep the body inside the test function.
                import inspect
                run = fixture.test_default_pipeline_plans_reviews_and_renders
                if "request" in inspect.signature(run).parameters:
                    extra = (None,)  # Only the "expanded" variant uses it.
            run(Capture(), patcher, kind, pages, "", *extra)
        except AssertionError:
            # The fixture expects no exhibit pages; its earlier assertions still apply.
            if not (photos and "data" in seen):
                raise
    finally:
        patcher.undo()
    took = time.perf_counter() - began
    data = seen["data"]
    files, issues = download(client, data, styles)
    return dict(plan=data["reportPlan"], files=files, issues=issues, fields=render_fields(seen["did"]),
                seconds=took, evidence="synthetic-ai", calls=seen["calls"],
                review=data["qa"]["academicReview"].get("status"))


def load_saved(root, kind, pages, seed):
    from portal import routes_assignments as routes

    errors = []
    for name in SAVED.get((kind, pages), []):
        path = Path(root) / LIVE / f"{name}-response.json.gz"
        if not path.exists():
            errors.append(f"{name}: absent")
            continue
        with gzip.open(path, "rt", encoding="utf-8") as f:
            saved = json.load(f)["response"]
        try:
            d = routes._prepare_render_input(
                {"reportType": kind, "pinnedTemplate": seed, "draft": saved["draft"], "files": []}, "modern")
        except Exception as exc:
            errors.append(f"{name}: {exc}")
            continue
        return name, d, saved["reportPlan"]
    raise LookupError("; ".join(errors) or "no saved plan")


def reexport(d, plan, seed, styles):
    from portal import report_docx
    from portal.pdf_engine import report

    files = {}
    for style in styles:
        pdf = report.render({**d, "style": style}, copy.deepcopy(plan), template=seed)
        files[style] = (pdf, report_docx.build(d, copy.deepcopy(plan), seed, style))
    return files


def with_claim_map(d, plan, files):
    """Attach a claim map to a saved plan and stamp its exports as production does."""
    from portal.pdf_engine import claim_export, paired_export
    from scripts.check_claim_map_corpus import mapped

    if not isinstance(plan.get("evidenceContract"), dict):
        return plan, files
    plan = mapped(d, plan)
    pdfs = paired_export.stamp_pdfs(plan, {s: f[0] for s, f in files.items()})
    text = claim_export.manifest(plan["independentReview"]["claimMap"])
    return plan, {s: (pdfs[s], claim_export.stamp_docx(f[1], text)) for s, f in files.items()}


def claim_map_issues(run, pdf, word):
    """Strict replays must carry the map production stamped; other AI runs need one under the policy."""
    from portal.pdf_engine import claim_export_check, reliability

    if run["evidence"] == "sample":
        return []
    strict = run["evidence"] == "strict-replay"
    try:
        mapping = claim_export_check.approved_map(run["plan"])
    except ValueError as exc:
        return [f"claim map: {exc}"]
    if mapping is None:
        return ["claim map: missing"] if strict or reliability.for_plan(run["plan"]) else []
    if strict and not mapping["claims"]:
        return ["claim map: empty"]
    return [f"claim map: {i}" for i in claim_export_check.check(pdf, "pdf", mapping)
            + claim_export_check.check(word, "docx", mapping)]


def claim_map_facts(run):
    if run["evidence"] != "strict-replay":
        return {}
    held = (run["plan"].get("independentReview") or {}).get("claimMap") or {}
    return dict(claimMap=dict(digest=held.get("digest"), claims=len(held.get("claims") or {}),
                              dependencies=len(held.get("dependencies") or {})))


# ---------------------------------------------------------------- contract and extras

def check_contract(client):
    from portal import routes_assignments as routes

    issues, checked = [], 0
    cfg = client.get("/api/tools/assignments/config").json()
    if set(cfg["styles"]) != set(STYLES):
        issues.append(f"styles differ: {sorted(cfg['styles'])}")
    for (kind, source), (lo, hi) in CONTRACT.items():
        if tuple(routes._page_limits(kind, source)) != (lo, hi):
            issues.append(f"backend limits differ for {kind}/{source}")
        shown = cfg["pageRanges"][kind]
        pair = (shown.get("fixed"), shown.get("fixed")) if kind == "seminar" else \
            (shown["min"], shown["max"]) if source == "ai" else (shown["exampleMin"], shown["exampleMax"])
        if pair != (lo, hi):
            issues.append(f"config limits differ for {kind}/{source}: {pair}")
        did, base = draft(client, kind, lo, contentSource=source)
        for n in range(lo - 1, hi + 2):
            r = client.put(base, json={"totalPages": n})
            checked += 1
            inside = lo <= n <= hi
            if r.status_code == 200:
                try:
                    accepted = render_fields(did)["pages"] == n
                except ValueError:
                    accepted = False
            else:
                accepted = False
            if kind == "seminar":
                if r.status_code == 200 and render_fields(did)["pages"] != 9:
                    issues.append("seminar page count is not fixed at 9")
            elif accepted != inside:
                issues.append(f"{kind}/{source} {n} pages accepted={accepted}")
    js = (ROOT / "static/tools/assignments.js").read_text(encoding="utf-8")
    if "isMini ? (isSample ? 17 : 24) : (isSample ? 11 : 18)" not in js or "isMini ? 12 : 6" not in js:
        issues.append("browser page limits not recognised; recheck assignments.js")
    did, base = draft(client, "seminar", 9)
    bad = client.post(base + "/files", files={"file": ("x.jpg", b"not an image", "image/jpeg")})
    if bad.status_code != 400:
        issues.append(f"invalid photo status {bad.status_code}")
    upload(client, base, MAX_PHOTOS)
    extra = client.post(base + "/files", files={"file": ("x.jpg", photo(1), "image/jpeg")})
    if extra.status_code != 400:
        issues.append(f"ninth photo status {extra.status_code}")
    if client.put(base, json={"pdfStyle": "vintage"}).status_code < 400:
        issues.append("unknown style accepted")
    return dict(issues=issues, checkedInputs=checked,
                limits={f"{k}/{s}": v for (k, s), v in CONTRACT.items()},
                workedExamples={k: v[1] for k, v in cfg["workedExamples"].items()})


def inspect_pair(run, kind, pages, photos, style, seed, out, label, renderer=None):
    import pymupdf

    pdf, word = run["files"][style]
    (out / "reports").mkdir(parents=True, exist_ok=True)
    (out / "flagged").mkdir(exist_ok=True)
    stem = out / "reports" / label
    stem.with_suffix(".pdf").write_bytes(pdf)
    stem.with_suffix(".docx").write_bytes(word)
    p = inspect_pdf(pdf, run["plan"], kind, pages, style, photos, run["fields"], seed,
                    save=str(out / "flagged" / label))
    with pymupdf.open(stream=pdf, filetype="pdf") as doc:
        text = "\n".join(page.get_text() for page in doc)
    w = inspect_docx(word, run["plan"], kind, pages, style, photos, run["fields"], seed, text)
    if renderer:
        try:
            w["facts"]["officePages"] = office_pages(renderer, stem.with_suffix(".docx"), out / "office")
        except Exception as exc:
            w["facts"]["officeError"] = type(exc).__name__
    fills = [r["fill"] for r in p["pages"] if r["body"] and "fill" in r]
    return dict(evidence=run["evidence"], source=run.get("source"), pages=len(p["pages"]),
                issues=check_plan(run["plan"], kind) + [i for i in run["issues"] if i.startswith(style)]
                + ["pdf: " + i for i in p["issues"]] + ["docx: " + i for i in w["issues"]]
                + claim_map_issues(run, pdf, word), **claim_map_facts(run),
                minFill=min(fills, default=None), flagged=p["flagged"], docx=w["facts"], pageMetrics=p["pages"],
                seconds=round(run["seconds"], 2), syntheticCalls=run["calls"],
                pdfSha256=hashlib.sha256(pdf).hexdigest())


def verdict(case, runs):
    if not runs:
        return "NOT_RUN"
    known = (case["kind"], case["pages"]) in SYNTHETIC_AI
    if any(r.get("error") and r["evidence"] == "strict-replay" for r in runs):
        return "FAILED"
    if any(r.get("error") and (r["evidence"] == "sample" or (known and r["evidence"] == "synthetic-ai"))
           for r in runs):
        return "FAILED"
    done = [r for r in runs if not r.get("error")]
    if not done:
        return "NOT_RUN"
    if any(r["issues"] for r in done):
        return "FAILED"
    strict = [r for r in done if r["evidence"] == "strict-replay"]
    if strict:
        return "VERIFIED_OFFLINE" if all((r.get("minFill") or 0) >= SPARSE_TARGET for r in strict) else "FAILED"
    # Synthetic reviewers and re-exported plans cannot certify the AI path.
    return "VERIFIED_OFFLINE" if case["mode"] == "sample" else "INCONCLUSIVE"


def extras(client, seed, out):
    """Interior counts, the 12/13-page discontinuity, every branch and input modes."""
    results = {}

    def attempt(label, kind, pages, styles=("modern",), expect_title=None, **extra):
        try:
            run = run_sample(client, kind, pages, 0, styles, **extra)
            found = []
            if expect_title and run["plan"]["title"] != expect_title:
                found.append("exact title changed")
            for style in styles:
                if style in run["files"]:
                    found += [f"{style} {i}" for i in inspect_pair(run, kind, pages, 0, style, seed, out,
                                                                   f"{label}-{style}")["issues"]]
                else:
                    found.append(f"{style} download failed")
            results[label] = dict(ok=not found, issues=found[:10])
        except Exception as exc:
            results[label] = dict(ok=False, issues=[str(exc)[:300]])
        print(label, "ok" if results[label]["ok"] else results[label]["issues"][:3], flush=True)

    for kind, pages in (("mini", 13), ("mini", 15), ("caseStudy", 8), ("caseStudy", 9)):
        attempt(f"interior-{kind}-{pages}", kind, pages, STYLES)
    for code in seed["branches"]:
        attempt(f"branch-{code}", "mini", 12, STYLES, branchCode=code)
    attempt("branch-custom", "mini", 12, STYLES, branchCode="CUSTOM", customBranch="Information Technology",
            customVision="To lead teaching in applied information technology.",
            customMission="DM1: Teach sound foundations.\nDM2: Encourage ethical practice.")
    title = "Trigonometry for Tower Height Measurement"
    attempt("mode-title", "caseStudy", 9, expect_title=title, inputMode="title", title=title, topicInput=title)
    long_title = ("Trigonometry and the Determination of Inaccessible Tower Heights Using Horizontal "
                  "Baselines and Angles of Elevation")
    attempt("long-title", "mini", 13, STYLES, expect_title=long_title, inputMode="title", title=long_title,
            topicInput=long_title)
    attempt("repeated-names", "mini", 12, STYLES, guideName="Dr. R. Kumar", coordinatorName="Dr. R. Kumar",
            hodName="Dr. R. Kumar")
    attempt("accented-name", "caseStudy", 6, STYLES, studentName="Zoë Łukasz Müller")
    attempt("no-optional-refs", "caseStudy", 6, references=[], notes="")
    return results


def matrix(args):
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    chosen = [c for c in cases() if not args.cases or c["id"] in args.cases.split(",")]
    seed = json.loads((ROOT / "data/SRIT_Template_Seed.json").read_text(encoding="utf-8"))
    renderer = office_renderer()
    began = time.perf_counter()
    report = dict(officeRenderer=renderer or "none found; DOCX visual parity and pagination unverified",
                  cases={})
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        isolate(tmp)
        from fastapi.testclient import TestClient
        from main import app

        logging.disable(logging.INFO)
        with TestClient(app, base_url="http://localhost:8000") as client:
            report["contract"] = check_contract(client)
            print("contract", report["contract"]["issues"] or "ok", flush=True)
            groups = collections.OrderedDict()
            for c in chosen:
                groups.setdefault((c["mode"], c["kind"], c["pages"], c["photos"]), []).append(c)
            for (mode, kind, pages, photos), members in groups.items():
                styles = [c["style"] for c in members]
                runs = []

                def attempt(evidence, fn):
                    try:
                        runs.append(fn())
                    except (Exception, AssertionError) as exc:
                        runs.append(dict(evidence=evidence, error=f"{type(exc).__name__}: {str(exc)[:300]}"))

                if mode == "sample":
                    attempt("sample", lambda: run_sample(client, kind, pages, photos, styles))
                # Photo exhibits do not depend on the generated body, so two seminar sizes suffice.
                if not args.skip_ai and (mode == "ai" or (kind == "seminar" and photos in (0, 3))):
                    if (kind, pages) in SYNTHETIC_AI or args.try_all_ai:
                        attempt("synthetic-ai", lambda: run_synthetic(client, kind, pages, photos, styles))
                if mode == "ai" and not args.skip_ai:
                    from scripts import replay_content_sizes, replay_sizes

                    sized = replay_content_sizes.name_for(kind, pages)
                    if sized:
                        attempt("strict-replay", lambda: replay_sizes.matrix_run(client, sized, styles))
                if mode == "ai":
                    def saved():
                        name, d, plan = load_saved(ROOT, kind, pages, seed)
                        t = time.perf_counter()
                        plan, files = with_claim_map(d, plan, reexport(d, plan, seed, styles))
                        return dict(plan=plan, files=files, issues=[], fields=d, seconds=time.perf_counter() - t,
                                    evidence="reexport", source=name, calls=0)
                    attempt("reexport", saved)
                for c in members:
                    done = []
                    for run in runs:
                        if run.get("error"):
                            done.append(run)
                        elif c["style"] not in run["files"]:
                            done.append(dict(evidence=run["evidence"], issues=run["issues"], flagged=[]))
                        else:
                            done.append(inspect_pair(run, kind, pages, photos, c["style"], seed, out,
                                                     f"{c['id']}-{run['evidence']}", renderer))
                    status = verdict(c, done)
                    report["cases"][c["id"]] = dict(c, expectedPages=expected_pages(kind, pages, photos),
                                                    status=status, runs=done)
                    print(c["id"], mode, kind, pages, photos, c["style"], status,
                          [(r["evidence"], r.get("error") or r["issues"][:3]) for r in done
                           if r.get("error") or r["issues"]], flush=True)
            if not args.quick and not args.cases:
                report["extras"] = extras(client, seed, out)
    report["blockedNetwork"] = blocked()
    report["seconds"] = round(time.perf_counter() - began, 1)
    report["totals"] = dict(collections.Counter(c["status"] for c in report["cases"].values()))
    (out / "matrix.json").write_text(json.dumps(report, indent=1, ensure_ascii=False), encoding="utf-8")
    print(report["totals"], f"{report['seconds']}s", "blocked:", report["blockedNetwork"])
    failed = report["contract"]["issues"] or report["totals"].get("FAILED") or \
        any(not e["ok"] for e in report.get("extras", {}).values())
    return 1 if failed else 0


# ---------------------------------------------------------------- sparse page recount

def recount(verify_dir, root=ROOT):
    """Compare body pages below 85% in a verify_assignment_pdfs run with the recorded dispositions."""
    metrics = json.loads((Path(verify_dir) / "metrics.json").read_text(encoding="utf-8"))
    with open(Path(root) / LIVE / "accelerated/sparse-pages.csv", encoding="utf-8", newline="") as f:
        recorded = {(r["artifact"], int(r["page"])): r for r in csv.DictReader(f)}
    buckets, current, measured = collections.Counter(), {}, {}
    for name, qa in metrics.items():
        for row in qa["page_metrics"]:
            if not row["body"]:
                buckets["non-body"] += 1
                continue
            fill = row["vertical_fill_pct"]
            measured[(name, row["page"])] = fill
            buckets["<85" if fill < 85 else "85-88" if fill < 88 else "88-95" if fill <= 95 else ">95"] += 1
            if fill < 85:
                current[(name, row["page"])] = row
    rows = []
    for key in sorted(set(current) | set(recorded)):
        old, now = recorded.get(key), current.get(key)
        fill = measured.get(key)
        if now and old:
            same = abs(fill - float(old["fill_after_figure_fix_pct"])) < 0.05
            ok = fill >= HARD_FLOOR and now["band_coverage_pct"] >= 45 and now["largest_internal_gap_pt"] <= 100
            state = ("retained" if same else "changed") if ok and old["status"].startswith("accepted") \
                else "unjustified"
        elif now:
            state = "new"
        else:
            state = "resolved" if fill is not None else "absent"
        rows.append(dict(artifact=key[0], page=key[1], state=state, fill=fill,
                         recorded=float(old["fill_after_figure_fix_pct"]) if old else None,
                         bands=now and now["band_coverage_pct"], gap=now and now["largest_internal_gap_pt"],
                         cause=old["cause"] if old else ""))
    return dict(artifacts=len(metrics), pages=sum(buckets.values()), buckets=dict(buckets),
                below85=len(current), states=dict(collections.Counter(r["state"] for r in rows)), rows=rows)


# ---------------------------------------------------------------- benchmark

def bench(args):
    """Time identical offline work in one checkout. Run once per checkout and compare."""
    root = Path(args.bench).resolve()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    result = dict(root=root.name, cases={})
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        isolate(tmp, root)
        import tracemalloc
        from fastapi.testclient import TestClient
        from main import app
        from portal import report_docx
        from portal.pdf_engine import report, worked_examples
        from portal.pdf_engine.quality_gate import audit_pdf_bytes

        logging.disable(logging.INFO)
        seed = json.loads((root / "data/SRIT_Template_Seed.json").read_text(encoding="utf-8"))

        def timed(label, fn):
            wall, cpu = [], []
            for _ in range(args.repeat):
                w, c = time.perf_counter(), time.process_time()
                fn()
                wall.append(round(time.perf_counter() - w, 3))
                cpu.append(round(time.process_time() - c, 3))
            tracemalloc.start()
            fn()
            peak = tracemalloc.get_traced_memory()[1]
            tracemalloc.stop()
            result["cases"][label] = dict(wall=wall, cpu=cpu, medianWall=statistics.median(wall),
                                          peakPythonMiB=round(peak / 2**20, 1))
            print(label, result["cases"][label], flush=True)

        with TestClient(app, base_url="http://localhost:8000") as client:
            run_sample(client, "caseStudy", 6, 0, ("modern",))  # warm imports and fonts
            for kind, pages in (("caseStudy", 9), ("mini", 17), ("mini", 24)):
                extra = {"topicInput": worked_examples.TOPICS[kind][0]} if pages == 24 else {}
                timed(f"http-sample-{pages}", lambda: run_sample(client, kind, pages, 0, ("modern",), **extra))
                name, d, plan = load_saved(root, kind, pages, seed)

                def offline():
                    pdf = report.render(d, copy.deepcopy(plan), template=seed)
                    audit_pdf_bytes(pdf, expected_pages=pages, kind=kind, style="modern", plan=plan,
                                    photo_pages=0, strict_fill=True)
                    report_docx.build(d, copy.deepcopy(plan), seed, "modern")
                timed(f"reexport-{pages}", offline)
            timed("synthetic-ai-6", lambda: run_synthetic(client, "caseStudy", 6, 0, ("modern",)))
    result["blockedNetwork"] = blocked()
    (out / f"bench-{root.name}.json").write_text(json.dumps(result, indent=1), encoding="utf-8")
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("out", type=Path)
    parser.add_argument("--cases", help="comma-separated DOC ids")
    parser.add_argument("--quick", action="store_true", help="skip interior, branch and mode extras")
    parser.add_argument("--skip-ai", action="store_true", help="skip the synthetic AI fixture")
    parser.add_argument("--try-all-ai", action="store_true",
                        help="also try the synthetic fixture at sizes it was not written for")
    parser.add_argument("--recount", type=Path, metavar="VERIFY_DIR")
    parser.add_argument("--bench", type=Path, metavar="REPO_ROOT")
    parser.add_argument("--repeat", type=int, default=3)
    args = parser.parse_args(argv)
    if args.recount:
        args.out.mkdir(parents=True, exist_ok=True)
        data = recount(args.recount)
        (args.out / "recount.json").write_text(json.dumps(data, indent=1), encoding="utf-8")
        print({k: v for k, v in data.items() if k != "rows"})
        return 1 if any(data["states"].get(s) for s in ("new", "unjustified", "absent")) else 0
    if args.bench:
        return bench(args)
    return matrix(args)


if __name__ == "__main__":
    raise SystemExit(main())
