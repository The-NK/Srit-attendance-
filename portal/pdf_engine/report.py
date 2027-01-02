"""SRIT PDF engine. One measured page plan is used for both preview and export."""
import base64
import copy
import io
import json
import math
import os
import re
import threading
from pathlib import Path
from typing import Any, Optional
from xml.sax.saxutils import escape

import pypdfium2 as pdfium
from reportlab import rl_config
from reportlab.lib.colors import HexColor as color
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.utils import ImageReader, simpleSplit
from reportlab.pdfbase import pdfmetrics as fm
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import Paragraph

from portal.pdf_engine.graphics import F, L, N, O, S, T, figure_height, graphic

rl_config.useA85 = 0

ENGINE_DIR = Path(__file__).resolve().parent
BASE_DIR = ENGINE_DIR.parent.parent
SEED_FILE = BASE_DIR / "data" / "SRIT_Template_Seed.json"
DEFAULT_LOGO_PATH = BASE_DIR / "static" / "tools" / "assets" / "srit_logo.png"
DEFAULT_LETTERHEAD_PATH = BASE_DIR / "static" / "tools" / "assets" / "srit_letterhead.png"

seed: dict[str, Any] = json.loads(SEED_FILE.read_text(encoding="utf-8"))

STYLES: dict[str, str] = {c["id"]: c["label"] for c in seed["reportStyle"]["choices"]}
DEFAULT_STYLE: str = seed["reportStyle"]["defaultStyle"]
KIND_FILES: dict[str, str] = {"mini": "Mini_Project", "caseStudy": "Case_Study", "seminar": "Seminar"}

pdf_lock = threading.Lock()

for _font_key, _font_suffix in [
    ("Ser", "Serif-Regular"),
    ("SerB", "Serif-Bold"),
    ("It", "Serif-Italic"),
    ("Sans", "Sans-Regular"),
    ("SansB", "Sans-Bold"),
    ("Mono", "Mono-Regular"),
    ("MonoB", "Mono-Bold"),
]:
    _fn = ENGINE_DIR / "fonts" / ("Liberation" + _font_suffix + ".ttf")
    fm.registerFont(TTFont(_font_key, os.getenv("FONT_" + _font_key.upper(), str(_fn))))

_SUB_MAP = str.maketrans("₀₁₂₃₄₅₆₇₈₉₊₋", "0123456789+\u2212")
_SUP_MAP = str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻", "0123456789+\u2212")
# Liberation TTFs natively include ₀–₉ and ¹–⁹; only wrap runs containing missing glyphs (⁰, ₊, ₋, ⁺, ⁻).
_SUB_RE = re.compile(r"[₀₁₂₃₄₅₆₇₈₉₊₋]*[₊₋][₀₁₂₃₄₅₆₇₈₉₊₋]*")
_SUP_RE = re.compile(r"[⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻]*[⁰⁺⁻][⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻]*")
_SQL_START_RE = re.compile(
    r"^\s*(?:CREATE\s+TABLE|SELECT\s+|INSERT\s+INTO|UPDATE\s+|DELETE\s+FROM|ALTER\s+TABLE|PRAGMA\s+|WITH\s+)",
    re.I,
)
_SQL_CLAUSE_RE = re.compile(
    r"\s+(?=(?:FROM|LEFT\s+JOIN|INNER\s+JOIN|RIGHT\s+JOIN|JOIN|WHERE|GROUP\s+BY|ORDER\s+BY|HAVING|VALUES|SET|REFERENCES|PRIMARY\s+KEY|FOREIGN\s+KEY|CHECK\s*\())",
    re.I,
)


def _strip_sub_sup_for_glyphs(s: str) -> str:
    t = _SUB_RE.sub(lambda m: m.group(0).translate(_SUB_MAP), str(s))
    return _SUP_RE.sub(lambda m: m.group(0).translate(_SUP_MAP), t)


def _rich_math_html(s: str) -> str:
    esc = escape(str(s))
    esc = _SUB_RE.sub(lambda m: f"<sub>{m.group(0).translate(_SUB_MAP)}</sub>", esc)
    esc = _SUP_RE.sub(lambda m: f"<sup>{m.group(0).translate(_SUP_MAP)}</sup>", esc)
    return esc


def _is_sql_snippet(s: str) -> bool:
    return bool(_SQL_START_RE.match(str(s)))


def _wrap_code_lines(code_str: str, font: str, size: float, avail: float) -> list[str]:
    """Wrap SQL or code lines at logical clause/whitespace boundaries without altering tokens."""
    out: list[str] = []
    for raw_line in str(code_str).splitlines() or [""]:
        if not raw_line.strip():
            out.append("")
            continue
        if fm.stringWidth(raw_line, font, size) <= avail:
            out.append(raw_line)
            continue
        # For single-line SQL statements, split at logical clause boundaries first when helpful.
        lead_ws = raw_line[: len(raw_line) - len(raw_line.lstrip(" "))]
        cont_indent = lead_ws + ("  " if len(lead_ws) < 4 else "")
        segments = _SQL_CLAUSE_RE.split(raw_line) if _is_sql_snippet(raw_line) else [raw_line]
        for seg_idx, seg in enumerate(segments):
            prefix = "" if seg_idx == 0 else cont_indent
            candidate = (prefix + seg) if seg_idx > 0 else seg
            if fm.stringWidth(candidate, font, size) <= avail:
                out.append(candidate)
                continue
            wrapped = simpleSplit(seg.lstrip(" "), font, size, max(40.0, avail - fm.stringWidth(prefix, font, size)))
            for w_idx, wln in enumerate(wrapped):
                pref = lead_ws if (seg_idx == 0 and w_idx == 0) else cont_indent
                if fm.stringWidth(pref + wln, font, size) <= avail:
                    out.append(pref + wln)
                else:
                    # Hard character break only for an unbreakable overlong token
                    cur = pref
                    for ch in wln:
                        if fm.stringWidth(cur + ch, font, size) > avail and cur.strip():
                            out.append(cur)
                            cur = cont_indent + ch
                        else:
                            cur += ch
                    if cur:
                        out.append(cur)
    return out or [""]


W, H = A4
X = 63
R = W - X
B = R - X
C = W / 2
I = seed["institution"]
names = {"mini": "Course Mini Project", "caseStudy": "Case Study", "seminar": "Seminar Report"}


