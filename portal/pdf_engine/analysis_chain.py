"""Server-computed, multi-step illustrative analyses for any quantitative subject."""

import ast
import copy
import itertools
import keyword
import math
import re

from .subject_review import registry, units

_SYMBOL = re.compile(r"[A-Za-z][A-Za-z0-9]{0,9}")
_FUNCTIONS = {"exp", "ln", "log", "log2", "log10", "sqrt", "sin", "cos", "tan", "asin", "acos", "atan", "abs"}


def fmt(value):
    # Physical constants and SI results can be far below 1e-10 (1.602e-19 J); only exact zero prints as 0.
    if value == 0:
        return "0"
    # Plain large integers are checked to the nearest whole number, so retain every integer digit.
    if 100000 <= abs(value) < 1e9:
        return f"{value:.0f}"
    shown = f"{value:.5g}"
    if "e" in shown and 1e-4 <= abs(value) < 1e9:
        from decimal import Decimal

        return format(Decimal(shown), "f")
    return shown


def input_fmt(value):
    """Preserve supplied large fractional inputs instead of rounding them to whole numbers."""
    if 100000 <= abs(value) < 1e9 and not float(value).is_integer():
        from decimal import Decimal

        return format(Decimal(str(float(value))), "f")
    return fmt(value)


_UNIT_POWER = re.compile(r"(?<![A-Za-z])(mm|cm|km|m|s)([2-4])(?![0-9])")


def _engineering_unit(label):
    """Read compound units as engineering texts write them.

    In W/m²·K, W/m²K, W/mK, W/(m·K) and J/kg·K every factor after a single solidus is in
    the denominator, and mK inside a compound unit is metre-kelvin rather than millikelvin.
    """
    label = _UNIT_POWER.sub(r"\1^\2", label)
    label = re.sub(r"(\^[1-6])(?=[A-Za-z])", r"\1*", label)
    grouped = re.fullmatch(r"([^/()]+)/\(([^/()]+)\)", label)
    if grouped:
        numerator, denominator = grouped[1], grouped[2]
    elif label.count("/") == 1 and "(" not in label:
        numerator, denominator = label.split("/")
    else:
        return label

    def factors(part):
        return [x for token in part.split("*") for x in (["m", "K"] if token == "mK" else [token])]

    return "*".join(factors(numerator)) + "/" + "/".join(factors(denominator))


def _unit(label):
    if label in ("dimensionless", "", None):
        label = "1"
    if not isinstance(label, str):
        raise ValueError("Invalid analysis unit")
    label = label.replace("²", "^2").replace("³", "^3").replace("**", "^")
    label = label.strip().replace("·", "*").replace("⋅", "*").replace("×", "*")
    label = re.sub(r"\s*([*/])\s*", r"\1", label)
    label = re.sub(r"(?<=[A-Za-z0-9])\s+(?=[A-Za-z(])", "*", label)
    label = _engineering_unit(label)
    label = {"unitless": "1", "%": "percent"}.get(label, label)
    counts = {
        "people", "person", "persons", "individuals", "patients", "items", "elements",
        "nodes", "vertices", "edges", "operations", "ops", "steps", "events",
        "samples", "observations", "queries", "comparisons", "requests",
    }
    if label in counts:
        return registry().dimensionless, label
    from pint.errors import PintError

    # Printed symbols (kΩ, µF) stay in the label; the registry reads their ASCII names.
    parse = label.replace("Ω", "ohm").replace("\u2126", "ohm").replace("Ohm", "ohm")
    parse = re.sub(r"[µμ](?=[A-Za-z])", "u", parse)
    try:
        if re.fullmatch(r"1(?:/[A-Za-z]+(?:\^[1-6])?){1,4}", parse):
            unit = registry().dimensionless
            for part in parse.split("/")[1:]:
                unit = unit / units(part)
            return unit, label
        return units(parse), label
    except PintError as exc:
        raise ValueError(
            f"Unknown analysis unit '{label}'. Use SI units, or '1' for dimensionless quantities."
        ) from exc


_NAMED_UNITS = (
    ("Ω", "ohm"), ("F", "farad"), ("H", "henry"), ("V", "volt"), ("W", "watt"),
    ("N", "newton"), ("Pa", "pascal"), ("S", "siemens"), ("T", "tesla"), ("Wb", "weber"),
)
_BASE_SYMBOLS = {"kg", "m", "s", "A", "K", "mol", "cd"}


def _named_unit(label):
    """The SI symbol for a label spelled out in base units, such as kg*m^2/s^3/A^2 for Ω."""
    names = re.findall(r"[A-Za-z]+", label)
    if len(names) < 3 or not set(names) <= _BASE_SYMBOLS:
        return None
    try:
        parsed = registry().parse_units(label.replace("^", "**"))
    except Exception:
        return None
    for symbol, name in _NAMED_UNITS:
        try:
            if math.isclose((1 * parsed).to(name).magnitude, 1.0, rel_tol=1e-12):
                return symbol
        except Exception:
            continue
    return None


def display_unit(label):
    period = re.fullmatch(r"1/(year|month|week|day|hour)", label)
    if period:
        return "per " + period[1]
    named = _named_unit(label)
    if named:
        return named
    if label.count("/") > 1:
        numerator, *denominator = label.split("/")
        label = numerator + "/(" + "·".join(denominator) + ")"
    label = re.sub(r"(?<![A-Za-z])([kMGmuµμ]?)(?:ohm|Ohm)s?(?![A-Za-z])", r"\1Ω", label.replace("*", "·"))
    return label.replace("^2", "²").replace("^3", "³").replace("^4", "⁴")


_COHERENT_UNITS = (
    ("J", "joule"), ("W", "watt"), ("N", "newton"), ("Pa", "pascal"), ("C", "coulomb"), ("V", "volt"),
    ("Ω", "ohm"), ("F", "farad"), ("H", "henry"), ("S", "siemens"), ("T", "tesla"), ("Wb", "weber"),
)


_MOMENT_UNIT_RE = re.compile(r"^(?:[kMGmµμ]?N\s*[·*]\s*(?:mm|cm|m)|lbf\s*[·*]\s*ft|kgf\s*[·*]\s*m)$", re.I)
_MOMENT_NAME_RE = re.compile(
    r"\b(?:moment|torque|flexural\s+(?:strength|capacity|resistance)|bending\s+(?:moment|capacity))\b",
    re.I,
)


def _coherent(quantity, unit_hint="", name_hint=""):
    """A quantity's magnitude in coherent SI units and the unit text, preferring N·m for moments/torque and J for energy."""
    base = quantity.to_base_units()
    try:
        if base.dimensionality == registry().Quantity(1, "joule").dimensionality:
            hint_u = str(unit_hint or "").strip()
            if _MOMENT_UNIT_RE.match(hint_u) or _MOMENT_NAME_RE.search(str(name_hint or "")):
                return float(base.to("N*m").magnitude), "N·m"
    except Exception:
        pass
    for symbol, name in _COHERENT_UNITS:
        try:
            if base.dimensionality == registry().Quantity(1, name).dimensionality:
                return float(base.to(name).magnitude), symbol
        except Exception:
            continue
    text = "" if base.dimensionless else f"{base.units:~P}"
    return float(base.magnitude), text


def quantity_text(value, label):
    if label == "1":
        return fmt(value)
    if label == "percent":
        return fmt(value) + "%"
    return f"{fmt(value)} {display_unit(label)}"


def _finite(value):
    if type(value) not in (int, float) or not math.isfinite(value) or abs(value) > 1e15:
        raise ValueError("Analysis inputs must be finite numbers")
    return float(value)


# Physical constants such as the Avogadro constant (6.022e23 1/mol) are legitimate inputs.
_INPUT_LIMIT = 1e30


def _input_value(symbol, value):
    if type(value) not in (int, float) or not math.isfinite(value):
        raise ValueError(f"Analysis input {symbol} must be a finite number")
    if abs(value) > _INPUT_LIMIT:
        raise ValueError(f"Analysis input {symbol} exceeds the supported magnitude of 1e30")
    return float(value)


def _text(value, limit, name):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Missing analysis {name}")
    value = " ".join(value.split())
    if len(value) > limit:
        raise ValueError(f"Analysis {name} is too long")
    return value


def evaluate_text(expression):
    if not isinstance(expression, str) or not expression or len(expression) > 180:
        raise ValueError("Invalid analysis expression")
    return (
        expression.replace("×", "*").replace("÷", "/").replace("−", "-")
        .replace("²", "**2").replace("³", "**3").replace("^", "**")
    )


def evaluate(expression, values):
    """Evaluate a restricted expression while preserving physical dimensions."""
    expression = evaluate_text(expression)
    try:
        tree = ast.parse(expression, mode="eval")
    except SyntaxError as exc:
        raise ValueError("Invalid analysis expression") from exc
    if len(list(ast.walk(tree))) > 70:
        raise ValueError("Analysis expression is too complex")
    q = registry()

    def dimensionless(v):
        try:
            return float(v.to("").magnitude)
        except Exception as exc:
            raise ValueError("A dimensionless value is required here") from exc

    def walk(n):
        if isinstance(n, ast.Constant) and type(n.value) in (int, float):
            return _finite(n.value) * q.dimensionless
        if isinstance(n, ast.Name):
            if n.id == "pi" and "pi" not in values:
                return math.pi * q.dimensionless
            if n.id not in values:
                raise ValueError(f"Undefined analysis variable {n.id}")
            return values[n.id]
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, (ast.USub, ast.UAdd)):
            v = walk(n.operand)
            return -v if isinstance(n.op, ast.USub) else v
        if isinstance(n, ast.BinOp):
            a, b = walk(n.left), walk(n.right)
            if isinstance(n.op, ast.Add):
                return a + b
            if isinstance(n.op, ast.Sub):
                return a - b
            if isinstance(n.op, ast.Mult):
                return a * b
            if isinstance(n.op, ast.Div):
                return a / b
            if isinstance(n.op, ast.Pow):
                exponent = dimensionless(b)
                if abs(exponent) > 1000:
                    raise ValueError("Analysis exponent is too large")
                return a ** exponent
        if (
            isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
            and n.func.id in _FUNCTIONS and len(n.args) == 1 and not n.keywords
        ):
            a = walk(n.args[0])
            name = n.func.id
            if name == "sqrt":
                return a ** 0.5
            if name == "abs":
                return abs(a)
            if name in ("sin", "cos", "tan"):
                angle = a.to("rad").magnitude if a.dimensionality else dimensionless(a)
                return getattr(math, name)(angle) * q.dimensionless
            x = dimensionless(a)
            if name in ("asin", "acos", "atan"):
                if name != "atan" and not -1 <= x <= 1:
                    raise ValueError(f"{name} needs a dimensionless value between -1 and 1")
                return getattr(math, name)(x) * q.radian
            return {
                "exp": math.exp, "ln": math.log, "log": math.log,
                "log2": math.log2, "log10": math.log10,
            }[name](x) * q.dimensionless
        raise ValueError(
            "Unsupported operation in analysis. Use arithmetic and exp, ln, log2, log10, sqrt, sin, cos, tan, "
            "asin, acos, atan or abs."
        )

    try:
        result = walk(tree.body)
        magnitude = float(result.magnitude)
        if isinstance(result.magnitude, complex) or not math.isfinite(magnitude):
            raise ValueError("Analysis result is not a finite real number")
        return result
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError(f"Could not verify analysis expression {expression}: {type(exc).__name__}") from exc


def _display_expression(expression):
    # Display the natural-logarithm convention explicitly.
    expression = re.sub(r"\blog\s*\(", "ln(", expression)
    return " ".join(
        expression.replace("**", "^").replace("*", " × ").replace("/", " / ").split()
    )


