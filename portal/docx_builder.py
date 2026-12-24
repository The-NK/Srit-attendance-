import copy
import re
import tempfile
from pathlib import Path
from typing import Any, Optional

from docx import Document
from docx.enum.table import WD_ALIGN_VERTICAL, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Inches, Mm, Pt, RGBColor
from fastapi import HTTPException
from PIL import Image

from portal.diagram_renderer import render_rotated_copy, render_structured_diagram
from portal.models import (
    format_date_ddmmyyyy,
    validate_academic_year,
    validate_branch_code,
    validate_roll_number_preserve_zeros,
)
from portal.templates_repo import (
    get_asset_path,
    get_sorted_department_missions,
    get_sorted_institution_missions,
    safe_merge_template,
)

COLOR_TITLE_RUST = RGBColor(0x99, 0x26, 0x1E)
COLOR_BRANCH_GREEN = RGBColor(0x2B, 0x54, 0x2C)
COLOR_DEPT_TEAL = RGBColor(0x1E, 0x5B, 0x7A)
COLOR_COLLEGE_BROWN = RGBColor(0x6E, 0x2B, 0x22)
COLOR_MUTED = RGBColor(0x55, 0x55, 0x55)
COLOR_BLACK = RGBColor(0x00, 0x00, 0x00)

DEFAULT_ASSETS_DIR = Path(__file__).resolve().parent.parent / "static" / "tools" / "assets"
DEFAULT_SRIT_LOGO = DEFAULT_ASSETS_DIR / "srit_logo.png"
DEFAULT_SRIT_LETTERHEAD = DEFAULT_ASSETS_DIR / "srit_letterhead.png"


def _set_cell_borders(cell, color: str = "222222", sz: str = "6", val: str = "single") -> None:
    tcPr = cell._tc.get_or_add_tcPr()
    tcBorders = tcPr.find(qn("w:tcBorders"))
    if tcBorders is not None:
        tcPr.remove(tcBorders)
    borders = parse_xml(
        f'<w:tcBorders {nsdecls("w")}>'
        f'<w:top w:val="{val}" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f'<w:left w:val="{val}" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f'<w:bottom w:val="{val}" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f'<w:right w:val="{val}" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f"</w:tcBorders>"
    )
    tcPr.append(borders)


def _set_table_borders(table, color: str = "222222", sz: str = "6", val: str = "single") -> None:
    tblPr = table._tbl.tblPr
    existing = tblPr.find(qn("w:tblBorders"))
    if existing is not None:
        tblPr.remove(existing)
    borders = parse_xml(
        f'<w:tblBorders {nsdecls("w")}>'
        f'<w:top w:val="{val}" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f'<w:left w:val="{val}" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f'<w:bottom w:val="{val}" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f'<w:right w:val="{val}" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f'<w:insideH w:val="{val}" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f'<w:insideV w:val="{val}" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f"</w:tblBorders>"
    )
    tblPr.append(borders)


def _set_table_borderless(table) -> None:
    _set_table_borders(table, color="FFFFFF", sz="0", val="none")


def _set_cell_margins(cell, top: int = 80, bottom: int = 80, left: int = 120, right: int = 120) -> None:
    tcPr = cell._tc.get_or_add_tcPr()
    existing = tcPr.find(qn("w:tcMar"))
    if existing is not None:
        tcPr.remove(existing)
    mar = parse_xml(
        f'<w:tcMar {nsdecls("w")}>'
        f'<w:top w:w="{top}" w:type="dxa"/>'
        f'<w:bottom w:w="{bottom}" w:type="dxa"/>'
        f'<w:left w:w="{left}" w:type="dxa"/>'
        f'<w:right w:w="{right}" w:type="dxa"/>'
        f"</w:tcMar>"
    )
    tcPr.append(mar)


def _set_cell_shading(cell, fill_hex: str) -> None:
    tcPr = cell._tc.get_or_add_tcPr()
    existing = tcPr.find(qn("w:shd"))
    if existing is not None:
        tcPr.remove(existing)
    tcPr.append(parse_xml(f'<w:shd {nsdecls("w")} w:fill="{fill_hex}"/>'))


def _set_row_header(row) -> None:
    trPr = row._tr.get_or_add_trPr()
    if trPr.find(qn("w:tblHeader")) is None:
        trPr.append(OxmlElement("w:tblHeader"))


def _set_row_cant_split(row) -> None:
    trPr = row._tr.get_or_add_trPr()
    if trPr.find(qn("w:cantSplit")) is None:
        trPr.append(OxmlElement("w:cantSplit"))


def _enable_update_fields_on_open(doc: Document) -> None:
    settings = doc.settings.element
    if settings.find(qn("w:updateFields")) is None:
        uf = OxmlElement("w:updateFields")
        uf.set(qn("w:val"), "true")
        settings.append(uf)


def _add_page_number_footer(section, font_name: str, body_pt: int) -> None:
    footer = section.footer
    footer.is_linked_to_previous = False
    p = footer.paragraphs[0] if footer.paragraphs else footer.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(0)
    r_begin = p.add_run()
    r_begin.font.name = font_name
    r_begin.font.size = Pt(max(10, body_pt - 1))
    fld_begin = OxmlElement("w:fldChar")
    fld_begin.set(qn("w:fldCharType"), "begin")
    r_begin._r.append(fld_begin)

    r_instr = p.add_run()
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = " PAGE "
    r_instr._r.append(instr)

    r_sep = p.add_run()
    fld_sep = OxmlElement("w:fldChar")
    fld_sep.set(qn("w:fldCharType"), "separate")
    r_sep._r.append(fld_sep)

    r_val = p.add_run("1")
    r_val.font.name = font_name
    r_val.font.size = Pt(max(10, body_pt - 1))

    r_end = p.add_run()
    fld_end = OxmlElement("w:fldChar")
    fld_end.set(qn("w:fldCharType"), "end")
    r_end._r.append(fld_end)


def _add_bookmark(paragraph, bm_id: int, bm_name: str) -> None:
    start = OxmlElement("w:bookmarkStart")
    start.set(qn("w:id"), str(bm_id))
    start.set(qn("w:name"), bm_name)
    end = OxmlElement("w:bookmarkEnd")
    end.set(qn("w:id"), str(bm_id))
    p_el = paragraph._p
    p_el.insert(0, start)
    p_el.append(end)


def _add_pageref_field(paragraph, bm_name: str, font_name: str, size_pt: int, cached_page: str = "1") -> None:
    r_begin = paragraph.add_run()
    r_begin.font.name = font_name
    r_begin.font.size = Pt(size_pt)
    b = OxmlElement("w:fldChar")
    b.set(qn("w:fldCharType"), "begin")
    r_begin._r.append(b)

    r_instr = paragraph.add_run()
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = f" PAGEREF {bm_name} \\h "
    r_instr._r.append(instr)

    r_sep = paragraph.add_run()
    s = OxmlElement("w:fldChar")
    s.set(qn("w:fldCharType"), "separate")
    r_sep._r.append(s)

    r_text = paragraph.add_run(str(cached_page))
    r_text.font.name = font_name
    r_text.font.size = Pt(size_pt)

    r_end = paragraph.add_run()
    e = OxmlElement("w:fldChar")
    e.set(qn("w:fldCharType"), "end")
    r_end._r.append(e)


def _style_run(run, font_name: str, size_pt: float, bold: bool = False, italic: bool = False, underline: bool = False, color: Optional[RGBColor] = None) -> None:
    run.font.name = font_name
    run.font.size = Pt(size_pt)
    run.bold = bold
    run.italic = italic
    run.underline = underline
    if color is not None:
        run.font.color.rgb = color


def _add_centered_line(
    doc: Document,
    text: str,
    font_name: str,
    size_pt: float,
    *,
    bold: bool = False,
    italic: bool = False,
    underline: bool = False,
    color: Optional[RGBColor] = None,
    space_before: float = 0,
    space_after: float = 4,
    keep_with_next: bool = False,
):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(space_before)
    p.paragraph_format.space_after = Pt(space_after)
    p.paragraph_format.line_spacing = 1.15
    p.paragraph_format.keep_with_next = keep_with_next
    r = p.add_run(text)
    _style_run(r, font_name, size_pt, bold=bold, italic=italic, underline=underline, color=color)
    return p


def _add_body_paragraph(
    doc: Document,
    text: str,
    font_name: str,
    body_pt: float,
    *,
    first_line_indent: float = 0.0,
    space_after: float = 6.0,
    line_spacing: float = 1.35,
    align: WD_ALIGN_PARAGRAPH = WD_ALIGN_PARAGRAPH.JUSTIFY,
):
    p = doc.add_paragraph()
    p.alignment = align
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(space_after)
    p.paragraph_format.line_spacing = line_spacing
    if first_line_indent:
        p.paragraph_format.first_line_indent = Inches(first_line_indent)
    r = p.add_run(text)
    _style_run(r, font_name, body_pt, color=COLOR_BLACK)
    return p


