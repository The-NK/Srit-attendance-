"""Keep user evidence separate from model output. Never evaluate supplied code."""

import contextvars
import math
import re
from collections import defaultdict
from decimal import Decimal
from .quality_gate import (
    evaluate_numeric_expression,
    normalize_math_and_prose,
    strip_citations,
)

NUMBER = r"(?<![\w.])[-+−]?\d+(?:,\d{3})*(?:\.\d+)?(?!\d|\.\d)"
UNIT = r"rpm|Nm|rad/s|kNm?|%|°|percent|milliseconds?|ms|seconds?|s|minutes?|min|hours?|hz|khz|[km]?wh?|[gmk]?bytes?|[tgmk]b(?:ps)?|bps|b|[cmk]?m|kg|volts?|[km]v|v|db|fps|tps|qps|requests?/s|transactions?/s|ops/s|rows/s|/s|iterations?|cycles?|points?|utils?|units?|tasks?"
QUANTITY = re.compile(rf"({NUMBER})(\s*)({UNIT})(?!\w)", re.I)
_DECADE = re.compile(r"^(?:1[5-9]\d0|20\d0)$")


def number(v):
    return Decimal(str(v).replace(",", "").replace("−", "-"))


def unit(s):
    word = s.strip().casefold().replace("²", "^2").replace("³", "^3").replace("⁴", "^4")
    return {
        "milliseconds": "ms",
        "millisecond": "ms",
        "seconds": "s",
        "second": "s",
        "percent": "%",
        "byte": "bytes",
        "kbyte": "kb",
        "kbytes": "kb",
        "mbyte": "mb",
        "mbytes": "mb",
        "gbyte": "gb",
        "gbytes": "gb",
        "minutes": "min",
        "minute": "min",
        "hour": "hours",
        "volt": "v",
        "volts": "v",
        "point": "points",
        "iteration": "iterations",
        "cycle": "cycles",
        "util": "utils",
        "unit": "units",
        "task": "tasks",
        "request/s": "requests/s",
        "transaction/s": "tps",
        "transactions/s": "tps",
    }.get(word, word)


def _valid_quantity_match(raw_num, ws, raw_unit):
    # Decades like "1970s" or "2020s" are calendar spans, never seconds.
    if not ws and raw_unit == "s" and _DECADE.fullmatch(raw_num):
        return False
    # Lowercase glued single-letter "b" or "v" (e.g. "Section 2b", "Clause 4b") are item labels, not bytes/volts.
    if not ws and raw_unit in ("b", "v"):
        return False
    return True


# Additional physical units are case-sensitive: N is a newton, whereas n may be a variable.
_EXTENDED_UNIT = (
    r"(?:[kMG]?Pa|MN|N|[kMG]?J|"
    r"(?:mm|cm|km|m)(?:\^[234]|[²³⁴])|"
    r"m/s(?:\^2|²)?|km/h)"
)
_EXTENDED_QUANTITY = re.compile(rf"({NUMBER})(\s*)({_EXTENDED_UNIT})(?!\w)")
extended_checks: contextvars.ContextVar[bool] = contextvars.ContextVar("extended_quantity_checks", default=True)


def quantities(s):
    text = strip_citations(s)
    result = set()
    spans = []
    if extended_checks.get():
        for m in _EXTENDED_QUANTITY.finditer(text):
            result.add((number(m[1]), unit(m[3])))
            spans.append(m.span())
    for m in QUANTITY.finditer(text):
        if any(start < m.end() and m.start() < end for start, end in spans):
            continue
        if _valid_quantity_match(m[1], m[2], m[3]):
            result.add((number(m[1]), unit(m[3])))
    return result