def _normalize_symbols(spec):
    """Convert subscript-style identifiers such as P_kin into displayable symbols."""
    import copy

    spec = copy.deepcopy(spec)
    inputs = spec.get("inputs")
    steps = spec.get("steps")
    if not isinstance(inputs, dict) or not isinstance(steps, list):
        return spec
    names = list(inputs) + [
        s.get("symbol") for s in steps if isinstance(s, dict)
    ]
    mapping = {}
    for name in names:
        if isinstance(name, str) and re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,30}", name) and "_" in name:
            mapping[name] = name.replace("_", "")[:10]
        candidate = mapping.get(name, name) if isinstance(name, str) else name
        # Python keywords such as lambda (a wavelength) cannot be parsed as variable names.
        if isinstance(candidate, str) and keyword.iskeyword(candidate):
            replacement = candidate + "Val"
            if replacement in names or replacement in mapping.values():
                raise ValueError(f"Analysis symbol '{candidate}' is reserved; choose another symbol.")
            mapping[name] = replacement
            candidate = replacement
        # Distinguish indexed variables such as m2 from square and cubic units.
        if isinstance(candidate, str) and re.fullmatch(r"(?:mm|cm|km|m|s)[234]", candidate):
            unit_name, digit = candidate[:-1], candidate[-1]
            replacement = f"{unit_name}Index{digit}"
            while replacement in names or replacement in mapping.values():
                replacement = replacement[:-1] + "X" + digit if len(replacement) < 10 else replacement[:5] + "Z" + digit
                if replacement in names or replacement in mapping.values():
                    raise ValueError("Analysis symbols collide with unit notation.")
            mapping[name] = replacement
    if not mapping:
        return spec
    converted = [mapping.get(n, n) if isinstance(n, str) else n for n in names]
    if len({str(n) for n in converted}) != len(converted):
        raise ValueError("Analysis symbols collide after removing underscores.")

    def replace(value):
        if isinstance(value, str):
            return re.sub(r"\b[A-Za-z][A-Za-z0-9_]*\b", lambda m: mapping.get(m[0], m[0]), value)
        return value

    spec["inputs"] = {mapping.get(k, k): v for k, v in inputs.items()}
    for step in steps:
        if isinstance(step, dict):
            if isinstance(step.get("symbol"), str):
                step["symbol"] = mapping.get(step["symbol"], step["symbol"])
            if "expression" in step:
                step["expression"] = replace(step["expression"])
    for check in spec.get("checks") or []:
        if isinstance(check, dict):
            for side in ("left", "right"):
                if side in check:
                    check[side] = replace(check[side])
    for original, replacement in mapping.items():
        if re.fullmatch(r"(?:mm|cm|km|m|s)Index[234]", replacement) and isinstance(spec.get("assumptions"), str):
            spec["assumptions"] = re.sub(
                r"\b" + re.escape(original) + r"\b", replacement, spec["assumptions"]
            )
    return spec


def _scaled_dimensionless(quantity):
    try:
        one = 1 * quantity
        return not one.dimensionality and not math.isclose(float(one.to("").magnitude), 1.0)
    except Exception:
        return True


def _bare_factors(expression):
    """Bare numeric literals sized like unit conversion factors, ignoring exponents."""
    try:
        tree = ast.parse(evaluate_text(expression), mode="eval")
    except (SyntaxError, ValueError):
        return []
    exponents = {id(n.right) for n in ast.walk(tree) if isinstance(n, ast.BinOp) and isinstance(n.op, ast.Pow)}
    found = []
    for n in ast.walk(tree):
        if isinstance(n, ast.Constant) and type(n.value) in (int, float) and id(n) not in exponents:
            if abs(n.value) >= 10 or 0 < abs(n.value) <= 0.1:
                found.append(float(n.value))
    return found


def _stated_arithmetic(expression, stated, unit):
    """Value of the expression from the printed magnitudes alone, or None when angles,
    percentages or other scaled dimensionless units legitimately change the magnitude."""
    names = set(re.findall(r"\b[A-Za-z][A-Za-z0-9]*\b", expression)) & set(stated)
    if _scaled_dimensionless(unit) or any(_scaled_dimensionless(stated[n][1]) for n in names):
        return None
    q = registry()
    plain = {n: stated[n][0] * q.dimensionless for n in names}
    try:
        return float(evaluate(expression, plain).to("").magnitude)
    except Exception:
        return None


def _cancels(expression, values, unit, value):
    """A top-level sum or difference whose terms cancel to floating-point noise is exactly zero."""
    try:
        node = ast.parse(evaluate_text(expression), mode="eval").body
        if not (isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Sub))):
            return False
        terms = [
            abs(float(evaluate(ast.unparse(side), values).to(unit).magnitude))
            for side in (node.left, node.right)
        ]
    except Exception:
        return False
    return abs(value) <= 1e-12 * max(terms)


_NAMED_DIMENSIONS = (
    ("time", "s"), ("length", "m"), ("mass", "kg"), ("electric charge", "C"), ("area", "m^2"),
    ("volume", "m^3"), ("speed", "m/s"), ("force", "N"), ("energy", "J"), ("power", "W"),
    ("pressure", "Pa"), ("voltage", "V"), ("current", "A"), ("temperature", "K"), ("amount of substance", "mol"),
)


def _reference_hint(expression, values, factor, symbol):
    """Empirical and code formulas often take a dimensional input as a pure number of its unit."""
    for name in dict.fromkeys(_SYMBOL.findall(expression or "")):
        quantity = (values or {}).get(name)
        if quantity is None or getattr(quantity, "dimensionality", None) != factor.dimensionality:
            continue
        ref = name[:7] + "Ref"
        stated = f"{quantity.units:~P}" or symbol
        return (
            f" If the relation is an empirical or design-code formula that takes {name} as a number of "
            f"{stated}, add an input {ref} = 1 {stated} and write ({name} / {ref}) in place of {name}."
        )
    return ""


def _check_unit_hint(check, left, right, stated_values):
    """Numbers in a check are dimensionless, so a limit with units must be a declared input."""
    message = "Consistency check compares incompatible units"
    for side, other, quantity in (("right", "left", left), ("left", "right", right)):
        literal = check.get(side)
        bare = type(literal) in (int, float) or (
            isinstance(literal, str) and re.fullmatch(r"\s*[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?\s*", literal)
        )
        declared = stated_values.get(str(check.get(other)).strip())
        try:
            unit = f"{declared[1] if declared else quantity.to_base_units().units:~P}"
        except Exception:
            unit = ""
        if bare and unit:
            name = re.sub(r"\W", "", str(check.get(other)))[:7] or "check"
            return (
                f"{message}: {check.get(other)} is in {unit} but {str(literal).strip()} is a bare number, and "
                f"numbers in checks are dimensionless. Add an input {name}Limit = {str(literal).strip()} {unit} "
                f"and compare {check.get(other)} with {name}Limit."
            )
    return message


def _dimension_gap(result, unit, expression="", values=None):
    """Name the single extra or missing factor between a produced and a declared unit."""
    try:
        produced = result.units
        for name, symbol in _NAMED_DIMENSIONS:
            factor = units(symbol)
            if (produced / (unit * factor)).dimensionless:
                return (
                    f" The expression has an extra factor of {name}: divide by an input quantity in "
                    f"{symbol}, or declare a unit of the produced dimension."
                    + _reference_hint(expression, values, factor, symbol)
                )
            if (produced * factor / unit).dimensionless:
                return (
                    f" The expression lacks a factor of {name}: multiply by an input quantity in "
                    f"{symbol}, or declare a unit of the produced dimension."
                    + _reference_hint(expression, values, factor, symbol)
                )
    except Exception:
        return ""
    return ""


_ELEMENTARY_CHARGE_C = 1.602176634e-19


def _divided_elementary_charge(expression, stated_values, result, unit):
    """The elementary charge an energy step divides by, when the step yields volts but is declared as energy."""
    try:
        if not ((unit / units("J")).dimensionless and (result.units / units("V")).dimensionless):
            return None
        match = re.fullmatch(r"(.+?)\s*/\s*([A-Za-z][A-Za-z0-9]*)\s*", expression)
        if not match or match[1].count("(") != match[1].count(")"):
            return None
        stated = stated_values.get(match[2])
        if stated is None:
            return None
        magnitude, stated_unit = stated
        charge = (magnitude * stated_unit).to("C").magnitude
        if math.isclose(charge, _ELEMENTARY_CHARGE_C, rel_tol=1e-6):
            return magnitude * stated_unit
    except Exception:
        return None
    return None


_DECIBEL_LEVEL = re.compile(
    r"^\s*-?\s*(?:10|20)\s*\*\s*log10\s*\(|log10\s*\(.*\)\s*\*\s*(?:10|20)\s*$"
)


def _decibel_level(expression, label_text, result, unit, label):
    """A level such as 20 * log10(H) is a dimensionless number reported in dB."""
    declared = str(unit) == "decibel" or (
        label == "1" and re.search(r"\bdB\b|decibel", label_text, re.I)
    )
    if not declared or not _DECIBEL_LEVEL.search(expression):
        return None
    try:
        return float(result.to("").magnitude)
    except Exception:
        return None


_NUMBER_TEXT = re.compile(r"(?<![\w.])[-+]?\d+(?:,\d{3})*(?:\.\d+)?(?:[eE][-+]?\d+)?")
_ASSUMPTION_WORDS = re.compile(
    r"\b(?:assum\w*|neglect\w*|ignor\w*|ideal\w*|steady|constant|uniform\w*|linear\w*|independent\w*|"
    r"negligible|approximat\w*|treated|treat\w*|lossless|frictionless|isotropic|homogeneous|equilibrium|"
    r"without|no|only|per|each|average|typical|simplif\w*|lumped|incompressible|adiabatic|isothermal)\b",
    re.I,
)


def _redundant_conversions(expression, values, unit, candidates):
    """Conversion-factor inputs whose removal makes the step's units consistent."""
    used = [s for s in candidates if re.search(rf"\b{re.escape(s)}\b", expression)]
    one = registry().dimensionless
    for size in (1, 2):
        for group in itertools.combinations(used, size):
            trial = {**values, **{s: 1 * one for s in group}}
            try:
                evaluate(expression, trial).to(unit)
            except Exception:
                continue
            return list(group)
    return []


def _frequency_label(label, description):
    """Write a cyclic frequency declared as 1/s in Hz; angular frequency is not measured in Hz."""
    if label in ("1/s", "s^-1") and re.search(r"frequenc", description, re.I) and not re.search(
        r"angular", description, re.I,
    ):
        return "Hz"
    return label


def _percentage_label(label, description, expression):
    """A dimensionless step labelled as a percentage and computed as x * 100 is reported in %."""
    if label == "1" and re.search(r"percent|%", description, re.I) and re.search(
        r"(?<![\w.])100(?![\w.])", expression,
    ):
        return "percent"
    return label


_JOULE_TO_MOMENT = {
    "J": "N*m", "joule": "N*m", "joules": "N*m",
    "kJ": "kN*m", "kilojoule": "kN*m", "kilojoules": "kN*m",
    "MJ": "MN*m", "megajoule": "MN*m", "megajoules": "MN*m",
}


def _moment_label(label, description):
    """Write a bending moment, torque, or flexural capacity declared in J/kJ/MJ as N·m/kN·m/MN·m."""
    mapped = _JOULE_TO_MOMENT.get(str(label or "").strip())
    if mapped and _MOMENT_NAME_RE.search(str(description or "")):
        return mapped
    return label


