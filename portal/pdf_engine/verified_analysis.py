"""One definition of the server-verified analysis for every gate and every repair.

The analysis is recomputed from the signed evidence contract. Text stored beside it, such as
``academicPlan.analysis``, is never used to restore content.
"""

import copy
import json
import re
from functools import lru_cache

MISSING = "The verified multi-step analysis or its results table is missing or altered."
_KINDS = (None, "caseStudy", "mini", "seminar")
_OPENING = "Illustrative assumptions only."
_FIGURE_TAIL = re.compile(r"\s*Figure (\d+) shows the structure named in its caption\.\s*$")


class Unrecoverable(ValueError):
    """The saved analysis cannot be restored, so the same draft must not be tried again."""


def canonical(value):
    from .display_consistency import display_notation

    return " ".join(display_notation(str(value)).split())


@lru_cache(maxsize=512)
def forms(text, kind=None):
    """Every spelling that assembly and polishing can give one verified paragraph."""
    from .display_consistency import display_notation
    from .planner import clean_soft
    from .quality_gate import _restore_result_sign, check_clean

    def polished(value, k):
        try:
            return check_clean(value, kind=k)
        except ValueError:
            return value

    out = set()
    for k in ((None, kind) if kind else _KINDS):
        cleaned = clean_soft(text, text, kind=k)
        signed = _restore_result_sign(cleaned)
        for value in (text, cleaned, signed):
            out.add(canonical(value))
            out.add(canonical(polished(display_notation(value), k)))
    return frozenset(out)


def chart_line(analysis):
    from . import analysis_chain

    if not analysis.get("steps"):
        return ""
    series = analysis_chain.chart_series(analysis)
    return analysis_chain.chart_sentence(series) if series else ""


def protected_forms(analysis, kind=None, chart=False):
    if not isinstance(analysis, dict):
        return frozenset()
    lines = list(analysis.get("paragraphs") or [])
    if chart and analysis.get("type"):
        own = chart_line(analysis)
        if own:
            lines.append(own)
    out = set()
    for line in lines:
        out |= forms(str(line), kind)
    return frozenset(out)


@lru_cache(maxsize=64)
def _solved(solve, spec):
    return solve(json.loads(spec))


def contract_of(plan):
    from . import evidence

    return evidence.active.get() or evidence.trusted((plan or {}).get("evidenceContract")) or {}


def from_contract(contract):
    """The analysis recomputed from a contract the caller has already authenticated."""
    spec = (contract or {}).get("analysisSpec") if isinstance(contract, dict) else None
    from . import analysis_chain

    return copy.deepcopy(_solved(analysis_chain.solve, json.dumps(spec))) if spec else None


def guard(plan):
    """A predicate telling whether a block is verified analysis prose that repairs must not touch."""
    contract = contract_of(plan)
    try:
        analysis = from_contract(contract)
    except (ValueError, TypeError, KeyError, ArithmeticError):
        analysis = None
    if analysis is None:
        academic = plan.get("academicPlan") if isinstance(plan, dict) else None
        # Unsigned text may only be left alone; nothing is ever restored from it.
        analysis = academic.get("analysis") if isinstance(academic, dict) else None
        chart = False
    else:
        from . import entailment

        chart = entailment.enabled_for(contract)
    known = protected_forms(analysis, contract.get("kind"), chart)
    if not known:
        return lambda block: False
    return lambda block: (
        isinstance(block, (list, tuple)) and len(block) >= 2 and block[0] == "p"
        and canonical(block[1]) in known
    )


def _body(plan):
    return [page[2] for page in plan.get("body") or [] if isinstance(page, (list, tuple)) and len(page) > 2]


def _table_matches(block, analysis, kind):
    from . import analysis_chain

    return bool(block) and block[0] == "table" and analysis_chain.matches_verified_table(
        block[1], analysis["table"]["rows"], kind)


def missing(plan, analysis, kind=None):
    """Indices of verified paragraphs absent from the plan."""
    present = {canonical(b[1]) for blocks in [plan.get("abstract") or [], *_body(plan)]
               for b in blocks if b and b[0] == "p"}
    return [i for i, p in enumerate(analysis["paragraphs"]) if not forms(str(p), kind) & present]


