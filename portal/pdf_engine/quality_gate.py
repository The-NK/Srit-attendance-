"""Universal publication-grade quality gate for SRIT academic PDFs (v6).

Validates and polishes AI-generated report plans *before* typesetting and audits the
rendered PDF bytes *after* typesetting so any engineering topic produces a clean,
mathematically consistent, zero-truncation document.

Strict checks (never weakened or bypassed):
* Plan stage (`validate_and_polish_plan`): raw LaTeX, placeholders, dangling/truncated
  phrases, duplicate tables, wrong worked arithmetic and cross-page symbol/iteration
  inconsistencies raise `ValueError`.
* PDF stage (`audit_pdf_bytes`): page count, off-page / overlapping text geometry,
  glyph coverage against the bundled Liberation TTF fonts, raw maths / placeholder /
  punctuation artefacts, worked arithmetic, broken captions/references, contents &
  List of Figures/Tables page numbers, footer page numbers, citation bounds, duplicated
  body text, and >=76% genuine vertical content fill on every applicable body page.
"""
from __future__ import annotations

import ast
import math
import re
import unicodedata
from decimal import Decimal, InvalidOperation, localcontext
from pathlib import Path
from typing import Any, Iterable, Optional

# Longest reference line (citation, two spaces and URL) that fits the printable width.
REFERENCE_WIDTH = 260

# -----------------------------------------------------------------------------
# Glyph handling (characters absent from bundled Liberation Serif / Sans TTFs)
# -----------------------------------------------------------------------------
GLYPH_MAP = str.maketrans(
    {
        "ᵢ": "i", "ⱼ": "j", "ₖ": "k", "ₙ": "n", "ₘ": "m", "ₓ": "x", "ₐ": "a", "ₑ": "e", "ₒ": "o",
        "ᵣ": "r", "ₜ": "t", "ᵤ": "u", "ᵥ": "v", "ₕ": "h", "ₗ": "l", "ₚ": "p", "ₛ": "s", "ⁱ": "i",
        "₊": "+", "₋": "-", "₌": "=", "₍": "(", "₎": ")",
        "⁰": "0", "⁺": "+", "⁻": "-", "⁼": "=", "⁽": "(", "⁾": ")",
        "∏": "Π", "∙": "·", "⋅": "·", "∗": "*", "⇒": "=>", "⇐": "<=", "₹": "Rs. ",
        "↦": "→", "⟶": "→", "⟵": "←", "⟷": "↔", "⟹": "=>", "⟺": "<=>", "≅": "≈", "≃": "≈",
        "∀": "for all ", "∃": "exists ", "∄": "not exists ", "∅": "empty set",
        "∋": " contains ", "∌": " not contains ",
        "⊂": " subset ", "⊃": " superset ", "⊄": " not subset ", "⊅": " not superset ",
        "⊆": " subseteq ", "⊇": " superseteq ", "⊈": " not subseteq ", "⊉": " not superseteq ",
        "∪": " U ", "∖": " setminus ", "∘": " o ",
        "⊢": " |- ", "⊨": " |= ", "⊤": "True",
        "⋈": " JOIN ", "⋉": " LJOIN ", "⋊": " RJOIN ",
        "⟕": " LEFT JOIN ", "⟖": " RIGHT JOIN ", "⟗": " FULL JOIN ",
        "≪": "<<", "≫": ">>", "∇": "grad ", "℃": "°C",
        "∓": "-/+", "∝": " proportional to ", "∛": "cbrt", "∜": "root4",
        "ℕ": "N", "ℤ": "Z", "ℝ": "R", "ℚ": "Q", "ℂ": "C", "ℙ": "P", "𝔼": "E",
        "⟨": "<", "⟩": ">", "⌊": "floor(", "⌋": ")", "⌈": "ceil(", "⌉": ")", "∣": "|",
        "✓": "Yes", "✔": "Yes", "✗": "No", "✘": "No",
        "△": "Δ", "▽": "grad ", "◇": "*", "◈": "*", "★": "*", "☆": "*",
        "∠": "angle ", "⊥": "perp ", "∥": "||", "∴": "so ", "∵": "since ",
        "∧": " and ", "∨": " or ", "⊕": "(+)", "⊗": "(x)", "⊙": "(.)", "⊖": "(-)",
        "‐": "-", "‑": "-", "‒": "-", "―": "—", "\u00a0": " ", "\u2009": " ", "\u202f": " ", "\u200b": "",
    }
)

_SUPERSCRIPT_RUN = re.compile(r"[⁺⁻]?[⁰¹²³⁴⁵⁶⁷⁸⁹]+|[⁺⁻]")
_SUP_DIGITS = str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹", "0123456789")

# Leading backslash is REQUIRED so ordinary English words ("begin", "example",
# "usage", "one", "sometimes", "within", "domain", "title", "file", "table") are never corrupted.
_BACKSLASH_TOKENS: tuple[tuple[str, str], ...] = (
    (r"gamma", "γ"), (r"alpha", "α"), (r"beta", "β"), (r"theta", "θ"), (r"lambda", "λ"),
    (r"varepsilon", "ε"), (r"epsilon", "ε"), (r"sigma", "σ"), (r"delta", "δ"), (r"Delta", "Δ"),
    (r"omega", "ω"), (r"Omega", "Ω"), (r"mu", "μ"), (r"pi", "π"),
    (r"times", "×"), (r"cdot", "·"), (r"div", "÷"), (r"pm", "±"), (r"infty", "∞"),
    (r"leq?", "≤"), (r"geq?", "≥"), (r"neq?", "≠"), (r"approx", "≈"),
    (r"forall", "for all "), (r"exists", "exists "), (r"emptyset", "empty set"),
    (r"cup", " U "), (r"cap", "∩"),
    (r"subseteq", " subseteq "), (r"supseteq", " superseteq "),
    (r"subset", " subset "), (r"supset", " superset "),
    (r"bowtie", " JOIN "), (r"vdash", " |- "), (r"models", " |= "),
    (r"mapsto", "→"), (r"implies", "=>"), (r"iff", "<=>"),
    (r"notin", " not in "), (r"in", " in "),
)

_FORBIDDEN_SUBSTRINGS = (
    "$", "\\", "**", "{{", "}}", "_{", "^{", "^*", "sum_", "prod_",
    "[insert", "[placeholder", "###", "___", "verify edition", "course textbook & verified",
)

ALWAYS_DANGLING_ENDS: frozenset[str] = frozenset(
    {
        "in", "of", "for", "to", "at", "by", "on", "with", "from", "the", "a", "an", "and", "or", "as",
        "is", "are", "be", "into", "per", "via", "that", "which", "using", "based", "between", "across",
        "during", "under", "within", "through", "toward", "towards", "than", "over", "its", "their",
    }
)
# Adjectives that are valid standalone 1-word category labels (e.g. bar chart "Adaptive", "Optimal", "Dynamic")
# but indicate mid-phrase slicing when left dangling at the end of a multi-word phrase.
MODIFIER_DANGLING_ENDS: frozenset[str] = frozenset(
    {
        "stochastic", "measured", "quantified", "multi-agent", "computational", "architectural",
        "dynamic", "adaptive", "optimal", "iterative", "numerical",
    }
)
DANGLING_ENDS: frozenset[str] = ALWAYS_DANGLING_ENDS | MODIFIER_DANGLING_ENDS
# Nouns valid at the end of a short heading (e.g. "Markov Transition Matrix") but indicative
# of mid-phrase slicing inside sentence-like cells, captions, or units descriptions.
WEAK_NOUN_ENDS: frozenset[str] = frozenset({"transition", "matrix"})

_PLEONASMS: tuple[tuple[str, str], ...] = (
    (r"\bbounded error bounds\b", "strict error bounds"),
    (r"\bto dynamic update\b", "to dynamically update"),
    (r"\bend result\b", "result"),
    (r"\bpast history\b", "history"),
    (r"\brepeat again\b", "repeat"),
    (r"\bclose proximity\b", "proximity"),
    (r"\badvance planning\b", "planning"),
    (r"\bfinal outcome\b", "outcome"),
    (r"\bcompletely eliminate\b", "eliminate"),
    (r"\babsolutely essential\b", "essential"),
    (r"\bfuture prediction\b", "prediction"),
)

_CIT_GROUP = r"\[\d+(?:\s*,\s*\d+)*\]"


def _keep_case(m: re.Match[str], repl: str) -> str:
    return repl[:1].upper() + repl[1:] if m.group(0)[:1].isupper() else repl


def _superscripts(m: re.Match[str]) -> str:
    run = m.group(0)
    if re.fullmatch(r"[¹²³⁴⁵⁶⁷⁸⁹]+", run):
        return run
    sign = "-" if "⁻" in run else ""
    digits = run.translate(_SUP_DIGITS).replace("⁺", "").replace("⁻", "")
    if not digits:
        return {"⁺": "+", "⁻": "-"}.get(run, "")
    return f"^({sign}{digits})"


def merge_citations(s: str) -> str:
    """Merge adjacent citations: '[1], [3]' -> '[1, 3]'; '[2] [1]' -> '[1, 2]'."""

    def _merge(m: re.Match[str]) -> str:
        nums = sorted({int(n) for n in re.findall(r"\d+", m.group(0))})
        return "[" + ", ".join(str(n) for n in nums) + "]"

    return re.sub(rf"{_CIT_GROUP}(?:\s*[,;]?\s*{_CIT_GROUP})+", _merge, s)


def strip_citations(s: str) -> str:
    return re.sub(rf"\s*{_CIT_GROUP}", "", s)


LATEX_FRACTION = r"\\?frac\{([^{}]+)\}\{([^{}]+)\}"


def latex_fraction(match: re.Match[str]) -> str:
    """Write \\frac{A}{B} inline, grouping a compound numerator or denominator: 1/(1 + jωRC)."""

    def group(part: str) -> str:
        part = part.strip()
        return part if re.fullmatch(r"[\w.\\]+(?:\^[\w.]+)?|\([^()]*\)", part) else f"({part})"

    return f"({group(match[1])}/{group(match[2])})"


