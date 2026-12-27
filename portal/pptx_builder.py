"""Shared 16:9 presentation layout, native PowerPoint export, and export validation."""

from __future__ import annotations

import base64
import copy
import io
import math
import re
import zipfile
from functools import lru_cache
from pathlib import Path
from typing import Any

from lxml import etree
from PIL import Image, ImageFont
from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE, XL_LABEL_POSITION, XL_LEGEND_POSITION, XL_MARKER_STYLE
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, MSO_AUTO_SIZE, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Inches, Pt

from portal.ppt_content import (
    SlideContentError, chart_caption, image_bytes, normalize_slide, text,
)

_PALETTES = {
    "cobalt": ("F8F9FC", "0F2242", "1857C0", "0D7A5F", "141D2E", "526075", "FFFFFF", "D8E0EC", "EAF1FC"),
    "slate": ("FAF8F5", "1B222C", "234E70", "B45309", "181F29", "5A6472", "FFFFFF", "DFDBD2", "EEEFEB"),
    "emerald": ("F7FAF8", "0D2D26", "0F6B54", "1D4ED8", "11221E", "4E635D", "FFFFFF", "D3E3DC", "E8F5F0"),
    "plum": ("FBF8FC", "321C42", "713A91", "A04452", "281D30", "62566B", "FFFFFF", "E4D8EB", "F2EAF6"),
    "midnight": ("101827", "080F1C", "8CBBFF", "6ED6B5", "F1F5FB", "B4C1D3", "1B283B", "35465E", "22344D"),
}
THEMES: dict[str, dict[str, RGBColor]] = {}
for _name, _colors in _PALETTES.items():
    THEMES[_name] = {
        key: RGBColor.from_string(value)
        for key, value in zip(
            ("bg", "dark_bg", "primary", "accent", "ink", "muted", "card", "border", "soft"), _colors
        )
    }
    THEMES[_name]["white"] = RGBColor.from_string("FFFFFF")

SLIDE_W_IN = 13.333
SLIDE_H_IN = 7.5
FONT = "Calibri"


@lru_cache(maxsize=256)
def _font(size: float, bold: bool = False):
    candidates = (
        ["C:/Windows/Fonts/calibrib.ttf", "/usr/share/fonts/truetype/crosextra/Carlito-Bold.ttf",
         "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
         "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"]
        if bold else
        ["C:/Windows/Fonts/calibri.ttf", "/usr/share/fonts/truetype/crosextra/Carlito-Regular.ttf",
         "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
         "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"]
    )
    for path in candidates:
        if Path(path).exists():
            return ImageFont.truetype(path, size=max(1, round(size * 4)))
    return ImageFont.load_default(size=max(1, round(size * 4)))


def _width(s: str, size: float, bold: bool = False) -> float:
    width = _font(size, bold).getlength(s) / 4
    # Wide scripts and fallback glyphs need conservative measurement.
    extra = sum(size * .35 for c in s if ord(c) > 0x2E80)
    return width + extra


def wrap_text(value: str, width: float, size: float, bold: bool = False) -> list[str]:
    available = max(1.0, width * 72 * .94)
    lines: list[str] = []
    for paragraph in str(value).split("\n"):
        current = ""
        for word in paragraph.split():
            candidate = f"{current} {word}" if current else word
            if _width(candidate, size, bold) <= available:
                current = candidate
                continue
            if current:
                lines.append(current)
                current = ""
            if _width(word, size, bold) <= available:
                current = word
            else:
                for char in word:
                    if current and _width(current + char, size, bold) > available:
                        lines.append(current)
                        current = ""
                    current += char
        lines.append(current)
    return lines or [""]


def _measure(paragraphs: list[dict[str, Any]], width: float) -> tuple[float, list[list[str]]]:
    height = 0.0
    all_lines = []
    for i, p in enumerate(paragraphs):
        indent = .28 if p.get("bullet") else 0
        lines = wrap_text(p["text"], width - indent, p["size"], p.get("bold", False))
        all_lines.append(lines)
        height += len(lines) * p["size"] * 1.2
        if i < len(paragraphs) - 1:
            height += p.get("after", 0)
    return height / 72, all_lines


def _p(value: str, size: float, color: str, bold: bool = False, align: str = "left",
       after: float = 0, bullet: bool = False) -> dict[str, Any]:
    return {"text": value, "size": size, "color": color, "bold": bold,
            "align": align, "after": after, "bullet": bullet}


def fit_picture(image_width: float, image_height: float, x: float, y: float,
                width: float, height: float) -> tuple[float, float, float, float]:
    if min(image_width, image_height, width, height) <= 0:
        raise SlideContentError("Image dimensions must be positive.")
    scale = min(width / image_width, height / image_height)
    w, h = image_width * scale, image_height * scale
    return x + (width - w) / 2, y + (height - h) / 2, w, h


class _Scene:
    def __init__(self, background: str):
        self.background = background
        self.elements: list[dict[str, Any]] = []

    def rect(self, x, y, w, h, fill, line=None, shape="rect", role="decoration"):
        e = dict(kind="shape", x=x, y=y, w=w, h=h, fill=fill, line=line, shape=shape, role=role)
        self.elements.append(e)
        return e

    def text(self, x, y, w, h, paragraphs, *, role="body", anchor="top", minimum=None):
        paragraphs = [dict(p) for p in paragraphs if p["text"]]
        if not paragraphs:
            return None
        if w <= 0 or h <= 0:
            raise SlideContentError(f"Not enough space for {role}.")
        original = copy.deepcopy(paragraphs)
        for step in range(41):
            factor = 1 - step * .025
            candidate = copy.deepcopy(original)
            stopped = False
            for p, o in zip(candidate, original):
                floor = min(o["size"], minimum if minimum is not None else o["size"])
                size = max(floor, round(o["size"] * factor * 2) / 2)
                p["size"] = size
                p["after"] = round(o.get("after", 0) * max(factor, .5), 2)
                if size <= floor:
                    stopped = True
            needed, lines = _measure(candidate, w)
            if needed <= h + .001:
                for p, ls in zip(candidate, lines):
                    p["lines"] = ls
                e = dict(kind="text", x=x, y=y, w=w, h=h, paragraphs=candidate,
                         role=role, anchor=anchor)
                self.elements.append(e)
                return e
            if stopped and all(p["size"] <= min(o["size"], minimum or o["size"])
                               for p, o in zip(candidate, original)):
                break
        raise SlideContentError(
            f"The {role} does not fit on the slide. Shorten this content or move details into speaker notes."
        )

    def line(self, x1, y1, x2, y2, color, arrow=True, width=1.5):
        self.elements.append(dict(kind="line", x=min(x1, x2), y=min(y1, y2),
                                  w=abs(x2 - x1), h=abs(y2 - y1),
                                  x1=x1, y1=y1, x2=x2, y2=y2,
                                  color=color, arrow=arrow, width=width, role="connector"))


