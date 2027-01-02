"""Independently verify a generated example and correct the actual assertion fault."""

import ast
import copy
import re

from . import analysis_chain
from .code_evidence import assertion_records, check_code


def solved_chain(analysis):
    """Solve the analysis independently of the generated program."""
    spec = analysis_spec(analysis)
    if not spec:
        return None
    try:
        solved = analysis_chain.solve(spec)
    except (ValueError, TypeError, KeyError, ArithmeticError):
        return None
    return solved if isinstance(solved, dict) and solved.get("type") == "chain" else None


def analysis_spec(analysis):
    if not isinstance(analysis, dict):
        return None
    if analysis.get("type") == "chain" and isinstance(analysis.get("inputs"), dict) and analysis.get("steps"):
        return analysis
    inputs, steps = analysis.get("inputs"), analysis.get("steps")
    if not isinstance(inputs, list) or not isinstance(steps, list) or not steps:
        return None
    rebuilt_inputs = {}
    for row in inputs:
        if not isinstance(row, dict) or not row.get("symbol"):
            return None
        rebuilt_inputs[row["symbol"]] = {
            "value": row.get("value"), "unit": row.get("unit") or "1", "meaning": row.get("meaning") or row["symbol"],
        }
    rebuilt_steps = []
    for step in steps:
        if not isinstance(step, dict) or not step.get("expression"):
            return None
        rebuilt_steps.append({
            "symbol": step.get("symbol"), "label": step.get("label") or step.get("symbol"),
            "expression": step.get("expression"), "unit": step.get("unit") or "1",
        })
    return {
        "type": "chain",
        "assumptions": str(analysis.get("assumptions") or "Illustrative calculation.")[:420],
        "inputs": rebuilt_inputs,
        "steps": rebuilt_steps,
    }


def _numbers(value):
    if isinstance(value, bool) or value is None:
        return []
    if isinstance(value, (int, float)):
        return [value]
    if isinstance(value, (list, tuple)):
        found = []
        for item in value:
            found.extend(_numbers(item))
        return found
    return []


def _round_digits(source):
    digits = []
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return None
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "round"
            and len(node.args) == 2 and isinstance(node.args[1], ast.Constant)
            and type(node.args[1].value) is int and 0 <= node.args[1].value <= 8
        ):
            digits.append(node.args[1].value)
    return max(digits) if digits else None


def agrees(observed, exact, source):
    """True when the program value is the independently solved value, or that value rounded as the program rounds."""
    if isinstance(observed, bool) or not isinstance(observed, (int, float)):
        return observed == exact
    if not isinstance(exact, (int, float)) or isinstance(exact, bool):
        return False
    if float(observed) == float(exact):
        return True
    digits = _round_digits(source)
    if digits is None:
        return False
    return float(observed) == round(float(exact), digits)


def _literal_numbers(source):
    found = []
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return found
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and type(node.value) in (int, float):
            found.append(node.value)
    return found


def uses_analysis_inputs(source, solved):
    literals = _literal_numbers(source)
    for row in solved.get("inputs") or []:
        value = row.get("value")
        if not any(item == value or agrees(item, value, source) for item in literals):
            return False
    return bool(solved.get("inputs"))


def _assigned_calls(tree):
    calls = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            calls[node.targets[0].id] = node.value
        elif isinstance(node, ast.FunctionDef):
            for inner in node.body:
                if isinstance(inner, ast.Assign) and len(inner.targets) == 1 and isinstance(inner.targets[0], ast.Name):
                    calls[inner.targets[0].id] = inner.value
    return calls


def _call_arguments(node, assigned):
    if isinstance(node, ast.Name) and node.id in assigned:
        node = assigned[node.id]
    if not isinstance(node, ast.Call):
        return []
    values = []
    for arg in node.args:
        if isinstance(arg, ast.Constant) and type(arg.value) in (int, float):
            values.append(arg.value)
        elif isinstance(arg, ast.UnaryOp) and isinstance(arg.op, ast.USub) and isinstance(arg.operand, ast.Constant):
            if type(arg.operand.value) in (int, float):
                values.append(-arg.operand.value)
    return values


def _linked(arguments, solved):
    inputs = [row.get("value") for row in solved.get("inputs") or []]
    return bool(inputs) and all(any(arg == value for arg in arguments) for value in inputs)