def normalize_math_and_prose(
    text: Any,
    *,
    kind: Optional[str] = None,
    strip_abstract_cits: bool = False,
    equation: bool = False,
) -> str:
    """Normalize raw LaTeX tokens, missing Liberation glyphs, citation style, and punctuation."""
    s = str(text if text is not None else "")
    if re.match(r"^\s*(?:CREATE TABLE|SELECT |INSERT INTO|PRAGMA |UPDATE .* SET )", s, re.I):
        return s.strip()
    # 1. Convert LaTeX constructs & missing Liberation glyphs (∈, ∉, ^*, s_t)
    s = re.sub(r"\\?sum_\{([^}]+)\}", r"Σ(\1)", s)
    s = re.sub(r"\\?prod_\{([^}]+)\}", r"Π(\1)", s)
    s = re.sub(r"\\?max_\{([^}]+)\}", r"max(\1)", s)
    s = re.sub(r"\\?min_\{([^}]+)\}", r"min(\1)", s)
    s = re.sub(r"\\?int_\{([^}]+)\}\^\{([^}]+)\}", r"∫(\1 to \2)", s)
    s = re.sub(LATEX_FRACTION, latex_fraction, s)
    s = re.sub(r"\\?sqrt\{([^{}]+)\}", r"√(\1)", s)
    s = re.sub(r"\\(?:text|mathrm|mathbf|mathit)\{([^{}]+)\}", r"\1", s)
    for name, rep in _BACKSLASH_TOKENS:
        s = re.sub(r"\\" + name + r"(?![A-Za-z])", rep, s)
    s = re.sub(r"\\sum(?![A-Za-z])", "Σ", s)
    s = re.sub(r"\\prod(?![A-Za-z])", "Π", s)
    s = re.sub(r"\\(?:rightarrow|to)(?![A-Za-z])", "→", s)
    s = re.sub(r"\\leftarrow(?![A-Za-z])", "←", s)
    s = re.sub(r"\\Rightarrow(?![A-Za-z])", "=>", s)
    s = re.sub(r"\\degree(?![A-Za-z])", "°", s)
    s = s.replace("∈", " in ").replace("∉", " not in ")
    s = re.sub(r"([A-Za-z0-9])\^\*", r"\1*", s)
    s = re.sub(r"10\^(-?\d+)", r"10^(\1)", s)
    s = re.sub(r"10\^\(\((-?\d+)\)\)", r"10^(\1)", s)
    # Clean raw variable subscripts (s_t -> s(t), theta_v -> θ(v), ET_c -> ET(c), Q_f -> Q(f), θ_m -> θ(m))
    _GREEK_SUB = {
        "alpha": "α", "beta": "β", "gamma": "γ", "delta": "δ", "epsilon": "ε", "varepsilon": "ε",
        "theta": "θ", "lambda": "λ", "mu": "μ", "pi": "π", "sigma": "σ", "omega": "ω",
    }
    s = re.sub(
        r"\b(alpha|beta|gamma|delta|epsilon|varepsilon|theta|lambda|mu|pi|sigma|omega)_([A-Za-z0-9]{1,6})\b",
        lambda m: f"{_GREEK_SUB[m.group(1).lower()]}({m.group(2)})",
        s,
        flags=re.I,
    )
    s = re.sub(r"\b([sSaArRvVqQpPuU])_([tTkKnNiIjJ])\b", r"\1(\2)", s)
    s = re.sub(r"\b([sSaArRvVqQpPuU])_\{([^}]+)\}", r"\1(\2)", s)
    s = re.sub(r"\b([A-Za-z])_(\d+)\b", r"\1\2", s)
    s = re.sub(r"_\{([^}]+)\}", r"\1", s)
    s = re.sub(r"\^\{([^}]+)\}", r"^\1", s)
    if "://" not in s:
        s = re.sub(r"(?<![A-Za-z0-9_])([A-Za-zα-ωΑ-Ω])_([A-Za-z][A-Za-z0-9]{0,16})(?![A-Za-z0-9_])", r"\1(\2)", s)
        s = re.sub(
            r"\b([A-Za-z]{2,})_([A-Za-z0-9]+)(?![A-Za-z0-9_])",
            lambda m: f"{m.group(1)}({m.group(2)})" if len(m.group(1)) <= 3 and len(m.group(2)) <= 3 else f"{m.group(1)} {m.group(2)}",
            s,
        )
        s = re.sub(
            r"\b([A-Za-z][A-Za-z0-9]*(?:_[A-Za-z0-9]+)+)\b",
            lambda m: m.group(1).replace("_", " "),
            s,
        )
    s = re.sub(
        r"\b(arg\s*max|arg\s*min|max|min)([ᵢⱼₖₙₘₓₐₑₒᵣₜᵤᵥₕₗₚₛ]+)",
        lambda m: f"{m.group(1)}({m.group(2).translate(GLYPH_MAP)})",
        s,
    )
    s = re.sub(r"\b(arg\s*max|arg\s*min|max|min)_([A-Za-z0-9']+)\b", r"\1(\2)", s)
    s = _SUPERSCRIPT_RUN.sub(_superscripts, s)
    # The bundled fonts have no rupee sign; the space keeps the amount visible to the number checks.
    s = re.sub(r"₹\s*", "Rs. ", s)
    s = s.translate(GLYPH_MAP)
    if "://" not in s:
        # Typeset common unit powers without changing code or URLs.
        s = re.sub(
            r"(?<![\w^])(mm|cm|km|m|s)\^([23])(?![\w.])",
            lambda m: m[1] + {"2": "²", "3": "³"}[m[2]],
            s,
        )
        if not equation:
            greek = {
                "alpha": "α", "beta": "β", "gamma": "γ", "delta": "δ", "Delta": "Δ",
                "epsilon": "ε", "theta": "θ", "lambda": "λ", "mu": "μ", "pi": "π",
                "sigma": "σ", "omega": "ω",
            }
            names = "|".join(greek)
            # Only mathematical contexts: preserve ordinary phrases such as "six sigma".
            s = re.sub(
                rf"(?<![\w-])({names})(?=\s*(?:=|≤|≥|<|>|\)))",
                lambda m: greek[m[1]] if (
                    not m.string[:m.start()].rstrip().lower().endswith(("six", "alpha", "beta"))
                    and (
                        m.string[m.end():].lstrip().startswith(("=", "≤", "≥", "<", ">"))
                        or re.search(r"\(\s*$", m.string[:m.start()])
                    )
                ) else m[0],
                s,
            )
    if "://" not in s:
        s = s.replace("->", "→").replace("<-", "←")

    # 2. Merge adjacent citations; strip inline citations from Abstract
    if not equation:
        from .citation_ranges import expand_citations
        s = expand_citations(s)
    s = merge_citations(s)
    if strip_abstract_cits:
        s = strip_citations(s)

    # 3. Repair orphaned punctuation
    s = re.sub(r"\]\s*,\s*\.", "].", s)
    s = re.sub(r",\s*\.", ".", s)
    s = re.sub(r",\s*,+", ",", s)
    s = re.sub(r"\(\s+", "(", s)
    s = re.sub(r"\s+\)", ")", s)
    s = re.sub(r"\s+([,.;:])", r"\1", s)
    s = re.sub(r"\.{2,}(?!\.)", ".", s)

    # 4. Polish prose glitches, duplicate words & genre phrasing
    if not equation:
        for pat, rep in _PLEONASMS:
            s = re.sub(pat, lambda m, r=rep: _keep_case(m, r), s, flags=re.I)
        s = re.sub(r"\b([A-Za-z]{2,})\s+\1\b", r"\1", s, flags=re.I)
        label = {"mini": "mini project", "caseStudy": "case study", "seminar": "seminar report"}.get(kind or "")
        if label:
            s = re.sub(
                r"\b(this)\s+(?:paper|mini project|case study|seminar report)\b",
                lambda m: f"{m.group(1)} {label}",
                s,
                flags=re.I,
            )
            s = re.sub(r"\bThe paper\b", "The " + label, s)
    return " ".join(s.split())


def check_clean(
    text: Any,
    *,
    kind: Optional[str] = None,
    strip_abstract_cits: bool = False,
    equation: bool = False,
) -> str:
    """Normalize and reject any unresolved LaTeX or placeholder artifacts."""
    t = normalize_math_and_prose(text, kind=kind, strip_abstract_cits=strip_abstract_cits, equation=equation)
    low = t.lower()
    if not t or any(bad in low for bad in _FORBIDDEN_SUBSTRINGS):
        raise ValueError("Invalid maths or placeholder text. Regenerate the draft.")
    return t


# -----------------------------------------------------------------------------
# Phrase completeness
# -----------------------------------------------------------------------------
def _last_token(s: str) -> str:
    toks = s.split()
    return toks[-1] if toks else ""


def phrase_problem(text: Any, context: str = "entry") -> Optional[str]:
    """Return a clear diagnostic if the phrase looks sliced mid-word or mid-phrase, else None."""
    s = str(text or "").strip()
    if not s or s in {"—", "-", "–"}:
        return None
    ctx = context.lower()
    if (
        re.match(r"^(?:CREATE TABLE|SELECT |INSERT INTO|PRAGMA |UPDATE .* SET )", s, re.I)
        and s.endswith(";")
        and s.count("(") == s.count(")")
    ):
        return None
    if "reference" in ctx:
        s = re.sub(r"\s*https?://\S+", "", s).strip()
        if not s:
            return None
        if re.search(r"(?:,\s*|\s)(?:1[89]|20)\d?$", s) and not re.search(r"(?:1[89]|20)\d\d$", s):
            return f'truncated publication year in {context}: "{s}"'
    if s[-1] in "(-–—/,:;&[":
        return f'{context} ends with a dangling mark: "{s}"'
    if s.count("(") > s.count(")") or s.count("[") > s.count("]"):
        return f'{context} has an unclosed bracket: "{s}"'
    tokens = s.split()
    if len(tokens) >= 2 and re.fullmatch(r"[=×·*/+\-−^<>≤≥]", tokens[-2]):
        # An operand after an operator ("Fs = m × a") is a variable, not an unfinished word.
        return None
    last_raw = re.sub(r"[^A-Za-z0-9-]+", "", unicodedata.normalize("NFKC", _last_token(s)))
    last = last_raw.lower()
    word_count = len(s.split())
    if last in ALWAYS_DANGLING_ENDS and not (last_raw.isupper() and len(last_raw) > 1) and last_raw != "A":
        return f'{context} ends on unfinished word "{last_raw}": "{s}"'
    if last in MODIFIER_DANGLING_ENDS:
        # Standalone 1-word labels ("Adaptive", "Dynamic", "Optimal") or 2-word chart labels ("PI Adaptive")
        # are valid categories, whereas multi-word phrases ending on a bare modifier indicate slicing.
        min_words = 3 if ("bar label" in ctx or "diagram label" in ctx) else 2
        if word_count >= min_words:
            return f'{context} ends on unfinished word "{last_raw}": "{s}"'
    if any(k in ctx for k in ("cell", "caption", "unit", "sentence")) and last in WEAK_NOUN_ENDS:
        if word_count >= 3 and s[-1] not in ".!?":
            return f'{context} looks cut off after "{last_raw}": "{s}"'
    return None


def check_complete_phrase(text: Any, context: str = "entry") -> str:
    """Reject text that was silently cut off mid-word or mid-phrase."""
    s = str(text or "").strip()
    problem = phrase_problem(s, context)
    if problem:
        raise ValueError(f"Incomplete/truncated {problem}. Provide a complete phrase without slicing.")
    return s


def trim_complete(text: Any, limit: int, *, min_keep: int = 4) -> str:
    """Trim to <= limit characters on a word boundary and never leave a dangling ending."""
    t = " ".join(str(text if text is not None else "").split()).strip()
    if len(t) > limit:
        cut = t[:limit].rsplit(" ", 1)[0]
        if len(cut) < max(min_keep, int(limit * 0.4)):
            cut = t[:limit]
            if t[limit: limit + 1].isalnum() and " " in cut:
                cut = cut.rsplit(" ", 1)[0]
        t = cut
    words = t.split()
    while len(words) > 1:
        last_raw = re.sub(r"[^A-Za-z0-9-]+", "", unicodedata.normalize("NFKC", words[-1]))
        last = last_raw.lower()
        bad = last in DANGLING_ENDS and not (last_raw.isupper() and len(last_raw) > 1) and last_raw != "A"
        if bad or words[-1].endswith(("(", "-", "–", "—", "/", ",", "&", ":", ";")):
            words.pop()
        else:
            break
    out = " ".join(words).rstrip(" ,;:-–—/&(")
    if out.count("(") > out.count(")"):
        out = out.rsplit("(", 1)[0].rstrip(" ,;:-–—/&")
    if out.count("[") > out.count("]"):
        out = out.rsplit("[", 1)[0].rstrip(" ,;:-–—/&")
    return out


def ensure_sentence(text: Any) -> str:
    """Captions are complete sentences: add a terminal period if missing."""
    s = str(text or "").strip()
    if s and s[-1] not in ".!?":
        s += "."
    return s


# -----------------------------------------------------------------------------
# Exact worked arithmetic verification (Decimal elementary + scientific AST)
# -----------------------------------------------------------------------------
class _Skip(Exception):
    pass


_RHS_RE = re.compile(
    r"(?:=|≈|~)\s*(?P<rhs>(?:[+\-−–]\s*)?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?(?:[eE][+-]?\d{1,3}(?!\w|\.\d))?)"
    r"(?P<tail>\s*[%°]?)"
)
_OPS = "+-−–×*/÷^"
_SAFE_FUNCS = {"sin", "cos", "tan", "arctan", "atan", "sqrt", "ln", "log2", "log10", "exp", "deg"}


