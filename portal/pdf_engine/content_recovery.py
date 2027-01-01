"""General content repairs that do not invent academic claims."""

from __future__ import annotations

import re

from . import paragraph_repair

_DEFINITION = re.compile(
    r"^(?:an?\s+|the\s+)?(.+?)\s+(?:is|are)\s+(?:defined|characterized|described)\s+as\b"
    r"|^(?:an?\s+|the\s+)?(.+?)\s+refers?\s+to\b",
    re.I,
)
_SUMMARY = re.compile(r"abstract|summary|conclusion|synthesis", re.I)
_FIGURE_REF = re.compile(r"\b(?:figure|fig\.|diagram|chart)\s*\d*\b", re.I)
_SDG_HEADING = re.compile(r"sustainable development", re.I)
_SDG_TITLES = (
    "no poverty", "zero hunger", "good health", "quality education", "gender equality",
    "clean water", "affordable and clean energy", "decent work", "industry innovation",
    "reduced inequalities", "sustainable cities", "responsible consumption", "climate action",
    "life below water", "life on land", "peace justice", "partnerships for the goals",
)


def selected_sdgs(data):
    """Return the SDG numbers the student selected, in order and without duplicates."""
    raw = data.get("sdgs") if isinstance(data, dict) else data
    if isinstance(raw, (list, tuple)):
        tokens = [str(item) for item in raw]
    else:
        tokens = re.findall(r"\b(?:1[0-7]|[1-9])\b", str(raw or ""))
        return list(dict.fromkeys(tokens))
    found = []
    for token in tokens:
        found.extend(re.findall(r"\b(?:1[0-7]|[1-9])\b", token))
    return list(dict.fromkeys(found))


def _subject(sentence):
    match = _DEFINITION.search(str(sentence or "").strip())
    if not match:
        return ""
    subject = (match.group(1) or match.group(2) or "").casefold()
    subject = re.sub(r"[^a-z0-9 ]+", " ", subject)
    words = [word[:-1] if word.endswith("s") and not word.endswith("ss") and len(word) > 3 else word
             for word in subject.split()]
    return " ".join(words)


def _norm_sentence(sentence):
    return " ".join(re.findall(r"\w+", re.sub(r"\[\d+(?:,\s*\d+)*\]", "", str(sentence).casefold())))


def _rewrite_paragraph(block, kept):
    remaining = " ".join(kept).strip()
    if len(remaining.split()) < 12:
        return block, False
    return ("p", remaining, *block[2:]), True


def drop_repeated_definitions(plan):
    """Drop a later sentence that defines a subject the report has already defined."""
    seen = set()
    changed = False
    for page in plan.get("body") or []:
        blocks = page[2] if isinstance(page, (list, tuple)) and len(page) > 2 else []
        heading = ""
        for index, block in enumerate(blocks):
            if block and block[0] == "h":
                heading = str(block[1])
                continue
            if not block or block[0] != "p" or _SUMMARY.search(heading + " " + str(page[0])):
                continue
            kept = []
            local = False
            for sentence in paragraph_repair.sentences(str(block[1])):
                subject = _subject(sentence)
                if subject and subject in seen:
                    local = True
                    continue
                if subject:
                    seen.add(subject)
                kept.append(sentence)
            if local:
                updated, ok = _rewrite_paragraph(block, kept)
                if ok:
                    blocks[index] = updated
                    changed = True
    return changed


def drop_exact_repeats(plan):
    """Drop a later sentence that repeats an earlier sentence word for word."""
    seen = set()
    changed = False
    for page in plan.get("body") or []:
        blocks = page[2] if isinstance(page, (list, tuple)) and len(page) > 2 else []
        heading = ""
        for index, block in enumerate(blocks):
            if block and block[0] == "h":
                heading = str(block[1])
                continue
            if not block or block[0] != "p" or _SUMMARY.search(heading + " " + str(page[0])):
                continue
            kept = []
            local = False
            for sentence in paragraph_repair.sentences(str(block[1])):
                key = _norm_sentence(sentence)
                if len(key.split()) >= 9 and key in seen:
                    local = True
                    continue
                if len(key.split()) >= 9:
                    seen.add(key)
                kept.append(sentence)
            if local:
                updated, ok = _rewrite_paragraph(block, kept)
                if ok:
                    blocks[index] = updated
                    changed = True
    return changed


