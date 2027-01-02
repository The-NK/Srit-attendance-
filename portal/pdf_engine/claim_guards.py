"""Deterministic guards on a cited sentence that a model judge accepted.

Each guard fires only on an explicit conflict between the claim and its supporting sentences:
the same figure with another unit, scale, currency, sign or denominator, a substituted year,
a reversed direction over the same words, or a possibility restated as a certainty.
Anything ambiguous is left to the judge.
"""

import re
from decimal import Decimal, InvalidOperation

from portal.claim_checks import concept_tokens

from . import edit_guards, polarity_guards, relation_guards

_CITE = re.compile(r"\s*\[\d+(?:\s*,\s*\d+)*\]")
_NUM = r"(?<![\w.,])(?P<sign>[-−–](?=\d))?(?P<num>\d+(?:,\d{2,3})*(?:\.\d+)?|\.\d+)(?!\d|,\d|\.\d)"


def _clean(text):
    return " ".join(_CITE.sub(" ", str(text or "")).replace("\u2009", " ").replace("\u202f", " ").split())


def _dec(raw):
    try:
        return Decimal(raw.replace(",", ""))
    except InvalidOperation:
        return None


def _foreign(text):
    letters = [c for c in str(text) if c.isalpha()]
    return bool(letters) and sum(c.isascii() for c in letters) < len(letters) / 2


# ------------------------------------------------------------------ symbols in cache keys

_SYMBOLS = {"<": "lt", ">": "gt", "≤": "le", "≥": "ge", "<=": "le", ">=": "ge", "≠": "ne", "!=": "ne",
            "±": "pm", "+": "plus", "×": "times", "÷": "div", "^": "pow", "%": "pct", "$": "usd", "€": "eur",
            "£": "gbp", "₹": "inr", "¥": "yen", "→": "to", "←": "from", "->": "to", "<-": "from"}
_SYMBOL = re.compile("|".join(re.escape(s) for s in sorted(_SYMBOLS, key=len, reverse=True))
                     + r"|(?<![\w)\]%])[-−](?=\.?\d)|(?<=\d)/(?=\d)")


def with_symbols(text):
    """Spell out symbols whose change alters meaning, so that two such claims never share a verdict."""
    return _SYMBOL.sub(lambda m: f" {_SYMBOLS.get(m[0], 'persym' if m[0] == '/' else 'negsym')} ", str(text or ""))


# ------------------------------------------------------------------ quantities

_UNITS = {}
for _dim, _table in {
    "length": {"nm": "1e-9", "µm": "1e-6", "μm": "1e-6", "mm": "1e-3", "cm": "1e-2", "m": "1", "km": "1000",
               "nanometre": "1e-9", "millimetre": "1e-3", "centimetre": "1e-2", "metre": "1", "kilometre": "1000"},
    "mass": {"µg": "1e-6", "μg": "1e-6", "mg": "1e-3", "g": "1", "kg": "1000", "microgram": "1e-6",
             "milligram": "1e-3", "gram": "1", "kilogram": "1000", "tonne": "1e6"},
    "volume": {"mL": "1e-3", "ml": "1e-3", "L": "1", "millilitre": "1e-3", "litre": "1", "gallon": "3.78541"},
    "time": {"ns": "1e-9", "µs": "1e-6", "ms": "1e-3", "millisecond": "1e-3", "microsecond": "1e-6",
             "nanosecond": "1e-9", "sec": "1", "second": "1", "min": "60", "minute": "60", "h": "3600",
             "hr": "3600", "hour": "3600", "day": "86400", "week": "604800"},
    "power": {"mW": "1e-3", "W": "1", "kW": "1e3", "MW": "1e6", "GW": "1e9", "watt": "1", "kilowatt": "1e3",
              "megawatt": "1e6", "gigawatt": "1e9"},
    "energy": {"J": "1", "kJ": "1e3", "MJ": "1e6", "GJ": "1e9", "Wh": "3600", "kWh": "3.6e6", "MWh": "3.6e9",
               "GWh": "3.6e12", "joule": "1", "kilojoule": "1e3", "megajoule": "1e6"},
    "voltage": {"mV": "1e-3", "V": "1", "kV": "1e3", "volt": "1", "kilovolt": "1e3"},
    "current": {"mA": "1e-3", "ampere": "1"},
    "frequency": {"Hz": "1", "kHz": "1e3", "MHz": "1e6", "GHz": "1e9", "hertz": "1"},
    "pressure": {"Pa": "1", "kPa": "1e3", "MPa": "1e6", "GPa": "1e9"},
    "force": {"N": "1", "kN": "1e3", "newton": "1", "kilonewton": "1e3"},
    "temperature": {"°C": "1", "° C": "1", "℃": "1", "degrees Celsius": "1", "degree Celsius": "1"},
    "area": {"ha": "1e4", "hectare": "1e4"},
    "data": {"kB": "1e3", "KB": "1e3", "MB": "1e6", "GB": "1e9", "TB": "1e12"},
}.items():
    for _name, _f in _table.items():
        _UNITS[_name] = (_dim, Decimal(_f))
        if len(_name) > 4 and _name.isalpha() and _name.islower():
            for _form in (_name, _name.replace("metre", "meter").replace("litre", "liter")):
                _UNITS[_form] = _UNITS[_form + "s"] = (_dim, Decimal(_f))
