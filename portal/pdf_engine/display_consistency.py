"""Normalize generated display notation and qualify unsupported acceptance claims."""

import re

_SUP = str.maketrans("234", "²³⁴")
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


def display_notation(text: str) -> str:
    def normalize(part):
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
        return _CARET.sub(lambda m: m[1].translate(_SUP), part)

    return "".join(
        part if i % 2 else normalize(part)
        for i, part in enumerate(_URL.split(text))
    )


def normalize_generated_display(plan: dict, supplied: str = "") -> None:
    illustrative = bool(plan.get("workedFormula"))
    qualify = illustrative and not _LIMIT_TERMS.search(supplied or "")

    def prose(text):
        text = display_notation(text)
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

    groups = [plan.get("abstract", [])] + [page[2] for page in plan.get("body", [])]
    for group in groups:
        for i, block in enumerate(group):
            if block[0] == "p":
                group[i] = (block[0], prose(block[1]), *block[2:])
            elif block[0] == "eq" and isinstance(block[1], str):
                group[i] = (block[0], display_notation(block[1]), *block[2:])
            elif block[0] == "table":
                for row in block[1]:
                    for j, cell in enumerate(row):
                        if isinstance(cell, str):
                            row[j] = display_notation(cell)

    units = plan.get("units")
    if isinstance(units, list):
        for i, row in enumerate(units):
            if isinstance(row, (list, tuple)) and len(row) == 3 and isinstance(row[1], str):
                updated = list(row)
                updated[1] = display_notation(row[1])
                units[i] = tuple(updated) if isinstance(row, tuple) else updated