def _safe_eval_decimal(expr: str) -> Optional[Decimal]:
    """Evaluate bounded elementary Decimal arithmetic (+, -, *, /, unary, parens) without eval."""
    cleaned = (
        expr.replace("×", "*")
        .replace("÷", "/")
        .replace("−", "-")
        .replace("–", "-")
        .replace(",", "")
        .strip()
    )
    if not cleaned or len(cleaned) > 200 or not re.fullmatch(r"[0-9.+*/()\s-]+", cleaned):
        return None
    try:
        tree = ast.parse(cleaned, mode="eval")

        def calc(node: ast.AST, depth: int = 0) -> Decimal:
            if depth > 20:
                raise ValueError("Expression too deep")
            if isinstance(node, ast.Constant) and type(node.value) in (int, float):
                seg = ast.get_source_segment(cleaned, node)
                return Decimal(seg if seg is not None else str(node.value))
            if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
                val = calc(node.operand, depth + 1)
                return -val if isinstance(node.op, ast.USub) else val
            if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Sub, ast.Mult, ast.Div)):
                x, y = calc(node.left, depth + 1), calc(node.right, depth + 1)
                if isinstance(node.op, ast.Add):
                    return x + y
                if isinstance(node.op, ast.Sub):
                    return x - y
                if isinstance(node.op, ast.Mult):
                    return x * y
                return x / y
            raise ValueError("Unsupported arithmetic")

        with localcontext() as ctx:
            ctx.prec = 40
            return calc(tree.body) if isinstance(tree.body, ast.BinOp) else None
    except (ValueError, TypeError, SyntaxError, ArithmeticError, InvalidOperation, RecursionError):
        return None


def _to_py(expr: str) -> str:
    e = expr.replace("×", "*").replace("÷", "/").replace("−", "-").replace("–", "-").replace("^", "**")
    e = re.sub(r"(?<=\d),(?=\d{3}\b)", "", e)
    e = re.sub(r"(\d+(?:\.\d+)?)\s*°", r"deg(\1)", e)
    e = e.replace("π", "pi")
    e = re.sub(r"(?<=\d)\s*(?=(?:tan|cos|sin)\s*\()", "*", e)
    e = re.sub(r"\b(sin|cos|tan|arctan|atan|sqrt|ln|log2|log10|exp)\s+(?=[\d(])(deg\([^)]*\)|[\d.]+|\([^)]*\))", r"\1(\2)", e)
    return e


def _eval_node(node: ast.AST, *, deg_out: bool = False) -> float:
    if isinstance(node, ast.Expression):
        return _eval_node(node.body, deg_out=deg_out)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
        return float(node.value)
    if isinstance(node, ast.Name) and node.id == "pi":
        return math.pi
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
        v = _eval_node(node.operand, deg_out=deg_out)
        return v if isinstance(node.op, ast.UAdd) else -v
    if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Sub, ast.Mult, ast.Div, ast.Pow)):
        a, b = _eval_node(node.left, deg_out=deg_out), _eval_node(node.right, deg_out=deg_out)
        if isinstance(node.op, ast.Add):
            return a + b
        if isinstance(node.op, ast.Sub):
            return a - b
        if isinstance(node.op, ast.Mult):
            return a * b
        if isinstance(node.op, ast.Div):
            return a / b
        if abs(b) > 12 or abs(a) > 1e9:
            raise _Skip()
        return a ** b
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in _SAFE_FUNCS and len(node.args) == 1:
        name = node.func.id
        arg = node.args[0]
        v = _eval_node(arg, deg_out=deg_out)
        if name == "deg":
            return math.radians(v)
        if name in ("sin", "cos", "tan"):
            src = ast.dump(arg)
            if "deg" not in src and "pi" not in src:
                raise _Skip()
            return getattr(math, name)(v)
        if name in ("arctan", "atan"):
            rad = math.atan(v)
            return math.degrees(rad) if deg_out else rad
        if name == "sqrt":
            return math.sqrt(v)
        if name == "ln":
            return math.log(v)
        if name == "log10":
            return math.log10(v)
        if name == "log2":
            return math.log2(v)
        return math.exp(v)
    raise _Skip()


def evaluate_numeric_expression(expr: str, *, deg_out: bool = False) -> Optional[float]:
    """Safely evaluate a purely numeric expression via AST (digits, operators, pi, degree-marked trig)."""
    dec = _safe_eval_decimal(expr)
    if dec is not None:
        val = float(dec)
        return val if math.isfinite(val) else None
    try:
        val = _eval_node(ast.parse(_to_py(expr).strip(), mode="eval"), deg_out=deg_out)
    except (_Skip, SyntaxError, ValueError, ZeroDivisionError, OverflowError, RecursionError, TypeError):
        return None
    return float(val) if math.isfinite(val) else None


_LHS_START = re.compile(r"(?:[+\-−–]|\d|\(|π|sin\b|cos\b|tan\b|arctan\b|atan\b|sqrt\b|ln\b|log2\b|log10\b|exp\b)")
_LHS_CHARS = re.compile(r"[0-9.,+\-−–×*/÷^()°π\sA-Za-z]+$")


def _candidate_lhs(before: str, *, deg_out: bool = False) -> Optional[tuple[str, Optional[Decimal], Optional[float]]]:
    tail = before[-110:]
    m = _LHS_CHARS.search(tail)
    if not m:
        return None
    seg = m.group(0)
    for start in range(len(seg)):
        if not _LHS_START.match(seg, start):
            continue
        if start and (seg[start - 1].isalnum() or seg[start - 1] in "._"):
            continue
        prev = seg[:start].rstrip()
        if prev and prev[-1] in _OPS + "(":
            continue
        if seg[start] in "+-−–" and re.search(r"(?:[0-9)π]|\b[A-Za-z])$", prev):
            continue
        cand = seg[start:].strip()
        if not re.search(r"[+\-−–×*/÷^]|sin|cos|tan|arctan|atan|sqrt|ln|log2|log10|exp", cand.lstrip("+-−– ")):
            continue
        dec = _safe_eval_decimal(cand)
        if dec is not None:
            return cand, dec, None
        val = evaluate_numeric_expression(cand, deg_out=deg_out)
        if val is not None:
            return cand, None, val
    return None


def _numeric_rhs(value: str) -> str:
    return "".join(value.split()).replace(",", "").replace("−", "-").replace("–", "-")


def _restore_result_sign(text: str) -> str:
    """Fix only an exactly reversed sign in a self-contained decimal calculation."""

    def replace(match):
        after = text[match.end() :].lstrip()
        if after.startswith(tuple(_OPS + "=≈~")) or re.match(r"[eE][+-]?\d", after):
            return match[0]
        before = text[: match.start()]
        found = _candidate_lhs(before)
        if not found:
            return match[0]
        lhs, value, _ = found
        if value is None or not value or len(lhs) >= 110:
            return match[0]
        prefix = before.rstrip()[: -len(lhs)].rstrip()
        if prefix and prefix[-1] not in ":=≈~" and (not prefix[-1].isalpha() or lhs[0] in "+-−–"):
            return match[0]
        rhs = match["rhs"]
        if value.copy_negate() != Decimal(_numeric_rhs(rhs)):
            return match[0]
        digits = rhs.lstrip("+-−– \t\n\r")
        start, end = match.span("rhs")
        return text[match.start() : start] + ("-" if value < 0 else "") + digits + text[end : match.end()]

    return _RHS_RE.sub(replace, text) if any(op in text for op in "=≈~") else text


def restore_generated_signs(plan: dict[str, Any]) -> None:
    """Only for machine-generated plans. Preserve operands, precision and citations."""
    groups = [plan.get("abstract", []), *(page[2] for page in plan.get("body", []))]
    for blocks in groups:
        for i, block in enumerate(blocks):
            kind = block[0]
            if kind not in ("p", "eq", "table", "fig"):
                continue
            fields = list(block)
            if kind == "table":
                fields[1] = [
                    [_restore_result_sign(cell) if isinstance(cell, str) else cell for cell in row] for row in block[1]
                ]
            index = {"fig": 2, "table": 3}.get(kind, 1)
            if index < len(fields) and isinstance(fields[index], str):
                fields[index] = _restore_result_sign(fields[index])
            if fields != list(block):
                blocks[i] = tuple(fields)


def check_inline_arithmetic(text: Any) -> list[str]:
    """Check explicit numeric equations against the exact precision actually printed.

    Uses exact Decimal arithmetic for elementary operations (+, -, ×, ÷, parentheses) and
    AST evaluation for degree-marked trig / sqrt / log / exp formulas. Not a general symbolic
    solver: symbolic or domain-specific expressions still require independent verification."""
    s = " ".join(str(text or "").split())
    errors: list[str] = []
    for m in _RHS_RE.finditer(s):
        after = s[m.end(): m.end() + 6]
        if re.match(r"\s*[+\-−×*/÷^]\s*[\d(π]", after) or re.match(r"\s*\^", after):
            continue
        deg_out = "°" in (m.group("tail") or "")
        found = _candidate_lhs(s[: m.start()], deg_out=deg_out)
        if not found:
            continue
        lhs, dec_val, flt_val = found
        rhs_s = m.group("rhs")
        rhs_norm = _numeric_rhs(rhs_s)
        if dec_val is not None:
            shown = Decimal(rhs_norm)
            exp = shown.as_tuple().exponent
            tolerance = Decimal("0.5") * (Decimal(10) ** (exp if isinstance(exp, int) else 0))
            if abs(dec_val - shown) > tolerance + Decimal("1e-30"):
                errors.append(f'Arithmetic mismatch: "{lhs.strip()} = {rhs_s}" (calculated {dec_val}).')
        elif flt_val is not None:
            stated = float(rhs_norm)
            # The last printed digit sets the tolerance, including for 1.602e-19.
            exponent = Decimal(rhs_norm).as_tuple().exponent
            decimals = -exponent if isinstance(exponent, int) else 0
            if abs(flt_val - stated) > 0.5 * 10 ** (-decimals) * (1 + 1e-9) + min(1e-12, abs(stated) * 1e-12):
                exact_str = f"{flt_val:.{max(decimals, 2)}f}" if abs(flt_val) >= 1e-3 else f"{flt_val:.{max(decimals, 3) + 1}g}"
                errors.append(f'Arithmetic mismatch: "{lhs.strip()} = {rhs_s}" (exact value is {exact_str}).')
    return errors


def check_topic_relevance(title: Any, content: Any) -> Any:
    """Targeted cross-topic regression guard (not a universal subject verifier).

    Rejects, for example, reinforcement-learning equations leaking into a relational
    database report. Source truth and domain correctness still need human review.
    """
    topic = str(title or "").casefold()
    if isinstance(content, dict):
        values = [str(b[1]) for _w, b in _iter_blocks(content) if b[0] in ("p", "eq")]
        text = " ".join(values)
    else:
        text = str(content)
    database = bool(re.search(r"database|normaliz|relational schema|e-commerce|sql\b", topic))
    rl = bool(re.search(r"markov|reinforcement learning|bellman|agent policy|\bmdp\b|q-learning", topic))
    if database and not rl and (
        re.search(r"\b[UVQ]\s*\(\s*s\s*,\s*a\s*\)\s*=\s*R\s*\(", text, re.I)
        or re.search(r"Bellman (?:equation|optimality|iteration)", text, re.I)
    ):
        raise ValueError("Unrelated reinforcement-learning equation or method in a database report.")
    return content


def figure_fit_problem(key: str, payload: Any) -> Optional[str]:
    """Dry-run the vector renderer; return its explicit error text if a label cannot fit readably.

    Labels are never sliced or silently shrunk: they either fit the figure at >=10pt or the
    caller must supply a complete shorter label.
    """
    if payload is None:
        return None
    import io

    from reportlab.pdfgen.canvas import Canvas

    import portal.pdf_engine.report  # noqa: F401  (registers the Sans/Serif font faces)
    from portal.pdf_engine.graphics import figure_height, graphic

    try:
        graphic(Canvas(io.BytesIO()), key, 0, 0, 460, figure_height(key, payload, width=460), payload)
    except ValueError as exc:
        return str(exc)
    return None


# -----------------------------------------------------------------------------
# Plan-level validation and polish
# -----------------------------------------------------------------------------
def _iter_blocks(plan: dict[str, Any]) -> Iterable[tuple[str, Any]]:
    for blk in plan.get("abstract") or []:
        yield "abstract", blk
    for _name, _ch, blocks in plan.get("body") or []:
        for blk in blocks:
            yield "body", blk


def _numbers(text: str) -> set[str]:
    return set(re.findall(r"(?<![\w.])\d+(?:\.\d+)?(?![\w])", text))