for _base in ("mm", "cm", "m", "km"):
    for _p, _sup in ((2, "²"), (3, "³")):
        for _form in (f"{_base}^{_p}", _base + _sup, f"{_base}{_p}"):
            _UNITS[_form] = ("area" if _p == 2 else "volume",
                             _UNITS[_base][1] ** _p * (1000 if _p == 3 else 1))
_UNITS["hrs"], _UNITS["secs"], _UNITS["mins"] = _UNITS["hr"], _UNITS["sec"], _UNITS["min"]
for _short in ("hour", "day", "week", "gram", "volt", "watt"):
    _UNITS[_short + "s"] = _UNITS[_short]

_SCALE = {"thousand": 3, "lakh": 5, "lakhs": 5, "million": 6, "millions": 6, "mn": 6, "crore": 7, "crores": 7,
          "billion": 9, "billions": 9, "bn": 9, "trillion": 12}
_CURRENCY = {"$": "USD", "US$": "USD", "USD": "USD", "dollar": "USD", "dollars": "USD", "€": "EUR", "EUR": "EUR",
             "euro": "EUR", "euros": "EUR", "£": "GBP", "GBP": "GBP", "₹": "INR", "INR": "INR", "Rs": "INR",
             "Rs.": "INR", "rupee": "INR", "rupees": "INR", "¥": "YEN", "JPY": "YEN", "CNY": "YEN", "RMB": "YEN",
             "yen": "YEN", "yuan": "YEN"}
_POINTS = r"percentage[- ]points?|percent(?:age)?[- ]points?|per cent points?|pp\b|p\.p\."
_PERCENT = r"%|percent\b|per cent\b|percentage\b(?![- ]point)"
_ALT = "|".join(re.escape(u) for u in sorted(_UNITS, key=len, reverse=True))
_QTY = re.compile(
    r"(?P<cur>US\$|\$|€|£|₹|¥|\b(?:USD|EUR|GBP|INR|JPY|CNY|RMB|Rs\.?)\s?)?\s?" + _NUM
    + r"(?:\s?(?P<scale>thousand|lakhs?|millions?|mn|crores?|billion|bn|trillion)\b)?"
    + rf"(?:[\s-]?(?:(?P<pp>{_POINTS})|(?P<pct>{_PERCENT})|(?P<cur2>USD|EUR|GBP|INR|JPY|CNY|RMB|dollars?|euros?|"
      rf"rupees?|yen|yuan)\b|(?P<unit>{_ALT})(?![\w²³^])))?", re.I)


