"""Verify equivalent notation and substitutions of documented display equations."""

import math
import re
from collections import Counter

# Multi-character symbols used by the established laws. Other adjacent letters
# denote implicit multiplication, as in (KL)².
_COMPOUND = {
    "Fcr", "Ns", "Te", "TL", "Ta", "T0", "ΔL", "ΔU", "Fx", "Fy",
    "dt", "dω", "exp", "det", "deg",
}
_FUNCTIONS = {"sin", "cos", "tan", "exp", "ln", "log", "sqrt", "det", "deg"}
_SUP = str.maketrans({"²": "^2", "³": "^3", "×": "*", "·": "*", "⋅": "*", "÷": "/", "−": "-", "–": "-"})


class Invalid(ValueError):
    pass


def _normalize(text):
    text = str(text).strip().translate(_SUP).replace("**", "^")
    return text[:-1].strip() if text.endswith(".") else text


def _tokens(text, symbols=(), numeric=False):
    text = _normalize(text)
    if not text or len(text) > 300:
        raise Invalid("Unsupported expression")
    known = sorted(set(_COMPOUND) | set(symbols), key=len, reverse=True)
    out = []
    i = 0
    while i < len(text):
        c = text[i]
        if c.isspace():
            i += 1
            continue
        m = re.match(r"(?:\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?|\.\d+)", text[i:])
        if m:
            value = float(m[0].replace(",", ""))
            i += len(m[0])
            if numeric:
                j = i
                while j < len(text) and text[j].isspace():
                    j += 1
                u = re.match(r"(?:[A-Za-z]+(?:\^[1-6])?|%)", text[j:])
                if u:
                    label = u[0]
                    i = j + len(label)
                    out.append(("q", (value, label)))
                else:
                    out.append(("q", (value, "1")))
            else:
                out.append(("n", value))
            continue
        if c in "+-*/^()":
            out.append((c, c))
            i += 1
            continue
        if not numeric and (c.isalpha() or c in "Σ"):
            match = next((s for s in known if text.startswith(s, i)), None)
            symbol = match or c
            i += len(symbol)
            # Numeric suffixes on otherwise unknown symbols remain part of the symbol.
            if not match:
                while i < len(text) and text[i].isdigit():
                    symbol += text[i]
                    i += 1
            out.append(("v", symbol))
            continue
        raise Invalid("Unsupported expression")
    return out


class Parser:
    def __init__(self, tokens):
        self.tokens = tokens
        self.i = 0

    def peek(self):
        return self.tokens[self.i][0] if self.i < len(self.tokens) else None

    def take(self):
        if self.i >= len(self.tokens):
            raise Invalid("Incomplete expression")
        t = self.tokens[self.i]
        self.i += 1
        return t

    def parse(self):
        result = self.expr()
        if self.i != len(self.tokens):
            raise Invalid("Unexpected expression")
        return result

    def expr(self):
        node = self.term()
        while self.peek() in ("+", "-"):
            op = self.take()[0]
            node = (op, node, self.term())
        return node

    def term(self):
        node = self.unary()
        while True:
            p = self.peek()
            if p in ("*", "/"):
                self.take()
                node = (p, node, self.unary())
            elif p in ("n", "v", "q", "("):
                node = ("*", node, self.power())
            else:
                return node

    def unary(self):
        if self.peek() in ("+", "-"):
            op = self.take()[0]
            node = self.unary()
            return ("neg", node) if op == "-" else node
        return self.power()

    def power(self):
        node = self.atom()
        if self.peek() == "^":
            self.take()
            return ("^", node, self.unary())
        return node

    def atom(self):
        kind, value = self.take()
        if kind == "(":
            node = self.expr()
            if self.take()[0] != ")":
                raise Invalid("Unbalanced parentheses")
            return node
        if kind in ("n", "v", "q"):
            if kind == "v" and value in _FUNCTIONS:
                if self.peek() != "(":
                    raise Invalid("Unsupported function")
                self.take()
                arg = self.expr()
                if self.take()[0] != ")":
                    raise Invalid("Unbalanced parentheses")
                return ("fn", value, arg)
            return (kind, value)
        raise Invalid("Unexpected token")


def parse(text, symbols=(), numeric=False):
    return Parser(_tokens(text, symbols, numeric)).parse()


def _factors(node, inverse=False):
    """Flatten associative products while preserving the order of factors."""
    op = node[0]
    if op == "*":
        a, b = _factors(node[1], inverse), _factors(node[2], inverse)
        return a[0] + b[0], a[1] + b[1]
    if op == "/":
        a, b = _factors(node[1], inverse), _factors(node[2], not inverse)
        return a[0] + b[0], a[1] + b[1]
    c = canonical(node)
    return ([], [c]) if inverse else ([c], [])


