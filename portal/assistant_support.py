"""Validation, privacy, and local calculation checks for the academic assistant."""

from __future__ import annotations

import ast
import json
import math
import operator
import re
from typing import Any

from portal import privacy

MAX_REPLY_CHARS = 60000

_EXTRA_PRIVATE = [
    (
        re.compile(r"(?i)\b((?:password|passcode|otp|api[_ -]?key|secret)\s*(?:is\s*)?[:=]\s*)([^\s,;]+)"),
        r"\1[private credential]",
    ),
    (
        re.compile(r"(?i)\b(my\s+(?:full\s+)?name\s+is\s+)([A-Z][a-zA-Z'-]*(?:\s+[A-Z][a-zA-Z'-]*){0,3})"),
        r"\1[private]",
    ),
    (
        re.compile(r"(?<![\w.])(?:\+91[\s-]?)?[6-9]\d{9}(?![\w.])"),
        "[private phone]",
    ),
    (
        re.compile(r"(?i)\b(aadhaar(?:\s*(?:no|number))?\s*[:=#-]?\s*)(\d[\d -]{10,14}\d)"),
        r"\1[private]",
    ),
]


def private_payload(value: Any, identifiers: list[str] | None = None) -> Any:
    cleaned = privacy.sanitize(value)

    def walk(item):
        if isinstance(item, str):
            out = privacy.redact_text(item, identifiers or [])
            for pattern, replacement in _EXTRA_PRIVATE:
                out = pattern.sub(replacement, out)
            return out
        if isinstance(item, list):
            return [walk(v) for v in item]
        if isinstance(item, dict):
            return {k: walk(v) for k, v in item.items()}
        return item

    return walk(cleaned)


_BINARY = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
}
_FUNCTIONS = {
    "sqrt": math.sqrt, "sin": math.sin, "cos": math.cos, "tan": math.tan,
    "log": math.log, "log10": math.log10, "ln": math.log, "exp": math.exp,
    "abs": abs,
}


def calculate(expression: str) -> float:
    if not isinstance(expression, str) or not expression.strip() or len(expression) > 160:
        raise ValueError("Unsupported expression")
    expr = expression.strip()
    expr = expr.replace("×", "*").replace("÷", "/").replace("−", "-").replace("–", "-")
    expr = expr.replace("^", "**").replace("π", "pi")
    tree = ast.parse(expr, mode="eval")
    if sum(1 for _ in ast.walk(tree)) > 60:
        raise ValueError("Expression too complex")

    def visit(node):
        if isinstance(node, ast.Constant) and type(node.value) in (int, float):
            value = float(node.value)
        elif isinstance(node, ast.Name) and node.id in ("pi", "e"):
            value = math.pi if node.id == "pi" else math.e
        elif isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
            value = visit(node.operand)
            if isinstance(node.op, ast.USub):
                value = -value
        elif isinstance(node, ast.BinOp) and type(node.op) in _BINARY:
            left, right = visit(node.left), visit(node.right)
            if isinstance(node.op, ast.Pow) and (abs(right) > 100 or abs(left) > 1e12):
                raise ValueError("Exponent out of range")
            value = _BINARY[type(node.op)](left, right)
        elif (
            isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
            and node.func.id in _FUNCTIONS and len(node.args) == 1 and not node.keywords
        ):
            value = _FUNCTIONS[node.func.id](visit(node.args[0]))
        else:
            raise ValueError("Unsupported expression")
        if isinstance(value, complex) or not math.isfinite(value) or abs(value) > 1e100:
            raise ValueError("Result out of range")
        return float(value)

    try:
        return visit(tree.body)
    except (ArithmeticError, OverflowError) as exc:
        raise ValueError("Calculation failed") from exc


def format_number(value: float) -> str:
    if value == int(value) and abs(value) < 1e15:
        return str(int(value))
    return f"{value:.10g}"


def question_calculations(message: str) -> list[dict[str, str]]:
    results = []
    # Only evaluate standalone numeric expressions, never variables or executable code.
    pattern = re.compile(
        r"(?<![\w.])(?:\(?\d+(?:\.\d+)?\)?\s*(?:\*\*|[+*/×÷^−-])\s*)+\(?\d+(?:\.\d+)?\)?(?![\w.])"
    )
    for match in pattern.finditer(message[:3000]):
        expr = match.group(0).strip()
        # Avoid interpreting dates and academic ranges as subtraction.
        if re.fullmatch(r"\d{1,4}\s*-\s*\d{1,4}(?:\s*-\s*\d{1,4})?", expr):
            continue
        try:
            value = calculate(expr)
        except (ValueError, SyntaxError, TypeError, RecursionError):
            continue
        results.append({"expression": expr, "result": format_number(value)})
        if len(results) >= 8:
            break
    return results


