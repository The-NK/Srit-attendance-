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
from pathlib import Path
from typing import Any, Iterable, Optional

# -----------------------------------------------------------------------------
# Glyph handling (characters absent from bundled Liberation Serif / Sans TTFs)
# -----------------------------------------------------------------------------
GLYPH_MAP = str.maketrans(
    {
        "ᵢ": "i", "ⱼ": "j", "ₖ": "k", "ₙ": "n", "ₘ": "m", "ₓ": "x", "ₐ": "a", "ₑ": "e", "ₒ": "o",
        "ᵣ": "r", "ₜ": "t", "ᵤ": "u", "ᵥ": "v",
        "₀": "0", "₁": "1", "₂": "2", "₃": "3", "₄": "4", "₅": "5", "₆": "6", "₇": "7", "₈": "8", "₉": "9",
        "⁰": "0", "⁺": "+", "⁻": "-", "⁼": "=", "⁽": "(", "⁾": ")",
        "∑": "Σ", "∏": "Π", "∙": "·", "⋅": "·", "∗": "*", "→": "->", "←": "<-", "⇒": "=>", "≈": "~",
        "≪": "<<", "≫": ">>", "∇": "grad ", "℃": "°C", "ℝ": "R", "∠": "angle ", "⊥": "perp ",
        "∥": "||", "∴": "so ", "∵": "since ", "∧": " and ", "∨": " or ", "⊕": "(+)", "⊗": "(x)",
        "‐": "-", "‑": "-", "‒": "-", "―": "—", "\u00a0": " ", "\u2009": " ", "\u202f": " ", "\u200b": "",
    }
)

_SUPERSCRIPT_RUN = re.compile(r"[⁺⁻]?[⁰¹²³⁴⁵⁶⁷⁸⁹]+|[⁺⁻]")
_SUP_DIGITS = str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹", "0123456789")

# Leading backslash is REQUIRED so ordinary English words ("begin", "example",
# "usage", "one", "sometimes", "within", "domain") are never corrupted.
_BACKSLASH_TOKENS: tuple[tuple[str, str], ...] = (
    (r"gamma", "γ"), (r"alpha", "α"), (r"beta", "β"), (r"theta", "θ"), (r"lambda", "λ"),
    (r"varepsilon", "ε"), (r"epsilon", "ε"), (r"sigma", "σ"), (r"delta", "δ"), (r"Delta", "Δ"),
    (r"omega", "ω"), (r"Omega", "Ω"), (r"mu", "μ"), (r"pi", "π"),
    (r"times", "×"), (r"cdot", "·"), (r"div", "÷"), (r"pm", "±"), (r"infty", "∞"),
    (r"leq?", "≤"), (r"geq?", "≥"), (r"neq?", "≠"), (r"approx", "~"),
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


def normalize_math_and_prose(
    text: Any,
    *,
    kind: Optional[str] = None,
    strip_abstract_cits: bool = False,
    equation: bool = False,
) -> str:
    """Normalize raw LaTeX tokens, missing Liberation glyphs, citation style, and punctuation."""
    s = str(text if text is not None else "")
    # 1. Convert LaTeX constructs & missing Liberation glyphs (∈, ∉, ^*, s_t)
    s = re.sub(r"\\?sum_\{([^}]+)\}", r"Σ(\1)", s)
    s = re.sub(r"\\?prod_\{([^}]+)\}", r"Π(\1)", s)
    s = re.sub(r"\\?max_\{([^}]+)\}", r"max(\1)", s)
    s = re.sub(r"\\?min_\{([^}]+)\}", r"min(\1)", s)
    s = re.sub(r"\\?int_\{([^}]+)\}\^\{([^}]+)\}", r"∫(\1 to \2)", s)
    s = re.sub(r"\\?frac\{([^{}]+)\}\{([^{}]+)\}", r"(\1/\2)", s)
    s = re.sub(r"\\?sqrt\{([^{}]+)\}", r"√(\1)", s)
    s = re.sub(r"\\(?:text|mathrm|mathbf|mathit)\{([^{}]+)\}", r"\1", s)
    for name, rep in _BACKSLASH_TOKENS:
        s = re.sub(r"\\" + name + r"(?![A-Za-z])", rep, s)
    s = re.sub(r"\\sum(?![A-Za-z])", "Σ", s)
    s = re.sub(r"\\prod(?![A-Za-z])", "Π", s)
    s = re.sub(r"\\(?:rightarrow|to)(?![A-Za-z])", "->", s)
    s = re.sub(r"\\leftarrow(?![A-Za-z])", "<-", s)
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
        s = re.sub(r"(?<![A-Za-z0-9])([A-Za-zα-ωΑ-Ω])_([A-Za-z][A-Za-z0-9]{0,6})\b", r"\1(\2)", s)
        s = re.sub(
            r"\b([A-Za-z]{2,})_([A-Za-z0-9]+)\b",
            lambda m: f"{m.group(1)}({m.group(2)})" if len(m.group(1)) <= 3 and len(m.group(2)) <= 3 else f"{m.group(1)} {m.group(2)}",
            s,
        )
    s = _SUPERSCRIPT_RUN.sub(_superscripts, s)
    s = s.translate(GLYPH_MAP)

    # 2. Merge adjacent citations; strip inline citations from Abstract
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
            s = re.sub(r"\bThis paper\b", "This " + label, s)
            s = re.sub(r"\bthis paper\b", "this " + label, s)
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
    last_raw = re.sub(r"[^A-Za-z0-9-]+", "", _last_token(s))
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
        last_raw = re.sub(r"[^A-Za-z0-9-]+", "", words[-1])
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
# Exact worked arithmetic verification
# -----------------------------------------------------------------------------
class _Skip(Exception):
    pass


_RHS_RE = re.compile(r"(?:=|≈|~)\s*(?P<rhs>[+\-−]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?)(?P<tail>\s*[%°]?)")
_OPS = "+-−×*/÷^"
_SAFE_FUNCS = {"sin", "cos", "tan", "sqrt", "ln", "log10", "exp", "deg"}


def _to_py(expr: str) -> str:
    e = expr.replace("×", "*").replace("÷", "/").replace("−", "-").replace("–", "-").replace("^", "**")
    e = re.sub(r"(?<=\d),(?=\d{3}\b)", "", e)
    e = re.sub(r"(\d+(?:\.\d+)?)\s*°", r"deg(\1)", e)
    e = e.replace("π", "pi")
    e = re.sub(r"\b(sin|cos|tan|sqrt|ln|log10|exp)\s+(?=[\d(])(deg\([^)]*\)|[\d.]+|\([^)]*\))", r"\1(\2)", e)
    return e


def _eval_node(node: ast.AST) -> float:
    if isinstance(node, ast.Expression):
        return _eval_node(node.body)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
        return float(node.value)
    if isinstance(node, ast.Name) and node.id == "pi":
        return math.pi
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
        v = _eval_node(node.operand)
        return v if isinstance(node.op, ast.UAdd) else -v
    if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Sub, ast.Mult, ast.Div, ast.Pow)):
        a, b = _eval_node(node.left), _eval_node(node.right)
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
        v = _eval_node(arg)
        if name == "deg":
            return math.radians(v)
        if name in ("sin", "cos", "tan"):
            src = ast.dump(arg)
            if "deg" not in src and "pi" not in src:
                raise _Skip()
            return getattr(math, name)(v)
        if name == "sqrt":
            return math.sqrt(v)
        if name == "ln":
            return math.log(v)
        if name == "log10":
            return math.log10(v)
        return math.exp(v)
    raise _Skip()


def evaluate_numeric_expression(expr: str) -> Optional[float]:
    """Safely evaluate a purely numeric expression via AST (digits, operators, pi, degree-marked trig)."""
    try:
        val = _eval_node(ast.parse(_to_py(expr).strip(), mode="eval"))
    except (_Skip, SyntaxError, ValueError, ZeroDivisionError, OverflowError, RecursionError, TypeError):
        return None
    return float(val) if math.isfinite(val) else None


_LHS_START = re.compile(r"(?:\d|\(|π|sin\b|cos\b|tan\b|sqrt\b|ln\b|log10\b|exp\b)")
_LHS_CHARS = re.compile(r"[0-9.,+\-−–×*/÷^()°π\sA-Za-z]+$")


def _candidate_lhs(before: str) -> Optional[tuple[str, float]]:
    tail = before[-90:]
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
        cand = seg[start:].strip()
        if not re.search(r"[+\-−×*/÷^]|sin|cos|tan|sqrt|ln|log10|exp", cand):
            continue
        val = evaluate_numeric_expression(cand)
        if val is not None:
            return cand, val
    return None