def _merge_dict_recursive(base_defaults: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    merged = copy.deepcopy(base_defaults)
    for k, v in override.items():
        if k in merged and isinstance(merged[k], dict) and isinstance(v, dict):
            merged[k] = _merge_dict_recursive(merged[k], v)
        elif v is not None:
            merged[k] = copy.deepcopy(v)
    return merged


def _deep_merge_defaults(base_defaults: dict[str, Any], override: Optional[dict[str, Any]]) -> dict[str, Any]:
    """Merge pinned template onto canonical seed defaults so older pinned revisions have all PDF keys."""
    if not isinstance(override, dict):
        return copy.deepcopy(base_defaults)
    merged = _merge_dict_recursive(base_defaults, override)
    # Guarantee the locked 6-paragraph acknowledgement and emphasis from canonical seed if older rev had 5
    if len(merged.get("mini", {}).get("acknowledgement", [])) != 6:
        merged["mini"]["acknowledgement"] = copy.deepcopy(base_defaults["mini"]["acknowledgement"])
    if not merged.get("mini", {}).get("acknowledgementEmphasis"):
        merged["mini"]["acknowledgementEmphasis"] = copy.deepcopy(base_defaults["mini"]["acknowledgementEmphasis"])
    if not merged.get("mini", {}).get("indexes"):
        merged["mini"]["indexes"] = copy.deepcopy(base_defaults["mini"]["indexes"])
    if not merged.get("mini", {}).get("subsectionCounts"):
        merged["mini"]["subsectionCounts"] = copy.deepcopy(base_defaults["mini"]["subsectionCounts"])
    return merged


def _resolve_brand_asset(asset_id: Optional[str], default_path: Path) -> Path:
    if asset_id and asset_id not in ("srit.png", "letterhead.png"):
        try:
            from portal.templates_repo import get_asset_path

            custom = get_asset_path(asset_id)
            if custom and Path(custom).exists():
                return Path(custom)
        except Exception:
            pass
    return default_path


class FieldOverflow(ValueError):
    """A constrained layout field, never a request to rewrite page prose."""

    def __init__(self, field, page, style, width):
        self.field, self.page, self.style, self.available_width = (
            field,
            page,
            style,
            width,
        )
        super().__init__(
            f"Cannot place {field} on page {page} ({style}, {width:.1f} pt available)."
        )


def fit(s, f, z, w, lower=8, *, field="single-line field", page=0, style="unknown"):
    if not s:
        return z
    m = min(z, z * w / max(0.01, fm.stringWidth(s, f, z)))
    if m < lower:
        raise FieldOverflow(field, page, style, w)
    return m


def require_glyphs(value, font):
    glyphs = fm.getFont(font).face.charToGlyph
    missing = next((ch for ch in value if not ch.isspace() and not glyphs.get(ord(ch))), None)
    if missing:
        raise ValueError(
            f"Unsupported character U+{ord(missing):04X}. Replace the character or select a compatible server font."
        )


def _sorted_missions(mission_map: dict[str, str]) -> list[tuple[str, str]]:
    def _key(item: tuple[str, str]) -> tuple[int, str]:
        m = re.search(r"(\d+)", item[0])
        return (int(m.group(1)) if m else 999, item[0])

    return sorted(mission_map.items(), key=_key)


def resolve_branch(d: dict[str, Any], tpl: dict[str, Any]) -> tuple[dict[str, Any], str, str]:
    code = str(d.get("branch") or "").strip().upper()
    if code == "CUSTOM":
        br = str(d.get("customBranch") or "").strip() or "Engineering"
        sp = str(d.get("customSpecialization") or "").strip()
        dept = str(d.get("customDepartment") or "").strip() or ("Department of " + br + (f" ({sp})" if sp else ""))
        vis = str(d.get("customVision") or "").strip() or (
            f"To evolve as a leading department in {br} by offering comprehensive teaching, "
            "practical engineering training, professional ethics, and social responsibility."
        )
        raw_m = str(d.get("customMission") or "").strip()
        if raw_m:
            lines = [ln.strip() for ln in raw_m.splitlines() if ln.strip()][:4]
            mis = {f"DM{i}": re.sub(r"^DM\s*\d+[:.)\s-]*", "", ln, flags=re.I) for i, ln in enumerate(lines, 1)}
        else:
            mis = {
                "DM1": f"Deliver strong theoretical and hands-on engineering foundations in {br} through outcome-based teaching and laboratory practice.",
                "DM2": "Promote research, emerging technologies, self-learning abilities, and ethical professional conduct among students.",
                "DM3": "Strengthen industry-institute interaction so students solve real-world engineering problems for societal benefit.",
            }
        words = [w[0].upper() for w in re.findall(r"[A-Za-z]+", br) if w.lower() not in ("and", "of", "in", "the", "for")]
        short = "".join(words[:4]) or "DEPT"
        return {"branch": br, "specialization": sp, "department": dept, "vision": vis, "mission": mis}, dept, short
    entry = copy.deepcopy(tpl["branches"][code])
    dept = str(d.get("customDepartment") or "").strip() or entry["department"]
    entry["department"] = dept
    return entry, dept, code


class PageOverflow(ValueError):
    """Carry the measured prose space left after all fixed elements are laid out."""

    def __init__(self, message, bottom, prose_height, limit):
        super().__init__(message)
        self.prose_ratio = max(0.35, min(0.95, 1 - (bottom - limit + 12) / max(1, prose_height)))


FRAME_BOTTOM = 778.0
# Centre of the 88-95% body-page vertical fill band that the page audit measures.
FILL_TARGET = 0.92
# Lower edge of that band.
FILL_FLOOR = 0.88
# Top of a heading's glyphs above its baseline, as a fraction of the font size.
ASCENT = 0.76


def frame_top(style):
    """Top of the usable frame the page audit measures for this style."""
    return 60.0 if style == "modern" else 48.0


def _fit_prose(measure, options, limit, message, target=754):
    # Prefer the original size. Only try smaller academic sizes on overflow.
    for size in (12, 11.5, 11):
        candidates = []
        choices = list(options)
        if size < 12:
            choices.append((round(size * 1.25, 1), 5.5))
        for lead, gap in choices:
            bottom, prose = measure(False, lead, gap, size)
            if bottom <= limit:
                candidates.append((abs(bottom - target), lead, gap))
        if candidates:
            _, lead, gap = min(candidates, key=lambda item: (item[0], abs(item[1] - 18)))
            return measure(True, lead, gap, size)[0]
    raise PageOverflow(message, bottom, prose, limit)


class Report:
    prose = "#1C3041"

    def __init__(self, d, total, template: Optional[dict[str, Any]] = None):
        self.file = io.BytesIO()
        self.c = Canvas(
            self.file, pagesize=A4, pageCompression=1, invariant=1,
            initialFontName="Sans", initialFontSize=10, initialLeading=12,
        )
        self.d = d
        self.total = total
        self.p = 0
        self.kind = d["kind"]
        self.style = d.get("style", DEFAULT_STYLE)
        self.tpl = _deep_merge_defaults(seed, template)
        self.inst = self.tpl["institution"]
        self.branch, self.dept, self.branch_code = resolve_branch(d, self.tpl)
        self.year = d["year"]
        self.name = d["student"]
        self.roll = d["roll"]
        self.title = d["title"]
        self.note = names[self.kind]
        self.logo_path = _resolve_brand_asset(self.inst.get("logoAssetId"), DEFAULT_LOGO_PATH)
        self.letterhead_path = _resolve_brand_asset(self.inst.get("letterheadAssetId"), DEFAULT_LETTERHEAD_PATH)
        self.c.setTitle(self.title)
        self.c.setAuthor(self.name)
        self.c.setSubject("SRIT | " + self.note)
        self.fig = 0
        self.table_no = 0

    def txt(self, x, y, s, font="Ser", size=12, col=N, align="l", limit=None):
        require_glyphs(s, font)
        if limit:
            size = fit(s, font, size, limit, 7, page=self.p, style=self.style)
        self.c.setFillColor(color(col))
        self.c.setFont(font, size)
        {"l": self.c.drawString, "c": self.c.drawCentredString, "r": self.c.drawRightString}[align](x, H - y, s)

    def mid(self, y, s, font="Ser", size=12, col=N, limit=B):
        self.txt(C, y, s, font, size, col, "c", limit)

    def rule(self, x, y, x2, col=L, th=0.65):
        self.c.setStrokeColor(color(col))
        self.c.setLineWidth(th)
        self.c.line(x, H - y, x2, H - y)

    def rect(self, x, y, w, h, col):
        self.c.setFillColor(color(col))
        self.c.rect(x, H - y - h, w, h, fill=1, stroke=0)

    def text(self, y, s, size=12, lead=18, x=X, w=B, font="Ser", col="#1C3041", draw=True, align=0):
        require_glyphs(_strip_sub_sup_for_glyphs(s), font)
        q = Paragraph(
            _rich_math_html(s),
            ParagraphStyle(
                "body",
                fontName=font,
                fontSize=size,
                leading=lead,
                textColor=color(col),
                alignment=align,
                spaceShrinkage=0.2,
            ),
        )
        _, h = q.wrap(w, 2000)
        if draw:
            q.drawOn(self.c, x, H - y - h)
        return y + h

    def logo(self, y, w):
        self.c.drawImage(str(self.logo_path), C - w / 2, H - y - w * 320 / 338, width=w, height=w * 320 / 338, mask="auto")

    def footer(self):
        if self.p > 1:
            self.rule(X, 790, R)
            self.txt(X, 808, self.inst["name"], "Sans", 8.5, S)
            self.txt(R, 808, f"{self.p:02d} / {self.total:02d}", "SansB", 9, N, "r")

    def _new_page(self, s, outline):
        if self.p:
            self.footer()
            self.c.showPage()
        self.p += 1
        key = "p" + str(self.p)
        self.c.bookmarkPage(key)
        if outline:
            self.c.addOutlineEntry(s, key, 0)

    def start(self, s, chapter="", outline=True):
        self._new_page(s, outline)
        if self.p == 1:
            return
        self.txt(X, 42, "SRIT", "SansB", 10, N)
        self.txt(X + 30, 42, self.note.upper(), "SansB", 8.3, T)
        self.txt(R, 42, self.branch_code + " / " + self.year, "SansB", 8.5, S, "r")
        self.rule(X, 54, R)
        self.rule(X, 54, X + 20, O, 1.8)
        y = 100
        z = 22 if len(s) < 45 else 19
        self.content_top = 100 - ASCENT * z
        if chapter:
            self.content_top = 85 - ASCENT * 9
            for j, line in enumerate(self.lines(chapter.upper(), "SansB", 9, B)):
                self.txt(X, 85 + j * 12, line, "SansB", 9, T)
            y = 114 + j * 12
        lines = self.lines(s, "SerB", z, B)
        for row in lines:
            self.txt(X, y, row, "SerB", z, N, limit=B)
            y += z + 3
        return y + 1

    def cover(self):
        self.start(self.title)
        self.rule(X, 43, R, N, 1.2)
        self.rule(C - 26, 43, C + 26, O, 2.6)
        self.mid(75, self.inst["name"].upper(), "SerB", 16.4)
        self.mid(96, f"{self.inst['status'].upper()}  /  {self.inst['location'].upper()}", "SansB", 8.8, T)
        self.logo(115, 80)
        if self.kind != "mini":
            self.mid(211, self.inst["addressLine"], "Sans", 9, S)
        self.mid(241, self.tpl[self.kind]["coverLine"], "It", 15, S)
        self.cover_title(self.title, 302, 31, N)
        self.rule(C - 23, 339, C + 23, O, 1.7)
        if self.kind == "mini":
            self.mid(378, "Submitted in partial fulfilment of the requirements", "It", 12.5, S)
            self.mid(395, "for the award of the degree of", "It", 12.5, S)
            self.mid(428, "BACHELOR OF TECHNOLOGY", "SerB", 15)
            self.mid(452, "in " + self.branch["branch"], "SerB", 14)
            if self.branch["specialization"]:
                self.mid(473, "(" + self.branch["specialization"] + ")", "SerB", 13, T)
            else:
                self.mid(473, self.d.get("course", ""), "Ser", 12, T)
        else:
            self.mid(392, self.d["course"], "SerB", 16)
            self.mid(417, self.d["classLine"], "Ser", 13, T)
        y = 519 if self.kind == "mini" else 477
        self.mid(y, "SUBMITTED BY", "SansB", 9, T)
        self.mid(y + 26, self.name + " (" + self.roll + ")", "SerB", 15)
        if self.d.get("guide") and self.kind != "caseStudy":
            self.mid(y + 66, "UNDER THE GUIDANCE OF", "SansB", 9, T)
            self.mid(y + 90, self.d["guide"], "SerB", 14)
            self.mid(y + 109, self.d.get("designation", ""), "Ser", 12, S)
        elif self.kind != "mini":
            self.mid(y + 82, "COURSE COORDINATOR", "SansB", 9, T)
            self.mid(y + 107, self.d["coordinator"], "SerB", 14)
        self.rule(X, 667, R)
        self.mid(698, self.dept, "SerB", 13, N, B)
        self.mid(721, "Affiliated to JNTUA  •  Approved by AICTE", "Sans", 9.5, S)
        self.mid(741, "NAAC ‘A’ Grade  •  NBA accreditation for EEE, ECE and CSE", "Sans", 9, S)
        self.mid(777, "ACADEMIC YEAR  " + self.year, "SansB", 10, T)
        self.rule(X, 799, R, N, 1.2)
        self.rule(C - 26, 799, C + 26, O, 2.6)

    def vision(self):
        y = self.start("Vision & Mission")
        for grp, entry in [("Institution", self.inst), ("Department", self.branch)]:
            self.txt(X, y + 9, grp + " vision and mission", "SerB", 14.5, T)
            self.rule(X, y + 17, R)
            y += 28
            for tag, body in [("Vision", entry["vision"]), *_sorted_missions(entry["mission"])]:
                if tag in ("M1", "DM1"):
                    self.txt(X, y + 9, "Mission", "SansB", 9.5, N)
                    y += 17
                label = tag.replace("DM", "DM ")
                self.txt(X, y + 11, label, "SansB", 9.5, N)
                y = self.text(y, body, 11.6, 14.7, X + 44, B - 44) + 6
            y += 16
        if y - 22 > 781:
            raise ValueError("Branch statements overflow on the vision page.")

    def sign(self, y, fields):
        for x, (title, name) in zip([X, C + 18], fields):
            self.rule(x, y, x + B / 2 - 18, S)
            self.txt(x, y + 20, title, "SansB", 10, T)
            if name:
                self.txt(x, y + 42, name, "SerB", 12, N, limit=B / 2 - 18)

    def dateplace(self, y):
        self.txt(X, y, "Place:", "SansB", 9, T)
        self.txt(X + 36, y, self.d["place"], limit=204)
        self.txt(C + 18, y, "Date:", "SansB", 9, T)
        if self.d.get("date"):
            self.txt(C + 52, y, self.d["date"])
        else:
            self.rule(C + 52, y + 2, R)

    def statement(self, kind, y, colour=False):
        """Use the supplied wording and style only trusted template placeholders."""
        values = {
            "titleUpper": self.title.upper(),
            "studentName": self.name,
            "rollNumber": self.roll,
            "assessmentLabel": self.d["assessment"],
            "academicYear": self.year,
        }

        def substitute(m):
            key = m[1]
            v = values[key]
            require_glyphs(v, "SerB")
            col = self.prose
            if colour and key == "titleUpper":
                col = "#B83220"
            if colour and key in ("rollNumber", "studentName"):
                col = "#084D93"
            return f'<font name="SerB" color="{col}">' + escape(v) + "</font>"

        text = re.sub(r"{{(\w+)}}", substitute, escape(self.tpl["mini"][kind]))
        para = Paragraph(
            text,
            ParagraphStyle(
                "statement",
                fontName="Ser",
                fontSize=13,
                leading=23,
                alignment=0,
                firstLineIndent=0,
                spaceShrinkage=0.2,
                textColor=color(self.prose),
            ),
        )
        _, height = para.wrap(B, 850)
        para.drawOn(self.c, X, H - y - height)
        return y + height

    def certificate(self):
        self.start("Certificate", outline=True)
        self.logo(133, 69)
        self.mid(233, self.inst["name"], "SerB", 17)
        self.mid(255, f"{self.inst['status']}  •  {self.inst['location']}  •  Affiliated to JNTUA  •  Approved by AICTE", "Sans", 9.4, S)
        self.rule(C - 21, 282, C + 21, O, 1.7)
        end = self.statement("certificate", 319)
        end = self.text(
            end + 18,
            "The project was prepared under the guidance of " + self.d["guide"] + " in the " + self.dept + ".",
            13,
            23,
            X,
            B,
            align=4,
        )
        if end > 575:
            raise ValueError("Certificate fields exceed the page. Shorten the title or guide details.")
        self.sign(632, [("Course Coordinator", self.d.get("coordinator")), ("Head of the Department", self.d.get("hod"))])
        self.txt(X, 691, self.d.get("designation", "") if self.d["guide"] == self.d["coordinator"] else "", "Ser", 11, S, limit=B / 2 - 18)
        self.txt(C + 18, 691, self.d.get("hodDesignation", ""), "Ser", 11, S, limit=B / 2 - 18)
        self.dateplace(736)

    def declare(self):
        self.start("Declaration")
        self.txt(X, 164, "PROJECT TITLE", "SansB", 9, T)
        y = self.text(178, self.title, 18, 23, font="SerB")
        self.rule(X, y + 18, R)
        end = self.statement("declaration", y + 56)
        if end > 500:
            raise ValueError("Declaration exceeds the page.")
        self.dateplace(541)
        self.rule(C + 18, 666, R, S)
        self.txt(C + 18, 686, "Course Mini Project Associate", "SansB", 10, T)
        self.txt(C + 18, 711, self.name, "SerB", 13, limit=B / 2 - 18)
        self.txt(C + 18, 732, self.roll, "Ser", 12)

    def ack(self):
        # Only the two named staff fields vary. The branch supplies the department.
        y0 = self.start("Acknowledgement") + 8
        t = self.tpl["mini"]
        fields = {"guideName": self.d["guide"], "hodName": self.d["hod"], "department": self.dept}

        def rich_text(template):
            # Mark up only the trusted seed before substituting escaped field values.
            s = escape(template)
            for phrase in t["acknowledgementEmphasis"]:
                phrase = escape(phrase)
                s = s.replace(phrase, '<font name="SerB">' + phrase + "</font>")
            return re.sub(r"{{(\w+)}}", lambda m: escape(fields[m[1]]), s)

        for s in [*fields.values(), *t["acknowledgement"]]:
            require_glyphs(s, "Ser")
            require_glyphs(s, "SerB")
        paras = [rich_text(tpl) for tpl in t["acknowledgement"]]
        items = []
        heights = []
        gap = 5
        for lead, gap in ((21, 11), (20, 10), (19.5, 10), (19, 9), (18, 8), (17, 7), (16, 6), (15, 5)):
            style = ParagraphStyle(
                "ack",
                fontName="Ser",
                fontSize=12,
                leading=lead,
                alignment=4,
                firstLineIndent=30,
                spaceShrinkage=0.2,
                textColor=color(self.prose),
            )
            items = [Paragraph(s, style) for s in paras]
            heights = [para.wrap(B, 800)[1] for para in items]
            if y0 + sum(heights) + gap * (len(items) - 1) <= 675:
                break
        else:
            raise ValueError("Shorten the guide or HOD name to fit the acknowledgement.")
        y = y0
        for para, height in zip(items, heights):
            para.drawOn(self.c, X, H - y - height)
            y += height + gap
        self.associate(713)

    def associate(self, y):
        self.rule(C + 18, y - 16, R)
        self.txt(R, y + 4, self.tpl["mini"]["signOff"], "SansB", 10.5, T, "r")
        self.txt(R, y + 27, self.name + " (" + self.roll + ")", "SerB", 12, N, "r", B * 0.6)

    def lines(self, value, font, size, width):
        """Measure with the drawing font, splitting an overwide token without elision."""
        result = []
        for line in simpleSplit(str(value), font, size, width):
            while fm.stringWidth(line, font, size) > width + 1e-6:
                lo, hi = 0, len(line)
                while hi - lo > 1:
                    mid = (lo + hi) // 2
                    if fm.stringWidth(line[:mid], font, size) <= width:
                        lo = mid
                    else:
                        hi = mid
                if not lo:
                    raise FieldOverflow("unbreakable glyph", self.p, self.style, width)
                result.append(line[:lo])
                line = line[lo:]
            result.append(line)
        return result or [""]

    def cover_title(self, title, center, maximum, col):
        # Keep the original two-line preference. Use additional lines in the
        # reserved title band before failing, without moving adjacent metadata.
        for count in (2, 3, 4):
            for size in range(maximum, 13, -1):
                rows = self.lines(title, "SerB", size, B)
                lead = size + 2
                if len(rows) <= count and (len(rows) - 1) * lead + size <= 66:
                    for j, row in enumerate(rows):
                        self.mid(
                            center + (j - (len(rows) - 1) / 2) * lead,
                            row,
                            "SerB",
                            size,
                            col,
                        )
                    return
        raise FieldOverflow("cover title", self.p, self.style, B)

    def measured_rows(self, entries, width, available, maximum, cap, field):
        # Each extra line is charged to its own row. Only retry this grid.
        size = maximum
        while size >= 9.5:
            lead = size * 1.15
            wrapped = [self.lines(title, font, size, width) for title, font in entries]
            spare = available - sum(len(lines) * lead for lines in wrapped)
            if spare + 1e-6 >= len(entries) * 0.8:
                pad = min(cap - lead, spare / len(entries))
                for lines in wrapped:
                    height = len(lines) * lead + pad
                    yield lines, size, height, pad / 2 + size, lead
                return
            size = max(9.5, size - 0.5) if size > 9.5 else 0
        raise FieldOverflow(field, self.p, self.style, width)

    def indexes(self, figures, tables, units, compact=False):
        """Build clickable lists from the actual caption, table and page sequence."""
        if not figures or not tables or not units:
            raise ValueError(
                "The project needs illustrations, tabulated information and units or notation."
            )
        y = self.contents_bottom + 6 if compact else self.start("List of Figures")
        unit_text = "  •  ".join(
            symbol + " (" + unit + ")" for symbol, unit, _ in units
        )
        unit_rows = [["Symbol", "Unit or notation", "Use in this project"]] + units
        widths = [0.16, 0.31, 0.53]
        unit_h = (
            self.text(0, unit_text, 10, 12, draw=False)
            if compact
            else self.table(0, unit_rows, False, widths)
        )
        available = 778 - y - unit_h - (60 if compact else 90)
        grid = self.measured_rows(
            [(title, "Ser") for _, title in [*figures, *tables]],
            B - 90,
            available,
            10 if compact else 11.8,
            17 if compact else 28,
            "figure/table list",
        )
        for idx, (label, entries) in enumerate(
            [("Figure", figures), ("Table", tables)]
        ):
            if idx or compact:
                if not compact:
                    y += 17
                self.txt(
                    X,
                    y + 13,
                    "List of " + label + "s",
                    "SerB",
                    12 if compact else 15,
                    T,
                )
                y += 20 if compact else 28
            for index, (num, title) in enumerate(entries, 1):
                lines, z, step, baseline, lead = next(grid)
                self.txt(X, y + baseline, f"{label} {index}", "SerB", z, T)
                for j, line in enumerate(lines):
                    self.txt(X + 55, y + baseline + j * lead, line, "Ser", z, N)
                self.txt(R - 5, y + baseline, str(num), "SerB", z, T, "r")
                self.c.linkRect(
                    "", f"p{num}", (X, H - y - step, R, H - y), relative=0, thickness=0
                )
                y += step
                self.rule(X, y, R, L, 0.4)
        if not compact:
            y += 17
        self.txt(X, y + 13, "Units", "SerB", 12 if compact else 15, T)
        y += 20 if compact else 28
        if compact:
            y = self.text(y, unit_text, 10, 12)
        else:
            y = self.table(y, unit_rows, True, widths)
        if y > 780:
            raise FieldOverflow("units", self.p, self.style, B)

    def contents(self, rows, compact=False):
        y = self.start("Contents") + 4
        self.rect(X, y, B, 26, N)
        self.txt(X + 12, y + 17, "SECTION", "SansB", 9, "#ffffff")
        self.txt(R - 12, y + 17, "PAGE", "SansB", 9, "#ffffff", "r")
        y += 26
        grid = self.measured_rows(
            [(t, "SerB" if major else "Ser") for t, _, major in rows],
            B - 74,
            (self.contents_limit if compact else 770) - y,
            12,
            27,
            "contents",
        )
        for title, num, major in rows:
            lines, z, step, baseline, lead = next(grid)
            font = "SerB" if major else "Ser"
            if major:
                self.rect(X, y, B, step, "#E9F2F3")
            for j, line in enumerate(lines):
                self.txt(
                    X + (12 if major else 26), y + baseline + j * lead, line, font, z, N
                )
            self.txt(R - 14, y + baseline, str(num), "SansB", 9.6, T, "r")
            self.c.linkRect(
                "", f"p{num}", (X, H - y - step, R, H - y), relative=0, thickness=0
            )
            y += step
            self.rule(X, y, R, L, 0.4)
        self.contents_bottom = y

    @staticmethod
    def table_widths(rows, widths):
        if not rows or not rows[0] or any(len(row) != len(rows[0]) for row in rows):
            raise ValueError("Every table row must match its header.")
        parts = widths or [1 / len(rows[0])] * len(rows[0])
        if (len(parts) != len(rows[0]) or
                any(not isinstance(w, (int, float)) or not 0.05 <= w <= 1 for w in parts) or
                not math.isclose(sum(parts), 1, abs_tol=0.001)):
            raise ValueError("Table column widths must fit the printable area.")
        return parts

    def table(self, y, rows, draw=True, widths=None, fields=False, *, tight=False):
        padding = 3 if tight else 6
        parts = self.table_widths(rows, widths)
        for i, row in enumerate(rows):
            heads = i == 0 and not fields
            content = []
            for j, (frac, value) in enumerate(zip(parts, row)):
                value = str(value)
                is_code = (not heads) and _is_sql_snippet(value)
                if is_code:
                    font = "Mono"
                    size = 8.4
                    avail = B * frac - 16
                    ls = _wrap_code_lines(value, font, size, avail)
                    while any(fm.stringWidth(v, font, size) > B * frac - 12 for v in ls) and size > 7.4:
                        size -= 0.3
                        ls = _wrap_code_lines(value, font, size, avail)
                else:
                    font = "SansB" if heads or (fields and j == 0) else "Ser"
                    size = 9.3 if font == "SansB" else 11.2
                    avail = B * frac - 16
                    ls = simpleSplit(value, font, size, avail)
                    while any(fm.stringWidth(v, font, size) > B * frac - 12 for v in ls) and size > 8.0:
                        size -= 0.4
                        ls = simpleSplit(value, font, size, avail)
                    if any(fm.stringWidth(v, font, size) > B * frac - 12 for v in ls):
                        raise ValueError("Please shorten the table value " + value[:20])
                line_step = 11.8 if is_code else 13.0
                content.append((ls, font, size, line_step))
            h = 2 * padding + max(1, max(len(k[0]) * k[3] for k in content))
            if draw:
                self.rect(X, y, B, h, N if heads else (F if i % 2 == 1 else "#FCFDFD"))
                x = X
                for (ls, font, size, line_step), frac in zip(content, parts):
                    for k, text in enumerate(ls):
                        self.txt(x + 8, y + padding + 9 + k * line_step, text, font, size, "#FFFFFF" if heads else N)
                    x += frac * B
                self.rule(X, y + h, R, L, 0.45)
            y += h
        return y

    def equation(self, y, s, draw=True):
        require_glyphs(_strip_sub_sup_for_glyphs(s), "SerB")
        q = Paragraph(
            _rich_math_html(s),
            ParagraphStyle(
                "eq",
                fontName="SerB",
                fontSize=13.0,
                leading=17.5,
                textColor=color(N),
                alignment=1,
            ),
        )
        _, th = q.wrap(B - 28, 300)
        box_h = max(40.0, th + 18.0)
        if draw:
            self.rect(X, y, B, box_h, "#E9F3F3")
            self.rect(X, y, 2.8, box_h, T)
            q.drawOn(self.c, X + 14, H - y - (box_h + th) / 2.0)
        return y + box_h

    def code_block(self, y, code_str, label="", draw=True):
        """Render SQL or source code in a crisp monospaced block with logical line breaks."""
        require_glyphs(code_str, "Mono")
        size = 8.7
        line_h = 12.2
        avail = B - 22
        lines = _wrap_code_lines(code_str, "Mono", size, avail)
        while any(fm.stringWidth(ln, "Mono", size) > avail + 0.5 for ln in lines) and size > 7.6:
            size -= 0.3
            lines = _wrap_code_lines(code_str, "Mono", size, avail)
        headings = self.lines(str(label).upper(), "SansB", 9, avail) if label else []
        hdr_h = 16.0 + 11*(len(headings)-1) if label else 0.0
        box_h = 14.0 + hdr_h + max(1, len(lines)) * line_h
        if draw:
            self.rect(X, y, B, box_h, "#F3F6F8")
            self.rect(X, y, 2.8, box_h, T)
            cy = y + 13.0
            if label:
                for j, line in enumerate(headings):
                    self.txt(X + 11, cy + j*11, line, "SansB", 9, T)
                self.rule(X + 11, cy + hdr_h - 11.5, R - 10, L, 0.45)
                cy += hdr_h
            for k, ln in enumerate(lines):
                if ln:
                    self.txt(X + 11, cy + k * line_h, ln, "Mono", size, N)
        return y + box_h

    def figure(self, key, y, height, labels):
        graphic(self.c, key, X, H - y - height, B, height, labels)

    def body(self, page):
        caption, chapter, blocks = page
        y0 = self.start(caption, chapter)

        tight = False
        vertical_flows = {}

        def layout(draw, lead, gap, size):
            prose = 0
            y = y0
            if tight:
                lead = max(lead, size * 1.25)
            table_number, figure_number = self.table_no, self.fig
            for k, block in enumerate(blocks):
                typ, *params = block
                s = params[0]
                if k:
                    y += gap * (0.64 if blocks[k - 1][0] == "h" else 1.15 if typ == "h" else 1)
                if typ == "h":
                    h_lines = self.lines(str(s), "SerB", 14, B)
                    if len(h_lines) == 1:
                        if draw:
                            self.txt(X, y + 15, s, "SerB", 14, T, limit=B)
                        y += 19
                    else:
                        for hi, hln in enumerate(h_lines):
                            if draw:
                                self.txt(X, y + 15 + hi * 17, hln, "SerB", 14, T, limit=B)
                        y += 19 + (len(h_lines) - 1) * 17
                elif typ == "p":
                    start = y
                    y = self.text(y, s, size, lead, draw=draw)
                    prose += y - start
                elif typ == "eq":
                    y = self.equation(y, s, draw=draw)
                elif typ == "code":
                    lbl = str(params[1]) if len(params) > 1 and params[1] else ""
                    y = self.code_block(y, s, label=lbl, draw=draw)
                elif typ == "fig":
                    payload = params[2] if len(params) > 2 else None
                    gh = figure_height(s, payload, width=B)
                    if k in vertical_flows:
                        gh = vertical_flows[k]
                    if draw:
                        if s == "flow" and isinstance(payload, list):
                            for label in payload:
                                require_glyphs(str(label), "SansB")
                        elif s in ("architecture", "bar", "compare", "er", "line", "state") and isinstance(payload, dict):
                            for val in payload.values():
                                if isinstance(val, str):
                                    require_glyphs(val, "SansB")
                                elif isinstance(val, list):
                                    for it in val:
                                        if isinstance(it, dict):
                                            for sub in it.values():
                                                if isinstance(sub, str):
                                                    require_glyphs(sub, "SansB")
                                                elif isinstance(sub, list):
                                                    for item_s in sub:
                                                        require_glyphs(str(item_s), "SansB")
                                        elif isinstance(it, (list, tuple)):
                                            for sub in it:
                                                require_glyphs(str(sub), "SansB")
                                        else:
                                            require_glyphs(str(it), "SansB")
                        self.figure(s, y, gh, payload)
                    figure_number += 1
                    if draw:
                        self.fig = figure_number
                    y += gh + (4 if tight else 7)
                    y = self.text(
                        y,
                        "Figure " + str(figure_number) + ". " + params[1],
                        10.5,
                        12 if tight else 13.2,
                        font="It",
                        col=S,
                        draw=draw,
                    )
                elif typ == "table":
                    raw_title = str(params[2]).strip() if len(params) > 2 and params[2] else ""
                    if self.kind == "mini" or raw_title:
                        title = raw_title or " / ".join(s[0])
                        table_number += 1
                        if draw:
                            self.table_no = table_number
                        caption_text = f"Table {table_number}. {title}"
                        y = self.text(y, caption_text, 11, 12.5 if tight else 13.5, font="It", col=S, draw=draw) + (
                            4 if tight else 5.5
                        )
                    y = self.table(y, s, draw, params[1] if len(params) > 1 else None, tight=tight)
                elif typ == "photo_slot":
                    if draw:
                        self.txt(X, y + 13, s, "SerB", 13, T)
                        self.c.saveState()
                        self.c.setLineWidth(0.65)
                        self.c.setStrokeColor(color(L))
                        for px in (X, C + 6):
                            self.c.rect(px, H - y - 112, B / 2 - 6, 89, fill=0, stroke=1)
                        self.c.restoreState()
                    y += 112
                elif typ == "ref":
                    y_start = y
                    if draw:
                        self.txt(X, y + 12, s, "SansB", 10.3, T)
                    y = self.text(y, params[1], 11.3, 14, X + 26, B - 26, "SerB", draw=draw)
                    if len(params) > 2 and params[2]:
                        y = self.text(y + 2, params[2], 9.4, 12, X + 26, B - 26, "Sans", T, draw=draw)
                    if draw and len(params) > 2 and str(params[2]).startswith("https://"):
                        self.c.linkURL(params[2], (X + 26, H - y - 2, R, H - y_start + 3), relative=0, thickness=0)
                else:
                    raise ValueError("Invalid content type")
            return y, prose

        # V10 measured scholarly rhythm: stay within natural academic leading (14.8-20.0pt)
        # targeting 88-95% frame fill (y~754) without artificial stretching.
        options = [
            (20.0, 17),
            (19.4, 16),
            (19.0, 15),
            (18.5, 14.5),
            (18.0, 14),
            (17.5, 12.5),
            (17.0, 11),
            (16.5, 9.5),
            (16.0, 8),
            (15.4, 7),
            (14.8, 6),
        ]
        message = f"Content on page {self.p} is too long. Shorten it and regenerate."
        # A page with spare room can show a flow diagram from top to bottom,
        # giving each step a wider, more readable label.
        top = getattr(self, "content_top", y0)
        frame = FRAME_BOTTOM - frame_top(self.style)
        target = min(754, top + FILL_TARGET * frame)
        for k, block in enumerate(blocks):
            if block[0] == "fig" and block[1] == "flow" and len(block) > 3:
                payload = block[3]
                if not isinstance(payload, (list, tuple)) or not 3 <= len(payload) <= 5:
                    continue
                bottom, _ = layout(False, 20.0, 17, 12)
                # Judge spare room on the audited frame, so every style applies the same 88% rule.
                if (bottom - top) / frame >= FILL_FLOOR:
                    continue
                from .graphics import vertical_flow_height

                horizontal = figure_height("flow", payload, width=B)
                preferred = vertical_flow_height(payload, width=B)
                n = len(payload)
                wrapped = any(len(simpleSplit(str(label).strip(), "SansB", 10.5, 265)) > 1 for label in payload)
                card = 32 if wrapped else 28
                minimum = max(round((24 + n * card + (n - 1) * 12) * B / 460.0, 1), horizontal + 20)
                chosen = preferred if bottom + preferred - horizontal <= 774 else horizontal + 768 - bottom
                if chosen >= minimum:
                    try:
                        for label in payload:
                            lines = simpleSplit(str(label).strip(), "SansB", 10.5, 265)
                            if not lines or len(lines) > 2 or any(
                                fm.stringWidth(z, "SansB", 10.5) > 265.1 for z in lines
                            ):
                                raise ValueError("Label needs horizontal layout")
                    except ValueError:
                        continue
                    vertical_flows[k] = chosen
        try:
            y = _fit_prose(layout, options, 774, message, target)
        except PageOverflow:
            # Dry runs draw nothing. Reflow the affected page before any prose repair.
            if not any(block[0] in ("fig", "table") for block in blocks):
                raise
            tight = True
            y = _fit_prose(layout, [(14.8, 4), (14, 3.5), (13.8, 3)], 774, message, target)
        if y > 777:
            raise ValueError("Page overflow.")

    def course(self):
        d = self.d
        fields = self.tpl[self.kind]["fields"]
        y = self.start("Course and presentation details" if self.kind == "seminar" else "Course details")
        pairs = [(label, d[key]) for key, label in fields]
        y = self.table(y + 10, pairs, True, [0.397, 0.603], True)
        return y

    def signatures(self, refs):
        y = self.start("2. Evaluation Parameters" if self.kind == "seminar" else "Evaluation Parameters")
        rubric = self.d.get("rubric") or self.tpl[self.kind]["rubric"]
        rows = [self.tpl["evaluationColumns"]] + [[r[0], str(r[1]), ""] for r in rubric]
        y = self.table(y, rows, True, [0.56, 0.16, 0.28])
        self.txt(X, y + 36, "Faculty Feedback / Remarks", "SerB", 14, T)
        for gap in (65, 94):
            self.rule(X, y + gap, R)
        self.txt(X, y + 131, "References", "SerB", 14, T)
        y_ref_top = y + 143
        chosen = None
        for r_sz, r_lead, r_gap in ((10.7, 13.5, 6), (10.0, 12.6, 5), (9.4, 11.8, 4), (8.8, 11.0, 3.5)):
            yy = y_ref_top
            for i, ref in enumerate(refs):
                yy = self.text(yy, f"[{i + 1}]  " + ref, r_sz, r_lead, draw=False) + r_gap
            if yy <= 684:
                chosen = (r_sz, r_lead, r_gap)
                break
        if chosen is None:
            raise ValueError("Shorten the reference list or evaluation criteria to keep signatures together.")
        r_sz, r_lead, r_gap = chosen
        y = y_ref_top
        for i, ref in enumerate(refs):
            initial = y
            y = self.text(y, f"[{i + 1}]  " + ref, r_sz, r_lead) + r_gap
            if "https://" in ref:
                self.c.linkURL("https://" + ref.split("https://", 1)[1], (X, H - y, R, H - initial), relative=0, thickness=0)
        if self.kind == "caseStudy":
            self.dateplace(700)
        self.sign(752, [(z, "") for z in self.tpl["signatureLabels"]])

    def photos(self, photos):
        self.start(self.tpl["seminar"]["photoLabel"])
        # Use the whole printable region for an unpaired final photograph.
        slot = 625 if len(photos) == 1 else 298
        for i, data in enumerate(photos):
            pic = ImageReader(io.BytesIO(data))
            self.c.drawImage(pic, X, H - 132 - i * 327 - slot, width=B, height=slot,
                             preserveAspectRatio=True, anchor="c", mask="auto")
            # The embedded stream is complete; free the decoded pixels now.
            pic._data = None
            pic._image.close()

    def finish(self):
        if self.p != self.total:
            raise ValueError(f"Page count mismatch, got {self.p} of {self.total}")
        self.footer()
        self.c.save()
        return self.file.getvalue()


def render(d: dict[str, Any], plan: dict[str, Any], template: Optional[dict[str, Any]] = None) -> bytes:
    """Content and page boundaries are decided before PDF layout."""
    kind = d["kind"]
    body = plan["body"]
    d = {**d, "title": plan["title"]}
    style = d.get("style", DEFAULT_STYLE)
    if style == "classic":
        from portal.pdf_engine.classic import ClassicReport

        engine = ClassicReport
    elif style == "original":
        from portal.pdf_engine.original import OriginalReport

        engine = OriginalReport
    elif style == "modern":
        engine = Report
    else:
        raise ValueError("Choose Modern, SRIT Classic or SRIT Original.")

    merged_tpl = _deep_merge_defaults(seed, template)
    if kind == "mini":
        r = engine(d, d["pages"], template=merged_tpl)
        r.cover()
        r.vision()
        r.certificate()
        r.declare()
        r.ack()
        r.body(("Abstract", "", plan["abstract"]))
        compact = d["pages"] == 12
        index_page = 7 if compact else 8
        rows = [("Abstract", 6, True)] + [(label, index_page, True) for label in merged_tpl["mini"]["indexes"]]
        figures: list[tuple[int, str]] = []
        tables: list[tuple[int, str]] = []

        def collect(page_num, blocks):
            for b in blocks:
                if b[0] == "fig":
                    figures.append((page_num, b[2]))
                if b[0] == "table":
                    table_title = b[3] if len(b) > 3 else " / ".join(b[1][0])
                    tables.append((page_num, table_title))

        collect(6, plan["abstract"])
        for i, (title, chapter, blocks) in enumerate(body, index_page + 1):
            if not chapter:
                rows.append((title, i, True))
            if chapter and not chapter.endswith("continued"):
                rows.append((chapter + "  " + title, i, True))
            for b in blocks:
                if b[0] == "h":
                    rows.append((b[1], i, b[1] == "References"))
            collect(i, blocks)
        if compact:
            unit_text = "  •  ".join(
                symbol + " (" + unit + ")" for symbol, unit, _ in plan["units"]
            )
            reserve = 66 + r.text(0, unit_text, 10, 12, draw=False)
            reserve += sum(
                0.8 + 9.5 * 1.15 * len(r.lines(t, "Ser", 9.5, B - 90))
                for _, t in [*figures, *tables]
            )
            r.contents_limit = min(554, 778 - reserve)
        r.contents(rows, compact)
        r.indexes(figures, tables, plan["units"], compact)
        for pg in body:
            r.body(pg)
    else:
        photos = d.get("photos", [])
        total = len(body) + 2 + math.ceil(len(photos) / 2)
        r = engine(d, d["pages"] if kind == "caseStudy" else total, template=merged_tpl)
        r.cover()
        y = r.course()
        first, _, parts = body[0]
        y += 26
        if kind == "seminar":
            first = "1. " + first
        for line in r.lines(first, "SerB", 15, B):
            r.txt(X, y + 14, line, "SerB", 15, T)
            y += 18
        y += 12
        if any(b[0] != "p" for b in parts):
            raise ValueError("Start the report with text.")
        opening = y

        def opening_layout(draw, lead, gap, size):
            pos = opening
            for b in parts:
                pos = r.text(pos, b[1], size, lead, draw=draw) + gap
            return pos, pos - opening - gap * len(parts)

        _fit_prose(opening_layout, ((18, 11), (17.3, 11), (17, 9), (16.5, 8), (16, 7), (15.5, 6)),
                   780, "Shorten the opening summary to fit below the course table.")
        for index, pg in enumerate(body[1:], 1):
            if kind == "seminar" and not photos and index == len(body) - 1:
                pg = (pg[0], pg[1], list(pg[2]) + [("photo_slot", merged_tpl["seminar"]["photoLabel"])])
            r.body(pg)
        for j in range(0, len(photos), 2):
            r.photos(photos[j : j + 2])
        r.signatures(plan["refs"])
    return r.finish()


def get_pdf_page_count(pdf_bytes: bytes) -> int:
    with pdf_lock:
        doc = pdfium.PdfDocument(pdf_bytes)
        try:
            return len(doc)
        finally:
            doc.close()


def rasterize_pdf_page(pdf_bytes: bytes, page_index: int, scale: float = 1.65) -> bytes:
    """Rasterize one exact page (0-indexed) directly from immutable PDF bytes into PNG bytes."""
    with pdf_lock:
        doc = pdfium.PdfDocument(pdf_bytes)
        try:
            if page_index < 0 or page_index >= len(doc):
                raise IndexError("Page out of range")
            page = doc[page_index]
            bitmap = page.render(scale=scale)
            try:
                buf = io.BytesIO()
                bitmap.to_pil().save(buf, "PNG", compress_level=3)
                return buf.getvalue()
            finally:
                bitmap.close()
                page.close()
        finally:
            doc.close()


def rasterize_pdf_pages(pdf_bytes: bytes, scale: float = 1.65) -> list[str]:
    """Rasterize all pages from immutable PDF bytes into base64 PNG strings."""
    with pdf_lock:
        doc = pdfium.PdfDocument(pdf_bytes)
        pngs: list[str] = []
        try:
            for page in doc:
                bitmap = page.render(scale=scale)
                try:
                    buf = io.BytesIO()
                    bitmap.to_pil().save(buf, "PNG", compress_level=3)
                    pngs.append(base64.b64encode(buf.getvalue()).decode())
                finally:
                    bitmap.close()
                    page.close()
        finally:
            doc.close()
    return pngs
