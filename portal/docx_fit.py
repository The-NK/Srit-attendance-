"""Choose per-page spacing so each Word page holds what the matching PDF page holds.

The Word export starts every planned page on a new sheet. Fixed spacing lets dense pages spill
onto an extra sheet, so this module estimates each page's height and picks the loosest setting
that fits. Pages that already fit keep the default layout. Floors follow the PDF renderer:
11 pt prose at 1.25 leading, and 9.5 pt for contents and index rows.
"""
import functools
import math
from collections import namedtuple

from reportlab.pdfbase.pdfmetrics import stringWidth

WIDTH = 166 / 25.4 * 72
HEIGHT = 255 / 25.4 * 72
BUDGET = HEIGHT - 22  # allowance for differences between Word processors
CELL_PAD = 10.8
MAX_FIGURE = 115 / 25.4 * 72

# lead=None keeps the document default. Sizes and distances are in points.
Body = namedtuple("Body", "size lead gap h1 h2 pad")
BODY = (
    Body(11.5, None, 7, 24, 10, 2),
    Body(11.5, 15.0, 5, 10, 7, 1.5),
    Body(11.5, 14.5, 4, 6, 5, 1),
    Body(11, 14.2, 4, 6, 5, 1),
    Body(11, 13.75, 3, 4, 4, 0.5),
)
Index = namedtuple("Index", "size lead pad h1 h2")
INDEX = (Index(10.5, None, 2, 24, 10),) + tuple(
    Index(size, round(size * 1.2, 1), pad, 6, 5)
    for size, pad in ((10.5, 1.5), (10.5, 1), (10.5, 0.5), (10, 0.5), (10, 0.25), (9.5, 0.25), (9.5, 0)))


@functools.lru_cache(maxsize=20000)
def _em(word, font):
    return stringWidth(word, font, 10) / 10


class Measure:
    def __init__(self, font):
        calibri = font == "Calibri"
        self.fonts = ("Sans", "SansB") if calibri else ("Ser", "SerB")
        self.scale = 0.9 if calibri else 1.0  # Calibri is narrower than the bundled sans face
        self.single = 1.22 if calibri else 1.15

    def _width(self, word, bold):
        return _em(word, self.fonts[bold]) * self.scale

    def lines(self, text, size, width=WIDTH, bold=False):
        total = 0
        space = self._width(" ", bold) * size
        for part in str(text).split("\n"):
            used, count = 0.0, 1
            for word in part.split():
                w = self._width(word, bold) * size
                if used and used + space + w > width:
                    count, used = count + 1, 0.0
                if w > width:
                    extra = math.floor(w / width)
                    count, w = count + extra, w - extra * width
                used += (space if used else 0) + w
            total += count
        return total

    def table(self, rows, widths, lead, pad, size=10.5, fields=False):
        parts = widths or [1 / len(rows[0])] * len(rows[0])
        total = 3.5
        for i, row in enumerate(rows):
            n = max(self.lines(v, size, WIDTH * f - CELL_PAD, (j == 0) if fields else i == 0)
                    for j, (v, f) in enumerate(zip(row, parts)))
            total += n * lead + 2 * pad + 0.5
        return total

    def heading(self, text, level, before, fitted):
        size = 18 if level == 1 else 13.5
        lead = size * 1.2 if fitted else size * self.single * 1.12
        return before + (2 if fitted else 0) + self.lines(text, size, bold=True) * lead

    def body(self, blocks, fit, kind, figure):
        fitted = fit.lead is not None
        lead = fit.lead or fit.size * self.single * 1.12
        cell = 12.6 if fitted else 10.5 * self.single
        cap = 12.6 if fitted else 10.5 * self.single
        total = 0.0
        for b in blocks:
            t = b[0]
            if t == "h":
                total += self.heading(b[1], 2, fit.h2, fitted)
            elif t == "p":
                total += self.lines(b[1], fit.size) * lead + fit.gap
            elif t == "ref":
                text = " ".join(str(x) for x in b[1:4])
                total += self.lines(text, fit.size, WIDTH - 23) * lead + fit.gap
            elif t == "eq":
                total += (34 if "/" in str(b[1]) else 20) * max(1, math.ceil(len(str(b[1])) / 80)) + fit.gap
            elif t == "code":
                if len(b) > 2 and b[2]:
                    total += self.lines(b[2], 9.5, bold=True) * 9.5 * self.single * 1.12 + 2
                total += sum(max(1, math.ceil(len(x) * 5.23 / WIDTH)) for x in str(b[1]).split("\n")) * 11.2 + fit.gap
            elif t == "table":
                title = str(b[3]).strip() if len(b) > 3 and b[3] else ""
                if kind == "mini" or title:
                    total += self.lines("Table 00. " + (title or " / ".join(map(str, b[1][0]))), 10.5, bold=True) * cap + fit.gap
                total += self.table(b[1], b[2] if len(b) > 2 else None, cell, fit.pad)
            elif t == "fig":
                total += figure(b[1], b[3] if len(b) > 3 else None) + fit.gap + (0 if fitted else 3)
                total += self.lines("Figure 00. " + str(b[2]), 10.5, bold=True) * cap + fit.gap
            elif t == "photo_slot":
                total += lead + fit.gap + cell + 2 * fit.pad + 4
        return total

    def fit_body(self, blocks, kind, figure, heads=(), chapter=False, fields=None):
        """Loosest setting under which one planned page fits."""
        for fit in BODY:
            fitted = fit.lead is not None
            total = sum(self.heading(h, 1, fit.h1, fitted) for h in heads)
            if chapter:
                total += (12.5 + fit.gap) if fitted else 10 * self.single * 1.12 + 7
            if fields:
                total += self.table(fields, [0.397, 0.603], 12.6 if fitted else 10.5 * self.single, fit.pad, fields=True)
            total += self.body(blocks, fit, kind, figure)
            if total <= BUDGET:
                return fit
        return BODY[-1]

    def fit_index(self, title, groups):
        """groups: (subheading or None, rows, widths)."""
        for fit in INDEX:
            fitted = fit.lead is not None
            total = self.heading(title, 1, fit.h1, fitted) if title else 0
            for sub, rows, widths in groups:
                if sub:
                    total += self.heading(sub, 2, fit.h2, fitted)
                total += self.table(rows, widths, fit.lead or 10.5 * self.single, fit.pad, fit.size)
            if total <= BUDGET:
                return fit
        return INDEX[-1]
