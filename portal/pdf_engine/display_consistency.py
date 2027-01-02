"""Normalize generated display notation and qualify unsupported acceptance claims."""

import re

_SUP = str.maketrans("234", "²³⁴")
_SUP_INT = str.maketrans("-0123456789", "⁻⁰¹²³⁴⁵⁶⁷⁸⁹")
_SCI_POWER = re.compile(r"(?<!\d)(10)\^\((-?\d{1,3})\)|(?<!\d)(10)\^(-?\d{1,3})(?![\w.])")
_LONG_PI = re.compile(r"\b3\.14159265358979\d*\b")
_OLD_SI_NOTE = (
    "Inputs given in prefixed or non-SI units (such as nm or eV) are substituted in SI units."
)
_NEW_SI_NOTE = (
    "Inputs given in prefixed or non-SI units are converted to coherent SI units before substitution."
)
_NUM_SLASH_UNIT = re.compile(
    r"(\d+(?:\.\d+)?)\s*/\s*(s|min|hr|h|yr|day|d|m|cm|mm|km|kg|g|L|mL|m²|m³|kW|W|kWh)\b"
)
_ENG_DISCIPLINE = re.compile(
    r"\b(?:engineering|mechanical|electrical|civil|structural|thermal|electronics|robotics|aerospace|chemical)\b",
    re.I,
)
_URL = re.compile(r"(https?://\S+)")
_UNIT = re.compile(
    r"(?<![\w.])(mm|cm|km|nm|µm|μm|m)"
    r"\^\{?([234])\}?(?![\w^])"
)
# Bare digits are ambiguous identifiers (for example m2) unless used as a measured unit.
_BARE_UNIT = re.compile(
    r"(?<![\w.])(\d+(?:\.\d+)?\s*)(mm|cm|km|nm|µm|μm|m)([234])(?![\w^])"
)
_PAREN_UNIT = re.compile(r"\((mm|cm|km|nm|µm|μm|m)([234])\)")
_CELL_UNIT = re.compile(r"(mm|cm|km|nm|µm|μm|m)([234])")
_CARET = re.compile(r"(?<=[A-Za-z0-9)])\^([234])(?![\w.])")
_LE = re.compile(r"(?<![<=>])<=(?![=>])")
_GE = re.compile(r"(?<![<=>])>=(?![=>])")

_LIMIT_TERMS = re.compile(
    r"\b(?:allowable|permissible|acceptance|yield strength|design limit)\b", re.I
)
_ACCEPTANCE = re.compile(
    r"\b(?:allowable|permissible|safe|safety|acceptance)\b"
    r"[^.!?]{0,65}\b(?:limits?|stress(?:es)?|strength|criteria|criterion|thresholds?|values?)\b",
    re.I,
)
_CURRENT = re.compile(
    r"\b(?:this|the|these|our)\s+"
    r"(?:(?:computed|calculated|illustrative|resulting|obtained)\s+)?"
    r"(?:result|results|value|values|stress|calculation|analysis|example)\b",
    re.I,
)
_SUCCESS = re.compile(
    r"\b(?:confirms?|confirmed|demonstrates?|proves?|satisfies|meets|complies|"
    r"is safe|are safe|remains? (?:well )?within|is (?:well )?within|are (?:well )?within)\b",
    re.I,
)
_QUALIFIED = re.compile(
    r"\b(?:not|never|cannot|whether|if|unless|must|should|would|could|requires?)\b",
    re.I,
)


_TYPOS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\ba accessible\b", re.I), "an accessible"),
    (re.compile(r"\bdevelop development\b", re.I), "develop"),
    (re.compile(r"\bparasitical\b", re.I), "parasitic"),
    (re.compile(r"\bexpenses manifolds\b", re.I), "expenses manifold"),
)


def _keep_first_case(match: re.Match[str], repl: str) -> str:
    src = match.group(0)
    return repl[:1].upper() + repl[1:] if src[:1].isupper() else repl


