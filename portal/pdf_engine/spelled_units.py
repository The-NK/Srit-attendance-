"""Verified quantities restated in units the shared provenance pattern does not read.

"95 cubic metres" and "90 L" pass provenance.verify_claims, whose unit pattern is shared with
generation and repair. This module reads such spellings locally and compares them with the
verified analysis only where the sentence names one of its quantities.
"""

import math
import re
from functools import lru_cache

# dimension, factor to the base unit, canonical symbol
_UNITS = {}


def _add(dim, factor, symbol, *names):
    for n in (symbol, *names):
        _UNITS[n] = (dim, factor, symbol)


def _word(stem):
    stems = [stem] if "metre" not in stem and "litre" not in stem else [stem, stem.replace("tre", "ter")]
    return [w for s in stems for w in (s, s + "s")]


for _p, _pre, _f in (("n", "nano", 1e-9), ("µ", "micro", 1e-6), ("m", "milli", 1e-3), ("c", "centi", 1e-2),
                     ("", "", 1.0), ("k", "kilo", 1e3)):
    _add("length", _f, _p + "m", *_word(_pre + "metre"))
    if _p not in ("n", "µ"):
        for _k, _adj, _sup in ((2, "square", "²"), (3, "cubic", "³")):
            _s = f"{_p}m^{_k}"
            _add("area" if _k == 2 else "volume", _f ** _k, _s, f"{_p}m{_sup}", f"{_p}m{_k}",
                 *[f"{_adj} {w}" for w in _word(_pre + "metre")],
                 *[f"{'sq' if _k == 2 else 'cu'}{dot} {w}" for dot in ("", ".") for w in (_p + "m", "mtr", "mtrs")
                   if not _p or w != "mtr" and w != "mtrs"])
for _p, _pre, _f in (("µ", "micro", 1e-9), ("m", "milli", 1e-6), ("", "", 1e-3), ("k", "kilo", 1.0)):
    _add("mass", _f, _p + "g", *_word(_pre + "gram"), *_word(_pre + "gramme"))
_add("mass", 1e-3, "g", "gm", "gms")
_add("mass", 1.0, "kg", "kgs", "kilo", "kilos")
_add("mass", 1000.0, "t", "tonne", "tonnes", "metric ton", "metric tons", "metric tonne", "metric tonnes")
for _p, _pre, _f in (("m", "milli", 1e-6), ("", "", 1e-3), ("k", "kilo", 1.0)):
    _add("volume", _f, _p + "L", _p + "l", *_word(_pre + "litre"))
_add("volume", 1e-3, "L", "ltr", "ltrs")
_add("area", 1e4, "ha", *_word("hectare"))
_add("time", 1e-3, "ms", *_word("millisecond"))
_add("time", 1.0, "s", "sec", "secs", *_word("second"))
_add("time", 60.0, "min", "mins", *_word("minute"))
_add("time", 3600.0, "h", "hr", "hrs", *_word("hour"))
for _base, _dim, _name, _prefixes in (
        ("W", "power", "watt", (("", "", 1), ("k", "kilo", 1e3), ("M", "mega", 1e6), ("m", "milli", 1e-3))),
        ("J", "energy", "joule", (("", "", 1), ("k", "kilo", 1e3), ("M", "mega", 1e6), ("G", "giga", 1e9))),
        ("N", "force", "newton", (("", "", 1), ("k", "kilo", 1e3), ("M", "mega", 1e6))),
        ("Pa", "pressure", "pascal", (("", "", 1), ("k", "kilo", 1e3), ("M", "mega", 1e6), ("G", "giga", 1e9))),
        ("V", "voltage", "volt", (("", "", 1), ("k", "kilo", 1e3), ("m", "milli", 1e-3))),
        ("Hz", "frequency", "hertz", (("", "", 1), ("k", "kilo", 1e3), ("M", "mega", 1e6)))):
    for _p, _pre, _f in _prefixes:
        _add(_dim, float(_f), _p + _base, *[w for w in _word(_pre + _name) if w != "hertzs"])
for _p, _pre, _f in (("", "", 3600.0), ("k", "kilo", 3.6e6), ("M", "mega", 3.6e9)):
    _add("energy", _f, _p + "Wh", *[f"{_pre}watt{sep}{w}" for sep in ("-", " ", "") for w in ("hour", "hours", "hr", "hrs")])

