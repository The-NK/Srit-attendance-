"""The accumulated-failure duty model: k events at rate r * p, then a pause of length s.

The model is recognised from the arithmetic itself, so equivalent spellings of the same
relation (`1 - s / cycle`, `1 / (1 + s / up)`) are judged alike. Its expected values are
recomputed independently of the expression the plan wrote.
"""

import ast
import math
import operator
import re

_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
        ast.Pow: operator.pow}
_SECONDS = {"us": 1e-6, "ms": 1e-3, "millisecond": 1e-3, "milliseconds": 1e-3, "s": 1.0, "sec": 1.0,
            "second": 1.0, "seconds": 1.0, "min": 60.0, "minute": 60.0, "minutes": 60.0, "h": 3600.0,
            "hr": 3600.0, "hour": 3600.0, "hours": 3600.0, "day": 86400.0, "days": 86400.0, "d": 86400.0}
_FAIL = re.compile(r"\b(?:fail\w*|error\w*|fault\w*|loss|lost|drop\w*|timeout\w*|timed[ -]out|reject\w*|unsuccessful|"
                   r"miss\w*|defect\w*|outage|crash\w*|corrupt\w*|unavailab\w*)\b", re.I)
_GOOD = re.compile(r"\b(?:success\w*|succe\w*|surviv\w*|delivery|deliver\w*|pass\w*|reliab\w*)\b", re.I)
_SHARE = re.compile(r"\b(?:probabilit\w*|rate|ratio|fraction|share|proportion|percentage|likelihood|chance)\b|%", re.I)
_MASK = re.compile(r"\b(?:retr(?:y|ies|ied)|redundan\w*|replica\w*|parallel|failover|fallback|backup|hedg\w*|"
                   r"retransmi\w*)\b", re.I)
_QUALITY = re.compile(
    r"\b(?:availability|uptime|goodput|reliability|sli|slo|sla|service[ -]level|success(?:ful(?:ly)?)?|succeed\w*|"
    r"succe\w*|delivered|served|completed|fulfilled|delivery\s+(?:rate|ratio|fraction)|completion\s+(?:rate|ratio)|"
    r"(?:effective|useful|net|good)\s+throughput|throughput\s+(?:ratio|fraction|share))\b", re.I)
_NOT_LEVEL = re.compile(
    r"\b(?:unavailability|change|gain|improvement|increase|decrease|reduction|difference|drop|loss|lost|target|"
    r"required|minimum|cost|budget|unsuccessful|failed|failure|blocked|rejected|per\s+(?:request|attempt|call|try)|"
    r"per\s+(?:successful|completed|served|delivered)|"
    r"(?:while|when|during|within|given)\s+(?:the\s+)?(?:closed|up|open|operat\w*|active)|"
    r"water|nutrient|oxygen|nitrogen|solar|wind|fuel|land|drug|bio|spectrum|bandwidth|memory|energy|power|"
    r"data availability)\b", re.I)
_DUTY_LABEL = re.compile(r"\b(?:(?:fraction|share|proportion|percentage|ratio|percent)\s+of\s+(?:the\s+)?(?:time|cycle)|"
                         r"time\s+(?:fraction|share)|duty\s+(?:cycle|fraction|ratio))\b", re.I)


def _parse(expression):
    from .analysis_chain import evaluate_text
    try:
        return ast.parse(evaluate_text(str(expression)), mode="eval").body
    except (SyntaxError, ValueError, RecursionError):
        return None


def _eval(node, env):
    if isinstance(node, ast.Constant) and type(node.value) in (int, float):
        return float(node.value)
    if isinstance(node, ast.Name):
        return env[node.id]
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
        v = _eval(node.operand, env)
        return -v if isinstance(node.op, ast.USub) else v
    if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
        a, b = _eval(node.left, env), _eval(node.right, env)
        if isinstance(node.op, ast.Pow) and abs(b) > 64:
            raise ValueError
        v = _OPS[type(node.op)](a, b)
        if isinstance(v, complex):
            raise ValueError
        return v
    raise ValueError