def check_consistency(plan: dict[str, Any]) -> tuple[list[str], list[str]]:
    """Cross-page consistency of symbols and quantities. Returns (errors, warnings)."""
    errors: list[str] = []
    warnings: list[str] = []
    texts = [str(b[1]) for _w, b in _iter_blocks(plan) if b[0] in ("p", "eq")]
    for row in plan.get("units") or []:
        texts.append(" ".join(str(c) for c in row))
    blob = " ".join(texts)

    syms = set(re.findall(r"\b(?:convergence\s+)?(?:tolerance|threshold)\s*(?:\(|of|,)?\s*([εθδ])\b", blob, flags=re.I))
    syms |= set(re.findall(r"\b([εθδ])\s*(?:=|is|as)\s*(?:the\s+)?(?:convergence\s+)?(?:tolerance|threshold)", blob, flags=re.I))
    if len(syms) > 1:
        errors.append("Inconsistent tolerance symbol: " + ", ".join(sorted(syms)) + " (use one symbol throughout).")

    for m in re.finditer(r"(\d+\.\d+)\s+(?:iterations|sweeps|epochs|steps|cycles|rounds)", blob, flags=re.I):
        ctx = blob[max(0, m.start() - 40): m.start()].lower()
        if not re.search(r"mean|average|avg|expected|median", ctx):
            errors.append(f"Decimal iteration count '{m.group(0)}' is not labelled as a mean/average.")
            break

    abstract_nums: set[str] = set()
    for blk in plan.get("abstract") or []:
        if blk[0] == "p":
            clean_abs = re.sub(r"\[\d[\d,\s]*\]", "", str(blk[1]))
            abstract_nums |= {n for n in _numbers(clean_abs) if "." in n}
    body_blob: list[str] = []
    for where, blk in _iter_blocks(plan):
        if where == "abstract" and blk[0] == "p":
            continue
        if blk[0] in ("p", "eq"):
            body_blob.append(str(blk[1]))
        elif blk[0] == "table":
            body_blob.extend(str(c) for row in blk[1] for c in row)
        elif blk[0] == "fig":
            body_blob.append(str(blk[2]) + " " + str(blk[3]))
    body_nums = _numbers(" ".join(body_blob))
    untraced = sorted(n for n in abstract_nums if n not in body_nums)
    if untraced:
        warnings.append("Abstract quantities not repeated elsewhere in the report: " + ", ".join(untraced[:5]) + ".")
    return errors, warnings


def _polish_fig(blk: tuple[Any, ...], kind: Optional[str]) -> tuple[Any, ...]:
    _t, key, caption = blk[0], blk[1], blk[2]
    payload = blk[3] if len(blk) > 3 else None
    cap = ensure_sentence(check_clean(caption, kind=kind))
    check_complete_phrase(cap.rstrip(".!?"), "figure caption")

    def _lab(x: Any, context: str = "diagram label") -> str:
        t = check_clean(x, kind=kind)
        check_complete_phrase(t, context)
        return t

    if key == "flow" and isinstance(payload, (list, tuple)):
        payload = [_lab(x) for x in payload]
    elif isinstance(payload, dict):
        new: dict[str, Any] = {}
        for k, v in payload.items():
            if isinstance(v, str):
                new[k] = _lab(v)
            elif k == "bars":
                new[k] = [[_lab(b[0], "bar label"), b[1]] for b in v]
            elif k == "points":
                new[k] = [[_lab(pt[0], "point label"), pt[1]] for pt in v]
            elif k == "blocks":
                new[k] = [[_lab(b[0])] + [_lab(b[1]) if len(b) > 1 and str(b[1]).strip() else ""] for b in v]
            elif k == "entities":
                cleaned_ents = []
                for ent in v:
                    if not isinstance(ent, dict):
                        continue
                    ce: dict[str, Any] = {
                        "name": _lab(ent.get("name", ""), "ER entity"),
                        "keys": _lab(ent.get("keys", ""), "ER keys"),
                    }
                    raw_attrs = ent.get("attributes")
                    if raw_attrs:
                        if isinstance(raw_attrs, str):
                            ce["attributes"] = _lab(raw_attrs, "ER attributes")
                        elif isinstance(raw_attrs, (list, tuple)):
                            ce["attributes"] = [_lab(a, "ER attribute") for a in raw_attrs if str(a).strip()]
                    cleaned_ents.append(ce)
                new[k] = cleaned_ents
            elif k == "relationships":
                cleaned_rels = []
                for rel in v:
                    if not isinstance(rel, dict):
                        continue
                    cr = dict(rel)
                    if cr.get("label"):
                        cr["label"] = _lab(cr["label"], "ER relationship")
                    cleaned_rels.append(cr)
                new[k] = cleaned_rels
            elif k == "states":
                cleaned_states = []
                for st in v:
                    if isinstance(st, dict):
                        cs = {"name": _lab(st.get("name", ""), "state name")}
                        if st.get("detail"):
                            cs["detail"] = _lab(st["detail"], "state detail")
                        cleaned_states.append(cs)
                new[k] = cleaned_states
            elif k == "transitions":
                cleaned_trs = []
                for tr in v:
                    if isinstance(tr, dict):
                        ct = dict(tr)
                        if ct.get("label"):
                            ct["label"] = _lab(ct["label"], "transition label")
                        cleaned_trs.append(ct)
                new[k] = cleaned_trs
            elif k == "nodes" and key == "architecture":
                cleaned_nodes = []
                for nd in v:
                    if isinstance(nd, dict):
                        cnd = dict(nd)
                        if cnd.get("label"):
                            cnd["label"] = _lab(cnd["label"], "architecture component")
                        elif cnd.get("name"):
                            cnd["name"] = _lab(cnd["name"], "architecture component")
                        cleaned_nodes.append(cnd)
                    elif isinstance(nd, str):
                        cleaned_nodes.append(_lab(nd, "architecture component"))
                    else:
                        cleaned_nodes.append(nd)
                new[k] = cleaned_nodes
            elif k == "edges" and key == "architecture":
                cleaned_edges = []
                for ed in v:
                    if isinstance(ed, dict):
                        ced = dict(ed)
                        if ced.get("label"):
                            ced["label"] = _lab(ced["label"], "architecture edge label")
                        cleaned_edges.append(ced)
                    else:
                        cleaned_edges.append(ed)
                new[k] = cleaned_edges
            elif isinstance(v, list):
                new[k] = [_lab(x) if isinstance(x, str) else x for x in v]
            else:
                new[k] = v
        payload = new
    problem = figure_fit_problem(key, payload)
    if problem:
        raise ValueError(problem)
    return ("fig", key, cap, payload)


def opens_first_subsection(parent: Any, child: Any) -> bool:
    """A numbered chapter heading may be followed directly by its own first subsection."""
    number = re.match(r"\s*(\d+)\.\s+\S", str(parent))
    return bool(number) and re.match(rf"\s*{number[1]}\.1\s+\S", str(child)) is not None


def validate_and_polish_plan(kind: str, plan: dict[str, Any]) -> dict[str, Any]:
    """Final pre-render pass across the entire report plan (raises ValueError on any defect)."""
    arith: list[str] = []

    if plan.get("abstract"):
        new_abs: list[Any] = []
        for blk in plan["abstract"]:
            blk = tuple(blk)
            if blk[0] == "p":
                txt = check_clean(blk[1], kind=kind, strip_abstract_cits=True)
                arith.extend(check_inline_arithmetic(txt))
                new_abs.append(("p", txt))
            elif blk[0] == "table":
                if not blk[1] or any(len(r) != len(blk[1][0]) for r in blk[1]):
                    raise ValueError("Malformed table rows.")
                rows = [[check_clean(c, kind=kind) for c in row] for row in blk[1]]
                for ridx, row in enumerate(rows):
                    for cell in row:
                        arith.extend(check_inline_arithmetic(cell))
                        check_complete_phrase(cell, "table header" if ridx == 0 else "table cell")
                title = check_clean(blk[3] if len(blk) > 3 else " / ".join(rows[0]), kind=kind)
                arith.extend(check_inline_arithmetic(title))
                check_complete_phrase(title, "table title")
                new_abs.append(("table", rows, blk[2] if len(blk) > 2 else None, title))
            else:
                new_abs.append(blk)
        plan["abstract"] = new_abs

    all_text = " ".join(str(b[1]) for _w, b in _iter_blocks(plan) if b[0] in ("p", "eq"))
    uses_eps = "ε" in all_text or any(str(u[0]) == "ε" for u in plan.get("units") or [])

    seen_tables: set[str] = set()
    seen_row_sigs: set[tuple[tuple[str, ...], ...]] = set()
    for blk in plan.get("abstract") or []:
        if blk[0] == "table" and len(blk) > 3:
            seen_tables.add(str(blk[3]).strip().casefold())
            seen_row_sigs.add(tuple(tuple(str(c).strip().casefold() for c in r) for r in blk[1]))
            if len(blk[1]) > 1:
                seen_row_sigs.add(tuple(tuple(str(c).strip().casefold() for c in r) for r in blk[1][1:]))

    new_body: list[Any] = []
    for name, chapter, blocks in plan.get("body", []):
        if not blocks or blocks[-1][0] == "h" or any(
            a[0] == b[0] == "h" and not opens_first_subsection(a[1], b[1])
            for a, b in zip(blocks, blocks[1:])
        ):
            raise ValueError(f"Empty section or orphaned heading in {name}.")
        out_blocks: list[Any] = []
        for blk in blocks:
            blk = tuple(blk)
            btype = blk[0]
            if btype == "p":
                txt = check_clean(blk[1], kind=kind)
                if uses_eps:
                    txt = re.sub(r"(convergence\s+tolerance|tolerance\s+threshold)\s+θ\b", r"\1 ε", txt, flags=re.I)
                arith.extend(check_inline_arithmetic(txt))
                out_blocks.append(("p", txt))
            elif btype == "eq":
                eq = check_clean(blk[1], kind=kind, equation=True)
                arith.extend(check_inline_arithmetic(eq))
                out_blocks.append(("eq", eq))
            elif btype == "code":
                code_txt = str(blk[1]).strip()
                if not code_txt:
                    raise ValueError(f"Empty code block in {name}.")
                lbl = check_clean(blk[2], kind=kind) if len(blk) > 2 and str(blk[2]).strip() else ""
                out_blocks.append(("code", code_txt, lbl) if lbl else ("code", code_txt))
            elif btype == "h":
                head = check_clean(blk[1], kind=kind)
                check_complete_phrase(head, "section heading")
                out_blocks.append(("h", head))
            elif btype == "table":
                if not blk[1] or any(len(r) != len(blk[1][0]) for r in blk[1]):
                    raise ValueError("Malformed table rows.")
                rows = [[check_clean(c, kind=kind) for c in row] for row in blk[1]]
                for ridx, row in enumerate(rows):
                    for cell in row:
                        arith.extend(check_inline_arithmetic(cell))
                        check_complete_phrase(cell, "table header" if ridx == 0 else "table cell")
                title = check_clean(blk[3] if len(blk) > 3 else " / ".join(rows[0]), kind=kind)
                arith.extend(check_inline_arithmetic(title))
                check_complete_phrase(title, "table title")
                key = title.strip().casefold()
                full_sig = tuple(tuple(str(c).strip().casefold() for c in r) for r in rows)
                data_sig = full_sig[1:] if len(full_sig) > 1 else full_sig
                if full_sig in seen_row_sigs or (data_sig and data_sig in seen_row_sigs):
                    raise ValueError(f'Duplicate table data detected across pages ("{title}").')
                if key in seen_tables:
                    raise ValueError(f'Duplicate table "{title}" detected across pages.')
                seen_tables.add(key)
                seen_row_sigs.add(full_sig)
                if data_sig:
                    seen_row_sigs.add(data_sig)
                out_blocks.append(("table", rows, blk[2] if len(blk) > 2 else None, title))
            elif btype == "fig":
                figure = _polish_fig(blk, kind)
                arith.extend(check_inline_arithmetic(figure[2]))
                out_blocks.append(figure)
            elif btype == "ref":
                cit = check_complete_phrase(check_clean(blk[2], kind=kind), "reference")
                if len(cit) > 240:
                    raise ValueError("A reference exceeds 240 characters and would be cut off.")
                out_blocks.append(("ref", blk[1], cit, blk[3] if len(blk) > 3 else ""))
            else:
                out_blocks.append(blk)
        new_body.append((name, chapter, out_blocks))
    if "body" in plan:
        plan["body"] = new_body

    if plan.get("units"):
        units: list[list[str]] = []
        for row in plan["units"]:
            sym, nm, desc = (check_clean(c, kind=kind) for c in row)
            check_complete_phrase(nm, "unit")
            check_complete_phrase(desc, "unit")
            units.append([sym, nm, desc])
        plan["units"] = units

    if plan.get("refs"):
        plan["refs"] = [check_complete_phrase(check_clean(r, kind=kind), "reference") for r in plan["refs"]]
        if any(len(r) > REFERENCE_WIDTH for r in plan["refs"]):
            raise ValueError("A reference exceeds the printable width and would be cut off.")

    if arith:
        raise ValueError("Worked calculation error detected: " + arith[0])
    check_topic_relevance(plan.get("title"), plan)
    errs, warns = check_consistency(plan)
    if errs:
        raise ValueError("Cross-page consistency error: " + errs[0])
    from .semantic_v9 import validate_semantics

    validate_semantics(plan)
    plan["qaWarnings"] = warns
    return plan