_LOWER = {k.casefold(): v for k, v in _UNITS.items() if len(k) > 3 and k.islower() or " " in k or "." in k}
_ALT = "|".join(re.escape(k) for k in sorted(_UNITS, key=len, reverse=True))
_NUM = r"(?<![\w.,/^×*-])(?P<n>\d{1,3}(?:,\d{2,3})+(?:\.\d+)?|\d+(?:\.\d+)?)"
_QTY = re.compile(_NUM + r"(?P<gap>\s?|-)" + rf"(?P<u>{_ALT})(?![\w²³^/·⋅*]|\s*(?:/|\bper\b|squared|cubed|square\b|"
                  r"cubic\b|hour\b|hours\b|second\b|seconds\b|metres?\b|meters?\b|kelvin\b)|-[A-Za-z]|"
                  r"\s*(?:sq|cu|cube|force|bytes?|bits?|samples|instructions)\b|"
                  r"\s+(?:s|sec|min|h|hr|d|day|yr|m|kg|cm|km|K)\s*(?:\^|\*\*)?\s*[-−–]\s*\d|"
                  r"\s*[x×]\s*\d)", re.I)
_MONEY = re.compile(r"(?:[$€£₹]|\bRs\.?|\bINR|\bUSD|\bINR\s)\s*$|\b(?:salary|ctc|package|budget|cost|price|income|"
                    r"revenue|lakh|crore|rupees?|loan|turnover|funding|investment)\b", re.I)
# "L" also abbreviates lakh. These words, anywhere in the sentence, make that reading plausible.
_LAKH = re.compile(
    r"[$€£₹]|\b(?:rs|inr|usd|rupees?|lakhs?|lacs?|crores?|p\.a|salar\w*|ctc|packages?|budget\w*|cost\w*|pric\w*|"
    r"incomes?|revenues?|loans?|turnover|fund\w*|invest\w*|expenditures?|expens\w*|spend\w*|spent|outlays?|"
    r"grants?|profits?|capital|capex|opex|emi|fees?|stipends?|deposits?|penalt\w*|valu(?:ed|ation)|worth|"
    r"premiums?|subsid\w*|compensation|incentives?|wages?|payroll|bills?|tariffs?|donations?|tax\w*|debts?|"
    r"equity|liabilit\w*|sales|sold|bought|purchas\w*|insured|quoted|financ\w*|monetary|earnings?|paid|pays?|"
    r"payments?|payback|npv|maintenance|installation|construction|population|audience|viewership|attendance|"
    r"enrol\w*|ridership|workforce|footfall|downloads|subscribers|voters|beneficiaries|passengers|customers|"
    r"employees|users|students|patients|jobs)\b", re.I)
_LAKH_OF = re.compile(r"\s*(?:units?|litres?|liters?|ltrs?|gallons?|kwh|mwh|tonnes?|tons?|kg|people|persons|"
                      r"households|homes|vehicles|hectares?|acres?|cubic|square|metric|users|customers|"
                      r"passengers|visitors|students|jobs|trees|bags|pieces|vehicles)\b", re.I)
_PER = re.compile(r"^\s*(?:a|an|each|every)\s+(?:second|minute|hour|day|week|month|year|person|capita|household|"
                  r"hectare|square|cubic|metre|meter|kilogram|sec|min|hr|night|cycle|shift|head|family|trip|"
                  r"home|house|unit|student|capita|batch|run|season|decade|acre)\b"
                  r"|^\s*(?:daily|hourly|monthly|weekly|annually|yearly|nightly|quarterly|apiece)\b", re.I)


def _unit(text):
    text = " ".join(str(text).split())
    return _UNITS.get(text) or _LOWER.get(text.casefold())


def _covered(raw, unit):
    """Whether provenance reads this spelling in full."""
    from . import provenance
    text = f"{raw} {unit}"
    return any(m.group(0) == text for rx in (provenance._EXTENDED_QUANTITY, provenance.QUANTITY)
               for m in rx.finditer(text))


def quantities(text, uncovered=True):
    """[(start, end, raw number, value, (dimension, factor, symbol))]"""
    text, out = str(text or ""), []
    for m in _QTY.finditer(text):
        raw, u = m["n"], m["u"]
        unit = _unit(u)
        if not unit or _PER.match(text[m.end():]):
            continue
        if u in ("L", "l"):
            # "12 L" may be lakhs, "2L" a label.
            if u == "l" or not m["gap"] or m["gap"] == "-" or _MONEY.search(text[max(0, m.start() - 60):m.start()]) \
                    or _LAKH.search(text) or _LAKH_OF.match(text[m.end():]):
                continue
        if m["gap"] == "-" and re.match(r"\s+[A-Za-z]", text[m.end():]):
            continue  # "200-litre drums" sizes a component.
        if u in ("t", "g", "h", "N", "s") and not m["gap"].isspace():
            continue
        if re.search(r"(?:[×x*]\s*10\s*\^?|\d\s*(?:[-–]|to|and|or)\s*|between\s+)$", text[:m.start()]):
            continue
        if uncovered and _covered(raw, u):
            continue
        out.append((m.start(), m.end(), raw, float(raw.replace(",", "")), unit))
    return out