def paragraph_text(plan):
    parts = []
    for page in plan.get("body") or []:
        for block in page[2] if isinstance(page, (list, tuple)) and len(page) > 2 else []:
            if block and block[0] == "p":
                parts.append(str(block[1]))
    return " ".join(parts)


def figure_numbers(plan):
    numbers = []
    number = 0
    for page in plan.get("body") or []:
        for block in page[2] if isinstance(page, (list, tuple)) and len(page) > 2 else []:
            if block and block[0] == "fig":
                number += 1
                numbers.append(number)
    return numbers


def missing_figure_references(plan):
    """Figure numbers that the prose never names."""
    text = paragraph_text(plan)
    missing = []
    for number in figure_numbers(plan):
        if not re.search(rf"\b(?:figure|fig\.|diagram|chart)\s*{number}\b", text, re.I):
            missing.append(number)
    if figure_numbers(plan) and not _FIGURE_REF.search(text):
        return figure_numbers(plan)
    return missing


def ensure_figure_references(plan):
    """Name each figure in the prose when the report never refers to it."""
    missing = set(missing_figure_references(plan))
    if not missing:
        return False
    changed = False
    number = 0
    for page in plan.get("body") or []:
        blocks = page[2] if isinstance(page, (list, tuple)) and len(page) > 2 else []
        for index, block in enumerate(blocks):
            if not block or block[0] != "fig":
                continue
            number += 1
            if number not in missing:
                continue
            sentence = f"Figure {number} shows the structure named in its caption."
            previous = blocks[index - 1] if index else None
            if previous and previous[0] == "p":
                text = str(previous[1]).rstrip()
                if not text.endswith((".", "!", "?")):
                    text += "."
                blocks[index - 1] = ("p", text + " " + sentence, *previous[2:])
            else:
                blocks.insert(index, ("p", sentence))
            changed = True
    return changed


def sdg_alignment_issue(plan, data):
    """Return a message when the SDG section does not name the required goals."""
    selected = selected_sdgs(data)
    for page in plan.get("body") or []:
        blocks = page[2] if isinstance(page, (list, tuple)) and len(page) > 2 else []
        heading = ""
        texts = []
        key_heading = ""
        for block in blocks:
            if block and block[0] == "h":
                if key_heading and _SDG_HEADING.search(key_heading):
                    issue = _sdg_text_issue(" ".join(texts), selected, key_heading)
                    if issue:
                        return issue
                heading = str(block[1])
                key_heading = heading
                texts = []
                continue
            if block and block[0] == "p":
                texts.append(str(block[1]))
        if key_heading and _SDG_HEADING.search(key_heading):
            issue = _sdg_text_issue(" ".join(texts), selected, key_heading)
            if issue:
                return issue
    return ""


def _sdg_text_issue(text, selected, heading):
    low = str(text or "").casefold()
    named = bool(re.search(r"\b(?:sdgs?|sustainable development goals?)\b", low))
    titles = any(title in re.sub(r"[^a-z0-9 ]+", " ", low) for title in _SDG_TITLES)
    if selected:
        missing = [
            number for number in selected
            if not re.search(rf"\b(?:sdg|goal|sustainable development goal)\s*{number}\b", low)
        ]
        if missing:
            labels = ", ".join("SDG " + number for number in missing)
            return (
                f'The section "{heading}" must name {labels} and justify the connection to this topic.'
            )
        return ""
    if named and (re.search(r"\b(?:sdg|goal|sustainable development goal)\s*(?:1[0-7]|[1-9])\b", low) or titles):
        return ""
    return (
        f'The section "{heading}" must name a Sustainable Development Goal and justify the connection to this topic.'
    )


def prepare_generated_plan(plan, data=None):
    """Apply the mechanical content repairs that keep a generated report internally consistent."""
    changed = drop_repeated_definitions(plan)
    changed = drop_exact_repeats(plan) or changed
    changed = ensure_figure_references(plan) or changed
    return changed