def _add_logo_or_monogram(doc: Document, inst: dict[str, Any], font_name: str) -> None:
    logo_path = get_asset_path(inst.get("logoAssetId"))
    if (not logo_path or not Path(logo_path).exists()) and DEFAULT_SRIT_LOGO.exists():
        logo_path = str(DEFAULT_SRIT_LOGO)
    if logo_path and Path(logo_path).exists():
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_before = Pt(6)
        p.paragraph_format.space_after = Pt(6)
        p.add_run().add_picture(logo_path, width=Inches(1.15))
        return

    # Clean, restrained institutional text mark (fallback only if image asset unavailable)
    tbl = doc.add_table(rows=1, cols=1)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    tbl.autofit = False
    tbl_pr = tbl._tbl.tblPr
    tbl_w = OxmlElement("w:tblW")
    tbl_w.set(qn("w:w"), "2600")
    tbl_w.set(qn("w:type"), "dxa")
    tbl_pr.append(tbl_w)
    tbl_lay = OxmlElement("w:tblLayout")
    tbl_lay.set(qn("w:type"), "fixed")
    tbl_pr.append(tbl_lay)

    cell = tbl.cell(0, 0)
    cell.width = Inches(1.8)
    tc_pr = cell._tc.get_or_add_tcPr()
    tc_w = OxmlElement("w:tcW")
    tc_w.set(qn("w:w"), "2600")
    tc_w.set(qn("w:type"), "dxa")
    tc_pr.append(tc_w)
    _set_cell_borders(cell, color="99261E", sz="10")
    _set_cell_margins(cell, top=90, bottom=90, left=140, right=140)
    p = cell.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(0)
    r1 = p.add_run("SRIT\n")
    _style_run(r1, font_name, 16, bold=True, color=COLOR_TITLE_RUST)
    r2 = p.add_run("Empowering Knowledge")
    _style_run(r2, font_name, 7.5, italic=True, color=COLOR_MUTED)


def _add_letterhead_banner(doc: Document, inst: dict[str, Any], font_name: str) -> None:
    lh_path = get_asset_path(inst.get("letterheadAssetId"))
    if (not lh_path or not Path(lh_path).exists()) and DEFAULT_SRIT_LETTERHEAD.exists():
        lh_path = str(DEFAULT_SRIT_LETTERHEAD)
    if lh_path and Path(lh_path).exists():
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(10)
        p.add_run().add_picture(lh_path, width=Inches(6.45))
        return

    tbl = doc.add_table(rows=1, cols=1)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    cell = tbl.cell(0, 0)
    cell.width = Inches(6.4)
    _set_cell_borders(cell, color="8B2518", sz="12")
    _set_cell_margins(cell, top=80, bottom=80, left=140, right=140)
    p = cell.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(0)
    p.paragraph_format.line_spacing = 1.1

    r1 = p.add_run(f"{inst['name']}\n")
    _style_run(r1, font_name, 15, bold=True, color=COLOR_COLLEGE_BROWN)
    r2 = p.add_run(f"{inst.get('status', 'Autonomous').upper()}\n")
    _style_run(r2, font_name, 9.5, bold=True, color=COLOR_BLACK)
    r3 = p.add_run(f"{inst.get('addressLine', '')}\n")
    _style_run(r3, font_name, 9, bold=True, color=COLOR_BLACK)
    r4 = p.add_run(inst.get("letterheadLine", ""))
    _style_run(r4, font_name, 8.5, italic=True, color=COLOR_COLLEGE_BROWN)

    spacer = doc.add_paragraph()
    spacer.paragraph_format.space_before = Pt(0)
    spacer.paragraph_format.space_after = Pt(6)


def _add_structured_table(
    doc: Document,
    headers: list[str],
    rows: list[list[str]],
    font_name: str,
    body_pt: float,
    caption: str = "",
) -> None:
    if caption:
        pc = doc.add_paragraph()
        pc.paragraph_format.space_before = Pt(8)
        pc.paragraph_format.space_after = Pt(4)
        pc.paragraph_format.keep_with_next = True
        rc = pc.add_run(caption)
        _style_run(rc, font_name, body_pt, bold=True, underline=True)

    ncols = max(len(headers), max((len(r) for r in rows), default=0))
    if ncols == 0:
        return
    tbl = doc.add_table(rows=1 + len(rows), cols=ncols)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    _set_table_borders(tbl, color="333333", sz="6")

    hdr_row = tbl.rows[0]
    _set_row_header(hdr_row)
    _set_row_cant_split(hdr_row)
    for c_idx in range(ncols):
        cell = hdr_row.cells[c_idx]
        _set_cell_margins(cell, top=70, bottom=70, left=100, right=100)
        _set_cell_shading(cell, "F2F4F8")
        p = cell.paragraphs[0]
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(0)
        txt = headers[c_idx] if c_idx < len(headers) else ""
        r = p.add_run(str(txt))
        _style_run(r, font_name, max(10, body_pt - 1), bold=True)

    for r_idx, row_vals in enumerate(rows):
        row = tbl.rows[r_idx + 1]
        _set_row_cant_split(row)
        for c_idx in range(ncols):
            cell = row.cells[c_idx]
            _set_cell_margins(cell, top=65, bottom=65, left=100, right=100)
            p = cell.paragraphs[0]
            p.paragraph_format.space_before = Pt(0)
            p.paragraph_format.space_after = Pt(0)
            txt = row_vals[c_idx] if c_idx < len(row_vals) else ""
            r = p.add_run(str(txt))
            _style_run(r, font_name, max(10, body_pt - 1))

    sp = doc.add_paragraph()
    sp.paragraph_format.space_before = Pt(0)
    sp.paragraph_format.space_after = Pt(4)


def _add_section_body(
    doc: Document,
    sec: dict[str, Any],
    font_name: str,
    body_pt: float,
    tmp_dir: Path,
    fig_counter: list[int],
    tbl_counter: list[int],
    chapter_prefix: str = "",
) -> None:
    paragraphs = sec.get("paragraphs") or []
    for para in paragraphs:
        text = str(para or "").strip()
        if text:
            _add_body_paragraph(doc, text, font_name, body_pt, first_line_indent=0.3)

    bullets = sec.get("bullets") or []
    for item in bullets:
        text = str(item or "").strip()
        if not text:
            continue
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        p.paragraph_format.left_indent = Inches(0.35)
        p.paragraph_format.first_line_indent = Inches(-0.18)
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(4)
        p.paragraph_format.line_spacing = 1.25
        rb = p.add_run("•  ")
        _style_run(rb, font_name, body_pt, bold=True)
        # Support "Label: description" bold lead-in naturally
        if ":" in text and len(text.split(":", 1)[0]) <= 42:
            lead, rest = text.split(":", 1)
            r1 = p.add_run(lead + ":")
            _style_run(r1, font_name, body_pt, bold=True)
            r2 = p.add_run(rest)
            _style_run(r2, font_name, body_pt)
        else:
            r = p.add_run(text)
            _style_run(r, font_name, body_pt)

    # Optional table
    table_obj = sec.get("table")
    if isinstance(table_obj, dict) and table_obj.get("headers") and table_obj.get("rows"):
        tbl_counter[0] += 1
        num_label = f"{chapter_prefix}.{tbl_counter[0]}" if chapter_prefix else str(tbl_counter[0])
        cap_text = str(table_obj.get("caption") or "").strip()
        full_cap = f"Table {num_label}: {cap_text}" if cap_text else f"Table {num_label}"
        _add_structured_table(
            doc,
            [str(h) for h in table_obj["headers"]],
            [[str(c) for c in rw] for rw in table_obj["rows"]],
            font_name,
            body_pt,
            caption=full_cap,
        )

    # Optional structured diagram rendered cleanly via Pillow
    diagram_obj = sec.get("diagram")
    if isinstance(diagram_obj, dict) and diagram_obj.get("nodes"):
        try:
            fig_counter[0] += 1
            diag_path = tmp_dir / f"diag_{fig_counter[0]}.png"
            render_structured_diagram(diagram_obj, diag_path)
            p_img = doc.add_paragraph()
            p_img.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p_img.paragraph_format.space_before = Pt(8)
            p_img.paragraph_format.space_after = Pt(4)
            p_img.paragraph_format.keep_with_next = True
            p_img.add_run().add_picture(str(diag_path), width=Inches(5.8))

            num_label = f"{chapter_prefix}.{fig_counter[0]}" if chapter_prefix else str(fig_counter[0])
            cap = str(diagram_obj.get("caption") or diagram_obj.get("title") or "Process Diagram").strip()
            src_attr = str(diagram_obj.get("source") or "Prepared by Student").strip()
            p_cap = _add_centered_line(
                doc,
                f"Figure {num_label}: {cap} (Source: {src_attr})",
                font_name,
                max(10, body_pt - 1),
                italic=True,
                color=COLOR_MUTED,
                space_after=8,
            )
            p_cap.paragraph_format.keep_together = True
        except Exception:
            pass


