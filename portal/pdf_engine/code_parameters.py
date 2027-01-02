"""Bind constants and loop bounds of a code example to inputs of the verified analysis.

A numerical contradiction needs evidence that both sides describe the same parameter: the
same symbol, or a shared subject with a compatible role and unit. A shared word somewhere in
the program is not enough. Weaker associations are returned as `ambiguous` for review.
"""

import ast
import math
import re

_STOP = {"the", "and", "for", "with", "from", "that", "this", "into", "per", "each", "when", "while", "before",
         "after", "during", "until", "over", "under", "number", "num", "count", "cnt", "total", "value", "val",
         "amount", "quantity", "param", "parameter", "const", "constant", "default", "config", "cfg", "given",
         "assumed", "used", "using", "one", "all", "any", "get", "set", "run", "make", "calc", "compute"}
# Words that say what kind of quantity a name holds, never which quantity.
_ROLES = {
    "duration": {"duration", "time", "timeout", "delay", "interval", "period", "wait", "elapsed", "latency",
                 "cooldown", "sec", "second", "ms", "msec", "millis", "millisecond", "minute", "hour", "hrs"},
    "threshold": {"threshold", "thresh", "limit", "lim", "max", "maximum", "min", "minimum", "cap", "cutoff",
                  "bound", "trip"},
    "size": {"size", "len", "length", "maxlen", "capacity", "window", "win", "width", "depth", "slots"},
    "rate": {"rate", "rps", "qps", "throughput", "freq", "frequency", "speed"},
    "share": {"prob", "probability", "ratio", "fraction", "frac", "share", "pct", "percent", "percentage",
              "likelihood"},
}
_ROLE_OF = {w: r for r, ws in _ROLES.items() for w in ws}
_GENERIC = {"state", "status", "mode", "data", "item", "result", "res", "out", "output", "input", "test", "case",
            "step", "index", "idx", "key", "ctx", "context", "function", "func", "call", "check", "event",
            "system", "service", "node", "list", "array", "open", "close", "closed", "start", "end", "next",
            "current", "cur", "new", "old", "original", "base", "initial", "init", "level", "sample", "trial",
            "example", "demo", "loop", "iter", "iteration", "round", "repeat", "times", "element", "entry"}
_ALIAS = {"err": "fail", "error": "fail", "failure": "fail", "failed": "fail", "failing": "fail",
          "fault": "fail", "fails": "fail", "errs": "fail", "retries": "retry", "retrie": "retry",
          "req": "request", "reqs": "request", "pkt": "packet", "conn": "connection", "conns": "connection",
          "msg": "message", "msgs": "message", "hashes": "hash", "hashing": "hash", "hasher": "hash",
          "sleeping": "sleep", "attempts": "attempt"}
_TIME = {"ms": 0.001, "msec": 0.001, "millis": 0.001, "millisecond": 0.001, "milliseconds": 0.001,
         "s": 1.0, "sec": 1.0, "secs": 1.0, "second": 1.0, "seconds": 1.0,
         "min": 60.0, "mins": 60.0, "minute": 60.0, "minutes": 60.0,
         "h": 3600.0, "hr": 3600.0, "hrs": 3600.0, "hour": 3600.0, "hours": 3600.0,
         "d": 86400.0, "day": 86400.0, "days": 86400.0}
_COUNT_UNITS = {"", "1", "count", "counts", "dimensionless", "unitless", "items", "requests", "calls", "nodes",
                "vertices", "edges", "operations", "ops", "steps", "events", "packets", "samples", "users",
                "servers", "bits", "bit", "bytes", "byte", "connections", "attempts", "failures", "messages"}


def _raw(text):
    text = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", str(text))
    text = re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1 \2", text)
    return re.findall(r"[a-z]+", text.casefold())


def _norm(w):
    if w in _ALIAS:
        return _ALIAS[w]
    if w in _ROLE_OF or w in _STOP:
        return w
    if len(w) > 4 and w.endswith("ies"):
        w = w[:-3] + "y"
    elif len(w) > 4 and re.search(r"(?:sh|ch|x|ss)es$", w):
        w = w[:-2]
    elif len(w) > 3 and w.endswith("s") and not w.endswith(("ss", "us", "is")):
        w = w[:-1]
    return _ALIAS.get(w, w)


def _words(text):
    return [_norm(w) for w in _raw(text)]


def _subject(words):
    return {w for w in words if len(w) >= 3 and w not in _STOP and w not in _ROLE_OF and w not in _GENERIC}


def _roles(words):
    roles = {_ROLE_OF[w] for w in words if w in _ROLE_OF}
    if not roles and {"count", "cnt", "num", "number"} & set(words):
        roles = {"count"}
    return roles