_SCALES = {}
for _dimension, _entries in {
    "force": {"n": "1", "kn": "1000", "mn": "1000000"},
    "pressure": {"pa": "1", "kpa": "1000", "mpa": "1000000", "gpa": "1000000000"},
    "energy": {"j": "1", "kj": "1000", "mj": "1000000", "gj": "1000000000", "wh": "3600", "kwh": "3600000"},
    "length": {"mm": "0.001", "cm": "0.01", "m": "1", "km": "1000"},
    "time": {"ms": "0.001", "s": "1", "min": "60", "hours": "3600"},
    # "mw", "mwh" and "mv" are left out: case folding merges milli and mega.
    "power": {"w": "1", "kw": "1000"},
    "frequency": {"hz": "1", "khz": "1000"},
    "voltage": {"v": "1", "kv": "1000"},
}.items():
    for _name, _factor in _entries.items():
        _SCALES[_name] = (_dimension, Decimal(_factor))
for _base, _factor in (("mm", "0.001"), ("cm", "0.01"), ("m", "1"), ("km", "1000")):
    for _power in (2, 3, 4):
        _SCALES[f"{_base}^{_power}"] = (f"length{_power}", Decimal(_factor) ** _power)


def equivalent_quantity(pair, available):
    """Find an exactly equivalent documented quantity expressed in another unit."""
    value, label = pair
    target = _SCALES.get(label)
    if not target:
        return None
    for source in sorted(available):
        origin = _SCALES.get(source[1])
        if origin and origin[0] == target[0] and source[0] * origin[1] == value * target[1]:
            return source
    return None


def table_units():
    return f"{_EXTENDED_UNIT}|{UNIT}" if extended_checks.get() else UNIT


def chart_available(notes):
    groups = defaultdict(set)
    # A list of unrelated quantities does not establish a chart series.
    for field in re.split(r"[,;\n]|(?<=\.)\s+", notes):
        match = re.fullmatch(
            r"\s*((?:[0-9]+% )?[A-Za-z][\w -]{0,35}?)\s*[:= ]\s*("
            + NUMBER
            + r")(\s*)("
            + UNIT
            + r")\.?\s*",
            field,
            re.I,
        )
        if match and _valid_quantity_match(match[2], match[3], match[4]):
            groups[unit(match[4])].add(match[1].casefold())
    return any(len(v) >= 3 for v in groups.values())


def check_chart(data, prose, notes):
    """Bind labels to the first following measurement, never to dates or citations."""
    raw_unit = str(data.get("unit", "")).strip().casefold()
    u = unit(raw_unit)
    title_low = str(data.get("title", "")).casefold()
    if not u or (u not in title_low and raw_unit not in title_low):
        raise ValueError("Include the common unit in the chart title.")
    if (
        data.get("basis") not in ("illustrative", "computed", "cited")
        or len(data.get("dataExplanation", "")) < 20
    ):
        raise ValueError("Chart needs an explicit basis and derivation.")
    if data["basis"] == "illustrative" and "illustrative" not in prose.casefold():
        raise ValueError("Identify the chart assumptions as illustrative.")
    for label, value in data["bars"]:
        for text in (notes, prose):
            matches = re.finditer(
                r"(?<!\w)" + re.escape(label) + r"(?!\w)", strip_citations(text), re.I
            )
            if not any(
                (m := QUANTITY.search(text_after))
                and _valid_quantity_match(m[1], m[2], m[3])
                and (number(m[1]), unit(m[3])) == (number(value), u)
                for text_after in (
                    match.string[match.end() : match.end() + 45] for match in matches
                )
            ):
                raise ValueError(
                    f"Chart needs {label} and its exact value and unit in source notes and prose."
                )
    labels = " ".join(label for label, _ in data["bars"])
    if (
        len(
            set(
                re.findall(
                    r"latency|throughput|accuracy|efficiency|storage|overhead|cache hit",
                    labels,
                    re.I,
                )
            )
        )
        > 1
    ):
        raise ValueError("Only compare one metric in a chart.")


class UnsupportedQuantity(ValueError):
    def __init__(self, missing, locations=None):
        self.locations = locations
        self.missing = frozenset(missing)
        v, u = sorted(missing)[0]
        super().__init__(f"Unsupported quantity {v} {u}. No verified evidence supports this figure.")


class UnsupportedMeasurement(ValueError):
    """Locations only. Do not include private prose in a student error or a log."""

    def __init__(self, locations):
        self.locations = locations
        super().__init__("Measured claims require a documented method, dataset and results.")


