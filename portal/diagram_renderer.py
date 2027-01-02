import io
import math
import subprocess
import textwrap
from pathlib import Path
from typing import Any, Optional

from PIL import Image, ImageDraw, ImageFont, ImageOps

from portal import host_limits

ALLOWED_IMAGE_FORMATS = {"JPEG", "PNG", "WEBP"}
MAX_IMAGE_DIMENSION = 1800
# Decoded pixels, whatever the file size. JPEG is decoded at reduced scale, so it may be larger.
MAX_IMAGE_PIXELS = 20_000_000
MAX_JPEG_PIXELS = 100_000_000
# Above this, an image is flattened and reduced in strips so that only one full-size copy exists.
STRIP_PIXELS = 4_000_000


def _flatten(img):
    if img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info):
        clean = Image.new("RGB", img.size, (255, 255, 255))
        rgba = img if img.mode == "RGBA" else img.convert("RGBA")
        clean.paste(rgba, mask=rgba.getchannel("A"))
        return clean
    return img.convert("RGB")


def shrink_in_strips(img, size):
    """A metadata-free RGB copy of `img` at `size`, built a few rows at a time."""
    w, h = img.size
    out = Image.new("RGB", size)
    ratio = h / size[1]
    margin = math.ceil(3 * ratio) + 1  # Lanczos support.
    for top in range(0, size[1], 128):
        bottom = min(size[1], top + 128)
        y0, y1 = top * ratio, min(h, bottom * ratio)
        a, b = max(0, int(y0) - margin), min(h, math.ceil(y1) + margin)
        strip = _flatten(img.crop((0, a, w, b)))
        out.paste(strip.resize((size[0], bottom - top), Image.Resampling.LANCZOS,
                               box=(0, y0 - a, w, y1 - a)), (0, top))
    return out


def _find_ttf_font(bold: bool = False) -> Optional[str]:
    candidates = (
        [
            "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "/usr/share/fonts/truetype/freefont/FreeSansBold.ttf",
        ]
        if bold
        else [
            "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/freefont/FreeSans.ttf",
        ]
    )
    candidates.append("C:/Windows/Fonts/calibrib.ttf" if bold else "C:/Windows/Fonts/calibri.ttf")
    for path in candidates:
        if Path(path).exists():
            return path
    try:
        query = "sans-serif:bold" if bold else "sans-serif"
        out = subprocess.check_output(["fc-match", "-f", "%{file}", query], text=True, timeout=3).strip()
        if out and Path(out).exists():
            return out
    except Exception:
        pass
    return None


def _load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    ttf = _find_ttf_font(bold=bold)
    if ttf:
        try:
            return ImageFont.truetype(ttf, size=size)
        except Exception:
            pass
    return ImageFont.load_default()


