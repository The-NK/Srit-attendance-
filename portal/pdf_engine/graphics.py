"""Native vector artwork in points, with uniform 1:1 scaling and collision-free layout."""

from decimal import Decimal
from math import atan2, cos, floor, hypot, isfinite, log10, pi, radians, sin, tan
from reportlab.lib.colors import HexColor
from reportlab.lib.utils import simpleSplit
from reportlab.pdfbase import pdfmetrics

N = "#152F49"
T = "#006C70"
O = "#BC5123"
L = "#C9D9DE"
S = "#466074"
F = "#F3F7F8"
MODERN = (N, T, O, L, S, F)


def _format_num(val: float, decimals: int) -> str:
    if abs(val) < 1e-12:
        val = 0.0
    if decimals <= 0:
        return str(int(round(val)))
    return f"{val:.{decimals}f}"


def format_bar_values(vals) -> list[str]:
    """Format a bar series with consistent decimal precision (e.g. 1.00, 0.18, 0.40, 1.20)."""
    dec_counts = []
    for raw in vals:
        d = Decimal(str(float(raw))).normalize()
        exp = d.as_tuple().exponent
        dec_counts.append(max(0, -exp) if isinstance(exp, int) else 0)
    max_dec = min(3, max(dec_counts) if dec_counts else 0)
    return [_format_num(float(v), max_dec) for v in vals]


def nice_axis_ticks(lo: float, hi: float, intervals: int = 4) -> tuple[float, float, list[float]]:
    """Compute clean human-readable axis bounds and tick marks (no 0.375 / 1.125 artifacts)."""
    lo_f, hi_f = float(lo), float(hi)
    if lo_f >= hi_f:
        hi_f = lo_f + 1.0
    raw_span = hi_f - lo_f
    raw_step = raw_span / max(1, intervals)
    mag = 10.0 ** floor(log10(raw_step))
    norm = raw_step / mag
    step = mag
    for mult in (1.0, 1.5, 2.0, 2.5, 3.0, 4.0, 5.0, 6.0, 8.0, 10.0):
        if norm <= mult + 1e-9:
            step = mult * mag
            break
    # Round step cleanly to eliminate binary float residue
    nice_lo = floor(lo_f / step + 1e-9) * step if lo_f < 0 else 0.0
    if lo_f > 0 and nice_lo == 0.0 and lo_f > raw_span * 1.5:
        nice_lo = floor(lo_f / step + 1e-9) * step
    ticks = [nice_lo]
    cur = nice_lo
    while cur < hi_f - step * 1e-6 and len(ticks) < 8:
        cur = round(cur + step, 10)
        ticks.append(cur)
    # Leave breathing room above the tallest positive bar for its numeric value label
    if hi_f > 0 and (ticks[-1] - hi_f) < step * 0.28 and len(ticks) < 7:
        ticks.append(round(ticks[-1] + step, 10))
    if lo_f < 0 and (lo_f - ticks[0]) < step * 0.28 and len(ticks) < 7:
        ticks.insert(0, round(ticks[0] - step, 10))
    return ticks[0], ticks[-1], ticks


def _normalize_attributes(raw) -> list[str]:
    if not raw:
        return []
    if isinstance(raw, str):
        parts = [p.strip() for p in raw.replace(";", ",").split(",") if p.strip()]
        return parts
    if isinstance(raw, (list, tuple)):
        return [str(p).strip() for p in raw if str(p).strip()]
    return []


def _er_has_attributes(items) -> bool:
    if not isinstance(items, dict):
        return False
    return any(_normalize_attributes(e.get("attributes")) for e in (items.get("entities") or []) if isinstance(e, dict))


def figure_height(key: str, items=None, width: float = 469.27) -> float:
    """Return the ideal A4 height (pt) for uniform 1:1 rendering without dead space or clipping."""
    scale = width / 460.0
    if key == "compare" and isinstance(items, dict):
        max_pts = max(len(items.get("leftPoints") or []), len(items.get("rightPoints") or []), 2)
        long_wrap = any(
            len(str(pt)) > 30
            for pt in list(items.get("leftPoints") or []) + list(items.get("rightPoints") or [])
        )
        vh = 128 + max_pts * (14 if long_wrap else 9)
        vh = max(142, min(184, vh))
        return round(vh * scale, 1)
    if key == "er" and isinstance(items, dict):
        ents = items.get("entities") or []
        n = len(ents)
        has_attrs = _er_has_attributes(items)
        if n <= 2:
            vh = 168 if has_attrs else 138
        elif n == 3:
            rels = items.get("relationships") or []
            tri = any({e.get("from"), e.get("to")} == {0, 2} for e in rels if isinstance(e, dict))
            vh = (214 if has_attrs else 188) if tri else (178 if has_attrs else 148)
        elif n == 4:
            vh = 216 if has_attrs else 186
        else:
            vh = 228 if has_attrs else 198
        return round(vh * scale, 1)
    if key in ("state", "line"):
        return round(192 * scale, 1)
    if key == "architecture" and isinstance(items, dict) and "nodes" in items:
        n_nodes = len(items.get("nodes") or [])
        vh = 176 if n_nodes <= 3 else 212
        return round(vh * scale, 1)
    if key in ("bar", "architecture", "sensitivity"):
        return round(188 * scale, 1)
    return round(180 * scale, 1)


def er_geometry(items: dict, vh: float = 186.0) -> tuple[list[tuple[float, float]], float, float]:
    """Compute entity card positions (bottom-left x, y), card width, and card height for 2..6 entities."""
    entities = items.get("entities") or []
    rels = items.get("relationships") or []
    n = len(entities)
    has_attrs = _er_has_attributes(items)
    top_avail = vh - 34.0  # room for title at vh - 18 with clean padding
    bottom_pad = 12.0
    usable_h = max(90.0, top_avail - bottom_pad)
    if n == 2:
        bw = 178.0
        bh = min(usable_h - 8.0, 96.0 if has_attrs else 66.0)
        py = bottom_pad + (usable_h - bh) / 2.0
        return [(20.0, py), (262.0, py)], bw, bh
    if n == 3:
        tri = any({e.get("from"), e.get("to")} == {0, 2} for e in rels if isinstance(e, dict))
        if tri:
            bw = 172.0
            lane_y = 26.0
            bh = min((usable_h - lane_y) / 2.0, 82.0 if has_attrs else 62.0)
            y_bot = bottom_pad
            y_top = bottom_pad + bh + lane_y
            return [(20.0, y_top), (268.0, y_top), (144.0, y_bot)], bw, bh
        bw = 112.0
        bh = min(usable_h - 8.0, 96.0 if has_attrs else 68.0)
        py = bottom_pad + (usable_h - bh) / 2.0
        return [(12.0, py), (174.0, py), (336.0, py)], bw, bh
    if n == 4:
        bw = 174.0
        lane_y = 28.0
        bh = min((usable_h - lane_y) / 2.0, 82.0 if has_attrs else 60.0)
        y_bot = bottom_pad
        y_top = bottom_pad + bh + lane_y
        return [(18.0, y_top), (268.0, y_top), (18.0, y_bot), (268.0, y_bot)], bw, bh
    # 5 or 6 entities in a clean 2x3 grid
    bw = 112.0
    lane_y = 28.0
    bh = min((usable_h - lane_y) / 2.0, 84.0 if has_attrs else 64.0)
    y_bot = bottom_pad
    y_top = bottom_pad + bh + lane_y
    xs = [12.0, 174.0, 336.0]
    coords = [(xs[0], y_top), (xs[1], y_top), (xs[2], y_top), (xs[0], y_bot), (xs[1], y_bot)]
    if n == 6:
        coords.append((xs[2], y_bot))
    return coords, bw, bh