def quantities(text):
    """Every figure in the text with what it measures."""
    text, out = _clean(text), []
    for m in _QTY.finditer(text):
        value = _dec(m["num"])
        if value is None:
            continue
        raw = m["unit"]
        unit = _UNITS.get(raw) or (_UNITS.get(raw.casefold()) if raw and len(raw) > 3 else None) if raw else None
        end = m.end() if unit or not raw else m.start("unit")
        after = text[end:end + 14]
        compound = bool(unit and re.match(r"\s?(?:/|per\b|·|⋅|\s?(?:m|s|h|kg|L|l|ha|yr|year|day|a)\b|-)", after))
        cur = m["cur"] or m["cur2"]
        cur = (_CURRENCY.get(cur.strip()) or _CURRENCY.get(cur.strip().upper())
               or _CURRENCY.get(cur.strip().casefold())) if cur else None
        sign = m["sign"]
        before = text[:m.start("sign")] if sign else ""
        negative = bool(sign) and not re.search(r"[\d%)\]]\s*$", before) and not re.search(
            r"\b(?:between|from)\s+[\d.]+\S*\s*$", before)
        out.append(dict(value=value, raw=m["num"], negative=negative, text=text[m.start():end].strip(),
                        scale=_SCALE.get((m["scale"] or "").casefold()), currency=cur,
                        share="points" if m["pp"] else "percent" if m["pct"] else None,
                        unit=unit, unit_name=raw if unit else None, compound=compound))
    return out


def _magnitude(q):
    value = q["value"] * (Decimal(10) ** (q["scale"] or 0))
    return value * q["unit"][1] if q["unit"] else value


def converted(token, claim, quote):
    """Whether a figure absent from the quote is an exact conversion of one the quote states."""
    target = _dec(token)
    stated = quantities(quote)
    mine = [q for q in quantities(claim) if q["value"] == target]
    if not mine:
        return False
    for q in mine:
        if q["compound"] or not (q["unit"] or q["scale"] or q["value"] >= 1000):
            return False
        if not any(
            not s["compound"] and q["negative"] == s["negative"] and _magnitude(q) == _magnitude(s)
            and ((q["unit"] and s["unit"] and q["unit"][0] == s["unit"][0] and q["unit"][0] != "temperature")
                 or (not q["unit"] and not s["unit"] and (q["scale"] or s["scale"])
                     and q["currency"] == s["currency"] and not q["share"] and not s["share"]))
            for s in stated
        ):
            return False
    return True


_LOSS = re.compile(r"\b(?:decreas|declin|reduc|drop|fell|fall|loss|lost|lose|lower|less|fewer|cut|below|minus|"
                   r"negative|deficit|shrank|shrink|contract|down|sav|remov|dip|shortfall|debt|withdraw|under|"
                   r"sub-?zero|freez|smaller|worse|degrad|deteriorat|depreciat|outflow|deplet|erod|eros)\w*", re.I)
_DENOM = re.compile(r"\bper\s+(?P<n>hundred|thousand|lakh|million|billion|\d{1,3}(?: 000)+\b|\d[\d,]*)\b", re.I)
_DENOM_VALUE = {"hundred": 100, "thousand": 1000, "lakh": 100000, "million": 10 ** 6, "billion": 10 ** 9}


def _denominators(text):
    return {_DENOM_VALUE.get(m["n"].casefold()) or _dec(m["n"].rstrip(",").replace(" ", "")) for m in _DENOM.finditer(text)} - {None}


def _rates(text):
    """(rate, relative slack) for each figure stated per some denominator."""
    out = []
    for m in _DENOM.finditer(text):
        base = _DENOM_VALUE.get(m["n"].casefold()) or _dec(m["n"].rstrip(",").replace(" ", ""))
        lead = re.split(r"[;]", text[:m.start()])[-1]
        found = [f for f in re.finditer(_NUM, lead)]
        if not base or not found:
            continue
        f = found[-1]
        if len(lead[f.end():].split()) > 5:
            continue
        value = _dec(f["num"])
        slack = Decimal("0.5") * Decimal(10) ** value.as_tuple().exponent
        out.append((value / base, slack / base))
    return out


