"""Editable Word documents built from the verified content of a rendered report."""

from __future__ import annotations

import io
import math
import re

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.opc.constants import RELATIONSHIP_TYPE as RT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Mm, Pt, RGBColor
from PIL import Image

from portal import docx_fit
from portal.pdf_engine import report as pdf

MEDIA_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"

THEMES = {
    "modern": dict(body="Calibri", heading="Calibri", accent="006C70", dark="152F49",
                   header_fill="152F49", header_text="FFFFFF", center=False),
    "classic": dict(body="Times New Roman", heading="Times New Roman", accent="722521", dark="201D1B",
                    header_fill="F9F6EF", header_text="722521", center=True),
    "original": dict(body="Times New Roman", heading="Times New Roman", accent="121212", dark="121212",
                     header_fill="F2F2F2", header_text="121212", center=True),
}

_INVALID = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]")


def clean(value):
    return _INVALID.sub("", "" if value is None else str(value))


def _math_run(parent, text):
    if not text:
        return
    run = OxmlElement("m:r")
    t = OxmlElement("m:t")
    t.set(qn("xml:space"), "preserve")
    t.text = clean(text)
    run.append(t)
    parent.append(run)


_SUP = str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻", "0123456789+-")
_SUB = str.maketrans("₀₁₂₃₄₅₆₇₈₉₊₋", "0123456789+-")


def _math_linear(parent, text):
    pattern = re.compile(
        r"([A-Za-zα-ωΑ-Ωπ0-9]+|\([^()]+\))"
        r"(?:\^(?:\(([^()]+)\)|([A-Za-z0-9]+))|([⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻]+)|([₀₁₂₃₄₅₆₇₈₉₊₋]+))"
    )
    pos = 0
    for m in pattern.finditer(text):
        _math_run(parent, text[pos:m.start()])
        sub = m[5] is not None
        node = OxmlElement("m:sSub" if sub else "m:sSup")
        base = OxmlElement("m:e")
        _math_run(base, m[1])
        script = OxmlElement("m:sub" if sub else "m:sup")
        value = m[5].translate(_SUB) if sub else (
            m[2] or m[3] or (m[4] or "").translate(_SUP)
        )
        _math_run(script, value)
        node.extend([base, script])
        parent.append(node)
        pos = m.end()
    _math_run(parent, text[pos:])


def add_equation(paragraph, text):
    """Insert an editable Office Math equation."""
    text = clean(text)
    outer = OxmlElement("m:oMathPara")
    props = OxmlElement("m:oMathParaPr")
    jc = OxmlElement("m:jc")
    jc.set(qn("m:val"), "center")
    props.append(jc)
    outer.append(props)
    equation = OxmlElement("m:oMath")
    outer.append(equation)

    # Convert only unambiguous, single-division expressions into stacked fractions.
    match = re.fullmatch(
        r"([^=]+)=\s*([A-Za-z0-9α-ωΑ-Ωπ.²³^]+|\([^()]+\))\s*/\s*"
        r"([A-Za-z0-9α-ωΑ-Ωπ.²³^]+|\([^()]+\))\s*",
        text,
    )
    if match and "=" not in match[2] + match[3]:
        def unwrap(s):
            return s[1:-1] if s.startswith("(") and s.endswith(")") else s

        _math_linear(equation, match[1].rstrip() + " = ")
        fraction = OxmlElement("m:f")
        num, den = OxmlElement("m:num"), OxmlElement("m:den")
        _math_linear(num, unwrap(match[2]))
        _math_linear(den, unwrap(match[3]))
        fraction.extend([num, den])
        equation.append(fraction)
    else:
        _math_linear(equation, text)
    paragraph._p.append(outer)


