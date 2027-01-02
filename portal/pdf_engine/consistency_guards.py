"""Deterministic consistency checks inside one report.

Recomputed arithmetic (zero divisors, stated changes, table totals), dangling figure numbers,
evidence status in captions and conclusions, figures attributed to the student's notes,
conclusions stronger than their findings, and chapter order.
"""

import re
from decimal import Decimal, InvalidOperation

from portal.claim_checks import concept_tokens
from . import claim_guards

_CITE = re.compile(r"\[\d+(?:\s*,\s*\d+)*\]")
_N = r"(?:\d{1,2}(?:,\d{2})+,\d{3}|\d+(?:,\d{3})*)(?:\.\d+)?"


def _dec(raw):
    return Decimal(str(raw).replace(",", ""))


def _slack(raw):
    """Half a unit in the last printed digit."""
    return Decimal("0.5") * Decimal(10) ** _dec(raw).as_tuple().exponent


def _show(value):
    text = f"{value:.2f}".rstrip("0").rstrip(".")
    return text or "0"


# ------------------------------------------------------------------ arithmetic

_ZERO_DIV = re.compile(rf"(?<![\w./^])({_N})\s*[/÷]\s*\(?0(?:\.0+)?\)?\s*=\s*[-−]?{_N}(?![\d/])")
_WRONG_ON_PURPOSE = re.compile(r"\b(?:not|incorrect\w*|wrong\w*|mistak\w*|error|fallac\w*|invalid|undefined|"
                               r"myth|misconception|instead of|rather than|false\w*)\b", re.I)


def zero_division(text):
    m = _ZERO_DIV.search(str(text))
    if m and not _WRONG_ON_PURPOSE.search(str(text)):
        return f'"{m[0]}" divides by zero, which has no defined result.'
    return ""


_RISE = r"increase|rise|growth|gain|jump|increment|expansion|uplift"
_FALL = r"decrease|decline|drop|fall|reduction|contraction"
_CHANGE = re.compile(
    rf"\b(?:rose|risen|rises?|increased?|increases|grew|grown|grows?|climbed|jumped|expanded|went up|went down|"
    rf"fell|fallen|falls?|decreased?|decreases|declined?|declines|dropped|drops?|shrank|contracted|changed?|"
    rf"changes|moved|went|reduced)\s+(?:\w+ly\s+)?from\s+(?:[$€£₹]\s?)?(?P<a>{_N})\s?(?P<ua>%|percent\b|per cent\b|"
    rf"(?:[A-Za-zµ°][\w/³²^]*)(?:\s[A-Za-z]+)?)?\s+to\s+(?:[$€£₹]\s?)?(?P<b>{_N})\s?(?P<ub>%|percent\b|per cent\b|"
    rf"(?:[A-Za-zµ°][\w/³²^]*)(?:\s[A-Za-z]+)?)?\s*"
    rf"(?:,|\(|—|–|:|\s-)?\s*(?:which is |that is |this is |i\.e\.,? |representing |corresponding to |equivalent to |"
    rf"marking |indicating |or |meaning )?(?:an? )?(?P<q>(?:relative|absolute) )?"
    rf"(?:(?P<w1>{_RISE}|{_FALL}) of (?P<c1>{_N})\s?(?P<u1>%|percent\b|per cent\b|percentage[- ]points?)"
    rf"|(?P<c2>{_N})\s?(?P<u2>%|percent\b|per cent\b|percentage[- ]points?)\s(?P<q2>(?:relative|absolute) )?"
    rf"(?P<w2>{_RISE}|{_FALL})\b)", re.I)
_LOOSE = re.compile(r"\b(?:about|around|approximately|roughly|nearly|almost|over|more than|less than|some|"
                    r"annual\w*|per (?:year|annum|month|day)|each year|yearly|compound\w*|average|CAGR|real|"
                    r"inflation|adjusted|cumulative|"
                    r"a (?:year|month|week|day|decade)|per (?:week|decade|quarter)|monthly|weekly|daily|quarterly|"
                    r"rate)\b", re.I)
