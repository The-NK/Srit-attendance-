"""General content repairs that do not invent academic claims."""

from __future__ import annotations

import re

from . import paragraph_repair, verified_analysis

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
_SDG_NAMES = (
    "No Poverty",
    "Zero Hunger",
    "Good Health and Well-being",
    "Quality Education",
    "Gender Equality",
    "Clean Water and Sanitation",
    "Affordable and Clean Energy",
    "Decent Work and Economic Growth",
    "Industry, Innovation and Infrastructure",
    "Reduced Inequalities",
    "Sustainable Cities and Communities",
    "Responsible Consumption and Production",
    "Climate Action",
    "Life Below Water",
    "Life on Land",
    "Peace, Justice and Strong Institutions",
    "Partnerships for the Goals",
)
_SENSITIVITY_HEADING = re.compile(r"\b(?:sensitivity|parametric)\b", re.I)
_SENSITIVITY_CLAIM = re.compile(
    r"\b(?:sensitivity|parametric)\s+(?:analys[ie]s|study|studies|calculations?|results?|evaluations?|assessments?)\s+"
    r"(?:indicate[sd]?|show(?:s|ed|n)?|demonstrate[sd]?|reveal(?:s|ed)?|confirm(?:s|ed)?|establish(?:es|ed)?|suggest(?:s|ed)?)\b",
    re.I,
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


def _fixed_sentences(plan, fixed):
    for page in plan.get("body") or []:
        for block in page[2] if isinstance(page, (list, tuple)) and len(page) > 2 else []:
            if fixed(block):
                yield from paragraph_repair.sentences(str(block[1]))


def drop_repeated_definitions(plan):
    """Drop a later sentence that defines a subject the report has already defined."""
    fixed = verified_analysis.guard(plan)
    # Verified analysis keeps its wording, so an earlier copy elsewhere is the one to drop.
    seen = {_subject(s) for s in _fixed_sentences(plan, fixed)} - {""}
    changed = False
    for page in plan.get("body") or []:
        blocks = page[2] if isinstance(page, (list, tuple)) and len(page) > 2 else []
        heading = ""
        for index, block in enumerate(blocks):
            if block and block[0] == "h":
                heading = str(block[1])
                continue
            if not block or block[0] != "p" or fixed(block) or _SUMMARY.search(heading + " " + str(page[0])):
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
    fixed = verified_analysis.guard(plan)
    seen = {k for k in map(_norm_sentence, _fixed_sentences(plan, fixed)) if len(k.split()) >= 9}
    changed = False
    for page in plan.get("body") or []:
        blocks = page[2] if isinstance(page, (list, tuple)) and len(page) > 2 else []
        heading = ""
        for index, block in enumerate(blocks):
            if block and block[0] == "h":
                heading = str(block[1])
                continue
            if not block or block[0] != "p" or fixed(block) or _SUMMARY.search(heading + " " + str(page[0])):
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


_FIGURE_LIST = re.compile(
    r"\b(?:figures|figs\.|diagrams|charts)\s*(\d{1,2}(?:\s*(?:,|and|&|or|to|through|[-–])\s*(?:and\s+)?\d{1,2})*)\b",
    re.I,
)


def listed_figures(text):
    """Figure numbers named together, as in "Figures 2 and 3" or "Figures 1–3"."""
    found = set()
    for match in _FIGURE_LIST.finditer(str(text or "")):
        numbers = [int(n) for n in re.findall(r"\d+", match[1])]
        found.update(numbers)
        for a, b in re.findall(r"(\d+)\s*(?:to|through|[-–])\s*(\d+)", match[1], re.I):
            if 0 < int(b) - int(a) <= 20:
                found.update(range(int(a), int(b) + 1))
    return found


def missing_figure_references(plan):
    """Figure numbers that the prose never names."""
    text = paragraph_text(plan)
    listed = listed_figures(text)
    missing = []
    for number in figure_numbers(plan):
        if number not in listed and not re.search(rf"\b(?:figure|fig\.|diagram|chart)\s*{number}\b", text, re.I):
            missing.append(number)
    if figure_numbers(plan) and not listed and not _FIGURE_REF.search(text):
        return figure_numbers(plan)
    return missing


def _verified_analysis(plan, block):
    """Verified analysis paragraphs must stay verbatim, so nothing may be appended to them."""
    return verified_analysis.guard(plan)(block)


def ensure_figure_references(plan):
    """Name each figure in the prose when the report never refers to it."""
    missing = set(missing_figure_references(plan))
    if not missing:
        return False
    changed = False
    number = 0
    for page in plan.get("body") or []:
        blocks = page[2] if isinstance(page, (list, tuple)) and len(page) > 2 else []
        index = -1
        while index + 1 < len(blocks):
            index += 1
            block = blocks[index]
            if not block or block[0] != "fig":
                continue
            number += 1
            if number not in missing:
                continue
            sentence = f"Figure {number} shows the structure named in its caption."
            previous = blocks[index - 1] if index else None
            if previous and previous[0] == "p" and not _verified_analysis(plan, previous):
                text = str(previous[1]).rstrip()
                if not text.endswith((".", "!", "?")):
                    text += "."
                blocks[index - 1] = ("p", text + " " + sentence, *previous[2:])
            else:
                blocks.insert(index, ("p", sentence))
                index += 1  # Step past the figure so it is counted once.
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


def _topic(plan, data):
    if isinstance(data, dict):
        topic = str(data.get("input") or data.get("topicInput") or "").strip()
        if topic:
            return topic
    return str(plan.get("title") or "this topic").strip() or "this topic"


def ensure_sdg_alignment(plan, data=None):
    """Name each selected SDG in the SDG section and state why it belongs to this topic."""
    selected = selected_sdgs(data if data is not None else {})
    if not selected or not sdg_alignment_issue(plan, {"sdgs": selected}):
        return False
    topic = _topic(plan, data)
    fixed = verified_analysis.guard(plan)
    changed = False
    for page in plan.get("body") or []:
        blocks = page[2] if isinstance(page, (list, tuple)) and len(page) > 2 else []
        heading = ""
        paragraph = None
        for index, block in enumerate(blocks):
            if block and block[0] == "h":
                if heading and _SDG_HEADING.search(heading) and paragraph is not None:
                    changed = _name_missing_sdgs(blocks, paragraph, selected, topic) or changed
                heading = str(block[1])
                paragraph = None
                continue
            if block and block[0] == "p" and heading and _SDG_HEADING.search(heading) and not fixed(block):
                paragraph = index
        if heading and _SDG_HEADING.search(heading) and paragraph is not None:
            changed = _name_missing_sdgs(blocks, paragraph, selected, topic) or changed
    return changed


def _name_missing_sdgs(blocks, index, selected, topic):
    text = str(blocks[index][1])
    missing = [
        number for number in selected
        if not re.search(rf"\b(?:sdg|goal|sustainable development goal)\s*{number}\b", text, re.I)
    ]
    if not missing:
        return False
    named = []
    for number in missing:
        title = _SDG_NAMES[int(number) - 1]
        named.append(f"SDG {number}, {title}")
    goals = named[0] if len(named) == 1 else ", ".join(named[:-1]) + " and " + named[-1]
    if missing == ["9"]:
        sentence = (
            f"This report addresses {goals}, because {topic} depends on the technical infrastructure "
            "and innovation capacity that this goal covers."
        )
    elif len(missing) == 1:
        sentence = (
            f"This report addresses {goals} because that goal covers conditions that shape {topic}."
        )
    else:
        sentence = (
            f"This report addresses {goals} because those goals cover conditions that shape {topic}."
        )
    blocks[index] = ("p", text.rstrip() + " " + sentence, *blocks[index][2:])
    return True


def _sensitivity_heading(text):
    cleaned = re.sub(
        r"\s*(?:,|and|&)\s*(?:sensitivity|parametric)(?:\s+(?:analysis|study|studies|metrics))?",
        "",
        str(text or ""),
        flags=re.I,
    )
    cleaned = re.sub(r"\b(?:sensitivity|parametric)\s+(?:analysis|study|studies)\b", "", cleaned, flags=re.I)
    cleaned = re.sub(r"\s{2,}", " ", cleaned).strip(" -:,")
    return cleaned if re.search(r"[A-Za-z]{4,}", cleaned) else "Scope of the Analysis"


def drop_unverified_sensitivity(plan):
    """Remove a sensitivity claim or heading when the verified analysis did not calculate one."""
    from . import analysis_chain

    academic = plan.get("academicPlan") if isinstance(plan.get("academicPlan"), dict) else {}
    analysis = academic.get("analysis")
    if analysis_chain.has_sensitivity(analysis):
        return False
    changed = False
    fixed = verified_analysis.guard(plan)
    for page in plan.get("body") or []:
        blocks = page[2] if isinstance(page, (list, tuple)) and len(page) > 2 else []
        if isinstance(page, list) and page and _SENSITIVITY_HEADING.search(str(page[0])) and not re.search(
            r"limit|scope", str(page[0]), re.I
        ):
            page[0] = _sensitivity_heading(page[0])
            changed = True
        for index, block in enumerate(blocks):
            if block and block[0] == "h" and _SENSITIVITY_HEADING.search(str(block[1])) and not re.search(
                r"limit|scope", str(block[1]), re.I
            ):
                prefix = re.match(r"^(?:\d+(?:\.\d+)*\.?\s+)?", str(block[1])).group(0)
                blocks[index] = ("h", prefix + _sensitivity_heading(str(block[1])[len(prefix):]), *block[2:])
                changed = True
                continue
            if not block or block[0] != "p" or fixed(block):
                continue
            kept = [
                sentence for sentence in paragraph_repair.sentences(str(block[1]))
                if not _SENSITIVITY_CLAIM.search(sentence)
            ]
            if len(kept) == len(paragraph_repair.sentences(str(block[1]))):
                continue
            remaining = " ".join(kept).strip()
            if len(remaining.split()) < 12:
                continue
            blocks[index] = ("p", remaining, *block[2:])
            changed = True
    return changed


def _listing_key(text):
    return " ".join(re.findall(r"[a-z0-9]+", str(text or "").casefold().replace("_", " ")))


def _code_listings(plan):
    found = []
    for page in plan.get("body") or []:
        blocks = page[2] if isinstance(page, (list, tuple)) and len(page) > 2 else []
        for block in blocks:
            if block and block[0] == "code" and len(_listing_key(block[1]).split()) >= 8:
                found.append(str(block[1]))
    return found


def _echoes_listing(paragraph, listings):
    key = _listing_key(paragraph)
    return any(_listing_key(code) in key for code in listings)


def _execution_note(code):
    """Describe the executed listing without copying the program into prose."""
    from .code_evidence import check_code

    checked = check_code(code)
    output = " ".join(str(item) for item in (checked.get("output") or []) if str(item).strip())
    if checked.get("status") != "executed" or not output:
        return ""
    return (
        "The program listing is shown in the code block rather than repeated as prose. "
        f"Executing that listing produced this checked output: {output}."
    )


def drop_code_echoes(plan):
    """Remove prose that repeats a code listing, including a listing cleaned into spaced identifiers."""
    listings = _code_listings(plan)
    if not listings:
        return False
    changed = False
    fixed = verified_analysis.guard(plan)
    for page in plan.get("body") or []:
        blocks = page[2] if isinstance(page, (list, tuple)) and len(page) > 2 else None
        if not isinstance(blocks, list):
            continue
        index = 0
        while index < len(blocks):
            block = blocks[index]
            if not block or block[0] != "p" or not _echoes_listing(block[1], listings) or fixed(block):
                index += 1
                continue
            matched = next(code for code in listings if _listing_key(code) in _listing_key(block[1]))
            heading_start = index
            while heading_start > 0 and not (blocks[heading_start] and blocks[heading_start][0] == "h"):
                heading_start -= 1
            heading_end = index + 1
            while heading_end < len(blocks) and not (blocks[heading_end] and blocks[heading_end][0] == "h"):
                heading_end += 1
            other_prose = any(
                blocks[j] and blocks[j][0] == "p" and j != index and len(str(blocks[j][1]).split()) >= 12
                for j in range(heading_start, heading_end)
            )
            note = "" if other_prose else _execution_note(matched)
            if note:
                blocks[index] = ("p", note, *block[2:])
                index += 1
            else:
                del blocks[index]
            changed = True
    return changed


def prepare_generated_plan(plan, data=None):
    """Apply the mechanical content repairs that keep a generated report internally consistent."""
    changed = drop_code_echoes(plan)
    changed = drop_repeated_definitions(plan) or changed
    changed = drop_exact_repeats(plan) or changed
    changed = ensure_figure_references(plan) or changed
    changed = ensure_sdg_alignment(plan, data) or changed
    changed = drop_unverified_sensitivity(plan) or changed
    return changed