def _rescaled(claim, quote):
    """'2 per 1,000' restates '200 per 100,000'."""
    theirs = _rates(quote)
    return any(abs(a - b) <= min(x, y) + max(x, y) / 1000 for a, x in _rates(claim) for b, y in theirs)


def quantity_conflict(claim, quote):
    """Why a figure the claim shares with the quote means something else there."""
    claim, quote = _clean(claim), _clean(quote)
    stated = quantities(quote)
    for q in quantities(claim):
        same = [s for s in stated if s["value"] == q["value"]]
        if not same or converted(q["raw"], claim, quote):
            continue
        shown = q["text"]
        if q["unit"] and not q["compound"] and all(s["unit"] and not s["compound"] for s in same) \
                and all(s["unit"] != q["unit"] for s in same):
            return f"The claim gives {shown} with a different unit from the source ({same[0]['text']})."
        if q["scale"] and all(s["scale"] and s["scale"] != q["scale"] for s in same):
            return f"The claim gives {shown} at a different scale from the source ({same[0]['text']})."
        if q["currency"] and all(s["currency"] and s["currency"] != q["currency"] for s in same):
            return f"The claim gives {shown} in a different currency from the source ({same[0]['text']})."
        if q["share"] and all(s["share"] and s["share"] != q["share"] for s in same):
            if q["share"] == "points" and re.search(r"point", quote, re.I):
                continue
            return (f"The claim confuses percent and percentage points: it gives {shown}, "
                    f"the source gives {same[0]['text']}.")
        if all(s["negative"] != q["negative"] for s in same) and not _LOSS.search(claim) and not _LOSS.search(quote) \
                and not re.search(r"±|\+/-", claim + quote):
            return f"The claim changes the sign of {shown}; the source gives {same[0]['text']}."
    mine, theirs = _denominators(claim), _denominators(quote)
    if mine and theirs and not mine & theirs and not _rescaled(claim, quote):
        return (f"The claim uses a different denominator ({_DENOM.search(claim)[0]}) from the source "
                f"({_DENOM.search(quote)[0]}).")
    return ""


# ------------------------------------------------------------------ years

_YEAR = re.compile(r"(?<![\w.,$€£₹/-])(1[5-9]\d\d|20\d\d)(?![\d%]|[.,]\d|s\b)")
_DATED = re.compile(r"\b(?:in|during|since|until|till|by|from|between|before|after|of|year|circa|around)\s+"
                    r"(?:the\s+year\s+|early\s+|late\s+|mid-?)?$", re.I)
_MONTH = r"(?:(?:\d{1,2}(?:st|nd|rd|th)?\s+)?(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s+(?:\d{1,2},?\s+)?)"
_SPAN = re.compile(r"(1[5-9]\d\d|20\d\d)\s*(?:[-–—/]|to|and|until|through)\s*(?:" + _MONTH + r"|(?:early|late|mid)[\s-]+)?"
                   r"(\d{2,4})", re.I)
# "a sample of 1500 households", "rose by 1800 rupees": a count that looks like a year.
_COUNTED = re.compile(r"\b(?:sample|total|population|number|size|speed|length|key|count|sum|cost|price|value|"
                      r"capacity|load|pressure|temperature|frequency|altitude|elevation|height|depth|distance|"
                      r"weight|mass|volume|score|income|salary|budget|maximum|minimum|average|mean|limit|"
                      r"threshold|cohort|group|set|fleet|workforce|enrol?lment|attendance)\s+of\s+$"
                      r"|\b(?:rose|risen|rises?|increased?|increases|grew|grown|grows?|fell|fallen|falls?|"
                      r"decreased?|decreases|declined?|declines|dropped|drops?|reduced?|reduces|changed?|"
                      r"raised?|raises|lowered?|lowers|multiplied|divided|exceeded?|exceeds|offset)\s+by\s+$", re.I)
