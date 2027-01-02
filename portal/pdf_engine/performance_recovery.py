"""Generated prose only. Edited drafts always use the strict validators directly."""
import copy
import re

from . import evidence
from .provenance import equivalent_quantity, quantities
from .semantic_v9 import (
    _CIT, _PERF, _QUANTITY, PerformanceEvidenceError, check_performance, performance_metrics, performance_parts,
)


def _proposed_method(metric):
    if metric == "throughput" or metric == "transactions per second":
        return "A throughput test would count completed operations over a fixed interval under a stated workload."
    if metric.startswith("cache hit"):
        return "A cache hit rate test would compare successful lookups with total lookups on the same request trace."
    if metric in {"query time", "query operation", "join operation"}:
        return "A query time test would repeat the operation on the same dataset with a consistent cache state."
    if metric in {"execution time", "validation time"}:
        return f"A proposed test would measure {metric} across repeated runs using identical inputs."
    return f"A proposed test would measure {metric} from request submission to receipt of the complete response."


_BENEFIT_ROLE = re.compile(r"^\s*(?:\d+(?:\.\d+)*\.?\s+)?(?:key\s+|main\s+|practical\s+)?(?:benefits|advantages)\s*$", re.I)


def _in_benefits(plan, group, block):
    """Whether a block sits under a Benefits heading, where a proposed test is out of place."""
    if not group:
        return False
    name, _, blocks = plan["body"][group - 1]
    heading = next((str(b[1]) for b in reversed(blocks[:block]) if b and b[0] == "h"), str(name))
    return bool(_BENEFIT_ROLE.match(heading))


def _replacement(plan, group, block, parts, item, metric):
    """Drop the claim under a Benefits heading when the paragraph stands without it."""
    if _in_benefits(plan, group, block):
        rest = "".join(p for i, p in enumerate(parts) if i not in (item * 2, item * 2 + 1))
        if len(rest.split()) >= 15:
            if item * 2 + 1 < len(parts):
                parts[item * 2 + 1] = ""
            return ""
    return _proposed_method(metric)


def _protected_tables(plan):
    contract = evidence.active.get() or evidence.trusted(plan.get("evidenceContract")) or {}
    if not contract.get("analysisSpec"):
        return ()
    from .analysis_chain import solve

    table = solve(contract["analysisSpec"]).get("table") or {}
    return (table.get("title"),)


def _overlaps(values, documented):
    return bool(values & documented) or any(
        equivalent_quantity(value, documented) is not None for value in values
    )


def repair_performance(plan, notes, *, preflight=False):
    """Correct unambiguous unsupported results, never manufacture evidence metadata.

    On preflight, let ordinary claim recovery try exact cited passages first.
    On final verification any unresolved issue is a typed, location-specific error.
    """
    try:
        check_performance(plan)
    except PerformanceEvidenceError as exc:
        failure = exc
    else:
        return False

    candidate = copy.deepcopy(plan)
    groups = [candidate.get("abstract", [])] + [b for _, _, b in candidate["body"]]
    supplied = quantities(notes)
    protected = _protected_tables(candidate) if any(key[3] is not None for key in failure.locations) else ()
    edits = {}
    withdrawn = []
    changed = False
    for (group, block, item, col), rejected in failure.locations.items():
        original = groups[group][block]
        if col is not None:
            rows = original[1]
            cell = str(rows[item][col])
            if (
                (len(original) > 3 and original[3] in protected)
                or _CIT.search(" ".join(map(str, rows[item])))
                or _overlaps(rejected, supplied)
                or not re.fullmatch(r"\s*[+-]?\d+(?:\.\d+)?\s*(?:ms|seconds?|s|%|tps)?\s*", cell, re.I)
            ):
                continue
            # Keep all other columns, labels, widths and row relationships.
            updated = list(rows)
            row = list(updated[item])
            row[col] = "Test required"
            updated[item] = type(updated[item])(row)
            groups[group][block] = type(original)((original[0], type(rows)(updated), *original[2:]))
            withdrawn.append((performance_metrics(str(rows[0][col])), rejected))
            changed = True
            continue

        parts = edits.setdefault((group, block), performance_parts(original[1]))
        sentence = parts[item * 2]
        metrics = {m[0].lower() for m in _PERF.finditer(sentence)}
        # No citation transfer, user-input deletion, partial equations or mixed facts.
        if (
            len(metrics) != 1 or _CIT.search(sentence) or "=" in sentence
            or quantities(sentence) != rejected or _overlaps(rejected, supplied)
            or re.search(r"\d", _QUANTITY.sub("", sentence))
            or re.search(r"\b(?:must|shall|required|requirement|target|deadline|timeout|budget)\b", sentence, re.I)
        ):
            continue
        if preflight and re.search(r"\b(?:measured|observed|recorded|benchmarked)\b", sentence, re.I):
            continue
        # Avoid leaving an unsupported conclusion behind when withdrawing a result.
        following = parts[item * 2 + 2] if item * 2 + 2 < len(parts) else ""
        if re.match(r"(?:therefore|hence|thus|consequently|this proves|this shows|these results)\b", following, re.I):
            continue
        withdrawn.append((performance_metrics(sentence), rejected))
        parts[item * 2] = _replacement(candidate, group, block, parts, item, next(iter(metrics)))
        changed = True

    for (group, block), parts in edits.items():
        old = groups[group][block]
        text = "".join(parts)
        groups[group][block] = type(old)(("p", text.strip() if "" in parts[::2] else text, *old[2:]))
    if withdrawn:
        _withdraw_dependents(candidate, withdrawn)
    if not preflight:
        check_performance(candidate)
    if changed:
        plan.update(candidate)
    return changed