@host_limits.one_decode
def sanitize_and_save_photo(
    raw_bytes: bytes,
    dest_path: Path,
    rotation: int = 0,
) -> tuple[int, int, str]:
    """Validate an uploaded image, apply EXIF orientation, strip ALL EXIF/GPS metadata,
    apply optional rotation, constrain extreme resolution, and save cleanly."""
    try:
        with Image.open(io.BytesIO(raw_bytes)) as img:
            fmt = (img.format or "").upper()
            if fmt not in ALLOWED_IMAGE_FORMATS:
                raise ValueError("Unsupported image format. Please upload JPG, PNG, or WEBP.")

            w, h = img.size
            most = MAX_JPEG_PIXELS if fmt == "JPEG" else MAX_IMAGE_PIXELS
            if w * h > most:
                raise ValueError("This image's resolution is too high. Please upload a smaller copy.")
            # The stored size follows from the original dimensions.
            if img.getexif().get(0x0112) in (5, 6, 7, 8):
                w, h = h, w
            if int(rotation) % 360 in (90, 270):
                w, h = h, w
            target = None
            if max(w, h) > MAX_IMAGE_DIMENSION:
                scale = MAX_IMAGE_DIMENSION / float(max(w, h))
                target = (max(1, int(w * scale)), max(1, int(h * scale)))
                # Shrink before any full-size copy is made.
                if fmt == "JPEG":
                    side = max(1, int(MAX_IMAGE_DIMENSION * min(img.size) / max(img.size)))
                    img.draft("RGB", (side, side))
                if img.size[0] * img.size[1] > STRIP_PIXELS:
                    exif = img.getexif()
                    turned = (exif.get(0x0112) in (5, 6, 7, 8)) != (int(rotation) % 360 in (90, 270))
                    small = shrink_in_strips(img, target[::-1] if turned else target)
                    img.close()
                    img = small
                    img.getexif().update(exif)

            # Apply camera orientation before stripping EXIF
            if target:
                ImageOps.exif_transpose(img, in_place=True)
                transposed = img
            else:
                transposed = ImageOps.exif_transpose(img)

            # Strip ALL metadata (EXIF, GPS, XMP, ICC comment) by copying raw pixels into a clean canvas
            if target and transposed.mode == "RGB":
                clean = transposed
                clean.info = {}
            else:
                clean = _flatten(transposed)

            rot = int(rotation) % 360
            if rot in (90, 180, 270):
                # Pillow rotate is counter-clockwise; clockwise rotation uses -rot
                clean = clean.rotate(-rot, expand=True)

            if target and clean.size != target:
                clean = clean.resize(target, Image.Resampling.LANCZOS)
    except (OSError, SyntaxError, EOFError, Image.DecompressionBombError):
        # Only decoding is guarded, so a failure to store the file stays a storage error.
        raise ValueError("This file could not be read as an image. Please upload a valid JPG, PNG, or WEBP.") from None

    dest_path.parent.mkdir(parents=True, exist_ok=True)
    # Save as clean JPEG without EXIF/GPS bytes
    clean.save(dest_path, format="JPEG", quality=88, optimize=True)
    return clean.size[0], clean.size[1], "image/jpeg"


def render_rotated_copy(src_path: Path, dest_path: Path, rotation: int) -> Path:
    """Create a temporary rotated copy if rotation is non-zero; otherwise return src_path."""
    rot = int(rotation) % 360
    if rot == 0:
        return src_path
    with Image.open(src_path) as img:
        rotated = img.convert("RGB").rotate(-rot, expand=True)
        dest_path.parent.mkdir(parents=True, exist_ok=True)
        rotated.save(dest_path, format="JPEG", quality=90)
    return dest_path


def _draw_arrow(
    draw: ImageDraw.ImageDraw,
    x1: float,
    y1: float,
    x2: float,
    y2: float,
    color: tuple[int, int, int] = (45, 58, 78),
    width: int = 3,
    head_len: int = 12,
) -> None:
    draw.line([(x1, y1), (x2, y2)], fill=color, width=width)
    angle = math.atan2(y2 - y1, x2 - x1)
    left_x = x2 - head_len * math.cos(angle - math.pi / 6)
    left_y = y2 - head_len * math.sin(angle - math.pi / 6)
    right_x = x2 - head_len * math.cos(angle + math.pi / 6)
    right_y = y2 - head_len * math.sin(angle + math.pi / 6)
    draw.polygon([(x2, y2), (left_x, left_y), (right_x, right_y)], fill=color)