def _bullets(values, size, color, after=12):
    return [_p(v, size, color, after=after, bullet=True) for v in values]


def _notes(s: dict[str, Any]) -> str:
    notes = s.get("speakerNotes") or ""
    additions = []
    for i, c in enumerate(s.get("citations") or [], 1):
        additions.append(f"[{i}] {c['title']}" + (f" — {c['url']}" if c.get("url") else ""))
    if s.get("layout") == "chart" and s.get("chart"):
        additions.append(chart_caption(s["chart"]))
    if additions:
        notes = (notes + "\n\n" if notes else "") + "\n".join(additions)
    return notes


def _prepare_slide(raw: Any, index: int) -> dict[str, Any]:
    try:
        if not isinstance(raw, dict):
            raise SlideContentError("Slide must be an object.")
        data = copy.deepcopy(raw)
        if not data.get("layout"):
            data["layout"] = "title" if index == 0 else "content"
        # Legacy decks stored two-column headings as optional fields.
        return normalize_slide(data, generated=False)
    except SlideContentError as exc:
        raise SlideContentError(f"Slide {index + 1}: {exc}") from exc


def _diagram_geometry(d: dict[str, Any], x: float, y: float, w: float, h: float):
    nodes = d["nodes"]
    n = len(nodes)
    kind = d["type"]
    boxes: list[tuple[float, float, float, float]] = []
    ids = [nd["id"] for nd in nodes]

    if kind == "cycle" and n >= 3:
        bw = min(2.65, w * (.30 if n <= 4 else .27))
        bh = min(1.25, h * .29)
        cx, cy = x + w / 2, y + h / 2
        rx, ry = (w - bw) / 2, (h - bh) / 2
        for i in range(n):
            angle = -math.pi / 2 + 2 * math.pi * i / n
            boxes.append((cx + rx * math.cos(angle) - bw / 2,
                          cy + ry * math.sin(angle) - bh / 2, bw, bh))
    elif kind == "hierarchy":
        levels: list[list[int]] = []
        if d.get("edges"):
            incoming = {e["to"] for e in d["edges"]}
            roots = [i for i, nid in enumerate(ids) if nid not in incoming] or [0]
            seen = set(roots)
            levels = [roots]
            while True:
                nxt = []
                for parent in levels[-1]:
                    for e in d["edges"]:
                        if e["from"] == ids[parent]:
                            child = ids.index(e["to"])
                            if child not in seen:
                                seen.add(child)
                                nxt.append(child)
                if not nxt:
                    break
                levels.append(nxt)
            remaining = [i for i in range(n) if i not in seen]
            if remaining:
                levels.append(remaining)
        else:
            levels = [[0]]
            children = list(range(1, n))
            per = 4 if w >= 8 else 2
            for start in range(0, len(children), per):
                levels.append(children[start:start + per])
        gap_y = .48
        bh = min(1.35, (h - gap_y * (len(levels) - 1)) / len(levels))
        total_h = len(levels) * bh + (len(levels) - 1) * gap_y
        boxes = [(0, 0, 0, 0)] * n
        for r, level in enumerate(levels):
            gap = .3
            bw = min(3.2, (w - gap * (len(level) - 1)) / len(level))
            start_x = x + (w - (len(level) * bw + (len(level) - 1) * gap)) / 2
            for c, i in enumerate(level):
                boxes[i] = (start_x + c * (bw + gap), y + (h - total_h) / 2 + r * (bh + gap_y), bw, bh)
    else:
        if w < 7.5 and h >= 3.8 and n <= 5 and kind != "blocks":
            cols = 1
        elif n <= 4 and w >= 7.5:
            cols = n
        elif n <= 3:
            cols = n
        elif w >= 7.5:
            cols = 3 if n != 4 else 4
        else:
            cols = 2
        rows = math.ceil(n / cols)
        gap_x = .55 if cols > 1 else 0
        gap_y = .42 if rows > 1 else 0
        bw = min(3.6 if cols > 1 else 5.8, (w - gap_x * (cols - 1)) / cols)
        bh = min(1.65, (h - gap_y * (rows - 1)) / rows)
        total_h = rows * bh + (rows - 1) * gap_y
        for i in range(n):
            r, c = divmod(i, cols)
            count = min(cols, n - r * cols)
            if kind in ("flow", "timeline") and r % 2 == 1:
                c = count - 1 - c
            row_w = count * bw + (count - 1) * gap_x
            boxes.append((x + (w - row_w) / 2 + c * (bw + gap_x),
                          y + (h - total_h) / 2 + r * (bh + gap_y), bw, bh))
    return boxes


def _boundary(box, tx, ty):
    x, y, w, h = box
    cx, cy = x + w / 2, y + h / 2
    dx, dy = tx - cx, ty - cy
    if abs(dx) < 1e-8 and abs(dy) < 1e-8:
        return cx, cy
    scale = min((w / 2) / abs(dx) if abs(dx) > 1e-8 else float("inf"),
                (h / 2) / abs(dy) if abs(dy) > 1e-8 else float("inf"))
    return cx + dx * scale, cy + dy * scale