_OF_WHAT = re.compile(r"\s+in\s+(?:(?:the|its|their|a|an|overall|total)\s+)*([A-Za-z][\w-]*(?:\s+[A-Za-z][\w-]*){0,2})")
_PERIOD = re.compile(r"(?:value|size|amount|level|terms|volume|number|figure|magnitude|total|period|year|month|"
                     r"week|day|decade|quarter|season|same|that|this|one|two|three|four|five|ten)\w*", re.I)


def _elsewhere(sentence, m, context):
    """Whether the stated change belongs to another quantity: 'speed rose ..., a 20% reduction in travel time'."""
    named = _OF_WHAT.match(sentence, m.end())
    if not named:
        return False
    words = re.split(r"\b(?:in|over|during|between|for|at|on|since|from|after|across|by|and)\b", named[1])[0].split()
    if not words or bool(_PERIOD.fullmatch(words[0])) or words[0][0].isupper():
        return False
    subject = {w[:4] for w in re.findall(r"[a-z]{3,}", (context + sentence[:m.start()]).casefold())}
    return bool(subject) and not any(w.casefold()[:4] in subject for w in words)


def _is_pct(unit):
    return bool(unit) and unit.casefold() in ("%", "percent", "per cent")


def change_issue(sentence, context=""):
    """Recompute 'from A to B, an increase of C%'."""
    for m in _CHANGE.finditer(sentence):
        ua, ub = (m["ua"] or "").strip(), (m["ub"] or "").strip()
        if ua and ub and ua.casefold() != ub.casefold():
            continue
        if _is_pct(ua) != _is_pct(ub) and (ua and ub or ua):
            continue
        if re.search(r"\b(?:thousand|million|billion|lakh|crore|trillion|hundred|and|or|in|by)\b", f"{ua} {ub}", re.I):
            continue
        if _LOOSE.search(sentence[m.start():m.end() + 30]) or _elsewhere(sentence, m, context):
            continue
        if not ua and re.match(r"(?:k|m|mn|bn|cr)\b", sentence[m.end("b"):], re.I):
            continue
        a, b = _dec(m["a"]), _dec(m["b"])
        raw, unit = m["c1"] or m["c2"], (m["u1"] or m["u2"]).casefold()
        word, kind = (m["w1"] or m["w2"]).casefold(), (m["q"] or m["q2"] or "").strip().casefold()
        if a == b or (not ub and not ua and all(re.fullmatch(r"(?:1[5-9]|20)\d\d", m[k]) for k in "ab")):
            continue
        stated, tol = _dec(raw), _slack(raw)
        diff = abs(b - a)
        rising = re.fullmatch(_RISE, word) is not None
        if rising != (b > a):
            said = re.match(r"\w+", m[0])[0].casefold()
            if said.startswith(("rose", "ris", "increas", "grew", "grow", "climb", "jump", "expand", "fell",
                                "fall", "decreas", "declin", "drop", "shrank", "contract", "reduc")) and (
                    said.startswith(("rose", "ris", "increas", "grew", "grow", "climb", "jump", "expand"))
                    != (b > a)):
                continue  # "The rupee fell from 60 to 75 per dollar": an inverted quotation.
            actual = "an increase" if b > a else "a decrease"
            return f"A change from {m['a']} to {m['b']} is {actual}, but the sentence calls it a {word}."
        points = "point" in unit
        share = _is_pct(ub)
        relative = diff / a * 100 if a else None
        # Rounded endpoints widen the admissible range.
        spread = (_slack(m["a"]) + _slack(m["b"])) if ("." in m["a"] or "." in m["b"]) else Decimal(0)
        if points or (share and kind == "absolute"):
            if share and abs(stated - diff) > tol + spread:
                return (f"A change from {m['a']}% to {m['b']}% is {_show(diff)} percentage points, "
                        f"not {raw}.")
            continue
        if relative is None:
            continue
        near = abs(stated - relative) <= tol + (spread / a * 100) + Decimal("0.01")
        if near:
            continue
        if share and kind != "relative" and abs(stated - diff) <= tol + spread:
            continue  # Loose but common usage of "%" for points.
        label = "relative " if kind == "relative" else ""
        return (f"A change from {m['a']} to {m['b']} is a {label}{'increase' if b > a else 'decrease'} of "
                f"{_show(relative)}%, not {raw}%.")
    return ""