class ModelMeasurement(ValueError):
    def __init__(self):
        super().__init__("Model-generated measurement evidence is not authorized.")


_CITES = re.compile(r"\[(\d+(?:\s*,\s*\d+)*)\]")
_MEASURE = re.compile(
    r"\b(?:measured|observed|recorded|benchmarked|simulated)\b"
    r"|\b(?:measurements|benchmark|simulation|experiment|trial)\s+(?:showed|yielded|found|produced|achieved)\b",
    re.I,
)
_OWN = re.compile(
    r"\b(?:we|i|our(?: team)?|the students?|the authors? of this report)\s+"
    r"(?:(?:have|had|also|successfully|directly|personally|experimentally)\s+)*"
    r"(?:measured|observed|recorded|benchmarked|simulated|conducted|performed|obtained|achieved)\b"
    r"|\b(?:our|my|the students?['’]?)\s+(?:own\s+)?(?:field\s+|laboratory\s+|experimental\s+)?"
    r"(?:measurements?|survey|experiment|simulation|benchmark|trial|recordings?|observations?|test results?)\b",
    re.I,
)
_NON_RESULT = re.compile(
    r"\b(?:(?:will|would|could|may|might|should|must|can|to)\s+(?:then\s+)?be|"
    r"(?:was|were|is|are|has|have)\s+(?:not|never)\s*(?:been)?|"
    r"(?:was|were|is|are)\s+(?=measured\s+in\b))\s*"
    r"(?:measured|recorded|observed|benchmarked|simulated)\b"
    r"|\b(?:not|never)\s+(?:measured|observed|recorded|benchmarked|simulated)\b",
    re.I,
)
_CLAUSE = re.compile(
    r";\s+|,?\s+(?:but|whereas|while|and)\s+(?=(?:we|i|our|my|the students?|the study|the authors?)\b)",
    re.I,
)


def claim_parts(text):
    """Alternate sentences and separators so a repaired paragraph can be joined losslessly."""
    parts, start = [], 0
    for match in re.finditer(r"(?<=[.!?])(?:[ \t]*\[\d+(?:\s*,\s*\d+)*\])?(\s+)|(\n+)", text):
        cut = match.start(1) if match[1] else match.start()
        before = text[start:cut]
        if re.search(r"\b(?:Dr|Prof|Fig|Eq|e\.g|i\.e|et al|vs)\.$", before, re.I):
            continue
        parts.extend((before, text[cut:match.end()]))
        start = match.end()
    parts.append(text[start:])
    return parts


def _measurement(text):
    """A proposed or explicitly negated operation does not assert a completed run."""
    return bool(_MEASURE.search(_NON_RESULT.sub("", text)) or _OWN.search(text))


def _documented(notes, pairs):
    # Exclude illustrative values in the teaching text and empty section labels.
    fields = re.split(r"\b(methods?|datasets?|results?)\b", notes, flags=re.I)
    supplied = {}
    for name, value in zip(fields[1::2], fields[2::2]):
        value = value.strip(" \n\r\t:.,;-")
        if value and not re.search(
            r"\b(?:assume[d]?|hypothetical|illustrative|proposed|missing|none|unavailable|not (?:provided|available))\b",
            value, re.I,
        ):
            supplied[name.casefold().rstrip("s")] = value
    if not {"method", "dataset", "result"} <= supplied.keys():
        return False
    if re.search(r"\b(?:no|missing|without|not provided)\s+(?:methods?|datasets?|results?)\b", notes, re.I):
        return False
    return pairs <= quantities(supplied["result"])