_STOP = set("the of in for and per at on to a an total value assumed given initial final calculated computed "
            "estimated required annual daily".split())


def _words(text):
    return [w[:6] for w in re.findall(r"[a-z]{3,}", str(text).casefold()) if w not in _STOP]


def _rows(analysis):
    if not isinstance(analysis, dict) or analysis.get("type") != "chain":
        return []
    rows = []
    for r in list(analysis.get("inputs") or []) + list(analysis.get("steps") or []):
        if not isinstance(r, dict) or not isinstance(r.get("value"), (int, float)):
            continue
        unit = _unit(r.get("unit") or "")
        label = str(r.get("label") or r.get("meaning") or r.get("symbol") or "")
        rows.append(dict(label=label, symbol=str(r.get("symbol") or ""), value=abs(float(r["value"])), unit=unit,
                         raw_unit=str(r.get("unit") or "")))
    by = {r["symbol"]: r for r in rows}
    for s in analysis.get("sensitivity") or []:
        if isinstance(s, dict) and isinstance(s.get("value"), (int, float)) and s.get("output") in by:
            rows.append(dict(by[s["output"]], value=abs(float(s["value"])), label="", varied=True))
    return rows


def _slack(raw, value):
    digits = raw.replace(",", "")
    if "." in digits:
        return 0.5 * 10 ** -len(digits.split(".")[1]) + 1e-9 * value
    return 0.5 + 1e-9 * value


def _agrees(raw, value, unit, row):
    if not row["unit"] or row["unit"][0] != unit[0]:
        return False
    target = row["value"] * row["unit"][1] / unit[1]
    digits = raw.replace(",", "")
    zeros = len(digits) - len(digits.rstrip("0")) if "." not in digits and value >= 100 else 0
    rounded = min(0.5 * 10 ** zeros, 0.05 * target) if zeros else 0  # "1200 kilograms" for 1234 kg.
    return abs(value - target) <= max(_slack(raw, value), rounded, 5e-3 * target if target >= 1 else 0)


_ASIDE = re.compile(r"\b(?:if|suppose|supposing|assum\w* that|instead|rather than|for example|for instance|e\.g|"
                    r"such as|typically|typical|usually|generally|commonly|often|range\w*|between|up to|"
                    r"more than|less than|greater than|fewer than|at least|at most|exceed\w*|above|below|"
                    r"increase\w*|decrease\w*|reduc\w*|rais\w*|lower\w*|drop\w*|"
                    r"difference|differ\w*|by|than|each|every|additional|extra|another|remaining|remainder|"
                    r"half|twice|double|times|would|could|might|should|must|not|no|never|standard\w*|"
                    r"code|limit\w*|threshold|minimum|maximum|sensitivity|scenario\w*|alternativ\w*|"
                    r"compar\w*|whereas|while|but|from|about|around|approximately|roughly|nearly|almost|"
                    r"some|order of|constant|equals? one|equivalent|convert\w*|conversion|defin\w*)\b|[=×÷]", re.I)
_HYPOTHETICAL = re.compile(r"\b(?:if|suppose|supposing|for example|for instance|e\.g|sensitivity|scenario\w*|"
                           r"instead|rather than|would|hypothetic\w*|var(?:y|ies|ied|ying)|doubl\w*|halv\w*)\b", re.I)
_LINK = re.compile(r"^[^,;:()]{0,40}?\b(?:is|was|of|at|equals?|reaches|reached|comes to|came to|amounts? to|"
                   r"amounted to|totals?|totall?ed|works out (?:to|at)|stands at|stood at|gives|gave|yields|"
                   r"yielded|as|to be|being)\s*(?:(?:about|a|an|the|exactly)\s+)?$", re.I)
_CITE = re.compile(r"\[\d+(?:\s*,\s*\d+)*\]")
_PERIODS = {"hourly": "h", "daily": "d", "weekly": "w", "monthly": "m", "quarterly": "q", "seasonal": "s",
            "annual": "y", "yearly": "y", "lifetime": "l", "cumulative": "c"}