def _draw_diagram(sc: _Scene, d: dict[str, Any], box, c: dict[str, str]):
    x, y, w, h = box
    if d.get("title"):
        sc.text(x, y, w, .48, [_p(d["title"], 16, c["primary"], True, "center")],
                role="diagram title", minimum=12, anchor="middle")
        y += .58
        h -= .58
    boxes = _diagram_geometry(d, x, y, w, h)
    nodes = d["nodes"]
    ids = [n["id"] for n in nodes]
    kind = d["type"]
    if d.get("edges"):
        edges = [(ids.index(e["from"]), ids.index(e["to"]), e.get("label", "")) for e in d["edges"]]
    elif kind == "hierarchy":
        edges = [(0, i, "") for i in range(1, len(nodes))]
    elif kind == "blocks":
        edges = []
    else:
        edges = [(i, i + 1, "") for i in range(len(nodes) - 1)]
        if kind == "cycle" and len(nodes) > 2:
            edges.append((len(nodes) - 1, 0, ""))

    labels = []
    for a, b, label in edges:
        ba, bb = boxes[a], boxes[b]
        ca = (ba[0] + ba[2] / 2, ba[1] + ba[3] / 2)
        cb = (bb[0] + bb[2] / 2, bb[1] + bb[3] / 2)
        if kind == "hierarchy" and bb[1] > ba[1] + ba[3] - .01:
            start = (ca[0], ba[1] + ba[3])
            end = (cb[0], bb[1])
            mid = (start[1] + end[1]) / 2
            if abs(start[0] - end[0]) < .01:
                sc.line(*start, *end, c["primary"])
            else:
                sc.line(start[0], start[1], start[0], mid, c["primary"], arrow=False)
                sc.line(start[0], mid, end[0], mid, c["primary"], arrow=False)
                sc.line(end[0], mid, end[0], end[1], c["primary"])
        else:
            start = _boundary(ba, *cb)
            end = _boundary(bb, *ca)
            sc.line(*start, *end, c["primary"])
        if label:
            labels.append(((start[0] + end[0]) / 2, (start[1] + end[1]) / 2, label))

    for i, (node, (bx, by, bw, bh)) in enumerate(zip(nodes, boxes)):
        emphasized = i == 0 or (kind in ("flow", "timeline") and i == len(nodes) - 1)
        fill = c["primary"] if emphasized else c["soft"]
        ink = c["on_primary"] if emphasized else c["ink"]
        sc.rect(bx, by, bw, bh, fill, c["primary"], "round", role="diagram node")
        paras = [_p(node["label"], 17, ink, True, "center", after=4)]
        if node.get("sublabel"):
            paras.append(_p(node["sublabel"], 13, ink, False, "center"))
        sc.text(bx + .12, by + .08, bw - .24, bh - .16, paras,
                role="diagram node text", anchor="middle", minimum=11)
    for lx, ly, label in labels:
        lw = min(1.8, max(.65, _width(label, 10) / 72 + .16))
        lx = min(max(lx - lw / 2, x), x + w - lw)
        sc.rect(lx, ly - .14, lw, .28, c["bg"], role="connector label background")
        sc.text(lx, ly - .14, lw, .28, [_p(label, 10, c["ink"], False, "center")],
                role="diagram connection label", anchor="middle", minimum=10)


def _draw_chart(sc: _Scene, chart: dict[str, Any], box, c):
    x, y, w, h = box
    sc.rect(x, y, w, h, c["card"], c["border"], "round")
    sc.text(x + .2, y + .12, w - .4, .48, [_p(chart["title"], 17, c["ink"], True)],
            role="chart title", minimum=12, anchor="middle")
    caption = chart_caption(chart)
    cap_h = .65
    sc.elements.append(dict(kind="chart", x=x + .15, y=y + .65, w=w - .3, h=h - .8 - cap_h,
                            chart=copy.deepcopy(chart), role="chart",
                            colors=[c["primary"], c["accent"], c["chart3"], c["chart4"], c["chart5"]],
                            ink=c["ink"], muted=c["muted"], card=c["card"]))
    sc.text(x + .2, y + h - cap_h - .08, w - .4, cap_h,
            [_p(caption, 11, c["muted"])], role="chart source", minimum=10, anchor="middle")


def _draw_image(sc: _Scene, image: dict[str, Any], box, c):
    x, y, w, h = box
    raw = image_bytes(image)
    with Image.open(io.BytesIO(raw)) as im:
        iw, ih = im.size
    caption = image.get("caption") or ""
    if image.get("credit"):
        caption = (caption + " · " if caption else "") + image["credit"]
    cap_h = .62 if caption else 0
    sc.rect(x, y, w, h, c["soft"], c["border"], "round")
    px, py, pw, ph = fit_picture(iw, ih, x + .12, y + .12, w - .24, h - .24 - cap_h)
    sc.elements.append(dict(kind="image", x=px, y=py, w=pw, h=ph,
                            data=image["data"], alt=image["alt"], role="image"))
    if caption:
        sc.text(x + .16, y + h - cap_h, w - .32, cap_h - .08,
                [_p(caption, 12, c["muted"], align="center")],
                role="image caption", minimum=10, anchor="middle")


def _draw_table(sc: _Scene, table: dict[str, Any], box, c):
    x, y, w, h = box
    rows = [table["headers"], *table["rows"]]
    cols = len(rows[0])
    weights = []
    for j in range(cols):
        longest = max(_width(str(r[j]), 14, i == 0) for i, r in enumerate(rows))
        weights.append(max(65, min(300, longest)) ** .65)
    widths = [w * v / sum(weights) for v in weights]
    chosen = None
    for size in (18, 17, 16, 15, 14, 13, 12, 11):
        heights = []
        for i, row in enumerate(rows):
            lines = max(len(wrap_text(str(v), widths[j] - .24, size, i == 0))
                        for j, v in enumerate(row))
            heights.append(max(.48, lines * size * 1.2 / 72 + .22))
        if sum(heights) <= h:
            chosen = size
            break
    if chosen is None:
        raise SlideContentError("The table does not fit on the slide. Shorten the cells or move details into speaker notes.")
    extra = min(.22, max(0, (h - sum(heights)) / len(rows)))
    heights = [v + extra for v in heights]
    sc.elements.append(dict(kind="table", x=x, y=y, w=w, h=sum(heights),
                            rows=copy.deepcopy(rows), widths=widths, heights=heights,
                            size=chosen, role="table", colors=dict(c),
                            cellLines=[[wrap_text(str(v), widths[j] - .24, chosen, i == 0)
                                        for j, v in enumerate(row)] for i, row in enumerate(rows)]))