def _head(meaning):
    """The noun phrase naming the quantity, without the clause that qualifies it."""
    text = re.sub(r"\(.*?\)", " ", str(meaning))
    return re.split(r"\s(?:in|when|while|to|before|after|during|until|for|with|at|under|between|per)\s|[,;:]",
                    " " + text.strip() + " ", maxsplit=1)[0].strip() or text


class Param:
    def __init__(self, row):
        self.symbol = str(row.get("symbol") or "")
        self.value = row.get("value")
        self.unit = str(row.get("unit") or "").strip()
        self.meaning = str(row.get("meaning") or self.symbol)
        head = _words(_head(self.meaning))
        self.subject = _subject(head) or _subject(_words(self.symbol))
        self.roles = _roles(head)
        unit = self.unit.casefold()
        self.seconds = _TIME.get(unit)
        if self.seconds:
            self.kind = "duration"
        elif unit in ("%", "percent"):
            self.kind = "share"
        elif re.match(r"^(?:1|[a-z]+)?\s*/\s*(?:s|sec|second|min|minute|h|hour)$", unit):
            self.kind = "rate"
        elif unit in _COUNT_UNITS:
            numeric = isinstance(self.value, (int, float))
            if numeric and not float(self.value).is_integer() or ("share" in self.roles) or (
                    "rate" in self.roles and numeric and 0 < self.value < 1):
                self.kind = "share"
            elif "duration" in self.roles:
                self.kind = "duration"
            else:
                self.kind = "count"
        else:
            self.kind = "physical"
        if self.kind in ("duration", "rate", "share"):
            self.roles = {self.kind} | (self.roles & {"threshold", "size"} if self.kind == "duration" else set())

    def accepts(self, roles):
        """Whether a name with these role words can hold this quantity."""
        if roles == {"count"}:
            return self.kind == "count"
        if not roles:
            return True
        if self.kind == "count":
            if roles & {"duration", "rate", "share"}:
                return False
            mine = self.roles & {"threshold", "size"}
            return not mine or bool(mine & roles)
        if self.kind == "duration":
            return "duration" in roles or (not roles & {"rate", "share", "threshold"} and "size" in self.roles)
        if self.kind == "share":
            return bool(roles & {"share", "rate"}) and not roles & {"duration", "size"}
        if self.kind == "rate":
            return "rate" in roles
        return not roles & {"duration", "rate", "share"} or bool(roles & self.roles)

    def same(self, value, name=""):
        if math.isclose(value, self.value, rel_tol=1e-9, abs_tol=1e-12):
            return True
        words = _raw(name)
        if self.seconds and words and words[-1] in _TIME and words[-1] not in ("min",):
            return math.isclose(value * _TIME[words[-1]], self.value * self.seconds, rel_tol=1e-9)
        if self.kind == "share":
            if self.unit.casefold() in ("%", "percent"):
                return math.isclose(value * 100, self.value, rel_tol=1e-9)
            if {"pct", "percent", "percentage"} & set(words):
                return math.isclose(value / 100, self.value, rel_tol=1e-9)
        return False


def _number(node):
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
        v = _number(node.operand)
        return None if v is None else -v
    if isinstance(node, ast.Constant) and type(node.value) in (int, float):
        return node.value
    return None


def _target(node):
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Subscript) and isinstance(node.slice, ast.Constant) and isinstance(node.slice.value, str):
        return node.slice.value
    if isinstance(node, ast.Attribute):
        return node.attr
    return None


def _scope_nodes(scope):
    """Nodes of one scope, without the bodies of nested functions."""
    stack = list(ast.iter_child_nodes(scope))
    while stack:
        n = stack.pop()
        yield n
        if not isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            stack.extend(ast.iter_child_nodes(n))