_TOTAL = re.compile(r"^(?:grand |overall )?totals?(?:\s*\(.*\))?:?$|^(?:sum|overall total)$", re.I)
_NAMED_TOTAL = re.compile(r"^(?:grand |overall )?total\s+([a-z][a-z ]{1,30}?)\s*(?:\(.*\))?:?$", re.I)


def _noun(text):
    """A column name without its unit note or plural ending."""
    words = re.sub(r"\(.*?\)|\[.*?\]", " ", str(text)).casefold().split()
    return " ".join(w[:-1] if w.endswith("s") and not w.endswith("ss") else w for w in words)
_CELL = re.compile(rf"^(?P<pre>[$€£₹]|Rs\.?|INR|USD)?\s*(?P<n>[-−]?{_N})\s*(?P<post>%|[A-Za-zµ°/³²^]{{1,12}})?$")
_NOT_ADDITIVE = re.compile(
    r"\b(?:rate|ratio|average|avg|mean|median|mode|index|year|rank|id|no\.|s\.?\s?no|sl|serial|score|rating|price|"
    r"density|speed|velocity|temperature|temp|efficiency|accuracy|precision|recall|f1|age|height|depth|width|"
    r"length|diameter|radius|pressure|voltage|current|power|frequency|concentration|intensity|level|grade|ph|"
    r"per|unit|cumulative|running|balance|factor|coefficient|probability|utilisation|utilization|occupancy|"
    r"margin|yield|return|growth|change|share of|capacity|load|strength|stress|peak|max\w*|min\w*|latency|"
    r"throughput|bandwidth|time|duration|period|week|month|day|phase|stage|step|item no|code|version|"
    r"overall|combined|aggregate|weighted|net|coverage|penetration|prevalence|incidence|mortality|"
    r"attendance|literacy|availability|uptime|error|loss|saving|improvement|reduction|increase|decrease)\b|/",
    re.I)
_ADDITIVE = re.compile(r"\b(?:cost|costs|amount|budget|expenditure|expense|expenses|count|number|quantity|qty|"
                       r"total|revenue|sales|income|spend\w*|investment|outlay|allocation|hours|marks|credits|"
                       r"participants|respondents|students|households|samples|items|units sold|population|"
                       r"emissions|consumption|share|percentage|proportion|weight|mass|volume|area|energy|"
                       r"frequency count|cases|users|employees|staff|workers)\b", re.I)
_SUBTOTAL = re.compile(r"\b(?:sub-?total|total|of which|including|incl\.?|among|thereof|average|mean|overall|"
                       r"cumulative|net|gross|tax|discount|contingency|overhead|less|minus|deduct\w*|subsid\w*|rebate\w*|"
                       r"refund\w*|grant|credit|waiver|concession|savings?|duplicates?|removed|excluded|exclusions?|"
                       r"attrition|dropouts?|losses|loss|wastage|returns|withdrawals?|"
                       r"outflows?|depreciation|gst|vat)\b", re.I)
_ADJUSTED = re.compile(r"\b(?:incl\w*|excl\w*|with|without|after|before|plus|less|net|gross|tax\w*|gst|vat|"
                       r"discount\w*|adjust\w*|rounded|approx\w*|unique|distinct|weighted|contingency)\b", re.I)
_SCALED = re.compile(r"\b(?:thousands?|millions?|billions?|lakhs?|crores?|mn|bn|mt|gt|000s?)\b|'000", re.I)
_OVERLAP = re.compile(r"\b(?:symptoms?|reasons?|barriers?|challenges?|comorbidit\w*|complications?|skills?|"
                      r"languages?|platforms?|features?|risk factors?|side effects?|multiple|options?|channels?|"
                      r"responses?|concerns?|motivations?|sources? of information|devices? used|activities)\b", re.I)


