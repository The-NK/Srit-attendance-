"""Deterministic checks for flaws that layout and format checks do not see.

They read only the finished report and its recorded evidence, so the scorecard can apply them to any
export, including one that an earlier review accepted.
"""

import re

from portal.claim_checks import _FILLER, concept_tokens

_SUMMARY = re.compile(r"abstract|summary|conclusion|concluding|synthesis", re.I)
_FRAMING = re.compile(r"introduction|overview|objective|scope", re.I)
_EMPTY = re.compile(
    r"^(?:this|these|such|it|overall|together|collectively|thus|therefore|ultimately)\b[^.]{0,60}?"
    r"\b(?:underscor\w*|highlight\w*|emphasi[sz]\w*|reflect\w*|illustrat\w*|demonstrat\w*|show\w*)\b[^.]{0,30}?"
    r"\b(?:the )?(?:importance|significance|complexity|need|multifaceted|intricate|interplay|complex|broader|"
    r"crucial|vital|critical role|dynamic nature)\b", re.I)
_GENERIC = re.compile(r"\b(?:multifaceted (?:nature|approach|dimensions?|framework)|intricate interplay|complex interplay|nuanced understanding|"
                      r"holistic (?:approach|understanding)|paves? the way|rich tapestry|ever-evolving|"
                      r"in the realm of|a myriad of|delves? into)\b", re.I)
_AIM = re.compile(
    r"\b(?:aims?|aimed|aiming|objectives?|goals?|purpose|intends?|intention|seeks?|sets? out|meant to|designed to|"
    r"focus(?:es)? on)\b|\b(?:this|the present|our)\s+(?:\w+\s+){0,2}(?:study|report|project|analysis|work|"
    r"investigation|seminar)\s+(?:will\s+)?\w+|\b(?:will|shall)\s+(?:be\s+)?\w+|"
    r"^(?:first(?:ly)?|second(?:ly)?|third(?:ly)?|finally|also)?,?\s*to\s+\w+", re.I)
_METHOD_HEADING = re.compile(r"^\s*(?:chapter\s+)?(?:\d+(?:\.\d+)*[.:]?\s+)?(?:research\s+|proposed\s+|design\s+)?"
                             r"(?:methodology|methods?)\b", re.I)
_WORKED = re.compile(r"\bworked (?:numerical |calculation |design )?example\b", re.I)
_CITE = re.compile(r"\s*\[\d+(?:\s*,\s*\d+)*\]")


def _rows(plan):
    """(heading, paragraph) for body prose."""
    from . import evidence

    out = []
    for group, name, blocks in evidence.blocks(plan):
        if not group:
            continue
        heading = name
        for b in blocks:
            if b and b[0] == "h":
                heading = str(b[1])
            elif b and b[0] == "p":
                out.append((f"{name} / {heading}" if heading != name else name, heading, str(b[1])))
    return out


def _short(text):
    words = text.split()
    return " ".join(words[:14]) + ("…" if len(words) > 14 else "")


def restated_points(plan, fixed=()):
    """Sentences that make a point an earlier body paragraph already made."""
    from .paragraph_repair import sentences

    common = set(concept_tokens(f"{plan.get('title', '')} {(plan.get('generatedFor') or {}).get('input', '')}"))
    seen, out = [], []
    for i, (where, _, text) in enumerate(_rows(plan)):
        if _SUMMARY.search(where) or _FRAMING.search(where) or text[:40] in fixed:
            continue
        for s in sentences(text):
            if "=" in s:
                continue
            mine = set(concept_tokens(_CITE.sub("", s))) - common
            if len(mine) < 8:
                continue
            if any(j != i and len(mine & old) / min(len(mine), len(old)) >= 0.7 for j, old in seen):
                out.append(s)
            seen.append((i, mine))
    return out


def empty_sentences(plan):
    from .paragraph_repair import sentences

    return [s for where, _, text in _rows(plan) if not _SUMMARY.search(where) for s in sentences(text)
            if _EMPTY.search(s) or _FILLER.search(s) or _GENERIC.search(s)]


