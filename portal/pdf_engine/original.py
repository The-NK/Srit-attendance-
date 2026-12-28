"""Typeset version of the submitted SRIT scans. No scanned signatures or grades."""
import re

from portal.pdf_engine.classic import BLUE, INK, JADE, MUTED, PAPER, SERIFS, SOFT, WINE, ClassicReport
from portal.pdf_engine.graphics import L, N, O, S, T
from portal.pdf_engine.report import ASCENT, B, C, H, R, X, Report, fm

BLACK = "#121212"
RED = "#B83220"
BROWN = "#70251B"
GREEN = "#205627"
NAVY = "#084D93"
TEAL = "#096182"
PINK = "#9A2343"
DARKS = {N, T, O, S, INK, MUTED, WINE, JADE, BLUE, "#1C3041"}


class OriginalReport(ClassicReport):
    """Unframed colour title page, tabular contents and monochrome serif text."""

    prose = BLACK

    def txt(self, x, y, s, font="Ser", size=12, col=N, align="l", limit=None):
        if font in SERIFS:
            size = min(13, size + 1.4)
        Report.txt(self, x, y, s, SERIFS.get(font, font), size, BLACK if col in DARKS else col, align, limit)

    def text(self, y, s, size=12, lead=18, x=X, w=B, font="Ser", col="#1C3041", draw=True, align=0):
        if align == 0:
            if font == "Ser" and size >= 11.5:
                align = 4
            elif font == "It":
                align = 1
        return Report.text(self, y, s, size, lead, x, w, SERIFS.get(font, font), BLACK if col in DARKS else col, draw, align)

    def rule(self, x, y, x2, col=L, th=0.65):
        Report.rule(self, x, y, x2, "#767676" if col in (SOFT, L) else BLACK, th)

    def rect(self, x, y, w, h, col):
        if col in (PAPER, "#F3EEE5", "#FCFAF6"):
            return
        Report.rect(self, x, y, w, h, BLACK if col in DARKS else col)

    def outline(self, x, y, w, h, colour=BLACK, width=0.65):
        super().outline(x, y, w, h, BLACK, width)

    def footer(self):
        self.mid(806, str(self.p), "Ser", 11)

    def start(self, s, chapter="", outline=True):
        self._new_page(s, outline)
        if self.p == 1:
            return
        # Page 2 carries the course table. Draw the same section heading as
        # Modern and Classic. Contents and Certificate keep their own layout.
        if s in ("Contents", "Certificate"):
            return 51
        heading = s
        if self.kind == "mini":
            if s in ("Acknowledgement", "Declaration", "Vision & Mission"):
                heading = s.upper()
            if chapter:
                heading = chapter.split("/")[0].strip().upper() + ": " + s.upper()
                if "continued" in chapter:
                    heading += " (continued)"
        size = 16
        if chapter and "continued" in chapter:
            size = max(13.4, min(16, B * 16 / fm.stringWidth(heading, "SerB", 16)))
        lines = self.lines(heading, "SerB", size, B)
        y = 67
        self.content_top = y - ASCENT * size
        for line in lines:
            if self.kind == "mini" or s == self.tpl["seminar"]["photoLabel"]:
                self.mid(y, line, "SerB", size)
            else:
                self.txt(X, y, line, "SerB", size, limit=B)
            if chapter:
                width = min(B, fm.stringWidth(line, "SerB", size))
                self.rule(C - width / 2, y + 4.5, C + width / 2, BLACK, 0.75)
            y += size + 7
        return y + 4

    def title_rows(self, y, col, quote=False):
        s = self.title
        if quote and not s.startswith(("“", '"')):
            s = "“" + s + "”"
        self.cover_title(s, y, 21, col)

    def college(self, y, mini=True):
        self.mid(y, self.inst["name"].upper(), "SerB", 15.4, BROWN, 492)
        self.mid(
            y + 22,
            f"({self.inst['status'].upper()}) {self.inst['location'].upper()}" + ("" if mini else " – 515701"),
            "SerB",
            14,
            BROWN,
        )
        self.mid(y + 43, "(Affiliated to JNTUA & Approved by AICTE)", "SerB", 9.2, PINK)
        self.mid(y + 56, "(Accredited by NAAC with ‘A’ Grade & Accredited by NBA (EEE, ECE & CSE))", "SerB", 9.2, PINK)

    def department(self, y, colour=TEAL):
        if self.d.get("customDepartment") or self.d.get("branch") == "CUSTOM":
            raw = self.dept.strip()
            m_sp = re.search(r"\s*\(([^)]+)\)\s*$", raw)
            if m_sp:
                dept = raw[: m_sp.start()].strip()
                specialization = m_sp.group(1).strip()
            else:
                dept = raw
                specialization = ""
        else:
            dept = "Department of " + self.branch["branch"]
            specialization = self.branch["specialization"]
        self.mid(y - (9 if specialization else 0), dept.upper(), "SerB", 14, colour, 488)
        if specialization:
            self.mid(y + 10, "(" + specialization.upper() + ")", "SerB", 13.4, colour, 488)

    def banner(self):
        w = 511
        h = w * 230 / 2000
        self.c.drawImage(str(self.letterhead_path), C - w / 2, H - 38 - h, width=w, height=h, mask="auto")

    def cover(self):
        self.start(self.title)
        label = self.tpl[self.kind]["coverLine"]
        if self.kind == "mini":
            self.mid(62, label, "It", 15)
            self.title_rows(111, RED)
            for i, line in enumerate(self.tpl["mini"]["degreeLeadIn"]):
                self.mid(155 + 20 * i, line, "It", 13)
            self.mid(215, "BACHELOR OF TECHNOLOGY", "SerB", 17, BROWN)
            self.mid(239, "in", "It", 13)
            self.mid(268, self.branch["branch"].upper(), "SerB", 16, GREEN)
            if self.branch["specialization"]:
                self.mid(294, "(" + self.branch["specialization"].upper() + ")", "SerB", 14.5, GREEN)
            self.mid(322, "by", "It", 13)
            self.mid(352, self.name + " (" + self.roll + ")", "SerB", 15.5, NAVY)
            self.mid(396, "Under the Guidance of", "Ser", 14)
            self.mid(420, self.d["guide"], "SerB", 15, NAVY)
            self.mid(441, self.d.get("designation", ""), "Ser", 12.5)
            self.logo(464 if self.d.get("designation") else 447, 111 if self.d.get("designation") else 125)
            self.department(608)
            self.college(657)
        else:
            self.banner()
            seminar = self.kind == "seminar"
            self.mid(137 if seminar else 152, label, "It", 18)
            if seminar:
                self.mid(161, "on", "It", 14)
            self.title_rows(204 if seminar else 218, BROWN if seminar else BLACK, True)
            y = 248 if seminar else 275
            self.mid(y, "by" if seminar else "By", "SerB", 13)
            self.mid(y + 29, self.name + " (" + self.roll + ")", "SerB", 15)
            self.mid(y + 59, self.d["classLine"], "SerB", 14)
            if seminar:
                self.mid(345, "Under the Guidance of", "SerB", 13)
                self.mid(372, self.d["guide"], "SerB", 14)
                self.mid(391, self.d.get("designation", ""), "Ser", 12.3)
                if self.d.get("customDepartment") or self.d.get("branch") == "CUSTOM":
                    m_sp = re.search(r"\s*\(([^)]+)\)\s*$", self.dept)
                    d1 = self.dept[: m_sp.start()].strip() if m_sp else self.dept
                    d2 = m_sp.group(1).strip() if m_sp else ""
                else:
                    d1 = "Department of " + self.branch["branch"]
                    d2 = self.branch["specialization"]
                self.mid(417, d1, "SerB", 13, limit=B)
                if d2:
                    self.mid(438, "(" + d2 + ")", "SerB", 12.5, limit=B)
                self.logo(459, 110)
            else:
                self.logo(391, 142)
            self.department(601 if seminar else 587)
            self.college(652 if seminar else 644, False)
        self.mid(760, self.year, "SerB", 17, GREEN)

    def certificate(self):
        self.start("Certificate")
        self.college(65)
        self.logo(157, 128)
        self.mid(333, "Certificate", "SerB", 24, NAVY)
        width = fm.stringWidth("Certificate", "SerB", 24)
        Report.rule(self, C - width / 2, 339, C + width / 2, NAVY, 1.2)
        y = self.statement("certificate", 373, True)
        if y > 568:
            raise ValueError("Shorten the title or student details on the certificate.")
        for x, hdr, key, sub in [
            (X, "Course Coordinator", "coordinator", self.d.get("designation", "") if self.d["coordinator"] == self.d["guide"] else ""),
            (C + 14, "Head of the Department", "hod", self.d.get("hodDesignation", "")),
        ]:
            self.txt(x, 620, hdr, "SerB", 13)
            self.txt(x, 649, self.d[key], "SerB", 12.4, limit=B / 2 - 16)
            self.txt(x, 667, sub, "Ser", 11.6, limit=B / 2 - 16)
        self.place_and_date(715, True)

    def place_and_date(self, y, date_first=False):
        entries = [("Place", self.d.get("place")), ("Date", self.d.get("date"))]
        for label, value in (reversed(entries) if date_first else entries):
            self.txt(X, y, label + ":", "SerB", 12)
            if value:
                self.txt(X + 38, y, value, "Ser", 12, limit=B - 38)
            else:
                self.rule(X + 38, y + 2, X + 155, L, 0.45)
            y += 30

    def declare(self):
        self.start("Declaration")
        y = self.statement("declaration", 124, False)
        self.place_and_date(y + 64)
        self.associate(min(690, y + 210))

    def associate(self, y):
        self.txt(R, y, self.tpl["mini"]["signOff"], "SerB", 12.7, N, "r")
        self.txt(R, y + 25, self.name + " (" + self.roll + ")", "Ser", 12.5, N, "r", B * 0.66)

    def contents(self, rows, compact=False):
        y = self.start("Contents") + 8
        top = y
        self.mid(y + 20, "Contents", "SerB", 15)
        self.txt(R - 27, y + 20, "Pg no.", "SerB", 12, N, "c")
        y += 29
        self.rule(X, y, R, BLACK, 0.8)
        rows = [
            (re.sub(r"^(Chapter \d+)\s+", r"\1: ", t).upper() if t.startswith("Chapter ") else t, n, major)
            for t, n, major in rows
        ]
        grid = self.measured_rows(
            [(t, "SerB" if major else "Ser") for t, _, major in rows],
            B - 97,
            (self.contents_limit if compact else 769) - y,
            12,
            27,
            "contents",
        )
        for title, num, major in rows:
            lines, z, step, baseline, lead = next(grid)
            font = "SerB" if major else "Ser"
            for j, line in enumerate(lines):
                self.txt(X + (8 if major else 32), y + baseline + j * lead, line, font, z, N)
            self.txt(R - 27, y + baseline, str(num), font, z, N, "c")
            self.c.linkRect("", f"p{num}", (X, H - y - step, R, H - y), relative=0, thickness=0)
            y += step
            self.rule(X, y, R, BLACK, 0.44)
        self.rect(R - 54, top, 0.6, y - top, BLACK)
        self.outline(X, top, B, y - top, BLACK, 0.85)
        self.contents_bottom = y

    def course(self):
        fields = self.tpl[self.kind]["fields"]
        if self.kind == "caseStudy":
            fields = fields[:6] + [fields[8]] + fields[6:8]
        y = self.start("Course and presentation details" if self.kind == "seminar" else "Course details")
        return self.table(y + 6, [(label, self.d[key]) for key, label in fields], True, [0.397, 0.603], True)
