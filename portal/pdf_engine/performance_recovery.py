"""Generated prose only. Edited drafts always use the strict validators directly."""
import copy
import re

from . import evidence
from .provenance import quantities
from .semantic_v9 import (
    _CIT, _PERF, _QUANTITY, PerformanceEvidenceError, check_performance, performance_parts,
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


def _protected_tables(plan):
    contract = evidence.active.get() or evidence.trusted(plan.get("evidenceContract")) or {}
    if not contract.get("analysisSpec"):
        return ()
    from .analysis_chain import solve

    table = solve(contract["analysisSpec"]).get("table") or {}
    return (table.get("title"),)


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
    changed = False
    for (group, block, item, col), rejected in failure.locations.items():
        original = groups[group][block]
        if col is not None:
            rows = original[1]
            cell = str(rows[item][col])
            if (
                (len(original) > 3 and original[3] in protected)
                or _CIT.search(" ".join(map(str, rows[item])))
                or rejected & supplied
                or not re.fullmatch(r"\s*[+-]?\d+(?:\.\d+)?\s*(?:ms|seconds?|s|%|tps)?\s*", cell, re.I)
            ):
                continue
            # Keep all other columns, labels, widths and row relationships.
            updated = list(rows)
            row = list(updated[item])
            row[col] = "Test required"
            updated[item] = type(updated[item])(row)
            groups[group][block] = type(original)((original[0], type(rows)(updated), *original[2:]))
            changed = True
            continue

        parts = edits.setdefault((group, block), performance_parts(original[1]))
        sentence = parts[item * 2]
        metrics = {m[0].lower() for m in _PERF.finditer(sentence)}
        # No citation transfer, user-input deletion, partial equations or mixed facts.
        if (
            len(metrics) != 1 or _CIT.search(sentence) or "=" in sentence
            or quantities(sentence) != rejected or rejected & supplied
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
        parts[item * 2] = _proposed_method(next(iter(metrics)))
        changed = True

    for (group, block), parts in edits.items():
        old = groups[group][block]
        groups[group][block] = type(old)(("p", "".join(parts), *old[2:]))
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


def recover_generated_performance(plan, notes, *, strict=True):
    """Finish generated performance recovery after the conservative first pass.

    Mixed generator sentences and dependent conclusions can be rewritten as
    proposed tests. Cited rows, checked tables and student-supplied values stay.
    """
    changed = bool(repair_performance(plan, notes, preflight=True))
    try:
        check_performance(plan)
        return changed
    except PerformanceEvidenceError as failure:
        unresolved = failure

    candidate = copy.deepcopy(plan)
    groups = [candidate.get("abstract", [])] + [b for _, _, b in candidate["body"]]
    supplied = quantities(notes)
    protected = _protected_tables(candidate) if any(key[3] is not None for key in unresolved.locations) else ()
    edits = {}
    recovered = False
    for (group, block, item, col), rejected in unresolved.locations.items():
        if rejected & supplied:
            continue
        original = groups[group][block]
        if col is not None:
            rows = original[1]
            if (
                (len(original) > 3 and original[3] in protected)
                or _CIT.search(" ".join(map(str, rows[item])))
            ):
                continue
            updated = list(rows)
            row = list(updated[item])
            row[col] = "Test required"
            updated[item] = type(updated[item])(row)
            groups[group][block] = type(original)((original[0], type(rows)(updated), *original[2:]))
            recovered = True
            continue

        parts = edits.setdefault((group, block), performance_parts(original[1]))
        sentence = parts[item * 2]
        if _CIT.search(sentence) or "=" in sentence:
            continue
        metrics = [m[0].lower() for m in _PERF.finditer(sentence)]
        if not metrics:
            continue
        if _REQUIREMENT.search(sentence) and rejected & supplied:
            continue
        parts[item * 2] = _proposed_method(metrics[0])
        following = item * 2 + 2
        while following < len(parts) and _DEPENDENT.match(parts[following].strip()):
            parts[following] = ""
            if following + 1 < len(parts):
                parts[following + 1] = ""
            following += 2
        recovered = True

    for (group, block), parts in edits.items():
        old = groups[group][block]
        text = "".join(parts).strip()
        if text:
            groups[group][block] = type(old)(("p", text, *old[2:]))
    if recovered:
        if strict:
            check_performance(candidate)
        plan.update(candidate)
        return True
    if strict:
        check_performance(plan)
    return changed