def _support(s: dict[str, Any]) -> list[str]:
    return list(s.get("bullets") or [])


def _body(sc: _Scene, s: dict[str, Any], box, c, simplicity: str, arrangement: int = 0):
    x, y, w, h = box
    layout = s["layout"]
    base = {"Simple": 22, "Balanced": 20, "Detailed": 18}.get(simplicity, 20)
    bullets = _support(s)

    if s.get("example"):
        ex_h = .95 if len(s["example"]) <= 150 else 1.3
        ex_y = y + h - ex_h
        sc.rect(x, ex_y, w, ex_h, c["soft"], role="example background")
        sc.rect(x, ex_y, .07, ex_h, c["accent"], role="example accent")
        ex = s["example"]
        if not re.match(r"^(?:example|illustrative example|worked example)\s*:", ex, re.I):
            ex = "Example: " + ex
        sc.text(x + .25, ex_y + .1, w - .45, ex_h - .2,
                [_p(ex, 16, c["ink"])], role="example", minimum=12, anchor="middle")
        h -= ex_h + .2

    if layout in ("content", "agenda"):
        if not bullets:
            return
        if layout == "agenda" or arrangement == 1 or (arrangement == 0 and len(bullets) >= 5):
            cols = 2 if len(bullets) > 3 else 1
            if arrangement == 2:
                cols = 1
            rows = math.ceil(len(bullets) / cols)
            gap = .2
            cw = (w - gap * (cols - 1)) / cols
            rh = (h - gap * (rows - 1)) / rows
            for i, b in enumerate(bullets):
                # Read down the first column, then the second.
                col, row = divmod(i, rows)
                bx, by = x + col * (cw + gap), y + row * (rh + gap)
                sc.rect(bx, by, cw, rh, c["card"], c["border"], "round", role="content card")
                sc.text(bx + .2, by + .12, .48, rh - .24,
                        [_p(f"{i + 1:02d}", 20, c["primary"], True)],
                        role="item number", anchor="middle", minimum=14)
                sc.text(bx + .78, by + .12, cw - 1.0, rh - .24,
                        [_p(b, base - (2 if cols == 2 else 0), c["ink"])],
                        role="bullet text", anchor="middle", minimum=12)
        else:
            sc.rect(x, y, w, h, c["card"], c["border"], "round", role="content card")
            sc.text(x + .35, y + .28, w - .7, h - .56,
                    _bullets(bullets, base, c["ink"], after=20),
                    role="bullet text", anchor="middle", minimum=12)
        return

    if layout == "two_column":
        left, right = list(s["leftBullets"]), list(s["rightBullets"])
        combined = set(left + right)
        extras = [b for b in bullets if b not in combined]
        if extras:
            eh = min(1.5, h * .3)
            sc.text(x, y + h - eh, w, eh, _bullets(extras, 15, c["ink"], 4),
                    role="additional bullet text", minimum=11)
            h -= eh + .15
        cw = (w - .28) / 2
        for i, (heading, vals) in enumerate(((s.get("leftHeading"), left), (s.get("rightHeading"), right))):
            bx = x + i * (cw + .28)
            color = c["primary"] if i == 0 else c["accent"]
            sc.rect(bx, y, cw, h, c["card"], c["border"], "round", role="comparison card")
            sc.rect(bx, y, cw, .08, color, role="comparison accent")
            top = y + .28
            if heading:
                sc.text(bx + .28, top, cw - .56, .72, [_p(heading, 21, color, True)],
                        role="column heading", minimum=14, anchor="middle")
                top += .88
            sc.text(bx + .28, top, cw - .56, y + h - .25 - top,
                    _bullets(vals, base - 1, c["ink"], 16),
                    role="column text", minimum=12)
        return

    if layout == "table":
        if bullets:
            bh = min(1.35, .42 + .3 * len(bullets))
            _draw_table(sc, s["table"], (x, y, w, h - bh - .18), c)
            sc.text(x, y + h - bh, w, bh, _bullets(bullets, 15, c["ink"], 5),
                    role="table explanation", minimum=11)
        else:
            _draw_table(sc, s["table"], (x, y, w, h), c)
        return

    draw = {
        "diagram": lambda b: _draw_diagram(sc, s["diagram"], b, c),
        "chart": lambda b: _draw_chart(sc, s["chart"], b, c),
        "image": lambda b: _draw_image(sc, s["image"], b, c),
    }.get(layout)
    if draw is None:
        raise SlideContentError(f"Unsupported slide layout: {layout}.")
    if not bullets:
        draw((x, y, w, h))
        return

    stacked = arrangement == 1 or (
        arrangement == 0 and layout == "diagram" and
        (len(s["diagram"]["nodes"]) >= 4 or s["diagram"]["type"] in ("flow", "timeline"))
    )
    if stacked:
        cols = min(3, len(bullets))
        rows = math.ceil(len(bullets) / cols)
        bh = .85 if rows == 1 else (1.65 if rows == 2 else 2.3)
        if arrangement == 2:
            bh = min(2.5, h * .48)
        draw((x, y, w, h - bh - .2))
        gap = .18
        cw = (w - gap * (cols - 1)) / cols
        rh = (bh - .1 * (rows - 1)) / rows
        for i, b in enumerate(bullets):
            r, col = divmod(i, cols)
            bx = x + col * (cw + gap)
            by = y + h - bh + r * (rh + .1)
            sc.rect(bx, by, cw, rh, c["card"], c["border"], "round", role="highlight card")
            sc.text(bx + .16, by + .08, cw - .32, rh - .16,
                    [_p(b, 15, c["ink"])], role="highlight text", minimum=11, anchor="middle")
    else:
        vw = w * (.64 if arrangement != 2 else .55)
        draw((x, y, vw, h))
        bx = x + vw + .25
        bw = w - vw - .25
        sc.rect(bx, y, bw, h, c["card"], c["border"], "round", role="highlight card")
        sc.text(bx + .25, y + .25, bw - .5, h - .5,
                _bullets(bullets, 18, c["ink"], 14),
                role="highlight text", minimum=12, anchor="middle")