def figure_png(key, payload, style):
    from reportlab.pdfgen.canvas import Canvas
    from portal.pdf_engine.graphics import figure_height, graphic

    width = pdf.B
    height = figure_height(key, payload, width=width)
    out = io.BytesIO()
    with pdf.pdf_lock:
        canvas = Canvas(out, pagesize=(width, height), invariant=1)
        graphic(canvas, key, 0, 0, width, height, payload, classic=style != "modern")
        canvas.showPage()
        canvas.save()
    return pdf.rasterize_pdf_page(out.getvalue(), 0, scale=2.5)


def figure_points(key, payload):
    """Height in points of a figure placed across the text column."""
    from portal.pdf_engine.graphics import figure_height

    return min(docx_fit.MAX_FIGURE, figure_height(key, payload, width=pdf.B) * docx_fit.WIDTH / pdf.B)


def _shade(element, fill):
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill)
    element.append(shd)


def build(d, plan, template, style):
    if style not in THEMES:
        raise ValueError("Choose Modern, SRIT Classic or SRIT Original.")
    theme = THEMES[style]
    tpl = pdf._deep_merge_defaults(pdf.seed, template)
    inst = tpl["institution"]
    kind = d["kind"]
    branch, dept, _ = pdf.resolve_branch(d, tpl)
    d = {**d, "title": plan["title"]}
    doc = Document()
    section = doc.sections[0]
    section.page_width = Mm(210)
    section.page_height = Mm(297)
    section.left_margin = section.right_margin = Mm(22)
    section.top_margin = Mm(21)
    section.bottom_margin = Mm(21)
    width = section.page_width - section.left_margin - section.right_margin

    for name in ("Normal", "Title", "Heading 1", "Heading 2", "Caption"):
        st = doc.styles[name]
        st.font.name = theme["heading"] if name in ("Title", "Heading 1", "Heading 2") else theme["body"]
        st.font.color.rgb = RGBColor.from_string(
            theme["accent"] if name in ("Title", "Heading 1", "Heading 2") else theme["dark"]
        )
    normal = doc.styles["Normal"]
    normal.font.size = Pt(11.5)
    normal.paragraph_format.space_after = Pt(7)
    normal.paragraph_format.line_spacing = 1.12
    doc.styles["Heading 1"].font.size = Pt(18)
    doc.styles["Heading 2"].font.size = Pt(13.5)
    doc.styles["Title"].font.size = Pt(25)

    doc.core_properties.title = clean(plan["title"])
    doc.core_properties.author = clean(d.get("student", ""))
    doc.core_properties.subject = "SRIT | " + pdf.names[kind]
    doc.core_properties.comments = ""
    doc.core_properties.last_modified_by = clean(d.get("student", ""))

    section.different_first_page_header_footer = True
    header = section.header.paragraphs[0]
    header.text = clean(f"SRIT  |  {pdf.names[kind]}  |  {d.get('year', '')}")
    for run in header.runs:
        run.font.size = Pt(9)
    footer = section.footer.paragraphs[0]
    footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = footer.add_run(clean(inst["name"]) + "   ")
    run.font.size = Pt(8.5)
    field = OxmlElement("w:fldSimple")
    field.set(qn("w:instr"), "PAGE")
    fr = OxmlElement("w:r")
    ft = OxmlElement("w:t")
    ft.text = "1"
    fr.append(ft)
    field.append(fr)
    footer._p.append(field)

    def para(text="", *, center=False, bold=False, italic=False, size=None, style=None, color=None):
        p = doc.add_paragraph(style=style)
        if center:
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = p.add_run(clean(text))
        r.bold = bold
        r.italic = italic
        if size:
            r.font.size = Pt(size)
        if color:
            r.font.color.rgb = RGBColor.from_string(color)
        return p

    measure = docx_fit.Measure(theme["body"])
    fit = docx_fit.BODY[0]  # spacing of the page being written

    def space(p, lead=None):
        if fit.lead is not None:
            p.paragraph_format.line_spacing = Pt(lead or fit.lead)
            p.paragraph_format.space_after = Pt(fit.gap)
        return p

    def heading(text, level=1, new_page=False):
        p = doc.add_heading(clean(text), level=level)
        p.paragraph_format.keep_with_next = True
        if fit.lead is not None:
            p.paragraph_format.space_before = Pt(fit.h1 if level == 1 else fit.h2)
            p.paragraph_format.space_after = Pt(2)
            p.paragraph_format.line_spacing = Pt(21.6 if level == 1 else 16.2)
        if new_page:
            p.paragraph_format.page_break_before = True
        if level == 1 and theme["center"]:
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        return p

    def picture(data, max_width, max_height, description):
        stream = io.BytesIO(data) if isinstance(data, (bytes, bytearray)) else str(data)
        with Image.open(io.BytesIO(data) if isinstance(data, (bytes, bytearray)) else data) as im:
            w, h = im.size
        scale = min(max_width / w, max_height / h)
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.keep_with_next = True
        shape = p.add_run().add_picture(stream, width=int(w * scale), height=int(h * scale))
        shape._inline.docPr.set("descr", clean(description))
        if fit.lead is not None:
            p.paragraph_format.line_spacing = 1.0
            p.paragraph_format.space_after = Pt(fit.gap)
        return p

    def table(rows, widths=None, fields=False, borders=True):
        index = isinstance(fit, docx_fit.Index) and fit.lead is not None
        if not rows:
            return None
        columns = len(rows[0])
        if not columns or any(len(row) != columns for row in rows):
            raise ValueError("Every table row must match its header.")
        parts = pdf.Report.table_widths(rows, widths)
        t = doc.add_table(rows=len(rows), cols=columns)
        t.alignment = WD_TABLE_ALIGNMENT.CENTER
        t.autofit = False
        if borders:
            t.style = "Table Grid"
        for j, part in enumerate(parts):
            t.columns[j].width = int(width * part)
        for i, row in enumerate(rows):
            trpr = t.rows[i]._tr.get_or_add_trPr()
            trpr.append(OxmlElement("w:cantSplit"))
            if i == 0 and not fields:
                trpr.append(OxmlElement("w:tblHeader"))
            for j, value in enumerate(row):
                cell = t.cell(i, j)
                cell.width = int(width * part)
                p = cell.paragraphs[0]
                p.paragraph_format.space_after = Pt(fit.pad)
                p.paragraph_format.space_before = Pt(fit.pad)
                p.paragraph_format.line_spacing = 1 if fit.lead is None else Pt(fit.lead if index else 12.6)
                r = p.add_run(clean(value))
                r.font.size = Pt(fit.size if index else 10.5)
                if i == 0 and not fields:
                    r.bold = True
                    r.font.color.rgb = RGBColor.from_string(theme["header_text"])
                    _shade(cell._tc.get_or_add_tcPr(), theme["header_fill"])
                elif fields and j == 0:
                    r.bold = True
        spacer = doc.add_paragraph()
        spacer.paragraph_format.space_after = Pt(0)
        spacer.paragraph_format.space_before = Pt(0)
        spacer.paragraph_format.line_spacing = Pt(3)
        return t

    def link(p, url):
        url = clean(url)
        if not url.startswith("https://"):
            p.add_run(url)
            return
        rid = p.part.relate_to(url, RT.HYPERLINK, is_external=True)
        h = OxmlElement("w:hyperlink")
        h.set(qn("r:id"), rid)
        r = OxmlElement("w:r")
        props = OxmlElement("w:rPr")
        color = OxmlElement("w:color")
        color.set(qn("w:val"), theme["accent"])
        props.append(color)
        r.append(props)
        t = OxmlElement("w:t")
        t.text = url
        r.append(t)
        h.append(r)
        p._p.append(h)

    def signatures(fields):
        rows = [["________________________" for _ in fields],
                ["\n".join(clean(x) for x in field if x) for field in fields]]
        p = para("")
        p.paragraph_format.keep_with_next = True
        table(rows, fields=True, borders=False)

    def dateplace():
        para(f"Place: {d.get('place') or '________________'}      Date: {d.get('date') or '________________'}")

    values = dict(
        titleUpper=clean(plan["title"]).upper(), studentName=clean(d.get("student")),
        rollNumber=clean(d.get("roll")), assessmentLabel=clean(d.get("assessment")),
        academicYear=clean(d.get("year")), guideName=clean(d.get("guide")),
        hodName=clean(d.get("hod")), department=clean(dept),
    )

    def substitute(text):
        return re.sub(r"\{\{(\w+)\}\}", lambda m: values[m[1]], str(text))

    # Cover
    if style == "modern":
        para(inst["name"].upper(), center=True, bold=True, size=17, color=theme["dark"])
        para(f"{inst['status']}  /  {inst['location']}", center=True, size=10)
        logo = pdf._resolve_brand_asset(inst.get("logoAssetId"), pdf.DEFAULT_LOGO_PATH)
        picture(logo, Mm(30), Mm(30), inst["name"])
    else:
        letterhead = pdf._resolve_brand_asset(inst.get("letterheadAssetId"), pdf.DEFAULT_LETTERHEAD_PATH)
        picture(letterhead, width, Mm(38), inst["name"])
    para(tpl[kind]["coverLine"], center=True, italic=True, size=14)
    title = para(plan["title"], center=True, bold=True, style="Title",
                 color="B83220" if style == "original" else theme["dark"])
    title.paragraph_format.space_before = Pt(12)
    title.paragraph_format.space_after = Pt(18)
    if kind == "mini":
        para("Submitted in partial fulfilment of the requirements for the award of the degree of", center=True)
        para("BACHELOR OF TECHNOLOGY", center=True, bold=True, size=14)
        para("in " + branch["branch"], center=True, bold=True)
        if branch.get("specialization"):
            para("(" + branch["specialization"] + ")", center=True)
        elif d.get("course"):
            para(d["course"], center=True)
    else:
        para(d.get("course", ""), center=True, bold=True, size=14)
        para(d.get("classLine", ""), center=True)
    para("SUBMITTED BY", center=True, bold=True, size=10)
    para(f"{d['student']} ({d['roll']})", center=True, bold=True, size=14)
    if d.get("guide") and kind != "caseStudy":
        para("UNDER THE GUIDANCE OF", center=True, bold=True, size=10)
        para(d["guide"], center=True, bold=True)
        if d.get("designation"):
            para(d["designation"], center=True)
    elif kind != "mini":
        para("COURSE COORDINATOR", center=True, bold=True, size=10)
        para(d.get("coordinator", ""), center=True, bold=True)
    para(dept, center=True, bold=True)
    para("ACADEMIC YEAR  " + str(d["year"]), center=True, bold=True)

    counters = {"fig": 0, "table": 0}

    def content(blocks):
        for b in blocks:
            typ = b[0]
            if typ == "h":
                heading(b[1], 2)
            elif typ == "p":
                p = space(para(b[1], size=fit.size if fit.size != 11.5 else None))
                if style != "modern":
                    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
            elif typ == "eq":
                p = doc.add_paragraph()
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                p.paragraph_format.keep_together = True
                if fit.lead is not None:
                    p.paragraph_format.space_after = Pt(fit.gap)
                add_equation(p, b[1])
            elif typ == "code":
                if len(b) > 2 and b[2]:
                    label = para(b[2], bold=True, size=9.5, color=theme["accent"])
                    label.paragraph_format.keep_with_next = True
                    label.paragraph_format.space_after = Pt(2)
                p = doc.add_paragraph()
                p.paragraph_format.keep_together = True
                p.paragraph_format.line_spacing = 1
                if fit.lead is not None:
                    p.paragraph_format.space_after = Pt(fit.gap)
                _shade(p._p.get_or_add_pPr(), "F3F6F8")
                lines = clean(b[1]).split("\n")
                for i, line in enumerate(lines):
                    r = p.add_run()
                    r.font.name = "Consolas"
                    r.font.size = Pt(9.5)
                    if i:
                        r.add_break()
                    r.add_text(line)
            elif typ == "table":
                raw_title = str(b[3]).strip() if len(b) > 3 and b[3] else ""
                if kind == "mini" or raw_title:
                    counters["table"] += 1
                    caption = para(
                        f"Table {counters['table']}. {raw_title or ' / '.join(map(str, b[1][0]))}",
                        italic=True, size=10.5, style="Caption",
                    )
                    caption.paragraph_format.keep_with_next = True
                    space(caption, 12.6)
                table(b[1], b[2] if len(b) > 2 else None)
            elif typ == "fig":
                counters["fig"] += 1
                payload = b[3] if len(b) > 3 else None
                caption_text = f"Figure {counters['fig']}. {b[2]}"
                picture(figure_png(b[1], payload, style), width, Mm(115), caption_text)
                space(para(caption_text, center=True, italic=True, size=10.5, style="Caption"), 12.6)
            elif typ == "ref":
                p = space(para(f"{b[1]}  {b[2]}", size=fit.size if fit.size != 11.5 else None))
                p.paragraph_format.left_indent = Mm(8)
                p.paragraph_format.first_line_indent = Mm(-8)
                if len(b) > 3 and b[3]:
                    p.add_run(" ")
                    link(p, b[3])
            elif typ == "photo_slot":
                space(para(b[1], bold=True))
                table([["", ""]], fields=True)
            else:
                raise ValueError("Invalid content type")

    if kind == "mini":
        heading("Vision & Mission", new_page=True)
        for label, entry in (("Institution", inst), ("Department", branch)):
            heading(label + " vision and mission", 2)
            table([["Vision", entry["vision"]]] + [
                [tag.replace("DM", "DM "), body] for tag, body in pdf._sorted_missions(entry["mission"])
            ], widths=[0.16, 0.84], fields=True)
        heading("Certificate", new_page=True)
        para(inst["name"], center=True, bold=True, size=15)
        para(substitute(tpl["mini"]["certificate"]))
        para(f"The project was prepared under the guidance of {d['guide']} in the {dept}.")
        signatures([("Course Coordinator", d.get("coordinator")), ("Head of the Department", d.get("hod"))])
        dateplace()
        heading("Declaration", new_page=True)
        para(plan["title"], bold=True, size=15)
        para(substitute(tpl["mini"]["declaration"]))
        dateplace()
        signatures([(tpl["mini"]["signOff"], d["student"], d["roll"])])
        heading("Acknowledgement", new_page=True)
        for text in tpl["mini"]["acknowledgement"]:
            para(substitute(text))
        para(tpl["mini"]["signOff"], bold=True)
        para(f"{d['student']} ({d['roll']})")
        fit = measure.fit_body(plan["abstract"], kind, figure_points, ["Abstract"])
        heading("Abstract", new_page=True)
        content(plan["abstract"])

        rows = [["Section", "PDF page"], ["Abstract", "6"]]
        figures, tables = [], []

        def collect(number, blocks):
            for b in blocks:
                if b[0] == "fig":
                    figures.append([f"Figure {len(figures) + 1}", str(b[2]), str(number)])
                elif b[0] == "table":
                    caption = str(b[3]) if len(b) > 3 and b[3] else " / ".join(map(str, b[1][0]))
                    tables.append([f"Table {len(tables) + 1}", caption, str(number)])

        collect(6, plan["abstract"])
        start = 8 if d["pages"] == 12 else 9
        for number, (name, chapter, blocks) in enumerate(plan["body"], start):
            label = f"{chapter}  {name}" if chapter else name
            rows.append([label, str(number)])
            for b in blocks:
                if b[0] == "h":
                    rows.append([str(b[1]), str(number)])
            collect(number, blocks)
        contents = [(None, rows, [0.84, 0.16])]
        indexes = [("List of Figures", [["Figure", "Caption", "PDF page"]] + figures, [0.18, 0.66, 0.16]),
                   ("List of Tables", [["Table", "Caption", "PDF page"]] + tables, [0.18, 0.66, 0.16]),
                   ("Units", [["Symbol", "Unit or notation", "Use in this project"]] + list(plan["units"]),
                    [0.16, 0.31, 0.53])]
        # The same division as the PDF: one shared page at 12 pages, otherwise two.
        sheets = [("Contents", contents + indexes)] if start == 8 else [("Contents", contents), (None, indexes)]
        for title, groups in sheets:
            fit = measure.fit_index(title, groups)
            if title:
                heading(title, new_page=True)
            for i, (sub, entries, widths) in enumerate(groups):
                if sub:
                    heading(sub, 2, new_page=not title and i == 0)
                table(entries, widths=widths)
        for name, chapter, blocks in plan["body"]:
            opens = bool(chapter) and not str(chapter).endswith("continued")
            fit = measure.fit_body(blocks, kind, figure_points, [name], chapter=opens)
            if opens:
                p = space(para(chapter, bold=True, size=10, color=theme["accent"]), 12.5)
                p.paragraph_format.page_break_before = True
                p.paragraph_format.keep_with_next = True
                heading(name)
            else:
                heading(name, new_page=True)
            content(blocks)
    else:
        course = "Course and presentation details" if kind == "seminar" else "Course details"
        details = [[label, d.get(key, "")] for key, label in tpl[kind]["fields"]]
        photos = d.get("photos") or []
        for index, (name, chapter, blocks) in enumerate(plan["body"]):
            label = "1. " + name if kind == "seminar" and index == 0 else name
            blocks = list(blocks)
            if kind == "seminar" and not photos and index == len(plan["body"]) - 1:
                blocks.append(("photo_slot", tpl["seminar"]["photoLabel"]))
            if index == 0:
                fit = measure.fit_body(blocks, kind, figure_points, [course, label], fields=details)
                heading(course, new_page=True)
                table(details, widths=[0.397, 0.603], fields=True)
            else:
                fit = measure.fit_body(blocks, kind, figure_points, [label])
            heading(label, new_page=index > 0)
            content(blocks)
        fit = docx_fit.BODY[0]
        for j in range(0, len(photos), 2):
            heading(tpl["seminar"]["photoLabel"], new_page=True)
            group = photos[j:j + 2]
            for offset, photo in enumerate(group):
                p = picture(photo, width, Mm(210 if len(group) == 1 else 105),
                            f"{tpl['seminar']['photoLabel']} {j + offset + 1}")
                p.paragraph_format.keep_with_next = False
        heading("2. Evaluation Parameters" if kind == "seminar" else "Evaluation Parameters", new_page=True)
        rubric = d.get("rubric") or tpl[kind]["rubric"]
        table([tpl["evaluationColumns"]] + [[r[0], str(r[1]), ""] for r in rubric],
              widths=[0.56, 0.16, 0.28])
        heading("Faculty Feedback / Remarks", 2)
        para("________________________________________________________________")
        para("________________________________________________________________")
        heading("References", 2)
        for i, ref in enumerate(plan.get("refs") or [], 1):
            ref = clean(ref)
            match = re.search(r"https://\S+", ref)
            p = para(f"[{i}]  " + (ref[:match.start()] if match else ref))
            if match:
                link(p, match[0])
                p.add_run(ref[match.end():])
        if kind == "caseStudy":
            dateplace()
        signatures([(label,) for label in tpl["signatureLabels"]])

    out = io.BytesIO()
    doc.save(out)
    return out.getvalue()
