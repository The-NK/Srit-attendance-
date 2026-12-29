"""Readable formulas and accurate scaling terms in assistant answers."""

from __future__ import annotations

import re

_CODE = re.compile(r"(```.*?```|`[^`\n]+`)", re.S)
_MATH = re.compile(
    r"\$\$(.+?)\$\$|\\\[(.+?)\\\]|\\\((.+?)\\\)"
    r"|(?<![\\$\w])\$(?=\S)([^$\n]{1,300}?)(?<=\S)\$(?![\w$])",
    re.S,
)
_MATH_SIGN = re.compile(r"\\[A-Za-z]+|[_^=<>]|∝|×|\x0crac|\x08eta|\times|\r(?=ho\b)")
_SYMBOLS = {
    "alpha": "α", "beta": "β", "gamma": "γ", "Gamma": "Γ", "delta": "δ", "Delta": "Δ",
    "epsilon": "ε", "varepsilon": "ε", "zeta": "ζ", "eta": "η", "theta": "θ", "Theta": "Θ",
    "kappa": "κ", "lambda": "λ", "Lambda": "Λ", "mu": "μ", "nu": "ν", "xi": "ξ", "pi": "π",
    "Pi": "Π", "rho": "ρ", "sigma": "σ", "Sigma": "Σ", "tau": "τ", "phi": "φ", "varphi": "φ",
    "Phi": "Φ", "chi": "χ", "psi": "ψ", "Psi": "Ψ", "omega": "ω", "Omega": "Ω",
    "propto": "∝", "times": "×", "cdot": "·", "div": "÷", "pm": "±", "mp": "∓",
    "le": "≤", "leq": "≤", "ge": "≥", "geq": "≥", "ne": "≠", "neq": "≠", "approx": "≈",
    "equiv": "≡", "sim": "~", "infty": "∞", "partial": "∂", "nabla": "∇", "int": "∫",
    "sum": "Σ", "prod": "Π", "to": "→", "rightarrow": "→", "leftarrow": "←",
    "Rightarrow": "⇒", "implies": "⇒", "Leftrightarrow": "⇔", "iff": "⇔", "leftrightarrow": "↔",
    "in": "∈", "notin": "∉", "cup": "∪", "cap": "∩", "subset": "⊂", "subseteq": "⊆",
    "forall": "∀", "exists": "∃", "neg": "¬", "land": "∧", "lor": "∨", "degree": "°",
    "circ": "°", "ldots": "…", "dots": "…", "cdots": "⋯", "angle": "∠", "perp": "⊥",
    "quad": " ", "qquad": " ", "left": "", "right": "",
    **{f: f for f in ("sin", "cos", "tan", "log", "ln", "exp", "max", "min", "lim", "det")},
}
_SUP = str.maketrans("0123456789+-n", "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻ⁿ")
_SUB = str.maketrans("0123456789", "₀₁₂₃₄₅₆₇₈₉")


def _group(part: str) -> str:
    part = part.strip()
    return part if re.fullmatch(r"[\w.²³¹⁰⁴-⁹₀-₉]+", part) else f"({part})"


def _script(body: str, table, chars: str, mark: str) -> str:
    body = body.strip()
    if body == "°":
        return body
    if body and all(c in chars for c in body):
        return body.translate(table)
    return f"{mark}{body}" if len(body) == 1 else f"{mark}({body})"


def _plain(expr: str) -> str | None:
    # JSON decoding turns an unescaped \frac, \times, \beta or \rho into a control character.
    expr = re.sub(r"\x0c(?=rac)", r"\\f", expr)
    expr = re.sub(r"\t(?=imes|heta|au\b|o\b)", r"\\t", expr)
    expr = re.sub(r"\x08(?=eta)", r"\\b", expr)
    expr = re.sub(r"\r(?=ho\b|ight)", r"\\r", expr)
    expr = re.sub(r"\\(?:text|mathrm|mathbf|mathit|operatorname|textbf)\{([^{}]*)\}", r"\1", expr)
    expr = re.sub(r"\\([A-Za-z]+)", lambda m: _SYMBOLS.get(m[1], m[0]), expr)
    expr = re.sub(r"\\[,;:! ]", " ", expr).replace(r"\%", "%")
    expr = re.sub(r"\^\{([^{}]*)\}|\^([\w°])", lambda m: _script(m[1] or m[2], _SUP, "0123456789+-n", "^"), expr)
    expr = re.sub(r"_\{([^{}]*)\}|_(\w)", lambda m: _script(m[1] or m[2], _SUB, "0123456789", "_"), expr)
    for _ in range(4):
        expr = re.sub(r"\\[dt]?frac\{([^{}]*)\}\{([^{}]*)\}", lambda m: f"{_group(m[1])}/{_group(m[2])}", expr)
        expr = re.sub(r"\\sqrt\{([^{}]*)\}", lambda m: f"√{_group(m[1])}", expr)
    if re.search(r"[\\{}&]", expr):
        return None
    return " ".join(expr.split())


def readable_formulas(reply: str, question: str = "") -> str:
    """Replace delimited LaTeX that the chat view would show verbatim. Code is untouched."""
    if re.search(r"\b(?:latex|tex|katex|mathjax)\b", question, re.I):
        return reply

    def convert(m: re.Match) -> str:
        inline = m[4]
        if inline is not None and not (_MATH_SIGN.search(inline) or re.fullmatch(r"[A-Za-z]", inline)):
            return m[0]
        plain = _plain(next(g for g in m.groups() if g is not None))
        return plain if plain else m[0]

    return "".join(p if i % 2 else _MATH.sub(convert, p) for i, p in enumerate(_CODE.split(reply)))


_FIXED_POWER = re.compile(
    r"(?:proportional to|varies (?:directly )?(?:with|as)|depends on|scales with) (?:the )?"
    r"(?:\*\*)?(?:inverse )?(square|cube|fourth power)(?:\*\*)? of",
    re.I,
)
_TRUE_EXPONENTIAL = re.compile(
    r"\b(?:e|2|10)\s*\^\s*\(?-?[A-Za-z]|\bexp\s*\(|\bexponential (?:growth|decay|function|distribution)\b", re.I
)
_MISLABEL = re.compile(r"\b(?:this|such an?|the)\s+(exponential)\s+(?:relationship|scaling|dependence|dependency)\b", re.I)
_TERM = {"square": "quadratic", "cube": "cubic", "fourth power": "fourth-power"}


def scaling_term_issues(reply: str, question: str = "") -> list[str]:
    """Flag an answer that derives a fixed-power law and then calls it exponential."""
    prose = _CODE.sub(" ", reply)
    found = _MISLABEL.search(prose)
    powers = {m[1].lower() for m in _FIXED_POWER.finditer(prose)}
    if not found or len(powers) != 1 or _TRUE_EXPONENTIAL.search(prose) or "exponential" in question.lower():
        return []
    power = powers.pop()
    term = "power-law" if re.search(r"inverse (?:square|cube)", prose, re.I) else _TERM[power]
    return [f'"{found[0]}" misnames dependence on the {power} of a quantity. Call it a {term} relationship']