_COUNT_NOUN = re.compile(r"\s*(?:rpm|psi|ppm|bps|kbps|mbps|bits?|bytes?|people|persons|participants|respondents|"
                         r"students|households|patients|samples|records|users|employees|workers|units|items|"
                         r"individuals|children|adults|women|men|cases|deaths|feet|miles|acres|calories|kcal|"
                         r"cycles|iterations|nodes|tokens|words|points|marks|rupees|dollars|euros)\b", re.I)


_AFTER_YEAR = re.compile(
    r"\s+(?:and|or|to|in|on|at|by|for|from|with|when|which|that|as|the|a|an|is|was|were|are|has|had|have|"
    r"under|during|after|before|between|through|until|into|over|across|among|than|but|while|whereas|census|"
    r"act|survey|crisis|recession|revolution|war|famine|earthquake|floods?|reforms?|elections?|policy|plan|"
    r"constitution|treaty|levels?|figures?|data|values?|prices?|onwards?|itself|alone|also|\w+ed|\w+ly|shook|"
    r"saw|led|brought|made|took|gave|began|became|left|struck|hit|swept|marked|remains?|marks?|shows?|"
    r"stands?|represents?|killed|cost|set|put|cut|built|sent|won|lost|fell|rose|grew|came|went|held|kept)\b", re.I)


def changed_year(claim, source):
    """A year in the claim that the source never mentions although it dates its own material."""
    claim = _clean(claim)
    passage = re.sub(r"(?:©|\(c\)|copyright)\s*(?:©\s*)?\d{4}", " ", str(source.get("passage") or ""), flags=re.I)
    known = set(_YEAR.findall(passage))
    if not known or re.search(r"\b(?:1[5-9]\d0|20\d0)'?s\b|centur|decade", passage, re.I):
        return ""
    spans = []
    for a, b in _SPAN.findall(passage):
        end = int(b) if len(b) == 4 else int(a[:4 - len(b)] + b)
        spans.append((int(a), end))
    meta = " ".join(str(source.get(k) or "") for k in ("year", "title", "url", "doi"))
    for m in _YEAR.finditer(claim):
        year = m[1]
        if year in passage or year in meta or any(a <= int(year) <= b for a, b in spans):
            continue
        if not _DATED.search(claim[:m.start()]) and not re.match(r"\s*[-–]\s*\d", claim[m.end():]):
            continue
        if any(q["raw"] == year and (q["unit"] or q["scale"] or q["share"] or q["currency"])
               for q in quantities(claim)):
            continue
        if f"{year[0]},{year[1:]}" in passage or _COUNTED.search(claim[:m.start()]) \
                or _COUNT_NOUN.match(claim[m.end():]):
            continue
        # "a force of 2000 cavalry": after "of" or "by", a following noun makes the figure a count.
        if re.search(r"\b(?:of|by|around)\s+$", claim[:m.start()], re.I) and not re.search(
                r"\byear\s+$", claim[:m.start()], re.I) and re.match(r"\s+[a-z]", claim[m.end():]) \
                and not _AFTER_YEAR.match(claim[m.end():]):
            continue
        return f"The claim gives the year {year}, which the cited source does not mention (it mentions {min(known)})."
    return ""


# ------------------------------------------------------------------ direction and certainty

_UP = re.compile(r"\b(?:increas(?:e|es|ed|ing)|rais(?:e|es|ed|ing)|rose|ris(?:e|es|en|ing)|grew|grow(?:s|n|ing)?|"
                 r"elevat(?:e|es|ed|ing)|higher|amplif(?:y|ies|ied))\b", re.I)
_DOWN = re.compile(r"\b(?:decreas(?:e|es|ed|ing)|reduc(?:e|es|ed|ing|tion)|lower(?:s|ed|ing)?|fell|fall(?:s|en|ing)?|"
                   r"declin(?:e|es|ed|ing)|drop(?:s|ped|ping)?|diminish(?:es|ed|ing)?|shrank|shrunk|shrinks?)\b", re.I)