# -----------------------------------------------------------------------------
# Post-render PDF audit
# -----------------------------------------------------------------------------
FONT_DIR = Path(__file__).resolve().parent / "fonts"
_COVERAGE: Optional[set[int]] = None
CONTENT_TOP_PT = 55.0
CONTENT_BOTTOM_PT = 774.0
MIN_FILL = 0.76
_SENT_SPLIT = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9(\[])")


def _sent_key(sentence: str) -> str:
    return " ".join(re.sub(r"\[\d+(?:\s*,\s*\d+)*\]", "", sentence).lower().split()).strip(" .!?")


def supported_codepoints() -> set[int]:
    """Code points present in every bundled Liberation TTF face (cached)."""
    global _COVERAGE
    if _COVERAGE is None:
        from reportlab.pdfbase.ttfonts import TTFont

        sets = [set(TTFont("qg_" + f.stem, str(f)).face.charToGlyph.keys()) for f in sorted(FONT_DIR.glob("*.ttf"))]
        _COVERAGE = set.intersection(*sets) if sets else set()
    return _COVERAGE


def _detect_kind(pages: list[dict[str, Any]]) -> Optional[str]:
    if not pages:
        return None
    p1 = pages[0]["text"].upper()
    p2 = pages[1]["text"].upper() if len(pages) > 1 else ""
    if "MINI PROJECT" in p1 or "VISION & MISSION" in p2 or "VISION AND MISSION" in p2:
        return "mini"
    if "CASE STUDY" in p1:
        return "caseStudy"
    if "SEMINAR" in p1:
        return "seminar"
    return None


def _detect_photo_pages(pages: list[dict[str, Any]]) -> int:
    count = 0
    for pg in reversed(pages[:-1]):
        txt = _norm_ws(pg["text"])
        if re.search(r"\bphotograph", txt, re.I) and len(txt.split()) < 25:
            count += 1
        else:
            break
    return count


def default_body_pages(
    kind: Optional[str],
    total: int,
    photo_pages: int = 0,
    plan: Optional[dict[str, Any]] = None,
) -> list[int]:
    """1-based body page numbers subject to the vertical span / band-coverage / gap gate.

    Front matter (cover, vision, certificate, declaration, acknowledgement, abstract, contents,
    indexes), photo pages, and evaluation/signature pages are excluded per the SRIT template."""
    if kind == "mini":
        body_start = int(plan.get("bodyStart", 8 if total == 12 else 9)) if plan else (8 if total == 12 else 9)
        body_end = (body_start + len(plan["body"]) - 1) if (plan and plan.get("body")) else total
        return list(range(body_start, min(total, body_end) + 1))
    if kind == "caseStudy":
        body_end = (2 + len(plan["body"]) - 1) if (plan and plan.get("body")) else (total - 1)
        return list(range(2, min(total, body_end) + 1))
    if kind == "seminar":
        body_end = (2 + len(plan["body"]) - 1) if (plan and plan.get("body")) else max(1, total - 1 - photo_pages)
        return list(range(2, min(total, body_end) + 1))
    return []


_CODE_LATEX_RE = re.compile(r"_\{|\^\{|\\(?:frac|sqrt|sum|prod|times|theta|gamma)(?![A-Za-z])|\$\$")
_CODE_TEMPLATE_SLOT_RE = re.compile(r"\{\{\s*[A-Za-z_][\w .-]{0,40}\}\}")
_F_STRING_RE = re.compile(r"""\b[fF][rR]?(['"])(?:(?!\1).)*\1""")


def code_markup_artifact(code: str, latex: bool = True) -> Optional[re.Match[str]]:
    """Find LaTeX or template-slot residue in a code block.

    Identifiers such as sum_sq, nested literals such as {"D": {}} and f-strings such as
    f"{a}_{b}" or f"{{x}}" are ordinary code, so f-string literals are ignored and only
    template slots, braced sub- or superscripts and LaTeX commands count.
    """
    code = _F_STRING_RE.sub("", str(code))
    return (latex and _CODE_LATEX_RE.search(code)) or _CODE_TEMPLATE_SLOT_RE.search(code)


_RAW_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("raw LaTeX / markup", re.compile(r"sum_|prod_|_\{|\^\{|\^\*|\\[A-Za-z]+|\$|\{\{|\}\}|\*\*|###|[{}]")),
    ("placeholder text", re.compile(r"verify edition|course textbook & verified|\[insert|\[placeholder|lorem ipsum|\bNaN\b|\bundefined\b|\[null\]|\(cid:", re.I)),
    ("snake_case artefact", re.compile(r"\b[A-Za-z]+_[A-Za-z0-9]+\b")),
    ("broken punctuation", re.compile(r"\],\s*\.|,\s*\.(?!\d)|,\s*,|\w\s+[,;](?=\s)|\(\s+\w|\w\s+\)")),
)


def _norm_ws(s: str) -> str:
    return " ".join(str(s).replace("\r", " ").replace("\n", " ").split())


def _page_texts_and_geometry(pdf_bytes: bytes) -> list[dict[str, Any]]:
    import pypdfium2 as pdfium

    pages: list[dict[str, Any]] = []
    doc = pdfium.PdfDocument(pdf_bytes)
    try:
        for i in range(len(doc)):
            page = doc[i]
            try:
                w, h = page.get_size()
                tp = page.get_textpage()
                try:
                    # PDFium reports a hyphen that ends a line as U+FFFE.
                    text = (tp.get_text_range() or "").replace("\ufffe", "-")
                    rects: list[tuple[float, float, float, float, str]] = []
                    for r in range(tp.count_rects()):
                        l, b, rr, t = tp.get_rect(r)
                        rects.append((l, b, rr, t, (tp.get_text_bounded(l, b, rr, t) or "").strip()))
                    footer = (tp.get_text_bounded(0, 0, w, 52) or "").strip()
                finally:
                    tp.close()
                pages.append({"w": w, "h": h, "text": text, "rects": rects, "footer": footer})
            finally:
                page.close()
    finally:
        doc.close()
    return pages


def _visual_rows(pg: dict[str, Any], *, min_y: float = 52.0, max_y: float = 785.0) -> list[tuple[float, list[tuple[float, float, str]]]]:
    """Cluster non-empty page text rectangles into visual top-to-bottom rows."""
    h = pg["h"]
    items = []
    for l, b, r, t, txt in pg["rects"]:
        if not txt:
            continue
        yt = h - t
        if min_y <= yt <= max_y:
            items.append((yt, l, r, txt))
    items.sort(key=lambda x: (x[0], x[1]))
    rows: list[tuple[float, list[tuple[float, float, str]]]] = []
    for yt, l, r, txt in items:
        if rows and abs(yt - rows[-1][0]) <= 5.5:
            rows[-1][1].append((l, r, txt))
        else:
            rows.append((yt, [(l, r, txt)]))
    return [(yt, sorted(cells, key=lambda c: c[0])) for yt, cells in rows]


def _density_metrics(
    pdf_bytes: bytes,
    pages_wanted: list[int],
    *,
    style: Optional[str] = None,
) -> tuple[dict[int, dict[str, float]], list[str]]:
    """Measure per-page vertical span, occupied-band coverage and largest internal gap.

    Uses the declared style-specific usable frame (y=60..778pt for Modern; y=48..778pt for
    Classic/Original) via PyMuPDF text-line bboxes + nontrivial vector drawing bounds, with a
    pypdfium2 fallback if PyMuPDF is unavailable. Reports vertical span / occupied bands — not
    true ink or page-area coverage — and must be paired with visual review.
    """
    from portal.pdf_engine.report import FRAME_BOTTOM, frame_top

    start = frame_top(style)
    end = FRAME_BOTTOM
    frame_h = end - start
    out: dict[int, dict[str, float]] = {}
    off_page_errors: list[str] = []

    try:
        import pymupdf
    except ImportError:
        pymupdf = None

    if pymupdf is not None:
        with pymupdf.open(stream=pdf_bytes, filetype="pdf") as doc:
            for pno in pages_wanted:
                if not 1 <= pno <= len(doc):
                    continue
                visual = doc[pno - 1]
                bands: list[tuple[float, float]] = []
                flagged_off = False
                seen = []
                for block in visual.get_text("dict").get("blocks", []):
                    for line in block.get("lines", []):
                        x0, y0, x1, y1 = line["bbox"]
                        if not flagged_off and (
                            x0 < 0 or y0 < 0 or x1 > visual.rect.width + 0.5 or y1 > visual.rect.height + 0.5
                        ):
                            off_page_errors.append(f"Page {pno}: text extends outside page.")
                            flagged_off = True
                        if y0 >= start and y1 <= end:
                            bands.append((float(y0), float(y1)))
                            for span_item in line["spans"]:
                                if not span_item["text"].strip():
                                    continue
                                rect = pymupdf.Rect(span_item["bbox"])
                                for other in seen:
                                    overlap = rect & other
                                    if overlap.width > 3 and overlap.height > min(rect.height, other.height) * 0.5:
                                        off_page_errors.append(
                                            f"Page {pno}: overlapping text near ({rect.x0:.0f}, {rect.y0:.0f})."
                                        )
                                seen.append(rect)
                fig_frames = []
                for drawing in visual.get_drawings():
                    r = drawing["rect"]
                    if r.width >= 35 and 15 <= r.height <= 265 and start <= r.y0 <= r.y1 <= end:
                        bands.append((float(r.y0), float(r.y1)))
                    if r.width >= 440 and 120 <= r.height <= 265 and drawing.get("fill") is not None and start <= r.y0 <= r.y1 <= end:
                        fig_frames.append(r)
                for fr in fig_frames:
                    for rect in seen:
                        # Text centered inside a figure canvas must keep >=2pt vertical air from its top/bottom border.
                        cx = (rect.x0 + rect.x1) / 2.0
                        cy = (rect.y0 + rect.y1) / 2.0
                        if fr.x0 + 2 <= cx <= fr.x1 - 2 and fr.y0 <= cy <= fr.y1:
                            if rect.y0 < fr.y0 + 2.0 or rect.y1 > fr.y1 - 2.0:
                                off_page_errors.append(
                                    f"Page {pno}: figure text collides with diagram frame border near y={rect.y0:.0f}."
                                )
                                break
                bands.sort()
                merged: list[list[float]] = []
                for a, b in bands:
                    if merged and a <= merged[-1][1] + 1.0:
                        merged[-1][1] = max(merged[-1][1], b)
                    else:
                        merged.append([a, b])
                span = max(0.0, min(1.0, (merged[-1][1] - merged[0][0]) / frame_h)) if merged else 0.0
                coverage = max(0.0, min(1.0, sum(b - a for a, b in merged) / frame_h))
                gap = max([b[0] - a[1] for a, b in zip(merged, merged[1:])] + [0.0])
                out[pno] = {"fill": span, "coverage": coverage, "gap": gap}
        return out, off_page_errors

    import pypdfium2 as pdfium
    import pypdfium2.raw as pdfium_c

    doc = pdfium.PdfDocument(pdf_bytes)
    try:
        for pno in pages_wanted:
            if not 1 <= pno <= len(doc):
                continue
            page = doc[pno - 1]
            try:
                _w, h = page.get_size()
                bands = []
                tp = page.get_textpage()
                try:
                    for r in range(tp.count_rects()):
                        l, b, rr, t = tp.get_rect(r)
                        if not (tp.get_text_bounded(l, b, rr, t) or "").strip():
                            continue
                        y0, y1 = h - t, h - b
                        if y0 >= start and y1 <= end:
                            bands.append((y0, y1))
                finally:
                    tp.close()
                for obj in page.get_objects(filter=[pdfium_c.FPDF_PAGEOBJ_PATH, pdfium_c.FPDF_PAGEOBJ_IMAGE]):
                    l, b, rr, t = obj.get_bounds()
                    rw, rh = rr - l, t - b
                    y0, y1 = h - t, h - b
                    if rw >= 35.0 and 15.0 <= rh <= 265.0 and start <= y0 <= y1 <= end:
                        bands.append((y0, y1))
                bands.sort()
                merged = []
                for a, b in bands:
                    if merged and a <= merged[-1][1] + 1.0:
                        merged[-1][1] = max(merged[-1][1], b)
                    else:
                        merged.append([a, b])
                span = max(0.0, min(1.0, (merged[-1][1] - merged[0][0]) / frame_h)) if merged else 0.0
                coverage = max(0.0, min(1.0, sum(b - a for a, b in merged) / frame_h))
                gap = max([b[0] - a[1] for a, b in zip(merged, merged[1:])] + [0.0])
                out[pno] = {"fill": span, "coverage": coverage, "gap": gap}
            finally:
                page.close()
    finally:
        doc.close()
    return out, off_page_errors


