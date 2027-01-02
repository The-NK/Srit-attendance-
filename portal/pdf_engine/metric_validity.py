"""Service-quality ratios that count failed work as delivered work.

When a model states the share of requests that fail while a service is operating, the share of
time or traffic in that operating state is a duty fraction. Calling it availability, success
rate or goodput overstates what users receive, unless the formula discounts the failures.
"""

import ast
import re

_QUALITY = re.compile(r"\b(?:availability|uptime|success(?:ful)?\s+(?:rate|ratio|fraction|share|percentage|proportion)|"
                      r"(?:rate|ratio|fraction|share|percentage|proportion)\s+of\s+(?:successful|served|delivered)|"
                      r"goodput|service\s+level|delivery\s+(?:rate|ratio)|completion\s+rate)\b", re.I)
_NOT_LEVEL = re.compile(r"\b(?:unavailability|change|gain|improvement|increase|decrease|reduction|difference|drop|"
                        r"loss|target|required|minimum|cost|water|nutrient|oxygen|nitrogen|solar|wind|fuel|land|"
                        r"drug|bio|spectrum|bandwidth|memory|energy|power|data availability)\b", re.I)
_FAILURE = re.compile(r"\b(?:fail\w*|error\w*|fault\w*|loss|lost|drop\w*|timeout\w*|reject\w*)\b", re.I)
_SHARE = re.compile(r"\b(?:probabilit\w*|rate|ratio|fraction|share|proportion|percentage|likelihood|chance)\b", re.I)
_SUCCESS = re.compile(r"\b(?:success\w*|delivery|surviv\w*)\b", re.I)
_MASKING = re.compile(r"\b(?:retr(?:y|ies|ied)|redundan\w*|replica\w*|parallel|failover|fallback|backup|hedg\w*|"
                      r"retransmi\w*|component|node|server|link)\b", re.I)


def _parse(expression):
    from .analysis_chain import evaluate_text
    try:
        return ast.parse(evaluate_text(str(expression)), mode="eval").body
    except (SyntaxError, ValueError):
        return None


def _fraction(row):
    unit, value = str(row.get("unit") or "").strip(), row.get("value")
    if not isinstance(value, (int, float)):
        return None
    if unit in ("", "1", "dimensionless") and 0 < value < 1:
        return value
    if unit in ("%", "percent") and 0 < value < 100:
        return value / 100
    return None


def _expand(node, steps, depth=0):
    if depth > 12 or node is None:
        return node
    if isinstance(node, ast.Name) and node.id in steps and steps[node.id] is not None:
        return _expand(steps[node.id], steps, depth + 1)
    if isinstance(node, ast.BinOp):
        return ast.BinOp(_expand(node.left, steps, depth + 1), node.op, _expand(node.right, steps, depth + 1))
    if isinstance(node, ast.Call):
        return ast.Call(node.func, [_expand(a, steps, depth + 1) for a in node.args], [])
    if isinstance(node, ast.UnaryOp):
        return ast.UnaryOp(node.op, _expand(node.operand, steps, depth + 1))
    return node


def _names(node):
    return {n.id for n in ast.walk(node) if isinstance(n, ast.Name)}


def _const(node, *values):
    return isinstance(node, ast.Constant) and node.value in values


def _discounts(node, symbol):
    """Whether the expression removes the failed share: 1 - p, p subtracted, or a survival term."""
    for n in ast.walk(node):
        if isinstance(n, ast.BinOp) and isinstance(n.op, ast.Sub) and symbol in _names(n.right):
            return True
        if isinstance(n, ast.BinOp) and isinstance(n.op, ast.Pow) and symbol in _names(n.left):
            return True  # Redundant or repeated attempts.
        if isinstance(n, ast.Call) and getattr(n.func, "id", "") == "exp" and symbol in _names(n):
            return True
    return False


def _ratio(node, steps):
    """(numerator, denominator) of a ratio, looking through scaling by 100 and complements."""
    node = _shallow(node, steps)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Mult):
        for a, b in ((node.left, node.right), (node.right, node.left)):
            if _const(a, 100):
                node = _shallow(b, steps)
                break
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div):
        return node.left, node.right
    return None


def _shallow(node, steps):
    seen = 0
    while isinstance(node, ast.Name) and steps.get(node.id) is not None and seen < 12:
        node, seen = steps[node.id], seen + 1
    return node


def _shrinks(node, symbol, sign=1):
    """Whether the failure share divides the numerator, as when it sets the length of an interval."""
    if isinstance(node, ast.Name):
        return node.id == symbol and sign < 0
    if isinstance(node, ast.BinOp):
        flip = -sign if isinstance(node.op, ast.Div) else sign
        return _shrinks(node.left, symbol, sign) or _shrinks(node.right, symbol, flip)
    return False


def undiscounted_quality(result):
    if not isinstance(result, dict) or result.get("type") != "chain":
        return ""
    from . import duty_model

    found = duty_model.input_issue(result)
    if found:
        return found
    model = duty_model.find(result)
    if model is not None and model.sleep is not None:
        # The recognised model is judged by its value, which also accepts equivalent discounted forms.
        return duty_model.quality_issue(model) or duty_model.claim_issue(result)
    return _structural(result) or (duty_model.claim_issue(result) if model is not None else "")


def _structural(result):
    inputs = [r for r in result.get("inputs") or [] if isinstance(r, dict) and r.get("symbol")]
    rows = [s for s in result.get("steps") or [] if isinstance(s, dict) and s.get("symbol")]
    steps = {s["symbol"]: _parse(s.get("expression")) for s in rows}
    failures = [r for r in inputs if _fraction(r) and _FAILURE.search(str(r.get("meaning")))
                and _SHARE.search(str(r.get("meaning"))) and not _MASKING.search(str(r.get("meaning")))]
    successes = [r for r in inputs if _fraction(r) and _SUCCESS.search(str(r.get("meaning")))
                 and _SHARE.search(str(r.get("meaning")))]
    if not failures:
        return ""
    for row in rows:
        label = str(row.get("label") or "")
        if not _QUALITY.search(label) or _NOT_LEVEL.search(label) or steps[row["symbol"]] is None:
            continue
        whole = _expand(steps[row["symbol"]], steps)
        parts = _ratio(steps[row["symbol"]], steps)
        if parts is None:
            continue
        top = _expand(parts[0], steps)
        if any(r["symbol"] in _names(top) for r in successes):
            continue
        for failure in failures:
            p = failure["symbol"]
            if p not in _names(whole) or _discounts(top, p) or _discounts(whole, p):
                continue
            # The failure share only sets how long the operating state lasts.
            if p in _names(top) and _shrinks(top, p):
                return (f"Analysis step {row['symbol']} is labelled '{label}', but it computes the share of time or "
                        f"traffic in the operating state and still counts the work that fails there "
                        f"({failure.get('meaning')} {p} = {failure.get('value'):g}). Either multiply that share by "
                        f"({'100' if failure.get('unit') in ('%', 'percent') else '1'} - {p}) or label the step as the fraction of time or traffic in that state.")
    return ""