_ANY_UP = re.compile(r"increas|rais|rise|rising|rose|grow|grew|elevat|higher|high\b|more|great|larger|amplif|enhanc|"
                     r"gain|boost|improv|positive|accelerat|expand|expansion|promot|stimulat|induc|upregulat|"
                     r"up-regulat|exceed|above|maximi|strengthen|augment|escalat|accumul|longer|faster|doubl|tripl",
                     re.I)
_ANY_DOWN = re.compile(r"decreas|reduc|lower|low\b|less|fewer|fall|fell|declin|drop|diminish|shr[aiu]nk|smaller|"
                       r"loss|lost|lose|cut|negative|inhibit|suppress|attenuat|mitigat|alleviat|minimi|sav|slow|"
                       r"below|downregulat|down-regulat|weaken|curb|limit|prevent|shorten|shorter|halv|remov|"
                       r"deplet|degrad|deteriorat|relief|reliev|eas(?:e|ed|ing)\b|abat|depress", re.I)
_TWIST = re.compile(r"\b(?:not|no|never|neither|nor|without|cannot|hardly|rather than|instead|unlike|whereas|while|"
                    r"although|though|but|however|whether|if|prevent\w*|avoid\w*|limit\w*|stop\w*|inhibit\w*|"
                    r"curb\w*|counter\w*|offset\w*|lack\w*|absen\w*|fail\w*|remov\w*|loss|fewer|less|than|"
                    r"disabl\w*|deactivat\w*|discontinu\w*|withdraw\w*|cessation|quitting|un(?:treated|protected|controlled|managed|filtered|shaded|covered|insulated|regulated|vaccinated|trained|secured|encrypted|cached)|invers\w*|opposit\w*|revers\w*|with(?:out)?draw\w*|deficien\w*|depriv\w*|shortage)\b|n't",
                    re.I)


def _stems(text):
    return {t[:5] for t in concept_tokens(text) if len(t) >= 4 and not t.isdigit()}


def reversed_direction(claim, quote):
    """The same statement with its direction of change flipped."""
    if _foreign(quote):
        return ""
    found = _reversed_whole(claim, quote) or polarity_guards.reversed_change(claim, quote)
    if found and not relation_guards.restated(claim, quote):
        return found
    return relation_guards.reversed_direction(claim, quote)


def flipped_negation(claim, quote):
    if _foreign(quote):
        return ""
    return polarity_guards.flipped_negation(claim, quote) or relation_guards.flipped_negation(claim, quote)


def _reversed_whole(claim, quote):
    claim, quote = _clean(claim), _clean(quote)
    if _foreign(quote) or _TWIST.search(claim) or _TWIST.search(quote):
        return ""
    up, down = _UP.search(claim), _DOWN.search(claim)
    if bool(up) == bool(down):
        return ""
    said, other, any_same = (up, _DOWN, _ANY_UP) if up else (down, _UP, _ANY_DOWN)
    stated = other.search(quote)
    if not stated or any_same.search(quote):
        return ""
    mine = _stems(_DOWN.sub(" ", _UP.sub(" ", claim)))
    shared = mine & _stems(quote)
    if len(shared) < 4 or len(shared) < 0.6 * len(mine) or polarity_guards.restated(claim, quote):
        return ""
    return (f"The claim states the opposite direction ('{said[0]}') from the supporting sentences "
            f"('{stated[0]}').")


HEDGE = re.compile(r"\b(?:may|might|could|possibly|potentially|perhaps|likely|suggest(?:s|ed|ing)?|"
                   r"hypothesi[sz]\w*|appears? to|seems? to|preliminary|tentative\w*)\b")
CERTAIN = re.compile(r"\b(?:definitely|certainly|conclusively|definitively|undoubtedly|unquestionably|indisputably|"
                     r"unequivocally|irrefutably|beyond (?:any |all )?doubt|without (?:a |any )?doubt|"
                     r"prov(?:e|es|ed|en)|is certain to|are certain to)\b", re.I)