def _names(node):
    return {n.id for n in ast.walk(node) if isinstance(n, ast.Name)}


def _close(a, b):
    return a is not None and b is not None and math.isclose(a, b, rel_tol=1e-7, abs_tol=1e-13)


def _rows(spec):
    """(inputs, steps) in solved form from either a specification or a solved chain."""
    if not isinstance(spec, dict) or spec.get("type", "chain") != "chain":
        return [], []
    inputs, steps = spec.get("inputs"), spec.get("steps")
    if isinstance(inputs, dict):
        inputs = [dict(v, symbol=k) for k, v in inputs.items() if isinstance(v, dict)]
    if not isinstance(inputs, list) or not isinstance(steps, list):
        return [], []
    inputs = [r for r in inputs if isinstance(r, dict) and isinstance(r.get("symbol"), str)
              and type(r.get("value")) in (int, float) and abs(r["value"]) < 1e308 and math.isfinite(r["value"])]
    return inputs, [s for s in steps if isinstance(s, dict) and isinstance(s.get("symbol"), str)]


def _kind(row):
    """(kind, factor to SI or to a plain fraction)."""
    unit = str(row.get("unit") or "1").strip().replace(" ", "")
    meaning = str(row.get("meaning") or "")
    if unit in _SECONDS:
        return "time", _SECONDS[unit]
    m = re.fullmatch(r"(?:1|[a-z]+)?/([a-z]+)", unit)
    if m and m[1] in _SECONDS:
        return "rate", 1 / _SECONDS[m[1]]
    if unit == "Hz":
        return "rate", 1.0
    if unit in ("%", "percent"):
        return "share", 0.01
    if unit in ("1", "dimensionless", "count", "requests", "events", "items", "calls", "failures", "attempts"):
        if (_FAIL.search(meaning) or _GOOD.search(meaning)) and _SHARE.search(meaning) and not re.search(
                r"threshold|limit|cutoff", meaning, re.I):
            return "share", 1.0
        return "count", 1.0
    return "", 1.0


class Model:
    def __init__(self, rows, steps, k, rate, share, good):
        self.rows = {r["symbol"]: r for r in rows}
        self.k, self.rate, self.share, self.good = k, rate, share, good
        self.sleep = None
        self.up = None
        self.steps = steps
        self.base = {s: r["value"] * _kind(r)[1] for s, r in self.rows.items()}

    def p(self, env=None):
        v = (env or self.base)[self.share]
        return 1 - v if self.good else v

    def run(self, env):
        env, out = dict(env), {}
        for sym, _, node in self.steps:
            try:
                out[sym] = env[sym] = _eval(node, env)
            except (KeyError, ValueError, TypeError, ArithmeticError):
                out[sym] = None
        return out

    def points(self):
        """The stated inputs, when usable, and two fixed probes that separate the candidate relations."""
        pts = []
        b = self.base
        if b[self.k] > 0 and b[self.rate] > 0 and 0 < self.p() <= 1 and (self.sleep is None or b[self.sleep] >= 0):
            pts.append(dict(b))
        for k, r, p, s in ((7.0, 130.0, 0.3, 2.9), (4.0, 55.0, 0.65, 1.7)):
            e = dict(b)
            e.update({self.k: k, self.rate: r, self.share: 1 - p if self.good else p})
            for sym, row in self.rows.items():
                if _kind(row)[0] == "time":
                    e[sym] = s * (1 + 0.37 * list(self.rows).index(sym))
            pts.append(e)
        return pts

    def expect(self, env):
        k, r, p = env[self.k], env[self.rate], self.p(env)
        up = k / (r * p)
        out = dict(up=up)
        if self.sleep is not None:
            cycle = up + env[self.sleep]
            duty = up / cycle
            out.update(cycle=cycle, duty=duty, success=(1 - p) * duty, down=1 - duty)
        return out

    def matches(self, sym, key, scale=lambda env: 1.0, points=None):
        for env in points or self.points():
            if not _close(self.run(env).get(sym), self.expect(env)[key] * scale(env)):
                return False
        return True


