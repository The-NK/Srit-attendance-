"""The traditional SRIT print layout. All three formats reuse the Modern content plan."""
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import Paragraph

from portal.pdf_engine.graphics import F, L, N, O, S, T, graphic
from portal.pdf_engine.report import (
    B,
    C,
    H,
    R,
    W,
    X,
    Report,
    _is_sql_snippet,
    _rich_math_html,
    _sorted_missions,
    _strip_sub_sup_for_glyphs,
    _wrap_code_lines,
    color,
    fm,
    require_glyphs,
    simpleSplit,
)

INK = "#201D1B"
WINE = "#722521"
JADE = "#235237"
BRICK = "#952C22"
BLUE = "#1D4967"
GOLD = "#AD8750"
SOFT = "#CFC1AC"
MUTED = "#564D44"
PAPER = "#F9F6EF"
PALETTE = {N: INK, T: WINE, O: GOLD, L: SOFT, S: MUTED, F: PAPER, "#1C3041": INK}
SERIFS = {"SansB": "SerB", "Sans": "Ser"}


class ClassicReport(Report):
    """Traditional academic cover, centred headings, ruled tables, restrained page folios."""

    prose = INK

    def txt(self, x, y, s, font="Ser", size=12, col=N, align="l", limit=None):
        if font in SERIFS:
            size = min(13, size + 1.2)
        super().txt(x, y, s, SERIFS.get(font, font), size, PALETTE.get(col, col), align, limit)

    def text(self, y, s, size=12, lead=18, x=X, w=B, font="Ser", col="#1C3041", draw=True, align=0):
        if align == 0:
            if font == "Ser" and size >= 11.5:
                align = 4
            elif font == "It":
                align = 1
        return super().text(y, s, size, lead, x, w, SERIFS.get(font, font), PALETTE.get(col, col), draw, align)

    def rule(self, x, y, x2, col=L, th=0.65):
        super().rule(x, y, x2, PALETTE.get(col, col), th)

    def outline(self, x, y, w, h, colour=GOLD, width=0.55):
        self.c.setLineWidth(width)
        self.c.setStrokeColor(color(colour))
        self.c.rect(x, H - y - h, w, h, stroke=1, fill=0)

    def divider(self, y, span=63):
        self.rule(C - span, y, C - 7, GOLD, 0.6)
        self.rule(C + 7, y, C + span, GOLD, 0.6)
        self.c.saveState()
        self.c.translate(C, H - y)
        self.c.rotate(45)
        self.c.setFillColor(color(WINE))
        self.c.rect(-2, -2, 4, 4, stroke=0, fill=1)
        self.c.restoreState()

    def footer(self):
        if self.p == 1:
            return
        self.mid(808, str(self.p), "Ser", 11, INK)
        self.rule(C - 48, 804, C - 15, SOFT, 0.6)
        self.rule(C + 15, 804, C + 48, SOFT, 0.6)

    def start(self, s, chapter="", outline=True):
        self._new_page(s, outline)
        if self.p == 1:
            return
        heading = s.upper()
        if chapter:
            prefix = chapter.split("/")[0].strip().upper()
            heading = prefix + " · " + heading
            if "continued" in chapter:
                heading += " (continued)"
        lines = [heading]
        size = 14
        for size in (17, 16, 15, 14):
            lines = simpleSplit(heading, "SerB", size, B)
            if len(lines) == 1:
                break
        if len(lines) > 2:
            raise ValueError("Shorten the section title.")
        y = 74 if len(lines) == 1 else 62
        for line in lines:
            self.mid(y, line, "SerB", size, INK)
            y += size + 4
        self.divider(y - 6)
        return y + 15

    def title_block(self, title, y, quoted=False):
        if quoted and not title.startswith(("“", '"')):
            title = "“" + title + "”"
        lines = [title]
        size = 15
        for size in range(27, 14, -1):
            lines = simpleSplit(title, "SerB", size, B)
            if len(lines) <= 2 and all(fm.stringWidth(t, "SerB", size) <= B for t in lines):
                break
        if len(lines) > 2:
            raise ValueError("Please use a shorter title.")
        for i, t in enumerate(lines):
            self.mid(y + (i - (len(lines) - 1) / 2) * (size + 4), t, "SerB", size, BRICK)

    def letterhead(self):
        left = 47
        width = W - 2 * left
        self.outline(left, 49, width, 75, WINE, 0.85)
        self.c.drawImage(str(self.logo_path), left + 6, H - 116, width=62, height=62 * 320 / 338, mask="auto")
        self.rect(left + 74, 49, 0.65, 75, WINE)
        x = C + 37
        self.txt(x, 71, self.inst["name"], "SerB", 19, INK, "c", width - 89)
        self.txt(x, 85, self.inst["status"].upper(), "SerB", 9, WINE, "c")
        self.txt(x, 100, self.inst["addressLine"], "Ser", 11, INK, "c", width - 90)
        self.rule(left + 89, 105, W - left - 15, GOLD, 0.45)
        self.txt(x, 117, self.inst["letterheadLine"], "SerB", 9, WINE, "c", width - 89)

    def affiliation(self):
        self.mid(633, self.dept.upper(), "SerB", 13.1, BLUE, 474)
        self.rule(X + 26, 649, R - 26, SOFT, 0.6)
        self.mid(676, self.inst["name"].upper(), "SerB", 15.5, WINE)
        self.mid(697, f"({self.inst['status'].upper()}) {self.inst['location'].upper()} – 515701", "SerB", 11.7, WINE)
        self.mid(718, "Affiliated to JNTUA  •  Approved by AICTE", "Ser", 10, MUTED)
        self.mid(732, "NAAC ‘A’ Grade  •  NBA accreditation for EEE, ECE and CSE", "Ser", 10, MUTED)
        self.mid(769, "Academic Year " + self.year, "SerB", 14, JADE)

    def author(self, y):
        self.mid(y, "by", "It", 13)
        self.mid(y + 24, self.name + " (" + self.roll + ")", "SerB", 15.5, INK)

    def guide(self, y):
        self.mid(y, "Under the Guidance of", "It", 13, INK)
        self.mid(y + 23, self.d["guide"], "SerB", 15, BLUE)
        self.mid(y + 41, self.d.get("designation", ""), "Ser", 12, INK)

    def cover(self):
        self.start(self.title)
        self.outline(32, 32, W - 64, H - 64, WINE, 0.9)
        self.outline(36, 36, W - 72, H - 72, GOLD, 0.4)
        if self.kind == "mini":
            self.mid(83, self.tpl["mini"]["coverLine"], "It", 16)
            self.title_block(self.title, 140)
            self.divider(178)
            self.mid(205, "Submitted in partial fulfilment of the requirements", "It", 13)
            self.mid(224, "for the award of the degree of", "It", 13)
            self.mid(256, "BACHELOR OF TECHNOLOGY", "SerB", 17, WINE)
            self.mid(276, "in", "It", 13)
            self.mid(299, self.branch["branch"].upper(), "SerB", 15.4, JADE)
            if self.branch["specialization"]:
                self.mid(320, "(" + self.branch["specialization"].upper() + ")", "SerB", 14, JADE)
            elif self.d.get("course"):
                self.mid(320, self.d["course"], "SerB", 13, JADE)
            self.author(353)
            self.guide(413)
            self.logo(486, 110)
        else:
            self.letterhead()
            self.mid(169, self.tpl[self.kind]["coverLine"], "It", 17)
            self.title_block(self.title, 225, True)
            self.divider(263)
            self.author(295)
            self.mid(350, self.d["classLine"], "SerB", 13.5, JADE)
            self.mid(372, self.d["course"], "Ser", 13, INK)
            if self.kind == "seminar":
                self.guide(407)
            else:
                self.mid(413, "Course Coordinator", "It", 13)
                self.mid(437, self.d["coordinator"], "SerB", 15, BLUE)
            self.logo(480, 112)
        self.affiliation()

    def vision(self):
        start = self.start("Vision & Mission")

        def lay(draw, lead, space):
            y = start
            for label, entry in [("Institution", self.inst), ("Department", self.branch)]:
                if draw:
                    self.mid(y + 12, label.upper() + " VISION AND MISSION", "SerB", 14, WINE)
                y += 25
                if draw:
                    self.txt(X, y + 11, "Vision", "SerB", 12, INK)
                y += 16
                y = self.text(y, entry["vision"], 12, lead, draw=draw) + space
                if draw:
                    self.txt(X, y + 11, "Mission", "SerB", 12, INK)
                y += 17
                for tag, paragraph in _sorted_missions(entry["mission"]):
                    if draw:
                        self.txt(X, y + 11, tag.replace("DM", "DM "), "SerB", 11.4, JADE)
                    y = self.text(y, paragraph, 12, lead, X + 39, B - 39, draw=draw) + space
                y += 14
            return y - 14 - space

        for lead, space in ((17, 6), (16, 5.5), (15.5, 5), (15, 4), (14.5, 3)):
            if lay(False, lead, space) <= 775:
                lay(True, lead, space)
                return
        raise ValueError("Branch statements overflow on the vision page.")

    def contents(self, rows, compact=False):
        y = self.start("Contents") + 7
        step = min(27, ((554 if compact else 773) - y - 27) / len(rows))
        if step < 13:
            raise ValueError("Too many contents entries.")
        top = y
        self.rect(X, y, B, 27, "#F3EEE5")
        self.txt(X + 11, y + 18, "Section", "SerB", 12, WINE)
        self.txt(R - 26, y + 18, "Page", "SerB", 12, WINE, "c")
        y += 27
        self.rule(X, y, R, MUTED, 0.65)
        for title, num, major in rows:
            if major:
                self.rect(X, y, B, step, "#FCFAF6")
            font = "SerB" if major else "Ser"
            z = min(step * 0.75, 12)
            self.txt(X + (11 if major else 24), y + step * 0.67, title, font, z, WINE if major else INK, limit=B - 86)
            self.txt(R - 26, y + step * 0.67, str(num), font, z, INK, "c")
            self.c.linkRect("", f"p{num}", (X, H - y - step, R, H - y), relative=0, thickness=0)
            y += step
            self.rule(X, y, R, SOFT, 0.4)
        self.rect(R - 52, top, 0.5, y - top, MUTED)
        self.outline(X, top, B, y - top, MUTED, 0.65)

    def table(self, y, rows, draw=True, widths=None, fields=False):
        parts = self.table_widths(rows, widths)
        top = y
        edges = []
        for i, row in enumerate(rows):
            head = i == 0 and not fields
            cells = []
            for j, (part, value) in enumerate(zip(parts, row)):
                val_str = str(value)
                is_code = (not head) and _is_sql_snippet(val_str)
                avail = B * part - 16
                if is_code:
                    font = "Mono"
                    size = 8.3
                    lines = _wrap_code_lines(val_str, font, size, avail)
                    while any(fm.stringWidth(line, font, size) > B * part - 12 for line in lines) and size > 7.4:
                        size -= 0.3
                        lines = _wrap_code_lines(val_str, font, size, avail)
                else:
                    highlighted = head or (fields and j == 0)
                    font = "SerB" if highlighted else "Ser"
                    size = 10.9 if highlighted else 11.2
                    lines = simpleSplit(val_str, font, size, avail)
                    while any(fm.stringWidth(line, font, size) > B * part - 12 for line in lines) and size > 8.0:
                        size -= 0.4
                        lines = simpleSplit(val_str, font, size, avail)
                    if any(fm.stringWidth(line, font, size) > B * part - 12 for line in lines):
                        raise ValueError("Please shorten the table value " + val_str[:20])
                line_step = 11.8 if is_code else 13.0
                cells.append((lines, font, size, part * B, line_step))
            height = 12 + max(1, max(len(cell[0]) * cell[4] for cell in cells))
            if draw:
                if head:
                    self.rect(X, y, B, height, "#F3EEE5")
                if fields:
                    self.rect(X, y, B * parts[0], height, "#FCFAF6")
                x = X
                for j, (lines, font, size, width, line_step) in enumerate(cells):
                    for k, line in enumerate(lines):
                        self.txt(x + 8, y + 15 + k * line_step, line, font, size, WINE if head else INK)
                    if j:
                        self.rect(x, y, 0.5, height, MUTED)
                    x += width
                self.outline(X, y, B, height, MUTED, 0.55)
                edges.append(y + height)
            y += height
        if draw:
            self.outline(X, top, B, y - top, MUTED, 0.7)
        return y

    def equation(self, y, s, draw=True):
        require_glyphs(_strip_sub_sup_for_glyphs(s), "SerB")
        q = Paragraph(
            _rich_math_html(s),
            ParagraphStyle(
                "eq_classic",
                fontName="SerB",
                fontSize=13.0,
                leading=17.5,
                textColor=color(self.prose),
                alignment=1,
            ),
        )
        _, th = q.wrap(B - 28, 300)
        box_h = max(40.0, th + 18.0)
        if draw:
            self.rule(X + 10, y + 1, R - 10, SOFT, 0.55)
            q.drawOn(self.c, X + 14, H - y - (box_h + th) / 2.0)
            self.rule(X + 10, y + box_h - 1, R - 10, SOFT, 0.55)
        return y + box_h

    def code_block(self, y, code_str, label="", draw=True):
        """Render SQL or source code in a monospaced ruled academic block (parchment in Classic, crisp white in Original)."""
        require_glyphs(code_str, "Mono")
        size = 8.6
        line_h = 12.2
        avail = B - 22
        lines = _wrap_code_lines(code_str, "Mono", size, avail)
        while any(fm.stringWidth(ln, "Mono", size) > avail + 0.5 for ln in lines) and size > 7.5:
            size -= 0.3
            lines = _wrap_code_lines(code_str, "Mono", size, avail)
        hdr_h = 16.0 if label else 0.0
        box_h = 14.0 + hdr_h + max(1, len(lines)) * line_h
        if draw:
            self.rect(X, y, B, box_h, PAPER)
            self.rect(X, y, 2.2, box_h, WINE)
            self.outline(X, y, B, box_h, MUTED, 0.55)
            cy = y + 13.0
            if label:
                self.txt(X + 11, cy, str(label).upper(), "MonoB", 8.2, WINE, limit=B - 22)
                self.rule(X + 11, cy + 4.5, R - 10, SOFT, 0.45)
                cy += hdr_h
            for k, ln in enumerate(lines):
                if ln:
                    self.txt(X + 11, cy + k * line_h, ln, "Mono", size, INK)
        return y + box_h

    def figure(self, key, y, height, labels):
        graphic(self.c, key, X, H - y - height, B, height, labels, classic=True)
        self.outline(X, y, B, height, SOFT, 0.5)