def _cell(value):
    m = _CELL.match(str(value).strip())
    if not m:
        return None
    raw = m["n"].replace("−", "-")
    return _dec(raw), raw, ((m["pre"] or "") + (m["post"] or "")).casefold()


_PEOPLE = re.compile(r"\b(?:participants|respondents|students|households|users|employees|staff|workers|"
                     r"patients|cases|samples|count|number)\b", re.I)


def _net(total, cells, tol):
    """Whether the total is the first rows less the rest, or the rest less the first."""
    if total < 0 <= sum(cells):
        return True
    added = sum(cells)
    return any(abs(abs(2 * sum(cells[:i]) - added) - abs(total)) <= tol for i in range(1, len(cells)))


def total_issue(rows):
    """Recompute a final Total row over an additive column."""
    if not isinstance(rows, (list, tuple)) or len(rows) < 4 or not all(isinstance(r, (list, tuple)) for r in rows):
        return ""
    head, body, last = rows[0], rows[1:-1], rows[-1]
    if not last or any(len(r) != len(head) for r in rows):
        return ""
    label = str(last[0]).strip()
    # "Total cost" totals only the column that holds the cost.
    named = None if _TOTAL.match(label) else _NAMED_TOTAL.match(label)
    if not named and not _TOTAL.match(label):
        return ""
    if _ADJUSTED.search(str(last[0])) or any(_SUBTOTAL.search(str(r[0])) for r in body):
        return ""
    for col in range(1, len(head)):
        name = str(head[col])
        if named and _noun(named[1]) != _noun(name):
            continue
        cells, total = [_cell(r[col]) for r in body], _cell(last[col])
        if not total or not all(cells) or len({c[2] for c in [*cells, total]}) != 1:
            continue
        share = total[2] == "%" or "%" in name or re.search(r"percent|share|proportion", name, re.I)
        if _NOT_ADDITIVE.search(name) or not (share or _ADDITIVE.search(name)):
            continue
        if share and total[0] != 100:
            continue
        added = sum(c[0] for c in cells)
        tol = sum(_slack(c[1]) for c in cells) + _slack(total[1])
        if all("." not in c[1] for c in [*cells, total]) and not share and not _SCALED.search(name) \
                and not re.search(r"\(|\bin\s", name):
            tol = Decimal(0)
        if abs(added - total[0]) > tol and _net(total[0], [c[0] for c in cells], tol):
            continue  # A balance: receipts less payments.
        if total[0] < added and (_OVERLAP.search(str(head[0])) or _PEOPLE.search(name)):
            continue  # One respondent may fall in several rows.
        if abs(added - total[0]) > tol:
            return f'The "{name}" column adds up to {_show(added)}, but its Total row shows {last[col]}.'
    return ""


# ------------------------------------------------------------------ cross references

_FIG = re.compile(r"\b(?:Figure|Fig\.)\s?(\d{1,2})(?![\d.]\d|[.\-–]\w|\w|\s?\()")


def dangling_figure(sentence, count, notes=""):
    if _CITE.search(sentence) or re.search(r"\b(?:et al|paper|article|textbook|standard|manual|handbook|"
                                           r"original|their|source)\b", sentence, re.I):
        return ""
    for m in _FIG.finditer(sentence):
        n = int(m[1])
        if (n > count or n == 0) and not re.search(rf"\bfig(?:ure|\.)?\s?{n}\b", notes, re.I):
            held = f"the report has {count}" if count else "the report has no figures"
            return f"The text points to Figure {n}, but {held}. Name an existing figure or remove the pointer."
    return ""


# ------------------------------------------------------------------ evidence status

_OBSERVED_CAPTION = re.compile(
    r"\b(?:experimentally|empirically|field)[- ](?:measured|observed|recorded|obtained|determined|verified|"
    r"validated)\b|\b(?:measured|observed|recorded|experimental|empirical|actual)\s+(?:outcomes?|results?|"
    r"values?|data|readings?|measurements?|observations?|performance|findings|response)\b"
    r"|\b(?:outcomes?|results?|data|values?|readings?)\s+(?:measured|observed|recorded|collected|obtained)\b", re.I)