def _add_evaluation_table(
    doc: Document,
    columns: list[str],
    rubric_rows: list[list[Any]],
    font_name: str,
    body_pt: float,
) -> None:
    tbl = doc.add_table(rows=1 + len(rubric_rows), cols=3)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    _set_table_borders(tbl, color="222222", sz="6")

    col_widths = [Inches(3.6), Inches(1.1), Inches(1.5)]
    hdr = tbl.rows[0]
    _set_row_header(hdr)
    _set_row_cant_split(hdr)
    for i, label in enumerate(columns[:3]):
        cell = hdr.cells[i]
        cell.width = col_widths[i]
        cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
        _set_cell_margins(cell, top=80, bottom=80, left=110, right=110)
        _set_cell_shading(cell, "F5F5F5")
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(0)
        r = p.add_run(str(label))
        _style_run(r, font_name, body_pt, bold=True)

    for idx, triple in enumerate(rubric_rows):
        row = tbl.rows[idx + 1]
        _set_row_cant_split(row)
        crit = str(triple[0]) if len(triple) > 0 else ""
        marks = str(triple[1]) if len(triple) > 1 and triple[1] is not None else "2"
        # NEVER populate awarded marks — strictly reserved for faculty input
        vals = [crit, marks, ""]
        for c_i, val in enumerate(vals):
            cell = row.cells[c_i]
            cell.width = col_widths[c_i]
            cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
            _set_cell_margins(cell, top=75, bottom=75, left=110, right=110)
            p = cell.paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.LEFT if c_i == 0 else WD_ALIGN_PARAGRAPH.CENTER
            p.paragraph_format.space_before = Pt(0)
            p.paragraph_format.space_after = Pt(0)
            r = p.add_run(val)
            _style_run(r, font_name, body_pt, bold=(c_i == 1))


def _add_feedback_space(doc: Document, heading_text: str, font_name: str, subheading_pt: float, body_pt: float) -> None:
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(14)
    p.paragraph_format.space_after = Pt(6)
    p.paragraph_format.keep_with_next = True
    r = p.add_run(heading_text)
    _style_run(r, font_name, subheading_pt, bold=True)

    # Clean blank lined remarks box for actual faculty remarks
    tbl = doc.add_table(rows=1, cols=1)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    _set_table_borders(tbl, color="888888", sz="4")
    cell = tbl.cell(0, 0)
    cell.width = Inches(6.2)
    _set_cell_margins(cell, top=100, bottom=100, left=120, right=120)
    _set_row_cant_split(tbl.rows[0])
    cp = cell.paragraphs[0]
    cp.paragraph_format.space_before = Pt(0)
    cp.paragraph_format.space_after = Pt(0)
    cp.paragraph_format.line_spacing = 1.8
    r_blank = cp.add_run("\n\n\n")
    _style_run(r_blank, font_name, body_pt)


def _add_references_block(doc: Document, references: list[dict[str, Any]], font_name: str, heading_pt: float, body_pt: float, bookmark_id: Optional[int] = None, bookmark_name: Optional[str] = None) -> None:
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(14)
    p.paragraph_format.space_after = Pt(6)
    p.paragraph_format.keep_with_next = True
    r = p.add_run("References")
    _style_run(r, font_name, heading_pt, bold=True, underline=True)
    if bookmark_id is not None and bookmark_name:
        _add_bookmark(p, bookmark_id, bookmark_name)

    clean_refs: list[dict[str, str]] = []
    for ref in references:
        if isinstance(ref, dict):
            cit = str(ref.get("citation") or ref.get("title") or "").strip()
            if cit:
                clean_refs.append({"citation": cit, "url": str(ref.get("url") or "").strip()})
        elif isinstance(ref, str) and ref.strip():
            # Strip redundant leading numbering like "[1] " or "1. " so numbered list stays clean
            raw_cit = re.sub(r"^(?:\[\d+\]|\d+[.)])\s*", "", ref.strip())
            if raw_cit:
                clean_refs.append({"citation": raw_cit, "url": ""})

    if not clean_refs:
        _add_body_paragraph(
            doc,
            "[No references added yet — add real verified sources in the editor before final submission.]",
            font_name,
            body_pt,
            align=WD_ALIGN_PARAGRAPH.LEFT,
        )
        return

    for idx, ref in enumerate(clean_refs, start=1):
        cit = ref["citation"]
        url = ref["url"]
        pr = doc.add_paragraph()
        pr.paragraph_format.left_indent = Inches(0.32)
        pr.paragraph_format.first_line_indent = Inches(-0.32)
        pr.paragraph_format.space_before = Pt(0)
        pr.paragraph_format.space_after = Pt(5)
        pr.paragraph_format.line_spacing = 1.25
        r_num = pr.add_run(f"{idx}. ")
        _style_run(r_num, font_name, body_pt, bold=True)
        r_txt = pr.add_run(cit)
        _style_run(r_txt, font_name, body_pt)
        if url:
            r_url = pr.add_run(f"\n{url}")
            _style_run(r_url, font_name, max(10, body_pt - 1), color=COLOR_DEPT_TEAL)


def _add_signature_pair(
    doc: Document,
    left_label: str,
    right_label: str,
    font_name: str,
    body_pt: float,
    date_str: str = "",
    place_str: str = "",
    include_date_place: bool = False,
) -> None:
    if include_date_place:
        dp = doc.add_paragraph()
        dp.paragraph_format.space_before = Pt(18)
        dp.paragraph_format.space_after = Pt(10)
        dp.paragraph_format.keep_with_next = True
        r1 = dp.add_run(f"Date: {date_str}\n")
        _style_run(r1, font_name, body_pt, bold=True)
        r2 = dp.add_run(f"Place: {place_str}")
        _style_run(r2, font_name, body_pt, bold=True)

    sp = doc.add_paragraph()
    sp.paragraph_format.space_before = Pt(24 if not include_date_place else 10)
    sp.paragraph_format.space_after = Pt(0)
    sp.paragraph_format.keep_with_next = True

    tbl = doc.add_table(rows=1, cols=2)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    _set_table_borderless(tbl)
    row = tbl.rows[0]
    _set_row_cant_split(row)

    c_left, c_right = row.cells[0], row.cells[1]
    c_left.width = Inches(3.1)
    c_right.width = Inches(3.1)

    pl = c_left.paragraphs[0]
    pl.alignment = WD_ALIGN_PARAGRAPH.LEFT
    pl.paragraph_format.keep_together = True
    rl = pl.add_run(f"_______________________\n{left_label}")
    _style_run(rl, font_name, body_pt, bold=True)

    pr = c_right.paragraphs[0]
    pr.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    pr.paragraph_format.keep_together = True
    rr = pr.add_run(f"_______________________\n{right_label}")
    _style_run(rr, font_name, body_pt, bold=True)


def validate_report_before_export(
    report_type: str,
    draft_data: dict[str, Any],
    template: dict[str, Any],
) -> tuple[dict[str, Any], list[str]]:
    """Validate required fields, branch code, academic year, and check for unresolved merge tokens."""
    errors: list[str] = []
    academic_year = validate_academic_year(draft_data.get("academicYear"), required=True)
    title = str(draft_data.get("title") or "").strip()
    if not title:
        errors.append("Report title / topic is required.")
    student_name = str(draft_data.get("studentName") or "").strip()
    if not student_name:
        errors.append("Student Name is required.")
    roll_number = validate_roll_number_preserve_zeros(draft_data.get("rollNumber"), required=True)

    branch_code: Optional[str] = None
    branch_rec: Optional[dict[str, Any]] = None
    if report_type == "mini":
        branch_code = validate_branch_code(draft_data.get("branchCode"), template, required=True)
        branch_rec = template["branches"][branch_code]
    elif draft_data.get("branchCode"):
        branch_code = validate_branch_code(draft_data.get("branchCode"), template, required=False)
        branch_rec = template["branches"].get(branch_code) if branch_code else None

    if report_type == "seminar":
        mode = str(draft_data.get("mode") or "").strip()
        if mode and mode not in ("Offline", "Online"):
            errors.append("Mode of Presentation must be 'Offline' or 'Online'.")
        dur_val = draft_data.get("durationValue")
        if dur_val is not None and str(dur_val).strip() != "":
            try:
                if float(dur_val) <= 0:
                    errors.append("Seminar duration must be a positive number.")
            except ValueError:
                errors.append("Seminar duration must be a positive number.")

    if errors:
        raise HTTPException(status_code=400, detail=" ".join(errors))

    resolved = {
        "academicYear": academic_year,
        "title": title,
        "titleUpper": title.upper(),
        "studentName": student_name,
        "rollNumber": roll_number,
        "branchCode": branch_code,
        "branchRec": branch_rec,
    }
    return resolved, errors