def _colors(theme_name: str) -> dict[str, str]:
    c = {k: str(v) for k, v in THEMES[theme_name].items()}
    c["on_primary"] = "101827" if theme_name == "midnight" else "FFFFFF"
    if theme_name == "midnight":
        c.update(chart3="F2C46D", chart4="E69AC5", chart5="B5A5FF")
    else:
        c.update(chart3="9A6700", chart4="A23E78", chart5="5267A8")
    return c


def build_slide_scene(deck: dict[str, Any], index: int, *, prepared: dict[str, Any] | None = None) -> dict[str, Any]:
    slides = deck.get("slides") or []
    s = prepared if prepared is not None else _prepare_slide(slides[index], index)
    theme_name = str(deck.get("theme") or "cobalt").lower()
    if theme_name not in THEMES:
        raise SlideContentError("Choose an available presentation theme.")
    c = _colors(theme_name)
    layout = s["layout"]
    dark = layout in ("title", "closing")
    total = len(slides)
    deck_title = text(deck.get("title") or s["title"], "Presentation title", 240, True)
    simplicity = str(deck.get("simplicity") or "Balanced")

    last_error = None
    for arrangement in range(3):
        sc = _Scene(c["dark_bg"] if dark else c["bg"])
        try:
            footer_color = "C4D1E5" if dark else c["muted"]
            bottom = 6.78
            citations = s.get("citations") or []
            if citations:
                cite_text = "Sources: " + "; ".join(f"[{i}] {ct['title']}" for i, ct in enumerate(citations, 1))
                cite_h = .48
                if _measure([_p(cite_text, 10, footer_color)], 12.03)[0] > cite_h:
                    cite_h = .78
                sc.text(.65, bottom - cite_h, 12.03, cite_h,
                        [_p(cite_text, 11, footer_color)], role="citations", minimum=10, anchor="bottom")
                bottom -= cite_h + .12

            # The footer identifies the deck; full title remains on the title slide.
            footer_title = deck_title
            if _width(footer_title, 10) > 10.3 * 72:
                footer_title = "SRIT Presentation"
            sc.line(.65, 6.91, 12.68, 6.91, "40516B" if dark else c["border"], arrow=False, width=.75)
            sc.text(.65, 7.0, 10.5, .27, [_p(footer_title, 10, footer_color)], role="footer")
            sc.text(11.35, 7.0, 1.33, .27,
                    [_p(f"{index + 1} / {total}", 10, footer_color, align="right")], role="page number")

            if layout == "title":
                sc.rect(0, 0, .18, 7.5, c["primary"] if theme_name != "midnight" else "8CBBFF")
                course = text(deck.get("courseTitle"), "Course title", 200)
                if course:
                    sc.text(.85, .65, 11.5, .55, [_p(course.upper(), 14, "AFC8EE", True)],
                            role="course title", minimum=11)
                title_width = 11.45
                sc.text(.85, 1.4, title_width, 1.95,
                        [_p(s["title"], 44, "FFFFFF", True)], role="title", minimum=26, anchor="bottom")
                if s.get("subtitle"):
                    sc.text(.85, 3.52, title_width, .85,
                            [_p(s["subtitle"], 21, "D2DFF2")], role="subtitle", minimum=14)
                extra = list(s.get("bullets") or [])
                if s.get("example"):
                    extra.append(s["example"])
                meta_top = 4.85
                if extra:
                    sc.text(.85, 4.4, 11.45, 1.05, _bullets(extra, 16, "FFFFFF", 4),
                            role="title slide content", minimum=12)
                    meta_top = 5.5
                meta = []
                presenter = text(deck.get("presenterName"), "Presenter name", 160)
                roll = text(deck.get("presenterRoll"), "Presenter roll number", 80)
                department = text(deck.get("department"), "Department", 200)
                if presenter or roll:
                    meta.append(f"{presenter} ({roll})" if presenter and roll else presenter or roll)
                if department:
                    meta.append(department)
                meta.append("Srinivasa Ramanujan Institute of Technology (Autonomous)")
                sc.line(.85, meta_top - .12, 3.0, meta_top - .12, "8CBBFF", arrow=False, width=2)
                sc.text(.85, meta_top, 11.45, bottom - meta_top,
                        [_p(m, 14, "FFFFFF" if i == 0 else "C4D1E5", i == 0 and bool(presenter), after=5)
                         for i, m in enumerate(meta)], role="presenter details", minimum=11)
            elif layout == "closing":
                sc.rect(0, 0, 13.333, .12, c["primary"])
                sc.text(.85, .65, 11.63, 1.25, [_p(s["title"], 38, "FFFFFF", True)],
                        role="title", minimum=25, anchor="middle")
                top = 2.08
                if s.get("subtitle"):
                    sc.text(.85, top, 11.63, .65, [_p(s["subtitle"], 18, "D2DFF2")],
                            role="subtitle", minimum=13)
                    top += .8
                vals = list(s.get("bullets") or [])
                if s.get("example"):
                    vals.append(s["example"])
                gap = .14
                rh = (bottom - top - gap * (len(vals) - 1)) / max(1, len(vals))
                for i, value in enumerate(vals):
                    yy = top + i * (rh + gap)
                    sc.text(.9, yy, .55, rh, [_p(f"{i + 1:02d}", 18, "8CBBFF", True)],
                            role="takeaway number", anchor="middle")
                    sc.text(1.65, yy, 10.65, rh, [_p(value, 21, "FFFFFF")],
                            role="closing takeaway", minimum=13, anchor="middle")
            else:
                sc.rect(0, 0, 13.333, .1, c["primary"])
                title_size = 30
                title_h = _measure([_p(s["title"], title_size, c["ink"], True)], 12.03)[0]
                if title_h > .62:
                    title_size = 26
                    title_h = _measure([_p(s["title"], title_size, c["ink"], True)], 12.03)[0]
                title_h = max(.62, min(title_h + .04, 1.25))
                sc.text(.65, .32, 12.03, title_h, [_p(s["title"], title_size, c["ink"], True)],
                        role="title", minimum=21, anchor="middle")
                top = .32 + title_h
                if s.get("subtitle"):
                    sub_h = max(.34, _measure([_p(s["subtitle"], 15, c["muted"])], 12.03)[0] + .04)
                    if sub_h > .75:
                        raise SlideContentError("The subtitle does not fit on the slide. Shorten the subtitle.")
                    sc.text(.65, top + .04, 12.03, sub_h, [_p(s["subtitle"], 15, c["muted"])],
                            role="subtitle", minimum=12)
                    top += sub_h + .04
                line_y = max(1.25, top + .15)
                sc.line(.65, line_y, 12.68, line_y, c["border"], arrow=False, width=.75)
                body_y = line_y + .23
                _body(sc, s, (.65, body_y, 12.03, bottom - body_y), c, simplicity, arrangement)

            scene = {"background": sc.background, "elements": sc.elements,
                     "notes": _notes(s), "layout": layout, "title": s["title"]}
            warnings = _scene_warnings(scene)
            if warnings:
                raise SlideContentError("; ".join(warnings))
            return scene
        except SlideContentError as exc:
            last_error = exc
    raise SlideContentError(f"Slide {index + 1}: {last_error}")