def _without_restated_inputs(assumptions, values):
    """Drop assumption sentences that only list input values, which the Inputs list states next."""
    stated = [float(v) for v in values if type(v) in (int, float) and math.isfinite(v)]
    kept = []
    for sentence in re.split(r"(?<=[.;])\s+", assumptions.strip()):
        numbers = [float(n.replace(",", "")) for n in _NUMBER_TEXT.findall(sentence)]
        if len(numbers) >= 2 and not _ASSUMPTION_WORDS.search(sentence) and all(
            any(math.isclose(n, v, rel_tol=1e-9, abs_tol=1e-12) for v in stated) for n in numbers
        ):
            continue
        kept.append(sentence)
    return " ".join(kept).strip()


def _symbol_error(role, symbol):
    shown = str(symbol)[:40]
    if symbol in _FUNCTIONS:
        return f"Analysis {role} symbol '{shown}' is a function name; choose another symbol."
    return (
        f"Invalid analysis {role} symbol '{shown}': use a letter followed by at most nine letters "
        "or digits, with no spaces, underscores or Greek letters (for example kComp or Rbase)."
    )


def solve_chain(spec):
    if not isinstance(spec, dict):
        raise ValueError("Missing multi-step analysis")
    spec = _normalize_symbols(spec)
    assumptions = _text(spec.get("assumptions"), 420, "assumptions")
    inputs = spec.get("inputs")
    steps = spec.get("steps")
    if not isinstance(inputs, dict) or not 1 <= len(inputs) <= 10:
        raise ValueError("Supply between one and ten analysis inputs")
    if not isinstance(steps, list) or not 1 <= len(steps) <= 8:
        raise ValueError("Supply between one and eight analysis steps")
    values, numeric, stated_values = {}, {}, {}
    input_rows = []
    conversions = []
    conversion_inputs = []
    for symbol, row in inputs.items():
        if not isinstance(symbol, str) or not _SYMBOL.fullmatch(symbol) or symbol in _FUNCTIONS:
            raise ValueError(_symbol_error("input", symbol))
        if not isinstance(row, dict):
            raise ValueError("Invalid analysis input")
        value = _input_value(symbol, row.get("value"))
        meaning = _text(row.get("meaning"), 80, "input meaning")
        input_unit = row.get("unit")
        if isinstance(input_unit, str) and input_unit.strip().casefold() in (
            "cel", "°c", "℃", "degc", "celsius", "degrees celsius",
        ):
            difference = bool(re.search(
                r"\b(?:difference|change|rise|drop|increase|decrease|delta)\b", meaning, re.I,
            ))
            converted = value if difference else value + 273.15
            if converted < 0 and not difference:
                raise ValueError("Temperature is below absolute zero")
            conversions.append(
                f"{symbol}: {input_fmt(value)} °C = {input_fmt(converted)} K"
                + (" (temperature difference)" if difference else "")
            )
            value = round(converted, 10)
            input_unit = "K"
        unit, label = _unit(input_unit)
        label = _frequency_label(label, meaning)
        values[symbol] = value * unit
        stated_values[symbol] = (value, unit)
        numeric[symbol] = input_fmt(value)
        input_rows.append(dict(symbol=symbol, value=value, unit=label, meaning=meaning))
        if re.search(r"conver|factor|scale", meaning, re.I) or (
            value > 0 and math.isclose(math.log10(value), round(math.log10(value)), abs_tol=1e-12)
        ):
            conversion_inputs.append(symbol)

    results = []
    for step in steps:
        if not isinstance(step, dict):
            raise ValueError("Invalid analysis step")
        symbol = step.get("symbol")
        if not isinstance(symbol, str) or not _SYMBOL.fullmatch(symbol) or symbol in _FUNCTIONS:
            raise ValueError(_symbol_error("step", symbol))
        if symbol in values:
            raise ValueError(f"Analysis step symbol '{symbol}' is already used; step symbols must be unique")
        label_text = _text(step.get("label"), 48, "step label")
        expression = _text(step.get("expression"), 180, "expression")
        expression = re.sub(r"\blog\s*\(", "ln(", expression)
        unit, label = _unit(step.get("unit"))
        label = _moment_label(
            _percentage_label(_frequency_label(label, label_text), label_text, expression),
            label_text,
        )
        result = evaluate(expression, values)
        if _decibel_level(expression, label_text, result, unit, label) is not None:
            unit, label = registry().dimensionless, "dB"
        charge = _divided_elementary_charge(expression, stated_values, result, unit)
        if charge is not None:
            # E[J] / e declared in eV is the standard conversion: 1 eV = e x 1 V exactly.
            result = result * charge
        try:
            value = float(result.to(unit).magnitude)
        except Exception as exc:
            produced = getattr(result, "units", None)
            removable = _redundant_conversions(expression, values, unit, conversion_inputs)
            gap = (
                f" Remove {' and '.join(removable)} from the expression: declared units already convert "
                "automatically (nm to m, kJ to J), so a separate conversion factor converts twice."
                if removable else _dimension_gap(result, unit, expression, values)
            )
            raise ValueError(
                f"Incompatible units for {symbol}: its expression gives {produced} "
                f"({getattr(result, 'dimensionality', 'unknown dimension')}), which cannot be expressed "
                f"in '{label}'.{gap} Declare a unit of the same dimension; "
                "compatible units convert automatically, so an energy in J may be declared directly in eV."
            ) from exc
        if not math.isfinite(value):
            raise ValueError("Analysis result is outside the supported range")
        if value and _cancels(expression, values, unit, value):
            value = 0.0
        factors = _bare_factors(expression)
        stated = _stated_arithmetic(expression, stated_values, unit) if factors else None
        if stated is not None and not math.isclose(stated, value, rel_tol=1e-6, abs_tol=1e-12):
            raise ValueError(
                f"Step {symbol} multiplies or divides by the bare number {fmt(max(factors, key=abs))} and is "
                f"also declared in '{label}', so the unit conversion is applied twice: the stated "
                f"numbers give {fmt(stated)} but the units turn the result into {fmt(value)}. Drop the "
                "factor and let the declared units convert automatically (an input in nm is already "
                "converted to m); only when no unit expresses the conversion, give the factor as an input "
                "with its units (for example secYear = 31536000 s/a or kgPerT = 1000 kg/t). The "
                f"expression currently gives {result.units}."
            )
        if abs(value) > 1e15:
            raise ValueError(
                f"Analysis result {symbol} = {fmt(value)} {display_unit(label)} is outside the supported range."
            )
        substituted = re.sub(
            r"\b[A-Za-z][A-Za-z0-9]*\b",
            lambda m: (
                f"({numeric[m[0]]})" if numeric[m[0]].startswith("-") else numeric[m[0]]
            ) if m[0] in numeric else m[0],
            expression,
        )
        values[symbol] = result
        stated_values[symbol] = (value, unit)
        numeric[symbol] = fmt(value)
        results.append(dict(
            symbol=symbol, label=label_text, expression=expression,
            substitution=substituted, value=value, unit=label,
        ))

    checks = []
    for check in spec.get("checks") or []:
        if not isinstance(check, dict) or len(checks) >= 4:
            raise ValueError("Invalid analysis consistency check")
        label_text = _text(check.get("label"), 100, "check label")
        sides = []
        for side in ("left", "right"):
            expression = check.get(side)
            if type(expression) in (int, float):
                expression = str(_finite(expression))
            sides.append(evaluate(_text(expression, 180, "check"), values))
        left, right = sides
        relation = check.get("relation", "=")
        relation = {"==": "=", "≤": "<=", "≥": ">="}.get(relation, relation) if isinstance(relation, str) else None
        if relation not in ("=", "<", "<=", ">", ">="):
            raise ValueError("Consistency check relation must be =, <, <=, > or >=")
        try:
            left_zero = isinstance(check["left"], str) and re.fullmatch(r"[+-]?0+(?:\.0+)?", check["left"].strip())
            right_zero = isinstance(check["right"], str) and re.fullmatch(r"[+-]?0+(?:\.0+)?", check["right"].strip())
            if type(check["left"]) in (int, float) and check["left"] == 0:
                left_zero = True
            if type(check["right"]) in (int, float) and check["right"] == 0:
                right_zero = True
            if right_zero and not left_zero:
                a = float(left.to_base_units().magnitude)
                b = 0.0
            elif left_zero and not right_zero:
                a = 0.0
                b = float(right.to_base_units().magnitude)
            else:
                a = float(left.to_base_units().magnitude)
                b = float(right.to(left.units).to_base_units().magnitude)
        except Exception as exc:
            raise ValueError(_check_unit_hint(check, left, right, stated_values)) from exc
        # Unit conversion leaves rounding noise, so a value equal to its limit satisfies <= and >=.
        # SI magnitudes can be tiny (1e-19 J), so the tolerance must stay relative.
        equal = math.isclose(a, b, rel_tol=1e-6)
        satisfied = {
            "=": equal,
            "<": a < b and not equal,
            "<=": a <= b or equal,
            ">": a > b and not equal,
            ">=": a >= b or equal,
        }[relation]
        if relation in ("<", "<=") and math.isclose(b, 0.375, abs_tol=1e-3):
            block_syms = {
                r["symbol"] for r in results
                if re.search(r"\b(?:whitney|stress\s+block)\b", r.get("label", ""), re.I)
            }
            left_expr = str(check.get("left") or "").strip()
            m_ratio = re.fullmatch(r"([A-Za-z][A-Za-z0-9]*)\s*/\s*([A-Za-z][A-Za-z0-9]*)", left_expr)
            if m_ratio and m_ratio.group(1) in block_syms:
                raise ValueError(
                    "The ACI 318 tension-controlled ductility limit 0.375 applies to the neutral-axis depth ratio "
                    "c / d (where c = a / beta1), not directly to the Whitney stress-block depth ratio a / d "
                    "(for beta1 = 0.85, a / d <= 0.31875). Compute neutral-axis depth c = a / beta1 and check c / d <= 0.375."
                )
        if not satisfied:
            raise ValueError(
                f"Analysis consistency check failed: {label_text}. "
                f"Left side is {fmt(left.magnitude)} {left.units}; "
                f"right side is {fmt(right.magnitude)} {right.units}; relation {relation}. "
                "Use = only for equal quantities, or specify an inequality relation for a limit."
            )
        if relation != "=":
            shown = {"<": "<", "<=": "≤", ">": ">", ">=": "≥"}[relation]
            label_text += (
                f" ({_display_expression(str(check['left']))} {shown} "
                f"{_display_expression(str(check['right']))})"
            )
        checks.append(label_text)

    input_text = "; ".join(
        f"{r['meaning']} {r['symbol']} = {input_fmt(r['value'])}"
        + ("" if r["unit"] == "1" else "%" if r["unit"] == "percent" else " " + display_unit(r["unit"]))
        for r in input_rows
    )
    lines = []
    rows = [["Quantity", "Calculation", "Result"]]
    from .quality_gate import check_inline_arithmetic

    exact = {r["symbol"]: r["value"] for r in input_rows + results}
    # Degree-valued symbols keep their mark so a printed tan(18.2°) is not read as radians.
    degrees = {
        r["symbol"] for r in input_rows + results
        if str(r["unit"]).strip().lower() in ("deg", "degree", "degrees", "°")
    }
    # Once a value is printed with extra precision, every later substitution prints it the same way.
    raised = {}

    def substitute(expression, precision=0):
        def value_text(match):
            name = match[0]
            if name not in exact:
                return name
            digits = max(precision, raised.get(name, 0))
            if not digits:
                value = numeric[name]
            else:
                value = f"{exact[name]:.{digits}g}"
                if "e" in value and 1e-4 <= abs(exact[name]) < 1e9:
                    from decimal import Decimal
                    value = format(Decimal(value), "f")
            if name in degrees:
                value += "°"
            return f"({value})" if value.startswith("-") else value

        return re.sub(r"\b[A-Za-z][A-Za-z0-9]*\b", value_text, expression)

    def coherent_substitution(r):
        """Substitute coherent SI magnitudes when prefixed or non-SI inputs (nm, eV) keep the declared-unit
        substitution from reproducing the result, and show the SI result before its declared unit."""
        names = [n for n in re.findall(r"\b[A-Za-z][A-Za-z0-9]*\b", r["expression"]) if n in exact]
        if not names or any(n in degrees for n in names):
            return None

        magnitude, unit_text = _coherent(
            values[r["symbol"]], r.get("unit", ""), f"{r.get('symbol', '')} {r.get('label', '')} {r.get('meaning', '')}"
        )
        same = fmt(magnitude) == fmt(r["value"])
        coherent_label = "" if same else f"{fmt(magnitude)} {unit_text}".strip()

        meta_by_sym = {row["symbol"]: row for row in input_rows + results}

        def make_candidate(precision=0):
            def value_text(match):
                name = match[0]
                if name not in exact:
                    return name
                meta = meta_by_sym.get(name) or {}
                val = _coherent(
                    values[name], meta.get("unit", ""), f"{name} {meta.get('label', '')} {meta.get('meaning', '')}"
                )[0]
                if not precision:
                    text = fmt(val)
                else:
                    text = f"{val:.{precision}g}"
                    if "e" in text and 1e-4 <= abs(val) < 1e9:
                        from decimal import Decimal
                        text = format(Decimal(text), "f")
                return f"({text})" if text.startswith("-") else text

            return re.sub(r"\b[A-Za-z][A-Za-z0-9]*\b", value_text, r["expression"])

        def _numeric_mismatch(sub_raw, target):
            try:
                expr_rad = re.sub(r"(\d+(?:\.\d+)?)\s*°", r"((\1)*pi/180)", str(sub_raw))
                got = float(evaluate(expr_rad, {}).to("").magnitude)
            except Exception:
                return False
            if not math.isfinite(got):
                return False
            if target == 0:
                return abs(got) > 1e-6
            return abs(got - target) > max(1e-6, 0.002 * abs(target))

        for precision in (0, 6, 7, 8, 9, 10, 12):
            candidate = make_candidate(precision)
            candidate_display = _display_expression(candidate)
            if not check_inline_arithmetic(f"{candidate_display} = {fmt(magnitude)}") and not _numeric_mismatch(candidate, magnitude):
                return candidate, candidate_display, coherent_label
        return None

    approximate = in_si = False
    for r in results:
        shown = quantity_text(r["value"], r["unit"])
        expression = _display_expression(r["expression"])
        r["substitution"] = substitute(r["expression"])
        substitution = _display_expression(r["substitution"])
        relation = "="
        coherent_text = ""

        is_identity = bool(re.fullmatch(r"[A-Za-z][A-Za-z0-9]*", r["expression"].strip()))

        def mismatch(sub_disp, sub_raw=""):
            if check_inline_arithmetic(f"{sub_disp} = {fmt(r['value'])}"):
                return True
            if sub_raw and not is_identity:
                try:
                    expr_rad = re.sub(r"(\d+(?:\.\d+)?)\s*°", r"((\1)*pi/180)", str(sub_raw))
                    got = float(evaluate(expr_rad, {}).to("").magnitude)
                    if math.isfinite(got):
                        target = r["value"]
                        if target == 0:
                            return abs(got) > 1e-6
                        return abs(got - target) > max(1e-6, 0.002 * abs(target))
                except Exception:
                    return False
            return False

        if mismatch(substitution, r["substitution"]):
            # Show enough intermediate precision for the printed calculation to reproduce the result.
            for precision in (6, 7, 8, 9, 10, 12):
                candidate = substitute(r["expression"], precision)
                candidate_display = _display_expression(candidate)
                if not mismatch(candidate_display, candidate):
                    r["substitution"] = candidate
                    substitution = candidate_display
                    for name in re.findall(r"\b[A-Za-z][A-Za-z0-9]*\b", r["expression"]):
                        if name in exact:
                            raised[name] = max(precision, raised.get(name, 0))
                    break
            else:
                coherent = coherent_substitution(r)
                if coherent:
                    r["substitution"], substitution, coherent_text = coherent
                    in_si = True
                else:
                    relation = "≈"
                    approximate = True
        label = r["label"][:1].upper() + r["label"][1:]
        result_text = f"{coherent_text} = {shown}" if coherent_text and coherent_text != shown else shown
        if is_identity and relation == "=":
            lines.append(f"{label}: {r['symbol']} = {expression} = {result_text}.")
        else:
            lines.append(
                f"{label}: {r['symbol']} = {expression} = {substitution} {relation} {result_text}."
            )
        rows.append([r["label"], f"{r['symbol']} = {expression}", shown])
    if in_si:
        lines.append("Inputs given in prefixed or non-SI units are converted to coherent SI units and substituted in SI units.")
    if approximate:
        lines.append("Subsequent calculations use unrounded intermediate values; displayed results are rounded.")
    assumptions = _without_restated_inputs(
        assumptions, [row.get("value") for row in inputs.values() if isinstance(row, dict)],
    )
    intro = (
        f"Illustrative assumptions only. {assumptions.rstrip('.')}. Inputs: {input_text}."
        if assumptions else f"Illustrative assumptions only. Inputs: {input_text}."
    )
    if conversions:
        intro += " Temperature conversion: " + "; ".join(conversions) + "."
    ending = ""
    if checks:
        ending = "Consistency checks satisfied: " + "; ".join(checks) + "."
    paragraphs = [intro, " ".join(lines)] + ([ending] if ending else [])
    shown = _subscript_map([r["symbol"] for r in input_rows + results])

    def display(text):
        return re.sub(r"\b[A-Za-z][A-Za-z0-9]*\b", lambda m: shown.get(m[0], m[0]), str(text))

    solved = dict(
        type="chain", assumptions=display(assumptions), inputs=input_rows, steps=results,
        checks=[display(c) for c in checks],
        paragraphs=[display(p) for p in paragraphs],
        table=dict(
            title="Illustrative Calculated Results",
            rows=[[display(cell) for cell in row] for row in rows],
        ),
    )
    if isinstance(spec.get("sensitivity"), dict):
        rows, text = _sensitivity(spec, solved)
        if rows:
            solved["sensitivity"] = rows
            solved["paragraphs"].append(display(text))
    return solved