def audit(plan, contract=None):
    """{category: [(penalty, finding)]}."""
    from . import analysis_chain, analysis_validity, diagram_semantics, evidence, paragraph_repair as pr

    found = {}

    def add(category, penalty, message):
        found.setdefault(category, []).append((round(penalty, 2), message))

    contract = contract or {}
    rows = _rows(plan)
    sources = {str(e.get("citation") or i): e for i, e in enumerate(contract.get("researchLedger") or [], 1)
               if isinstance(e, dict)}

    analysis = None
    if contract.get("analysisSpec"):
        try:
            analysis = analysis_chain.solve(contract["analysisSpec"])
        except (ValueError, TypeError, KeyError, ArithmeticError):
            analysis = None
    fixed = {p[:40] for p in (analysis or {}).get("paragraphs") or []}
    repeats = restated_points(plan, fixed)
    if len(repeats) >= 2:
        add("technical_depth", min(3.0, 0.5 * len(repeats)),
            f'{len(repeats)} sentences restate points made earlier, for example: "{_short(repeats[0])}"')
    empty = empty_sentences(plan)
    if len(empty) >= 2:
        add("technical_depth", min(2.5, 0.4 * len(empty)),
            f'{len(empty)} sentences offer generic commentary, for example: "{_short(empty[0])}"')

    sections, before = {}, {}
    loose = []
    for where, heading, text in rows:
        sections.setdefault((where, heading), []).append(text)
        parts = pr.sentences(text)
        ref = pr.dangling_reference(parts, 0, before.get(where, "")) if parts else ""
        if ref:
            loose.append(ref)
        before[where] = text
    if loose:
        add("academic_presentation", min(1.5, 0.5 * len(loose)),
            f'A paragraph opens with "{loose[0]}" although nothing before it supplies the reference.')
    for (_, heading), texts in sections.items():
        if pr.role_issue(heading, " ".join(texts)):
            add("academic_presentation", 1.0, f'The section "{heading}" does not do what its heading promises.')
        elif pr._ROLE_AIM.match(heading) and not any(_AIM.search(s) for t in texts for s in pr.sentences(t)):
            add("academic_presentation", 1.0, f'The section "{heading}" states no aim.')
    if analysis:
        order = [h for _, h in sections]
        placed = next((i for i, (_, _, t) in enumerate(rows) if t[:40] in fixed), None)
        if placed is not None and not any(_METHOD_HEADING.match(w.split(" / ")[0]) or _METHOD_HEADING.match(h)
                                          for w, h, _ in rows[:placed + 1]) \
                and any(_METHOD_HEADING.match(h) for h in order):
            add("academic_presentation", 1.0, "Calculated results appear before the methodology section.")
        home = next((h for _, h, t in rows if t[:40] in fixed), "")
        later = order[order.index(home) + 1:] if home in order else []
        if home and not _WORKED.search(home) and any(_WORKED.search(h) for h in later):
            add("academic_presentation", 1.0,
                f'The worked calculation sits under "{home}" while a later section is set aside for it.')
    thin_sections = [h for (w, h), texts in sections.items()
                     if not _SUMMARY.search(w) and sum(len(t.split()) for t in texts) < 30]
    if len(sections) >= 6 and len(thin_sections) >= 3:
        add("technical_depth", min(2.5, 0.5 * len(thin_sections)),
            f'{len(thin_sections)} sections hold fewer than 30 words, for example "{thin_sections[0]}".')

    subject = f"{plan.get('title', '')}. {(plan.get('generatedFor') or {}).get('input', '')}"
    method = str((plan.get("academicPlan") or {}).get("method") or "")
    for _, _, blocks in evidence.blocks(plan):
        prose = " ".join(str(b[1]) for b in blocks if b and b[0] == "p")
        for b in blocks:
            if not b or b[0] != "fig" or len(b) < 4:
                continue
            data = b[3]
            missing = diagram_semantics.unperformed_check(b[1], data, analysis)
            if missing:
                add("diagrams_and_charts", 1.5, missing)
            if b[1] == "architecture" and isinstance(data, dict):
                if any(isinstance(e, dict) and e.get("type") == "feedback" for e in data.get("edges") or []) \
                        and not diagram_semantics.loop_supported(subject, method, prose):
                    add("diagrams_and_charts", 2.0,
                        f'"{_short(str(b[2]))}" draws a feedback loop that the described method does not have.')
                labels = [n.get("label", "") for n in data.get("nodes") or [] if isinstance(n, dict)]
            elif b[1] == "flow" and isinstance(data, (list, tuple)):
                labels = list(data)
            else:
                continue
            if diagram_semantics.label_issue(labels):
                add("diagrams_and_charts", 0.5, "A diagram uses generic labels in place of subject-specific ones.")

    if analysis:
        problem = analysis_validity.issue(analysis)
        if problem:
            add("numerical_accuracy", 3.0, f"The calculation model is unsound: {problem}")
        for _, _, text in rows:
            clash = next((c for s in pr.sentences(text) if (c := analysis_chain.contradicted_effect(s, analysis))), None)
            if clash:
                add("numerical_accuracy", 2.0, f"The prose contradicts the calculation: {clash}")
                break
        claimed = next((c for _, _, text in rows for s in pr.sentences(text)
                        if (c := analysis_chain.unperformed_bound_check(s, analysis))), None)
        if claimed:
            add("numerical_accuracy", 1.5, claimed)

    if sources:
        copied = [s for _, _, text in rows for s in pr.sentences(text) if pr.copied_from(s, sources)]
        if copied:
            add("research_and_references", min(3.0, 0.75 * len(copied)),
                f"{len(copied)} sentences copy a source's wording without quotation marks.")
        leads = [str(s["authors"][0]).casefold() for s in sources.values() if s.get("authors")]
        if len(leads) >= 3 and len(set(leads)) <= len(leads) / 2:
            add("research_and_references", 1.0, "Most references come from the same lead author.")
        thin = sum("abstract only" in str(s.get("evidenceScope") or "") for s in sources.values())
        disciplines = list(contract.get("disciplines") or [])
        if disciplines[:1] == ["interpretive"]:
            body = [s for where, _, t in rows if not _SUMMARY.search(where) for s in pr.sentences(t)]
            cited = sum(bool(_CITE.search(s)) for s in body)
            if len(body) >= 30 and cited < 0.15 * len(body):
                add("research_and_references", 1.5,
                    f"Only {cited} of {len(body)} body sentences in this source-based report cite evidence.")
        if disciplines[:1] == ["interpretive"] and len(sources) >= 3 and thin == len(sources):
            add("research_and_references", 0.5, "Every source for this interpretive report was read only as an abstract.")
    return found