def _fill_ratios(pdf_bytes: bytes, pages_wanted: list[int], *, style: Optional[str] = None) -> dict[int, float]:
    """Measure genuine occupied vertical fraction of the usable content frame."""
    metrics, _ = _density_metrics(pdf_bytes, pages_wanted, style=style)
    return {p: m["fill"] for p, m in metrics.items()}


def _words_in(label: str, page_text: str) -> bool:
    low = _norm_ws(page_text).casefold()
    toks = re.findall(r"[a-z0-9°]+", _norm_ws(label).casefold())
    return all(t in low for t in toks) if toks else True


def _audit_contents(pages: list[dict[str, Any]], errors: list[str], warnings: list[str]) -> None:
    n = len(pages)
    contents_idx = None
    for i in range(4, min(n, 10)):
        rows = _visual_rows(pages[i])
        if any(re.match(r"^Contents\b", " ".join(c[2] for c in cells), re.I) for _yt, cells in rows[:3]):
            contents_idx = i
            break
    if contents_idx is None:
        errors.append("Contents page not found.")
        return

    rows = _visual_rows(pages[contents_idx])
    entries: list[tuple[str, int]] = []
    seen_refs = False
    for yt, cells in rows:
        line = _norm_ws(" ".join(c[2] for c in cells))
        if re.fullmatch(r"Contents(?:\s+Pg\.?\s*no\.?)?", line, re.I):
            continue
        if re.fullmatch(r"(?:SECTION|Section)\s+(?:PAGE|Page)|Pg\.?\s*no\.?", line, re.I):
            continue
        # Stop at the inline List of Figures section on compact 12-page Mini Projects
        if seen_refs and re.match(r"^List of (?:Figures|Tables)|^Units$", line, re.I):
            break
        # Rightmost token is the page number
        if cells and cells[-1][0] >= 460 and cells[-1][2].isdigit():
            label = _norm_ws(" ".join(c[2] for c in cells[:-1]))
            if label:
                pg_num = int(cells[-1][2])
                entries.append((label, pg_num))
                if label.casefold() == "references":
                    seen_refs = True
        elif entries and not seen_refs and line:
            # A wrapped label has a page number only on its first line.
            previous, target = entries[-1]
            entries[-1] = (previous + " " + line, target)
    if len(entries) < 8:
        errors.append(f"Contents lists only {len(entries)} entries.")
    labels = [e[0].casefold() for e in entries]
    for need in ("abstract", "conclusion", "references"):
        if not any(lbl == need for lbl in labels):
            errors.append(f"Contents is missing '{need.title()}'.")
    last_pg = 0
    for label, pg in entries:
        if not 1 <= pg <= n:
            errors.append(f"Contents entry '{label}' points to missing page {pg}.")
            continue
        if pg < last_pg:
            errors.append(f"Contents entry '{label}' (page {pg}) is out of order.")
        last_pg = max(last_pg, pg)
        if re.match(r"^(?:list of |units$)", label, re.I):
            target = _norm_ws(pages[pg - 1]["text"]).casefold()
            if label.casefold().replace("list of ", "") not in target:
                errors.append(f"Contents entry '{label}' is not on page {pg}.")
            continue
        if not _words_in(label, pages[pg - 1]["text"]):
            errors.append(f"Contents entry '{label}' not found on page {pg}.")

    # Verify List of Figures and List of Tables against actual captions in the document
    body_texts = [_norm_ws(p["text"]) for p in pages]
    idx_candidates = [contents_idx] + ([contents_idx + 1] if contents_idx + 1 < n else [])
    for word, cap_re in (("Figure", r"Figure\s+(\d+)\."), ("Table", r"Table\s+(\d+)\.")):
        found: dict[int, int] = {}
        for pidx, txt in enumerate(body_texts, 1):
            for m in re.finditer(cap_re, txt):
                found.setdefault(int(m.group(1)), pidx)
        listed: dict[int, int] = {}
        for ci in idx_candidates:
            in_section = False
            for _yt, cells in _visual_rows(pages[ci]):
                line = _norm_ws(" ".join(c[2] for c in cells))
                if re.fullmatch(rf"List of {word}s", line, re.I):
                    in_section = True
                    continue
                if in_section and re.fullmatch(r"List of (?:Figures|Tables)|Units", line, re.I):
                    in_section = False
                    continue
                if in_section and cells and cells[-1][0] >= 460 and cells[-1][2].isdigit():
                    first_txt = cells[0][2]
                    m = re.match(rf"^{word}\s+(\d+)$", first_txt, re.I)
                    if m:
                        listed[int(m.group(1))] = int(cells[-1][2])
        if set(listed) != set(found):
            errors.append(f"List of {word}s has {sorted(listed)} but the report contains {word.lower()}s {sorted(found)}.")
        for num, pg in listed.items():
            if num in found and found[num] != pg:
                errors.append(f"List of {word}s says {word} {num} is on page {pg} but it is on page {found[num]}.")


def _audit_footers(pages: list[dict[str, Any]], kind: Optional[str], errors: list[str]) -> None:
    n = len(pages)
    start = 6 if kind == "mini" else 2
    for i in range(start - 1, n):
        foot = _norm_ws(pages[i]["footer"])
        if not foot:
            continue
        nums = re.findall(r"\d+", foot)
        if not nums:
            continue
        if int(nums[0]) != i + 1:
            errors.append(f"Page {i + 1} footer shows page number {nums[0]}.")
        if len(nums) > 1 and "/" in foot and int(nums[1]) != n:
            errors.append(f"Page {i + 1} footer total is {nums[1]} but the PDF has {n} pages.")


def _split_references(pg: dict[str, Any], kind: Optional[str]) -> tuple[str, list[tuple[int, str]]]:
    """Return (prose before References, [(num, citation)]) using visual row order."""
    max_y = 688.0 if kind in ("caseStudy", "seminar") else 780.0
    rows = _visual_rows(pg, max_y=max_y)
    ref_row = None
    for idx, (_yt, cells) in enumerate(rows):
        line = _norm_ws(" ".join(c[2] for c in cells))
        if re.fullmatch(r"(?:\d+\.\s*)?References", line, re.I):
            ref_row = idx
    if ref_row is None:
        return _norm_ws(pg["text"]), []
    before = " ".join(_norm_ws(" ".join(c[2] for c in cells)) for _yt, cells in rows[:ref_row])
    refs: list[tuple[int, str]] = []
    for _yt, cells in rows[ref_row + 1:]:
        line = _norm_ws(" ".join(c[2] for c in cells))
        if re.match(r"^(?:Place:|Date:|Student Signature|Faculty Signature)", line, re.I):
            break
        m = re.match(r"^\[(\d+)\]\s*(.*)$", line)
        if m:
            refs.append((int(m.group(1)), m.group(2)))
        elif refs:
            num, prev = refs[-1]
            refs[-1] = (num, (prev + " " + line).strip())
    return before, refs


def mask_program_lists(text: str) -> str:
    """Exclude numeric lists in assignments and function arguments from citation checks."""
    def replace(match):
        prefix = text[:match.start()]
        if re.search(r"(?<![<>=!])=\s*$", prefix):
            return " "
        depth = 0
        for i in range(len(prefix) - 1, max(-1, len(prefix) - 160), -1):
            char = prefix[i]
            if char == ")":
                depth += 1
            elif char == "(":
                if depth:
                    depth -= 1
                else:
                    if re.search(r"\b[A-Za-z_]\w*$", prefix[:i]) and re.search(r"[(,]\s*$", prefix):
                        return " "
                    break
        return match.group(0)

    return re.sub(r"\[\d+(?:\s*,\s*\d+)*\]", replace, text)


def _audit_references(
    pages: list[dict[str, Any]], kind: Optional[str], errors: list[str], warnings: list[str],
    code_by_page: Optional[dict[int, list[str]]] = None,
) -> None:
    refs: list[tuple[int, str]] = []
    cited_text: list[str] = []
    for i, pg in enumerate(pages):
        before, page_refs = _split_references(pg, kind)
        for code in (code_by_page or {}).get(i + 1, []):
            normalized_code = _norm_ws(code)
            if normalized_code and normalized_code in before:
                before = before.replace(normalized_code, " ", 1)
            else:
                # Wrapped code may be extracted line by line.
                for line in code.splitlines():
                    line = _norm_ws(line)
                    if len(line) >= 8 and re.search(r"=|\(|\)|\b(?:return|assert|print)\b", line):
                        before = before.replace(line, " ", 1)
        from .citation_ranges import expand_citations

        before = mask_program_lists(expand_citations(before))
        if page_refs:
            refs = page_refs
            cited_text.append(before)
        elif kind != "mini" or i >= 5:
            cited_text.append(before)
    if not refs:
        errors.append("No numbered reference list found.")
        return
    nums = [r[0] for r in refs]
    if nums != list(range(1, len(refs) + 1)):
        errors.append(f"References are not numbered consecutively: {nums}.")
    if kind == "mini" and not 3 <= len(refs) <= 5:
        errors.append(f"A mini project needs 3 to 5 references; found {len(refs)}.")
    for num, cit in refs:
        # PDF text extraction separates a long URL wherever the renderer wraps it.
        # Remove only continuation fragments that belong to that URL.
        body = re.sub(
            r"\s*https?://\S+(?:\s+(?=\S*[/?=&_%#-]|\S*\.[A-Za-z]{2,})[A-Za-z0-9./?=&_%#~:+-]+)*",
            "",
            cit,
        ).strip()
        problem = phrase_problem(body, "reference")
        if problem:
            errors.append(f"Reference [{num}]: {problem}")
        if re.search(r"verify edition|course textbook|placeholder", body, re.I):
            errors.append(f"Reference [{num}] is placeholder text.")
    cited: set[int] = set()
    prose = "\n".join(cited_text)
    for chunk in cited_text:
        for grp in re.findall(r"\[(\d+(?:\s*,\s*\d+)*)\]", chunk):
            for n_ in re.findall(r"\d+", grp):
                cited.add(int(n_))
    for num, cit in refs:
        if num in cited:
            continue
        named = re.match(r"\s*(.+?)\s*\((\d{4})\)", cit)
        if not named:
            continue
        author = re.split(r",| and ", named.group(1), maxsplit=1)[0].strip()
        surname = author.split()[-1] if author.split() else ""
        if len(surname) >= 3 and re.search(
            rf"\b{re.escape(surname)}\b.{{0,40}}{named.group(2)}", prose, re.I,
        ):
            cited.add(num)
    over = sorted(c for c in cited if c > len(refs))
    if over:
        errors.append(f"Citation(s) {over} have no matching reference (list ends at [{len(refs)}]).")
    uncited = sorted(set(nums) - cited)
    if uncited:
        warnings.append(f"Reference(s) {uncited} are never cited in the text.")


