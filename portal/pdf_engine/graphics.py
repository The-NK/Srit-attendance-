"""Native vector artwork in points, with one coordinate system per figure."""
from math import cos, pi, radians, sin, tan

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
        n_col, t_col, o_col, l_col, s_col, f_col = (
            "#28201F",
            "#285346",
            "#922B26",
            "#D8D0C2",
            "#524A41",
            "#FAF8F3",
        )
    else:
        n_col, t_col, o_col, l_col, s_col, f_col = MODERN
    c.saveState()
    c.translate(x, y)
    c.scale(w / 460, h / 176)

    def line(a, b, u, v, col=n_col, sz=1):
        c.setStrokeColor(HexColor(col))
        c.setLineWidth(sz)
        c.line(a, b, u, v)

    def box(bx, by, bw, bh, col):
        c.setFillColor(HexColor(col))
        c.rect(bx, by, bw, bh, stroke=0, fill=1)

    def txt(tx, ty, s, size=10, col=n_col, font="Sans", align="center"):
        c.setFont(font, size)
        c.setFillColor(HexColor(col))
        getattr(
            c,
            {"center": "drawCentredString", "left": "drawString", "right": "drawRightString"}[align],
        )(tx, ty, s)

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
        for yy, s, f, col in [
            (135, "POINT P AT 60°", 10, t_col),
            (105, "x = cos 60° = 0.500", 14, n_col),
            (78, "y = sin 60° = 0.866", 14, n_col),
            (40, "Radius = 1 unit", 10, s_col),
        ]:
            txt(270, yy, s, f, col, "SerB" if f > 10 else "SansB", "left")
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
        for lx, cap, col in [
            (58, "Sine", t_col),
            (236, "Cosine" if key == "wave" else "Sine shifted by 45°", o_col),
        ]:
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
            dx = 39 + 95 * i
            dy = 81 + 50 * sin(i * pi / 2)
            dot(dx, dy, o_col, 3.5)
        txt(39, 151, "Voltage (V)", 10, n_col, "SansB", "left")
        txt(419, 151, "50 Hz / 20 ms per cycle", 10, t_col, "SansB", "right")
    elif key == "flow":
        assert items and 3 <= len(items) <= 5
        width = 436 / len(items)
        for i, s in enumerate(items):
            mid = 12 + width * (i + 0.5)
            if i < len(items) - 1:
                x2 = mid + width - 20
                line(mid + 19, 117, x2, 117, l_col, 1.6)
                path([(x2 - 6, 121), (x2, 117), (x2 - 6, 113)], t_col, 1.5)
            dot(mid, 117, t_col if i else n_col, 16)
            txt(mid, 113, str(i + 1), 11, "#ffffff", "SansB")
            words = simpleSplit(s, "SansB", 10.5, width - 9)
            if len(words) > 4 or any(c.stringWidth(z, "SansB", 10.5) > width - 4 for z in words):
                raise ValueError("Shorten the diagram labels and retry.")
            for j, z in enumerate(words):
                txt(mid, 79 - 14 * j, z, 10.5, n_col, "SansB")
    else:
        raise ValueError("Unknown figure")
    c.restoreState()