def _tokens(text):
    return set(re.findall(r"\w+(?:\.\d+)?", str(text).casefold()))


def _remnant(text, wanted):
    """Whether a paragraph is an edited copy of a verified one."""
    if wanted.startswith(_OPENING) and text.startswith(_OPENING):
        return True
    if wanted.startswith("Consistency checks satisfied") and text.startswith("Consistency checks satisfied"):
        return True
    a, b = _tokens(text), _tokens(wanted)
    return len(b) >= 6 and len(a & b) / len(b) >= 0.7 and len(a & b) / len(a) >= 0.5


def restore(plan, contract, kind=None):
    """Put altered or missing verified paragraphs and table rows back from the signed contract.

    ``contract`` must come from ``evidence.trusted``. Returns the number of blocks restored.
    Raises ``Unrecoverable`` when the analysis has no identifiable place left in the draft.
    """
    from .planner import clean_soft

    try:
        analysis = from_contract(contract)
    except (ValueError, TypeError, KeyError, ArithmeticError) as exc:
        raise Unrecoverable("The saved analysis specification no longer solves.") from exc
    if not analysis:
        return 0
    kind = kind or contract.get("kind")
    pages = _body(plan)
    title, rows = analysis["table"]["title"], analysis["table"]["rows"]
    restored = 0

    tables = [(g, i) for g, blocks in enumerate(pages) for i, b in enumerate(blocks)
              if b and b[0] == "table" and len(b) > 3 and b[3] == title]
    exact = [(g, i) for g, blocks in enumerate(pages) for i, b in enumerate(blocks)
             if _table_matches(b, analysis, kind)]
    if not exact:
        if len(tables) != 1:
            raise Unrecoverable("The saved report has no single place for its verified results table.")
        g, i = tables[0]
        block = pages[g][i]
        pages[g][i] = ("table", copy.deepcopy(rows), *block[2:])
        exact = [(g, i)]
        restored += 1

    absent = missing(plan, analysis, kind)
    if not absent:
        return restored
    paragraphs = [str(p) for p in analysis["paragraphs"]]
    where = {}
    for n, p in enumerate(paragraphs):
        for g, blocks in enumerate(pages):
            for i, b in enumerate(blocks):
                if b and b[0] == "p" and canonical(b[1]) in forms(p, kind):
                    where.setdefault(n, (g, i))
    homes = {g for g, _ in where.values()} or {exact[0][0]}
    if len(homes) != 1:
        raise Unrecoverable("The saved verified analysis is split across pages.")
    home = homes.pop()
    blocks = pages[home]
    if not isinstance(blocks, list):
        raise Unrecoverable("The saved report layout cannot be repaired.")
    marks = {n: blocks[i] for n, (_, i) in where.items()}
    anchor = blocks[exact[0][1]] if exact[0][0] == home else None

    def index_of(block):
        return next(i for i, b in enumerate(blocks) if b is block)

    for n in absent:
        fresh = ("p", clean_soft(paragraphs[n], paragraphs[n], kind=kind))
        kept = [b for b in marks.values()]
        spot = next((i for i, b in enumerate(blocks) if b and b[0] == "p"
                     and not any(b is k for k in kept) and _remnant(str(b[1]), paragraphs[n])), None)
        if spot is not None:
            tail = _FIGURE_TAIL.search(str(blocks[spot][1]))
            blocks[spot] = fresh
            if tail:
                blocks.insert(spot + 1, ("p", tail[0].strip()))
        else:
            later = [m for m in marks if m > n]
            earlier = [m for m in marks if m < n]
            if later:
                spot = index_of(marks[min(later)])
            elif earlier:
                spot = index_of(marks[max(earlier)]) + 1
            elif anchor is not None:
                spot = index_of(anchor)
            else:
                raise Unrecoverable("The saved report has no place for its verified analysis.")
            blocks.insert(spot, fresh)
        marks[n] = fresh
        restored += 1
    if missing(plan, analysis, kind):
        raise Unrecoverable("The verified analysis could not be restored.")
    return restored