def _compatible_measurement(segment, passage):
    """Reject a numeric collision across unrelated metrics or opposing directions.

    This is a local contradiction check. Full contextual entailment and the
    independent academic review still apply to cited statements.
    """
    from portal.claim_checks import concept_tokens

    def terms(text):
        tokens = set(concept_tokens(QUANTITY.sub(" ", strip_citations(text))))
        return {w for w in tokens if len(w) >= 3 and w.isalpha()}

    left, right = terms(segment), terms(passage)
    if ("rise" in left and "decrease" in right) or ("decrease" in left and "rise" in right):
        return False
    if re.search(r"\bsimulat\w*", passage, re.I) and re.search(
        r"\b(?:physical|on.site|field|laboratory|real.world)\b", segment, re.I
    ):
        return False
    common = {"measur", "measure", "measureme", "measurement", "observ", "record", "benchmark",
              "report", "publish", "author", "experiment", "trial", "simulate", "simulat", "simulation",
              "result", "find", "found", "show", "showed", "average", "mean", "sample", "test",
              "typically", "value", "rise", "decrease", "change", "researcher", "paper", "review"}

    def stems(words):
        return {w[:4].replace("y", "i") for w in words - common}

    a, b = stems(left), stems(right)
    return not a or not b or bool(a & b)


def _cited_pairs(segment, pairs, by_index, citations):
    published = set()
    for group in _CITES.findall(segment):
        for index in map(int, re.findall(r"\d+", group)):
            for url, available, passage in by_index.get(index, ()):
                for pair in pairs:
                    if pair not in available and not equivalent_quantity(pair, available):
                        continue
                    if _measurement(segment):
                        support = False
                        for part in claim_parts(passage)[::2]:
                            values = quantities(part)
                            if (pair in values or equivalent_quantity(pair, values)) and _compatible_measurement(segment, part):
                                support = True
                                break
                        if not support:
                            continue
                    published.add(pair)
                    citations.setdefault(pair, url)
    return published


def _claim_segments(block, text):
    if block[0] == "table" and block[1]:
        headers = block[1][0]
        for index, row in enumerate(block[1]):
            segment = " | ".join(map(str, row))
            pairs = quantities(segment)
            if index:
                for header, cell in zip(headers, row):
                    tag = re.search(rf"\(({table_units()})\)", str(header), re.I)
                    if tag:
                        pairs.update((number(n), unit(tag[1])) for n in
                                     re.findall(NUMBER, strip_citations(str(cell))))
            yield index, segment, pairs
    else:
        for index, sentence in enumerate(claim_parts(text)[::2]):
            for clause in _CLAUSE.split(sentence):
                yield index, clause, quantities(clause)


def _rounded_analysis_quantities(plan, result):
    """Accept prose values that correctly round a verified calculation to the stated precision."""
    if not result or result.get("type") != "chain":
        return ""
    from .subject_review import registry

    reg = registry()
    accepted = []
    groups = [plan.get("abstract", [])] + [blocks for _, _, blocks in plan.get("body", [])]
    for group in groups:
        for block in group:
            if block[0] == "p":
                text = str(block[1])
            elif block[0] == "table":
                text = " | ".join(str(c) for row in block[1] for c in row)
            else:
                continue
            text = strip_citations(text)
            matches = list(_EXTENDED_QUANTITY.finditer(text)) + list(QUANTITY.finditer(text))
            for match in matches:
                raw = match[1].replace(",", "").replace("−", "-")
                significant = len(raw.lstrip("+-").replace(".", "").lstrip("0"))
                if significant < 3:
                    continue
                shown = Decimal(raw)
                shown_unit = unit(match[3])
                for step in result["steps"]:
                    if step["unit"] == "1":
                        continue
                    target = "%" if shown_unit == "%" else match[3]
                    if step["unit"] == "dB":
                        if shown_unit != "db":
                            continue
                        converted = float(step["value"])
                    else:
                        try:
                            source_unit = "percent" if step["unit"] == "percent" else step["unit"]
                            target_unit = "percent" if target == "%" else target
                            converted = float(
                                (step["value"] * reg(source_unit)).to(target_unit).magnitude
                            )
                        except Exception:
                            continue
                    if not math.isfinite(converted):
                        continue
                    half = Decimal("0.5").scaleb(shown.as_tuple().exponent)
                    difference = abs(Decimal(str(converted)) - shown)
                    if difference <= half:
                        accepted.append(f"{raw} {match[3]}")
                        break
    return "\n".join(dict.fromkeys(accepted))