def find(spec):
    """The accumulated-failure model a chain computes, or None."""
    rows, raw = _rows(spec)
    kinds = {r["symbol"]: _kind(r)[0] for r in rows}
    counts = [s for s, k in kinds.items() if k == "count"]
    rates = [s for s, k in kinds.items() if k == "rate"]
    shares = [r for r in rows if kinds[r["symbol"]] == "share" and not _MASK.search(str(r.get("meaning")))
              and (_FAIL.search(str(r.get("meaning"))) or _GOOD.search(str(r.get("meaning"))))]
    if not (counts and rates and shares):
        return None
    steps = [(s["symbol"], str(s.get("label") or ""), _parse(s.get("expression"))) for s in raw]
    steps = [s for s in steps if s[2] is not None]
    deps = {}
    for sym, _, node in steps:
        deps[sym] = set().union(*[deps.get(n, {n}) for n in _names(node)]) if _names(node) else set()
    for sym, _, _ in steps:
        used = deps[sym]
        for row in shares:
            for k in counts:
                for rate in rates:
                    if used != {k, rate, row["symbol"]}:
                        continue
                    model = Model(rows, steps, k, rate, row["symbol"], not _FAIL.search(str(row.get("meaning"))))
                    if model.matches(sym, "up"):
                        model.up, model.deps = sym, deps
                        model.units = {s["symbol"]: str(s.get("unit") or "1") for s in raw}
                        _find_sleep(model)
                        return model
    return None


def _find_sleep(model):
    core = {model.k, model.rate, model.share}
    for sym, row in model.rows.items():
        if _kind(row)[0] != "time":
            continue
        model.sleep = sym
        if any(model.deps[s] == core | {sym} and (model.matches(s, "cycle") or model.matches(s, "duty"))
               for s, _, _ in model.steps):
            return
    model.sleep = None


def _discount(model):
    return model.share if model.good else f"(1 - {model.share})"


def _is_quality(label):
    return bool(_QUALITY.search(label)) and not _NOT_LEVEL.search(label) and not _DUTY_LABEL.search(label)


def quality_issue(model):
    if model is None or model.sleep is None:
        return ""
    core = {model.k, model.rate, model.share, model.sleep}
    row = model.rows[model.share]
    for sym, label, _ in model.steps:
        if model.deps[sym] != core or not _is_quality(label):
            continue
        kind = _kind(dict(unit=model.units.get(sym), meaning=""))[0]
        if kind in ("time", ""):
            continue
        if kind == "rate":
            scales = [lambda env: env[model.rate]]
        else:
            scales = [lambda env: 1.0, lambda env: 100.0]
        if any(model.matches(sym, "success", sc) for sc in scales):
            continue
        if model.p() == 0 and model.base[model.rate] > 0:
            continue
        stated = f"{row.get('meaning')} {model.share} = {row['value']:g}"
        if any(model.matches(sym, "duty", sc) for sc in scales):
            return (f"Analysis step {sym} is labelled '{label}', but it computes the share of time or "
                    f"traffic in the operating state and still counts the work that fails there ({stated}). "
                    f"Either multiply that share by {_discount(model)} or label the step as the fraction of time "
                    "or traffic in that state.")
        if kind == "rate" or not _is_ratio(model, sym):
            continue
        return (f"Analysis step {sym} is labelled '{label}', but its value differs from the share of offered work "
                f"that succeeds in this model: {_discount(model)} * {model.up} / ({model.up} + {model.sleep}) "
                f"({stated}). Use that relation, or label the step with the quantity it computes.")
    return ""


def _is_ratio(model, sym):
    node = next(n for s, _, n in model.steps if s == sym)
    return any(isinstance(n, (ast.Div, ast.Pow)) for n in ast.walk(node)) or isinstance(node, ast.Name)