def build_report_docx(
    report_type: str,
    draft_data: dict[str, Any],
    template: dict[str, Any],
    out_path: Path,
    attached_files: Optional[list[dict[str, Any]]] = None,
    pageref_overrides: Optional[dict[str, str]] = None,
) -> dict[str, Any]:
    """Generate a genuine, editable OOXML Word (.docx) file following the exact SRIT report contract.
    Returns metadata including bookmark map, unresolved token warnings, and paper/font settings."""
    resolved, _ = validate_report_before_export(report_type, draft_data, template)

    inst = template["institution"]
    prog = template["programme"]
    default_style = template.get("reportStyle", {})
    user_style = draft_data.get("style") if isinstance(draft_data.get("style"), dict) else {}

    font_name = str(user_style.get("font") or default_style.get("font") or "Times New Roman").strip()
    heading_pt = float(user_style.get("headingPt") or default_style.get("headingPt") or 16)
    subheading_pt = float(user_style.get("subheadingPt") or default_style.get("subheadingPt") or 14)
    body_pt = float(user_style.get("bodyPt") or default_style.get("bodyPt") or 12)

    default_paper = template.get(report_type, {}).get("paper", "A4")
    paper = str(user_style.get("paper") or default_paper or "A4").strip()
    if paper not in ("A4", "Letter"):
        paper = default_paper

    doc = Document()
    _enable_update_fields_on_open(doc)

    # Configure base Normal style
    normal_style = doc.styles["Normal"]
    normal_style.font.name = font_name
    normal_style.font.size = Pt(body_pt)
    normal_style.font.color.rgb = COLOR_BLACK

    section = doc.sections[0]
    if paper == "Letter":
        section.page_width = Inches(8.5)
        section.page_height = Inches(11.0)
    else:
        section.page_width = Mm(210)
        section.page_height = Mm(297)
    section.top_margin = Mm(24)
    section.bottom_margin = Mm(24)
    section.left_margin = Mm(27)
    section.right_margin = Mm(24)
    _add_page_number_footer(section, font_name, int(body_pt))

    unresolved_tokens: list[str] = []
    bookmarks: list[dict[str, str]] = []
    overrides = pageref_overrides or {}

    with tempfile.TemporaryDirectory(prefix="srit_docx_") as tmp_str:
        tmp_dir = Path(tmp_str)
        if report_type == "mini":
            _build_mini_project(
                doc, draft_data, template, resolved, font_name, heading_pt, subheading_pt, body_pt,
                tmp_dir, unresolved_tokens, bookmarks, overrides,
            )
        elif report_type == "caseStudy":
            _build_case_study(
                doc, draft_data, template, resolved, font_name, heading_pt, subheading_pt, body_pt,
                tmp_dir,
            )
        elif report_type == "seminar":
            _build_seminar(
                doc, draft_data, template, resolved, font_name, heading_pt, subheading_pt, body_pt,
                tmp_dir, attached_files or [],
            )
        else:
            raise HTTPException(status_code=400, detail=f"Unknown report type '{report_type}'.")

        out_path.parent.mkdir(parents=True, exist_ok=True)
        doc.save(str(out_path))

    return {
        "paper": paper,
        "font": font_name,
        "headingPt": heading_pt,
        "subheadingPt": subheading_pt,
        "bodyPt": body_pt,
        "bookmarks": bookmarks,
        "unresolvedTokens": sorted(set(unresolved_tokens)),
    }


