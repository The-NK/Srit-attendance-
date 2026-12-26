"""Evidence checks for generated reports. Generated pages cannot supply their own evidence."""
import math
import re
from decimal import Decimal

from portal.pdf_engine.quality_gate import normalize_math_and_prose, strip_citations

_NUMBER = r"(?<![\w.])[-+−]?\d+(?:,\d{3})*(?:\.\d+)?(?!\d|\.\d)"
_UNIT = r"%|percent(?:age points?)?\b|(?:[kmµnu]?s|sec(?:onds?)?|minutes?|hours?|milliseconds?|[kmg]?hz|[km]?w[h]?|[mgk]?b(?:ps)?|[kmc]?m|kg|volts?|[km]?v|db|fps|x|times|tps|qps|requests?/s|transactions?/s|ops/s|rows/s|epochs?|iterations?|cycles?|points?|units?|tasks?)\b|/s\b"
_METRIC = re.compile(rf"({_NUMBER})\s*({_UNIT})", re.I)
_SCORE = re.compile(
    rf"\b(?:scores?|accuracy|latency|throughput|speedup|efficiency|recall|precision|gain|"
    rf"improvement|reduction|savings|[a-z]+ rate|achieved|reached|increased|decreased|"
    rf"improved|reduced|dropped)\s*(?:of|by|to|from|is|was|=|:)?\s*({_NUMBER})", re.I
)
_VALUE = re.compile(_NUMBER)
_FORMULA = re.compile(r"\b[A-Za-zα-ωΑ-Ω]\w*(?:\([^()]*\))?\s*=\s*(?:\d+\.\d+|[^\s.!?;])+(?:\s+(?!(?:with|and|for|where|when|in|to|as|is)\b)(?:\d+\.\d+|[^\s.!?;])+)*")
_CLAIM = re.compile(r"\b(?:performance|throughput|efficiency|accuracy|latency|benchmark|score|speedup|gain|reduction|metric|delay|savings)\b", re.I)


def _number(token):
    return Decimal(token.replace(",", "").replace("−", "-"))


def numbers(text):
    return {_number(m[0]) for m in _VALUE.finditer(strip_citations(text))}


def quantities(text):
    return {(_number(m[1]), "%" if m[2].lower().startswith("percent") else m[2].lower())
            for m in _METRIC.finditer(strip_citations(text))}


def formula_key(text):
    return re.sub(r"\s+", "", normalize_math_and_prose(text, equation=True))


class Evidence:
    def __init__(self, text):
        self.text = strip_citations(text)
        self.values = numbers(self.text)
        self.units = quantities(self.text)
        self.formulas = formula_key(self.text)
        self.allow_equations = "=" in self.text
        self.allow_chart = len(self.values) >= 3

    def supports_equation(self, text):
        key = formula_key(text)
        if not key or "=" not in key:
            return False
        # Match a complete numeric result, not a prefix of a larger value.
        return bool(re.search(re.escape(key) + r"(?!\d|\.\d)", self.formulas))

    def supports_bar(self, label, value):
        # Do not repurpose an unrelated number such as a year or citation.
        # The first quantity following this label must match the bar.
        for match in re.finditer(r"(?<!\w)" + re.escape(label) + r"(?!\w)", self.text, re.I):
            tail = self.text[match.end():match.end() + 48]
            measurement = _VALUE.search(tail)
            if measurement and _number(measurement[0]) == value:
                return True
        return False

    def check(self, text, *, numeric=False):
        text = strip_citations(str(text))
        missing = quantities(text) - self.units
        values = {_number(m[1]) for m in _SCORE.finditer(text)}
        if numeric:
            values |= numbers(text)
        if missing or values - self.values:
            item = f"{min(missing)[0]} {min(missing)[1]}" if missing else str(min(values - self.values))
            raise ValueError(f"Unsupported result or measurement ({item}). Supply the value and unit in the notes or use qualitative analysis.")
        for formula in _FORMULA.findall(text):
            if not self.supports_equation(formula):
                raise ValueError(f"Unverified formula ({formula[:48]}). Use a relationship documented in the supplied material.")

    def check_table(self, table):
        rows = table[1]
        title = table[3] if len(table) > 3 else ""
        self.check(title)
        for row in rows:
            for header, value in zip(rows[0], row):
                self.check(value, numeric=bool(_CLAIM.search(header + " " + title)) or bool(_VALUE.fullmatch(value)))

    def check_blocks(self, blocks):
        for block in blocks:
            if block[0] in ("p", "h"):
                self.check(block[1])
            elif block[0] == "eq" and not self.supports_equation(block[1]):
                raise ValueError("Unverified display equation. Check the source material.")
            elif block[0] == "table":
                self.check_table(block)
            elif block[0] == "fig":
                self.check(block[2])
                payload = block[3] if len(block) > 3 else None
                if isinstance(payload, dict):
                    for key, value in payload.items():
                        if key not in ("bars", "highlight"):
                            self.check(str(value))
                elif payload:
                    self.check(str(payload))


def grounded_chart(figure, blocks, evidence=None):
    """Keep only traceable nonnegative values, preserving the selected bar's identity."""
    if figure[:2] not in (("fig", "bar"), ["fig", "bar"]):
        return figure
    data = figure[3]
    prose = " ".join(b[1] for b in blocks if b[0] == "p")
    supported = numbers(prose)
    if evidence is not None:
        supported &= evidence.values
    bars = []
    highlight = None
    for i, (label, value) in enumerate(data["bars"]):
        if not math.isfinite(value) or value < 0 or Decimal(str(value)) not in supported:
            continue
        if evidence is not None and not evidence.supports_bar(label, Decimal(str(value))):
            continue
        if i == data.get("highlight"):
            highlight = len(bars)
        bars.append([label, value])
    if len(bars) < 3:
        return None
    return ("fig", "bar", figure[2], {**data, "bars": bars, "highlight": highlight})