_NOT_OBSERVED = re.compile(
    r"\b(?:propos\w*|plan\w*|expect\w*|intend\w*|anticipat\w*|would|will|to be|for collecting|collecting|"
    r"workflow|procedure|protocol|process|pipeline|method\w*|steps?|stages?|framework|design|schem\w*|"
    r"illustrat\w*|hypothetical|simulat\w*|calculat\w*|comput\w*|predict\w*|estimat\w*|model\w*|assum\w*|"
    r"theoretical|conceptual|future|versus|vs|compar\w*|against|literature|published|no|not|without)\b", re.I)
_PROPOSED = re.compile(
    r"\b(?:no (?:field |experimental )?(?:measurements|data|observations|experiments|samples)"
    r"(?: have| has| were| was)?(?: been)? (?:collected|conducted|performed|available)"
    r"|proposed (?:experiment|study|protocol|field study)"
    r"|propose a (?:\w+ ){0,3}(?:study|experiment|protocol))\b", re.I)
_FOUND = re.compile(
    r"(?<!of )\b(?:(?:the|our|these|this study's|experimental|empirical|obtained)\s+(?:results?|findings|data|"
    r"experiments?|measurements?|observations?|trials?|tests?))\s+(?:clearly\s+|also\s+)?"
    r"(?:demonstrate[sd]?|show(?:s|ed|n)?|confirm(?:s|ed)?|prove[dsn]?|reveal(?:s|ed)?|establish(?:es|ed)?)\b"
    r"|\bwe (?:observed|measured|found|recorded)\b", re.I)
_CONDITIONAL = re.compile(r"\b(?:would|could|might|may|will|shall|should|can|expected|expect\w*|anticipat\w*|"
                          r"hypothes\w*|if|whether|no|not|once|when|until|literature|published|prior|previous|"
                          r"earlier|cited|reviewed|other studies|studies|propos\w*|plan\w*|intend\w*|aim\w*)\b", re.I)
_CLOSING = re.compile(r"\b(?:conclusions?|concluding|abstract|summary|discussion|outcomes?)\b", re.I)
_HANDLED = re.compile(r"\b(?:results|findings|benefits)\b", re.I)


_CHART = re.compile(r"bar|line|scatter|pie|hist|plot|chart|area|box|radar|heat", re.I)
_HANDLING = re.compile(r"\b(?:sensors?|controllers?|feedback|set[ -]?points?|gateways?|brokers?|actuators?|iot|"
                       r"nodes?|servers?|transducers?|microcontrollers?|plc|scada|adc)\b", re.I)


def observed_caption(caption, kind=""):
    m = _OBSERVED_CAPTION.search(caption)
    if m and kind and not _CHART.search(str(kind)) and (
            re.search(r"data|values?|readings?|measurements?|observations?|response", m[0], re.I)
            or (_HANDLING.search(caption) and not re.search(r"ally", m[0], re.I))):
        return ""  # A diagram of how a system handles its own readings.
    return m[0] if m and not _CITE.search(caption) and not _NOT_OBSERVED.search(caption) else ""


# ------------------------------------------------------------------ student data

_ATTRIBUTED = re.compile(
    r"\b(?:(?:the\s+)?(?:(?:student|student's|students'|user's|author's|my|our(?=\s+(?:field\s+|site\s+)?(?:notes?|measurements?|readings?)\b))(?:[- ](?:supplied|provided))?|"
    r"user[- ](?:supplied|provided)|user(?=\s+(?:field\s+|project\s+|site\s+|draft\s+)?notes?\b))|"
    r"(?:the\s+)?(?:supplied|provided|submitted|draft))\s+(?:field\s+|project\s+|site\s+|draft\s+)?"
    r"(?:notes?|data(?:set)?|records?|readings?|measurements?|observations?|survey|log)\b"
    r"(?!\s+(?:structures?|sets?|types?|points?|of\s+(?:the\s+)?literature|papers?|in\s+the\s+literature))"
    r"|\b(?:we|i)\s+(?:have\s+)?(?:measured|counted|surveyed|interviewed|recorded|collected)\b", re.I)