_DEPENDENT = re.compile(
    r"^(?:therefore|thus|consequently|hence|as a result|accordingly|"
    r"(?:this|these|those|such|the above|our) (?:measurement|observation|result|"
    r"finding|value|evidence|outcome|gain|improvement|data|experiment|test|trial)s?\b|"
    r"(?:this|it) (?:proves|shows|demonstrates|supports|indicates|confirms))",
    re.I,
)
_REQUIREMENT = re.compile(
    r"\b(?:must|shall|required|requirement|target|deadline|timeout|budget)\b", re.I,
)
_FLOW = (
    "Define the workload",
    "Repeat identical inputs",
    "Record the proposed result",
)
_FLOW_CAPTION = "Proposed measurement flow for a quantity that was not independently verified."
_LIMIT = "A repeated test under the same inputs would be required before that conclusion."


def _groups(plan):
    return [plan.get("abstract", [])] + [blocks for _, _, blocks in plan.get("body", [])]


def _chart_quantities(block):
    """Read explicit units using the same decimal parser as the rejected claim."""
    if len(block) < 4 or not isinstance(block[3], dict):
        return set()
    data = block[3]
    unit = str(data.get("unit") or "").strip()
    rows = data.get("bars") if block[1] == "bar" else data.get("points") if block[1] == "line" else ()
    found = set()
    for row in rows or ():
        if isinstance(row, (list, tuple)) and len(row) >= 2:
            found.update(quantities(f"{row[1]} {unit}"))
    return found


def _withdraw_dependents(plan, withdrawn):
    """Require matching metric and typed quantity. A bare magnitude cannot identify a chart."""
    def related(label, values, *, anaphora=False):
        labels = performance_metrics(label)
        return any(
            (bool(labels & names) or (anaphora and not labels)) and _overlaps(values, rejected)
            for names, rejected in withdrawn
        )

    from .verified_analysis import guard

    changed = False
    fixed = guard(plan)
    for blocks in _groups(plan):
        for index, block in enumerate(list(blocks)):
            if not block or fixed(block):
                continue
            if block[0] == "fig" and len(block) >= 3 and isinstance(block[2], str):
                data = block[3] if len(block) >= 4 and isinstance(block[3], dict) else {}
                label = " ".join((block[2], str(data.get("title") or "")))
                if related(label, quantities(label) | _chart_quantities(block)):
                    blocks[index] = type(block)(("fig", "flow", _FLOW_CAPTION, list(_FLOW)))
                    changed = True
            elif block[0] == "table" and len(block) > 3 and isinstance(block[3], str):
                if related(block[3], quantities(block[3])):
                    blocks[index] = type(block)((*block[:3], "Comparison requiring a proposed test", *block[4:]))
                    changed = True
            elif block[0] == "p" and _DEPENDENT.match(str(block[1]).strip()):
                parts = performance_parts(str(block[1]))
                first = parts[0]
                if not _CIT.search(first) and related(first, quantities(first), anaphora=True):
                    parts[0] = _LIMIT
                    blocks[index] = type(block)(("p", "".join(parts), *block[2:]))
                    changed = True
    return changed


def recover_generated_performance(plan, notes, *, strict=True):
    """Finish generated performance recovery after the conservative first pass.

    Unsupported generated claims are withdrawn even when a citation, equation or
    extra figure repeats the same quantity. Student-supplied values stay, and the
    strict gate still decides whether the repaired plan may be published.
    """
    # The clean path should neither copy a plan nor trigger a second scan.
    try:
        check_performance(plan)
        return False
    except PerformanceEvidenceError:
        pass
    candidate = copy.deepcopy(plan)
    changed = _recover_candidate(candidate, notes)
    if strict:
        check_performance(candidate)
    if changed:
        plan.update(candidate)
    return changed


def _recover_candidate(plan, notes):
    changed = bool(repair_performance(plan, notes, preflight=True))
    try:
        check_performance(plan)
        return changed
    except PerformanceEvidenceError as failure:
        unresolved = failure

    candidate = copy.deepcopy(plan)
    groups = _groups(candidate)
    supplied = quantities(notes)
    protected = _protected_tables(candidate) if any(key[3] is not None for key in unresolved.locations) else ()
    edits = {}
    recovered = False
    withdrawn = []
    for (group, block, item, col), rejected in unresolved.locations.items():
        if _overlaps(rejected, supplied):
            continue
        original = groups[group][block]
        if col is not None:
            rows = original[1]
            if len(original) > 3 and original[3] in protected:
                continue
            updated = list(rows)
            row = list(updated[item])
            row[col] = "Test required"
            updated[item] = type(updated[item])(row)
            groups[group][block] = type(original)((original[0], type(rows)(updated), *original[2:]))
            withdrawn.append((performance_metrics(str(rows[0][col])), rejected))
            recovered = True
            continue

        parts = edits.setdefault((group, block), performance_parts(original[1]))
        sentence = parts[item * 2]
        metrics = [m[0].lower() for m in _PERF.finditer(sentence)]
        if not metrics:
            continue
        parts[item * 2] = _replacement(candidate, group, block, parts, item, metrics[0])
        following = item * 2 + 2
        while following < len(parts) and _DEPENDENT.match(parts[following].strip()):
            if _CIT.search(parts[following]) or _overlaps(quantities(parts[following]), supplied):
                break
            parts[following] = _LIMIT if parts[following].strip() else ""
            following += 2
        withdrawn.append((performance_metrics(sentence), rejected))
        recovered = True

    for (group, block), parts in edits.items():
        old = groups[group][block]
        text = "".join(part for part in parts if part is not None).strip()
        if text:
            groups[group][block] = type(old)(("p", text, *old[2:]))
    if withdrawn:
        recovered = _withdraw_dependents(candidate, withdrawn) or recovered
    if recovered:
        plan.update(candidate)
        return True
    return changed