_SURE = re.compile(r"\b(?:prov(?:e|es|ed|en|ing)|proof|demonstrat\w*|confirm\w*|establish\w*|conclusiv\w*|"
                   r"definit\w*|certain\w*|clearly|show(?:s|ed|n)?|found|reveal\w*|evidence)\b", re.I)
DOUBT = re.compile(r"\b(?:not|no|never|cannot|can't|whether|if|yet|unproven|neither|nor|without(?! (?:a |any )?doubt)|"
                   r"hardly|unlikely|need\w*|requir\w*|to be|would|should|until|unless|lack\w*|insufficient|"
                   r"inconclusive|difficult|hard|impossible|unable|fail\w*)\b|n't", re.I)


def certainty(text):
    """An unqualified assertion of certainty in the text, or ''."""
    m = CERTAIN.search(text)
    if not m or DOUBT.search(text) or HEDGE.search(text.casefold()):
        return ""
    if m[0].casefold().startswith("prov") and not (
            re.match(r"\s+(?:that|conclusively|beyond)\b", text[m.end():], re.I)
            or (re.search(r"\b(?:is|are|was|were|been|be)\s+$", text[:m.start()], re.I)
                and re.match(r"\s*(?:[.;,]|$|by\b|in\b|to\s+(?!be\b))", text[m.end():], re.I))):
        return ""  # "proved fatal", "proven reserves".
    if re.match(r"\s+(?:to be|useful|effective|beneficial|valuable|challenging|difficult|helpful|costly|promising|"
                r"successful|inadequate|insufficient|problematic|elusive|popular|robust|reliable|instrumental|"
                r"essential|critical|crucial|advantageous|superior|viable|feasible|unsuitable|ineffective)\b",
                text[m.end():], re.I) and m[0].casefold().startswith("prov"):
        return ""  # "proved useful" means "turned out to be".
    if re.search(r"\b(?:to|can|will|must|help\w*)\s+$", text[:m.start()], re.I):
        return ""
    return m[0].casefold()


def inflated_certainty(claim, quote):
    if _foreign(quote):
        return ""
    return _certain_over_hedge(claim, quote) or relation_guards.inflated_certainty(claim, quote)


def _certain_over_hedge(claim, quote):
    claim, quote = _clean(claim), _clean(quote)
    word = certainty(claim)
    if not word or _foreign(quote) or _SURE.search(quote):
        return ""
    hedge = HEDGE.search(quote)
    return (f"The claim states as a certainty ('{word}') what the supporting sentences give only as a "
            f"possibility ('{hedge[0]}').") if hedge else ""


def conflict(claim, quote, source):
    """The first explicit conflict between an accepted claim and its source, or ''."""
    return (quantity_conflict(claim, quote) or changed_year(claim, source)
            or reversed_direction(claim, quote) or flipped_negation(claim, quote) or inflated_certainty(claim, quote)
            or relation_conflict(claim, quote, source) or edit_conflict(claim, quote, source))


def edit_conflict(claim, quote, source):
    """A dropped hedge, a flipped negation or exchanged items in a close restatement."""
    if _foreign(quote):
        return ""
    found = edit_guards.conflict(claim, quote)
    if found and "states as a certainty" in found:
        # Another sentence of the passage may state the same thing plainly.
        rest = [s for s in edit_guards._sents(str(source.get("passage") or "")) if s not in quote]
        if edit_guards._plain_elsewhere(edit_guards._norm(claim), [edit_guards._norm(s) for s in rest], ""):
            return ""
    return found


def relation_conflict(claim, quote, source):
    """A reversed cause or comparison, or another group studied."""
    if _foreign(quote):
        return ""
    # The title may name the group or comparator that the quoted sentences leave implicit.
    passage = f"{source.get('title') or ''}. {source.get('passage') or quote}"
    return (relation_guards.reversed_cause(claim, quote, passage)
            or relation_guards.reversed_comparison(claim, quote, passage)
            or relation_guards.swapped_population(claim, quote, passage))