_WORDNUM = re.compile(r"\b(?:two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|nineteen|twenty|"
                      r"thirty|forty|fifty|sixty|seventy|eighty|ninety|"
                      r"hundred|thousand|dozen|lakh|crore|million|billion)\b", re.I)
_DERIVED = re.compile(r"=|×|\b(?:total|sum|average|mean|median|ratio|difference|calculat\w*|comput\w*|deriv\w*|"
                      r"result\w*|yield\w*|giv(?:es|ing)|correspond\w*|equivalent|approximately|about|around|"
                      r"roughly|nearly|times|twice|double|half|per cent|percent|increase\w*|decrease\w*|"
                      r"figure|table|section|chapter|equation|step|phase|sdg)\b|%", re.I)


def _figures(text):
    out = {}
    for m in re.finditer(rf"(?<![\w.])({_N})(?![\d])", _CITE.sub(" ", str(text))):
        try:
            out[_dec(m[1])] = m[1]
        except InvalidOperation:
            pass
    return out


def _spelled(notes):
    """Notes with shorthand units written the way the conversion check reads them."""
    notes = re.sub(r"(\d)\s?[kK]\b", r"\1 thousand", notes)
    notes = re.sub(r"(\d)\s?(?:lacs?|L)\b", r"\1 lakh", notes)
    notes = re.sub(r"(\d)\s?(?:lacs?|lacs)\b", r"\1 lakh", notes, flags=re.I)
    notes = re.sub(r"(\d)[mM]\b|(\d)\s?(?:mn|mil)\b", lambda m: f"{m[1] or m[2]} million", notes)
    notes = re.sub(r"(\d)\s?crs?\b", r"\1 crore", notes, flags=re.I)
    notes = re.sub(r"(\d)\s?(?:gms?|grms?)\b", r"\1 g", notes)
    notes = re.sub(r"(\d)\s?kgs\b", r"\1 kg", notes)
    notes = re.sub(r"(\d)\s?kms\b", r"\1 km", notes)
    notes = re.sub(r"(\d)\s?(?:ltrs?|lts?)\b", r"\1 L", notes)
    return re.sub(r"(\d)\s?s\b", r"\1 sec", notes)


# Figures that name or date something: ordinals, clock times, codes, standards, fiscal years, ratios.
_NAMING = re.compile(
    r"\b\d+(?:st|nd|rd|th)\b|\b\d{1,2}[:.]\d{2}\s*(?:[ap]\.?m\b\.?|hrs?\b|h\b|hours\b)?|\b\d{1,2}\s*[ap]\.?m\b\.?|"
    r"\b\d{4}\s*(?:hrs|hours)\b|\b[A-Za-z][\w]*[-‐]\d+\w*|\b(?:1[5-9]|20)\d\d\s*[-–/]\s*\d{2,4}\b|"
    r"\b(?:[A-Z]{2,}[A-Za-z&]*|Class|Grade|Type|Phase|Room|Article|Rule|Act|Schedule|Version|Apollo|Boeing|"
    r"Windows|Python|Form|Group of|No\.?|Model|Level|Tier|Zone|Ward)\s?-?\d+\b(?!\s+[a-z])|\b\d+:\d+\b|"
    r"\b\d+(?:\.\d+)?\s*(?:°|degrees?\b|K\b|kelvin\b|per\s+(?:\d[\d,]*|cent|hundred|thousand|million|lakh))")


def _plain(sentence):
    text = re.sub(r"\b(?:FY\s?)?(?:1[5-9]|20)\d\d\s*[-–/]\s*\d{2,4}\b", " ", sentence)
    text = re.sub(r"\b\d{1,2}:\d{2}(?::\d{2})?\s*(?:[ap]\.?m\b\.?)?", " ", text)
    return _NAMING.sub(lambda m: m[0] if re.fullmatch(r"\d{1,2}\.\d{2}\s*", m[0]) else " ", text)