def canonical(node):
    op = node[0]
    if op in ("n", "v", "q"):
        return node
    if op in ("*", "/"):
        num, den = _factors(node)
        if len(num) == 1 and not den:
            return num[0]
        return ("product", tuple(num), tuple(den))
    if op == "^":
        return ("^", canonical(node[1]), canonical(node[2]))
    if op == "neg":
        return ("neg", canonical(node[1]))
    if op == "fn":
        return ("fn", node[1], canonical(node[2]))
    return (op, canonical(node[1]), canonical(node[2]))


def _quantity(value, label):
    from .subject_review import units

    return value * units(label)


def _same(a, b, tolerance=1e-6):
    try:
        av = float(a.magnitude)
        bv = float(b.to(a.units).magnitude)
        if not math.isfinite(av) or not math.isfinite(bv):
            return False
        if av == 0:
            return abs(bv) <= tolerance
        return abs(av - bv) <= tolerance * max(abs(av), abs(bv))
    except Exception:
        return False


def evaluate(node):
    op = node[0]
    if op == "q":
        return _quantity(*node[1])
    if op == "neg":
        return -evaluate(node[1])
    if op == "^":
        if node[2][0] != "q" or node[2][1][1] != "1":
            raise Invalid("Unsupported exponent")
        exponent = node[2][1][0]
        if exponent not in (-3, -2, -1, 0, 1, 2, 3):
            raise Invalid("Unsupported exponent")
        return evaluate(node[1]) ** int(exponent)
    if op in ("+", "-", "*", "/"):
        a, b = evaluate(node[1]), evaluate(node[2])
        if op == "+":
            return a + b
        if op == "-":
            return a - b
        if op == "*":
            return a * b
        return a / b
    raise Invalid("Not a numerical expression")


def _bind(symbolic, numeric, bindings):
    """Match a substitution to the structure of its documented symbolic formula."""
    op = symbolic[0]
    if op == "v":
        value = evaluate(numeric)
        previous = bindings.get(symbolic[1])
        if previous is not None and not _same(previous, value):
            raise Invalid("Inconsistent substitution")
        bindings[symbolic[1]] = value
        return
    if op == "n":
        value = evaluate(numeric)
        if not _same(_quantity(symbolic[1], "1"), value):
            raise Invalid("Changed constant")
        return
    if op == "product":
        if numeric[0] != "product":
            # A single factor may be substituted by a parenthesized expression,
            # but the parser removes redundant parentheses.
            raise Invalid("Substitution does not match the formula")
        for side in (1, 2):
            if len(symbolic[side]) != len(numeric[side]):
                raise Invalid("Substitution does not match the formula")
            for a, b in zip(symbolic[side], numeric[side]):
                _bind(a, b, bindings)
        return
    if op != numeric[0] or len(symbolic) != len(numeric):
        raise Invalid("Substitution does not match the formula")
    for a, b in zip(symbolic[1:], numeric[1:]):
        if isinstance(a, tuple):
            _bind(a, b, bindings)
        elif a != b:
            raise Invalid("Substitution does not match the formula")


def _rounding(text):
    m = re.fullmatch(r"\s*[-+]?\d+(?:\.(\d+))?\s*[A-Za-z%^0-9]*\s*", _normalize(text))
    if not m:
        return 0.0
    return 0.5 * 10 ** (-len(m[1] or ""))