def _scene_warnings(scene: dict[str, Any]) -> list[str]:
    warnings = []
    for e in scene["elements"]:
        vals = [e[k] for k in ("x", "y", "w", "h")]
        if not all(isinstance(v, (int, float)) and math.isfinite(v) for v in vals):
            warnings.append("Slide contains invalid shape coordinates.")
            continue
        if e["x"] < -.001 or e["y"] < -.001 or e["w"] < 0 or e["h"] < 0 or \
                e["x"] + e["w"] > SLIDE_W_IN + .002 or e["y"] + e["h"] > SLIDE_H_IN + .002:
            warnings.append(f"{e.get('role', 'Shape')} exceeds 16:9 canvas bounds.")
        if e["kind"] == "text":
            needed, _ = _measure(e["paragraphs"], e["w"])
            if needed > e["h"] + .015:
                warnings.append(f"Text in {e['role']} exceeds its text box.")
    return warnings


def _set_text(tf, paragraphs, anchor="top"):
    tf.clear()
    tf.word_wrap = True
    tf.auto_size = MSO_AUTO_SIZE.NONE
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    tf.vertical_anchor = {"top": MSO_ANCHOR.TOP, "middle": MSO_ANCHOR.MIDDLE,
                          "bottom": MSO_ANCHOR.BOTTOM}[anchor]
    for i, spec in enumerate(paragraphs):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = {"left": PP_ALIGN.LEFT, "center": PP_ALIGN.CENTER, "right": PP_ALIGN.RIGHT}[spec.get("align", "left")]
        p.space_before = Pt(0)
        p.space_after = Pt(spec.get("after", 0) if i < len(paragraphs) - 1 else 0)
        p.line_spacing = Pt(spec["size"] * 1.2)
        value = spec["text"]
        if spec.get("bullet"):
            ppr = p._p.get_or_add_pPr()
            ppr.set("marL", str(int(Inches(.28))))
            ppr.set("indent", str(-int(Inches(.28))))
            bu = etree.SubElement(ppr, qn("a:buChar"))
            bu.set("char", "•")
        # Preserve explicit line breaks as PowerPoint breaks.
        for j, part in enumerate(value.split("\n")):
            if j:
                p.add_line_break()
            run = p.add_run()
            run.text = part
            run.font.name = FONT
            run.font.size = Pt(spec["size"])
            run.font.bold = bool(spec.get("bold"))
            run.font.color.rgb = RGBColor.from_string(spec["color"])


def _rgb(value):
    return RGBColor.from_string(value)


def _add_chart(slide, e):
    chart = e["chart"]
    data = CategoryChartData()
    data.categories = chart["categories"]
    for series in chart["series"]:
        data.add_series(series["name"], series["values"])
    kinds = {
        "column": XL_CHART_TYPE.COLUMN_CLUSTERED,
        "bar": XL_CHART_TYPE.BAR_CLUSTERED,
        "line": XL_CHART_TYPE.LINE_MARKERS,
        "pie": XL_CHART_TYPE.PIE,
    }
    shape = slide.shapes.add_chart(kinds[chart["type"]], Inches(e["x"]), Inches(e["y"]),
                                   Inches(e["w"]), Inches(e["h"]), data)
    ch = shape.chart
    ch.has_title = False
    ch.has_legend = len(chart["series"]) > 1 or chart["type"] == "pie"
    if ch.has_legend:
        ch.legend.position = XL_LEGEND_POSITION.BOTTOM
        ch.legend.include_in_layout = False
        ch.legend.font.name = FONT
        ch.legend.font.size = Pt(11)
        ch.legend.font.color.rgb = _rgb(e["ink"])
    ch.font.name = FONT
    ch.font.size = Pt(11)
    ch.font.color.rgb = _rgb(e["ink"])
    plot = ch.plots[0]
    for i, series in enumerate(ch.series):
        color = _rgb(e["colors"][i % len(e["colors"])])
        series.format.fill.solid()
        series.format.fill.fore_color.rgb = color
        series.format.line.color.rgb = color
        if chart["type"] == "line":
            series.format.line.width = Pt(2.5)
            series.marker.style = XL_MARKER_STYLE.CIRCLE
            series.marker.size = 6
            series.marker.format.fill.solid()
            series.marker.format.fill.fore_color.rgb = color
            series.marker.format.line.color.rgb = color
        if chart["type"] == "pie":
            for j in range(len(chart["categories"])):
                point = series.points[j]
                point.format.fill.solid()
                point.format.fill.fore_color.rgb = _rgb(e["colors"][j % len(e["colors"])])
                point.format.line.color.rgb = _rgb(e["card"])
    if chart["type"] != "pie":
        for axis in (ch.category_axis, ch.value_axis):
            axis.tick_labels.font.name = FONT
            axis.tick_labels.font.size = Pt(11)
            axis.tick_labels.font.color.rgb = _rgb(e["ink"])
            axis.format.line.color.rgb = _rgb(e["muted"])
        ch.value_axis.has_major_gridlines = True
        ch.value_axis.major_gridlines.format.line.color.rgb = _rgb("D8E0EC" if e["card"] == "FFFFFF" else "35465E")
        if chart.get("unit"):
            ch.value_axis.has_title = True
            ch.value_axis.axis_title.text_frame.text = chart["unit"]
            for p in ch.value_axis.axis_title.text_frame.paragraphs:
                for r in p.runs:
                    r.font.name = FONT
                    r.font.size = Pt(11)
                    r.font.color.rgb = _rgb(e["ink"])
        if chart["type"] in ("column", "bar"):
            plot.gap_width = 90
            if len(chart["series"]) == 1:
                plot.has_data_labels = True
                plot.data_labels.font.name = FONT
                plot.data_labels.font.size = Pt(10)
                plot.data_labels.font.color.rgb = _rgb(e["ink"])
                plot.data_labels.position = XL_LABEL_POSITION.OUTSIDE_END
        if chart["type"] == "bar":
            from pptx.oxml.ns import qn as _qn
            # Keep the first category at the top, matching the preview.
            scaling = ch.category_axis._element.find(_qn("c:scaling"))
            if scaling is not None:
                orientation = scaling.find(_qn("c:orientation"))
                if orientation is None:
                    orientation = etree.SubElement(scaling, _qn("c:orientation"))
                orientation.set("val", "maxMin")
    else:
        plot.has_data_labels = True
        plot.data_labels.show_percentage = True
        plot.data_labels.show_value = False
        plot.data_labels.show_legend_key = False
        plot.data_labels.font.size = Pt(11)
    return shape