def _draw_wrapped_box(
    draw: ImageDraw.ImageDraw,
    box: tuple[int, int, int, int],
    label: str,
    sublabel: str,
    fill: tuple[int, int, int],
    outline: tuple[int, int, int],
    text_color: tuple[int, int, int],
    sub_color: tuple[int, int, int],
    font_main: ImageFont.FreeTypeFont | ImageFont.ImageFont,
    font_sub: ImageFont.FreeTypeFont | ImageFont.ImageFont,
) -> None:
    x0, y0, x1, y1 = box
    draw.rounded_rectangle(box, radius=14, fill=fill, outline=outline, width=3)

    box_w = x1 - x0 - 24
    avg_char_w = max(8, font_main.getlength("M") * 0.62)
    wrap_chars = max(10, int(box_w / avg_char_w))
    main_lines = textwrap.wrap(label.strip(), width=wrap_chars)[:3]
    sub_lines = textwrap.wrap(sublabel.strip(), width=max(12, int(wrap_chars * 1.15)))[:2] if sublabel.strip() else []

    line_h = 26
    sub_h = 20
    total_h = len(main_lines) * line_h + (len(sub_lines) * sub_h + 6 if sub_lines else 0)
    cur_y = y0 + max(10, (y1 - y0 - total_h) / 2)

    for ln in main_lines:
        tw = draw.textlength(ln, font=font_main)
        draw.text((x0 + (x1 - x0 - tw) / 2, cur_y), ln, fill=text_color, font=font_main)
        cur_y += line_h

    if sub_lines:
        cur_y += 6
        for ln in sub_lines:
            tw = draw.textlength(ln, font=font_sub)
            draw.text((x0 + (x1 - x0 - tw) / 2, cur_y), ln, fill=sub_color, font=font_sub)
            cur_y += sub_h