def display_notation(text: str, *, rich_sup: bool = True) -> str:
    def normalize(part):
        part = part.replace(_OLD_SI_NOTE, _NEW_SI_NOTE)
        part = _LONG_PI.sub("3.1416", part)
        if rich_sup:
            part = _SCI_POWER.sub(
                lambda m: (m[1] or m[3]) + (m[2] or m[4]).translate(_SUP_INT),
                part,
            )
        part = _UNIT.sub(lambda m: m[1] + m[2].translate(_SUP), part)
        part = _BARE_UNIT.sub(
            lambda m: m[1] + m[2] + m[3].translate(_SUP), part
        )
        part = _PAREN_UNIT.sub(
            lambda m: "(" + m[1] + m[2].translate(_SUP) + ")", part
        )
        part = _CELL_UNIT.sub(
            lambda m: m[1] + m[2].translate(_SUP), part
        ) if _CELL_UNIT.fullmatch(part.strip()) else part
        part = _NUM_SLASH_UNIT.sub(lambda m: f"{m[1]}\u00a0/\u00a0{m[2]}", part)
        part = _LE.sub("≤", part)
        part = _GE.sub("≥", part)
        part = _CARET.sub(lambda m: m[1].translate(_SUP), part)
        for pat, repl in _TYPOS:
            part = pat.sub(lambda m, r=repl: _keep_first_case(m, r), part)
        return part

    return "".join(
        part if i % 2 else normalize(part)
        for i, part in enumerate(_URL.split(text))
    )


_POSITION_REFERENCE = re.compile(
    r"\b(?P<noun>code|implementation|listing|snippet|program|figure|diagram|table)\b"
    r"(?:\s+(?:provided|shown|given|presented|listed|displayed|included|illustrated|depicted))?"
    r"\s+(?P<direction>below|above)\b",
    re.I,
)
_REFERENCE_KIND = {
    "code": "code", "implementation": "code", "listing": "code", "snippet": "code", "program": "code",
    "figure": "fig", "diagram": "fig", "table": "table",
}


def correct_position_references(groups: list, fixed=lambda block: False) -> None:
    """Point "below" or "above" at the side where the unnumbered code, figure or table actually is."""
    order = [(g, i) for g, group in enumerate(groups) for i in range(len(group))]
    for position, (g, i) in enumerate(order):
        block = groups[g][i]
        if block[0] != "p" or fixed(block):
            continue

        def kinds(span):
            return {groups[h][j][0] for h, j in span}

        earlier, later = kinds(order[:position]), kinds(order[position + 1:])

        def point(match):
            kind = _REFERENCE_KIND[match["noun"].lower()]
            stated = match["direction"].lower()
            if stated == "below" and kind not in later and kind in earlier:
                corrected = "above"
            elif stated == "above" and kind not in earlier and kind in later:
                corrected = "below"
            else:
                return match[0]
            if match["direction"][0].isupper():
                corrected = corrected.capitalize()
            return match[0][:match.start("direction") - match.start()] + corrected

        groups[g][i] = (block[0], _POSITION_REFERENCE.sub(point, str(block[1])), *block[2:])