def _build_mini_project(
    doc: Document,
    draft: dict[str, Any],
    template: dict[str, Any],
    resolved: dict[str, Any],
    font_name: str,
    heading_pt: float,
    subheading_pt: float,
    body_pt: float,
    tmp_dir: Path,
    unresolved_tokens: list[str],
    bookmarks: list[dict[str, str]],
    pageref_overrides: dict[str, str],
) -> None:
    inst = template["institution"]
    prog = template["programme"]
    mini = template["mini"]
    branch_rec = resolved["branchRec"]
    assert branch_rec is not None

    guide_name = str(draft.get("guideName") or "").strip()
    guide_qual = str(draft.get("guideQualifications") or "").strip()
    guide_desig = str(draft.get("guideDesignation") or "").strip()
    coord_name = str(draft.get("coordinatorName") or "").strip()
    coord_qual = str(draft.get("coordinatorQualifications") or "").strip()
    coord_desig = str(draft.get("coordinatorDesignation") or "").strip()
    hod_name = str(draft.get("hodName") or "").strip()
    hod_qual = str(draft.get("hodQualifications") or "").strip()
    hod_desig = str(draft.get("hodDesignation") or "").strip()
    principal_name = str(draft.get("principalName") or "").strip()
    chairperson_name = str(draft.get("chairpersonName") or "").strip()
    secretary_name = str(draft.get("secretaryName") or "").strip()
    assessment_label = str(draft.get("assessmentLabel") or "CAA").strip() or "CAA"
    date_str = format_date_ddmmyyyy(draft.get("date"))
    place_str = str(draft.get("place") or inst.get("location") or "Ananthapuramu").strip()
    topic_chapter_title = str(draft.get("topicChapterTitle") or resolved["titleUpper"]).strip().upper()

    merge_values = {
        "titleUpper": resolved["titleUpper"],
        "studentName": resolved["studentName"],
        "rollNumber": resolved["rollNumber"],
        "assessmentLabel": assessment_label,
        "academicYear": resolved["academicYear"],
        "guideName": guide_name,
        "hodName": hod_name,
        "department": branch_rec["department"],
        "principalName": principal_name,
        "collegeName": inst["name"],
        "chairpersonName": chairperson_name,
        "secretaryName": secretary_name,
        "topicChapterTitle": topic_chapter_title,
    }

    # ==================== 1. COVER (NO "Cover" HEADING) ====================
    _add_centered_line(doc, mini["coverLine"], font_name, body_pt + 1, bold=True, italic=True, space_before=10, space_after=10)
    _add_centered_line(doc, resolved["title"], font_name, heading_pt + 2, bold=True, color=COLOR_TITLE_RUST, space_after=10)
    for line in mini.get("degreeLeadIn", []):
        _add_centered_line(doc, line, font_name, body_pt, bold=True, italic=True, space_after=3)
    _add_centered_line(doc, prog["degree"].upper(), font_name, subheading_pt + 1, bold=True, color=COLOR_COLLEGE_BROWN, space_before=8, space_after=4)
    _add_centered_line(doc, "in", font_name, body_pt, bold=True, italic=True, space_after=4)
    _add_centered_line(doc, branch_rec["branch"].upper(), font_name, subheading_pt, bold=True, color=COLOR_BRANCH_GREEN, space_after=2)
    if branch_rec.get("specialization"):
        _add_centered_line(
            doc,
            f"({branch_rec['specialization'].upper()})",
            font_name,
            subheading_pt - 1,
            bold=True,
            color=COLOR_BRANCH_GREEN,
            space_after=6,
        )
    _add_centered_line(doc, "by", font_name, body_pt, bold=True, italic=True, space_before=4, space_after=6)
    _add_centered_line(
        doc,
        f"{resolved['studentName']}    ({resolved['rollNumber']})",
        font_name,
        body_pt + 1,
        bold=True,
        color=COLOR_DEPT_TEAL,
        space_after=12,
    )

    guide_line = " ".join(x for x in (guide_name, guide_qual) if x)
    if guide_line or guide_desig:
        _add_centered_line(doc, "Under the Guidance of", font_name, body_pt, bold=True, space_after=4)
        if guide_line:
            _add_centered_line(doc, guide_line, font_name, body_pt + 1, bold=True, color=COLOR_DEPT_TEAL, space_after=2)
        if guide_desig:
            _add_centered_line(doc, guide_desig, font_name, body_pt, bold=True, space_after=8)

    _add_logo_or_monogram(doc, inst, font_name)

    _add_centered_line(doc, branch_rec["department"].upper(), font_name, body_pt + 0.5, bold=True, color=COLOR_DEPT_TEAL, space_before=10, space_after=4)
    _add_centered_line(doc, inst["name"].upper(), font_name, subheading_pt, bold=True, color=COLOR_COLLEGE_BROWN, space_after=2)
    _add_centered_line(doc, f"({inst['status'].upper()}) {inst['location'].upper()}", font_name, body_pt + 1, bold=True, color=COLOR_COLLEGE_BROWN, space_after=3)
    _add_centered_line(doc, inst["affiliationLine"], font_name, 8.5, color=COLOR_COLLEGE_BROWN, space_after=12)
    _add_centered_line(doc, resolved["academicYear"], font_name, subheading_pt, bold=True, color=COLOR_BRANCH_GREEN, space_after=0)

    # ==================== 2. VISION & MISSION ====================
    doc.add_page_break()
    _add_centered_line(doc, "VISION & MISSION", font_name, heading_pt, bold=True, space_after=10)
    _add_centered_line(doc, "INSTITUTION VISION AND MISSION", font_name, subheading_pt, bold=True, space_after=8)

    pv = doc.add_paragraph()
    pv.paragraph_format.space_after = Pt(4)
    pv.paragraph_format.keep_with_next = True
    _style_run(pv.add_run("VISION:"), font_name, body_pt, bold=True)
    _add_body_paragraph(doc, inst["vision"], font_name, body_pt, space_after=8)

    pm = doc.add_paragraph()
    pm.paragraph_format.space_after = Pt(4)
    pm.paragraph_format.keep_with_next = True
    _style_run(pm.add_run("MISSION:"), font_name, body_pt, bold=True)
    for m_key, m_text in get_sorted_institution_missions(inst):
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(5)
        p.paragraph_format.line_spacing = 1.25
        _style_run(p.add_run(f"{m_key}: "), font_name, body_pt, bold=True)
        _style_run(p.add_run(m_text), font_name, body_pt)

    _add_centered_line(doc, "DEPARTMENT VISION AND MISSION", font_name, subheading_pt, bold=True, space_before=12, space_after=8)

    pdv = doc.add_paragraph()
    pdv.paragraph_format.space_after = Pt(4)
    pdv.paragraph_format.keep_with_next = True
    _style_run(pdv.add_run("VISION:"), font_name, body_pt, bold=True)
    _add_body_paragraph(doc, branch_rec["vision"], font_name, body_pt, space_after=8)

    pdm = doc.add_paragraph()
    pdm.paragraph_format.space_after = Pt(4)
    pdm.paragraph_format.keep_with_next = True
    _style_run(pdm.add_run("MISSION:"), font_name, body_pt, bold=True)
    for _raw_key, dm_label, dm_text in get_sorted_department_missions(branch_rec):
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(5)
        p.paragraph_format.line_spacing = 1.25
        # Exact requirement: Display DM1 as bold "DM 1" followed by exact statement (MEC has DM 4, never truncated)
        _style_run(p.add_run(f"{dm_label}: "), font_name, body_pt, bold=True)
        _style_run(p.add_run(dm_text), font_name, body_pt)

    # ==================== 3. CERTIFICATE ====================
    doc.add_page_break()
    _add_centered_line(doc, inst["name"].upper(), font_name, subheading_pt, bold=True, color=COLOR_COLLEGE_BROWN, space_after=2)
    _add_centered_line(doc, f"({inst['status'].upper()}) {inst['location'].upper()}", font_name, body_pt + 1, bold=True, color=COLOR_COLLEGE_BROWN, space_after=2)
    _add_centered_line(doc, inst["affiliationLine"], font_name, 8.5, color=COLOR_COLLEGE_BROWN, space_after=10)
    _add_logo_or_monogram(doc, inst, font_name)
    _add_centered_line(doc, "Certificate", font_name, heading_pt + 2, bold=True, underline=True, color=COLOR_DEPT_TEAL, space_before=14, space_after=14)

    cert_merged, cert_missing = safe_merge_template(mini["certificate"], merge_values)
    unresolved_tokens.extend(cert_missing)
    _add_body_paragraph(doc, cert_merged, font_name, body_pt, first_line_indent=0.4, line_spacing=1.5, space_after=28)

    roles = mini.get("certificateRoles", ["Course Coordinator", "Head of the Department"])
    sig_tbl = doc.add_table(rows=1, cols=2)
    sig_tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    _set_table_borderless(sig_tbl)
    _set_row_cant_split(sig_tbl.rows[0])
    left_c, right_c = sig_tbl.rows[0].cells[0], sig_tbl.rows[0].cells[1]
    left_c.width = Inches(3.1)
    right_c.width = Inches(3.1)

    pl = left_c.paragraphs[0]
    pl.paragraph_format.keep_together = True
    _style_run(pl.add_run(f"{roles[0]}\n\n"), font_name, body_pt, bold=True)
    coord_header = " ".join(x for x in (coord_name, coord_qual) if x)
    if coord_header:
        _style_run(pl.add_run(coord_header + "\n"), font_name, body_pt, bold=True)
    if coord_desig:
        _style_run(pl.add_run(coord_desig), font_name, body_pt)

    pr = right_c.paragraphs[0]
    pr.paragraph_format.keep_together = True
    _style_run(pr.add_run(f"{roles[1]}\n\n"), font_name, body_pt, bold=True)
    hod_header = " ".join(x for x in (hod_name, hod_qual) if x)
    if hod_header:
        _style_run(pr.add_run(hod_header + "\n"), font_name, body_pt, bold=True)
    hod_role_line = hod_desig or f"Head of {branch_rec['department']}"
    if hod_role_line:
        _style_run(pr.add_run(hod_role_line), font_name, body_pt)

    dp_cert = doc.add_paragraph()
    dp_cert.paragraph_format.space_before = Pt(28)
    dp_cert.paragraph_format.keep_together = True
    _style_run(dp_cert.add_run(f"Date: {date_str}\n"), font_name, body_pt)
    _style_run(dp_cert.add_run(f"Place: {place_str}"), font_name, body_pt)

    # ==================== 4. DECLARATION ====================
    doc.add_page_break()
    _add_centered_line(doc, "DECLARATION", font_name, heading_pt, bold=True, space_before=6, space_after=18)
    decl_merged, decl_missing = safe_merge_template(mini["declaration"], merge_values)
    unresolved_tokens.extend(decl_missing)
    _add_body_paragraph(doc, decl_merged, font_name, body_pt, first_line_indent=0.4, line_spacing=1.5, space_after=28)

    dp_decl = doc.add_paragraph()
    dp_decl.paragraph_format.keep_together = True
    _style_run(dp_decl.add_run(f"Place: {place_str}\n"), font_name, body_pt)
    _style_run(dp_decl.add_run(f"Date: {date_str}"), font_name, body_pt)

    p_assoc = doc.add_paragraph()
    p_assoc.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    p_assoc.paragraph_format.space_before = Pt(36)
    p_assoc.paragraph_format.keep_together = True
    _style_run(p_assoc.add_run(f"{mini.get('signOff', 'Course Mini Project Associate')}\n\n"), font_name, body_pt, bold=True)
    _style_run(p_assoc.add_run(f"{resolved['studentName']}    {resolved['rollNumber']}"), font_name, body_pt)

    # ==================== 5. ACKNOWLEDGEMENT ====================
    doc.add_page_break()
    _add_centered_line(doc, "ACKNOWLEDGEMENT", font_name, heading_pt, bold=True, space_before=4, space_after=14)
    for ack_tpl in mini.get("acknowledgement", []):
        merged_ack, ack_missing = safe_merge_template(ack_tpl, merge_values)
        unresolved_tokens.extend(ack_missing)
        _add_body_paragraph(doc, merged_ack, font_name, body_pt, first_line_indent=0.4, line_spacing=1.35, space_after=8)

    p_ack_sig = doc.add_paragraph()
    p_ack_sig.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    p_ack_sig.paragraph_format.space_before = Pt(28)
    p_ack_sig.paragraph_format.keep_together = True
    _style_run(p_ack_sig.add_run(f"{mini.get('signOff', 'Course Mini Project Associate')}\n\n"), font_name, body_pt, bold=True)
    _style_run(p_ack_sig.add_run(f"{resolved['studentName']}    {resolved['rollNumber']}"), font_name, body_pt)

    # ==================== 6. ABSTRACT ====================
    bm_id = 10
    doc.add_page_break()
    p_abs = _add_centered_line(doc, "Abstract", font_name, heading_pt, bold=True, space_after=12, keep_with_next=True)
    _add_bookmark(p_abs, bm_id, "toc_abstract")
    bookmarks.append({"bookmark": "toc_abstract", "label": "Abstract", "searchText": "Abstract", "level": "0"})
    bm_id += 1

    abstract_sec = _find_section(draft, "abstract")
    if abstract_sec and (abstract_sec.get("paragraphs") or abstract_sec.get("bullets")):
        _add_section_body(doc, abstract_sec, font_name, body_pt, tmp_dir, [0], [0])
    else:
        _add_body_paragraph(doc, "[Abstract pending — draft chapters first, then generate or enter the Abstract.]", font_name, body_pt, first_line_indent=0.35)

    # Build chapter structure from draft sections
    chapters_spec = _resolve_mini_chapters(draft, mini, merge_values)

    # ==================== 7. CONTENTS (BOOKMARK + PAGEREF TABLE) ====================
    doc.add_page_break()
    toc_entries: list[tuple[str, str, str, bool]] = [
        ("Abstract", "toc_abstract", "Abstract", True),
    ]
    for ch in chapters_spec:
        ch_num = ch["number"]
        ch_bm = f"toc_ch_{ch_num}"
        ch_label = f"Chapter {ch_num}: {ch['title']}"
        toc_entries.append((ch_label, ch_bm, f"CHAPTER {ch_num}: {ch['title']}", True))
        for sub in ch["subsections"]:
            sub_bm = f"toc_sec_{sub['code'].replace('.', '_')}"
            sub_label = f"    {sub['code']}  {sub['title']}"
            toc_entries.append((sub_label, sub_bm, f"{sub['code']} {sub['title']}", False))
    toc_entries.append(("Conclusion", "toc_conclusion", "Conclusion", True))
    toc_entries.append(("References", "toc_references", "References", True))

    toc_tbl = doc.add_table(rows=1 + len(toc_entries), cols=2)
    toc_tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    _set_table_borders(toc_tbl, color="222222", sz="6")

    hdr_row = toc_tbl.rows[0]
    _set_row_header(hdr_row)
    _set_row_cant_split(hdr_row)
    hdr_row.cells[0].width = Inches(5.1)
    hdr_row.cells[1].width = Inches(1.1)
    _set_cell_margins(hdr_row.cells[0], top=90, bottom=90, left=120, right=120)
    _set_cell_margins(hdr_row.cells[1], top=90, bottom=90, left=80, right=80)
    p_h0 = hdr_row.cells[0].paragraphs[0]
    p_h0.alignment = WD_ALIGN_PARAGRAPH.CENTER
    _style_run(p_h0.add_run("Contents"), font_name, subheading_pt, bold=True)
    p_h1 = hdr_row.cells[1].paragraphs[0]
    p_h1.alignment = WD_ALIGN_PARAGRAPH.CENTER
    _style_run(p_h1.add_run("Pg no"), font_name, subheading_pt, bold=True)

    for idx, (label, bm_name, _search_text, is_major) in enumerate(toc_entries, start=1):
        row = toc_tbl.rows[idx]
        _set_row_cant_split(row)
        c0, c1 = row.cells[0], row.cells[1]
        c0.width = Inches(5.1)
        c1.width = Inches(1.1)
        _set_cell_margins(c0, top=60, bottom=60, left=120, right=100)
        _set_cell_margins(c1, top=60, bottom=60, left=80, right=80)
        p0 = c0.paragraphs[0]
        p0.paragraph_format.space_before = Pt(0)
        p0.paragraph_format.space_after = Pt(0)
        _style_run(p0.add_run(label), font_name, max(10.5, body_pt - 0.5), bold=is_major)
        p1 = c1.paragraphs[0]
        p1.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p1.paragraph_format.space_before = Pt(0)
        p1.paragraph_format.space_after = Pt(0)
        cached_pg = pageref_overrides.get(bm_name, "1")
        _add_pageref_field(p1, bm_name, font_name, int(max(10, body_pt - 0.5)), cached_page=cached_pg)

    # ==================== CHAPTERS 1..4 ====================
    for ch in chapters_spec:
        doc.add_page_break()
        ch_num = ch["number"]
        ch_heading = f"CHAPTER {ch_num}: {ch['title']}"
        ch_bm = f"toc_ch_{ch_num}"
        p_ch = _add_centered_line(doc, ch_heading, font_name, heading_pt, bold=True, underline=True, space_after=12, keep_with_next=True)
        _add_bookmark(p_ch, bm_id, ch_bm)
        bookmarks.append({"bookmark": ch_bm, "label": f"Chapter {ch_num}: {ch['title']}", "searchText": ch_heading, "level": "1"})
        bm_id += 1

        fig_counter = [0]
        tbl_counter = [0]
        for sub in ch["subsections"]:
            sub_bm = f"toc_sec_{sub['code'].replace('.', '_')}"
            sub_heading = f"{sub['code']} {sub['title']}"
            p_sub = doc.add_paragraph()
            p_sub.paragraph_format.space_before = Pt(10)
            p_sub.paragraph_format.space_after = Pt(5)
            p_sub.paragraph_format.keep_with_next = True
            _style_run(p_sub.add_run(sub_heading), font_name, subheading_pt, bold=True)
            _add_bookmark(p_sub, bm_id, sub_bm)
            bookmarks.append({"bookmark": sub_bm, "label": sub_heading, "searchText": sub_heading, "level": "2"})
            bm_id += 1
            _add_section_body(doc, sub["data"], font_name, body_pt, tmp_dir, fig_counter, tbl_counter, chapter_prefix=str(ch_num))

    # ==================== END MATTER: CONCLUSION & REFERENCES ====================
    doc.add_page_break()
    p_conc = doc.add_paragraph()
    p_conc.paragraph_format.space_before = Pt(6)
    p_conc.paragraph_format.space_after = Pt(8)
    p_conc.paragraph_format.keep_with_next = True
    _style_run(p_conc.add_run("Conclusion"), font_name, heading_pt, bold=True, underline=True)
    _add_bookmark(p_conc, bm_id, "toc_conclusion")
    bookmarks.append({"bookmark": "toc_conclusion", "label": "Conclusion", "searchText": "Conclusion", "level": "1"})
    bm_id += 1

    conc_sec = _find_section(draft, "conclusion")
    if conc_sec and (conc_sec.get("paragraphs") or conc_sec.get("bullets")):
        _add_section_body(doc, conc_sec, font_name, body_pt, tmp_dir, [0], [0])
    else:
        _add_body_paragraph(doc, "[Enter Conclusion in the editor before final submission.]", font_name, body_pt)

    _add_references_block(
        doc,
        _extract_references_list(draft),
        font_name,
        heading_pt,
        body_pt,
        bookmark_id=bm_id,
        bookmark_name="toc_references",
    )
    bookmarks.append({"bookmark": "toc_references", "label": "References", "searchText": "References", "level": "1"})