_FIXED_INPUT = re.compile(
    r"\b(?:constant|gravit\w*|planck|boltzmann|avogadro|elementary charge|speed of light|conver\w*|pi|π|"
    r"number of|count|index|year|code|factor of safety|safety factor|reduction factor|load factor|"
    r"confidence|critical value|significance|exponent)\b", re.I)


def _sensitivity(spec, solved, change=0.10):
    """Recompute one result with each chosen input raised in turn, holding the others fixed."""
    wanted = spec["sensitivity"]
    steps = {s["symbol"]: s for s in solved["steps"]}
    target = steps.get(str(wanted.get("output"))) or solved["steps"][-1]
    inputs = {r["symbol"]: r for r in solved["inputs"]}
    names = wanted.get("inputs") if isinstance(wanted.get("inputs"), list) else []
    names = [n for n in names if isinstance(n, str)]
    # A named intermediate result stands for the inputs behind it.
    names = [i for n in names for i in ([k for k in inputs if _step_depends_on(solved, n, k)] if n in steps else [n])]
    if not target["value"] or target["unit"] == "dB" or re.search(r"°|deg|celsius", str(target["unit"]), re.I):
        return [], ""
    rows = []
    for name in dict.fromkeys(n for n in names if isinstance(n, str)):
        row = inputs.get(name)
        if not row or row["value"] <= 0 or _FIXED_INPUT.search(row["meaning"]) or len(rows) == 3:
            continue
        if re.search(r"°|deg|celsius", str(row["unit"]), re.I) or row["unit"] == "dB":
            continue  # A percentage change of an interval or logarithmic scale has no meaning.
        if not _step_depends_on(solved, target["symbol"], name):
            continue
        trial = {k: copy.deepcopy(v) for k, v in spec.items() if k != "sensitivity"}
        trial["inputs"][name]["value"] = float(_input_value(name, trial["inputs"][name]["value"])) * (1 + change)
        try:
            again = {s["symbol"]: s["value"] for s in solve_chain(trial)["steps"]}[target["symbol"]]
        except (ValueError, TypeError, KeyError, ArithmeticError):
            continue  # The varied case leaves the model's valid range or breaks a stated check.
        percent = round(100 * (again - target["value"]) / abs(target["value"]), 1)
        if abs(percent) < 0.1 or abs(percent) > 500:
            continue
        rows.append(dict(input=name, output=target["symbol"], value=again, percent=percent))
    if not rows:
        return [], ""
    rows.sort(key=lambda r: -abs(r["percent"]))

    def lower(text):
        if text[1:2].islower() and re.fullmatch(r"[A-Z][a-z]+(?: [A-Z][a-z]+)+", text):
            return text.lower()
        return text[:1].lower() + text[1:] if text[1:2].islower() else text

    parts = [f"raising {lower(inputs[r['input']]['meaning'])} "
             f"{'increases' if r['percent'] > 0 else 'decreases'} it by {abs(r['percent']):.1f}%" for r in rows]
    text = (f"Sensitivity of {lower(target['label'])} to a {round(change * 100)}% rise in one input at a time: "
            + "; ".join(parts) + ". These local changes hold only near the assumed values.")
    return rows, text


_UNIT_BOUNDED = re.compile(
    r"\b(?:efficienc\w*|probabilit\w*|porosity|emissivity|absorptivity|reflectivity|transmissivity|albedo|"
    r"power factor|load factor|capacity factor|duty cycle|utili[sz]ation|availability|reliability|"
    r"(?:discharge|velocity|contraction|drag|restitution|friction|runoff|run-off) coefficient|"
    r"coefficient of (?:discharge|velocity|contraction|restitution|friction|utili[sz]ation)|"
    r"hit (?:rate|ratio)|fill factor|void fraction|mass fraction|mole fraction|volume fraction|"
    r"fraction|proportion|share|accuracy|recall|precision|coverage|occupancy|humidity|yield)\b", re.I)
_UNBOUNDED = re.compile(r"\b(?:performance|drag|friction|amplification|gain|multiplier|thermal efficiency factor)\b", re.I)


def _exceeds_bound(row, change=0.10):
    """Whether raising this input would take a quantity bounded by one (or 100%) past its limit."""
    meaning, unit, value = str(row.get("meaning") or ""), str(row.get("unit") or "").strip(), row["value"]
    if not _UNIT_BOUNDED.search(meaning) or _UNBOUNDED.search(meaning):
        return False
    if unit in ("", "1", "dimensionless"):
        return 0 < value <= 1 < value * (1 + change)
    if unit in ("%", "percent"):
        return 0 < value <= 100 < value * (1 + change)
    return False