def _match_steps(numbers, steps, source):
    matched = []
    index = 0
    for number in numbers:
        found = None
        for cursor in range(index, len(steps)):
            if agrees(number, steps[cursor].get("value"), source):
                found = cursor
                break
        if found is None:
            return None
        matched.append(steps[found])
        index = found + 1
    return matched


def _sides(record, test):
    left, right = record.get("left"), record.get("right")
    if isinstance(test, ast.Compare) and test.comparators and _is_expected(test.comparators[0]):
        return left, right, "right"
    if isinstance(test, ast.Compare) and _is_expected(test.left):
        return right, left, "left"
    return left, right, "right"


def _is_expected(node):
    if isinstance(node, ast.Constant) and type(node.value) in (int, float):
        return True
    if isinstance(node, (ast.Tuple, ast.List)):
        return bool(node.elts) and all(_is_expected(item) for item in node.elts)
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
        return _is_expected(node.operand)
    return False


def _assertion_tests(source):
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return []
    return [node.test for node in ast.walk(tree) if isinstance(node, ast.Assert)]


def linked_checks(source, analysis):
    """Return linked assertion checks with independently solved expected steps."""
    solved = solved_chain(analysis)
    if not solved or not uses_analysis_inputs(source, solved):
        return []
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return []
    assigned = _assigned_calls(tree)
    tests = _assertion_tests(source)
    records = assertion_records(source)
    checks = []
    for test, record in zip(tests, records):
        if not isinstance(test, ast.Compare):
            continue
        observed_node = test.left
        arguments = _call_arguments(observed_node, assigned)
        if not arguments and isinstance(observed_node, ast.Name):
            arguments = _call_arguments(assigned.get(observed_node.id), assigned)
        if not _linked(arguments, solved):
            continue
        observed, expected, side = _sides(record, test)
        checks.append(dict(
            observed=observed, expected=expected, side=side, passed=record.get("passed"),
            observed_numbers=_numbers(observed), expected_numbers=_numbers(expected),
            steps=solved["steps"], solved=solved,
        ))
    return checks


def diagnosis(source, analysis):
    checks = linked_checks(source, analysis)
    if not checks:
        return ""
    solved = checks[0]["solved"]
    verified = "; ".join(
        f"{step['symbol']} = {analysis_chain.fmt(step['value'])}" for step in solved["steps"]
    )
    notes = []
    for check in checks:
        observed_ok = _match_steps(check["observed_numbers"], check["steps"], source) is not None
        expected_ok = _match_steps(check["expected_numbers"], check["steps"], source) is not None
        if observed_ok and not expected_ok:
            notes.append(
                "The program result matches the independently solved analysis, and the assertion expected value does not."
            )
        elif not observed_ok:
            notes.append(
                "The program result does not match the independently solved analysis. Correct the algorithm. "
                "Do not replace the expected result with the program output."
            )
    if not notes:
        return ""
    return "Independent verification: " + verified + ". " + " ".join(dict.fromkeys(notes))


def agreement_issue(source, analysis):
    """Reject a passing example whose checked result disagrees with the solved analysis."""
    if check_code(source).get("status") != "executed":
        return ""
    checks = linked_checks(source, analysis)
    for check in checks:
        if _match_steps(check["observed_numbers"], check["steps"], source) is None:
            return diagnosis(source, analysis) or (
                "The code result does not match the independently solved analysis."
            )
        if check["expected_numbers"] and _match_steps(check["expected_numbers"], check["steps"], source) is None:
            return diagnosis(source, analysis) or (
                "The assertion expected value does not match the independently solved analysis."
            )
    return ""


def _format_number(value, like):
    if isinstance(like, int) and not isinstance(like, bool) and float(value).is_integer():
        return str(int(value))
    if isinstance(value, float) and value.is_integer() and isinstance(like, float):
        return f"{value:.1f}"
    return repr(value) if isinstance(value, float) else str(value)


def _replace_expected(source, replacements):
    """Replace failed expected literals with independently verified values."""
    updated = source
    for old, new in replacements:
        pattern = r"(?<![\d.])" + re.escape(old) + r"(?!\d)(?!\.\d)"
        updated, count = re.subn(pattern, new, updated, count=1)
        if not count:
            return ""
    return updated