def check_inline_arithmetic(text: Any) -> list[str]:
    """Find explicit numeric equations like '8.40 - 2.10 + 0.95 × 12.50 = 18.175' and return mismatches.

    The stated value must match the exact evaluation rounded to the stated number of decimal places."""
    s = " ".join(str(text or "").split())
    errors: list[str] = []
    for m in _RHS_RE.finditer(s):
        after = s[m.end(): m.end() + 6]
        if re.match(r"\s*[+\-−×*/÷^]\s*[\d(π]", after) or re.match(r"\s*\^", after):
            continue
        found = _candidate_lhs(s[: m.start()])
        if not found:
            continue
        lhs, calc = found
        rhs_s = m.group("rhs")
        stated = float(rhs_s.replace(",", "").replace("−", "-"))
        decimals = len(rhs_s.split(".")[1]) if "." in rhs_s else 0
        if abs(calc - stated) > 0.5 * 10 ** (-decimals) * (1 + 1e-9) + 1e-12:
            errors.append(f'Arithmetic mismatch: "{lhs.strip()} = {rhs_s}" (exact value is {calc:.{max(decimals, 3) + 1}g}).')
    return errors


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
            elif k == "blocks":
                new[k] = [[_lab(b[0])] + [_lab(b[1]) if len(b) > 1 and str(b[1]).strip() else ""] for b in v]
            elif isinstance(v, list):
                new[k] = [_lab(x) if isinstance(x, str) else x for x in v]
            else:
                new[k] = v
        payload = new
    return ("fig", key, cap, payload)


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
                rows = [[check_clean(c, kind=kind) for c in row] for row in blk[1]]
                for ridx, row in enumerate(rows):
                    for cell in row:
                        check_complete_phrase(cell, "table header" if ridx == 0 else "table cell")
                title = check_clean(blk[3] if len(blk) > 3 else " / ".join(rows[0]), kind=kind)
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
            seen_row_sigs.add(tuple(tuple(str(c).strip().casefold() for c in r) for r in blk[1][1:]))

    new_body: list[Any] = []
    for name, chapter, blocks in plan.get("body", []):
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
            elif btype == "h":
                head = check_clean(blk[1], kind=kind)
                check_complete_phrase(head, "section heading")
                out_blocks.append(("h", head))
            elif btype == "table":
                rows = [[check_clean(c, kind=kind) for c in row] for row in blk[1]]
                for ridx, row in enumerate(rows):
                    for cell in row:
                        check_complete_phrase(cell, "table header" if ridx == 0 else "table cell")
                title = check_clean(blk[3] if len(blk) > 3 else " / ".join(rows[0]), kind=kind)
                check_complete_phrase(title, "table title")
                key = title.strip().casefold()
                row_sig = tuple(tuple(str(c).strip().casefold() for c in r) for r in rows[1:])
                if key in seen_tables or (row_sig and row_sig in seen_row_sigs):
                    raise ValueError(f'Duplicate table "{title}" detected across pages.')
                seen_tables.add(key)
                if row_sig:
                    seen_row_sigs.add(row_sig)
                out_blocks.append(("table", rows, blk[2] if len(blk) > 2 else None, title))
            elif btype == "fig":
                out_blocks.append(_polish_fig(blk, kind))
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
        if any(len(r) > 260 for r in plan["refs"]):
            raise ValueError("A reference exceeds the printable width and would be cut off.")

    if arith:
        raise ValueError("Worked calculation error detected: " + arith[0])
    errs, warns = check_consistency(plan)
    if errs:
        raise ValueError("Cross-page consistency error: " + errs[0])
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


def default_body_pages(kind: Optional[str], total: int, photo_pages: int = 0) -> list[int]:
    """1-based page numbers that must meet the genuine fill target (front matter & sign-off excluded)."""
    if kind == "mini":
        index_page = 7 if total == 12 else 8
        return [6] + list(range(index_page + 1, total + 1))
    if kind == "caseStudy":
        return list(range(2, total))
    if kind == "seminar":
        return list(range(2, max(2, total - photo_pages)))
    return []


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
                    text = tp.get_text_range() or ""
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


def _fill_ratios(pdf_bytes: bytes, pages_wanted: list[int]) -> dict[int, float]:
    """Measure genuine occupied vertical fraction of the usable content area (top margin to y=774pt)."""
    import pypdfium2 as pdfium

    out: dict[int, float] = {}
    doc = pdfium.PdfDocument(pdf_bytes)
    try:
        for pno in pages_wanted:
            if not 1 <= pno <= len(doc):
                continue
            page = doc[pno - 1]
            bmp = page.render(scale=1.0)
            try:
                pil = bmp.to_pil().convert("L")
                w_im, h_im = pil.size
                px = pil.load()
                x0, x1 = int(w_im * 0.09), int(w_im * 0.91)
                scale = h_im / 841.89
                scan_top = int(CONTENT_TOP_PT * scale)
                scan_bot = min(h_im - 1, int(778 * scale))
                first = None
                for y in range(scan_top, scan_bot):
                    if any(px[x, y] < 235 for x in range(x0, x1, 2)):
                        first = y
                        break
                last = scan_top
                for y in range(scan_bot, scan_top, -1):
                    if any(px[x, y] < 235 for x in range(x0, x1, 2)):
                        last = y
                        break
                if first is None or last <= first:
                    out[pno] = 0.0
                else:
                    usable_top = min(first, int(86 * scale))
                    span = max(1.0, CONTENT_BOTTOM_PT * scale - usable_top)
                    out[pno] = max(0.0, min(1.0, (last - first) / span))
            finally:
                bmp.close()
                page.close()
    finally:
        doc.close()
    return out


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