def _build_case_study(
    doc: Document,
    draft: dict[str, Any],
    template: dict[str, Any],
    resolved: dict[str, Any],
    font_name: str,
    heading_pt: float,
    subheading_pt: float,
    body_pt: float,
    tmp_dir: Path,
) -> None:
    inst = template["institution"]
    cs = template["caseStudy"]
    branch_rec = resolved.get("branchRec")
    department = str(draft.get("department") or (branch_rec["department"] if branch_rec else "Department of Computer Science and Engineering (AI&DS)")).strip()
    class_line = str(draft.get("classLine") or _build_class_line(draft)).strip()

    # ==================== PAGE 1: COVER ====================
    _add_letterhead_banner(doc, inst, font_name)
    _add_centered_line(doc, cs["coverLine"], font_name, heading_pt, bold=True, italic=True, space_before=12, space_after=14)
    _add_centered_line(doc, f"“{resolved['title']}”", font_name, heading_pt + 1, bold=True, space_after=16)
    _add_centered_line(doc, "By", font_name, body_pt + 1, bold=True, space_after=10)
    _add_centered_line(doc, f"{resolved['studentName']}   ({resolved['rollNumber']})", font_name, body_pt + 1, bold=True, space_after=10)
    if class_line:
        _add_centered_line(doc, class_line, font_name, body_pt + 1, bold=True, space_after=16)

    _add_logo_or_monogram(doc, inst, font_name)

    _add_centered_line(doc, department.upper(), font_name, body_pt + 0.5, bold=True, color=COLOR_DEPT_TEAL, space_before=18, space_after=5)
    _add_centered_line(doc, inst["name"].upper(), font_name, subheading_pt, bold=True, color=COLOR_COLLEGE_BROWN, space_after=3)
    _add_centered_line(doc, f"({inst['status'].upper()}),", font_name, body_pt + 1, bold=True, color=COLOR_COLLEGE_BROWN, space_after=3)
    _add_centered_line(doc, f"{inst['location'].upper()} - 515701", font_name, body_pt + 1, bold=True, color=COLOR_COLLEGE_BROWN, space_after=5)
    _add_centered_line(doc, inst["affiliationLine"], font_name, 8.5, color=COLOR_COLLEGE_BROWN, space_after=16)
    _add_centered_line(doc, resolved["academicYear"], font_name, subheading_pt, bold=True, color=COLOR_BRANCH_GREEN, space_after=0)

    # ==================== PAGE 2: 9-ROW COURSE TABLE ====================
    doc.add_page_break()
    field_values = {
        "courseTitle": str(draft.get("courseTitle") or "").strip(),
        "courseCode": str(draft.get("courseCode") or "").strip(),
        "classLine": class_line,
        "courseType": str(draft.get("courseType") or "Theory").strip(),
        "regulation": str(draft.get("regulation") or "SRIT R23").strip(),
        "coordinator": str(draft.get("coordinatorName") or draft.get("coordinator") or "").strip(),
        "studentName": resolved["studentName"],
        "rollNumber": resolved["rollNumber"],
        "title": resolved["title"],
    }
    _add_metadata_kv_table(doc, cs["fields"], field_values, font_name, body_pt)

    # ==================== 9 CONSECUTIVELY NUMBERED SECTIONS ====================
    fig_counter = [0]
    tbl_counter = [0]
    for idx, heading_label in enumerate(cs["sections"], start=1):
        sec_id = _section_slug(heading_label)
        p_h = doc.add_paragraph()
        p_h.paragraph_format.space_before = Pt(12)
        p_h.paragraph_format.space_after = Pt(5)
        p_h.paragraph_format.keep_with_next = True
        _style_run(p_h.add_run(f"{idx}. {heading_label}"), font_name, subheading_pt, bold=True)
        sec_data = _find_section(draft, sec_id) or _find_section(draft, heading_label) or _find_section(draft, str(idx))
        if sec_data:
            _add_section_body(doc, sec_data, font_name, body_pt, tmp_dir, fig_counter, tbl_counter)

    # ==================== END MATTER ====================
    p_eval = doc.add_paragraph()
    p_eval.paragraph_format.space_before = Pt(14)
    p_eval.paragraph_format.space_after = Pt(6)
    p_eval.paragraph_format.keep_with_next = True
    _style_run(p_eval.add_run("Evaluation Parameters"), font_name, subheading_pt, bold=True)

    rubric = draft.get("rubric") if isinstance(draft.get("rubric"), list) and draft["rubric"] else cs["rubric"]
    _add_evaluation_table(doc, template["evaluationColumns"], rubric, font_name, body_pt)

    _add_feedback_space(doc, "Faculty Feedback / Remarks", font_name, subheading_pt, body_pt)
    refs_list = _extract_references_list(draft)
    _add_references_block(doc, refs_list, font_name, subheading_pt, body_pt)

    sig_labels = template.get("signatureLabels", ["Signature of the Student", "Signature of the Faculty"])
    _add_signature_pair(
        doc,
        sig_labels[0],
        sig_labels[1],
        font_name,
        body_pt,
        date_str=format_date_ddmmyyyy(draft.get("date")),
        place_str=str(draft.get("place") or inst.get("location") or "Ananthapuramu").strip(),
        include_date_place=True,
    )


