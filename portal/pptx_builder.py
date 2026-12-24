import tempfile
from pathlib import Path
from typing import Any

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import PP_ALIGN
from pptx.util import Inches, Pt

from portal.diagram_renderer import render_structured_diagram

THEMES: dict[str, dict[str, RGBColor]] = {
    "cobalt": {
        "bg": RGBColor(0xF8, 0xF9, 0xFC),
        "dark_bg": RGBColor(0x0F, 0x22, 0x42),
        "primary": RGBColor(0x18, 0x57, 0xC0),
        "accent": RGBColor(0x0D, 0x7A, 0x5F),
        "ink": RGBColor(0x14, 0x1D, 0x2E),
        "muted": RGBColor(0x52, 0x60, 0x75),
        "card": RGBColor(0xFF, 0xFF, 0xFF),
        "border": RGBColor(0xD8, 0xE0, 0xEC),
        "white": RGBColor(0xFF, 0xFF, 0xFF),
        "soft": RGBColor(0xEA, 0xF1, 0xFC),
    },
    "slate": {
        "bg": RGBColor(0xFA, 0xF8, 0xF5),
        "dark_bg": RGBColor(0x1B, 0x22, 0x2C),
        "primary": RGBColor(0x23, 0x4E, 0x70),
        "accent": RGBColor(0xB4, 0x53, 0x09),
        "ink": RGBColor(0x18, 0x1F, 0x29),
        "muted": RGBColor(0x5A, 0x64, 0x72),
        "card": RGBColor(0xFF, 0xFF, 0xFF),
        "border": RGBColor(0xDF, 0xDB, 0xD2),
        "white": RGBColor(0xFF, 0xFF, 0xFF),
        "soft": RGBColor(0xEE, 0xF2, 0xF6),
    },
    "emerald": {
        "bg": RGBColor(0xF7, 0xFA, 0xF8),
        "dark_bg": RGBColor(0x0D, 0x2D, 0x26),
        "primary": RGBColor(0x0F, 0x6B, 0x54),
        "accent": RGBColor(0x1D, 0x4E, 0xD8),
        "ink": RGBColor(0x11, 0x22, 0x1E),
        "muted": RGBColor(0x4E, 0x63, 0x5D),
        "card": RGBColor(0xFF, 0xFF, 0xFF),
        "border": RGBColor(0xD3, 0xE3, 0xDC),
        "white": RGBColor(0xFF, 0xFF, 0xFF),
        "soft": RGBColor(0xE8, 0xF5, 0xF0),
    },
}

SLIDE_W_IN = 13.333
SLIDE_H_IN = 7.5


def _set_bg(slide, color: RGBColor) -> None:
    fill = slide.background.fill
    fill.solid()
    fill.fore_color.rgb = color


def _fit_font_size(lines: list[str], base_pt: int, max_chars_total: int, min_pt: int = 12) -> int:
    total = sum(len(x) for x in lines) + len(lines) * 18
    if total <= max_chars_total:
        return base_pt
    ratio = max_chars_total / float(max(1, total))
    return max(min_pt, int(base_pt * (ratio ** 0.55)))


def _add_footer_bar(slide, theme: dict[str, RGBColor], deck_title: str, slide_num: int, total_slides: int, dark: bool = False) -> None:
    tb = slide.shapes.add_textbox(Inches(0.6), Inches(7.02), Inches(12.1), Inches(0.32))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.LEFT
    r = p.add_run()
    r.text = f"{deck_title[:70]}   |   Slide {slide_num} of {total_slides}"
    r.font.name = "Calibri"
    r.font.size = Pt(10.5)
    r.font.color.rgb = RGBColor(0xB8, 0xC7, 0xDF) if dark else theme["muted"]