def _render_scene(prs, scene):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    fill = slide.background.fill
    fill.solid()
    fill.fore_color.rgb = _rgb(scene["background"])
    for i, e in enumerate(scene["elements"]):
        x, y, w, h = (Inches(e[k]) for k in ("x", "y", "w", "h"))
        kind = e["kind"]
        if kind == "shape":
            typ = {"rect": MSO_SHAPE.RECTANGLE, "round": MSO_SHAPE.ROUNDED_RECTANGLE,
                   "oval": MSO_SHAPE.OVAL}[e["shape"]]
            sh = slide.shapes.add_shape(typ, x, y, w, h)
            sh.fill.solid()
            sh.fill.fore_color.rgb = _rgb(e["fill"])
            if e.get("line"):
                sh.line.color.rgb = _rgb(e["line"])
                sh.line.width = Pt(.8)
            else:
                sh.line.fill.background()
            sh.shadow.inherit = False
            if e["shape"] == "round":
                sh.adjustments[0] = .06
        elif kind == "text":
            sh = slide.shapes.add_textbox(x, y, w, h)
            _set_text(sh.text_frame, e["paragraphs"], e["anchor"])
        elif kind == "line":
            sh = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(e["x1"]), Inches(e["y1"]),
                                            Inches(e["x2"]), Inches(e["y2"]))
            sh.line.color.rgb = _rgb(e["color"])
            sh.line.width = Pt(e["width"])
            if e["arrow"]:
                ln = sh.line._get_or_add_ln()
                tail = etree.SubElement(ln, qn("a:tailEnd"))
                tail.set("type", "triangle")
        elif kind == "image":
            raw = base64.b64decode(e["data"].split(",", 1)[1])
            sh = slide.shapes.add_picture(io.BytesIO(raw), x, y, width=w, height=h)
            sh._element.nvPicPr.cNvPr.set("descr", e["alt"])
        elif kind == "chart":
            sh = _add_chart(slide, e)
        elif kind == "table":
            sh = slide.shapes.add_table(len(e["rows"]), len(e["widths"]), x, y, w, h)
            tbl = sh.table
            c = e["colors"]
            for j, width in enumerate(e["widths"]):
                tbl.columns[j].width = Inches(width)
            for r, row in enumerate(e["rows"]):
                tbl.rows[r].height = Inches(e["heights"][r])
                for j, value in enumerate(row):
                    cell = tbl.cell(r, j)
                    cell.fill.solid()
                    cell.fill.fore_color.rgb = _rgb(c["primary"] if r == 0 else (c["card"] if r % 2 else c["soft"]))
                    _set_text(cell.text_frame, [_p(value, e["size"], c["on_primary"] if r == 0 else c["ink"], r == 0)],
                              "middle")
                    cell.margin_left = cell.margin_right = Inches(.12)
                    cell.margin_top = cell.margin_bottom = Inches(.08)
        else:
            raise SlideContentError("Unsupported presentation element.")
        sh.name = f"{i + 1}: {e['role']}"
    if scene["notes"]:
        slide.notes_slide.notes_text_frame.text = scene["notes"]
    return slide


def _verify_slide_bounds(slide) -> list[str]:
    warnings = []
    for sh in slide.shapes:
        if sh.left < -1000 or sh.top < -1000 or sh.width < 0 or sh.height < 0 or \
                sh.left + sh.width > int(Inches(SLIDE_W_IN)) + 2000 or \
                sh.top + sh.height > int(Inches(SLIDE_H_IN)) + 2000:
            warnings.append(f"Shape '{sh.name}' exceeds 16:9 canvas bounds.")
    return warnings


def _paragraph_text(p) -> str:
    out = []
    for child in p._p:
        if child.tag == qn("a:r"):
            out.extend(t.text or "" for t in child.findall(qn("a:t")))
        elif child.tag == qn("a:br"):
            out.append("\n")
        elif child.tag == qn("a:fld"):
            out.extend(t.text or "" for t in child.findall(qn("a:t")))
    return "".join(out)