def er_displayed_cardinality(edge: dict, coords: list[tuple[float, float]]) -> str:
    """Return the exact cardinality label rendered in reading order (left->right or top->bottom)."""
    a, b = edge["from"], edge["to"]
    ax, ay = coords[a]
    bx, by = coords[b]
    card = str(edge["cardinality"])
    # Reading order: if horizontal (same y), left->right; if vertical/diagonal, top->bottom or left->right
    if abs(ay - by) < 1.0:
        if ax > bx:
            card = ":".join(reversed(card.split(":")))
    elif ay < by or (abs(ay - by) >= 1.0 and ax > bx and abs(ax - bx) > 1.0 and ay < by):
        card = ":".join(reversed(card.split(":")))
    return card


from .checkpoints import diagram

@diagram
def graphic(c, key, x, y, w, h, items=None, classic=False):
    if classic:
        N_c, T_c, O_c, L_c, S_c, F_c = "#28201F", "#285346", "#922B26", "#D8D0C2", "#524A41", "#FAF8F3"
        CARD = "#FFFFFF"
    else:
        N_c, T_c, O_c, L_c, S_c, F_c = MODERN
        CARD = "#FFFFFF"

    c.saveState()
    c.translate(x, y)
    # Uniform 1:1 scaling prevents stretched ovals and distorted fonts while keeping >=10pt labels.
    scale = w / 460.0
    vh = max(120.0, h / scale)
    c.scale(scale, scale)

    def line(a, b, u, v, col=N_c, sz=1.0):
        c.setStrokeColor(HexColor(col))
        c.setLineWidth(sz)
        c.line(a, b, u, v)

    def box(bx, by, bw, bh, col, stroke=None, sw=0.8, r=0):
        c.setFillColor(HexColor(col))
        if stroke:
            c.setStrokeColor(HexColor(stroke))
            c.setLineWidth(sw)
        if r:
            c.roundRect(bx, by, bw, bh, r, stroke=1 if stroke else 0, fill=1)
        else:
            c.rect(bx, by, bw, bh, stroke=1 if stroke else 0, fill=1)

    def txt(tx, ty, s, size=10, col=N_c, font="Sans", align="center"):
        c.setFont(font, max(10, size))
        c.setFillColor(HexColor(col))
        getattr(c, {"center": "drawCentredString", "left": "drawString", "right": "drawRightString"}[align])(tx, ty, s)

    def dot(dx, dy, col=T_c, r=3):
        c.setFillColor(HexColor(col))
        c.circle(dx, dy, r, stroke=0, fill=1)

    def arc(ax, ay, r, a, b, col=O_c):
        c.setLineWidth(1.3)
        c.setStrokeColor(HexColor(col))
        c.arc(ax - r, ay - r, ax + r, ay + r, a, b)

    def path(coords, col=T_c, weight=2.0):
        p = c.beginPath()
        p.moveTo(*coords[0])
        for pos in coords[1:]:
            p.lineTo(*pos)
        c.setLineWidth(weight)
        c.setStrokeColor(HexColor(col))
        c.drawPath(p)

    def arrow_head(x2, y2, angle_rad, col=T_c, sz=5.0):
        p1 = (x2 - sz * cos(angle_rad - 0.45), y2 - sz * sin(angle_rad - 0.45))
        p2 = (x2 - sz * cos(angle_rad + 0.45), y2 - sz * sin(angle_rad + 0.45))
        path([p1, (x2, y2), p2], col, 1.35)

    def crows_foot(ex, ey, dx_dir, dy_dir, col=S_c):
        """Draw a subtle 3-prong crow's-foot indicator at the N/M end for grayscale/print clarity."""
        ang = atan2(dy_dir, dx_dir)
        bx, by = ex - 8.0 * cos(ang), ey - 8.0 * sin(ang)
        px, py = -sin(ang) * 4.2, cos(ang) * 4.2
        line(bx, by, ex + px, ey + py, col, 1.1)
        line(bx, by, ex - px, ey - py, col, 1.1)

    def wrap(value, font, size, width_lim, max_lines):
        value = str(value).strip()
        glyphs = pdfmetrics.getFont(font).face.charToGlyph
        if any(not ch.isspace() and not glyphs.get(ord(ch)) for ch in value):
            raise ValueError("Unsupported character in diagram label.")
        lines = simpleSplit(value, font, size, width_lim)
        if not lines or len(lines) > max_lines or any(c.stringWidth(z, font, size) > width_lim + 0.1 for z in lines):
            raise ValueError("Diagram label cannot fit at readable size: " + value[:80] + ". Rewrite the complete label.")
        return lines

    box(0, 0, 460, vh, F_c)

    if key in ("tower", "triangle"):
        a, b = 58, 36
        dx = 200
        dy = dx * tan(pi / 6)
        u, v = a + dx, b + dy
        if key == "tower":
            box(u, b - 9, 24, dy + 9, "#DFE6DD" if classic else "#D2E2E6")
            for i in range(8):
                line(u + 6, b + i * 14, u + 18, b + i * 14, T_c, 2.8)
            line(u - 4, v, u + 28, v, N_c, 2.6)
            line(25, b - 9, 310, b - 9, L_c, 2)
            line(a, b, a - 6, b - 9, N_c)
            line(a, b, a + 6, b - 9, N_c)
            txt(u + 39, 90, "Vertical rise", 10, T_c, "SansB", "left")
            txt(u + 39, 73, "28.87 m", 14, T_c, "SerB", "left")
            txt(a + 68, 105, "Line of sight", 10, O_c, "SansB")
            txt(a + dx / 2, 13, "Horizontal distance: 50.00 m", 10, N_c, "SansB")
            txt(20, b + 11, "Observer", 10, N_c, "Sans", "left")
            line(u + 34, 38, u + 34, v - 2, T_c, 0.7)
        else:
            txt(a + dx / 2, 13, "Adjacent side", 11, N_c, "SansB")
            txt(u + 14, 88, "Opposite side", 11, T_c, "SansB", "left")
            txt(a + 64, 102, "Hypotenuse", 11, O_c, "SansB")
        line(a, b, u, b, N_c, 1.8)
        line(u, b, u, v, T_c, 2.3)
        line(a, b, u, v, O_c, 2.0)
        path([(u - 11, b), (u - 11, b + 11), (u, b + 11)], N_c, 1.0)
        arc(a, b, 37, 0, 30)
        txt(a + 53, b + 9, "30°", 11, O_c, "SansB")
        dot(a, b, N_c)
        dot(u, v, O_c)

    elif key == "circle":
        cx, cy, r = 130, vh / 2.0 - 2.0, 64
        line(cx - r - 16, cy, cx + r + 18, cy, L_c)
        line(cx, cy - r - 9, cx, cy + r + 10, L_c)
        arc(cx, cy, r, 0, 360, N_c)
        u = cx + r * cos(pi / 3)
        v = cy + r * sin(pi / 3)
        line(cx, cy, u, v, O_c, 2)
        line(cx, cy, u, cy, T_c, 2)
        line(u, cy, u, v, T_c, 1.6)
        arc(cx, cy, 17, 0, 60)
        dot(u, v, O_c)
        txt(u + 10, v + 6, "P", 10, O_c, "SansB", "left")
        txt(cx - 8, cy - 14, "O", 10)
        txt(cx + 85, cy - 10, "x", 10)
        txt(cx - 9, cy + 70, "y", 10)
        txt(140, cy + 36, "1", 11, O_c, "SansB")
        txt(182, cy + 23, "sin", 10, T_c, "SansB")
        txt(148, cy - 13, "cos", 10, T_c, "SansB")
        line(242, 22, 242, vh - 22, L_c)
        for yy, s, f, col in [
            (cy + 48, "POINT P AT 60°", 10, T_c),
            (cy + 18, "x = cos 60° = 0.500", 14, N_c),
            (cy - 9, "y = sin 60° = 0.866", 14, N_c),
            (cy - 44, "Radius = 1 unit", 10, S_c),
        ]:
            txt(270, yy, s, f, col, "SerB" if f > 10 else "SansB", "left")

    elif key in ("wave", "phase"):
        a, b = 45, 84
        for n in range(5):
            gx = a + 95 * n
            line(gx, 32, gx, 136, L_c, 0.65)
            txt(gx, 15, str(90 * n) + "°", 10, S_c)
        for j in (-1, 0, 1):
            gy = b + 50 * j
            line(a, gy, 425, gy, S_c if not j else L_c, 0.8)
            txt(31, gy - 3, str(j), 10, S_c)
        for ph, col in ([(0, T_c), (90, O_c)] if key == "wave" else [(0, T_c), (45, O_c)]):
            path([(a + i * 380 / 360, b + 50 * sin(radians(i + ph))) for i in range(361)], col, 2)
        for lx, cap, col in [(58, "Sine", T_c), (236, "Cosine" if key == "wave" else "Sine shifted by 45°", O_c)]:
            line(lx, vh - 20, lx + 22, vh - 20, col, 2.5)
            txt(lx + 30, vh - 24, cap, 10, col, "SansB", "left")

    elif key == "sensitivity":
        # Zoomed continuous response plot with clean margins and zero axis overlap.
        x0, x1 = 68, 430
        y0, y1 = 42, vh - 48
        low, high = 27, 31

        def gx(deg):
            return x0 + (deg - 29) / 2 * (x1 - x0)

        def gy(rise):
            return y0 + (rise - low) / (high - low) * (y1 - y0)

        txt(68, vh - 19, "Vertical rise (m) vs elevation angle", 11, N_c, "SansB", "left")
        txt(68, vh - 33, "50 m baseline | expanded y-axis (27–31 m)", 10, S_c, "Sans", "left")
        for v in range(low, high + 1):
            line(x0, gy(v), x1, gy(v), L_c, 0.7)
            txt(x0 - 8, gy(v) - 3.5, str(v), 10, S_c, "Sans", "right")
        line(x0, y0, x0, y1, S_c, 1.0)
        line(x0, y0, x1, y0, S_c, 1.0)
        pts = [(gx(29 + j * 0.5), gy(50 * tan(radians(29 + j * 0.5)))) for j in range(5)]
        path(pts, T_c, 2.0)
        for i, (px, py) in enumerate(pts):
            ang = 29 + i * 0.5
            rise = 50 * tan(radians(ang))
            dot(px, py, O_c if i == 2 else T_c, 3.4)
            if i == 0:
                txt(px + 8, py + 8, f"{rise:.2f}", 10, N_c, "SansB", "left")
            elif i == len(pts) - 1:
                txt(px - 2, py + 8, f"{rise:.2f}", 10, N_c, "SansB", "right")
            else:
                txt(px, py + 9, f"{rise:.2f}", 10, N_c, "SansB", "center")
            txt(px, 24, f"{ang:g}°", 10, S_c)
        txt((x0 + x1) / 2, 9, "Elevation angle", 10, S_c)

    elif key == "survey_method":
        cards = [
            ("1. Measure baseline", "Use horizontal distance,", "not distance along slope."),
            ("2. Record the datum", "Measure instrument height;", "level the sighting device."),
            ("3. Calculate rise", "Evaluate d × tan θ;", "retain unrounded values."),
            ("4. Verify and report", "Add e, repeat from a new", "station, report uncertainty."),
        ]
        for i, (title, l1, l2) in enumerate(cards):
            cx = 16 + (i % 2) * 226
            cy = (vh - 82) - (i // 2) * 80
            box(cx, cy, 202, 68, CARD, L_c, 0.8, r=5)
            box(cx, cy + 49, 202, 19, T_c)
            txt(cx + 101, cy + 55, title, 10, "#FFFFFF", "SansB")
            txt(cx + 101, cy + 31, l1, 10, N_c)
            txt(cx + 101, cy + 17, l2, 10, N_c)

    elif key == "survey_tower":
        a = 62
        b = 42
        dx = 200
        dy = dx * tan(pi / 6)
        u = a + dx
        v = b + dy
        ground = 23
        line(18, ground, 436, ground, S_c, 1.0)
        box(u - 3, ground, 20, v - ground, "#DFE6DD" if classic else "#D2E2E6", L_c, 0.6)
        line(u - 8, v, u + 22, v, N_c, 2)
        line(a, ground, a, b, N_c, 1.5)
        line(a - 9, ground, a, b, N_c, 0.9)
        line(a + 9, ground, a, b, N_c, 0.9)
        dot(a, b, O_c, 2.8)
        line(a, b, u, b, T_c, 1.2)
        line(a, b, u, v, O_c, 2.0)
        line(u, b, u, v, T_c, 1.8)
        path([(u - 9, b), (u - 9, b + 9), (u, b + 9)], N_c, 0.8)
        arc(a, b, 28, 0, 30)
        txt(a + 40, b + 5, "30°", 10, O_c, "SansB")
        txt(a + 90, b + 75, "Sight line", 10, O_c, "SansB")
        txt(a + dx / 2, b - 13, "50.00 m horizontal", 10, N_c, "SansB")
        txt(a - 12, ground + 10, "1.50 m", 10, N_c, "SansB", "right")
        line(a - 8, ground + 2, a - 8, b - 1, S_c, 0.7)
        line(u + 31, b, u + 31, v, T_c, 1.1)
        line(u + 27, b, u + 36, b, T_c)
        line(u + 27, v, u + 36, v, T_c)
        txt(u + 40, b + 78, "Rise", 10, T_c, "SansB", "left")
        txt(u + 40, b + 64, "28.87 m", 11, T_c, "SansB", "left")
        line(u + 116, ground, u + 116, v, N_c, 0.9)
        line(u + 111, ground, u + 121, ground, N_c)
        line(u + 111, v, u + 121, v, N_c)
        txt(u + 104, b + 33, "Total", 10, N_c, "SansB", "right")
        txt(u + 104, b + 19, "30.37 m", 10, N_c, "SansB", "right")
        txt(32, 8, "Common ground datum | instrument offset schematic", 10, S_c, "Sans", "left")

    elif key == "period":
        for n in range(5):
            gx = 42 + 95 * n
            line(gx, 32, gx, 134, L_c, 0.65)
            txt(gx, 15, str(n * 5) + " ms", 10, S_c)
        line(42, 83, 422, 83, S_c, 0.7)
        for i in (-1, 1):
            txt(34, 79 + 50 * i, str(i * 10), 10, S_c, "Sans", "right")
        path([(42 + i * 380 / 360, 83 + 50 * sin(radians(i))) for i in range(361)], T_c, 2)
        for i in range(5):
            gx = 42 + 95 * i
            gy = 83 + 50 * sin(i * pi / 2)
            dot(gx, gy, O_c, 3.5)
        txt(42, vh - 21, "Voltage (V)", 10, N_c, "SansB", "left")
        txt(422, vh - 21, "50 Hz / 20 ms per cycle", 10, T_c, "SansB", "right")

    elif key == "flow":
        assert 3 <= len(items) <= 5
        width_slot = 436.0 / len(items)
        cy = vh * 0.65
        for i, s in enumerate(items):
            mid = 12 + width_slot * (i + 0.5)
            if i < len(items) - 1:
                x2 = mid + width_slot - 20
                line(mid + 19, cy, x2, cy, L_c, 1.6)
                path([(x2 - 6, cy + 4), (x2, cy), (x2 - 6, cy - 4)], T_c, 1.5)
            dot(mid, cy, T_c if i else N_c, 16)
            txt(mid, cy - 4, str(i + 1), 11, "#ffffff", "SansB")
            words = wrap(s, "SansB", 10.5, width_slot - 9, 4)
            if len(words) > 4 or any(c.stringWidth(z, "SansB", 10.5) > width_slot - 4 for z in words):
                raise ValueError("Shorten the diagram labels and retry.")
            for j, z in enumerate(words):
                txt(mid, cy - 36 - 14 * j, z, 10.5, N_c, "SansB")

    elif key == "er":
        entities = items["entities"]
        links = items["relationships"]
        if not 2 <= len(entities) <= 6:
            raise ValueError("ER diagram supports two to six entities.")
        title_lines = wrap(items.get("title", "Entity-Relationship Schema"), "SansB", 10.5, 424, 2)
        for j, z in enumerate(title_lines):
            txt(18, vh - 19 - j * 12, z, 10.5, N_c, "SansB", "left")
        coords, bw, bh = er_geometry(items, vh)
        has_attrs = _er_has_attributes(items)
        for i, entity in enumerate(entities):
            px, py = coords[i]
            box(px, py, bw, bh, CARD, L_c, 0.9, r=4)
            hdr_h = 18
            box(px, py + bh - hdr_h, bw, hdr_h, T_c)
            names = wrap(entity["name"], "SansB", 10, bw - 10, 1)
            txt(px + bw / 2, py + bh - 13, names[0], 10, "#FFFFFF", "SansB")
            key_lines = wrap(entity["keys"], "SansB" if has_attrs else "Sans", 10, bw - 10, 3)
            cur_y = py + bh - hdr_h - 13
            for z in key_lines:
                txt(px + bw / 2, cur_y, z, 10, N_c, "SansB" if has_attrs else "Sans")
                cur_y -= 11.5
            attrs = _normalize_attributes(entity.get("attributes"))
            if attrs:
                div_y = cur_y + 7
                line(px + 8, div_y, px + bw - 8, div_y, L_c, 0.65)
                attr_lines = wrap(", ".join(attrs), "Sans", 10, bw - 12, 3)
                ay = div_y - 11
                if ay - (len(attr_lines) - 1) * 11 < py + 4:
                    raise ValueError("ER entity has too many attributes to fit at readable size: " + entity["name"])
                for z in attr_lines:
                    txt(px + bw / 2, ay, z, 10, S_c, "Sans")
                    ay -= 11
        # Reserve the center lane for long cross-column connections.
        crossing = any(abs(coords[e["from"]][0] - coords[e["to"]][0]) > 300
                       and coords[e["from"]][1] != coords[e["to"]][1] for e in links)
        for edge in links:
            a, b = edge["from"], edge["to"]
            ax, ay = coords[a]
            bx, by = coords[b]
            raw_card = str(edge["cardinality"])
            card = er_displayed_cardinality(edge, coords)
            rel_label = str(edge.get("label") or "").strip()
            parts_raw = raw_card.split(":")
            many_at_a = len(parts_raw) == 2 and parts_raw[0] in ("N", "M")
            many_at_b = len(parts_raw) == 2 and parts_raw[1] in ("N", "M")
            if abs(ay - by) < 1.0:
                # Horizontal connector
                if ax < bx:
                    u, v = ax + bw, bx
                    many_left, many_right = many_at_a, many_at_b
                else:
                    u, v = bx + bw, ax
                    many_left, many_right = many_at_b, many_at_a
                ly = ay + bh / 2.0
                line(u, ly, v, ly, S_c, 1.3)
                if many_left:
                    crows_foot(u, ly, -1, 0, S_c)
                if many_right:
                    crows_foot(v, ly, 1, 0, S_c)
                txt((u + v) / 2.0, ly - 14, card, 10, T_c, "SansB")
                if rel_label:
                    txt((u + v) / 2.0, ly + 7, wrap(rel_label, "Sans", 10, v - u - 4, 1)[0], 10, S_c, "Sans")
            elif abs(ax - bx) < 1.0:
                # Vertical connector
                if ay < by:
                    u, v = ay + bh, by
                    many_bot, many_top = many_at_a, many_at_b
                else:
                    u, v = by + bh, ay
                    many_bot, many_top = many_at_b, many_at_a
                lx = ax + bw / 2.0
                if crossing:
                    mid = (u + v) / 2
                    line(lx, u, lx, mid - 3, S_c, 1.3)
                    line(lx, mid + 3, lx, v, S_c, 1.3)
                else:
                    line(lx, u, lx, v, S_c, 1.3)
                if many_bot:
                    crows_foot(lx, u, 0, -1, S_c)
                if many_top:
                    crows_foot(lx, v, 0, 1, S_c)
                txt(lx + 22, (u + v) / 2.0 + (4 if crossing else -3.5), card, 10, T_c, "SansB")
                if rel_label:
                    txt(lx - 10, (u + v) / 2.0 + (4 if crossing else -3.5), wrap(rel_label, "Sans", 10, 74, 1)[0], 10, S_c, "Sans", "right")
            else:
                # Clean orthogonal elbow connector for 3-entity triangle or diagonal link
                if ay > by:
                    top_x, top_y, bot_x, bot_y = ax, ay, bx, by
                    many_top, many_bot = many_at_a, many_at_b
                else:
                    top_x, top_y, bot_x, bot_y = bx, by, ax, ay
                    many_top, many_bot = many_at_b, many_at_a
                # Route across the inter-row lane, never through an unrelated card.
                direction = 1 if bot_x > top_x else -1
                sx = top_x + bw / 2 + direction * 18
                ex = bot_x + bw / 2 - direction * 18
                ey = bot_y + bh
                mid = (top_y + ey) / 2
                path([(sx, top_y), (sx, mid), (ex, mid), (ex, ey)], S_c, 1.3)
                if many_top:
                    crows_foot(sx, top_y, 0, 1, S_c)
                if many_bot:
                    crows_foot(ex, ey, 0, -1, S_c)
                center = sx + direction * 60 if abs(ex - sx) > 250 else (sx + ex) / 2
                txt(center, mid - 11, card, 10, T_c, "SansB")
                if rel_label:
                    txt(center, mid + 4, wrap(rel_label, "Sans", 10, abs(ex - sx) - 8, 1)[0], 10, S_c, "Sans")

    elif key == "architecture" and isinstance(items, dict) and "nodes" in items:
        from .academic import graph

        norm = graph(items)
        nodes = norm["nodes"]
        edges = norm["edges"]
        title_s = norm.get("title", "")
        n = len(nodes)
        colors = {"power": O_c, "data": N_c, "feedback": T_c}
        widths_sw = {"power": 2.0, "data": 1.45, "feedback": 1.6}

        def dashed_poly(pts_list, col, sw):
            dash_len, gap_len = 4.2, 2.6
            for (x1, y1), (x2, y2) in zip(pts_list, pts_list[1:]):
                seg = hypot(x2 - x1, y2 - y1)
                if seg < 0.5:
                    continue
                ux, uy = (x2 - x1) / seg, (y2 - y1) / seg
                pos = 0.0
                while pos < seg - 0.5:
                    end_pos = min(seg, pos + dash_len)
                    line(x1 + ux * pos, y1 + uy * pos, x1 + ux * end_pos, y1 + uy * end_pos, col, sw)
                    pos += dash_len + gap_len

        def draw_edge_poly(pts_list, etype):
            col = colors[etype]
            sw = widths_sw[etype]
            if etype == "feedback":
                dashed_poly(pts_list, col, sw)
            else:
                path(pts_list, col, sw)
            (px, py), (qx, qy) = pts_list[-2], pts_list[-1]
            arrow_head(qx, qy, atan2(qy - py, qx - px), col, sz=5.8)

        # Separate graph semantics from render coordinates: pick low-crossing slot assignment.
        ids_orig = [nd["id"] for nd in nodes]
        label_by_id = {nd["id"]: nd["label"] for nd in nodes}

        def _layout_cost(order_ids):
            cols_c = 3 if n <= 3 else (n + 1) // 2
            pos_map = {nid: (0, i) if n <= 3 else (i // cols_c, i % cols_c) for i, nid in enumerate(order_ids)}
            cost = 0
            for e in edges:
                r1, c1 = pos_map[e["from"]]
                r2, c2 = pos_map[e["to"]]
                dist = abs(r1 - r2) + abs(c1 - c2)
                # Penalize nonadjacent jumps and backwards forward-edges slightly so flow reads left-to-right.
                cost += dist * (2 if dist > 1 else 1)
                if e["type"] in ("power", "data") and r1 == r2 and c2 < c1:
                    cost += 1
            return cost

        # Candidate 1: caller order. Candidate 2: forward-flow BFS starting from lowest forward in-degree node.
        fwd_in = {nid: 0 for nid in ids_orig}
        fwd_out = {nid: [] for nid in ids_orig}
        all_adj = {nid: [] for nid in ids_orig}
        for e in edges:
            all_adj[e["from"]].append(e["to"])
            all_adj[e["to"]].append(e["from"])
            if e["type"] in ("power", "data"):
                fwd_in[e["to"]] += 1
                fwd_out[e["from"]].append(e["to"])

        start_id = min(ids_orig, key=lambda nid: (fwd_in[nid], -len(fwd_out[nid]), ids_orig.index(nid)))
        bfs_order = []
        bfs_seen = {start_id}
        q_ord = [start_id]
        while q_ord:
            cur = q_ord.pop(0)
            bfs_order.append(cur)
            for nxt in fwd_out[cur] + all_adj[cur]:
                if nxt not in bfs_seen:
                    bfs_seen.add(nxt)
                    q_ord.append(nxt)
        for nid in ids_orig:
            if nid not in bfs_seen:
                bfs_order.append(nid)

        candidates = [ids_orig, bfs_order]
        if n >= 4:
            cols_tmp = (n + 1) // 2
            # Also try reversing bottom row of BFS order (classic control-loop U-turn: motor -> sensor -> controller -> inverter)
            candidates.append(bfs_order[:cols_tmp] + list(reversed(bfs_order[cols_tmp:])))
            candidates.append(ids_orig[:cols_tmp] + list(reversed(ids_orig[cols_tmp:])))

        best_order = min(candidates, key=_layout_cost)

        # Draw optional clean title with >= 9pt top border air
        if title_s:
            for j, z in enumerate(wrap(title_s, "SansB", 10.5, 420, 1)):
                txt(20, vh - 19 - j * 12, z, 10.5, N_c, "SansB", "left")

        # Compute clean box coordinates (never overlapping title, lanes, or bottom legend)
        if n <= 3:
            bw, bh = 114.0, 36.0
            xs = [24.0, 173.0, 322.0]
            y_row = 72.0
            coords = {nid: (0, i, xs[i], y_row, bw, bh) for i, nid in enumerate(best_order)}
            top_lane_base = y_row + bh + 16.0
            bot_lane_base = y_row - 16.0
            mid_lanes = []
        else:
            cols_g = (n + 1) // 2
            bh = 34.0
            if cols_g == 2:
                bw, xs = 148.0, [46.0, 266.0]
            elif cols_g == 3:
                bw, xs = 114.0, [21.0, 173.0, 325.0]
            else:
                bw, xs = 88.0, [18.0, 128.0, 238.0, 348.0]
            y_top = 132.0
            y_bot = 50.0
            coords = {}
            top_ids = best_order[:cols_g]
            bot_ids = best_order[cols_g:]
            # Center bottom row cleanly when odd total (5 or 7 nodes) while preserving column alignment
            for i, nid in enumerate(top_ids):
                coords[nid] = (0, i, xs[i], y_top, bw, bh)
            for i, nid in enumerate(bot_ids):
                coords[nid] = (1, i, xs[i], y_bot, bw, bh)
            top_lane_base = y_top + bh + 11.0
            bot_lane_base = y_bot - 11.0
            mid_lanes = [108.0, 100.0, 116.0, 92.0, 124.0]

        # Pre-check antiparallel edge pairs for parallel arrow offsets
        edge_pairs = {(e["from"], e["to"]) for e in edges}
        top_bypass_idx = 0
        bot_bypass_idx = 0
        mid_lane_idx = 0
        port_counts: dict[tuple[str, str], int] = {}

        def _port_offset(nid: str, face: str, bias: float = 0.0) -> float:
            k_p = (nid, face)
            cnt = port_counts.get(k_p, 0)
            port_counts[k_p] = cnt + 1
            spread = [0.0, -12.0, 12.0, -22.0, 22.0]
            return bias + spread[cnt % len(spread)]

        # Draw edges BEFORE boxes? No, draw boxes first, then edges cleanly stop at exact box perimeters!
        for nid in best_order:
            _r, _c, bx, by, w_b, h_b = coords[nid]
            lbl = label_by_id[nid]
            rows_lbl = wrap(lbl, "SansB", 10, w_b - 12, 2)
            box(bx, by, w_b, h_b, CARD, S_c, 0.95, r=4)
            box(bx, by + h_b - 3.0, w_b, 3.0, T_c)
            cy = by + (h_b - 3.0) / 2.0
            for j, row_s in enumerate(rows_lbl):
                txt(bx + w_b / 2.0, cy - 3.2 + 5.6 * (len(rows_lbl) - 1) - 11.2 * j, row_s, 10, N_c, "SansB")

        for e in edges:
            u, v, et = e["from"], e["to"], e["type"]
            r1, c1, x1, y1, w1, h1 = coords[u]
            r2, c2, x2, y2, w2, h2 = coords[v]
            cx1, cy1 = x1 + w1 / 2.0, y1 + h1 / 2.0
            cx2, cy2 = x2 + w2 / 2.0, y2 + h2 / 2.0
            has_rev = (v, u) in edge_pairs
            par = (6.0 if u < v else -6.0) if has_rev else 0.0

            if r1 == r2 and abs(c1 - c2) == 1:
                # Direct horizontal adjacent arrow
                if c1 < c2:
                    pts_e = [(x1 + w1, cy1 + par), (x2, cy2 + par)]
                else:
                    pts_e = [(x1, cy1 + par), (x2 + w2, cy2 + par)]
                draw_edge_poly(pts_e, et)
            elif r1 != r2 and c1 == c2:
                # Direct vertical adjacent arrow
                if r1 < r2:
                    pts_e = [(cx1 + par, y1), (cx2 + par, y2 + h2)]
                else:
                    pts_e = [(cx1 + par, y1 + h1), (cx2 + par, y2)]
                draw_edge_poly(pts_e, et)
            elif r1 == r2:
                # Same-row nonadjacent edge -> route cleanly via outer bypass lane
                use_bottom = (n <= 3 and et == "feedback") or (n >= 4 and r1 == 1)
                if use_bottom:
                    ly = max(24.0, bot_lane_base - bot_bypass_idx * 7.0)
                    bot_bypass_idx += 1
                    sx = max(x1 + 10.0, min(x1 + w1 - 10.0, cx1 + _port_offset(u, "bot", 6.0 if c2 > c1 else -6.0)))
                    ex = max(x2 + 10.0, min(x2 + w2 - 10.0, cx2 + _port_offset(v, "bot", -6.0 if c2 > c1 else 6.0)))
                    pts_e = [(sx, y1), (sx, ly), (ex, ly), (ex, y2)]
                else:
                    ly = min(vh - (32.0 if title_s else 16.0), top_lane_base + top_bypass_idx * 7.0)
                    top_bypass_idx += 1
                    sx = max(x1 + 10.0, min(x1 + w1 - 10.0, cx1 + _port_offset(u, "top", 6.0 if c2 > c1 else -6.0)))
                    ex = max(x2 + 10.0, min(x2 + w2 - 10.0, cx2 + _port_offset(v, "top", -6.0 if c2 > c1 else 6.0)))
                    pts_e = [(sx, y1 + h1), (sx, ly), (ex, ly), (ex, y2 + h2)]
                draw_edge_poly(pts_e, et)
            else:
                # Cross-row nonadjacent / diagonal edge -> route cleanly through wide center corridor
                ly = mid_lanes[mid_lane_idx % len(mid_lanes)]
                mid_lane_idx += 1
                bias_u = 10.0 if c2 > c1 else -10.0
                bias_v = -10.0 if c2 > c1 else 10.0
                if r1 < r2:
                    sx = max(x1 + 10.0, min(x1 + w1 - 10.0, cx1 + _port_offset(u, "bot", bias_u)))
                    ex = max(x2 + 10.0, min(x2 + w2 - 10.0, cx2 + _port_offset(v, "top", bias_v)))
                    pts_e = [(sx, y1), (sx, ly), (ex, ly), (ex, y2 + h2)]
                else:
                    sx = max(x1 + 10.0, min(x1 + w1 - 10.0, cx1 + _port_offset(u, "top", bias_u)))
                    ex = max(x2 + 10.0, min(x2 + w2 - 10.0, cx2 + _port_offset(v, "bot", bias_v)))
                    pts_e = [(sx, y1 + h1), (sx, ly), (ex, ly), (ex, y2)]
                draw_edge_poly(pts_e, et)

        # Crisp bottom legend strip with colored + dashed line swatches (>= 6pt above bottom border)
        legend_items = [("power", "POWER"), ("data", "DATA"), ("feedback", "FEEDBACK")]
        for i_l, (et_k, et_lbl) in enumerate(legend_items):
            lx = 62.0 + i_l * 134.0
            ly = 12.0
            if et_k == "feedback":
                dashed_poly([(lx, ly), (lx + 24.0, ly)], colors[et_k], widths_sw[et_k])
            else:
                line(lx, ly, lx + 24.0, ly, colors[et_k], widths_sw[et_k])
            txt(lx + 30.0, ly - 3.5, et_lbl, 10, colors[et_k], "SansB", "left")
    elif key == "architecture":
        if isinstance(items, dict):
            blocks = items.get("blocks", [])
            header = items.get("title", "System Architecture")
            fb = items.get("feedback", "Feedback and validation")
        else:
            blocks = [(item, "") for item in (items or [])]
            header = "System Architecture"
            fb = "Feedback and validation"
        if not 3 <= len(blocks) <= 4:
            raise ValueError("Architecture requires three or four complete nodes.")
        for j, z in enumerate(wrap(header, "SansB", 10.5, 420, 2)):
            txt(20, vh - 20 - j * 12, z, 10.5, N_c, "SansB", "left")
        rule_y = vh - 38
        line(20, rule_y, 440, rule_y, L_c, 0.8)
        n = len(blocks)
        gap = 14
        bw = (420 - gap * (n - 1)) / n
        by = 48
        bh = min(92, rule_y - by - 8)
        for i, entry in enumerate(blocks):
            title_s, sub_s = entry if isinstance(entry, (list, tuple)) and len(entry) >= 2 else (str(entry), "")
            bx = 20 + i * (bw + gap)
            accent = O_c if i == n - 1 else (N_c if i == 0 else T_c)
            box(bx, by, bw, bh, CARD, L_c, 0.9, r=5)
            box(bx, by + bh - 18, bw, 18, accent)
            txt(bx + bw / 2, by + bh - 13, f"STAGE {i + 1}", 10, "#FFFFFF", "SansB")
            ls = wrap(title_s, "SansB", 10, bw - 10, 3)
            for j, z in enumerate(ls):
                txt(bx + bw / 2, by + bh - 33 - j * 11.5, z, 10, N_c, "SansB")
            if sub_s:
                sl = wrap(sub_s, "Sans", 10, bw - 10, 3)
                if len(ls) + len(sl) > 5:
                    raise ValueError("Architecture node needs shorter complete title/detail.")
                for j, z in enumerate(sl):
                    txt(bx + bw / 2, by + bh - 33 - len(ls) * 11.5 - 4 - j * 11, z, 10, S_c, "Sans")
            if i < n - 1:
                ax1 = bx + bw + 2
                ax2 = bx + bw + gap - 2
                ay = by + bh / 2 - 4
                line(ax1, ay, ax2, ay, T_c, 1.6)
                path([(ax2 - 4.5, ay + 3.2), (ax2, ay), (ax2 - 4.5, ay - 3.2)], T_c, 1.4)
        rx1 = 20 + bw / 2
        rx2 = 20 + (n - 1) * (bw + gap) + bw / 2
        path([(rx2, by), (rx2, 34), (rx1, 34), (rx1, by - 3)], S_c, 1.2)
        path([(rx1 - 3.5, by - 7), (rx1, by - 2), (rx1 + 3.5, by - 7)], S_c, 1.2)
        for j, z in enumerate(wrap(fb, "SansB", 10, 420, 2)):
            txt(230, 18 - j * 11, z, 10, T_c, "SansB")

    elif key == "bar":
        title_s = items.get("title", "Performance Comparison") if isinstance(items, dict) else "Performance Comparison"
        bars = items.get("bars", []) if isinstance(items, dict) else []
        hi = items.get("highlight", len(bars) // 2) if isinstance(items, dict) else 0
        if not 3 <= len(bars) <= 6:
            raise ValueError("Use three to six complete chart labels.")
        vals = [float(v) for _, v in bars]
        if any(not isfinite(v) for v in vals):
            raise ValueError("Invalid non-finite chart value.")
        lo_raw = min(0.0, min(vals))
        hi_raw = max(0.0, max(vals))
        if not isfinite(hi_raw - lo_raw) or (hi_raw - lo_raw) <= 0:
            raise ValueError("Chart needs a finite, nonzero range.")
        lo, hi_bound, ticks = nice_axis_ticks(lo_raw, hi_raw, intervals=4)
        span = hi_bound - lo
        if not isfinite(span) or span <= 0:
            raise ValueError("Rescale the chart using a common unit.")
        title_lines = wrap(title_s, "SansB", 10.5, 420, 2)
        for j, z in enumerate(title_lines):
            txt(20, vh - 19 - j * 12, z, 10.5, N_c, "SansB", "left")
        n = len(bars)
        slot = 374.0 / n
        bw = min(44.0, slot * 0.52)
        bottom = 44.0
        top = vh - (42.0 if len(title_lines) == 1 else 52.0)

        def yval(v):
            return bottom + (v - lo) / span * (top - bottom)

        zero = yval(0.0)
        for gv in ticks:
            gy = yval(gv)
            tick = f"{gv:.4g}"
            if c.stringWidth(tick, "Sans", 10) > 48:
                raise ValueError("Choose a shorter common scale for the chart axis.")
            line(56, gy, 438, gy, L_c, 0.7)
            txt(50, gy - 3.5, tick, 10, S_c, "Sans", "right")
        line(56, zero, 438, zero, S_c, 1.15)
        formatted_vals = format_bar_values(vals)
        for i, ((blabel, bval), val_lbl) in enumerate(zip(bars, formatted_vals)):
            fv = float(bval)
            cx = 62 + slot * (i + 0.5)
            yy = yval(fv)
            bar_y = min(yy, zero)
            bar_h = max(0.5, abs(yy - zero))
            col_fill = O_c if i == hi else T_c
            box(cx - bw / 2, bar_y, bw, bar_h, col_fill, stroke=N_c if i == hi else None, sw=0.9 if i == hi else 0)
            # Subtle print/grayscale diagonal hatch inside highlighted bar for monochrome readability
            if i == hi and bar_h >= 12:
                c.saveState()
                pclip = c.beginPath()
                pclip.rect(cx - bw / 2 + 0.8, bar_y + 0.8, bw - 1.6, bar_h - 1.6)
                c.clipPath(pclip, stroke=0, fill=0)
                c.setStrokeColor(HexColor("#FFFFFF"))
                c.setLineWidth(0.55)
                hx = cx - bw / 2 - bar_h
                while hx < cx + bw / 2 + bar_h:
                    c.line(hx, bar_y, hx + bar_h, bar_y + bar_h)
                    hx += 8.0
                c.restoreState()
            if c.stringWidth(val_lbl, "SansB", 10) > slot - 4:
                raise ValueError("Use a common scale that fits the complete chart values.")
            ly = yy + 5 if fv >= 0 else yy - 12
            txt(cx, max(bottom + 2, min(top + 3, ly)), val_lbl, 10, N_c, "SansB")
            for j, z in enumerate(wrap(blabel, "Sans", 10, slot - 4, 3)):
                txt(cx, 29 - j * 11, z, 10, S_c, "Sans")

    elif key == "line":
        title_s = items.get("title", "Trend Analysis")
        subtitle = str(items.get("subtitle") or "").strip()
        x_label = str(items.get("xLabel") or "").strip()
        pts_raw = items.get("points") or []
        hi = items.get("highlight", -1)
        if not 3 <= len(pts_raw) <= 8:
            raise ValueError("Line chart requires three to eight data points.")
        vals = [float(p[1]) for p in pts_raw]
        if any(not isfinite(v) for v in vals):
            raise ValueError("Invalid non-finite line chart value.")
        lo, hi_b, ticks = nice_axis_ticks(min(vals), max(vals), intervals=4)
        span = hi_b - lo
        txt(20, vh - 19, wrap(title_s, "SansB", 10.5, 420, 1)[0], 10.5, N_c, "SansB", "left")
        if subtitle:
            txt(20, vh - 33, wrap(subtitle, "Sans", 10, 420, 1)[0], 10, S_c, "Sans", "left")
        x0, x1 = 62.0, 430.0
        y0, y1 = 42.0, vh - (48.0 if subtitle else 36.0)
        for gv in ticks:
            gy = y0 + (gv - lo) / span * (y1 - y0)
            tick = f"{gv:.4g}"
            line(x0, gy, x1, gy, L_c, 0.7)
            txt(x0 - 8, gy - 3.5, tick, 10, S_c, "Sans", "right")
        line(x0, y0, x0, y1, S_c, 1.0)
        line(x0, y0, x1, y0, S_c, 1.0)
        formatted_vals = format_bar_values(vals)
        coords_pts = [
            (x0 + i / (len(pts_raw) - 1) * (x1 - x0), y0 + (vals[i] - lo) / span * (y1 - y0))
            for i in range(len(pts_raw))
        ]
        path(coords_pts, T_c, 2.0)
        for i, ((px, py), (xl, _), vlbl) in enumerate(zip(coords_pts, pts_raw, formatted_vals)):
            dot(px, py, O_c if i == hi else T_c, 3.4)
            al = "left" if i == 0 else ("right" if i == len(coords_pts) - 1 else "center")
            dx_off = 7 if i == 0 else (-4 if i == len(coords_pts) - 1 else 0)
            txt(px + dx_off, min(y1 + 2, py + 8), vlbl, 10, N_c, "SansB", al)
            txt(px, 24, wrap(str(xl), "Sans", 10, 68, 1)[0], 10, S_c)
        if x_label:
            txt((x0 + x1) / 2.0, 9, wrap(x_label, "Sans", 10, 320, 1)[0], 10, S_c)

    elif key == "state":
        title_s = items.get("title", "State Transition Diagram")
        states = items.get("states") or []
        transitions = items.get("transitions") or []
        if not 2 <= len(states) <= 4 or not transitions:
            raise ValueError("State diagram requires two to four states and explicit transitions.")
        txt(18, vh - 19, wrap(title_s, "SansB", 10.5, 424, 1)[0], 10.5, N_c, "SansB", "left")
        n = len(states)
        if n == 2:
            bw, bh = 128.0, 56.0
            centers = [(104.0, vh * 0.44), (356.0, vh * 0.44)]
        elif n == 3:
            bw, bh = 114.0, 50.0
            centers = [(94.0, vh * 0.56), (366.0, vh * 0.56), (230.0, vh * 0.22)]
        else:
            bw, bh = 118.0, 44.0
            centers = [(106.0, vh * 0.52), (354.0, vh * 0.52), (106.0, vh * 0.17), (354.0, vh * 0.17)]
        # Draw state cards
        for i, st in enumerate(states):
            cx, cy = centers[i]
            box(cx - bw / 2, cy - bh / 2, bw, bh, CARD, T_c if i == 0 else O_c, 1.35, r=8)
            box(cx - bw / 2, cy + bh / 2 - 19, bw, 19, T_c if i == 0 else O_c, r=0)
            st_name = st.get("name", f"State {i}") if isinstance(st, dict) else str(st)
            st_det = st.get("detail", "") if isinstance(st, dict) else ""
            txt(cx, cy + bh / 2 - 13.5, wrap(st_name, "SansB", 10, bw - 10, 1)[0], 10, "#FFFFFF", "SansB")
            if st_det:
                d_lines = wrap(st_det, "Sans", 10, bw - 10, 2)
                for j, z in enumerate(d_lines):
                    txt(cx, cy - 3 - j * 11, z, 10, N_c, "Sans")
        # Draw directed transitions with bidirectional offset and clean self-loops
        pair_set = {(tr["from"], tr["to"]) for tr in transitions}
        for tr in transitions:
            a, b = int(tr["from"]), int(tr["to"])
            lbl = str(tr.get("label") or "").strip()
            ax, ay = centers[a]
            bx, by = centers[b]
            if a == b:
                # Self-loop cleanly above node
                top_y = ay + bh / 2.0
                lx1, lx2 = ax - 24, ax + 24
                loop_y = top_y + (22 if n <= 2 else 16)
                path([(lx1, top_y), (lx1, loop_y), (lx2, loop_y), (lx2, top_y + 2)], S_c, 1.3)
                arrow_head(lx2, top_y + 1, -pi / 2, S_c, 4.5)
                if lbl:
                    txt(ax, loop_y + 6, wrap(lbl, "Sans", 10, 150, 1)[0], 10, N_c, "Sans")
            elif abs(ay - by) < 1.0:
                bidir = (b, a) in pair_set
                offset = 15.0 if (bidir and a < b) else (-15.0 if (bidir and a > b) else 0.0)
                if ax < bx:
                    sx, ex = ax + bw / 2.0, bx - bw / 2.0
                    ang = 0.0
                else:
                    sx, ex = ax - bw / 2.0, bx + bw / 2.0
                    ang = pi
                ly = ay + offset
                line(sx, ly, ex, ly, T_c if a < b else O_c, 1.4)
                arrow_head(ex, ly, ang, T_c if a < b else O_c, 5.0)
                if lbl:
                    ly_txt = ly + 7 if offset >= 0 else ly - 15
                    txt((sx + ex) / 2.0, ly_txt, wrap(lbl, "SansB", 10, abs(ex - sx) - 4, 1)[0], 10, N_c, "SansB")
            else:
                ang = atan2(by - ay, bx - ax)
                sx = ax + (bw / 2.0 if abs(cos(ang)) > 0.5 else 0) * (1 if bx > ax else -1)
                sy = ay + (bh / 2.0 if abs(sin(ang)) >= 0.5 else 0) * (1 if by > ay else -1)
                ex = bx - (bw / 2.0 if abs(cos(ang)) > 0.5 else 0) * (1 if bx > ax else -1)
                ey = by - (bh / 2.0 if abs(sin(ang)) >= 0.5 else 0) * (1 if by > ay else -1)
                line(sx, sy, ex, ey, T_c if a < b else O_c, 1.35)
                arrow_head(ex, ey, atan2(ey - sy, ex - sx), T_c if a < b else O_c, 5.0)
                if lbl:
                    txt((sx + ex) / 2.0, (sy + ey) / 2.0 + 7, wrap(lbl, "Sans", 10, 130, 1)[0], 10, N_c, "Sans")

    elif key == "compare":
        lt = items.get("leftTitle", "Approach A")
        rt = items.get("rightTitle", "Approach B")
        lp = items.get("leftPoints", [])
        rp = items.get("rightPoints", [])
        if len(lp) > 4 or len(rp) > 4:
            raise ValueError("Comparison needs at most four complete points on each side.")
        card_h = vh - 18.0
        card_y = 9.0
        hdr_h = 30.0
        body_avail = card_h - hdr_h - 14.0
        max_pts = max(len(lp), len(rp), 1)
        row_step = min(29.0, body_avail / max_pts)
        for px, pt, pts, col in [(18, lt, lp, T_c), (242, rt, rp, O_c)]:
            box(px, card_y, 200, card_h, CARD, L_c, 0.9, r=6)
            box(px, card_y + card_h - hdr_h, 200, hdr_h, col)
            hdr_lines = wrap(pt, "SansB", 10.5, 186, 2)
            base_hy = card_y + card_h - (18.5 if len(hdr_lines) == 1 else 13)
            for j, z in enumerate(hdr_lines):
                txt(px + 100, base_hy - j * 11.5, z, 10.5, "#FFFFFF", "SansB")
            yy = card_y + card_h - hdr_h - 17
            for pt_s in pts:
                dot(px + 12, yy + 3, col, 2.6)
                ls = wrap(pt_s, "Sans", 10, 172, 2)
                for j, z in enumerate(ls):
                    txt(px + 21, yy - j * 11, z, 10, N_c, "Sans", "left")
                yy -= row_step
        box(219, card_y + card_h / 2 - 9, 22, 18, F_c)
        txt(230, card_y + card_h / 2 - 3, "vs", 10, S_c, "SerB")

    else:
        raise ValueError("Unknown figure")

    c.restoreState()