def _audit_duplicates(pages: list[dict[str, Any]], kind: Optional[str], errors: list[str]) -> None:
    seen: dict[str, int] = {}
    start = 6 if kind == "mini" else 1
    for i in range(start, len(pages)):
        txt = re.sub(r"https?://\S+", "", _norm_ws(pages[i]["text"]))
        for sent in _SENT_SPLIT.split(txt):
            key = _sent_key(sent)
            if len(key.split()) >= 14:
                if key in seen and seen[key] != i + 1:
                    errors.append(f'Duplicated sentence on pages {seen[key]} and {i + 1}: "{sent[:70]}…".')
                    return
                seen.setdefault(key, i + 1)
    titles: dict[str, int] = {}
    for i, pg in enumerate(pages, 1):
        for m in re.finditer(r"Table\s+\d+\.\s*([^\n\r]+)", pg["text"]):
            key = m.group(1).strip().casefold()
            if key in titles and titles[key] != i:
                errors.append(f'Duplicate table title "{m.group(1).strip()}" on pages {titles[key]} and {i}.')
            titles.setdefault(key, i)


def _audit_captions(
    pages: list[dict[str, Any]], errors: list[str], plan: Optional[dict[str, Any]] = None,
) -> None:
    planned: dict[str, list[str]] = {}
    if plan:
        groups = [plan.get("abstract") or []] + [
            blocks or [] for _, _, blocks in (plan.get("body") or [])
        ]
        number = 0
        for blocks in groups:
            for block in blocks:
                if block and block[0] == "fig" and len(block) > 2:
                    number += 1
                    planned.setdefault(str(number), []).append(_norm_key(str(block[2])))

    for i, pg in enumerate(pages, 1):
        lines = sorted((r for r in pg["rects"] if r[4]), key=lambda r: (-round(r[3]), r[0]))
        for idx, (l, b, r, t, txt) in enumerate(lines):
            m = re.match(r"^(Figure|Table)\s+\d+\.\s+\S", txt)
            if not m:
                continue
            full, bottom, top = txt.strip(), b, t
            expected_captions = []
            if m.group(1) == "Figure":
                figure_id = re.match(r"^Figure\s+(\d+)\.\s+", txt)
                expected_captions = planned.get(figure_id.group(1), []) if figure_id else []
            for nl, nb, nr, nt, ntxt in lines[idx + 1: idx + 4]:
                # The rendered caption ends where the complete planned caption ends.
                # A following paragraph may be close to it in compact layouts.
                if expected_captions:
                    printed = re.sub(r"^Figure\s+\d+\.\s+", "", full)
                    if _norm_key(printed) in expected_captions:
                        break

                if re.match(r"^(Figure|Table)\s+\d+\.", ntxt):
                    break
                if m.group(1) == "Figure":
                    # PDFium measures ink, so descenders change the apparent line gap.
                    # All three styles use 13.2pt leading, left or centre aligned.
                    aligned = abs(nl - l) <= 3 or abs((nl + nr) - (l + r)) <= 6
                    if not aligned or not 10 <= top - nt <= 16 or not 0 <= bottom - nt <= 9:
                        break
                elif not 0 <= bottom - nt <= 5:
                    break
                full += " " + ntxt.strip()
                bottom, top = nb, nt
            if m.group(1) == "Figure" and full[-1] not in ".!?":
                errors.append(f'Page {i}: figure caption does not end with a full stop: "{full[-60:]}".')
                continue
            body = re.sub(r"^(Figure|Table)\s+\d+\.\s+", "", full).rstrip(".!?")
            problem = phrase_problem(body, "figure caption" if m.group(1) == "Figure" else "table title")
            if problem:
                errors.append(f"Page {i}: {problem}")


def _audit_geometry(pages: list[dict[str, Any]], errors: list[str]) -> None:
    for i, pg in enumerate(pages, 1):
        w, h = pg["w"], pg["h"]
        rects = [r for r in pg["rects"] if r[4]]
        margin_x = 20.0 if i == 1 else 42.0
        for l, b, r, t, txt in rects:
            if l < margin_x or r > w - margin_x or b < 10 or t > h - 10:
                errors.append(f'Page {i}: text outside the printable area: "{txt[:50]}".')
                break
        flagged = False
        for a in range(len(rects)):
            la, ba, ra, ta, xa = rects[a]
            for c in range(a + 1, len(rects)):
                lc, bc, rc, tc, xc = rects[c]
                iw = min(ra, rc) - max(la, lc)
                ih = min(ta, tc) - max(ba, bc)
                if iw <= 1.0 or ih <= 1.0:
                    continue
                smaller = min((ra - la) * (ta - ba), (rc - lc) * (tc - bc))
                if smaller > 0 and iw * ih / smaller > 0.25:
                    errors.append(f'Page {i}: overlapping text "{xa[:30]}" / "{xc[:30]}".')
                    flagged = True
                    break
            if flagged:
                break


def _audit_glyphs(pages: list[dict[str, Any]], errors: list[str]) -> None:
    ok = supported_codepoints()
    for i, pg in enumerate(pages, 1):
        bad = {c for c in pg["text"] if ord(c) > 0x7F and ord(c) not in ok and c not in "\r\n\t\ufeff\u00ad"}
        bad |= {c for c in pg["text"] if c in "\ufffd■□▯"}
        if bad:
            errors.append(
                f"Page {i}: missing or unsupported glyph(s) "
                + ", ".join(f"U+{ord(c):04X}" for c in sorted(bad)[:5])
                + "."
            )


def _norm_key(value: Any) -> str:
    """Ignore line wraps and typographic ligatures, retain punctuation, operators and decimals."""
    return "".join(unicodedata.normalize("NFKC", str(value)).casefold().split()).replace("\u00ad", "")


def _audit_plan_content(
    pages: list[dict[str, Any]],
    plan: dict[str, Any],
    detected_kind: Optional[str],
    errors: list[str],
) -> None:
    """Verify every planned paragraph, heading, equation and figure caption appears on its
    target page in plan order, and every table cell and diagram label is present."""
    n = len(pages)
    expected: dict[int, list[Any]] = {}
    if detected_kind == "mini":
        if plan.get("abstract"):
            expected[6] = list(plan.get("abstract") or [])
        body_start = int(plan.get("bodyStart", 8 if n == 12 else 9))
        for i, (_name, _ch, blks) in enumerate(plan.get("body") or []):
            expected[body_start + i] = list(blks or [])
    else:
        for i, (_name, _ch, blks) in enumerate(plan.get("body") or []):
            expected[2 + i] = list(blks or [])

    if detected_kind in ("caseStudy", "seminar") and n not in expected:
        expected[n] = [("p", ref) for ref in plan.get("refs", [])]
    for pno, blocks in sorted(expected.items()):
        if not 1 <= pno <= n:
            errors.append(f"Missing planned page {pno}.")
            continue
        hay = _norm_key(pages[pno - 1]["text"])
        cursor = 0
        for blk in blocks:
            if not blk:
                continue
            btype = blk[0]
            if btype == "table":
                for row in blk[1]:
                    for cell in row:
                        needle = _norm_key(cell)
                        pos = hay.find(needle, cursor)
                        if pos < 0:
                            errors.append(f"Page {pno}: missing or out of order table cell {str(cell)[:48]}.")
                        else:
                            cursor = pos + len(needle)
                continue
            if btype == "ref":
                what, val = "reference", blk[2]
            elif btype in ("p", "h", "eq", "code"):
                what = {"p": "paragraph", "h": "heading", "eq": "equation", "code": "code block"}[btype]
                val = str(blk[1])
            elif btype == "fig" and len(blk) > 2:
                what = "figure caption"
                val = str(blk[2])
            else:
                continue
            needle = _norm_key(val)
            if not needle:
                continue
            pos = hay.find(needle, cursor)
            if pos < 0:
                if hay.find(needle) >= 0:
                    errors.append(f'Page {pno}: planned {what} is out of order: "{_norm_ws(val)[:80]}".')
                else:
                    errors.append(f'Page {pno}: planned {what} is missing or altered: "{_norm_ws(val)[:80]}".')
                continue
            cursor = pos + len(needle)

        for blk in blocks:
            if not blk:
                continue
            if blk[0] == "code":
                from .code_export_check import pdf_label_issue

                lost = pdf_label_issue(blk, hay, _norm_key)
                if lost:
                    errors.append(f"Page {pno}: {lost}")
            if blk[0] == "table":
                for row in blk[1]:
                    for cell in row:
                        needle = _norm_key(cell)
                        if needle and needle not in hay:
                            errors.append(f'Page {pno}: table value missing or incomplete: "{_norm_ws(cell)[:80]}".')
            elif blk[0] == "fig" and len(blk) > 3 and blk[3] is not None:
                from portal.pdf_engine.graphics import (
                    er_displayed_cardinality,
                    er_geometry,
                    figure_height,
                    format_bar_values,
                )

                labels: list[Any] = []
                value = blk[3]
                if isinstance(value, (list, tuple)):
                    labels.extend(value)
                elif isinstance(value, dict):
                    for key in ("title", "subtitle", "xLabel", "leftTitle", "rightTitle", "feedback"):
                        if value.get(key):
                            labels.append(value[key])
                    for key in ("leftPoints", "rightPoints"):
                        labels.extend(value.get(key, []))
                    for pair in value.get("blocks", []):
                        labels.extend(pair)
                    if blk[1] == "architecture" and isinstance(value.get("nodes"), list):
                        for nd in value["nodes"]:
                            if isinstance(nd, dict):
                                lbl = nd.get("label") or nd.get("name") or ""
                                if lbl:
                                    labels.append(lbl)
                            elif isinstance(nd, str) and nd.strip():
                                labels.append(nd)
                    if blk[1] == "bar":
                        # Require the sequence of printed values and their own labels.
                        try:
                            formatted = format_bar_values([v for _, v in value["bars"]])
                            series = "".join(
                                fv + str(label)
                                for (label, _), fv in zip(value["bars"], formatted)
                            )
                            if not series or _norm_key(series) not in hay:
                                errors.append(f"Page {pno}: printed bar values or labels differ from the chart.")
                        except (KeyError, ValueError, TypeError, OverflowError):
                            errors.append(f"Page {pno}: invalid chart data.")
                    if blk[1] == "line":
                        try:
                            formatted = format_bar_values([v for _, v in value["points"]])
                            for (xl, _), fv in zip(value["points"], formatted):
                                labels.extend([fv, xl])
                        except (KeyError, ValueError, TypeError, OverflowError):
                            errors.append(f"Page {pno}: invalid line chart data.")
                    if blk[1] == "state":
                        for st in value.get("states", []) or []:
                            if isinstance(st, dict):
                                labels.append(st.get("name", ""))
                                if st.get("detail"):
                                    labels.append(st["detail"])
                        for tr in value.get("transitions", []) or []:
                            if isinstance(tr, dict) and tr.get("label"):
                                labels.append(tr["label"])
                    if blk[1] == "er":
                        vh = figure_height("er", value, width=460)
                        coords, _, _ = er_geometry(value, vh)
                        er_cur = 0
                        er_ok = bool(value.get("relationships"))
                        for edge in value.get("relationships", []) or []:
                            if not isinstance(edge, dict):
                                continue
                            card = er_displayed_cardinality(edge, coords)
                            elbl = str(edge.get("label") or "").strip()
                            if elbl:
                                labels.append(elbl)
                                cands = [_norm_key(card + elbl), _norm_key(elbl + card)]
                            else:
                                cands = [_norm_key(card)]
                            found_positions = [
                                (hay.find(cand, er_cur), len(cand))
                                for cand in cands
                                if cand and hay.find(cand, er_cur) >= 0
                            ]
                            if not found_positions:
                                er_ok = False
                                break
                            pos, nlen = min(found_positions, key=lambda item: item[0])
                            er_cur = pos + nlen
                        if not er_ok:
                            errors.append(f"Page {pno}: printed ER cardinalities differ from the plan.")
                    for entity in value.get("entities", []):
                        labels.extend([entity.get("name", ""), entity.get("keys", "")])
                        attrs = entity.get("attributes")
                        if isinstance(attrs, str) and attrs.strip():
                            labels.append(attrs)
                        elif isinstance(attrs, (list, tuple)):
                            labels.extend(attrs)
                for label in labels:
                    needle = _norm_key(label)
                    if needle and needle not in hay:
                        errors.append(f'Page {pno}: diagram label missing or incomplete: "{_norm_ws(label)[:80]}".')