def _converted(raw, sentence, notes):
    """Whether a supplied figure restated in another unit or scale gives this one."""
    target = _dec(raw)
    mine = [q for q in claim_guards.quantities(sentence) if q["value"] == target]
    for s in claim_guards.quantities(notes):
        for q in mine:
            if q["unit"] and s["unit"] and q["unit"][0] == s["unit"][0] \
                    and claim_guards._magnitude(q) == claim_guards._magnitude(s):
                return True
            if not q["unit"] and not s["unit"] and (q["scale"] or s["scale"]) \
                    and claim_guards._magnitude(q) == claim_guards._magnitude(s):
                return True
        # Units outside the conversion table: any power-of-ten rescaling may be a conversion.
        if s["value"] and target and not s["unit"] and mine and not mine[0]["unit"]:
            ratio = (target / s["value"]).normalize()
            if ratio.as_tuple().digits == (1,) and ratio != 1:
                return True
    return False


def invented_student_figure(sentence, notes, other=""):
    """A count the sentence attributes to the student's notes that appears nowhere in them."""
    notes = str(notes or "")
    if not notes.strip() or _CITE.search(sentence) or not _ATTRIBUTED.search(sentence) or _DERIVED.search(sentence):
        return ""
    if _WORDNUM.search(notes):
        return ""  # The notes may spell the figure out.
    known = set(_figures(notes)) | set(_figures(other))
    if not _figures(notes):
        return ""  # Notes without figures give nothing to contradict.
    notes = f"{notes} {_spelled(notes)}"
    for value, raw in _figures(_plain(sentence)).items():
        if value in known or value <= 10 or re.fullmatch(r"(?:1[5-9]|20)\d\d", raw):
            continue
        if claim_guards.converted(raw, sentence, f"{notes} {other}") or _converted(raw, sentence, notes):
            continue
        return (f"The figure {raw} is attributed to the supplied notes, but the notes do not contain it. "
                "Use the supplied figure or remove this one.")
    return ""


# ------------------------------------------------------------------ conclusions and order

def _stems(text):
    return {t[:5] for t in concept_tokens(text) if len(t) >= 4 and not t.isdigit()}


def overstated(sentence, body):
    """A certain conclusion whose only support in the body is hedged."""
    word = claim_guards.certainty(sentence)
    if not word or _CITE.search(sentence):
        return ""
    mine = _stems(claim_guards.CERTAIN.sub(" ", sentence))
    if len(mine) < 4:
        return ""
    hedged = ""
    for other in body:
        shared = mine & _stems(other)
        if len(shared) < 4 or len(shared) < 0.6 * len(mine):
            continue
        if not claim_guards.HEDGE.search(other) or claim_guards.certainty(other):
            return ""
        hedged = hedged or other
    if not hedged:
        return ""
    return (f'The conclusion asserts certainty ("{word}") about a finding the body states only as possible: '
            f'"{hedged[:200]}" Keep the same strength.')


def _title(name):
    return re.sub(r"^\s*(?:(?:chapter\s+)?(?:\d+|[IVXLC]+)(?:[.):\-–]\s*|\s+))?", "", str(name), flags=re.I).strip()


def order_issue(plan):
    """(group, message) when the conclusion precedes the introduction or numbering runs backwards."""
    chapters = []
    for g, page in enumerate(plan.get("body") or [], 1):
        name = str(page[0]) if isinstance(page, (list, tuple)) and page else ""
        if name and (not chapters or chapters[-1][1] != name):
            chapters.append((g, name))
    intro = next((i for i, (_, n) in enumerate(chapters) if re.match(r"introduction\b", _title(n), re.I)), None)
    close = next((i for i, (_, n) in enumerate(chapters) if re.match(r"conclusions?\b", _title(n), re.I)), None)
    if intro is not None and close is not None and close < intro:
        return chapters[close][0], f'"{chapters[close][1]}" comes before "{chapters[intro][1]}".'
    last = None
    for g, name in chapters:
        m = re.match(r"\s*(?:chapter\s+)?(\d{1,2})[.):]?\s+\D", name, re.I)
        if not m:
            continue
        n = int(m[1])
        if last is not None and n < last:
            return g, f'Chapter "{name}" follows chapter {last}.'
        last = n
    return None