def with_sensitivity(spec, earlier=None):
    """The chain specification with a usable sensitivity request, keeping an earlier one across repairs."""
    if not isinstance(spec, dict) or spec.get("type", "chain") != "chain" or not isinstance(spec.get("inputs"), dict):
        return spec
    base = {k: v for k, v in spec.items() if k != "sensitivity"}
    try:
        solved = solve_chain(base)
    except (ValueError, TypeError, KeyError, ArithmeticError):
        return spec
    # Subtracting like quantities is often plain bookkeeping, so only an explicit variation counts here.
    if isinstance(base.get("checks"), list):
        steps = {s["symbol"]: s["expression"] for s in solved["steps"]}

        def positive(symbol, depth=0):
            e = steps[symbol]
            if depth > 20 or re.search(r"[-+]|log|ln|sin|cos|tan", e):
                return False
            return all(positive(n, depth + 1) for n in re.findall(r"[A-Za-z]\w*", e) if n in steps)

        if all(r["value"] > 0 for r in solved["inputs"]):
            # "x > 0" proves nothing when x is a product or quotient of positive inputs.
            base["checks"] = [c for c in base["checks"] if not (
                isinstance(c, dict) and c.get("relation") in (">", ">=", "≥")
                and str(c.get("right")).strip() in ("0", "0.0")
                and str(c.get("left")).strip() in steps and positive(str(c["left"]).strip()))]
    from .analysis_validity import coupled_sensitivity_inputs

    if any(_VARIATION_LABEL.search(str(s.get("label") or "")) for s in solved["steps"]):
        return base
    coupled = set(coupled_sensitivity_inputs(solved)) | {r["symbol"] for r in solved["inputs"] if _exceeds_bound(r)}
    safe_inputs = [n for n in spec["inputs"] if n not in coupled]
    asked = []
    for w in (spec.get("sensitivity"), earlier):
        if isinstance(w, dict):
            kept_in = [n for n in (w.get("inputs") or []) if n not in coupled]
            if kept_in:
                asked.append(dict(w, inputs=kept_in))
    output = next((w.get("output") for w in (spec.get("sensitivity"), earlier)
                   if isinstance(w, dict) and isinstance(w.get("output"), str)), "")
    candidates = asked + ([dict(output=output, inputs=safe_inputs)] if safe_inputs else [])
    for wanted in candidates:
        rows, _ = _sensitivity(dict(base, sensitivity=wanted), solved)
        if rows:
            return dict(base, sensitivity=dict(output=rows[0]["output"], inputs=[r["input"] for r in rows]))
    return base


def without_coupled(spec, coupled):
    """The specification with inputs that cannot vary on their own removed from its sensitivity request."""
    wanted = spec.get("sensitivity") if isinstance(spec, dict) else None
    if not coupled or not isinstance(wanted, dict):
        return spec
    kept = [n for n in wanted.get("inputs") or [] if n not in coupled]
    out = {k: v for k, v in spec.items() if k != "sensitivity"}
    if kept:
        out["sensitivity"] = dict(wanted, inputs=kept)
    return out


def _subscript_map(symbols):
    """Show indexed variables renamed away from unit notation (mIndex2) and their siblings
    (m1) with subscripts (m₂, m₁)."""
    renamed = {m[1] for s in symbols if (m := re.fullmatch(r"(mm|cm|km|m|s)Index([234])", s))}
    out = {}
    for symbol in symbols:
        m = re.fullmatch(r"(mm|cm|km|m|s)(?:Index)?(\d)", symbol)
        if m and m[1] in renamed:
            out[symbol] = m[1] + "₀₁₂₃₄₅₆₇₈₉"[int(m[2])]
    return out


def _solve_linear(matrix, vector):
    n = len(vector)
    a = [list(map(float, row)) + [float(vector[i])] for i, row in enumerate(matrix)]
    for col in range(n):
        pivot = max(range(col, n), key=lambda r: abs(a[r][col]))
        if abs(a[pivot][col]) < 1e-10:
            raise ValueError("The structural model is unstable or indeterminate")
        a[col], a[pivot] = a[pivot], a[col]
        scale = a[col][col]
        a[col] = [x / scale for x in a[col]]
        for r in range(n):
            if r != col and abs(a[r][col]) > 0:
                factor = a[r][col]
                a[r] = [x - factor * y for x, y in zip(a[r], a[col])]
    return [a[i][-1] for i in range(n)]


def solve_truss(spec):
    """Solve joint equilibrium for a statically determinate planar pin-jointed truss."""
    if not isinstance(spec, dict):
        raise ValueError("Missing planar truss model")
    joints = spec.get("joints")
    members = spec.get("members")
    if not isinstance(joints, list) or not 3 <= len(joints) <= 5:
        raise ValueError("Supply three to five truss joints")
    nodes = {}
    for j in joints:
        if not isinstance(j, dict):
            raise ValueError("Invalid truss joint")
        name = j.get("id")
        if not isinstance(name, str) or not re.fullmatch(r"[A-Z]", name) or name in nodes:
            raise ValueError("Truss joints need unique single-letter identifiers")
        support = j.get("support", "none") or "none"
        if support not in ("none", "pin", "roller"):
            raise ValueError("Truss supports must be pin, roller or none")
        nodes[name] = dict(
            x=_finite(j.get("x")), y=_finite(j.get("y")), support=support,
            fx=_finite(j.get("fx", 0)), fy=_finite(j.get("fy", 0)),
        )
    if not isinstance(members, list) or not 3 <= len(members) <= 7:
        raise ValueError("Supply three to seven truss members")
    unknowns = []
    edges = []
    seen = set()
    for m in members:
        if (
            not isinstance(m, (list, tuple)) or len(m) != 2
            or m[0] not in nodes or m[1] not in nodes or m[0] == m[1]
        ):
            raise ValueError("Invalid truss member")
        key = frozenset(m)
        if key in seen:
            raise ValueError("Duplicate truss member")
        seen.add(key)
        a, b = nodes[m[0]], nodes[m[1]]
        length = math.hypot(b["x"] - a["x"], b["y"] - a["y"])
        if length <= 0:
            raise ValueError("Truss members need positive length")
        edges.append((m[0], m[1], (b["x"] - a["x"]) / length, (b["y"] - a["y"]) / length, length))
        unknowns.append(("member", len(edges) - 1))
    for name, node in nodes.items():
        if node["support"] == "pin":
            unknowns.append(("x", name))
        if node["support"] in ("pin", "roller"):
            unknowns.append(("y", name))
    if len(unknowns) != 2 * len(nodes):
        raise ValueError("The truss must be statically determinate")
    if not any(n["fx"] or n["fy"] for n in nodes.values()):
        raise ValueError("The truss needs an applied load")

    index = {name: i for i, name in enumerate(nodes)}
    matrix = [[0.0] * len(unknowns) for _ in range(2 * len(nodes))]
    rhs = [0.0] * (2 * len(nodes))
    for name, n in nodes.items():
        rhs[2 * index[name]] = -n["fx"]
        rhs[2 * index[name] + 1] = -n["fy"]
    for col, (kind, item) in enumerate(unknowns):
        if kind == "member":
            a, b, cx, cy, _ = edges[item]
            # Positive member force is tension: it pulls each joint toward the other end.
            matrix[2 * index[a]][col] = cx
            matrix[2 * index[a] + 1][col] = cy
            matrix[2 * index[b]][col] = -cx
            matrix[2 * index[b] + 1][col] = -cy
        else:
            matrix[2 * index[item] + (0 if kind == "x" else 1)][col] = 1
    solution = _solve_linear(matrix, rhs)
    residual = max(
        abs(sum(matrix[r][c] * solution[c] for c in range(len(solution))) - rhs[r])
        for r in range(len(rhs))
    )
    if residual > 1e-6:
        raise ValueError("Truss joint equilibrium verification failed")
    solution = [0.0 if abs(x) < 1e-8 else x for x in solution]

    coordinates = ", ".join(f"{name} ({fmt(n['x'])}, {fmt(n['y'])})" for name, n in nodes.items())
    supports = ", ".join(
        f"{n['support']} at {name}" for name, n in nodes.items() if n["support"] != "none"
    )
    loads = []
    for name, n in nodes.items():
        if n["fx"]:
            loads.append(f"horizontal force {fmt(n['fx'])} kN at {name}")
        if n["fy"]:
            direction = "downward" if n["fy"] < 0 else "upward"
            loads.append(f"{direction} force {fmt(abs(n['fy']))} kN at {name}")
    reactions = []
    reaction_values = {}
    for col, (kind, item) in enumerate(unknowns):
        if kind != "member":
            reaction_values[f"R{item}{kind}"] = solution[col]
            reactions.append(f"R{item}{kind} = {fmt(solution[col])} kN")

    rows = [["Member", "Length (m)", "Axial force (kN)", "State"]]
    member_results = []
    for i, (a, b, _, _, length) in enumerate(edges):
        force = solution[i]
        state = "Zero force" if abs(force) < 1e-8 else ("Tension" if force > 0 else "Compression")
        rows.append([a + b, fmt(length), fmt(abs(force)), state])
        member_results.append(dict(member=a + b, length=length, force=force, state=state))

    joint_checks = []
    for name, n in nodes.items():
        xterms, yterms = [], []
        if n["fx"]:
            xterms.append(fmt(n["fx"]))
        if n["fy"]:
            yterms.append(fmt(n["fy"]))
        for axis, terms in (("x", xterms), ("y", yterms)):
            key = f"R{name}{axis}"
            if key in reaction_values:
                terms.append(fmt(reaction_values[key]))
        for i, (a, b, cx, cy, _) in enumerate(edges):
            if name in (a, b):
                sign = 1 if name == a else -1
                xterms.append(fmt(sign * solution[i] * cx))
                yterms.append(fmt(sign * solution[i] * cy))

        def signed(terms):
            out = ""
            for t in terms:
                if not out:
                    out = t
                elif t.startswith("-"):
                    out += " − " + t[1:]
                else:
                    out += " + " + t
            return out or "0"

        joint_checks.append(f"Joint {name}: ΣFx = {signed(xterms)} ≈ 0; ΣFy = {signed(yterms)} ≈ 0.")

    intro = (
        "Illustrative assumptions only. Consider an ideal planar truss with frictionless pin joints, "
        "axial members and loads applied only at joints; self-weight is neglected. "
        f"Joint coordinates in metres are {coordinates}, with {supports}. "
        f"Applied loads: {', '.join(loads)}. Positive horizontal forces act to the right and positive "
        f"vertical reactions act upward. Solving joint equilibrium gives {', '.join(reactions)}."
    )
    verification = (
        "The table lists force magnitudes; tension pulls on a joint and compression pushes on it. "
        "Resolving the forces at every joint into horizontal and vertical components gives zero within "
        "rounding, so both global and local equilibrium are satisfied. "
        + " ".join(joint_checks[:2])
        + " These illustrative forces do not establish structural safety, which also requires material "
        "properties, connection checks, buckling analysis and applicable design criteria."
    )
    return dict(
        type="truss", joints=nodes, members=member_results, reactions=reaction_values,
        residual=residual, paragraphs=[intro, verification],
        table=dict(title="Illustrative Truss Member Forces", rows=rows),
    )


def compact_chain(spec, limit=5):
    """Substitute intermediate expressions into dependent steps to fit a page."""
    original = solve_chain(spec)
    if len(original["steps"]) <= limit:
        return copy.deepcopy(spec), original
    candidate = _normalize_symbols(spec)
    while len(candidate["steps"]) > limit:
        options = []
        for i, step in enumerate(candidate["steps"]):
            symbol = step["symbol"]
            pattern = re.compile(r"\b" + re.escape(symbol) + r"\b")
            expression = step["expression"].strip()
            replacement = expression if re.fullmatch(r"[A-Za-z0-9.]+", expression) else f"({expression})"
            trial = copy.deepcopy(candidate)
            uses = 0

            def substitute(value):
                nonlocal uses
                if not isinstance(value, str):
                    return value
                uses += len(pattern.findall(value))
                return pattern.sub(lambda _: replacement, value)

            for later in trial["steps"][i + 1:]:
                later["expression"] = substitute(later["expression"])
            step_uses = uses
            if not step_uses:
                # Retain final results; only combine intermediate calculations.
                continue
            for check in trial.get("checks") or []:
                for side in ("left", "right"):
                    check[side] = substitute(check[side])
            trial["steps"].pop(i)
            try:
                solved = solve_chain(trial)
            except (ValueError, TypeError, KeyError, ArithmeticError):
                continue
            before = {s["symbol"]: s for s in original["steps"]}
            if any(
                not math.isclose(s["value"], before[s["symbol"]]["value"], rel_tol=1e-9, abs_tol=1e-12)
                or s["unit"] != before[s["symbol"]]["unit"]
                for s in solved["steps"]
            ):
                continue
            length = sum(len(s["expression"]) for s in trial["steps"])
            options.append((length, i, trial, solved))
        if not options:
            raise ValueError(f"Use no more than five calculation steps so the analysis fits on the page.")
        _, _, candidate, result = min(options, key=lambda item: (item[0], item[1]))
    return candidate, result