def _audit_references(pages: list[dict[str, Any]], kind: Optional[str], errors: list[str], warnings: list[str]) -> None:
    refs: list[tuple[int, str]] = []
    cited_text: list[str] = []
    for i, pg in enumerate(pages):
        before, page_refs = _split_references(pg, kind)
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
        body = re.sub(r"\s*https?://\S+", "", cit).strip()
        problem = phrase_problem(body, "reference")
        if problem:
            errors.append(f"Reference [{num}]: {problem}")
        if re.search(r"verify edition|course textbook|placeholder", body, re.I):
            errors.append(f"Reference [{num}] is placeholder text.")
    cited: set[int] = set()
    for chunk in cited_text:
        for grp in re.findall(r"\[(\d+(?:\s*,\s*\d+)*)\]", chunk):
            for n_ in re.findall(r"\d+", grp):
                cited.add(int(n_))
    over = sorted(c for c in cited if c > len(refs))
    if over:
        errors.append(f"Citation(s) {over} have no matching reference (list ends at [{len(refs)}]).")
    uncited = sorted(set(nums) - cited)
    if uncited and kind == "mini":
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


def _audit_captions(pages: list[dict[str, Any]], errors: list[str]) -> None:
    for i, pg in enumerate(pages, 1):
        lines = sorted((r for r in pg["rects"] if r[4]), key=lambda r: (-round(r[3]), r[0]))
        for idx, (l, b, r, t, txt) in enumerate(lines):
            m = re.match(r"^(Figure|Table)\s+\d+\.\s+\S", txt)
            if not m:
                continue
            full, bottom = txt, b
            for nl, nb, nr, nt, ntxt in lines[idx + 1: idx + 4]:
                if 0 <= bottom - nt <= 5.0 and not re.match(r"^(Figure|Table)\s+\d+\.", ntxt):
                    full += " " + ntxt
                    bottom = nb
                else:
                    break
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


def audit_pdf_bytes(
    pdf_bytes: bytes,
    expected_pages: Optional[int] = None,
    *,
    kind: Optional[str] = None,
    body_pages: Optional[list[int]] = None,
    photo_pages: Optional[int] = None,
    min_fill: float = MIN_FILL,
) -> dict[str, Any]:
    """Post-render programmatic audit of final PDF bytes.

    Returns `{ok, pages, errors, warnings, fill, words, bodyPages}` where `fill` maps each
    applicable 1-based body page to its genuine vertical content coverage percentage (0..100).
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
            body_pages = default_body_pages(detected_kind, n, p_pages)
        fill = _fill_ratios(pdf_bytes, body_pages) if body_pages else {}

    if expected_pages is not None and n != expected_pages:
        errors.append(f"Page count mismatch: expected {expected_pages}, got {n}.")

    words: dict[int, int] = {}
    for idx, pg in enumerate(pages, 1):
        txt = re.sub(r"https?://\S+|\S+@\S+", "", _norm_ws(pg["text"]))
        words[idx] = len(txt.split())
        for label, pat in _RAW_PATTERNS:
            m = pat.search(txt)
            if m:
                errors.append(f'Page {idx} contains {label}: "{txt[max(0, m.start() - 20): m.end() + 20]}".')
        for msg in check_inline_arithmetic(txt):
            errors.append(f"Page {idx}: {msg}")

    _audit_glyphs(pages, errors)
    _audit_geometry(pages, errors)
    _audit_captions(pages, errors)
    _audit_footers(pages, detected_kind, errors)
    _audit_references(pages, detected_kind, errors, warnings)
    _audit_duplicates(pages, detected_kind, errors)
    if detected_kind == "mini":
        _audit_contents(pages, errors, warnings)

    for pno, ratio in sorted(fill.items()):
        if ratio < min_fill:
            errors.append(f"Page {pno} content fill is {ratio * 100:.1f}% (minimum {min_fill * 100:.0f}%).")
        if words.get(pno, 0) < 110 and (detected_kind != "mini" or pno > 8):
            warnings.append(f"Page {pno} looks sparse ({words[pno]} words).")

    return {
        "ok": not errors,
        "pages": n,
        "errors": errors,
        "warnings": warnings,
        "fill": {p: round(v * 100, 1) for p, v in fill.items()},
        "words": words,
        "bodyPages": list(body_pages or []),
    }