def _add_header_bar(slide, theme: dict[str, RGBColor], title: str, subtitle: str = "") -> None:
    bar = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0), Inches(0), Inches(SLIDE_W_IN), Inches(0.1))
    bar.fill.solid()
    bar.fill.fore_color.rgb = theme["primary"]
    bar.line.fill.background()

    tb = slide.shapes.add_textbox(Inches(0.65), Inches(0.35), Inches(12.0), Inches(0.82))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    p = tf.paragraphs[0]
    r = p.add_run()
    r.text = title[:95]
    r.font.name = "Calibri"
    r.font.size = Pt(28 if len(title) <= 46 else 24)
    r.font.bold = True
    r.font.color.rgb = theme["ink"]

    if subtitle:
        p2 = tf.add_paragraph()
        p2.space_before = Pt(3)
        r2 = p2.add_run()
        r2.text = subtitle[:120]
        r2.font.name = "Calibri"
        r2.font.size = Pt(13.5)
        r2.font.color.rgb = theme["muted"]

    line = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0.65), Inches(1.24), Inches(12.0), Inches(0.02))
    line.fill.solid()
    line.fill.fore_color.rgb = theme["border"]
    line.line.fill.background()


def _fit_bullets_font_for_box(
    bullets: list[str],
    width_in: float,
    height_in: float,
    base_pt: int,
    has_heading: bool = False,
    min_pt: float = 10.5,
) -> tuple[float, float]:
    """Compute (font_pt, space_after_pt) so wrapped bullet lines fit cleanly inside (width_in, height_in)."""
    usable_w_pt = max(120.0, (width_in - 0.30) * 72.0)
    usable_h_pt = max(90.0, (height_in - 0.28) * 72.0)
    clean = [str(b or "").strip() for b in bullets[:8] if str(b or "").strip()]

    pt = float(base_pt)
    while pt >= min_pt:
        chars_per_line = max(14.0, usable_w_pt / (pt * 0.56))
        space_after = 8.0 if pt >= 16 else (5.5 if pt >= 13 else 3.5)
        total_h = (pt + 2.0) * 1.35 + 8.0 if has_heading else 0.0
        for b in clean:
            lines = max(1, int((len(b) + 4) / chars_per_line) + (1 if (len(b) + 4) % chars_per_line else 0))
            total_h += lines * (pt * 1.24) + space_after
        if total_h <= usable_h_pt:
            return round(pt, 1), space_after
        pt -= 0.5
    return min_pt, 3.0


def _style_card_shape(card, theme: dict[str, RGBColor]) -> None:
    card.fill.solid()
    card.fill.fore_color.rgb = theme["card"]
    card.line.color.rgb = theme["border"]
    card.shadow.inherit = False
    try:
        card.adjustments[0] = 0.04
    except Exception:
        pass


def _add_bullets_in_box(
    slide,
    left: float,
    top: float,
    width: float,
    height: float,
    bullets: list[str],
    theme: dict[str, RGBColor],
    simplicity: str,
    heading: str = "",
) -> None:
    base_pt = 20 if simplicity == "Simple" else (17 if simplicity == "Balanced" else 15)
    font_pt, space_after_pt = _fit_bullets_font_for_box(
        bullets,
        width_in=width,
        height_in=height,
        base_pt=base_pt,
        has_heading=bool(heading),
        min_pt=10.5,
    )

    tb = slide.shapes.add_textbox(Inches(left), Inches(top), Inches(width), Inches(height))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.margin_left = Inches(0.12)
    tf.margin_right = Inches(0.12)
    tf.margin_top = Inches(0.08)
    tf.margin_bottom = Inches(0.08)

    first = True
    if heading:
        p = tf.paragraphs[0]
        p.space_after = Pt(6)
        r = p.add_run()
        r.text = heading
        r.font.name = "Calibri"
        r.font.size = Pt(min(20, font_pt + 2))
        r.font.bold = True
        r.font.color.rgb = theme["primary"]
        first = False

    for b in bullets[:8]:
        txt = str(b or "").strip()
        if not txt:
            continue
        p = tf.paragraphs[0] if first else tf.add_paragraph()
        first = False
        p.space_after = Pt(space_after_pt)
        p.line_spacing = 1.16
        r_dot = p.add_run()
        r_dot.text = "▪  "
        r_dot.font.name = "Calibri"
        r_dot.font.size = Pt(font_pt)
        r_dot.font.bold = True
        r_dot.font.color.rgb = theme["primary"]

        if ":" in txt and len(txt.split(":", 1)[0]) <= 36:
            lead, rest = txt.split(":", 1)
            r1 = p.add_run()
            r1.text = lead + ":"
            r1.font.name = "Calibri"
            r1.font.size = Pt(font_pt)
            r1.font.bold = True
            r1.font.color.rgb = theme["ink"]
            r2 = p.add_run()
            r2.text = rest
            r2.font.name = "Calibri"
            r2.font.size = Pt(font_pt)
            r2.font.color.rgb = theme["ink"]
        else:
            r = p.add_run()
            r.text = txt
            r.font.name = "Calibri"
            r.font.size = Pt(font_pt)
            r.font.color.rgb = theme["ink"]