def solve(spec):
    if not isinstance(spec, dict):
        raise ValueError("Missing analysis specification")
    if spec.get("type") == "truss":
        return solve_truss(spec)
    if spec.get("type") == "chain":
        return solve_chain(spec)
    raise ValueError("Unknown analysis type")


def chart_series(result):
    """Return a comparable series derived only from verified analysis."""
    if not result:
        return None
    if result["type"] == "truss":
        values = [[m["member"], float(fmt(abs(m["force"])))] for m in result["members"][:6]]
        return dict(title="Illustrative Axial Forces (kN)", unit="kN", values=values)
    groups = {}
    for step in result["steps"]:
        groups.setdefault(step["unit"], []).append(step)
    for unit, steps in groups.items():
        if len(steps) >= 3:
            shown = "units" if unit == "1" else "%" if unit == "percent" else display_unit(unit)
            return dict(
                title=f"Illustrative Calculated Values ({shown})",
                unit=shown,
                values=[[s["label"], float(fmt(s["value"]))] for s in steps[:6]],
            )
    return None


def chart_sentence(series):
    values = "; ".join(
        f"{label}: {fmt(value)} {series['unit']}" for label, value in series["values"]
    )
    return f"The illustrative chart compares calculated values: {values}."


def table_quantities(result):
    """Express every numeric result with its unit for provenance checks."""
    if not result:
        return ""
    out = []
    if result["type"] == "truss":
        for member in result["members"]:
            out.append(f'Member {member["member"]} length: {fmt(member["length"])} m.')
            out.append(f'Member {member["member"]} axial force: {fmt(abs(member["force"]))} kN.')
        for name, joint in result["joints"].items():
            out.append(f"Joint {name}: x = {fmt(joint['x'])} m; y = {fmt(joint['y'])} m.")
    else:
        for row in result["inputs"] + result["steps"]:
            if row["unit"] != "1":
                out.append(f'{row["symbol"]}: {quantity_text(row["value"], row["unit"])}.')
    return " ".join(out)


def normalized_rows(rows):
    from .display_consistency import display_notation

    return [
        [" ".join(display_notation(str(cell)).split()) for cell in row]
        for row in rows
    ]


def matches_verified_table(rows, verified, kind=None):
    """Accept the verified rows as solved or as the polisher typesets them (delta = ... as δ = ...)."""
    from .quality_gate import check_clean

    shown = normalized_rows(rows)
    if shown == normalized_rows(verified):
        return True

    def polished(cell):
        try:
            return check_clean(cell, kind=kind)
        except ValueError:
            return cell

    return shown == normalized_rows([[polished(cell) for cell in row] for row in verified])


def validate_plan_tables(plan, result):
    """Reject malformed tables and missing or altered server-computed results."""
    from .report import Report

    found = False
    groups = [plan.get("abstract", [])] + [blocks for _, _, blocks in plan.get("body", [])]
    for blocks in groups:
        for block in blocks:
            if block[0] != "table":
                continue
            Report.table_widths(block[1], block[2] if len(block) > 2 else None)
            if result and len(block) > 3 and block[3] == result["table"]["title"]:
                if not matches_verified_table(block[1], result["table"]["rows"], plan.get("kind")):
                    raise ValueError("The verified analysis table was altered.")
                found = True
    if result and not found:
        raise ValueError("The verified analysis table is missing.")


def align_unit_rows(plan, result):
    """Bind each units-table symbol that the verified analysis declares to that quantity.

    A matching symbol takes the analysis unit, including when the writer named a different
    dimension or an unparsed phrase. The use column is rewritten when it does not describe
    the analysis quantity. Rows whose symbols the analysis does not declare are left unchanged.
    """
    from .display_consistency import display_notation
    from .quality_gate import _BACKSLASH_TOKENS

    if not isinstance(result, dict) or result.get("type") != "chain" or not isinstance(plan.get("units"), list):
        return
    greek = {name: glyph for name, glyph in _BACKSLASH_TOKENS if name.isalpha() and len(glyph) == 1 and glyph.isalpha()}
    declared = {}
    for row in list(result.get("inputs") or []) + list(result.get("steps") or []):
        try:
            unit, label = _unit(row["unit"])
        except (KeyError, TypeError, ValueError):
            continue
        symbol = str(row["symbol"])
        meaning = str(row.get("meaning") or row.get("label") or "").strip()
        declared.setdefault(
            display_notation(greek.get(symbol, symbol)).strip(),
            (unit, display_unit(label), meaning),
        )
    for i, row in enumerate(plan["units"]):
        if not isinstance(row, (list, tuple)) or len(row) != 3 or not isinstance(row[1], str):
            continue
        symbol = str(row[0]).strip()
        match = declared.get(display_notation(greek.get(symbol, symbol)).strip())
        if not match:
            continue
        updated = list(row)
        updated[0] = greek.get(symbol, row[0])
        if match[1] != row[1].strip():
            updated[1] = match[1]
        meaning = match[2]
        stated_use = str(row[2] or "")
        if meaning and not _same_quantity(stated_use, meaning):
            updated[2] = meaning
        if updated != list(row):
            plan["units"][i] = tuple(updated) if isinstance(row, tuple) else updated
    declared_symbols = {symbol.casefold() for symbol in declared}
    kept = []
    for row in plan["units"]:
        if not isinstance(row, (list, tuple)) or len(row) != 3:
            kept.append(row)
            continue
        symbol = str(row[0]).strip()
        if symbol.casefold() not in declared_symbols and any(
            isinstance(other, (list, tuple)) and len(other) == 3
            and str(other[0]).strip().casefold() in declared_symbols
            and str(other[1]).strip().casefold() == symbol.casefold()
            and _same_quantity(row[2], other[2])
            for other in plan["units"]
        ):
            continue
        if symbol not in declared and declared:
            # A unit written in the symbol column stands for the quantity measured in that unit.
            owners = [
                (name, unit, meaning) for name, (_, unit, meaning) in declared.items()
                if unit and unit == symbol and meaning
            ]
            if owners:
                listed = {str(r[0]).strip() for r in plan["units"] + kept if isinstance(r, (list, tuple)) and r}
                free = [o for o in owners if o[0] not in listed]
                if not free:
                    continue
                computed = {str(step.get("symbol")) for step in result.get("steps") or []}
                best = max(free, key=lambda o: (len(_keywords(row[2]) & _keywords(o[2])), o[0] in computed))
                row = tuple(best) if isinstance(row, tuple) else list(best)
        kept.append(row)
    plan["units"] = kept


def _same_quantity(stated, meaning):
    """Whether a units-table use note names the same quantity as the analysis meaning."""
    def words(text):
        return {w for w in re.findall(r"[a-z]{4,}", str(text).casefold())}
    left, right = words(stated), words(meaning)
    return bool(left and right and left & right)


_COMPARISON_LABEL = re.compile(
    r"\b(?:sensitivity|compar\w*|ratio|relative|reduction|saving|improvement|alternative|baseline|"
    r"revised|doubled|halved|thicker|thinner|versus|vs)\b",
    re.I,
)


def _skeleton(expression):
    return re.sub(r"\b[A-Za-z][A-Za-z0-9]*\b(?!\s*\()", "x", re.sub(r"\s+", "", expression))


def has_comparison(result):
    """Whether a verified chain calculates a comparison, sensitivity case or relative change."""
    if not isinstance(result, dict) or result.get("type") != "chain":
        return False
    steps = result.get("steps") or []
    earlier = set()
    shapes: dict = {}
    for step in steps:
        expression = str(step.get("expression") or "")
        used = set(re.findall(r"\b[A-Za-z][A-Za-z0-9]*\b", expression)) & earlier
        if len(used) >= 2 and re.search(r"[/-]", expression):
            return True
        if _COMPARISON_LABEL.search(str(step.get("label") or "")):
            return True
        # The same formula evaluated with one changed parameter is a parallel case.
        names = set(re.findall(r"\b[A-Za-z][A-Za-z0-9]*\b(?!\s*\()", expression))
        key = (_skeleton(expression), step.get("unit"))
        for other in shapes.get(key, []):
            if other != names and other & names:
                return True
        shapes.setdefault(key, []).append(names)
        earlier.add(step.get("symbol"))
    return any(re.search(r"[<>≤≥]", str(check)) for check in result.get("checks") or [])


_VARIATION_LABEL = re.compile(
    r"\b(?:sensitiv\w*|parametric|reduction|saving|improvement|alternative|baseline|revised|modified|"
    r"doubled|halved|thicker|thinner|increased|decreased|reduced|higher|lower|varied|change|scenario|"
    r"versus|vs)\b|\d+\s*%",
    re.I,
)


def has_sensitivity(result):
    """Whether a verified chain evaluates a result under changed conditions.

    Comparing one result with a limit, or expressing it as a ratio of an input, shows nothing
    about how that result responds when an input varies.
    """
    if not isinstance(result, dict) or result.get("type") != "chain":
        return False
    if result.get("sensitivity"):
        return True
    earlier = {}
    shapes: dict = {}
    for step in result.get("steps") or []:
        expression = str(step.get("expression") or "")
        names = set(re.findall(r"\b[A-Za-z][A-Za-z0-9]*\b(?!\s*\()", expression))
        # Combining unlike quantities derives one more result; only like quantities are compared.
        units = [earlier[n] for n in names if n in earlier]
        if len(units) > len(set(units)) and re.search(r"[/-]", expression):
            return True
        if _VARIATION_LABEL.search(str(step.get("label") or "")):
            return True
        key = (_skeleton(expression), step.get("unit"))
        if any(other != names and other & names for other in shapes.get(key, [])):
            return True
        shapes.setdefault(key, []).append(names)
        earlier[step.get("symbol")] = str(step.get("unit"))
    return False


_RISE = re.compile(
    r"(?:increas|rais|lengthen|extend|amplif|grow|doubl|elevat)\w*|higher|greater|larger|longer|more", re.I,
)
_FALL = re.compile(r"(?:reduc|decreas|lower|shorten|diminish|halv|cut)\w*|smaller|shorter|less|fewer", re.I)
_COMPARATIVES = {"higher", "greater", "larger", "longer", "lower", "smaller", "shorter"}
# Comparative adjectives that name the parameter they change.
_PARAMETER_ADJECTIVES = {
    "softer": (-1, "stiffness"), "stiffer": (1, "stiffness"),
    "heavier": (1, "mass"), "lighter": (-1, "mass"),
}
_NEGATION = re.compile(r"\b(?:not|no|never|without|neither|nor|independent|regardless|unaffected)\b|n't\b", re.I)
_STOP = {
    "the", "of", "a", "an", "and", "or", "in", "on", "at", "for", "to", "per", "by", "with", "from",
    "its", "their", "this", "that", "total", "value", "values", "calculated", "computed",
}


def _stem(word):
    word = word.casefold()
    return word[:-1] if len(word) > 3 and word.endswith("s") and not word.endswith("ss") else word


def _keywords(text):
    return {_stem(w) for w in re.findall(r"[A-Za-z]+", str(text or "")) if w.casefold() not in _STOP and len(w) > 1}


def _named(words, keywords):
    """Whether a short word window names a quantity: two of its keywords, or its only keyword."""
    found = keywords & {_stem(w) for w in words}
    return len(found) >= 2 or (len(keywords) == 1 and len(found) == 1)