def _build_seminar(
    doc: Document,
    draft: dict[str, Any],
    template: dict[str, Any],
    resolved: dict[str, Any],
    font_name: str,
    heading_pt: float,
    subheading_pt: float,
    body_pt: float,
    tmp_dir: Path,
    attached_files: list[dict[str, Any]],
) -> None:
    inst = template["institution"]
    sem = template["seminar"]
    branch_rec = resolved.get("branchRec")
    department = str(draft.get("department") or (branch_rec["department"] if branch_rec else "Department of Computer Science and Engineering (AI&DS)")).strip()
    class_line = str(draft.get("classLine") or _build_class_line(draft)).strip()

    guide_name = str(draft.get("guideName") or "").strip()
    guide_qual = str(draft.get("guideQualifications") or "").strip()
    guide_desig = str(draft.get("guideDesignation") or "").strip()
    guide_dept = str(draft.get("guideDepartment") or department).strip()

    # ==================== PAGE 1: COVER ====================
    _add_letterhead_banner(doc, inst, font_name)
    _add_centered_line(doc, sem["coverLine"], font_name, heading_pt, bold=True, italic=True, space_before=8, space_after=6)
    _add_centered_line(doc, "on", font_name, body_pt + 1, bold=True, italic=True, space_after=6)
    _add_centered_line(doc, f"“{resolved['title']}”", font_name, heading_pt, bold=True, color=COLOR_TITLE_RUST, space_after=10)
    _add_centered_line(doc, "by", font_name, body_pt + 0.5, bold=True, space_after=6)
    _add_centered_line(doc, f"{resolved['studentName']}   ({resolved['rollNumber']})", font_name, body_pt + 1, bold=True, space_after=6)
    if class_line:
        _add_centered_line(doc, class_line, font_name, body_pt + 0.5, bold=True, space_after=10)

    _add_centered_line(doc, "Under the Guidance of", font_name, body_pt + 0.5, bold=True, space_after=4)
    g_line = " ".join(x for x in (guide_name, guide_qual) if x)
    if g_line:
        _add_centered_line(doc, g_line, font_name, body_pt + 0.5, bold=True, space_after=2)
    if guide_desig:
        _add_centered_line(doc, guide_desig, font_name, body_pt, bold=True, space_after=2)
    if guide_dept:
        _add_centered_line(doc, guide_dept, font_name, body_pt, bold=True, space_after=8)

    _add_logo_or_monogram(doc, inst, font_name)

    _add_centered_line(doc, department.upper(), font_name, body_pt, bold=True, color=COLOR_DEPT_TEAL, space_before=10, space_after=4)
    _add_centered_line(doc, inst["name"].upper(), font_name, subheading_pt - 0.5, bold=True, color=COLOR_COLLEGE_BROWN, space_after=2)
    _add_centered_line(doc, f"({inst['status'].upper()}), {inst['location'].upper()}", font_name, body_pt + 0.5, bold=True, color=COLOR_COLLEGE_BROWN, space_after=3)
    _add_centered_line(doc, inst["affiliationLine"], font_name, 8.5, color=COLOR_COLLEGE_BROWN, space_after=10)
    _add_centered_line(doc, resolved["academicYear"], font_name, subheading_pt, bold=True, color=COLOR_BRANCH_GREEN, space_after=0)

    # ==================== PAGE 2: 13-ROW TABLE ====================
    doc.add_page_break()
    pres_date = format_date_ddmmyyyy(draft.get("presentationDate"))
    duration = str(draft.get("duration") or "").strip()
    if not duration and draft.get("durationValue"):
        unit = str(draft.get("durationUnit") or "Minutes").strip()
        duration = f"{draft['durationValue']} {unit}".strip()
    sdgs_val = draft.get("sdgs")
    if isinstance(sdgs_val, list):
        sdgs_str = ", ".join(str(x).strip() for x in sdgs_val if str(x).strip())
    else:
        sdgs_str = str(sdgs_val or "").strip()

    field_values = {
        "courseTitle": str(draft.get("courseTitle") or "").strip(),
        "courseCode": str(draft.get("courseCode") or "").strip(),
        "classLine": class_line,
        "courseType": str(draft.get("courseType") or "Theory").strip(),
        "regulation": str(draft.get("regulation") or "SRIT R23").strip(),
        "coordinator": str(draft.get("coordinatorName") or draft.get("coordinator") or "").strip(),
        "studentName": resolved["studentName"],
        "rollNumber": resolved["rollNumber"],
        "title": resolved["title"],
        "presentationDate": pres_date,
        "duration": duration,
        "mode": str(draft.get("mode") or "").strip(),
        "sdgs": sdgs_str,
    }
    _add_metadata_kv_table(doc, sem["fields"], field_values, font_name, body_pt)

    # ==================== 7 BODY SECTIONS ====================
    fig_counter = [0]
    tbl_counter = [0]
    for idx, heading_label in enumerate(sem["sections"], start=1):
        sec_id = _section_slug(heading_label)
        p_h = doc.add_paragraph()
        p_h.paragraph_format.space_before = Pt(12)
        p_h.paragraph_format.space_after = Pt(5)
        p_h.paragraph_format.keep_with_next = True
        _style_run(p_h.add_run(f"{idx}. {heading_label}"), font_name, subheading_pt, bold=True)
        sec_data = _find_section(draft, sec_id) or _find_section(draft, heading_label) or _find_section(draft, str(idx))
        if sec_data:
            _add_section_body(doc, sec_data, font_name, body_pt, tmp_dir, fig_counter, tbl_counter)

    # ==================== STUDENT PHOTOS (ONLY WHEN REAL PHOTOS SUPPLIED) ====================
    photos = [f for f in attached_files if f.get("kind", "seminar_photo") == "seminar_photo" and Path(f.get("storedPath", "")).exists()]
    if photos:
        any_geotagged = any(bool(p.get("isGeotagged")) for p in photos)
        photo_heading = sem.get("photoLabel", "Geo tagged Photos") if any_geotagged else "Photos"

        p_ph = doc.add_paragraph()
        p_ph.paragraph_format.space_before = Pt(14)
        p_ph.paragraph_format.space_after = Pt(8)
        p_ph.paragraph_format.keep_with_next = True
        _style_run(p_ph.add_run(f"{photo_heading}:"), font_name, subheading_pt, bold=True)

        for idx, ph in enumerate(photos, start=1):
            src = Path(ph["storedPath"])
            rot = int(ph.get("rotation") or 0)
            img_path = render_rotated_copy(src, tmp_dir / f"photo_{idx}.jpg", rot)
            with Image.open(img_path) as im:
                iw, ih = im.size

            # Fit proportionally within max 5.6 in width x 3.6 in height so mixed portrait/landscape never stretches or overflows
            max_w_in, max_h_in = 5.6, 3.6
            aspect = iw / float(max(1, ih))
            if aspect >= (max_w_in / max_h_in):
                draw_w = Inches(max_w_in)
                draw_h = None
            else:
                draw_h = Inches(max_h_in)
                draw_w = None

            p_img = doc.add_paragraph()
            p_img.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p_img.paragraph_format.space_before = Pt(6)
            p_img.paragraph_format.space_after = Pt(4)
            p_img.paragraph_format.keep_with_next = True
            run = p_img.add_run()
            if draw_w is not None:
                run.add_picture(str(img_path), width=draw_w)
            else:
                run.add_picture(str(img_path), height=draw_h)

            cap_txt = str(ph.get("caption") or "").strip()
            if cap_txt:
                _add_centered_line(doc, f"Photo {idx}: {cap_txt}", font_name, max(10, body_pt - 1), italic=True, color=COLOR_MUTED, space_after=10)
            else:
                p_img.paragraph_format.space_after = Pt(10)

    # ==================== END MATTER ====================
    p_eval = doc.add_paragraph()
    p_eval.paragraph_format.space_before = Pt(14)
    p_eval.paragraph_format.space_after = Pt(6)
    p_eval.paragraph_format.keep_with_next = True
    _style_run(p_eval.add_run("Evaluation Parameters"), font_name, subheading_pt, bold=True)

    rubric = draft.get("rubric") if isinstance(draft.get("rubric"), list) and draft["rubric"] else sem["rubric"]
    _add_evaluation_table(doc, template["evaluationColumns"], rubric, font_name, body_pt)

    _add_feedback_space(doc, "Faculty Feedback / Remarks", font_name, subheading_pt, body_pt)
    refs_list = _extract_references_list(draft)
    _add_references_block(doc, refs_list, font_name, subheading_pt, body_pt)

    sig_labels = template.get("signatureLabels", ["Signature of the Student", "Signature of the Faculty"])
    _add_signature_pair(doc, sig_labels[0], sig_labels[1], font_name, body_pt, include_date_place=False)