_PROB = re.compile(r"\bprobabilit(?:y|ies)\b", re.I)
_NOT_PROB = re.compile(r"\b(?:odds|log\w*|density|ratio|factor|scale|weight|multiplier|exponent|coefficient|"
                       r"amplitude|inverse|reciprocal|per\s+unit|times|number|count|index|score|bits?|"
                       r"(?:change|difference|increase|decrease|reduction|gain|shift|delta)\s+(?:in|of|between)|"
                       r"sample\s+size|size|trials|samples|draws|simulations|iterations|states|"
                       r"probabilit(?:y|ies)\s+(?:distribution|density|matrix|matrices|table|mass|function|space|"
                       r"experiment|plot|paper)|(?:in|as)\s+(?:a\s+)?percent(?:age)?)\b", re.I)


_ABOUT_PROB = re.compile(
    r"\b(?:percent\w*|pct|basis\s+points?|bps|permille|probit|logit|elasticity|sensitivity|derivative|"
    r"gradient|parameter|exponent|probabilit(?:y|ies)\s+(?:sampl\w*|weight\w*|integral|model|difference|"
    r"change|shift|gap|bins?|levels?|states?|classes|outcomes|transform|plotting|paper|"
    r"forecast\s+horizon|horizon|window|period|of\s+\w+\s+(?:in|as)\s+\w*points?))\b|%", re.I)
_LEAD = re.compile(r"\b(?:of|for|per|to|in|with|under|over|from|at|on|by|used|given|between|across)\b", re.I)


def _is_probability(meaning):
    """Whether the input is itself a probability: 'service failure probability when closed'."""
    m = _PROB.search(meaning)
    if not m or _NOT_PROB.search(meaning) or _ABOUT_PROB.search(meaning):
        return False
    return not _LEAD.search(meaning[:m.start()]) and not re.match(
        r"\s+(?:over|across)\s+which|\s+applies", meaning[m.end():])


def input_issue(spec):
    """Probabilities outside their range and impossible inputs of the duty model."""
    rows, _ = _rows(spec)
    for r in rows:
        unit, meaning, v = str(r.get("unit") or "1").strip(), str(r.get("meaning") or ""), r["value"]
        top = 100 if unit in ("%", "percent") else 1 if unit in ("1", "dimensionless") else None
        if top and not 0 <= v <= top and _is_probability(meaning):
            return (f"Input {r['symbol']} ({meaning}) = {v:g} is not a valid probability; it must lie between "
                    f"0 and {top}.")
    model = find(spec)
    if model is None:
        return ""
    for sym, low, strict in ((model.share, 0, False), (model.rate, 0, False), (model.k, 0, True),
                             (model.sleep, 0, False)):
        if sym is None:
            continue
        v, r = model.base[sym], model.rows[sym]
        if v < low or (strict and v <= 0) or (sym == model.share and v > 1):
            return (f"Input {sym} ({r.get('meaning')}) = {r['value']:g} is outside the range this model allows: "
                    "shares lie between 0 and 1, rates and durations are not negative, and the event threshold "
                    "is positive.")
    return ""


def undefined_issue(spec, error):
    """A clearer account of a division by zero, or ''."""
    if not re.search(r"ZeroDivisionError|not a finite real number|division", str(error)):
        return ""
    model = find(spec)
    if model is not None:
        if model.base[model.rate] == 0:
            return (f"With {model.rate} = 0 there are no arrivals, so the time to reach {model.k} events and every "
                    "share of offered work are undefined. Use a positive arrival rate.")
        if model.p() == 0:
            return (f"With {model.share} = {model.rows[model.share]['value']:g} no failures occur, so the system "
                    f"never reaches {model.k} events and the cycle length is undefined (unbounded). Use a failure "
                    "share above zero for this model, or describe the never-tripping case in words.")
    return (f"{error}. A denominator is zero, so that quantity is undefined. Choose inputs in the model's valid "
            "range or leave the undefined quantity out.")


_OVERCLAIM = re.compile(
    r"\b(?:observed|measured|actual|real[ -]world|empirical)\s+(?:performance|availability|results?|behaviou?r|"
    r"success|throughput)\b|\bguarantee\w*\s+(?:sla|service|availability|uptime)\b|\b(?:general|contractual|"
    r"guaranteed)\s+(?:sla|service[ -]level)\b", re.I)