def _close(actual: float, stated: float, stated_text: str = "") -> bool:
    tolerance = max(1e-9, abs(actual) * 1e-6)
    if "." in stated_text and re.fullmatch(r"[-+]?\d+\.\d+", stated_text):
        decimals = len(stated_text.split(".")[1])
        tolerance = max(tolerance, 0.5 * 10 ** (-decimals))
    return abs(actual - stated) <= tolerance


def calculation_report(reply: str, calculations: Any) -> tuple[list[dict[str, str]], list[str]]:
    verified: list[dict[str, str]] = []
    errors: list[str] = []
    seen: set[tuple[str, str]] = set()

    def check(expression: Any, result: Any) -> None:
        if not isinstance(expression, str):
            return
        if isinstance(result, bool) or not isinstance(result, (str, int, float)):
            return
        result_text = str(result).strip().replace("−", "-")
        try:
            actual = calculate(expression)
            stated = float(result_text)
        except (ValueError, SyntaxError, TypeError, OverflowError, RecursionError):
            return
        if not math.isfinite(stated):
            return
        key = (expression.strip(), result_text)
        if key in seen:
            return
        seen.add(key)
        if _close(actual, stated, result_text):
            verified.append({"expression": expression.strip(), "result": result_text})
        else:
            errors.append(
                f"{expression.strip()} = {format_number(actual)} (the answer stated {result_text})"
            )

    if isinstance(calculations, list):
        for item in calculations[:30]:
            if isinstance(item, dict):
                check(item.get("expression"), item.get("result"))

    prose = re.sub(r"```.*?```", "", reply, flags=re.S)
    # Check complete standalone numeric equations on a line.
    line_pattern = re.compile(
        r"^\s*(?:[-*]\s+|\d+[.)]\s+)?`?"
        r"([0-9(][0-9.\s()+*/×÷−^\-]*)"
        r"\s*=\s*([-+−]?\d+(?:\.\d+)?)"
        r"`?\s*[.;]?\s*$"
    )
    for line in prose.splitlines()[:1500]:
        match = line_pattern.match(line)
        if match and re.search(r"[+*/×÷−^\-]", match.group(1).lstrip("-")):
            check(match.group(1).strip(), match.group(2))
    return verified[:30], errors[:10]


def python_syntax_issues(reply: str) -> list[str]:
    issues = []
    for match in re.finditer(r"```(?:python|py)[ \t]*\n(.*?)```", reply, flags=re.S | re.I):
        code = match.group(1)
        if len(code) > 20000:
            continue
        try:
            ast.parse(code)
        except (SyntaxError, ValueError, RecursionError, MemoryError):
            issues.append("A Python code block has invalid syntax.")
            break
    return issues


def decode_reply(raw: Any) -> dict[str, Any]:
    if isinstance(raw, str):
        if len(raw) > MAX_REPLY_CHARS * 2:
            raise ValueError("The response is too long. Provide a shorter complete answer.")
        text = raw.lstrip("\ufeff").strip()
        fenced = re.fullmatch(r"```(?:json)?\s*(.*?)\s*```", text, flags=re.S | re.I)
        if fenced:
            text = fenced.group(1)
        try:
            raw = json.loads(text)
        except (ValueError, RecursionError):
            raise ValueError("Return a valid JSON object with a complete Markdown reply.") from None
    if not isinstance(raw, dict):
        raise ValueError("Return a JSON object with a complete Markdown reply.")
    reply = raw.get("reply")
    if not isinstance(reply, str) or not reply.strip():
        raise ValueError("The reply field must be a non-empty Markdown string.")
    reply = reply.strip()
    if len(reply) > MAX_REPLY_CHARS:
        raise ValueError("The response is too long. Provide a shorter complete answer.")
    try:
        reply.encode("utf-8")
    except UnicodeEncodeError:
        raise ValueError("The reply contains invalid text.") from None
    if "\x00" in reply:
        raise ValueError("The reply contains invalid text.")
    if raw.get("truncated") is True or raw.get("complete") is False:
        raise ValueError("The previous answer was incomplete. Provide a shorter complete answer.")
    fences = re.findall(r"(?m)^\s*```", reply)
    if len(fences) % 2:
        raise ValueError("The previous answer contains an unfinished code block. Provide a complete answer.")
    return {**raw, "reply": reply}


def notice_source(n: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": n["id"],
        "title": n["title"],
        "officialSource": n["officialSource"],
        "date": n["noticeDate"],
        "noticeDate": n["noticeDate"],
        "type": "official_notice",
        "body": n.get("body", ""),
    }