def render_structured_diagram(diagram_spec: dict[str, Any], out_path: Path) -> Path:
    """Render a clean, legible, publication-grade diagram PNG from validated structured nodes/edges."""
    diag_type = str(diagram_spec.get("type") or "flow").strip().lower()
    title = str(diagram_spec.get("title") or "").strip()
    raw_nodes = diagram_spec.get("nodes") or []
    nodes = [
        {
            "id": str(n.get("id") or f"n{i+1}"),
            "label": str(n.get("label") or f"Step {i+1}")[:90],
            "sublabel": str(n.get("sublabel") or "")[:90],
        }
        for i, n in enumerate(raw_nodes[:10])
        if isinstance(n, dict) and str(n.get("label") or "").strip()
    ]
    if not nodes:
        raise ValueError("Diagram must include at least one labelled node.")

    width = 1400
    font_title = _load_font(28, bold=True)
    font_main = _load_font(21, bold=True)
    font_sub = _load_font(16, bold=False)

    bg = (255, 255, 255)
    primary_fill = (24, 58, 112)
    secondary_fill = (240, 245, 252)
    accent_outline = (30, 74, 142)
    dark_text = (20, 30, 48)
    muted_text = (74, 88, 108)
    white = (255, 255, 255)
    light_sub = (214, 226, 245)

    top_pad = 78 if title else 34

    if diag_type == "hierarchy" and len(nodes) >= 3:
        # Root on top, children spread neatly across level 2 (and optional level 3)
        root = nodes[0]
        children = nodes[1:]
        cols = min(4, len(children))
        rows = math.ceil(len(children) / cols)
        box_h = 104
        level_gap = 78
        height = top_pad + box_h + level_gap + rows * (box_h + 44) + 28
        img = Image.new("RGB", (width, height), bg)
        draw = ImageDraw.Draw(img)

        if title:
            tw = draw.textlength(title, font=font_title)
            draw.text(((width - tw) / 2, 22), title, fill=dark_text, font=font_title)

        root_w = 420
        rx0 = (width - root_w) // 2
        ry0 = top_pad
        root_box = (rx0, ry0, rx0 + root_w, ry0 + box_h)
        _draw_wrapped_box(draw, root_box, root["label"], root["sublabel"], primary_fill, primary_fill, white, light_sub, font_main, font_sub)

        margin_x = 56
        gap_x = 28
        bus_y = ry0 + box_h + level_gap // 2
        draw.line([(width // 2, ry0 + box_h), (width // 2, bus_y)], fill=accent_outline, width=3)

        child_centers_top: list[float] = []
        for idx, ch in enumerate(children):
            r = idx // cols
            c = idx % cols
            row_count = min(cols, len(children) - r * cols)
            cell_w = (width - 2 * margin_x - (row_count - 1) * gap_x) // row_count
            cx0 = margin_x + c * (cell_w + gap_x)
            cy0 = ry0 + box_h + level_gap + r * (box_h + 44)
            cbox = (cx0, cy0, cx0 + cell_w, cy0 + box_h)
            _draw_wrapped_box(draw, cbox, ch["label"], ch["sublabel"], secondary_fill, accent_outline, dark_text, muted_text, font_main, font_sub)
            center_x = cx0 + cell_w / 2
            if r == 0:
                child_centers_top.append(center_x)
                _draw_arrow(draw, center_x, bus_y, center_x, cy0 - 2, color=accent_outline)
            else:
                parent_x = cx0 + cell_w / 2
                _draw_arrow(draw, parent_x, cy0 - 42, parent_x, cy0 - 2, color=accent_outline)

        if len(child_centers_top) >= 2:
            draw.line([(min(child_centers_top), bus_y), (max(child_centers_top), bus_y)], fill=accent_outline, width=3)

    else:
        # Serpentine left-to-right flow / architecture blocks (up to 4 boxes per row)
        per_row = min(4, len(nodes)) if len(nodes) <= 4 else min(3, math.ceil(len(nodes) / 2))
        num_rows = math.ceil(len(nodes) / per_row)
        box_h = 112
        gap_x = 64
        gap_y = 66
        margin_x = 54
        height = top_pad + num_rows * box_h + max(0, num_rows - 1) * gap_y + 42

        img = Image.new("RGB", (width, height), bg)
        draw = ImageDraw.Draw(img)

        if title:
            tw = draw.textlength(title, font=font_title)
            draw.text(((width - tw) / 2, 22), title, fill=dark_text, font=font_title)

        boxes: list[tuple[int, int, int, int]] = []
        for idx, nd in enumerate(nodes):
            r = idx // per_row
            c_raw = idx % per_row
            row_items = min(per_row, len(nodes) - r * per_row)
            # Keep serpentine reading order so arrows flow cleanly between rows
            c = c_raw if r % 2 == 0 else (row_items - 1 - c_raw)
            box_w = (width - 2 * margin_x - (per_row - 1) * gap_x) // per_row
            row_total_w = row_items * box_w + (row_items - 1) * gap_x
            row_start_x = (width - row_total_w) // 2
            x0 = row_start_x + c * (box_w + gap_x)
            y0 = top_pad + r * (box_h + gap_y)
            box = (x0, y0, x0 + box_w, y0 + box_h)
            boxes.append(box)

            is_endpoint = idx == 0 or idx == len(nodes) - 1
            fill = primary_fill if is_endpoint else secondary_fill
            tcol = white if is_endpoint else dark_text
            scol = light_sub if is_endpoint else muted_text
            _draw_wrapped_box(draw, box, nd["label"], nd["sublabel"], fill, accent_outline, tcol, scol, font_main, font_sub)

        # Connect sequential nodes with crisp arrows
        for i in range(len(boxes) - 1):
            a = boxes[i]
            b = boxes[i + 1]
            same_row = a[1] == b[1]
            if same_row:
                if b[0] > a[0]:
                    _draw_arrow(draw, a[2] + 3, (a[1] + a[3]) / 2, b[0] - 4, (b[1] + b[3]) / 2, color=accent_outline)
                else:
                    _draw_arrow(draw, a[0] - 3, (a[1] + a[3]) / 2, b[2] + 4, (b[1] + b[3]) / 2, color=accent_outline)
            else:
                ax = (a[0] + a[2]) / 2
                bx = (b[0] + b[2]) / 2
                mid_y = (a[3] + b[1]) / 2
                draw.line([(ax, a[3] + 2), (ax, mid_y)], fill=accent_outline, width=3)
                draw.line([(ax, mid_y), (bx, mid_y)], fill=accent_outline, width=3)
                _draw_arrow(draw, bx, mid_y, bx, b[1] - 4, color=accent_outline)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path, format="PNG", optimize=True)
    return out_path