def _add_metadata_kv_table(
    doc: Document,
    fields: list[list[str]],
    values: dict[str, str],
    font_name: str,
    body_pt: float,
) -> None:
    tbl = doc.add_table(rows=len(fields), cols=2)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    _set_table_borders(tbl, color="222222", sz="6")

    for idx, pair in enumerate(fields):
        key, label = pair[0], pair[1]
        row = tbl.rows[idx]
        _set_row_cant_split(row)
        c0, c1 = row.cells[0], row.cells[1]
        c0.width = Inches(2.5)
        c1.width = Inches(3.8)
        _set_cell_margins(c0, top=65, bottom=65, left=100, right=100)
        _set_cell_margins(c1, top=65, bottom=65, left=100, right=100)
        p0 = c0.paragraphs[0]
        p0.paragraph_format.space_before = Pt(0)
        p0.paragraph_format.space_after = Pt(0)
        label_clean = label if label.endswith(":") else f"{label}:"
        _style_run(p0.add_run(label_clean), font_name, body_pt, bold=True)

        p1 = c1.paragraphs[0]
        p1.paragraph_format.space_before = Pt(0)
        p1.paragraph_format.space_after = Pt(0)
        _style_run(p1.add_run(values.get(key, "")), font_name, body_pt)

    sp = doc.add_paragraph()
    sp.paragraph_format.space_before = Pt(0)
    sp.paragraph_format.space_after = Pt(6)


def _build_class_line(draft: dict[str, Any]) -> str:
    parts = []
    yos = str(draft.get("yearOfStudy") or "").strip()
    sem = str(draft.get("semester") or "").strip()
    sec = str(draft.get("section") or "").strip()
    if yos:
        parts.append(f"{yos} B.Tech" if "b.tech" not in yos.lower() else yos)
    if sem:
        parts.append(sem if "sem" in sem.lower() else f"Semester {sem}")
    if sec:
        parts.append(f"Section {sec}" if "sec" not in sec.lower() else sec)
    return ", ".join(parts)


def _section_slug(label: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", label.strip().lower()).strip("_")


def _normalize_section_value(val: Any) -> Optional[dict[str, Any]]:
    if val is None:
        return None
    if isinstance(val, dict):
        return val
    if isinstance(val, str):
        paras = [p.strip() for p in re.split(r"\n\s*\n|\n", val) if p.strip()]
        return {"paragraphs": paras, "bullets": []}
    if isinstance(val, list):
        paras = [str(x).strip() for x in val if str(x).strip()]
        return {"paragraphs": paras, "bullets": []}
    return None


def _extract_references_list(draft: dict[str, Any]) -> list[str]:
    refs = draft.get("references")
    if isinstance(refs, list) and refs:
        return [str(x).strip() for x in refs if str(x).strip()]
    if isinstance(refs, str) and refs.strip():
        return [x.strip() for x in refs.splitlines() if x.strip()]
    sec_ref = _find_section(draft, "references")
    if sec_ref:
        out = [str(x).strip() for x in (sec_ref.get("paragraphs") or []) if str(x).strip()]
        out.extend(str(x).strip() for x in (sec_ref.get("bullets") or []) if str(x).strip())
        if out:
            return out
    return []


def _find_section(draft: dict[str, Any], key: str) -> Optional[dict[str, Any]]:
    sections = draft.get("sections") or {}
    if isinstance(sections, dict):
        if key in sections:
            return _normalize_section_value(sections[key])
        slug = _section_slug(key)
        for k, v in sections.items():
            if _section_slug(str(k)) == slug:
                return _normalize_section_value(v)
    return None


def _resolve_mini_chapters(
    draft: dict[str, Any],
    mini: dict[str, Any],
    merge_values: dict[str, str],
) -> list[dict[str, Any]]:
    ch_titles: list[str] = []
    for raw_ch in mini.get("chapters", []):
        merged, _ = safe_merge_template(raw_ch, merge_values)
        ch_titles.append(merged.upper())

    custom_titles = draft.get("subsectionTitles") if isinstance(draft.get("subsectionTitles"), dict) else {}
    default_subs = {
        1: [
            ("ch1_1", "1.1", custom_titles.get("ch1_1") or "Overview"),
            ("ch1_2", "1.2", custom_titles.get("ch1_2") or "Core Concepts"),
            ("ch1_3", "1.3", custom_titles.get("ch1_3") or "Types and Components"),
            ("ch1_4", "1.4", custom_titles.get("ch1_4") or "Applications"),
            ("ch1_5", "1.5", custom_titles.get("ch1_5") or "SDGs Addressed"),
        ],
        2: [
            ("ch2_1", "2.1", custom_titles.get("ch2_1") or "Literature Survey"),
            ("ch2_2", "2.2", custom_titles.get("ch2_2") or "Need for the Study"),
            ("ch2_3", "2.3", custom_titles.get("ch2_3") or "Review of Existing Approaches"),
            ("ch2_4", "2.4", custom_titles.get("ch2_4") or "Comparative Review"),
        ],
        3: [
            ("ch3_1", "3.1", custom_titles.get("ch3_1") or "System Architecture and Components"),
            ("ch3_2", "3.2", custom_titles.get("ch3_2") or "Working Methodology"),
            ("ch3_3", "3.3", custom_titles.get("ch3_3") or "Design Details and Interactions"),
            ("ch3_4", "3.4", custom_titles.get("ch3_4") or "Implementation Considerations"),
        ],
        4: [
            ("ch4_1", "4.1", custom_titles.get("ch4_1") or "Operation Workflow"),
            ("ch4_2", "4.2", custom_titles.get("ch4_2") or "Worked Example"),
            ("ch4_3", "4.3", custom_titles.get("ch4_3") or "Performance and Efficiency"),
            ("ch4_4", "4.4", custom_titles.get("ch4_4") or "Advantages and Limitations"),
        ],
    }

    chapters = []
    top_diagram = draft.get("diagram") if isinstance(draft.get("diagram"), dict) else None
    for ch_idx, ch_title in enumerate(ch_titles, start=1):
        subs = []
        for sub_pos, (sid, code, sub_title) in enumerate(default_subs.get(ch_idx, [])):
            sec_data = _find_section(draft, sid)
            if sec_data is None and sub_pos == 0:
                sec_data = _find_section(draft, f"chapter{ch_idx}")
            sec_data = dict(sec_data or {})
            if ch_idx == 3 and sub_pos == 0 and top_diagram and not sec_data.get("diagram"):
                sec_data["diagram"] = top_diagram
            # Allow section-level custom title override if student edited it
            effective_title = str(sec_data.get("title") or sub_title).strip()
            has_body = bool(
                sec_data.get("paragraphs")
                or sec_data.get("bullets")
                or sec_data.get("table")
                or sec_data.get("diagram")
            )
            subs.append({"id": sid, "code": code, "title": effective_title, "data": sec_data, "_has": has_body})
        populated = [s for s in subs if s["_has"]]
        final_subs = populated if populated else subs[:1]
        for s in final_subs:
            s.pop("_has", None)
        chapters.append({"number": ch_idx, "title": ch_title, "subsections": final_subs})
    return chapters