def assumed_inputs(spec):
    """The specification with inputs named as assumed where they were named as measured, or None.

    Only the wording of input names changes. The caller runs every check on the result again.
    """
    inputs = spec.get("inputs") if isinstance(spec, dict) else None
    if not isinstance(inputs, dict):
        return None

    def word(match):
        return "Assumed" if match[0][0].isupper() else "assumed"
    renamed, changed = {}, False
    for symbol, row in inputs.items():
        meaning = row.get("meaning") if isinstance(row, dict) else None
        if isinstance(meaning, str):
            new = re.sub(r"\b(?:measured|observed|recorded)\b", word, meaning, flags=re.I)
            new = re.sub(r"\b(assumed)\s+(?:assumed|illustrative)\b", r"\1", new, flags=re.I)
            if new != meaning:
                row, changed = dict(row, meaning=new), True
        renamed[symbol] = row
    return dict(spec, inputs=renamed) if changed else None


def preflight(spec, d, sources=None, coherence=True):
    """The first later gate that would reject this analysis's own fixed text, or "".

    Repairs may not edit verified analysis, so a defect inside it can only be corrected while
    the analysis is still being planned.
    """
    from . import analysis_chain, evidence, independent_review as review
    from .planner import clean
    from .provenance import extended_checks, verify_claims
    from .quality_gate import check_clean, check_complete_phrase, check_inline_arithmetic, restore_generated_signs
    from .semantic_v9 import performance_claim_issues, repetition_issues

    kind = d.get("kind") or "caseStudy"
    try:
        analysis = analysis_chain.solve(spec)
    except ValueError as exc:
        return str(exc)
    if analysis.get("type") != "chain":
        return ""
    table = analysis["table"]
    contract = dict(academicVersion=15, analysisSpec=spec, topic=d.get("input", ""), kind=kind,
                    disciplines=["quantitative"])
    if coherence:
        contract["coherence"] = 1
    try:
        blocks = [("p", check_clean(clean(p, kind=kind), kind=kind)) for p in analysis["paragraphs"]]
        rows = [[check_complete_phrase(check_clean(c, kind=kind), "table cell") for c in row] for row in table["rows"]]
    except ValueError as exc:
        return f"The analysis text cannot be printed: {exc}"
    width = [1 / len(rows[0])] * len(rows[0])
    probe = dict(title=str(d.get("input") or "Worked analysis"), abstract=[], refs=[], numericEvidence=[],
                 body=[("Worked analysis", "", blocks + [("table", rows, width, table["title"])]),
                       ("Conclusion", "", [("p", "The worked model ends here.")])],
                 evidenceContract=evidence.seal(contract))
    restore_generated_signs(probe)
    token, policy = evidence.active.set(contract), extended_checks.set(True)
    try:
        for block in blocks:
            if re.search(r"\[\d+(?:\s*,\s*\d+)*\]", block[1]):
                return "The analysis assumptions and labels must not contain citation markers such as [1]."
            errors = check_inline_arithmetic(block[1])
            if errors:
                return errors[0]
        errors = performance_claim_issues(probe) + repetition_issues(probe)
        if errors:
            return (errors[0] + " Describe assumed inputs as illustrative or assumed, never as measured, "
                    "observed or recorded.")
        try:
            verify_claims(probe, str(d.get("notes") or ""), "")
        except ValueError as exc:
            return f"{exc} Describe assumed inputs as illustrative or assumed."
        request = dict(input=d.get("input", ""), kind=kind, notes=d.get("notes", ""))
        fixed = review.protected_blocks(probe, analysis)
        for finding in review._blocking(review.deterministic(probe, request, sources or {}, analysis)):
            if finding["block"] in fixed:
                return f"{finding['message']} In the analysis text: {finding['evidence'][:200]}"
        from . import paragraph_repair

        for sentence in paragraph_repair.sentences(str(analysis.get("assumptions") or "")):
            issue = paragraph_repair.sentence_issue(sentence, sources or {}, analysis) if coherence else None
            if issue:
                return f"{issue[1]} In the analysis assumptions: {sentence[:200]}"
    finally:
        extended_checks.reset(policy)
        evidence.active.reset(token)
    return ""
