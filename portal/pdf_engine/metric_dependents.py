"""Carry a corrected analysis metric into the plan text that depends on it."""

import copy
import re

from . import duty_model

_NUM = re.compile(r"(?<![\w.,−])(?<![\s(=]-)(?<!^-)(\d+(?:\.\d+)?)(\s?%)?(?![\w]|\.\d|,\d)")
_LABELLED = re.compile(r"\b(?:section|chapter|clause|figure|fig\.|table|equation|eq\.|version|python|java|"
                       r"release|appendix|article|rule|step|objective|phase|sdg|goal|iso|ieee)\s*$", re.I)
_SENTENCE = re.compile(r"((?<=[.!?;])\s+)")
_FIELDS = ("researchQuestion", "objectives", "method", "limitations")
_VAGUE = {"value", "values", "total", "overall", "effective", "average", "mean", "expected", "estimated",
          "computed", "calculated", "resulting", "final", "number", "amount", "level", "rate", "ratio", "share",
          "fraction", "percent", "percentage", "the", "of", "per", "and", "for", "in", "system", "model"}
_FAMILY = re.compile(r"\b(?:(?:effective|overall|system|service|end-to-end)\s+)*(?:availability|uptime)\b", re.I)


def _solve(spec):
    from .assertion_repair import solved_chain
    if not isinstance(spec, dict):
        return None
    return solved_chain(dict(spec, type=spec.get("type") or "chain"))


def _pairs(old, new):
    """(old step, new step) for steps that kept their symbol or their place."""
    by = {s["symbol"]: s for s in new["steps"]}
    before = {s["symbol"] for s in old["steps"]}
    out = []
    for i, s in enumerate(old["steps"]):
        t = by.get(s["symbol"])
        if t is None and len(old["steps"]) == len(new["steps"]) and new["steps"][i]["symbol"] not in before:
            t = new["steps"][i]
        if t is not None:
            out.append((s, t))
    return out


def _lower(label):
    return label[:1].lower() + label[1:] if label[1:2].islower() else label


def _cased(new, like):
    return (new[:1].upper() + new[1:]) if like[:1].isupper() else _lower(new)


def _words(text):
    return {w[:5] for w in re.findall(r"[a-z]{3,}", str(text).casefold())
            if w not in _VAGUE}


def _names(*rows):
    """(distinctive words, symbols) by which a sentence may refer to a metric."""
    words, symbols = set(), set()
    for r in rows:
        label = str(r.get("label") or r.get("meaning") or "")
        words |= _words(label) or {w[:5] for w in re.findall(r"[a-z]{3,}", label.casefold())}
        symbols.add(str(r.get("symbol") or ""))
    return words, symbols - {""}


def _refers(text, names):
    words, symbols = names
    seen = _words(text) | {w[:5] for w in re.findall(r"[a-z]{3,}", text.casefold())}
    return bool(words & seen) or any(
        re.search(rf"(?<![\w.]){re.escape(s)}\s*(?:=|≈|is\b|of\b|equals\b)|`{re.escape(s)}`", text)
        or (len(s) > 2 and re.search(rf"\b{re.escape(s)}\b", text)) for s in symbols)


class _Change:
    def __init__(self, old, new):
        self.labels, self.values, self.family = [], [], None
        keep = [r["value"] for r in new["inputs"]] + [s["value"] for s in new["steps"]]
        self.keep = keep
        for s, t in _pairs(old, new):
            a, b = str(s["label"]).strip(), str(t["label"]).strip()
            if a.casefold() != b.casefold() and len(a.split()) >= 2:
                self.labels.append((a, b))
                if _FAMILY.search(a) and not _FAMILY.search(b):
                    self.family = b
            if s["unit"] == t["unit"] and abs(s["value"] - t["value"]) > 1e-9 * max(abs(s["value"]), 1e-300):
                self.values.append((s["value"], t["value"], s["unit"] in ("1", ""), _names(s, t)))
        olds = {r["symbol"]: r for r in old["inputs"]}
        for r in new["inputs"]:
            o = olds.get(r["symbol"])
            if o and o["unit"] == r["unit"] and o["value"] != r["value"]:
                self.values.append((o["value"], r["value"], False, _names(o, r)))

    def __bool__(self):
        return bool(self.labels or self.values)

    def _number(self, m):
        text, pct = m[1], m[2]
        if "." not in text or _LABELLED.search(m.string[:m.start()]):
            return m[0]  # Whole numbers are too common to attribute safely.
        shown, digits = float(text), len(text.split(".")[1])
        half = 0.5 * 10 ** -digits + 1e-12
        if any(abs(shown - v) <= half or (pct and abs(shown - 100 * v) <= half) for v in self.keep):
            return m[0]
        for old, new, share, names in self.values:
            if not _refers(m.string, names):
                continue
            if pct and share and abs(shown - 100 * old) <= half:
                return f"{100 * new:.{digits}f}{pct}"
            if pct and share and 0 < abs(old) <= 1:
                continue  # 0.25% is not a share of 0.25.
            if abs(shown - old) <= half:
                return f"{new:.{digits}f}{pct or ''}"
        return m[0]

    def _sentence(self, text):
        """Rewrite stale values, unless that would contradict a change the sentence states."""
        moved = _NUM.sub(self._number, text)
        if moved != text:
            from .consistency_guards import change_issue

            if change_issue(moved) and not change_issue(text):
                return text
        return moved

    def apply(self, text, family=False):
        if not isinstance(text, str):
            return text
        text = "".join(self._sentence(s) for s in _SENTENCE.split(text))
        for a, b in self.labels:
            text = re.sub(r"(?<!\w)" + re.escape(a) + r"(?!\w)", lambda m, b=b: _cased(b, m[0]), text, flags=re.I)
        if family and self.family:
            text = _FAMILY.sub(lambda m: _cased(self.family, m[0]), text)
        return text


def _each(value, fn):
    if isinstance(value, list):
        return [fn(v) for v in value]
    return fn(value)


def update(answer, previous):
    """The planning answer with text that depended on `previous` moved to the answer's analysis."""
    if not isinstance(answer, dict) or not previous or answer.get("analysis") == previous:
        return answer
    old, new = _solve(previous), _solve(answer.get("analysis"))
    if not old or not new:
        return answer
    change = _Change(old, new)
    if not change:
        return answer
    # Only a correction of a mislabelled quality metric renames that metric throughout the plan.
    corrected = bool(change.family) and bool(duty_model.quality_issue(duty_model.find(old)))
    out = copy.deepcopy(answer)
    fn = lambda v: change.apply(v, corrected)
    for field in _FIELDS:
        if field in out:
            out[field] = _each(out[field], fn)
    for row in out.get("sections") or []:
        if isinstance(row, dict):
            for field in ("objective", "example"):
                if field in row:
                    row[field] = fn(row[field])
    spec = out["analysis"]
    if isinstance(spec.get("assumptions"), str):
        spec["assumptions"] = fn(spec["assumptions"])
        if len(spec["assumptions"]) > 420:
            spec["assumptions"] = answer["analysis"]["assumptions"]
    for check in spec.get("checks") or [] if isinstance(spec.get("checks"), list) else []:
        if isinstance(check, dict) and isinstance(check.get("label"), str):
            check["label"] = fn(check["label"])[:100]
    return out