_OTHER_POLICY = re.compile(r"\b(?:sliding|rolling|tumbling|moving)[ -]window|\bconsecutive\s+(?:fail\w*|error\w*)|"
                           r"\b(?:fail\w*|error\w*)\s+in\s+a\s+row\b", re.I)
_NEGATED = re.compile(r"\b(?:not|no|never|without|rather\s+than|instead\s+of|unlike|ignor\w*|neither|nor|"
                      r"(?:differ|diverg|deviat|depart|distinct|separate|apart|away)\w*\s+from|"
                      r"as\s+opposed\s+to|exclud\w*)\b[^.;]*$",
                      re.I)
_DISCLAIMED = re.compile(r"(?:\s+(?!(?:and|but|while|so|because|when|if)\b)\w+){0,2}?\s+(?:(?:is|are|was|were|need|do|does|will)\s+not|isn't|aren't|needn't|"
                         r"(?:is|are|lies?|falls?|remains?)\s+(?:outside|beyond|out\s+of|ignored|excluded|omitted|"
                         r"neglected))\b", re.I)


def _claims(pattern, text):
    return any(not _NEGATED.search(text[:m.start()]) and not _DISCLAIMED.match(text, m.end())
               for m in pattern.finditer(text))


def claim_issue(spec):
    model = find(spec)
    if model is None:
        return ""
    text = str(spec.get("assumptions") or "")
    labels = " ; ".join(label for _, label, _ in model.steps)
    if _claims(_OVERCLAIM, text) or _claims(_OVERCLAIM, labels):
        return ("The analysis computes illustrative expectations of a simplified model. Do not describe them as "
                "observed performance or a guaranteed service level.")
    if model.p() < 1 and (_claims(_OTHER_POLICY, text) or _claims(_OTHER_POLICY, labels)):
        return (f"Step {model.up} = {model.k} / ({model.rate} * {model.share}) is the mean time to accumulate "
                f"{model.k} failures with no expiry. A sliding window or a run of consecutive failures needs a "
                "different expected time. Describe this as an accumulated-failure model or derive the correct one.")
    return ""


def issue(result):
    if not isinstance(result, dict) or result.get("type") != "chain":
        return ""
    return input_issue(result) or quality_issue(find(result)) or claim_issue(result)


_CONDITIONS = (
    (r"(?:constant|fixed|steady|uniform)\s+(?:\w+\s+)?(?:arrival|request|traffic|offered)?\s*rate|"
     r"(?:arrival|request)\s+rate\s+is\s+(?:constant|fixed)", "constant arrival rate"),
    (r"accumulat\w*|cumulat\w*", "failures accumulate until the threshold"),
    (r"reset\w*|clear\w*", "the count resets on recovery"),
    (r"\bno\s+(?:\w+\s+){0,2}(?:served|service|serviced|processed|admitted)|(?:all|every)\s+\w+\s+(?:is\s+|are\s+)?"
     r"(?:blocked|rejected)", "no requests are served while paused"),
    (r"negligible|ignor\w*|instant\w*|zero\s+(?:probe|recovery)", "recovery overhead is negligible"),
)
_SCOPE = "Results are illustrative expectations for this model only."


def with_conditions(spec, result, limit=420):
    """The specification with the conditions of the duty model stated in its assumptions."""
    model = find(result)
    if model is None or not isinstance(spec.get("assumptions"), str):
        return spec
    text = " ".join(spec["assumptions"].split())
    wanted = _CONDITIONS if model.sleep else _CONDITIONS[:2]
    missing = [phrase for pattern, phrase in wanted if not re.search(pattern, text, re.I)]
    scoped = bool(re.search(r"illustrative|expectation", text, re.I))
    if not missing and scoped:
        return spec
    added = ("Model conditions: " + ", ".join(missing) + "." if missing else "") + ("" if scoped else " " + _SCOPE)
    added = added.strip()
    kept = []
    for sentence in re.split(r"(?<=[.;])\s+", text):
        if len(" ".join(kept + [sentence, added])) > limit - 1:
            break
        kept.append(sentence)
    head = " ".join(kept)
    if head and head[-1] not in ".;":
        head += "."
    return dict(spec, assumptions=(head + " " + added).strip())
