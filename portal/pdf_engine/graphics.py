"""Native vector artwork in points, with one coordinate system per figure."""
from math import isfinite, cos, pi, radians, sin, tan
from reportlab.lib.colors import HexColor
from reportlab.lib.utils import simpleSplit

N = "#152F49"
T = "#006C70"
O = "#BC5123"
L = "#C9D9DE"
S = "#466074"
F = "#F3F7F8"
MODERN = (N, T, O, L, S, F)


def graphic(c, key, x, y, w, h, items=None, classic=False):
    if classic:
        n_col, t_col, o_col, l_col, s_col, f_col = "#28201F", "#285346", "#922B26", "#D8D0C2", "#524A41", "#FAF8F3"
        card_col = "#FFFFFF"
    else:
        n_col, t_col, o_col, l_col, s_col, f_col = MODERN
        card_col = "#FFFFFF"
    c.saveState()
    c.translate(x, y)
    c.scale(w / 460, h / 176)

    def line(a, b, u, v, col=n_col, sz=1):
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

    def txt(tx, ty, s, size=10, col=n_col, font="Sans", align="center"):
        c.setFont(font, size)
        c.setFillColor(HexColor(col))
        getattr(c, {"center": "drawCentredString", "left": "drawString", "right": "drawRightString"}[align])(tx, ty, s)

    def fitted_lines(value, font, preferred, width, count, minimum=7):
        value = str(value).strip()
        size = preferred
        while size >= minimum:
            lines = simpleSplit(value, font, size, width)
            if lines and len(lines) <= count and all(c.stringWidth(row, font, size) <= width for row in lines):
                return lines, size
            if size == minimum:
                break
            size = max(minimum, size - 0.3)
        raise ValueError(f"Diagram label does not fit. Please shorten “{value}”.")

    def dot(dx, dy, col=t_col, r=3):
        c.setFillColor(HexColor(col))
        c.circle(dx, dy, r, stroke=0, fill=1)

    def arc(ax, ay, r, a, b, col=o_col):
        c.setLineWidth(1.3)
        c.setStrokeColor(HexColor(col))
        c.arc(ax - r, ay - r, ax + r, ay + r, a, b)

    def path(coords, col=t_col, weight=2):
        p = c.beginPath()
        p.moveTo(*coords[0])
        for pos in coords[1:]:
            p.lineTo(*pos)
        c.setLineWidth(weight)
        c.setStrokeColor(HexColor(col))
        c.drawPath(p)

    box(0, 0, 460, 176, f_col)
    if key in ["tower", "triangle"]:
        a, b = 58, 35
        dx = 200
        dy = dx * tan(pi / 6)
        u, v = a + dx, b + dy
        if key == "tower":
            box(u, b - 9, 24, dy + 9, "#DFE6DD" if classic else "#D2E2E6")
            for i in range(8):
                line(u + 6, b + i * 14, u + 18, b + i * 14, t_col, 2.8)
            line(u - 4, v, u + 28, v, n_col, 2.6)
            line(25, b - 9, 310, b - 9, l_col, 2)
            line(a, b, a - 6, b - 9, n_col)
            line(a, b, a + 6, b - 9, n_col)
            txt(u + 39, 88, "Vertical rise", 10, t_col, "SansB", "left")
            txt(u + 39, 72, "28.87 m", 14, t_col, "SerB", "left")
            txt(a + 68, 103, "Line of sight", 10, o_col, "SansB")
            txt(a + dx / 2, 13, "Horizontal distance: 50.00 m", 10, n_col, "SansB")
            txt(22, b + 10, "Observer", 9, n_col, "Sans", "left")
            line(u + 34, 38, u + 34, v - 2, t_col, 0.6)
        else:
            txt(a + dx / 2, 13, "Adjacent side", 11, n_col, "SansB")
            txt(u + 12, 87, "Opposite side", 11, t_col, "SansB", "left")
            txt(a + 64, 101, "Hypotenuse", 11, o_col, "SansB")
        line(a, b, u, b, n_col, 1.8)
        line(u, b, u, v, t_col, 2.3)
        line(a, b, u, v, o_col, 2)
        path([(u - 11, b), (u - 11, b + 11), (u, b + 11)], n_col, 1)
        arc(a, b, 37, 0, 30)
        txt(a + 53, b + 9, "30°", 11, o_col, "SansB")
        dot(a, b, n_col)
        dot(u, v, o_col)
    elif key == "circle":
        cx, cy, r = 130, 87, 65
        line(cx - r - 16, cy, cx + r + 18, cy, l_col)
        line(cx, cy - r - 9, cx, cy + r + 10, l_col)
        arc(cx, cy, r, 0, 360, n_col)
        u = cx + r * cos(pi / 3)
        v = cy + r * sin(pi / 3)
        line(cx, cy, u, v, o_col, 2)
        line(cx, cy, u, cy, t_col, 2)
        line(u, cy, u, v, t_col, 1.6)
        arc(cx, cy, 17, 0, 60)
        dot(u, v, o_col)
        txt(u + 10, v + 6, "P", 10, o_col, "SansB", "left")
        txt(cx - 7, cy - 13, "O")
        txt(cx + 85, cy - 10, "x")
        txt(cx - 8, cy + 71, "y")
        txt(140, 123, "1", 11, o_col, "SansB")
        txt(180, 110, "sin", 9, t_col, "SansB")
        txt(148, 75, "cos", 9, t_col, "SansB")
        line(242, 23, 242, 153, l_col)
        for yy, s, fnt, col in [
            (135, "POINT P AT 60°", 10, t_col),
            (105, "x = cos 60° = 0.500", 14, n_col),
            (78, "y = sin 60° = 0.866", 14, n_col),
            (40, "Radius = 1 unit", 10, s_col),
        ]:
            txt(270, yy, s, fnt, col, "SerB" if fnt > 10 else "SansB", "left")
    elif key in ["wave", "phase"]:
        a, b = 43, 82
        for n in range(5):
            gx = a + 95 * n
            line(gx, 30, gx, 134, l_col, 0.65)
            txt(gx, 14, str(90 * n) + "°", 9, s_col)
        for j in [-1, 0, 1]:
            gy = b + 50 * j
            line(a, gy, 423, gy, s_col if not j else l_col, 0.8)
            txt(29, gy - 3, str(j), 9, s_col)
        for ph, col in ([(0, t_col), (90, o_col)] if key == "wave" else [(0, t_col), (45, o_col)]):
            path([(a + i * 380 / 360, b + 50 * sin(radians(i + ph))) for i in range(361)], col, 2)
        for lx, cap, col in [(58, "Sine", t_col), (236, "Cosine" if key == "wave" else "Sine shifted by 45°", o_col)]:
            line(lx, 155, lx + 22, 155, col, 2.5)
            txt(lx + 30, 151, cap, 10, col, "SansB", "left")
    elif key == "sensitivity":
        for i in range(27, 32):
            yy = 30 + 26 * (i - 27)
            line(52, yy, 433, yy, l_col, 0.7)
            txt(42, yy - 3, str(i), 9, s_col, "Sans", "right")
        txt(53, 153, "Calculated rise (m)", 10, n_col, "SansB", "left")
        for i in range(5):
            ang = 29 + i * 0.5
            bx = 82 + i * 79
            height = 50 * tan(radians(ang))
            by = 30 + (height - 27) * 26
            box(bx - 18, 30, 36, by - 30, o_col if i == 2 else t_col)
            box(bx - 16, by + 3.5, 32, 11.5, f_col)
            txt(bx, by + 6, f"{height:.2f}", 10, n_col, "SansB")
            txt(bx, 12, f"{ang:g}°", 10, s_col)
    elif key == "period":
        for n in range(5):
            gx = 39 + 95 * n
            line(gx, 31, gx, 132, l_col, 0.65)
            txt(gx, 14, str(n * 5) + " ms", 9, s_col)
        line(39, 81, 419, 81, s_col, 0.7)
        for i in (-1, 1):
            txt(32, 77 + 50 * i, str(i * 10), 9, s_col, "Sans", "right")
        path([(39 + i * 380 / 360, 81 + 50 * sin(radians(i))) for i in range(361)], t_col, 2)
        for i in range(5):
            px = 39 + 95 * i
            py = 81 + 50 * sin(i * pi / 2)
            dot(px, py, o_col, 3.5)
        txt(39, 151, "Voltage (V)", 10, n_col, "SansB", "left")
        txt(419, 151, "50 Hz / 20 ms per cycle", 10, t_col, "SansB", "right")
    elif key == "flow":
        if not items or not (3 <= len(items) <= 5):
            raise ValueError("Shorten the diagram labels and retry.")
        width = 436 / len(items)
        for i, s in enumerate(items):
            mid = 12 + width * (i + 0.5)
            if i < len(items) - 1:
                x2 = mid + width - 20
                line(mid + 19, 117, x2, 117, l_col, 1.6)
                path([(x2 - 6, 121), (x2, 117), (x2 - 6, 113)], t_col, 1.5)
            dot(mid, 117, t_col if i else n_col, 16)
            txt(mid, 113, str(i + 1), 11, "#ffffff", "SansB")
            words, label_size = fitted_lines(s, "SansB", 10.5, width - 9, 4)
            for j, z in enumerate(words):
                txt(mid, 79 - 14 * j, z, label_size, n_col, "SansB")
    elif key == "architecture":
        if isinstance(items, dict):
            blocks = items.get("blocks", [])
            header = items.get("title", "System Architecture")
            fb = items.get("feedback", "Closed-loop feedback & validation path")
        else:
            blocks = [(s, "") for s in (items or [])]
            header = "System Architecture"
            fb = "Closed-loop feedback & validation path"
        if not (3 <= len(blocks) <= 4):
            raise ValueError("Architecture diagram requires 3 to 4 stages.")
        h_str = str(header).strip()
        _, hs = fitted_lines(h_str, "SansB", 10.2, 415, 1, 7.6)
        txt(20, 156, h_str, hs, n_col, "SansB", "left")
        line(20, 148, 440, 148, l_col, 0.8)
        n = len(blocks)
        gap = 14
        bw = (420 - gap * (n - 1)) / n
        for i, entry in enumerate(blocks):
            title_s, sub_s = entry if isinstance(entry, (list, tuple)) and len(entry) >= 2 else (str(entry), "")
            bx = 20 + i * (bw + gap)
            by = 52
            bh = 82
            accent = o_col if i == len(blocks) - 1 else (n_col if i == 0 else t_col)
            box(bx, by, bw, bh, card_col, l_col, 0.9, r=5)
            box(bx, by + bh - 18, bw, 18, accent)
            txt(bx + bw / 2, by + bh - 12.5, f"STAGE {i + 1}", 7.8, "#FFFFFF", "SansB")
            ls, t_sz = fitted_lines(title_s, "SansB", 9.4, bw - 10, 2)
            for j, z in enumerate(ls):
                txt(bx + bw / 2, by + 50 - j * 11, z, t_sz, n_col, "SansB")
            if sub_s:
                sl, s_sz = fitted_lines(sub_s, "Sans", 7.8, bw - 10, 3)
                for j, z in enumerate(sl):
                    txt(bx + bw / 2, by + 26 - j * 9.2, z, s_sz, s_col, "Sans")
            if i < n - 1:
                ax1 = bx + bw + 2
                ax2 = bx + bw + gap - 2
                ay = by + bh / 2 - 5
                line(ax1, ay, ax2, ay, t_col, 1.6)
                path([(ax2 - 4.5, ay + 3.2), (ax2, ay), (ax2 - 4.5, ay - 3.2)], t_col, 1.4)
        rx1 = 20 + bw / 2
        rx2 = 20 + (n - 1) * (bw + gap) + bw / 2
        path([(rx2, 52), (rx2, 27), (rx1, 27), (rx1, 49)], s_col, 1.2)
        path([(rx1 - 3.5, 44.5), (rx1, 50), (rx1 + 3.5, 44.5)], s_col, 1.2)
        fb_str = str(fb).strip()
        _, fb_sz = fitted_lines(fb_str, "SansB", 8.4, min(240, rx2 - rx1 - 24), 1)
        fb_w = min(260, c.stringWidth(fb_str, "SansB", max(7.0, fb_sz)) + 16)
        box(230 - fb_w / 2, 20, fb_w, 14, f_col)
        txt(230, 24, fb_str, max(7.0, fb_sz), t_col, "SansB")
    elif key == "bar":
        title_s = items.get("title", "Performance Comparison") if isinstance(items, dict) else "Performance Comparison"
        bars = items.get("bars", []) if isinstance(items, dict) else []
        hi = items.get("highlight", len(bars) // 2) if isinstance(items, dict) else 0
        if not (3 <= len(bars) <= 6):
            raise ValueError("Bar chart requires 3 to 6 bars.")
        vals = [float(v) for _, v in bars]
        if not all(isfinite(v) and v >= 0 for v in vals):
            raise ValueError("Bar charts require finite, non-negative values.")
        lo = 0.0
        span = (max(vals) or 1.0) * 1.18
        t_str = str(title_s).strip()
        _, t_sz = fitted_lines(t_str, "SansB", 10, 380, 1)
        txt(52, 155, t_str, t_sz, n_col, "SansB", "left")
        for step_i in range(5):
            gv = lo + span * step_i / 4
            gy = 30 + 106 * step_i / 4
            line(52, gy, 436, gy, l_col, 0.7)
            lbl = f"{gv:.3g}"
            fitted_lines(lbl, "Sans", 8.5, 43, 1, 8.5)
            txt(45, gy - 3, lbl, 8.5, s_col, "Sans", "right")
        n = len(bars)
        slot = 376 / n
        bw = min(42, slot * 0.56)
        for i, (blabel, bval) in enumerate(bars):
            fv = float(bval)
            cx = 58 + slot * (i + 0.5)
            bh = fv / span * 106
            if bh:
                box(cx - bw / 2, 30, bw, bh, o_col if i == hi else t_col)
            vtxt = str(int(fv)) if fv.is_integer() else str(fv)
            _, value_size = fitted_lines(vtxt, "SansB", 9.5, slot - 8, 1)
            box(cx - slot / 2 + 2, 30 + bh + 3, slot - 4, 11.5, f_col)
            txt(cx, 30 + bh + 5.5, vtxt, value_size, n_col, "SansB")
            lbl_lines, lbl_sz = fitted_lines(blabel, "Sans", 8.4, slot - 6, 2)
            if len(lbl_lines) == 1:
                txt(cx, 13, lbl_lines[0], lbl_sz, s_col, "Sans")
            else:
                two_sz = min(8.0, lbl_sz)
                txt(cx, 17, lbl_lines[0], two_sz, s_col, "Sans")
                txt(cx, 7.5, lbl_lines[1], two_sz, s_col, "Sans")
    elif key == "compare":
        lt = items.get("leftTitle", "Approach A") if isinstance(items, dict) else "Approach A"
        rt = items.get("rightTitle", "Approach B") if isinstance(items, dict) else "Approach B"
        lp = (items.get("leftPoints", []) if isinstance(items, dict) else [])[:4]
        rp = (items.get("rightPoints", []) if isinstance(items, dict) else [])[:4]
        for px, pt, pts, col in [(18, lt, lp, t_col), (242, rt, rp, o_col)]:
            box(px, 16, 200, 144, card_col, l_col, 0.9, r=6)
            box(px, 137, 200, 23, col)
            pt_str = str(pt).strip()
            _, pt_sz = fitted_lines(pt_str, "SansB", 9.6, 186, 1, 7.4)
            txt(px + 100, 144.5, pt_str, max(7.4, pt_sz), "#FFFFFF", "SansB")
            yy = 119
            for pt_s in pts:
                dot(px + 12, yy + 3, col, 2.6)
                ls, p_sz = fitted_lines(pt_s, "Sans", 8.6, 172, 2)
                for k_l, z in enumerate(ls):
                    txt(px + 21, yy - k_l * 10.0, z, p_sz, n_col, "Sans", "left")
                yy -= 27.5
        box(219, 78, 22, 18, f_col)
        txt(230, 84, "vs", 10, s_col, "SerB")
    else:
        raise ValueError("Unknown figure")
    c.restoreState()