def _fraction_percentages(plan, result):
    """Recognize percentages equivalent to verified dimensionless probabilities and proportions."""
    if not result or result.get("type") != "chain":
        return ""
    fractional = re.compile(
        r"probabilit|prevalence|sensitivity|specificity|fraction|proportion|ratio|"
        r"efficien|rate|share|coefficient|recall|precision|accuracy|predictive|"
        r"likelihood|posterior|prior|yield|occupancy|utilization",
        re.I,
    )
    fractions = []
    for item in result["inputs"] + result["steps"]:
        label = str(item.get("label") or item.get("meaning") or "")
        value = float(item["value"])
        if item["unit"] == "1" and 0 <= value <= 1 and fractional.search(label):
            words = {
                w for w in re.findall(r"[a-z]{4,}", label.casefold())
                if w not in {"value", "rate", "initial", "final", "total", "assumed"}
            }
            acronym = "".join(w[0] for w in re.findall(r"[A-Za-z]+", label)).casefold()
            fractions.append((value * 100, words, item["symbol"], acronym))
    if not fractions:
        return ""

    accepted = []
    groups = [plan.get("abstract", [])] + [blocks for _, _, blocks in plan.get("body", [])]
    for group in groups:
        for block in group:
            if block[0] == "p":
                texts = [str(block[1])]
            elif block[0] == "table":
                texts = [" | ".join(str(c) for c in row) for row in block[1]]
            else:
                continue
            for text in texts:
                text = strip_citations(text)
                for match in QUANTITY.finditer(text):
                    if unit(match[3]) != "%":
                        continue
                    raw = match[1].replace(",", "").replace("−", "-")
                    shown = Decimal(raw)
                    half = Decimal("0.5").scaleb(shown.as_tuple().exponent)
                    for percent, words, symbol, acronym in fractions:
                        related = (
                            any(re.search(r"\b" + re.escape(w[:5]), text, re.I) for w in words)
                            or bool(re.search(r"(?<!\w)" + re.escape(symbol) + r"(?!\w)", text))
                            or (len(acronym) >= 2 and bool(
                                re.search(r"\b" + re.escape(acronym) + r"\b", text, re.I)
                            ))
                        )
                        if not related:
                            continue
                        difference = abs(Decimal(str(percent)) - shown)
                        if difference <= half + Decimal("0.000000001"):
                            accepted.append(f"{raw} {match[3]}")
                            break
    return "\n".join(dict.fromkeys(accepted))