# ------------------------------------------------------------------ findings

def scan(plan, d, analysis=None, protected=(), known=""):
    """[(block key, category, message, evidence)] for one plan."""
    from . import evidence
    from .paragraph_repair import sentences

    notes = str(d.get("notes") or "")
    request = f"{d.get('input') or ''} {notes}"
    proposed = bool(_PROPOSED.search(request))
    groups = list(evidence.blocks(plan))
    kinds = [b[0] for _, _, bl in groups for b in bl if b]
    figures = kinds.count("fig")
    numbered = "photo_slot" not in kinds
    out, body, closing = [], [], []
    for g, chapter, blocks in groups:
        heading = chapter
        for j, b in enumerate(blocks):
            if not b or len(b) < 2:
                continue
            key, kind = f"{g}.{j}", b[0]
            if kind == "h":
                heading = str(b[1])
                continue
            if key in protected:
                continue
            where = f"{chapter} {heading}"
            if kind == "table":
                issue = total_issue(b[1])
                if issue:
                    out.append((key, "arithmetic", issue, str(b[1])[:400]))
                for row in b[1] if isinstance(b[1], (list, tuple)) else []:
                    for cell in row if isinstance(row, (list, tuple)) else []:
                        issue = zero_division(cell)
                        if issue:
                            out.append((key, "arithmetic", issue, str(cell)))
            elif kind == "eq":
                issue = zero_division(b[1])
                if issue:
                    out.append((key, "arithmetic", issue, str(b[1])))
            elif kind == "fig" and len(b) > 2:
                caption = str(b[2])
                seen = observed_caption(caption, b[1])
                if seen and proposed:
                    out.append((key, "proposed work", f'This study is proposed and has no collected results, but '
                                f'the caption presents "{seen}". Describe the planned work as planned.', caption))
                elif seen and analysis and not notes.strip():
                    out.append((key, "unsupported claim", f'The caption presents "{seen}", but this report\'s '
                                "values are computed and nothing was measured. Describe them as calculated.",
                                caption))
            elif kind == "p":
                ends = not g or bool(re.search(r"\bconclu", where, re.I))
                for s in sentences(str(b[1])):
                    if g and not ends:
                        body.append(s)
                    elif g:
                        closing.append((key, s))
                    found = [("arithmetic", zero_division(s) or change_issue(s))]
                    if numbered:
                        found.append(("cross-reference", dangling_figure(s, figures, notes)))
                    found.append(("unsupported claim", invented_student_figure(
                        s, notes, f"{d.get('input') or ''} {known}")))
                    if proposed and not analysis and _CLOSING.search(where) and not _HANDLED.search(heading) \
                            and _FOUND.search(s) and not _CONDITIONAL.search(s) and not _CITE.search(s):
                        found.append(("proposed work", "This study is proposed and has no collected results. "
                                      "Describe expected outcomes conditionally, or attribute published results "
                                      "explicitly to the cited study."))
                    hit = next(((c, m) for c, m in found if m), None)
                    if hit:
                        out.append((key, *hit, s))
                        break
    for key, s in closing:
        issue = overstated(s, body)
        if issue:
            out.append((key, "overstated conclusion", issue, s))
            break
    wrong = order_issue(plan)
    if wrong:
        g, issue = wrong
        blocks = dict((n, bl) for n, _, bl in groups).get(g) or []
        j = next((j for j, b in enumerate(blocks) if b and b[0] == "p"), 0)
        out.append((f"{g}.{j}", "section order", f"The chapters are out of order: {issue}", issue))
    return out


def findings(plan, d, inventory, analysis, protected, known=""):
    from .independent_review import _finding

    owner = {k: s for s in inventory.values() for k in s["blocks"]}
    return [_finding(owner[k], k, c, "major", m, e)
            for k, c, m, e in scan(plan, d, analysis, protected, known) if k in owner]