def _matched_rows(phrase, rows, field):
    """Rows named by a phrase. One shared content word is enough when it identifies a single row."""
    named = [row for row in rows if _named(phrase, _keywords(row.get(field)))]
    if len(named) == 1:
        return named
    stems = {_stem(word) for word in phrase if len(_stem(word)) >= 4}
    hits = [row for row in rows if _keywords(row.get(field)) & stems]
    if len(hits) == 1 and not named:
        # "Ordering cost per order": a word found only in the denominator does not name the cost.
        head, _, basis = str(hits[0].get(field) or "").partition(" per ")
        if basis and not _keywords(head) & stems and _keywords(head):
            return []
    if len(hits) == 1:
        return hits
    return named


def _direction(word):
    if _RISE.fullmatch(word):
        return 1
    if _FALL.fullmatch(word):
        return -1
    return 0


def _phrase(words, start):
    """The words after a direction word, up to the next direction word."""
    phrase = []
    for word in words[start + 1:start + 6]:
        if _direction(word):
            break
        phrase.append(word)
    return phrase


def _rerun(result, symbol, factor):
    """Step values in base units with one input scaled; None when the chain cannot be re-evaluated."""
    values = {}
    for row in result.get("inputs") or []:
        value = row["value"] * (factor if row["symbol"] == symbol else 1)
        values[row["symbol"]] = value * _unit(row.get("unit"))[0]
    out = {}
    for step in result.get("steps") or []:
        quantity = evaluate(step["expression"], values)
        values[step["symbol"]] = quantity
        out[step["symbol"]] = float(quantity.to_base_units().magnitude)
    return out


_UNDECLARED_EFFECT = re.compile(
    r"\b(?:variations?|changes?|changing|increasing|reducing|raising|lowering)\s+in\s+"
    r"(?:the\s+)?(?P<cause>[A-Za-z][A-Za-z\- ]{2,40}?)\s+"
    r"(?:significantly\s+|typically\s+|strongly\s+)?"
    r"(?:affect|affects|change|changes|alter|alters|increase|increases|reduce|reduces|"
    r"raise|raises|lower|lowers)\b"
    r"|\bsensitive to (?:variations?|changes?) in (?:the )?"
    r"(?P<sensitive>[A-Za-z][A-Za-z\- ]{2,60}?)(?:[.,;]|$)",
    re.I,
)


def _computed_sensitivity(sentence, result):
    """Whether the sentence is the sensitivity statement the server itself computed for this chain."""
    if not result.get("sensitivity") or not str(sentence).lstrip().startswith("Sensitivity of"):
        return False

    def key(text):
        return re.sub(r"[\W_]+", "", str(text).casefold())
    own = str(result["paragraphs"][-1]).split(" These local changes")[0]
    return key(sentence) == key(own)


def undeclared_parameter_claim(sentence, result):
    """Reject a sensitivity claim about a parameter the verified analysis does not declare."""
    if not isinstance(result, dict) or result.get("type") != "chain" or _NEGATION.search(sentence) \
            or _computed_sensitivity(sentence, result):
        return None
    rows = [
        row for row in list(result.get("inputs") or []) + list(result.get("steps") or [])
        if isinstance(row, dict)
    ]
    if not rows:
        return None
    declared = " ".join(
        str(row.get("meaning") or row.get("label") or "") + " " + str(row.get("symbol") or "")
        for row in rows
    ).casefold()
    declared_words = set(re.findall(r"[a-z]{4,}", declared))
    match = _UNDECLARED_EFFECT.search(sentence)
    if not match:
        return None
    cause = (match.group("cause") or match.group("sensitive") or "").strip()
    cause_words = [
        word for word in re.findall(r"[a-z]{4,}", cause.casefold())
        if word not in {"effective", "building"} and not (word.endswith("ly") and word not in ("supply", "assembly", "anomaly"))
    ]
    # The last word of each coordinated phrase names the parameter; earlier words only qualify it.
    heads = []
    for part in re.split(r"\b(?:and|or)\b", cause, flags=re.I):
        part_words = [word for word in re.findall(r"[a-z]{4,}", part.casefold()) if word in cause_words]
        if part_words:
            heads.append(part_words[-1])
    if not heads or all(word in declared_words for word in heads):
        return None
    missing = next(word for word in heads if word not in declared_words)
    cause = missing
    return (
        f"The verified analysis does not declare {cause}, so the report cannot claim that changing "
        f"{cause} changes a calculated result. Remove the claim, or state that the simplified model "
        "does not include this parameter."
    )


def contradicted_effect(sentence, result):
    """Explain how a claim that changing an input changes a result contradicts the verified chain.

    Recognizes "reducing <input> ... reduces <result>" and "softer/stiffer <input>" sentences, re-evaluates
    the chain with that input changed by 10%, and reports a result that does not move or moves the other
    way. Returns None when the sentence is not such a claim or agrees with the chain.
    """
    if not isinstance(result, dict) or result.get("type") != "chain" or _NEGATION.search(sentence) \
            or _computed_sensitivity(sentence, result):
        return None
    inputs = [r for r in result.get("inputs") or [] if isinstance(r, dict) and r.get("symbol")]
    steps = [s for s in result.get("steps") or [] if isinstance(s, dict) and s.get("symbol")]
    if not inputs or not steps:
        return None
    words = re.findall(r"[A-Za-z]+", re.sub(r"\[\d+(?:,\s*\d+)*\]", "", sentence))
    # Only the sentence's first changed quantity is its cause; later direction words describe effects.
    cause = None
    for i, word in enumerate(words):
        lowered = word.casefold()
        if lowered in _PARAMETER_ADJECTIVES:
            sign, noun = _PARAMETER_ADJECTIVES[lowered]
            matches = [r for r in inputs if _stem(noun) in _keywords(r.get("meaning"))]
        elif _direction(word) and (lowered.endswith("ing") or lowered in _COMPARATIVES):
            sign = _direction(word)
            matches = _matched_rows(_phrase(words, i), inputs, "meaning")
        else:
            continue
        if len(matches) == 1:
            cause = (i, sign, matches[0])
        break
    if cause is None:
        return None
    start, sign, row = cause
    try:
        before = _rerun(result, row["symbol"], 1.0)
        after = _rerun(result, row["symbol"], 1.1 if sign > 0 else 0.9)
    except Exception:
        return None
    changed = "increasing" if sign > 0 else "reducing"
    for j in range(start + 1, len(words)):
        claimed = _direction(words[j])
        if not claimed:
            continue
        targets = _matched_rows(_phrase(words, j), steps, "label")
        if len(targets) != 1:
            continue
        step = targets[0]
        old, new = before[step["symbol"]], after[step["symbol"]]
        if not math.isfinite(old) or not math.isfinite(new):
            continue
        delta = new - old
        moved = abs(delta) > 1e-9 * max(abs(old), 1e-300)
        actual = 0 if not moved else (1 if delta > 0 else -1)
        if actual == claimed:
            continue
        name = f"{step['label']} ({step['symbol']} = {_display_expression(step['expression'])})"
        if actual == 0:
            return (
                f"In the verified analysis, {name} does not depend on {row['meaning']} ({row['symbol']}), "
                f"so the claim that {changed} it changes {step['label']} contradicts the report's own model. "
                "Correct or remove the claim, or state that the simplified model does not capture this effect."
            )
        return (
            f"In the verified analysis, {changed} {row['meaning']} ({row['symbol']}) "
            f"{'increases' if actual > 0 else 'decreases'} {name}, the opposite of what the sentence claims. "
            "Correct the direction or remove the claim."
        )
    return None


_ATTRIBUTION_CAUSE = re.compile(
    r"(?:effectiveness|benefit|success)\s+of\s+"
    r"(?:calibrating|selecting|choosing|tuning|adjusting|setting)\s+(?P<cause1>[^,.;:]{3,60})"
    r"|(?:through|by)\s+(?:the\s+)?(?:selection|calibration|choice|tuning|adjustment)\s+of\s+"
    r"(?:appropriate\s+|suitable\s+)?(?P<cause2>[^,.;:]{3,60})"
    r"|(?:depends on|determined by|controlled by|set by|governed by)\s+(?P<cause3>[^,.;:]{3,60})"
    r"|(?:calibrating|selecting|choosing|tuning)\s+(?P<cause4>[^,.;:]{3,40})"
    r"|(?P<cause5>.{3,140}?)\s+(?:in turn\s+)?informs\b",
    re.I,
)


def _rows_in_text(text, rows, field):
    """Rows named anywhere in a sentence, including by one distinctive content word."""
    words = re.findall(r"[A-Za-z]+", str(text or ""))
    stems = {_stem(word) for word in words}
    complete, partial = [], []
    for row in rows:
        keys = _keywords(row.get(field))
        if not keys:
            continue
        distinctive = {
            key for key in keys
            if sum(key in _keywords(other.get(field)) for other in rows) == 1
        }
        if keys <= stems:
            complete.append(row)
        elif distinctive & stems:
            partial.append(row)
    # A fully named result wins over a neighbour that shares only a modifier such as "base".
    return complete or partial


def _cause_rows(phrase, inputs, steps):
    """Inputs named by a cause phrase, ignoring a word that only repeats a result label."""
    matched = _matched_rows(phrase, inputs, "meaning")
    phrase_stems = {_stem(word) for word in phrase}
    step_stems = set()
    for step in steps:
        step_stems |= _keywords(step.get("label"))
    kept = []
    for row in matched:
        keys = _keywords(row.get("meaning"))
        shared = keys & phrase_stems
        distinctive = {
            key for key in keys
            if key not in step_stems
            and sum(key in _keywords(other.get("meaning")) for other in inputs) == 1
        }
        if shared and shared <= step_stems and not (distinctive & phrase_stems):
            continue
        kept.append(row)
    return kept


def _moves(result, symbol, step_symbol):
    """Whether a 10% change in one input changes a computed step."""
    before = _rerun(result, symbol, 1.0)
    after = _rerun(result, symbol, 1.1)
    old, new = before[step_symbol], after[step_symbol]
    if not math.isfinite(old) or not math.isfinite(new):
        return None
    return abs(new - old) > 1e-9 * max(abs(old), 1e-300)


def unsupported_attribution(sentence, result):
    """Reject a sentence that credits a result to an input the verified chain does not use for it.

    Direction claims are handled by contradicted_effect. This catches the same false
    dependence when the sentence attributes, calibrates or selects the input instead.
    """
    if not isinstance(result, dict) or result.get("type") != "chain" or _NEGATION.search(sentence) \
            or _computed_sensitivity(sentence, result):
        return None
    inputs = [r for r in result.get("inputs") or [] if isinstance(r, dict) and r.get("symbol")]
    steps = [s for s in result.get("steps") or [] if isinstance(s, dict) and s.get("symbol")]
    if not inputs or not steps:
        return None
    causes = []
    target_text = sentence
    for match in _ATTRIBUTION_CAUSE.finditer(sentence):
        if match.group("cause3") and re.match(
            r"\s*(?:taking|computing|calculating|finding|evaluating|dividing|multiplying|substituting)\b",
            match.group("cause3"), re.I,
        ):
            continue  # "determined by taking the ratio" describes the arithmetic, not a dependence.
        if match.group("cause3"):
            # In "X is determined by A and B", B is a second cause. The result is named before the verb.
            target_text = sentence[:match.start()]
            # In "X is sensitive to A and B determined by C", only B is the result.
            target_text = re.split(r"\b(?:sensitive|sensitivity|responsive|subject)\s+to\b.*\band\b",
                                   target_text, flags=re.I)[-1]
        phrase = next((match.group(name) for name in ("cause1", "cause2", "cause3", "cause4", "cause5") if match.group(name)), "")
        # An "informs" clause can name every input that precedes the verb, including after "which".
        if match.group("cause5"):
            phrase = re.split(r"[.;:]", match.group("cause5"))[-1]
        else:
            phrase = re.split(r"\b(?:to|for|and|so|which|that)\b", phrase, maxsplit=1)[0]
        matched = _cause_rows(re.findall(r"[A-Za-z]+", phrase), inputs, steps)
        if not matched and match.group("cause5"):
            matched = _cause_rows(re.findall(r"[A-Za-z]+", phrase), inputs, steps) or _rows_in_text(phrase, inputs, "meaning")
        for row in matched:
            if row not in causes:
                causes.append(row)
    if not causes:
        return None
    targets = _rows_in_text(target_text, steps, "label")
    if not targets:
        return None
    for row in causes:
        for step in targets:
            try:
                moved = _moves(result, row["symbol"], step["symbol"])
            except Exception:
                continue
            if moved is False:
                name = f"{step['label']} ({step['symbol']} = {_display_expression(step['expression'])})"
                return (
                    f"In the verified analysis, {name} does not depend on {row['meaning']} ({row['symbol']}), "
                    f"so attributing {step['label']} to that input contradicts the report's own model. "
                    "Correct or remove the claim, or state that the simplified model does not capture this effect."
                )
    return None