_PERIOD = re.compile(r"\b(" + "|".join(_PERIODS) + r")\b|\bper[- ](hour|day|week|month|year|annum|season)\b", re.I)
_PER_WORD = {"hour": "h", "day": "d", "week": "w", "month": "m", "year": "y", "annum": "y", "season": "s"}
# Words that make the figure a part, a variant or another instance of the named quantity.
_VARIANT = re.compile(
    r"\b(?:per[- ](?:capita|person|head|household|home|unit)|combined|aggregate\w*|surplus|excess|shortfall|"
    r"deficit|short|shy|upwards|north|south|fraction|quarter|third|fifth|tenth|percent|usable|unused|lost|"
    r"loss(?:es)?|wasted|overflow|error|uncertainty|margin|target|gain|change|variation|sum|product|"
    r"allowable|permissible|permitted|rated|burst|peak|average|mean|inlet|outlet|upstream|downstream|"
    r"atmospheric|ambient|previous\w*|originally|initially|historically|formerly|last|within|inside|outside|"
    r"under|without|before|after|during|when|whenever|provided|unless|assuming|given (?:a|an|the)|using|over|across|"
    r"throughout|as long as|as well as|such that|consists?|made (?:up )?of|built of|composed|comprises?|includes?|excludes?|"
    r"meets?|covers?|satisf\w*|surpass\w*|outstrips?|offsets?|requires?|needs?|fills?|leaves?|replaces?|"
    r"saves?|uses?|has|have|needed|demanded|used|saved|net|weighs?|corresponds?|associated|intervals?|segments?|set of|row of|array|bank)\b|%", re.I)
_SPAN_AFTER = re.compile(
    r"^\s*(?:or\s+(?:more|less|fewer|greater|higher|lower|above|below|so)\b|one[- ]way\b|"
    r"in\s+(?:mass|weight|length|width|height|depth|area|volume|diameter|radius)\b|"
    r"(?:in|for|over|during|within|across|throughout)\s+(?:(?:a|an|one|the|this|that|each|every|\w+)\s+){0,2}?"
    r"(?:seconds?|minutes?|hours?|days?|nights?|weeks?|months?|years?|decades?|seasons?|households?|homes?|"
    r"houses?|persons?|people|winter|summer|spring|autumn|monsoon|startup|start-up|operation|january|february|"
    r"march|april|may|june|july|august|september|october|november|december|(?:19|20)\d\d)\b|"
    r"(?:when|whenever|while|during|before|after|upstream|downstream|initially|originally|previously|"
    r"on average|last|at (?:startup|start-up|night|noon|peak)|on the (?:upstream|downstream) side)\b|(?:acting\s+)?(?:on|over|across)\s+(?:a|an|one|each|every)\b)", re.I)
_BARE = re.compile(r"^\s*(?:(?:is|was|of|equals?|as|to be|being|amounts? to|amounted to|comes to|came to|"
                   r"totals?|totall?ed|works out (?:to|at))\s*)?(?:(?:about|a|an|the|exactly)\s+)?$", re.I)
_DERIVED = re.compile(r"\b(?:calculat|comput|estimat|determin|obtain|found|evaluat|measur|record|fix|set|taken|"
                      r"assum|assess|predict|report|work|stands?|stood|held|kept|maintain|pegged)\w*\s+(?:at|as|to be)"
                      r"\s*(?:(?:about|a|an|the|exactly)\s+)?$", re.I)
_AMBIGUOUS = {"g", "t", "h", "s", "N", "sec", "secs", "hr", "hrs", "min", "mins", "kilo", "kilos", "meter",
              "meters", "ha", "gm", "gms", "ml", "kl", "L"}


def _periods(text):
    return {_PERIODS[m[1].casefold()] if m[1] else _PER_WORD[m[2].casefold()] for m in _PERIOD.finditer(text)}


def _link(before, rows):
    """The words between the named quantity and its figure."""
    heads = {_words(r["label"])[-1] for r in rows}
    hits = [m for m in re.finditer(r"[A-Za-z]{3,}", before) if m[0].casefold()[:6] in heads
            and _LINK.match(before[m.end():])]
    return before[hits[-1].end():] if hits else ""