def _verify_slide_bounds(slide) -> list[str]:
    """Check every shape on a slide for out-of-bounds overflow/clipping."""
    warnings: list[str] = []
    max_w = int(Inches(SLIDE_W_IN))
    max_h = int(Inches(SLIDE_H_IN))
    for sh in slide.shapes:
        if sh.left < -1000 or sh.top < -1000 or (sh.left + sh.width) > (max_w + 5000) or (sh.top + sh.height) > (max_h + 5000):
            warnings.append(f"Shape '{sh.name}' exceeds 16:9 canvas bounds.")
    return warnings


def build_deck_pptx(deck_data: dict[str, Any], out_path: Path) -> dict[str, Any]:
    """Generate a genuine, editable 16:9 PowerPoint (.pptx) with exact slide count, varied layouts,
    diagrams, native text, speaker notes, and automated bounding-box verification."""
    slides_spec = deck_data.get("slides") or []
    if not slides_spec:
        raise ValueError("Deck must contain at least one slide.")

    expected_count = int(deck_data.get("slideCount") or len(slides_spec))
    # Strictly honor exact total slide count — never silently add slides!
    slides_spec = slides_spec[:expected_count]

    theme_name = str(deck_data.get("theme") or "cobalt").lower()
    theme = THEMES.get(theme_name, THEMES["cobalt"])
    simplicity = str(deck_data.get("simplicity") or "Balanced")
    deck_title = str(deck_data.get("title") or "SRIT Presentation").strip()
    presenter_name = str(deck_data.get("presenterName") or "").strip()
    presenter_roll = str(deck_data.get("presenterRoll") or "").strip()
    department = str(deck_data.get("department") or "").strip()

    prs = Presentation()
    prs.slide_width = Inches(SLIDE_W_IN)
    prs.slide_height = Inches(SLIDE_H_IN)
    blank_layout = prs.slide_layouts[6]

    layout_warnings: list[str] = []
    total_slides = len(slides_spec)

    with tempfile.TemporaryDirectory(prefix="srit_pptx_") as tmp_str:
        tmp_dir = Path(tmp_str)

        for idx, s in enumerate(slides_spec, start=1):
            slide = prs.slides.add_slide(blank_layout)
            layout = str(s.get("layout") or "content").lower()
            s_title = str(s.get("title") or f"Slide {idx}").strip()
            s_sub = str(s.get("subtitle") or "").strip()
            bullets = [str(x).strip() for x in (s.get("bullets") or []) if str(x).strip()]
            notes_txt = str(s.get("speakerNotes") or "").strip()

            if idx == 1 or layout == "title":
                _set_bg(slide, theme["dark_bg"])
                accent_strip = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0), Inches(0), Inches(0.28), Inches(SLIDE_H_IN))
                accent_strip.fill.solid()
                accent_strip.fill.fore_color.rgb = theme["primary"]
                accent_strip.line.fill.background()

                tb = slide.shapes.add_textbox(Inches(1.0), Inches(1.55), Inches(11.3), Inches(2.5))
                tf = tb.text_frame
                tf.word_wrap = True
                p = tf.paragraphs[0]
                r = p.add_run()
                r.text = s_title[:110]
                r.font.name = "Calibri"
                r.font.size = Pt(40 if len(s_title) <= 45 else 34)
                r.font.bold = True
                r.font.color.rgb = theme["white"]

                if s_sub:
                    p2 = tf.add_paragraph()
                    p2.space_before = Pt(14)
                    r2 = p2.add_run()
                    r2.text = s_sub[:150]
                    r2.font.name = "Calibri"
                    r2.font.size = Pt(19)
                    r2.font.color.rgb = RGBColor(0xC8, 0xD7, 0xEE)

                meta_lines = []
                if presenter_name:
                    meta_lines.append(f"{presenter_name} ({presenter_roll})" if presenter_roll else presenter_name)
                if department:
                    meta_lines.append(department)
                meta_lines.append("Srinivasa Ramanujan Institute of Technology (Autonomous)")

                mb = slide.shapes.add_textbox(Inches(1.0), Inches(4.85), Inches(11.0), Inches(1.7))
                mtf = mb.text_frame
                mtf.word_wrap = True
                for m_i, ml in enumerate(meta_lines):
                    mp = mtf.paragraphs[0] if m_i == 0 else mtf.add_paragraph()
                    mp.space_after = Pt(5)
                    mr = mp.add_run()
                    mr.text = ml
                    mr.font.name = "Calibri"
                    mr.font.size = Pt(15 if m_i == 0 else 13)
                    mr.font.bold = m_i == 0
                    mr.font.color.rgb = theme["white"] if m_i == 0 else RGBColor(0xA9, 0xBC, 0xD8)

                _add_footer_bar(slide, theme, deck_title, idx, total_slides, dark=True)

            elif idx == total_slides and layout == "closing":
                _set_bg(slide, theme["dark_bg"])
                tb = slide.shapes.add_textbox(Inches(1.1), Inches(1.4), Inches(11.1), Inches(1.4))
                tf = tb.text_frame
                tf.word_wrap = True
                p = tf.paragraphs[0]
                p.alignment = PP_ALIGN.CENTER
                r = p.add_run()
                r.text = s_title
                r.font.name = "Calibri"
                r.font.size = Pt(38)
                r.font.bold = True
                r.font.color.rgb = theme["white"]

                if bullets:
                    bb = slide.shapes.add_textbox(Inches(1.6), Inches(2.9), Inches(10.1), Inches(3.2))
                    btf = bb.text_frame
                    btf.word_wrap = True
                    for bi, btxt in enumerate(bullets[:5]):
                        bp = btf.paragraphs[0] if bi == 0 else btf.add_paragraph()
                        bp.alignment = PP_ALIGN.CENTER
                        bp.space_after = Pt(10)
                        br = bp.add_run()
                        br.text = btxt
                        br.font.name = "Calibri"
                        br.font.size = Pt(18)
                        br.font.color.rgb = RGBColor(0xD2, 0xDF, 0xF2)

                _add_footer_bar(slide, theme, deck_title, idx, total_slides, dark=True)

            elif layout == "two_column":
                _set_bg(slide, theme["bg"])
                _add_header_bar(slide, theme, s_title, s_sub)
                left_b = [str(x).strip() for x in (s.get("leftBullets") or bullets[: max(1, len(bullets) // 2)]) if str(x).strip()]
                right_b = [str(x).strip() for x in (s.get("rightBullets") or bullets[max(1, len(bullets) // 2):]) if str(x).strip()]
                left_h = str(s.get("leftHeading") or "Key Points")
                right_h = str(s.get("rightHeading") or "Implications & Practice")

                for col_x, col_h, col_b in ((0.65, left_h, left_b), (6.85, right_h, right_b)):
                    card = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(col_x), Inches(1.52), Inches(5.8), Inches(5.15))
                    _style_card_shape(card, theme)
                    _add_bullets_in_box(slide, col_x + 0.18, 1.7, 5.44, 4.8, col_b, theme, simplicity, heading=col_h)

                _add_footer_bar(slide, theme, deck_title, idx, total_slides)

            elif layout == "diagram" and isinstance(s.get("diagram"), dict) and s["diagram"].get("nodes"):
                _set_bg(slide, theme["bg"])
                _add_header_bar(slide, theme, s_title, s_sub)
                diag_path = tmp_dir / f"slide_diag_{idx}.png"
                render_structured_diagram(s["diagram"], diag_path)
                if bullets:
                    slide.shapes.add_picture(str(diag_path), Inches(0.65), Inches(1.65), width=Inches(7.35))
                    card = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(8.25), Inches(1.55), Inches(4.4), Inches(5.15))
                    _style_card_shape(card, theme)
                    _add_bullets_in_box(slide, 8.4, 1.72, 4.1, 4.82, bullets[:5], theme, simplicity, heading="Highlights")
                else:
                    slide.shapes.add_picture(str(diag_path), Inches(1.15), Inches(1.6), width=Inches(11.0))
                _add_footer_bar(slide, theme, deck_title, idx, total_slides)

            elif layout == "table" and isinstance(s.get("table"), dict) and s["table"].get("headers") and s["table"].get("rows"):
                _set_bg(slide, theme["bg"])
                _add_header_bar(slide, theme, s_title, s_sub)
                headers = [str(h) for h in s["table"]["headers"][:5]]
                rows = [[str(c) for c in rw[:len(headers)]] for rw in s["table"]["rows"][:6]]
                t_shape = slide.shapes.add_table(1 + len(rows), len(headers), Inches(0.65), Inches(1.55), Inches(12.0), Inches(min(4.8, 0.72 * (1 + len(rows)))))
                tbl = t_shape.table
                for ci, htxt in enumerate(headers):
                    cell = tbl.cell(0, ci)
                    cell.fill.solid()
                    cell.fill.fore_color.rgb = theme["primary"]
                    p = cell.text_frame.paragraphs[0]
                    r = p.add_run()
                    r.text = htxt
                    r.font.name = "Calibri"
                    r.font.size = Pt(14)
                    r.font.bold = True
                    r.font.color.rgb = theme["white"]
                for ri, rvals in enumerate(rows, start=1):
                    for ci, val in enumerate(rvals):
                        cell = tbl.cell(ri, ci)
                        cell.fill.solid()
                        cell.fill.fore_color.rgb = theme["card"] if ri % 2 == 1 else theme["soft"]
                        p = cell.text_frame.paragraphs[0]
                        r = p.add_run()
                        r.text = val[:110]
                        r.font.name = "Calibri"
                        r.font.size = Pt(13)
                        r.font.color.rgb = theme["ink"]
                _add_footer_bar(slide, theme, deck_title, idx, total_slides)

            else:
                # Standard content / agenda layout with crisp card surface
                _set_bg(slide, theme["bg"])
                _add_header_bar(slide, theme, s_title, s_sub)
                card = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(0.65), Inches(1.5), Inches(12.0), Inches(5.18))
                _style_card_shape(card, theme)
                _add_bullets_in_box(slide, 0.9, 1.72, 11.5, 4.75, bullets, theme, simplicity)
                _add_footer_bar(slide, theme, deck_title, idx, total_slides)

            # Speaker notes for detail
            if notes_txt:
                notes_slide = slide.notes_slide
                notes_slide.notes_text_frame.text = notes_txt

            layout_warnings.extend(_verify_slide_bounds(slide))

        out_path.parent.mkdir(parents=True, exist_ok=True)
        prs.save(str(out_path))

    return {
        "slideCount": total_slides,
        "theme": theme_name,
        "simplicity": simplicity,
        "layoutWarnings": layout_warnings,
    }
