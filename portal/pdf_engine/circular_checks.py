"""Equality checks that only restate the equation defining a step.

`analysis_chain.solve` keeps just the label of an '=' check, so this reads the specification.
A check is circular when one side is a step and the other repeats that step's own expression
(possibly reordered, regrouped or with earlier steps written out). Balance and conservation
checks, other derivations of the value and comparisons with a fixed number are left alone.
"""

import ast
import math
import re

_FUNCS = {"sqrt": math.sqrt, "abs": abs, "sin": math.sin, "cos": math.cos, "tan": math.tan, "asin": math.asin,
          "acos": math.acos, "atan": math.atan, "exp": math.exp, "ln": math.log, "log": math.log,
          "log2": math.log2, "log10": math.log10}


def _parse(expression):
    from .analysis_chain import evaluate_text

    text = re.sub(r"\blog\s*\(", "ln(", evaluate_text(str(expression).strip()))
    return ast.parse(text, mode="eval").body


def _names(node):
    calls = {id(n.func) for n in ast.walk(node) if isinstance(n, ast.Call)}
    return {n.id for n in ast.walk(node) if isinstance(n, ast.Name) and id(n) not in calls}


def _eval(n, env):
    if isinstance(n, ast.Constant) and type(n.value) in (int, float):
        return float(n.value)
    if isinstance(n, ast.Name):
        return env[n.id] if n.id in env else math.pi if n.id == "pi" else env[n.id]
    if isinstance(n, ast.UnaryOp):
        v = _eval(n.operand, env)
        return -v if isinstance(n.op, ast.USub) else v
    if isinstance(n, ast.Call):
        return _FUNCS[n.func.id](_eval(n.args[0], env))
    a, b = _eval(n.left, env), _eval(n.right, env)
    if isinstance(n.op, ast.Add):
        return a + b
    if isinstance(n.op, ast.Sub):
        return a - b
    if isinstance(n.op, ast.Mult):
        return a * b
    if isinstance(n.op, ast.Div):
        return a / b
    if abs(b) > 100:
        raise ValueError("exponent")
    v = a ** b
    if isinstance(v, complex):
        raise ValueError("complex")
    return v


def _terms(n, sign=1, out=None):
    """Signed additive terms of an expression."""
    out = [] if out is None else out
    if isinstance(n, ast.BinOp) and isinstance(n.op, (ast.Add, ast.Sub)):
        _terms(n.left, sign, out)
        _terms(n.right, sign if isinstance(n.op, ast.Add) else -sign, out)
    elif isinstance(n, ast.UnaryOp) and isinstance(n.op, ast.USub):
        _terms(n.operand, -sign, out)
    else:
        out.append((sign, n))
    return out


def _factors(n, sign=1, out=None):
    out = [] if out is None else out
    if isinstance(n, ast.BinOp) and isinstance(n.op, (ast.Mult, ast.Div)):
        _factors(n.left, sign, out)
        _factors(n.right, sign if isinstance(n.op, ast.Mult) else -sign, out)
    elif isinstance(n, ast.BinOp) and isinstance(n.op, ast.Pow) and isinstance(n.right, ast.Constant) \
            and type(n.right.value) in (int, float):
        out.append((sign * n.right.value, n.left))
    elif isinstance(n, ast.Call) and getattr(n.func, "id", "") == "sqrt" and len(n.args) == 1:
        out.append((sign * 0.5, n.args[0]))
    else:
        out.append((sign, n))
    return out


def _product(n):
    """(coefficient, {factor: exponent}) of a product, with constants folded."""
    coef, powers = 1.0, {}
    for p, f in _factors(n):
        if not _names(f):
            coef *= _eval(f, {}) ** p
            continue
        key = _shape(f)
        powers[key] = powers.get(key, 0) + p
    return coef, tuple(sorted((k, round(v, 9)) for k, v in powers.items() if abs(v) > 1e-12))


def _shape(n):
    """A canonical form that ignores order, grouping and folded constants."""
    if isinstance(n, ast.Name):
        return n.id
    if not _names(n):
        return f"{_eval(n, {}):.9g}"
    terms = _terms(n)
    if len(terms) > 1 or terms[0][0] < 0:
        return "(" + "+".join(sorted(f"{s * c:.9g}*{p}" for s, t in terms for c, p in [_product(t)])) + ")"
    t = terms[0][1]
    if isinstance(t, ast.Call) and t.func.id != "sqrt":
        return f"{t.func.id}({_shape(t.args[0])})"
    if isinstance(t, ast.BinOp) and isinstance(t.op, ast.Pow) and not isinstance(t.right, ast.Constant):
        return f"({_shape(t.left)}^{_shape(t.right)})"
    if isinstance(t, ast.Name):
        return t.id
    c, p = _product(t)
    if len(p) == 1 and p[0][1] == 1 and math.isclose(c, 1):
        return p[0][0]
    return f"[{c:.9g}*{p}]"


class _Inline(ast.NodeTransformer):
    def __init__(self, steps, keep):
        self.steps, self.keep = steps, keep

    def visit_Name(self, node):
        if node.id in self.steps and node.id not in self.keep:
            return self.visit(ast.parse(ast.unparse(self.steps[node.id]), mode="eval").body)
        return node


def _expand(n, steps, keep=()):
    return _Inline(steps, keep).visit(ast.parse(ast.unparse(n), mode="eval").body)


def _find(left, right, steps):
    if _shape(left) == _shape(right):
        return next((s for s in sorted(_names(left)) if s in steps), "")
    for side, other in ((left, right), (right, left)):
        if isinstance(side, ast.Name) and side.id in steps and side.id not in _names(other) and _names(other):
            definition = steps[side.id]
            if _shape(definition) == _shape(other):
                return side.id
            keep = _names(other) & set(steps)
            wide = _expand(definition, steps, keep)
            if _names(wide) == _names(other) and _shape(wide) == _shape(other):
                return side.id
    return None


def circular(spec, result=None):
    """[(check, step symbol)] for each circular equality check in a chain specification."""
    if not isinstance(spec, dict) or spec.get("type", "chain") != "chain":
        return []
    checks = [c for c in spec.get("checks") or [] if isinstance(c, dict) and c.get("relation", "=") in ("=", "==")] \
        if isinstance(spec.get("checks"), list) else []
    if not checks:
        return []
    from . import analysis_chain

    try:
        result = result or analysis_chain.solve_chain(spec)
        checks = [c for c in analysis_chain._normalize_symbols(spec)["checks"] if c.get("relation", "=") in ("=", "==")]
        steps = {s["symbol"]: _parse(s["expression"]) for s in result["steps"]}
    except Exception:
        return []
    found = []
    for c in checks:
        try:
            sym = _find(_parse(c["left"]), _parse(c["right"]), steps)
        except Exception:
            continue
        if sym is not None:
            found.append((c, sym))
    return found


def issue(spec, result=None):
    found = circular(spec, result)
    if not found:
        return ""
    c, sym = found[0]
    what = f"the defining equation for step {sym}" if sym else "the same quantity on both sides"
    return (f"Check '{str(c.get('label'))[:80]}' ({c['left']} = {c['right']}) only restates {what} and provides "
            "no independent verification. Replace it with a limit or an independent relation, or omit it.")