def _named(before, rows):
    """The verified quantities that the words just before a figure name."""
    scored = []
    for r in rows:
        want = _words(r["label"])
        if not want or not r["unit"]:
            continue
        for m in re.finditer(r"[A-Za-z]{3,}", before):
            if m[0].casefold()[:6] != want[-1] or not _LINK.match(before[m.end():]):
                continue
            near = set(_words(before[max(0, m.start() - 60):m.end()]))
            hit = len(set(want) & near)
            if hit == len(set(want)) or hit >= 2 and hit >= 0.6 * len(set(want)):
                scored.append((hit / len(set(want)), hit, r))
    if not scored:
        return []
    best = max((s, h) for s, h, _ in scored)
    return [r for s, h, r in scored if (s, h) == best]


@lru_cache(maxsize=16)
def _known(text):
    return tuple((v, u) for _, _, _, v, u in quantities(text, uncovered=False))


def mismatch(sentence, analysis, known=""):
    """(start, end, verified text, message) for a named verified quantity restated wrongly, or None."""
    sentence = str(sentence or "")
    if not re.search(r"\d", sentence) or _CITE.search(sentence):
        return None
    rows = _rows(analysis)
    if not rows:
        return None
    found = quantities(sentence)
    if not found or _HYPOTHETICAL.search(sentence):
        return None
    for a, b, raw, value, unit in found:
        before = re.split(r"[,;]|\band\b", sentence[:a])[-1]
        after = re.split(r"[,;]|\band\b", sentence[b:])[0]
        if re.match(r"\s*(?:more|less|higher|lower|larger|smaller|greater|"
                     r"above|below|beyond|away|apart|longer|shorter)\b", after):
            continue
        named = _named(before, rows)
        if not named:
            continue
        link = _link(before, named)
        labels = " ".join(r["label"] for r in named)
        mine = {w.casefold() for w in re.findall(r"[A-Za-z]+", labels)}
        if any(m[0].casefold() not in mine for m in _VARIANT.finditer(" ".join(before[:len(before) - len(link)].split()[-4:]) + " " + link)):
            continue
        if _SPAN_AFTER.match(after) or any(_SPAN_AFTER.match(link[w.start():]) for w in re.finditer(r"\w+", link)) \
                or re.search(r"\bon\s+(?:a|an|one)\b", link, re.I):
            continue
        said_period = _periods(" ".join(before[:len(before) - len(link)].split()[-4:]) + " " + link)
        held = _periods(labels) or _periods(" ".join(r["label"] for r in rows))
        if said_period and not said_period & (held or {"y", "d"}):
            continue  # A monthly figure beside an annual one.
        verb = re.search(r"\b(of|at|as|gives|gave|yields|yielded)\s*(?:(?:about|a|an|the|exactly)\s+)?$", link, re.I)
        if verb and not _BARE.match(link) and not _DERIVED.search(link):
            continue  # "fills a cistern of 10 cubic metres" sizes something else.
        # "maximum" in the verified label "maximum flexural stress" is part of the name.
        own = {w for r in named for w in re.findall(r"[a-z]+", r["label"].casefold())}
        if any(m[0].casefold() not in own for m in _ASIDE.finditer(before + " " + after)):
            continue
        if any(_agrees(raw, value, unit, r) for r in rows):
            continue
        if any(u[0] == unit[0] and abs(v * u[1] - value * unit[1]) <= _slack(raw, value) * unit[1]
               for v, u in _known(str(known or ""))):
            continue
        if any(not r["unit"] and abs(r["value"] - value) <= _slack(raw, value) for r in rows):
            continue  # The same figure in a compound or unlisted unit.
        from .analysis_chain import quantity_text
        row = named[0]
        shown = quantity_text(row["value"], row["raw_unit"])
        said = sentence[a:b]
        if all(r["unit"][0] != unit[0] for r in named):
            if not any(abs(r["value"] - value) <= _slack(raw, value) for r in named):
                continue  # Another dimension and another figure: likely another quantity.
            spelled = said[len(raw):].strip(" -")
            if not _BARE.match(link) or spelled in _AMBIGUOUS and not (spelled == "L" and row["unit"][0] == "volume"):
                continue  # "supplied at 5 kilovolts", or "2 g" for an acceleration.
            what = f"gives {row['label']} as {said}, but the verified analysis gives {shown}"
        else:
            row = next(r for r in named if r["unit"][0] == unit[0])
            shown = quantity_text(row["value"], row["raw_unit"])
            what = f"states {row['label']} as {said}, but the verified analysis gives {shown}"
        if not math.isfinite(row["value"]):
            continue
        return a, b, shown, f"The sentence {what}. Use the verified value and unit."
    return None