def normalize_generated_display(plan: dict, supplied: str = "") -> None:
    illustrative = bool(plan.get("workedFormula"))
    qualify = illustrative and not _LIMIT_TERMS.search(supplied or "")

    def _dedupe_adjacent_sentences(text: str) -> str:
        parts = re.split(r"(?<=[.!?])(\s+)", text)
        kept: list[str] = []
        prev_key = ""
        for i in range(0, len(parts), 2):
            sent = parts[i]
            sep = parts[i + 1] if i + 1 < len(parts) else ""
            key = re.sub(r"\s+", " ", sent.strip()).casefold()
            if len(key) >= 25 and key == prev_key:
                continue
            kept.append(sent)
            if sep:
                kept.append(sep)
            prev_key = key
        return "".join(kept).rstrip()

    def prose(text):
        text = _dedupe_adjacent_sentences(display_notation(text))
        if not qualify:
            return text
        parts = re.split(r"(?<=[.!?])(\s+)", text)
        for i in range(0, len(parts), 2):
            sentence = parts[i]
            if (
                _ACCEPTANCE.search(sentence)
                and _CURRENT.search(sentence)
                and _SUCCESS.search(sentence)
                and not _QUALIFIED.search(sentence)
            ):
                replacement = (
                    "The illustrative result must be compared with a documented "
                    "acceptance limit before any conclusion about compliance can be made."
                )
                # Preserve a preceding calculation when only a relative clause
                # makes the unsupported acceptance claim.
                relative = re.search(r",\s+which\s+", sentence, re.I)
                if relative and "=" in sentence[:relative.start()]:
                    prefix = sentence[:relative.start()]
                    if not _SUCCESS.search(prefix) and not _ACCEPTANCE.search(prefix):
                        replacement = prefix + ". " + replacement
                parts[i] = replacement
        return "".join(parts)

    from .research_ledger import clean_reference_text

    disciplines = " ".join(str(x) for x in (plan.get("academicPlan") or {}).get("disciplines") or [])
    is_non_eng = bool(disciplines.strip()) and not _ENG_DISCIPLINE.search(disciplines)

    def clean_table_title(title: str) -> str:
        t = display_notation(title, rich_sup=False)
        if is_non_eng:
            t = re.sub(r"^Engineering Challenges\b", "Key Challenges", t)
            t = re.sub(r"\bTechnical Mitigations\b", "Practical Mitigations", t)
        return t

    groups = [plan.get("abstract", [])] + [page[2] for page in plan.get("body", [])]
    from .verified_analysis import guard

    fixed = guard(plan)
    correct_position_references(groups, fixed)
    for group in groups:
        for i, block in enumerate(group):
            if block[0] == "p":
                # Verified analysis takes notation changes only; every gate compares that form.
                group[i] = (block[0], display_notation(block[1]) if fixed(block) else prose(block[1]), *block[2:])
            elif block[0] == "eq" and isinstance(block[1], str):
                group[i] = (block[0], display_notation(block[1]), *block[2:])
            elif block[0] == "table":
                for row in block[1]:
                    for j, cell in enumerate(row):
                        if isinstance(cell, str):
                            row[j] = display_notation(cell, rich_sup=False)
                if len(block) >= 4 and isinstance(block[3], str):
                    updated = list(block)
                    updated[3] = clean_table_title(block[3])
                    group[i] = tuple(updated) if isinstance(block, tuple) else updated
            elif block[0] == "ref" and len(block) >= 3 and isinstance(block[2], str):
                updated = list(block)
                updated[2] = clean_reference_text(block[2])
                group[i] = tuple(updated) if isinstance(block, tuple) else updated

    refs = plan.get("refs")
    if isinstance(refs, list):
        plan["refs"] = [clean_reference_text(r) if isinstance(r, str) else r for r in refs]

    units = plan.get("units")
    if isinstance(units, list):
        for i, row in enumerate(units):
            if isinstance(row, (list, tuple)) and len(row) == 3 and isinstance(row[1], str):
                updated = list(row)
                updated[1] = display_notation(row[1])
                units[i] = tuple(updated) if isinstance(row, tuple) else updated

    body = plan.get("body", [])
    for idx in range(1, len(body)):
        page = body[idx]
        prev = body[idx - 1]
        if (
            isinstance(page, (list, tuple)) and len(page) >= 3
            and isinstance(prev, (list, tuple)) and len(prev) >= 3
            and str(page[0]).strip().endswith("(continued)")
        ):
            prev_heads = {
                str(b[1]).strip().casefold()
                for b in prev[2]
                if b and b[0] == "h" and isinstance(b[1], str)
            }
            if prev_heads:
                page[2][:] = [
                    b for b in page[2]
                    if not (b and b[0] == "h" and str(b[1]).strip().casefold() in prev_heads)
                ]

    from . import diagram_semantics

    subject = f"{plan.get('title', '')}. {(plan.get('generatedFor') or {}).get('input', '')}"
    method = str((plan.get("academicPlan") or {}).get("method") or "")
    for page in body:
        if not isinstance(page, (list, tuple)) or len(page) < 3:
            continue
        blocks = page[2]
        page_prose = " ".join(str(b[1]) for b in blocks if b and b[0] == "p")
        for i, block in enumerate(blocks):
            if (
                block
                and block[0] == "fig"
                and len(block) >= 4
                and block[1] == "architecture"
                and isinstance(block[3], dict)
                and any(isinstance(e, dict) and e.get("type") == "feedback" for e in block[3].get("edges") or [])
            ):
                corrected, removed = diagram_semantics.correct_edges(block[3], subject, method, page_prose)
                if corrected != block[3]:
                    caption = diagram_semantics.caption_without_loop(block[2], corrected) if removed else block[2]
                    updated = list(block)
                    updated[2] = caption
                    updated[3] = corrected
                    blocks[i] = tuple(updated) if isinstance(block, tuple) else updated