def _bindings(tree):
    """(scope, name, value, exact) for constants, aliases and default arguments."""
    out = []
    scopes = [tree] + [n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
    mutated = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.AugAssign) and _target(n.target):
            mutated.add(_target(n.target))
        if isinstance(n, ast.Assign) and len(n.targets) == 1 and _number(n.value) is None \
                and not isinstance(n.value, ast.Name) and _target(n.targets[0]):
            mutated.add(_target(n.targets[0]))
    outer = {}
    for scope in scopes:
        local = dict(outer)
        seen = {}
        found = []
        if scope is not tree:
            args = scope.args.args + scope.args.kwonlyargs
            pos = scope.args.args[len(scope.args.args) - len(scope.args.defaults):]
            for a, d in list(zip(pos, scope.args.defaults)) + list(zip(scope.args.kwonlyargs, scope.args.kw_defaults)):
                if d is not None and _number(d) is not None:
                    found.append((a.arg, _number(d), True))
            for a in args:
                local.pop(a.arg, None)
        for n in sorted((n for n in _scope_nodes(scope)), key=lambda n: (getattr(n, "lineno", 0),
                                                                           getattr(n, "col_offset", 0))):
            if isinstance(n, ast.Dict):
                for k, v in zip(n.keys, n.values):
                    if isinstance(k, ast.Constant) and isinstance(k.value, str) and _number(v) is not None \
                            and k.value not in mutated and _roles(_words(k.value)):
                        found.append((k.value, _number(v), True))
            if not isinstance(n, (ast.Assign, ast.AnnAssign)) or n.value is None:
                continue
            targets = n.targets if isinstance(n, ast.Assign) else [n.target]
            for t in targets:
                name = _target(t)
                if not name:
                    continue
                v = _number(n.value)
                if v is None and isinstance(n.value, ast.Name) and n.value.id in local:
                    v = local[n.value.id]
                if v is None:
                    continue
                if isinstance(t, ast.Subscript) and not _roles(_words(name)):
                    continue
                seen.setdefault(name, []).append(v)
                local[name] = v
        for name, vals in seen.items():
            if name in mutated or len(set(vals)) > 1:
                continue  # A running variable is not a configured parameter.
            found.append((name, vals[0], True))
        if scope is tree:
            outer = dict(local)
        out += [(scope, name, v, exact) for name, v, exact in found]
    return out


def _names_in(node):
    for n in ast.walk(node):
        if isinstance(n, ast.Name):
            yield n.id
        elif isinstance(n, ast.Attribute):
            yield n.attr
        elif isinstance(n, ast.keyword) and n.arg:
            yield n.arg
        elif isinstance(n, ast.Constant) and isinstance(n.value, str) and re.fullmatch(r"[A-Za-z_]+", n.value):
            yield n.value


def _uses(node, var):
    return any(isinstance(n, ast.Name) and n.id == var for n in ast.walk(node))


def _range_count(node, consts):
    if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "range"):
        return None, None
    vals, named = [], None
    for a in node.args:
        v = _number(a)
        if v is None and isinstance(a, ast.Name) and a.id in consts:
            v, named = consts[a.id], a.id
        if v is None or not float(v).is_integer():
            return None, None
        vals.append(int(v))
    try:
        return (len(range(*vals)), named) if vals else (None, None)
    except (ValueError, OverflowError):
        return None, None


def _own(node):
    """Nodes of a loop body outside the loops nested in it."""
    if isinstance(node, ast.For):
        yield from ast.walk(node.iter)
        return
    yield node
    for c in ast.iter_child_nodes(node):
        yield from _own(c)


def _loops(tree):
    """Each counted loop with the names that show what it counts."""
    consts = {name: v for _, name, v, _ in _bindings(tree)}
    parent = {c: p for p in ast.walk(tree) for c in ast.iter_child_nodes(p)}
    out = []
    for n in ast.walk(tree):
        if isinstance(n, ast.For):
            gens = [(n.target, n.iter, n.body)]
        elif isinstance(n, (ast.ListComp, ast.SetComp, ast.GeneratorExp, ast.DictComp)):
            elt = [n.key, n.value] if isinstance(n, ast.DictComp) else [n.elt]
            gens = []
            for i, g in enumerate(n.generators):
                inner = [x.iter for x in n.generators[i + 1:]] + list(g.ifs)
                gens.append((g.target, g.iter, elt + inner))
        else:
            continue
        chain, p = [], parent.get(n)
        while p is not None:
            chain.append(p)
            p = parent.get(p)
        in_test = any(isinstance(c, ast.Assert) for c in chain)
        holder = next((c for c in chain if isinstance(c, ast.Assign)), None)
        for target, it, body in gens:
            count, named = _range_count(it, consts)
            if count is None:
                continue
            var = target.id if isinstance(target, ast.Name) else ""
            indexed = bool(var) and any(_uses(b, var) for b in body)
            # Names of the operations the index drives, or that the loop repeats.
            driven = set()
            for b in body:
                for c in _own(b):
                    if isinstance(c, ast.Call) and (not indexed or any(_uses(a, var) for a in c.args)):
                        f = _target(c.func)
                        if f:
                            driven |= _subject(_words(f))
                    if indexed and isinstance(c, ast.Subscript) and _uses(c.slice, var):
                        driven |= _subject(_words(_target(c.value) or ""))
            if holder is not None and not isinstance(n, ast.For) and not any(
                    isinstance(c, (ast.FunctionDef, ast.Call)) for c in chain[:chain.index(holder)]):
                driven |= _subject(_words(_target(holder.targets[0]) or ""))
            out.append(dict(count=count, named=named, var=_subject(_words(var)), driven=driven,
                            indexed=indexed, test=in_test))
    return out