def _expected_replacements(check, source):
    matched = _match_steps(check["observed_numbers"], check["steps"], source)
    if matched is None or len(matched) != len(check["expected_numbers"]):
        return None
    replacements = []
    for old, observed, step in zip(check["expected_numbers"], check["observed_numbers"], matched):
        if agrees(old, step["value"], source):
            continue
        if not agrees(observed, step["value"], source):
            return None
        replacements.append((_format_number(old, old), _format_number(observed, old)))
    return replacements


def repair_source(source, analysis):
    """Correct the verified fault and return source that must still be re-executed."""
    source = str(source or "")
    checks = linked_checks(source, analysis)
    if not checks:
        return ""
    replacements = []
    algorithm_wrong = False
    for check in checks:
        observed_ok = bool(check["observed_numbers"]) and _match_steps(
            check["observed_numbers"], check["steps"], source
        ) is not None
        if not observed_ok:
            algorithm_wrong = True
            break
        found = _expected_replacements(check, source)
        if found is None:
            algorithm_wrong = True
            break
        replacements.extend(found)
    if algorithm_wrong:
        return synthesized_example(analysis)
    if not replacements:
        return ""
    corrected = _replace_expected(source, replacements)
    return corrected


def synthesized_example(analysis):
    """Build a short example whose expected results come from the independent solver."""
    solved = solved_chain(analysis)
    spec = analysis_spec(analysis)
    if not solved or not spec:
        return ""
    try:
        solved = analysis_chain.solve(spec)
    except (ValueError, TypeError, KeyError, ArithmeticError):
        return ""
    names = [row["symbol"] for row in solved["inputs"]]
    if any(not re.fullmatch(r"[A-Za-z][A-Za-z0-9]*", name) or name.startswith("_") for name in names):
        return ""
    lines = ["def calculate(" + ", ".join(names) + "):"]
    for step in solved["steps"]:
        expression = analysis_chain.evaluate_text(str(step.get("expression") or ""))
        lines.append(f" {step['symbol']} = {expression}")
    lines.append(" return " + ", ".join(step["symbol"] for step in solved["steps"]))
    arguments = ", ".join(_format_number(row["value"], row["value"]) for row in solved["inputs"])
    lines.append(f"got = calculate({arguments})")
    for index, step in enumerate(solved["steps"]):
        lines.append(f"assert got[{index}] == {_exact_literal(step['value'])}")
    source = "\n".join(lines)
    checked = check_code(source)
    if checked.get("status") != "executed":
        return ""
    from .code_boundaries import boundary_issue

    return "" if boundary_issue(source) else source


def _exact_literal(value):
    if isinstance(value, float) and value.is_integer():
        return str(int(value)) if abs(value) >= 1 or value == 0 else repr(value)
    if isinstance(value, int) and not isinstance(value, bool):
        return str(value)
    return repr(float(value))


def assertion_count(source):
    try:
        tree = ast.parse(str(source or ""))
    except SyntaxError:
        return 0
    return sum(isinstance(node, ast.Assert) for node in ast.walk(tree))


def _assert_shapes(source):
    shapes = []
    try:
        tree = ast.parse(str(source or ""))
    except SyntaxError:
        return shapes
    for node in ast.walk(tree):
        if not isinstance(node, ast.Assert):
            continue
        test = node.test
        if isinstance(test, ast.Compare):
            shapes.append(tuple(type(op).__name__ for op in test.ops))
        else:
            shapes.append(("expr", ast.dump(test)))
    return shapes


def loosened(before, after):
    old = _assert_shapes(before)
    new = _assert_shapes(after)
    if not old:
        return False
    exact = all(shape == ("Eq",) for shape in old)
    if not exact:
        return False
    if any(shape != ("Eq",) for shape in new):
        return True
    return bool(re.search(r"\babs\s*\(", after)) and not re.search(r"\babs\s*\(", before)


def _expected_literals(source):
    values = []
    try:
        tree = ast.parse(str(source or ""))
    except SyntaxError:
        return values
    for node in ast.walk(tree):
        if isinstance(node, ast.Assert) and isinstance(node.test, ast.Compare) and node.test.comparators:
            values.extend(_numbers(_constant_value(node.test.comparators[0])))
    return values