MIN_BAND_COVERAGE = 0.45
MAX_INTERNAL_GAP_PT = 100.0
V10_FLAG_FILL = 0.85


def audit_pdf_bytes(
    pdf_bytes: bytes,
    expected_pages: Optional[int] = None,
    *,
    kind: Optional[str] = None,
    style: Optional[str] = None,
    plan: Optional[dict[str, Any]] = None,
    body_pages: Optional[list[int]] = None,
    photo_pages: Optional[int] = None,
    min_fill: float = MIN_FILL,
    strict_fill: bool = False,
) -> dict[str, Any]:
    """Post-render programmatic audit of final PDF bytes.

    Returns `{ok, pages, style, errors, warnings, fill, words, bodyPages, page_metrics, underutilizedPages}`.
    ``fill`` maps each applicable 1-based body page to its vertical content span (0..100).
    ``page_metrics`` reports, for every page, ``vertical_fill_pct`` (declared-frame vertical span),
    ``band_coverage_pct`` (union of occupied vertical bands) and ``largest_internal_gap_pt``.
    Ordinary non-final body pages below 85% vertical span are flagged in ``underutilizedPages``
    for V10 review/repair; applicable body pages below ``min_fill`` (76%) are always hard errors.
    """
    from portal.pdf_engine.report import pdf_lock

    errors: list[str] = []
    warnings: list[str] = []
    with pdf_lock:
        pages = _page_texts_and_geometry(pdf_bytes)
        n = len(pages)
        detected_kind = kind or _detect_kind(pages)
        p_pages = photo_pages if photo_pages is not None else (_detect_photo_pages(pages) if detected_kind == "seminar" else 0)
        if body_pages is None:
            body_pages = default_body_pages(detected_kind, n, p_pages, plan=plan)
        metrics_raw, off_page_errors = _density_metrics(pdf_bytes, list(range(1, n + 1)), style=style)
    errors.extend(off_page_errors)
    fill = {p: metrics_raw[p]["fill"] for p in body_pages if p in metrics_raw}

    if expected_pages is not None and n != expected_pages:
        errors.append(f"Page count mismatch: expected {expected_pages}, got {n}.")

    # Collect planned code snippets per page so literal SQL/programming identifiers in code blocks
    # are not misflagged as prose snake_case artifacts.
    planned_code_by_page: dict[int, list[str]] = {}
    if plan and plan.get("body"):
        start_p = int(plan.get("bodyStart", 8 if n == 12 else 9)) if detected_kind == "mini" else 2
        for i_b, (_nm, _ch, blks) in enumerate(plan.get("body") or []):
            codes = [str(b[1]) for b in (blks or []) if b and b[0] == "code"]
            if codes:
                planned_code_by_page[start_p + i_b] = codes

    words: dict[int, int] = {}
    for idx, pg in enumerate(pages, 1):
        raw_ws = _norm_ws(pg["text"])
        txt = _norm_ws(re.sub(r"https?://\S+|\S+@\S+", "", raw_ws))
        words[idx] = len(txt.split())
        code_snips = planned_code_by_page.get(idx, [])
        for code_snip in code_snips:
            m_cb = code_markup_artifact(code_snip)
            if m_cb:
                errors.append(f'Page {idx} code block contains raw LaTeX / markup: "{code_snip[max(0, m_cb.start() - 15): m_cb.end() + 15]}".')
        raw_no_code = raw_ws
        for code_snip in code_snips:
            raw_no_code = raw_no_code.replace(_norm_ws(code_snip), "")
        txt_no_code = _norm_ws(re.sub(r"https?://\S+|\S+@\S+", "", raw_no_code)) if code_snips else txt
        for label, pat in _RAW_PATTERNS:
            if label == "snake_case artefact":
                scanned = re.sub(
                    r"\b(?:CREATE TABLE|INSERT INTO|SELECT|PRAGMA|UPDATE|DELETE FROM|ALTER TABLE)\b[^;]*;",
                    "",
                    txt_no_code,
                    flags=re.I,
                )
            elif label in ("raw LaTeX / markup", "broken punctuation") and code_snips:
                scanned = txt_no_code
            else:
                scanned = txt
            m = pat.search(scanned)
            if m:
                errors.append(f'Page {idx} contains {label}: "{scanned[max(0, m.start() - 20): m.end() + 20]}".')
        for msg in check_inline_arithmetic(txt):
            errors.append(f"Page {idx}: {msg}")

    _audit_glyphs(pages, errors)
    _audit_geometry(pages, errors)
    _audit_captions(pages, errors, plan=plan)
    _audit_footers(pages, detected_kind, errors)
    _audit_references(pages, detected_kind, errors, warnings, planned_code_by_page)
    _audit_duplicates(pages, detected_kind, errors)
    if detected_kind == "mini":
        _audit_contents(pages, errors, warnings)
    if plan:
        _audit_plan_content(pages, plan, detected_kind, errors)
        from portal.pdf_engine.semantic_v9 import semantic_issues

        errors.extend(semantic_issues(plan))

    sink = errors if strict_fill else warnings
    page_metrics: list[dict[str, Any]] = []
    body_set = set(body_pages or [])
    final_body_page = max(body_pages) if body_pages else -1
    underutilized_pages: list[int] = []
    for pno in range(1, n + 1):
        m = metrics_raw.get(pno)
        if not m:
            continue
        page_metrics.append(
            {
                "page": pno,
                "body": pno in body_set,
                "vertical_fill_pct": round(m["fill"] * 100, 2),
                "band_coverage_pct": round(m["coverage"] * 100, 2),
                "largest_internal_gap_pt": round(m["gap"], 1),
            }
        )
    for pno, ratio in sorted(fill.items()):
        m = metrics_raw[pno]
        if ratio < min_fill:
            errors.append(
                f"Page {pno}: sparse body — content fill is {ratio * 100:.1f}% (minimum {min_fill * 100:.0f}%, "
                f"bands {m['coverage'] * 100:.1f}%, internal gap {m['gap']:.0f} pt)."
            )
        elif m["coverage"] < MIN_BAND_COVERAGE or m["gap"] > MAX_INTERNAL_GAP_PT:
            sink.append(
                f"Page {pno}: sparse or imbalanced body (span {ratio * 100:.1f}%, bands {m['coverage'] * 100:.1f}%, "
                f"internal gap {m['gap']:.0f} pt)."
            )
        # Flag ordinary non-final body pages below V10 85% threshold for review/deepening.
        if ratio < V10_FLAG_FILL and pno != final_body_page:
            underutilized_pages.append(pno)
        if words.get(pno, 0) < 110 and (detected_kind != "mini" or pno > 8):
            warnings.append(f"Page {pno} looks sparse ({words[pno]} words).")

    return {
        "ok": not errors,
        "pages": n,
        "style": style,
        "errors": list(dict.fromkeys(errors)),
        "warnings": list(dict.fromkeys(warnings)),
        "fill": {p: round(v * 100, 1) for p, v in fill.items()},
        "words": words,
        "bodyPages": list(body_pages or []),
        "underutilizedPages": underutilized_pages,
        "page_metrics": page_metrics,
    }


def score_pdf_v10(
    pdf_bytes: bytes,
    *,
    kind: Optional[str] = None,
    style: Optional[str] = None,
    plan: Optional[dict[str, Any]] = None,
    audit: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    """Compute legacy document diagnostics from measured PDF metrics.

    Categories:
      1. academic_presentation
      2. typography_and_alignment
      3. page_utilization
      4. diagrams_and_charts
      5. numerical_accuracy
      6. technical_depth
      7. research_and_references
    """
    res = audit if audit is not None else audit_pdf_bytes(pdf_bytes, kind=kind, style=style, plan=plan, strict_fill=True)
    errs = list(res.get("errors") or [])
    warns = list(res.get("warnings") or [])
    body_metrics = [m for m in res.get("page_metrics") or [] if m.get("body")]
    final_body = max((m["page"] for m in body_metrics), default=-1)
    ordinary_body = [m for m in body_metrics if m["page"] != final_body] or body_metrics

    def _has_err(*needles: str) -> bool:
        return any(any(nd.lower() in e.lower() for nd in needles) for e in errs)

    def _has_warn(*needles: str) -> bool:
        return any(any(nd.lower() in w.lower() for nd in needles) for w in warns)

    # 1. Academic Presentation
    pres = 10.0
    if _has_err("contents", "footer", "page count", "list of figures", "list of tables"):
        pres -= 3.0
    if _has_err("caption"):
        pres -= 1.5

    # 2. Typography & Alignment
    typo = 10.0
    if _has_err("missing or unsupported glyph", "raw latex", "broken punctuation", "snake_case"):
        typo -= 3.0
    if _has_err("overlapping text", "outside the printable", "extends outside page", "collides with diagram frame"):
        typo -= 3.0

    # 3. Page Utilization (88-95% target on ordinary body pages; flag <85%)
    util = 10.0
    if ordinary_body:
        min_span = min(m["vertical_fill_pct"] for m in ordinary_body)
        avg_span = sum(m["vertical_fill_pct"] for m in ordinary_body) / len(ordinary_body)
        below_85 = [m["page"] for m in ordinary_body if m["vertical_fill_pct"] < 85.0]
        below_88 = [m["page"] for m in ordinary_body if m["vertical_fill_pct"] < 88.0]
        max_gap = max(m["largest_internal_gap_pt"] for m in ordinary_body)
        if _has_err("sparse body", "sparse or imbalanced"):
            util -= 3.0
        if below_85:
            util -= min(2.5, 0.7 * len(below_85))
        elif below_88 and avg_span < 88.0:
            util -= 0.5
        if max_gap > 65.0:
            util -= 0.5
    else:
        min_span, avg_span, below_85, max_gap = 0.0, 0.0, [], 0.0

    # 4. Diagrams & Charts
    diag = 10.0
    if _has_err("figure", "chart", "diagram", "er ", "bar ", "collides with diagram frame"):
        diag -= 3.0

    # 5. Numerical Accuracy
    num = 10.0
    if _has_err("arithmetic", "calculation", "disagrees", "incorrect tower", "invoice total", "storage", "transition"):
        num -= 3.5

    # 6. Technical Depth
    depth = 10.0
    if _has_err("duplicated sentence", "duplicate table", "near-duplicate", "placeholder", "unrelated"):
        depth -= 3.0
    if _has_warn("looks sparse"):
        depth -= 1.0

    # 7. Research & References
    refs_sc = 10.0
    if _has_err("reference", "citation"):
        refs_sc -= 3.0
    if _has_warn("never cited"):
        refs_sc -= 1.0

    scores = {
        "academic_presentation": round(max(0.0, pres), 1),
        "typography_and_alignment": round(max(0.0, typo), 1),
        "page_utilization": round(max(0.0, util), 1),
        "diagrams_and_charts": round(max(0.0, diag), 1),
        "numerical_accuracy": round(max(0.0, num), 1),
        "technical_depth": round(max(0.0, depth), 1),
        "research_and_references": round(max(0.0, refs_sc), 1),
    }
    return {
        "ok": res["ok"],
        "academicPass": None,
        "scope": "Automated document checks only. Independent academic review required.",
        "scores": scores,
        "average": round(sum(scores.values()) / len(scores), 2),
        "metrics": {
            "pages": res["pages"],
            "ordinary_body_min_span_pct": round(min_span, 2),
            "ordinary_body_avg_span_pct": round(avg_span, 2),
            "ordinary_body_below_85": below_85,
            "ordinary_body_max_gap_pt": round(max_gap, 1),
            "errors": len(errs),
            "warnings": len(warns),
        },
    }