def _family(p, params):
    """Other inputs that are alternative settings of the same quantity."""
    return [q for q in params if q is p or (q.kind == p.kind and q.subject and q.subject == p.subject
                                            and q.roles == p.roles)]


def assess(source, analysis):
    """{'conflicts': [...], 'ambiguous': [...]} for one example."""
    result = {"conflicts": [], "ambiguous": []}
    if not isinstance(analysis, dict) or analysis.get("type") != "chain":
        return result
    try:
        tree = ast.parse(source)
    except (SyntaxError, ValueError, RecursionError):
        return result
    params = [Param(r) for r in analysis.get("inputs") or [] if isinstance(r, dict)
              and isinstance(r.get("value"), (int, float)) and not isinstance(r.get("value"), bool)]
    by_symbol = {p.symbol: p for p in params}
    folded = {}
    for p in params:
        folded.setdefault(p.symbol.replace("_", "").casefold(), []).append(p)

    def conflict(kind, p, name, value):
        result["conflicts"].append(dict(kind=kind, symbol=p.symbol, meaning=p.meaning, expected=p.value,
                                        unit=p.unit, name=name, value=value))

    bound = set()
    for scope, name, value, _ in _bindings(tree):
        exact = by_symbol.get(name)
        if exact is None and len(name) > 2:
            same = folded.get(name.replace("_", "").casefold(), [])
            exact = same[0] if len(same) == 1 else None
        if exact is not None:
            bound.add(exact.symbol)
            if not math.isclose(value, exact.value, rel_tol=1e-9, abs_tol=1e-12):
                conflict("binding", exact, name, value)
            continue
        words = _words(name)
        subject, roles = _subject(words), _roles(words)
        if not subject:
            if roles & {"threshold", "size", "duration"}:
                near = [p for p in params if p.roles & roles and p.accepts(roles)]
                if near and not any(p.same(value, name) for p in near):
                    result["ambiguous"].append(dict(kind="binding", symbol=near[0].symbol, name=name, value=value))
            continue
        matches = [p for p in params if subject & p.subject and p.accepts(roles)]
        if not matches:
            continue
        best = max(len(subject & p.subject) for p in matches)
        matches = [p for p in matches if len(subject & p.subject) == best]
        p = matches[0]
        group = {q.symbol for q in _family(p, params)}
        strong = all(q.symbol in group for q in matches) and (
            subject <= p.subject or p.subject <= subject) and (bool(roles & p.roles) or subject == p.subject
                                                              or p.subject <= subject)
        if not strong:
            if not any(q.same(value, name) for q in matches):
                result["ambiguous"].append(dict(kind="binding", symbol=p.symbol, name=name, value=value))
            continue
        bound |= group
        if not any(q.same(value, name) for q in _family(p, params)):
            conflict("binding", p, name, value)

    countable = [p for p in params if p.kind == "count" and float(p.value).is_integer() and 1 < p.value <= 64]
    for loop in _loops(tree):
        if loop["count"] <= 1 or loop["named"]:
            continue  # A named bound was judged as a binding.
        for p in countable:
            if not p.subject:
                continue
            family = _family(p, params)
            if any(q.value == loop["count"] for q in family):
                continue
            by_var = bool(loop["var"] & p.subject)
            by_use = bool(loop["driven"] & p.subject)
            if by_var and not loop["test"]:
                conflict("loop", p, "", loop["count"])
                break
            if by_use and loop["indexed"] and not loop["test"] and "threshold" not in p.roles:
                conflict("loop", p, "", loop["count"])
                break
            if (by_var or by_use) and p.symbol not in bound:
                result["ambiguous"].append(dict(kind="loop", symbol=p.symbol, name="", value=loop["count"]))
    return result


def issue(source, analysis):
    from .analysis_chain import input_fmt

    found = assess(source, analysis)["conflicts"]
    if not found:
        return ""
    c = found[0]
    shown = f"{c['meaning']} {c['symbol']} = {input_fmt(c['expected'])}"
    if c["kind"] == "binding":
        return (f"The code sets {c['name']} = {c['value']} but the verified analysis uses {shown}. "
                "Use the analysis value so the program and the calculation describe the same configuration.")
    return (f"The code repeats a loop {c['value']} times while the verified analysis uses {shown}. "
            f"Assign {c['symbol']} = {input_fmt(c['expected'])} to a named variable and use it, "
            "so the program and the calculation describe the same configuration.")