def validate_pptx(data: bytes, scenes: list[dict[str, Any]]) -> Presentation:
    """Reopen the actual package and compare every exported element with its layout."""
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            if z.testzip() is not None:
                raise SlideContentError("The exported PowerPoint package is damaged.")
        prs = Presentation(io.BytesIO(data))
    except SlideContentError:
        raise
    except Exception as exc:
        raise SlideContentError("The exported PowerPoint file could not be reopened.") from exc
    if len(prs.slides) != len(scenes) or not scenes:
        raise SlideContentError("The exported PowerPoint has an incorrect slide count.")
    if abs(prs.slide_width / prs.slide_height - 16 / 9) > .002:
        raise SlideContentError("The exported PowerPoint is not 16:9.")

    for idx, (slide, scene) in enumerate(zip(prs.slides, scenes), 1):
        def fail(message):
            raise SlideContentError(f"Slide {idx}: {message}")

        warnings = _verify_slide_bounds(slide) + _scene_warnings(scene)
        if warnings:
            fail(" ".join(warnings))
        shapes = list(slide.shapes)
        if len(shapes) != len(scene["elements"]):
            fail("Exported elements do not match the presentation layout.")
        if str(slide.background.fill.fore_color.rgb) != scene["background"]:
            fail("Exported background does not match the selected theme.")
        visible = False
        for sh, e in zip(shapes, scene["elements"]):
            for actual, key in ((sh.left, "x"), (sh.top, "y"), (sh.width, "w"), (sh.height, "h")):
                if abs(actual / 914400 - e[key]) > .002:
                    fail("Exported element position does not match the preview.")
            kind = e["kind"]
            if kind == "text":
                actual = [_paragraph_text(p) for p in sh.text_frame.paragraphs]
                expected = [p["text"] for p in e["paragraphs"]]
                if actual != expected:
                    fail("Exported text does not match the slide content.")
                if e["role"] not in ("footer", "page number") and any(t.strip() for t in actual):
                    visible = True
                for p, spec in zip(sh.text_frame.paragraphs, e["paragraphs"]):
                    for run in p.runs:
                        if run.font.size is None or abs(run.font.size.pt - spec["size"]) > .01:
                            fail("Exported font size does not match the preview.")
            elif kind == "table":
                if not sh.has_table:
                    fail("Exported table is missing.")
                actual = [[cell.text for cell in row.cells] for row in sh.table.rows]
                if actual != e["rows"]:
                    fail("Exported table content does not match the slide.")
                for r, row in enumerate(sh.table.rows):
                    for j, cell in enumerate(row.cells):
                        needed, _ = _measure([_p(cell.text, e["size"], "000000", r == 0)],
                                             e["widths"][j] - .24)
                        if needed + .16 > e["heights"][r] + .02:
                            fail("Exported table cell text exceeds its cell.")
                visible = True
            elif kind == "image":
                try:
                    blob = sh.image.blob
                    with Image.open(io.BytesIO(blob)) as im:
                        im.verify()
                    if blob != base64.b64decode(e["data"].split(",", 1)[1]):
                        fail("Exported image does not match the slide.")
                except SlideContentError:
                    raise
                except Exception:
                    fail("Exported image is missing or damaged.")
                visible = True
            elif kind == "chart":
                if not sh.has_chart:
                    fail("Exported chart is missing.")
                ch = sh.chart
                expected = e["chart"]
                actual_categories = [str(cat.label) for cat in ch.plots[0].categories]
                if actual_categories != expected["categories"]:
                    fail("Exported chart categories do not match.")
                actual_series = list(ch.series)
                if len(actual_series) != len(expected["series"]):
                    fail("Exported chart series do not match.")
                for a, b in zip(actual_series, expected["series"]):
                    if a.name != b["name"] or len(a.values) != len(b["values"]) or any(
                        av is None or not math.isclose(float(av), float(bv), rel_tol=1e-9, abs_tol=1e-9)
                        for av, bv in zip(a.values, b["values"])
                    ):
                        fail("Exported chart values do not match.")
                visible = True
            elif kind == "shape":
                if str(sh.fill.fore_color.rgb) != e["fill"]:
                    fail("Exported shape color does not match the preview.")
        notes = slide.notes_slide.notes_text_frame.text if slide.has_notes_slide else ""
        if notes != scene["notes"]:
            fail("Exported speaker notes do not match.")
        if not visible:
            fail("The slide is blank.")
    return prs


def _deck_scenes(deck_data: dict[str, Any]) -> list[dict[str, Any]]:
    if not isinstance(deck_data, dict):
        raise SlideContentError("Presentation must be an object.")
    slides = deck_data.get("slides")
    if not isinstance(slides, list) or not slides:
        raise SlideContentError("Deck must contain at least one slide.")
    if len(slides) > 20:
        raise SlideContentError("A presentation can contain at most 20 slides.")
    return [build_slide_scene(deck_data, i) for i in range(len(slides))]


def _serialize(deck_data: dict[str, Any], scenes: list[dict[str, Any]]) -> bytes:
    prs = Presentation()
    prs.slide_width = Inches(SLIDE_W_IN)
    prs.slide_height = Inches(SLIDE_H_IN)
    prs.core_properties.title = str(deck_data.get("title") or "SRIT Presentation")
    prs.core_properties.subject = str(deck_data.get("courseTitle") or "")
    for scene in scenes:
        _render_scene(prs, scene)
    stream = io.BytesIO()
    prs.save(stream)
    data = stream.getvalue()
    validate_pptx(data, scenes)
    return data


def build_deck_pptx(deck_data: dict[str, Any], out_path: Path) -> dict[str, Any]:
    """Build, reopen, and atomically save an editable 16:9 presentation."""
    from portal.reliability import atomic_write

    scenes = _deck_scenes(deck_data)
    data = _serialize(deck_data, scenes)
    atomic_write(Path(out_path), data)
    return {
        "slideCount": len(scenes),
        "theme": str(deck_data.get("theme") or "cobalt").lower(),
        "simplicity": str(deck_data.get("simplicity") or "Balanced"),
        "layoutWarnings": [],
    }


def check_slide(deck: dict[str, Any], index: int) -> None:
    build_slide_scene(deck, index)


def preview_slide(deck: dict[str, Any], index: int) -> dict[str, Any]:
    slides = deck.get("slides")
    if not isinstance(slides, list) or not 0 <= index < len(slides):
        raise SlideContentError("Invalid slide index.")
    scene = build_slide_scene(deck, index)
    # Validate the same serialized PowerPoint representation used for download.
    _serialize(deck, [scene])
    return {"width": SLIDE_W_IN, "height": SLIDE_H_IN, "slideIndex": index,
            "slideCount": len(slides), "scene": scene, "warnings": []}