def verified_display(equation, contract=None, plan=None, notes="", teaching=""):
    """Return true only for equivalent documented formulas or checked substitutions."""
    from . import evidence

    try:
        text = _normalize(equation)
        parts = [p.strip() for p in text.split("=")]
        if len(parts) < 2 or any(not p for p in parts) or len(parts) > 5:
            return False
        plan = plan or {}
        formula = plan.get("workedFormula")
        documented = []
        symbols = set()
        if contract:
            documented.extend(row["equation"] for row in evidence.allowed_equations(contract).values())
            if contract.get("analysisSpec"):
                from .analysis_chain import solve

                checked = solve(contract["analysisSpec"])
                if checked.get("type") == "chain":
                    for step in checked["steps"]:
                        documented.append(f'{step["symbol"]} = {step["expression"]}')
                        symbols.add(step["symbol"])
                    symbols.update(row["symbol"] for row in checked["inputs"])
        if formula:
            documented.append(f"{formula['output']} = {formula['expression']}")
            symbols.update(formula["variables"])
            symbols.add(formula["output"])
        for source in (notes, teaching):
            for sentence in re.split(r"[;\n]|(?<=[^\d])\.\s+", source or ""):
                if sentence.count("=") >= 1:
                    pieces = sentence.split("=")
                    for i in range(len(pieces) - 1):
                        lhs, rhs = pieces[i].strip(), pieces[i + 1].strip().rstrip(".")
                        if re.fullmatch(r"[A-Za-zα-ωΑ-ΩΔ][\w]*", lhs):
                            documented.append(lhs + " = " + rhs)

        for known in documented:
            kp = [p.strip() for p in _normalize(known).split("=")]
            if len(kp) != 2:
                continue
            local = set(symbols)
            # Preserve named outputs such as a multi-letter left-hand symbol.
            if re.fullmatch(r"[A-Za-z]{2,}", kp[0]) and kp[0] in symbols:
                local.add(kp[0])
            try:
                left = canonical(parse(kp[0], local))
                right = canonical(parse(kp[1], local))
                candidate_left = canonical(parse(parts[0], local))
            except (ValueError, RecursionError):
                continue

            aliases = {left}
            matching_formula = None
            if formula:
                try:
                    fl = canonical(parse(formula["output"], local))
                    fr = canonical(parse(formula["expression"], local))
                    if fr == right and (fl == left or _compatible_alias(formula, kp[0], contract)):
                        aliases.update((fl, left))
                        matching_formula = formula
                except (ValueError, RecursionError):
                    pass
            if candidate_left not in aliases:
                continue
            try:
                second = canonical(parse(parts[1], local))
                symbolic = second == right
            except (ValueError, RecursionError):
                symbolic = False

            if symbolic and len(parts) == 2:
                return True

            if symbolic:
                remainder = parts[2:]
            else:
                remainder = parts[1:]
            if not remainder:
                continue
            try:
                trees = [parse(p, numeric=True) for p in remainder]
                values = [evaluate(t) for t in trees]
                bindings = {}
                first = canonical(trees[0])
                substituted = False
                try:
                    _bind(right, first, bindings)
                    substituted = True
                except (ValueError, ArithmeticError, TypeError):
                    bindings = {}

                if matching_formula:
                    from .subject_review import compute

                    result = compute(matching_formula)
                    expected = _quantity(result["value"], result["unit"])
                    if substituted:
                        for name, value in bindings.items():
                            if name in matching_formula["variables"]:
                                row = matching_formula["variables"][name]
                                if not _same(_quantity(row["value"], row["unit"]), value):
                                    raise Invalid("Substitution differs from the worked inputs")
                            elif name == "π":
                                if not _same(_quantity(math.pi, "1"), value, tolerance=0.002):
                                    raise Invalid("Incorrect constant")
                            else:
                                raise Invalid("Unknown substituted variable")
                    elif len(remainder) != 1 or trees[0][0] not in ("q", "neg"):
                        raise Invalid("Substitution does not match the formula")
                else:
                    if not substituted:
                        raise Invalid("Substitution does not match the formula")
                    expected = values[0]
                    # Every substituted input must occur in the supplied evidence.
                    supplied = (notes or "") + "\n" + (teaching or "")
                    supplied_values = []
                    for m in re.finditer(
                        r"(?<![\w.])([-+−]?\d+(?:,\d{3})*(?:\.\d+)?)\s*([A-Za-z]+(?:\^[1-6]|[²³])?|%)?",
                        supplied,
                    ):
                        try:
                            supplied_values.append(
                                _quantity(float(m[1].replace(",", "").replace("−", "-")),
                                          _normalize(m[2]) if m[2] else "1")
                            )
                        except ValueError:
                            continue
                    for name, value in bindings.items():
                        if name == "π" and _same(_quantity(math.pi, "1"), value, tolerance=0.002):
                            continue
                        if not any(_same(v, value) for v in supplied_values):
                            raise Invalid("Undocumented substituted input")

                for part, value in zip(remainder, values):
                    if _same(expected, value):
                        continue
                    rounding = _rounding(part)
                    if rounding and trees[remainder.index(part)][0] == "q":
                        unit = trees[remainder.index(part)][1][1]
                        converted = float(expected.to(value.units).magnitude)
                        if abs(converted - float(value.magnitude)) <= rounding + 1e-9:
                            continue
                    raise Invalid("Incorrect numerical substitution")
                return True
            except Exception:
                continue
        return False
    except (ValueError, TypeError, KeyError, ArithmeticError, RecursionError, AttributeError):
        return False


def _compatible_alias(formula, symbol, contract):
    # The server's worked examples may name an output in words. Only established
    # equivalent names are interchangeable; identical expressions alone are insufficient.
    aliases = {
        ("stress", "σ"),
        ("strain", "ε"),
    }
    return (formula.get("output"), symbol) in aliases