def _constant_value(node):
    if isinstance(node, ast.Constant):
        return node.value
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub) and isinstance(node.operand, ast.Constant):
        if type(node.operand.value) in (int, float):
            return -node.operand.value
    if isinstance(node, (ast.Tuple, ast.List)):
        return tuple(_constant_value(item) for item in node.elts)
    return None


def independently_confirms(source, analysis, observed):
    checks = linked_checks(source, analysis)
    numbers = _numbers(observed)
    if not checks or not numbers:
        return False
    return _match_steps(numbers, checks[0]["steps"], source) is not None


def repair_guard(before, after, analysis):
    """Reject repairs that delete assertions, loosen checks, or copy an unverified program result."""
    before, after = str(before or ""), str(after or "")
    if assertion_count(after) < max(1, assertion_count(before)):
        return "Keep every assertion. Do not delete a failed check."
    if loosened(before, after):
        return "Keep the original comparison. Do not loosen the assertion or add a tolerance."
    failed = [record for record in assertion_records(before) if not record.get("passed")]
    if not failed:
        return ""
    new_expected = _expected_literals(after)
    for record in failed:
        observed = record.get("left")
        for number in _numbers(observed):
            copied = any(item == number for item in new_expected)
            previous_expected = _numbers(record.get("right"))
            already_expected = any(item == number for item in previous_expected)
            if copied and not already_expected and not independently_confirms(before, analysis, observed):
                return (
                    "The expected result was replaced with the program output. "
                    "Independently verify the algorithm and the expected result, then correct the actual fault."
                )
    return ""


def dropped_reason(before, after):
    """Why a replacement in a combined repair was set aside."""
    try:
        ast.parse(str(after or ""))
    except SyntaxError as exc:
        return f"The replacement code was not used: syntax error on line {exc.lineno}."
    return "The replacement code was not used. " + (repair_guard(before, after, None)
                                                    or "Keep every assertion.")


def replace_dependents(value, replacements):
    if not replacements:
        return value
    if isinstance(value, str):
        text = value
        for old, new in replacements:
            text = re.sub(r"(?<![\d.])" + re.escape(old) + r"(?!\d)(?!\.\d)", new, text)
        return text
    if isinstance(value, list):
        return [replace_dependents(item, replacements) for item in value]
    if isinstance(value, dict):
        return {key: replace_dependents(item, replacements) for key, item in value.items()}
    if isinstance(value, tuple):
        return tuple(replace_dependents(item, replacements) for item in value)
    return value


def dependent_replacements(before, after):
    old = _expected_literals(before)
    new = _expected_literals(after)
    replacements = []
    if len(old) != len(new):
        return replacements
    for previous, current in zip(old, new):
        if previous != current:
            replacements.append((_format_number(previous, previous), _format_number(current, current)))
    return replacements


def reconcile_answer(answer, analysis=None):
    """Repair a planning answer in place-safe copy and update dependent explanations."""
    if not isinstance(answer, dict):
        return answer
    code = answer.get("code")
    source = str(code.get("source") or "") if isinstance(code, dict) else ""
    if not source:
        return answer
    solved_from = analysis if analysis is not None else answer.get("analysis")
    repaired = repair_source(source, solved_from)
    if not repaired or repaired == source:
        issue = agreement_issue(source, solved_from)
        if issue:
            repaired = synthesized_example(solved_from)
        else:
            return answer
    if not repaired or check_code(repaired).get("status") != "executed":
        return answer
    replacements = dependent_replacements(source, repaired)
    updated = replace_dependents(copy.deepcopy(answer), replacements)
    # The solved analysis is the independent authority and keeps its own verified values.
    if "analysis" in answer:
        updated["analysis"] = copy.deepcopy(answer.get("analysis"))
    if "analysisSpec" in answer:
        updated["analysisSpec"] = copy.deepcopy(answer.get("analysisSpec"))
    updated["code"] = dict(code, source=repaired) if isinstance(code, dict) else {"language": "Python", "source": repaired}
    return updated


def simpler_example(analysis):
    source = synthesized_example(analysis)
    if source and check_code(source).get("status") == "executed":
        return source
    return ""