def verify_claims(plan, notes, teaching=""):
    """Rebuild records from the draft at generation and rerender. No client proof is trusted."""
    from .evidence import active, trusted

    contract = active.get() or trusted(plan.get("evidenceContract"))
    if contract and contract.get("analysisSpec"):
        from .analysis_chain import evidence_text, solve, table_quantities

        # Recompute the signed specification instead of trusting stored numerical results.
        checked_result = solve(contract["analysisSpec"])
        checked = evidence_text(checked_result) + "\n" + table_quantities(checked_result)
        rounded = _rounded_analysis_quantities(plan, checked_result)
        percentages = _fraction_percentages(plan, checked_result)
        rounded = "\n".join(x for x in (rounded, percentages) if x)
        teaching = (teaching + "\n" + checked + ("\n" + rounded if rounded else "")).strip()
    original_notes = notes
    user_values = quantities(notes)
    teaching_values = quantities(teaching)
    notes = notes + "\n" + teaching
    supplied = user_values | teaching_values
    citations = {}
    passages = set()
    used = set()
    uncited_published = set()
    groups = [plan.get("abstract", [])] + [
        blocks for _, _, blocks in plan.get("body", [])
    ]
    sources = [b[3] for group in groups for b in group if b[0] == "ref" and len(b) > 3]
    if not sources:
        sources = [
            (re.findall(r"https://\S+", ref) or [""])[-1]
            for ref in plan.get("refs", [])
        ]
    if contract and contract.get("researchExpansion") and isinstance(plan.get("numericEvidence"), list):
        # The signed ledger already establishes figures cited from these passages. Dropping the
        # model's own record grants nothing: each figure still needs its citation in the sentence.
        held = {e.get("url") for e in contract.get("researchLedger") or [] if e.get("url") and e.get("passage")}
        plan["numericEvidence"] = [
            r for r in plan["numericEvidence"]
            if not (isinstance(r, dict) and r.get("basis") == "cited" and r.get("url") in held and not r.get("equation"))
        ]
    by_index = defaultdict(list)
    ledger_values = set()
    problems = {}
    occurrences = defaultdict(set)
    for entry in (contract or {}).get("researchLedger") or ():
        n = entry.get("citation")
        if entry.get("metadataStatus") != "verified":
            continue
        available = quantities(str(entry.get("passage") or ""))
        ledger_values.update(available)
        if (type(n) is int and 1 <= n <= len(sources) and entry.get("url")
                and entry["url"] == sources[n - 1] and not entry.get("periodMismatch")):
            by_index[n].append((entry["url"], available, str(entry.get("passage") or "")))
    for record in plan.get("numericEvidence", []):
        if not isinstance(record, dict):
            raise ValueError("Invalid evidence record.")
        basis = record.get("basis")
        if basis == "measured":
            raise ModelMeasurement()
        if basis == "cited":
            match = re.fullmatch(r"\[([1-9]\d*)\]", str(record.get("citation", "")))
            if (
                not match
                or int(match[1]) > len(sources)
                or not record.get("url")
                or sources[int(match[1]) - 1] != record.get("url")
            ):
                raise ValueError("Numeric evidence does not match the cited source.")
            from .academic import publication

            paper = publication(record["url"])
            passage = str(record.get("passage", "")).strip()
            if len(passage) < 24 or passage not in paper["abstract"]:
                raise ValueError("Missing exact supporting passage in DOI abstract.")
            if record.get("equation"):
                formula = record["equation"]
                if "=" not in formula or formula not in passage:
                    raise ValueError("Equation missing from verified passage.")
                passages.add(formula)
            else:
                pair = number(record.get("value")), unit(record.get("unit", ""))
                if pair not in quantities(passage):
                    raise ValueError("Quantity absent from supporting passage.")
                supplied.add(pair)
                citations[pair] = record["url"]
                by_index[int(match[1])].append((record["url"], {pair}, passage))
                ledger_values.add(pair)
            record["publication"] = {k:v for k,v in paper.items() if k != "abstract"}
        if basis == "computed":
            expr = str(record.get("derivation", "")).split("=")[0].strip()
            if len(expr) > 160 or not re.search(r"[+*/×÷−-]|tan|cos|sin", expr):
                raise ValueError(
                    "Provide a reproducible numeric expression for each computed value."
                )
            result = evaluate_numeric_expression(expr)
            shown = number(record.get("value"))
            if (
                result is None
                or not shown.is_finite()
                or abs(number(result) - shown)
                > Decimal("0.5").scaleb(shown.as_tuple().exponent)
            ):
                raise ValueError(
                    "The evidence calculation does not reproduce its result."
                )
            inputs = {number(m[0]) for m in re.finditer(NUMBER, expr)}
            if not inputs or inputs - {
                number(m[0]) for m in re.finditer(NUMBER, notes)
            }:
                raise ValueError("Calculation inputs must be supplied in the notes.")
            output_unit = unit(record["unit"])
            dimensions = {u for value,u in supplied if value in inputs}
            if len(dimensions) == 1 and output_unit not in dimensions and output_unit != "%" and "/" not in expr:
                raise ValueError("Calculation changes units without a checked conversion.")
            supplied.add((shown, output_unit))
    for gi, group in enumerate(groups):
        prose = " ".join(b[1] for b in group if b[0] == "p")
        for bi, block in enumerate(group):
            if block[0] in ("ref", "code"):
                continue
            if block[0] == "fig" and block[1] == "bar":
                check_chart(block[3], prose, notes)
            if block[0] == "eq":
                key = lambda s: re.sub(
                    r"\s+", "", normalize_math_and_prose(s, equation=True)
                )
                if key(block[1]) not in key(notes) and block[1] not in passages:
                    from .evidence import active, allowed_equations, equation_key

                    if equation_key(block[1]) not in allowed_equations(active.get()):
                        from .equation_check import verified_display

                        if not verified_display(
                            block[1], active.get(), plan, notes=notes, teaching=teaching
                        ):
                            raise ValueError(
                                f"Display equation is not documented in the notes or verified sources: {str(block[1])[:135]}"
                            )
            text = " ".join(str(x) for x in block[1:])
            if block[0] == "h":
                # Section numbers such as "2.4 Second ..." or "3.2 Minutes of ..." are not measurements.
                text = re.sub(r"^\s*\d+(?:\.\d+)*\.?\s+", "", text)
            for si, segment, pairs in _claim_segments(block, text):
                if not pairs:
                    continue
                used.update(pairs)
                personal = bool(_OWN.search(segment))
                published = set()
                if not personal and block[0] in ("p", "table", "fig"):
                    published = _cited_pairs(segment, pairs, by_index, citations)
                    supplied.update(published)
                occurrences[gi, bi, si].update(pairs - published)
                if block[0] in ("p", "table", "fig", "eq"):
                    for pair in pairs - published - user_values - teaching_values:
                        if pair in ledger_values or equivalent_quantity(pair, ledger_values):
                            uncited_published.add(pair)
                if not _measurement(segment):
                    continue
                unsupported = pairs - published
                if not unsupported or _documented(original_notes, unsupported):
                    continue
                # Unknown third-party quantities still use exact-passage recovery.
                # Never let another clause, a computed value or a teaching example
                # authorize a report of actual measurements.
                if personal or unsupported & supplied or any(
                    equivalent_quantity(pair, supplied) for pair in unsupported
                ):
                    problems.setdefault((gi, bi, si), set()).update(unsupported)
    if problems:
        raise UnsupportedMeasurement(problems)
    missing = used - supplied
    missing |= uncited_published
    converted = {}
    if extended_checks.get():
        for pair in sorted(missing):
            candidates = (
                user_values | teaching_values
                if pair in uncited_published else supplied
            )
            source = equivalent_quantity(pair, candidates)
            if source is not None:
                converted[pair] = source
        missing -= set(converted)
    if missing:
        raise UnsupportedQuantity(missing, {
            location: pairs & missing for location, pairs in occurrences.items() if pairs & missing
        })
    plan["quantitySources"] = [
        {
            "value": str(v),
            "unit": u,
            "source": (
                "draft notes" if (v, u) in user_values else
                "illustrative example" if (v, u) in teaching_values else
                citations[(v,u)] if (v,u) in citations else
                f"unit conversion from {converted[(v,u)][0]} {converted[(v,u)][1]}" if (v,u) in converted else "checked calculation"
            ),
        }
        for v, u in sorted(used)
    ]


def verify_example_edits(plan, original):
    """The sample editor changes prose and headings. Only trust server-built evidence."""

    def pages(p):
        return [p.get("abstract", [])] + [blocks for _, _, blocks in p["body"]]

    def fixed_blocks(page):
        return [b for b in page if b[0] not in ("p", "h")]

    def measurements(page):
        return quantities(" ".join(b[1] for b in page if b[0] in ("p", "h")))

    import json

    if len(pages(plan)) != len(pages(original)):
        raise ValueError("The example pages changed. Regenerate the example.")
    for edited, source in zip(pages(plan), pages(original)):
        if measurements(edited) - measurements(source):
            raise ValueError(
                "Unsupported quantity in the example. Keep the original values and units."
            )
        if json.dumps(fixed_blocks(edited), sort_keys=True) != json.dumps(
            fixed_blocks(source), sort_keys=True
        ):
            raise ValueError(
                "The worked example's figures, references, equations and tables must match its source."
            )
    if plan.get("refs") != original.get("refs") or plan.get("units") != original.get(
        "units"
    ):
        raise ValueError("Restore the example's references and units.")
    for field in ("quantitySources", "numericEvidence", "calculationResults"):
        plan.pop(field, None)
        if field in original:
            plan[field] = original[field]