_CONFIRMING_THAT = re.compile(
    r"\b(?:confirm(?:s|ing|ed)?|establish(?:es|ing|ed)?)\s+that\s+(?P<claim>.+)",
    re.I,
)
_RELATION = re.compile(
    r"\b(?:calculation|analysis|model|result)s?\b.{0,48}"
    r"\b(?:establish(?:es)?|shows?|demonstrates?|confirms?)\b.{0,48}"
    r"\brelationship between\b(?P<left>.+?)\band\b(?P<right>.+)",
    re.I,
)


def _step_depends_on(result, step_symbol, upstream):
    """Whether a step uses an input or an earlier step, directly or through the chain."""
    steps = {step["symbol"]: step for step in result.get("steps") or [] if isinstance(step, dict)}
    inputs = {row["symbol"] for row in result.get("inputs") or [] if isinstance(row, dict)}
    seen = set()
    stack = [step_symbol]
    while stack:
        symbol = stack.pop()
        if symbol in seen or symbol not in steps:
            continue
        seen.add(symbol)
        names = set(re.findall(r"\b[A-Za-z][A-Za-z0-9]*\b", str(steps[symbol].get("expression") or "")))
        if upstream in names:
            return True
        stack.extend(name for name in names if name in steps or name in inputs)
    return False


def unsupported_confirmation(sentence, result):
    """Reject a confirmation that credits an input using a result the chain does not derive from it."""
    if not isinstance(result, dict) or result.get("type") != "chain" or _NEGATION.search(sentence) \
            or _computed_sensitivity(sentence, result):
        return None
    flat = " ".join(str(sentence).split())
    match = _CONFIRMING_THAT.search(flat)
    if not match:
        return None
    inputs = [r for r in result.get("inputs") or [] if isinstance(r, dict) and r.get("symbol")]
    steps = [s for s in result.get("steps") or [] if isinstance(s, dict) and s.get("symbol")]
    causes = _rows_in_text(match.group("claim"), inputs, "meaning")
    # The confirming results are the evidence named before the confirmation verb.
    targets = _rows_in_text(flat[:match.start()], steps, "label")
    if not causes or not targets:
        return None
    for row in causes:
        for step in targets:
            try:
                depends = _step_depends_on(result, step["symbol"], row["symbol"])
            except Exception:
                continue
            if not depends:
                name = f"{step['label']} ({step['symbol']} = {_display_expression(step['expression'])})"
                return (
                    f"In the verified analysis, {name} does not depend on {row['meaning']} ({row['symbol']}), "
                    f"so that result cannot confirm a claim about {row['meaning']}. "
                    "Correct or remove the claim, or state that the simplified model does not capture this effect."
                )
    return None


_BOUND_CLAIM = re.compile(
    r"\b(?:check(?:s|ing|ed)?|verif(?:y|ies|ying|ied)|compar(?:es|ing|ed)|test(?:s|ing|ed)?)\s+"
    r"(?P<what>[^.;:]{3,120}?)\s+(?:against|with respect to)\s+(?:[\w-]+\s+){0,4}?(?:bounds?|limits?|thresholds?)\b", re.I)
_OWN_WORK = re.compile(r"\b(?:this|the present|our|the illustrative|the worked)\s+(?:[\w-]+\s+){0,2}"
                       r"(?:analysis|calculation|example|study|project|model|procedure|report)\b", re.I)


_BASELINE_COMP = re.compile(
    r"\b(?:reduc(?:es|ed|ing)|lower(?:s|ed|ing)|improv(?:es|ed|ing)|decreas(?:es|ed|ing)|outperform(?:s|ed|ing))\s+"
    r"(?:the\s+)?(?P<metric>[^.;:,]{3,60}?)\s+(?:compared|relative)\s+(?:with|to)\s+"
    r"(?:a\s+|an\s+|the\s+)?(?P<base>fixed[- ]base|baseline|unisolated|uncontrolled|conventional|reference|original)\b",
    re.I,
)


def unperformed_bound_check(sentence, result):
    """Reject a claim that this analysis checked results against limits or baselines it never computes."""
    if not isinstance(result, dict) or result.get("type") != "chain" or _NEGATION.search(sentence) \
            or re.search(r"\[\d|\b(?:should|would|could|can|may|future|further|engineers?|generally|typically|often)\b", sentence, re.I) \
            or not _OWN_WORK.search(sentence):
        return None
    flat = " ".join(str(sentence).split())
    match = _BOUND_CLAIM.search(flat)
    if match:
        checks = " ".join(map(str, result.get("checks") or []))
        used = set(re.findall(r"[A-Za-z]\w*", checks))
        steps = [s for s in result.get("steps") or [] if isinstance(s, dict) and s.get("symbol")]
        loose = []
        for part in re.split(r",|\band\b", match["what"]):
            rows = _matched_rows(re.findall(r"[A-Za-z]+", part), steps, "label")
            if len(rows) == 1 and rows[0]["symbol"] not in used and not _named(
                    re.findall(r"[A-Za-z]+", checks), _keywords(rows[0]["label"])):
                loose.append(rows[0]["label"])
        if loose:
            return (f"The verified analysis applies no limit to {', '.join(loose)}. "
                    f"Checks performed: {checks[:200] or 'none'}. Name only the checks that were made.")
    comp = _BASELINE_COMP.search(flat)
    if comp:
        base_kw = _keywords(comp["base"])
        metric_kw = _keywords(comp["metric"])
        step_texts = " ".join(str(s.get("label") or "") for s in result.get("steps") or [] if isinstance(s, dict))
        has_base = bool(_named(re.findall(r"[A-Za-z]+", step_texts), base_kw)) or bool(
            re.search(r"\b(?:baseline|fixed[- ]base|unisolated|uncontrolled|comparison|reduction|saving)\b", step_texts, re.I)
            and _named(re.findall(r"[A-Za-z]+", step_texts), metric_kw)
        )
        if not has_base:
            return (f"This analysis computes no {comp['base']} baseline comparison for {comp['metric'].strip()}. "
                    "Do not claim a reduction or improvement from the model without computing the baseline.")
    return None


def unsupported_relation(sentence, result):
    """Reject a claimed relationship between two results when neither calculation uses the other."""
    if not isinstance(result, dict) or result.get("type") != "chain" or _NEGATION.search(sentence) \
            or _computed_sensitivity(sentence, result):
        return None
    from . import entailment

    if entailment.active():
        claimed = unperformed_bound_check(sentence, result)
        if claimed:
            return claimed
    match = _RELATION.search(" ".join(str(sentence).split()))
    if not match:
        return None
    steps = [s for s in result.get("steps") or [] if isinstance(s, dict) and s.get("symbol")]
    left = _rows_in_text(match.group("left"), steps, "label")
    right = _rows_in_text(match.group("right"), steps, "label")
    if len(left) != 1 or len(right) != 1 or left[0]["symbol"] == right[0]["symbol"]:
        return None
    a, b = left[0], right[0]
    if _step_depends_on(result, a["symbol"], b["symbol"]) or _step_depends_on(result, b["symbol"], a["symbol"]):
        return None
    return (
        f"In the verified analysis, {a['label']} ({a['symbol']}) and {b['label']} ({b['symbol']}) "
        "are calculated independently, so the report's own model does not establish a relationship between them. "
        "Correct or remove the claim, or state that the simplified model does not capture this effect."
    )


_DECIMAL = re.compile(r"(?<![\w.,])(\d+\.\d+)(?![\w]|\.\d)(\s*%)?")
_SCI_TAIL = re.compile(
    r"^\s*[×xX*·⋅]\s*10(?:\s*(?:\^|\*\*)\s*\(?[+\-−]?\d+\)?|[⁻⁺]?[⁰¹²³⁴⁵⁶⁷⁸⁹]+)"
)


def misrounded_values(text, result):
    """Decimals in prose that quote a verified chain value but are not correctly rounded."""
    if not isinstance(result, dict) or result.get("type") != "chain":
        return []
    known = [
        (row.get("label") or row.get("meaning") or row["symbol"], row["symbol"], row["value"], row.get("unit"))
        for row in list(result.get("inputs") or []) + list(result.get("steps") or [])
        if isinstance(row, dict) and isinstance(row.get("value"), (int, float)) and row.get("value")
    ]
    out = []
    # A cross-reference such as "Section 4.2" numbers a part of the report.
    text = re.sub(r"\b(?:sub)?(?:section|chapter|table|figure|fig\.|clause|equation|eq\.)\s*\(?\d+(?:\.\d+)+\)?",
                  " ", str(text or ""), flags=re.I)
    # A limit stated in a consistency check or a formula constant is not a misquoted result.
    limits = {float(n) for c in result.get("checks") or [] for n in re.findall(r"\d+\.\d+", str(c))}
    limits |= {float(n) for s in result.get("steps") or [] if isinstance(s, dict)
               for n in re.findall(r"(?<![\w.])\d+\.\d+", str(s.get("expression") or ""))}
    varied = [r for r in result.get("sensitivity") or [] if isinstance(r, dict)]
    shares = {abs(r.get("percent") or 0) for r in varied}
    known += [(r.get("output"), r.get("output"), r["value"], "") for r in varied
              if isinstance(r.get("value"), (int, float)) and r["value"]]
    for match in _DECIMAL.finditer(text):
        if _SCI_TAIL.match(text[match.end(1):]):
            continue
        shown = match[1]
        quoted = float(shown)
        if quoted in limits or (match[2] and quoted in shares):
            continue
        decimals = len(shown.split(".")[1])
        digits = len(shown.replace(".", "").lstrip("0")) or 1
        close = []
        for label, symbol, value, unit in known:
            target = abs(value) * (100 if match[2] and unit == "1" else 1)
            if abs(quoted - target) <= 0.1 * target:
                close.append((abs(quoted - target), label, symbol, target))
        if not close:
            continue

        def rounds(target):
            return any(
                math.isclose(quoted, candidate, rel_tol=1e-9, abs_tol=1e-15)
                for candidate in (round(target, decimals), float(f"{target:.{digits}g}"))
            )

        if any(rounds(target) for _, _, _, target in close):
            continue
        _, label, symbol, target = min(close)
        out.append(dict(
            shown=shown, label=label, symbol=symbol,
            value=fmt(target), rounded=f"{target:.{decimals}f}",
        ))
    return out


def evidence_text(result):
    if not result:
        return ""
    text = " ".join(result.get("paragraphs", [])) + " " + " ".join(
        " | ".join(row) for row in result.get("table", {}).get("rows", [])
    )
    series = chart_series(result)
    if series:
        text += "\n" + chart_sentence(series)
    return text
