"""Server-executed boundary checks for generated Python examples.

Every check runs inside the restricted interpreter, so an example needs no extra
lines to be probed. Only clear defects are reported: assertions that no broken
implementation can fail, provably endless loops or recursion, broken invariants
that the example's own calls demonstrate, and clock or sequence state that moves
backwards. An exception on a derived input is treated as a precondition.
"""

import ast
import collections
import copy
import math
import re
import time
from functools import lru_cache

from .code_evidence import Interpreter, _Function, _Module, check_code

TOTAL_SECONDS = 1.5
PROBE_STEPS = 6000
MAX_CALLS = 4
MAX_PROBES = 24
MAX_TRACKED = 400
PREFIX = "Boundary check failed: "

_TIME_WORDS = {
    "now", "time", "timestamp", "timestamps", "times", "ts", "tstamp", "clock", "tick", "ticks",
    "epoch", "seq", "seqno", "sequence", "serial", "arrival", "arrivals", "arrived",
    "watermark", "updated", "refill", "refilled", "refreshed", "accessed", "millis", "msec",
}
_TIME_PHRASES = re.compile(r"(?:^|_)(?:t|at|when)(?:_|$)|_at$|^(?:last|prev|previous)_?(?:t|at)$")
_SORT_WORDS = {"sort", "sorted", "sorting", "quicksort", "mergesort", "heapsort", "bubblesort", "msort", "qsort", "bsort"}
_SEARCH_WORDS = {"search", "find", "index", "bsearch", "bisect", "lookup", "locate", "position", "pos", "idx"}
_NORMAL_WORDS = {"normalize", "normalise", "canonicalize", "canonicalise", "dedupe", "dedup", "deduplicate", "unique", "sanitize", "trim"}
_STEP_WORDS = {"step", "steps", "stride", "inc", "incr", "increment", "delta", "dt", "rate", "quantum", "chunk",
               "size", "width", "interval", "period", "window", "k", "base", "factor", "speed", "batch", "tol",
               "tolerance", "eps", "epsilon", "divisor", "d", "mod", "modulo", "m"}


class _Endless(Exception):
    def __init__(self, kind, line=0):
        super().__init__(kind)
        self.kind, self.line = kind, line


class _Exhausted(Exception):
    pass


def _words(name):
    return set(re.findall(r"[a-z]+", re.sub(r"([a-z])([A-Z])", r"\1 \2", str(name)).lower()))


def _clocklike(name):
    text = re.sub(r"([a-z])([A-Z])", r"\1_\2", str(name)).lower()
    if _words(text) & {"duration", "limit", "timeout", "window", "interval", "delta", "rate", "elapsed", "period",
                       "quantum", "burst", "wait", "cost", "delay", "ttl", "max", "min", "total", "avg"}:
        return False
    return bool(_words(text) & _TIME_WORDS) or bool(_TIME_PHRASES.search(text))


def _num(v):
    return type(v) in (int, float) and (type(v) is int or math.isfinite(v))


def _show(v, limit=70):
    if isinstance(v, _Function):
        return v.name
    text = repr(v)
    return text if len(text) <= limit else text[:limit - 3] + "..."


def _clone(v, memo=None):
    memo = {} if memo is None else memo
    if id(v) in memo:
        return memo[id(v)]
    t = type(v)
    if t in (int, float, bool, str, type(None), range, frozenset) or isinstance(v, (_Function, _Module)) or callable(v):
        return v
    if t is list:
        out = memo[id(v)] = []
        out.extend(_clone(x, memo) for x in v)
        return out
    if t is tuple:
        return tuple(_clone(x, memo) for x in v)
    if t is collections.deque:
        return collections.deque((_clone(x, memo) for x in v), maxlen=v.maxlen)
    if isinstance(v, dict):
        out = memo[id(v)] = collections.defaultdict(v.default_factory) if t is collections.defaultdict else t()
        for k, x in v.items():
            out[k] = _clone(x, memo)
        return out
    return copy.copy(v)


def _size(v, cap=MAX_TRACKED):
    stack, n = [v], 0
    while stack:
        x = stack.pop()
        n += 1
        if n > cap:
            return n
        if isinstance(x, dict):
            stack.extend(x.values())
        elif isinstance(x, (list, tuple, collections.deque)):
            stack.extend(x)
        elif isinstance(x, (set, frozenset)):
            n += len(x)
    return n


def _params(node):
    return [a.arg for a in [*node.args.posonlyargs, *node.args.args]]


def _bind(node, args, kwargs):
    params = _params(node)
    bound = list(args) + [kwargs.get(p) for p in params[len(args):]]
    return bound


def _state(env):
    state = {k: v for k, v in env.items() if not isinstance(v, (_Function, _Module)) and not callable(v)}
    return None if _size(state) > MAX_TRACKED else repr(sorted(state.items()))


class _Probe(Interpreter):
    observe_loops = True

    def __init__(self, deadline, budget=PROBE_STEPS):
        super().__init__()
        self.overall = deadline
        self.budget = budget
        self.loops = {}
        self.frames = []
        self.watch = None

    def tick(self):
        self.steps += 1
        if self.steps > self.budget:
            raise _Exhausted()
        if self.steps % 64 == 0 and time.monotonic() > self.overall:
            raise _Exhausted()

    def _print(self, *args, sep=" "):
        pass

    def call(self, fn, args, kwargs):
        key = None
        if isinstance(fn.node, ast.FunctionDef) and _size(args) <= MAX_TRACKED:
            outer = _state(fn.env)
            if outer is not None:
                key = (id(fn.node), repr(args), repr(sorted(kwargs.items())), outer)
                if key in self.frames:
                    raise _Endless("recursion", fn.node.lineno)
        self.frames.append(key)
        saved, self.loops = self.loops, {}
        try:
            return super().call(fn, args, kwargs)
        finally:
            self.frames.pop()
            self.loops = saved

    def block(self, nodes, env):
        if any(isinstance(n, ast.While) for n in nodes):
            for n in nodes:
                if isinstance(n, ast.While):
                    self.loops.pop(id(n), None)
                    super().block([n], env)
                else:
                    super().block([n], env)
            return
        super().block(nodes, env)

    def loop_iteration(self, node, env):
        if self.watch is not None:
            self.watch(node, env)
        if not isinstance(node, ast.While):
            return
        entry = self.loops.setdefault(id(node), [0, set()])
        entry[0] += 1
        if entry[0] < 3 or (entry[0] > 200 and entry[0] % 50):
            return
        sig = _state(env)
        if sig is None:
            return
        if sig in entry[1]:
            raise _Endless("loop", node.lineno)
        entry[1].add(sig)


class _Recorder(Interpreter):
    """Runs the example once and keeps the inputs of calls made by its test code."""

    def __init__(self, harness):
        super().__init__()
        self.harness = harness
        self.calls = []
        self.results = []
        self.inside = 0

    def call(self, fn, args, kwargs):
        node = fn.node
        if not isinstance(node, ast.FunctionDef) or node.name in self.harness:
            return super().call(fn, args, kwargs)
        if self.inside:
            return super().call(fn, args, kwargs)
        bound = _bind(node, args, kwargs)
        record = None
        if len(self.calls) < 12 and _size(bound, 2000) <= 2000:
            memo = {}
            before = _clone(bound, memo)
            env = {k: _clone(v, memo) for k, v in fn.env.items()
                   if not isinstance(v, (_Function, _Module)) and not callable(v) and _size(v, 2000) <= 2000}
            record = dict(fn=fn, args=before, env=env)
        start = self.steps
        self.inside += 1
        try:
            result = super().call(fn, args, kwargs)
        finally:
            self.inside -= 1
        if len(self.results) < 50:
            self.results.append(result)
        if record is not None:
            record.update(result=_clone(result), after=_clone(bound), steps=self.steps - start)
            record["mutated"] = repr(record["args"]) != repr(record["after"]) or any(
                repr(v) != repr(fn.env.get(k)) for k, v in record["env"].items())
            self.calls.append(record)
        return result


def _wrong(v, mode):
    if v is None:
        return "wrong"
    if type(v) is bool:
        return not v
    if _num(v) or type(v) is float:
        return (-987654 if mode == 0 else 987654) if type(v) is int else (-98765.5 if mode == 0 else 98765.5)
    if type(v) is str:
        return "" if v and mode == 0 else v + "#wrong"
    if type(v) in (list, tuple):
        if mode == 0:
            return type(v)() if v else type(v)(["wrong"])
        return type(v)([_wrong(x, mode) for x in v] + ["wrong"])
    if isinstance(v, dict):
        return {} if v and mode == 0 else {**v, "wrong": "wrong"}
    if type(v) in (set, frozenset):
        return type(v)() if v and mode == 0 else type(v)(set(v) | {"wrong"})
    if type(v) is collections.deque:
        return collections.deque() if v else collections.deque(["wrong"])
    return "wrong"


class _Mutant(Interpreter):
    def __init__(self, harness, mode, deadline):
        super().__init__()
        self.harness, self.mode, self.deadline = harness, mode, deadline

    def call(self, fn, args, kwargs):
        if not isinstance(fn.node, ast.FunctionDef) or fn.name in self.harness:
            return super().call(fn, args, kwargs)
        if self.mode is None:
            return None
        return _wrong(super().call(fn, args, kwargs), self.mode)


def _harness(tree):
    """Functions that only drive other functions and assert on them."""
    defs = {n.name: n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)}
    found = set()
    for name, node in defs.items():
        calls = {c.func.id for c in ast.walk(node) if isinstance(c, ast.Call) and isinstance(c.func, ast.Name)}
        others = (calls & set(defs)) - {name}
        if others and any(isinstance(a, ast.Assert) for s in node.body for a in ast.walk(s)):
            found.add(name)
    return found


def _caught(tree, harness, mode, deadline):
    try:
        _Mutant(harness, mode, deadline).block(tree.body, {})
    except Exception:
        # Any failure, including an exhausted budget, counts as the mutant being caught.
        return True
    return False


def _presence_only(test):
    """`x is not None` or `x != None`: a check that any wrong value passes."""
    if isinstance(test, ast.Compare) and len(test.ops) == 1 and isinstance(test.ops[0], (ast.IsNot, ast.NotEq)):
        return any(isinstance(s, ast.Constant) and s.value is None for s in (test.left, test.comparators[0]))
    if isinstance(test, ast.UnaryOp) and isinstance(test.op, ast.Not) and isinstance(test.operand, ast.Compare):
        inner = test.operand
        return len(inner.ops) == 1 and isinstance(inner.ops[0], (ast.Is, ast.Eq)) and any(
            isinstance(s, ast.Constant) and s.value is None for s in (inner.left, inner.comparators[0]))
    if isinstance(test, ast.BoolOp) and isinstance(test.op, ast.And):
        return all(_presence_only(v) for v in test.values)
    return False


def _may_be_absent(tree, harness, recorder):
    """Whether a tested function can return nothing, which makes a presence check meaningful."""
    if any(r is None for r in recorder.results) or any(c["mutated"] for c in recorder.calls):
        return True
    # `r = None ... return r`, `NONE = None` and `{'b': None}` hold an absent result in a name or container.
    for n in ast.walk(tree):
        held = n.value if isinstance(n, (ast.Assign, ast.AnnAssign)) else n if isinstance(n, (ast.Dict, ast.List)) \
            else None
        if held is not None and any(isinstance(x, ast.Constant) and x.value is None for x in ast.walk(held)):
            return True
    for fn in ast.walk(tree):
        if not isinstance(fn, ast.FunctionDef) or fn.name in harness:
            continue
        if not isinstance(fn.body[-1], (ast.Return, ast.Raise)):
            return True
        for n in ast.walk(fn):
            if isinstance(n, ast.Return) and (n.value is None or any(
                    (isinstance(x, ast.Constant) and x.value is None)
                    or (isinstance(x, ast.Call) and isinstance(x.func, ast.Attribute) and x.func.attr in ("get", "pop"))
                    for x in ast.walk(n.value))):
                return True
    return False


def _mutation_issue(tree, harness, deadline, recorder=None):
    if _caught(tree, harness, None, deadline):
        tests = [n.test for n in ast.walk(tree) if isinstance(n, ast.Assert)]
        if recorder is not None and tests and all(map(_presence_only, tests)) \
                and not _may_be_absent(tree, harness, recorder) \
                and not any(_caught(tree, harness, mode, deadline) for mode in (0, 1)):
            return (PREFIX + "the assertions only check that a result exists, and the function "
                    "always returns one, so every assertion still passes when it returns a clearly wrong value. "
                    "Assert the exact expected result of a call, for example `assert result == 7`.")
        return ""
    for mode in (0, 1):
        if _caught(tree, harness, mode, deadline):
            return ""
    return (
        PREFIX + "every assertion still passes when each function body is replaced by one that does nothing "
        "or returns a clearly wrong value. Assert the exact expected result of a call (or the exact state it "
        "changes) on a non-trivial input, for example `assert result == 7`."
    )


def _call_text(call, args):
    return f"{call['fn'].name}({', '.join(_show(a, 40) for a in args)})"


class _Runner:
    def __init__(self, call, deadline):
        self.call, self.deadline = call, deadline
        self.used = 0

    def fresh(self, args=None):
        memo = {}
        args = _clone(self.call["args"] if args is None else args, memo)
        env = dict(self.call["fn"].env)
        for k, v in self.call["env"].items():
            env[k] = _clone(v, memo)
        for k, v in list(env.items()):
            if isinstance(v, _Function) and v.env is self.call["fn"].env:
                env[k] = _Function(v.node, env)
        return _Function(self.call["fn"].node, env), args

    def run(self, fn, args, watch=None):
        probe = _Probe(self.deadline, max(PROBE_STEPS, min(20000, self.call["steps"] * 4)))
        probe.watch = watch
        return probe.call(fn, list(args), {})

    def attempt(self, args):
        """Return (ok, result, args after) or raise _Endless."""
        self.used += 1
        fn, args = self.fresh(args)
        try:
            return True, self.run(fn, args), args
        except _Endless:
            raise
        except Exception:
            return False, None, args


def _with(args, i, value):
    out = list(args)
    out[i] = value
    return out


def _scalars(seq):
    return all(type(x) in (int, float, str) for x in seq) and len({type(x) is str for x in seq}) <= 1


def _increments(node, name):
    """True when the parameter drives the progress of a loop or recursion."""
    for n in ast.walk(node):
        uses = lambda e: any(isinstance(x, ast.Name) and x.id == name for x in ast.walk(e))
        if isinstance(n, ast.AugAssign) and uses(n.value):
            return True
        if isinstance(n, ast.Assign) and isinstance(n.value, ast.BinOp) and uses(n.value):
            targets = {x.id for t in n.targets for x in ast.walk(t) if isinstance(x, ast.Name)}
            if any(isinstance(x, ast.Name) and x.id in targets for x in ast.walk(n.value)):
                return True
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == node.name:
            own = _params(node).index(name)
            if any(k != own and isinstance(a, ast.BinOp) and uses(a) for k, a in enumerate(n.args)):
                return True
    return False


def _derived(call):
    """Yield (label, args) for boundary variants of one recorded call."""
    node, args = call["fn"].node, call["args"]
    params = _params(node)
    constants = sorted({c.value for c in ast.walk(node) if isinstance(c, ast.Constant) and type(c.value) is int})[:3]
    for i, (name, v) in enumerate(zip(params, args)):
        t = type(v)
        if t in (list, tuple) and v:
            items = list(v)
            yield f"empty {name}", _with(args, i, t())
            if len(items) > 1:
                yield f"single-element {name}", _with(args, i, t(items[:1]))
            if len(items) <= 50 and _scalars(items):
                yield f"{name} with repeated equal elements", _with(args, i, t([items[0]] * max(2, len(items))))
                if len(items) > 1:
                    yield f"reversed {name}", _with(args, i, t(items[::-1]))
        elif t is str and v:
            yield f"empty {name}", _with(args, i, "")
            if len(v) > 1:
                yield f"one-character {name}", _with(args, i, v[0])
                yield f"{name} of one repeated character", _with(args, i, v[0] * min(len(v), 20))
        elif t in (dict, set) and v:
            yield f"empty {name}", _with(args, i, t())
            if len(v) > 1:
                first = next(iter(v))
                yield f"single-entry {name}", _with(args, i, {first: v[first]} if t is dict else {first})
        elif _num(v):
            # Zero and loop step sizes are common preconditions, so they are not judged.
            if _words(name) & _STEP_WORDS or _increments(node, name):
                continue
            if v > 1:
                yield f"{name} = 1", _with(args, i, t(1))
            if t is int:
                for c in constants:
                    if c not in (0, 1, v) and abs(c) <= 10000:
                        yield f"{name} = {c}", _with(args, i, c)
            for other in args:
                if type(other) in (list, tuple) and 1 < len(other) <= 50 and all(_num(x) for x in other) and v in other:
                    for x in (other[0], other[-1], max(other) + 1, min(other) - 1):
                        if x != v:
                            yield f"{name} = {x}", _with(args, i, x)


def _endless_issue(call, label, args, exc):
    where = (f"the while loop on line {exc.line} returns to exactly the same state"
             if exc.kind == "loop" else f"the recursive call on line {exc.line} repeats identical arguments")
    return (
        PREFIX + f"`{_call_text(call, args)}` ({label}) never terminates: {where}. "
        "Make every iteration or recursive call progress toward the exit condition, or return early for this input. "
        "No extra assertion is needed; the server re-runs this check."
    )


def _termination_issue(call, runner):
    for label, args in _derived(call):
        if runner.used >= MAX_PROBES or time.monotonic() > runner.deadline:
            return ""
        try:
            runner.attempt(args)
        except _Endless as exc:
            return _endless_issue(call, label, args, exc)
    return ""


def _order(seq):
    try:
        if list(seq) == sorted(seq):
            return False
        if list(seq) == sorted(seq, reverse=True):
            return True
    except TypeError:
        pass
    return None


def _same_items(a, b):
    try:
        return collections.Counter(a) == collections.Counter(b)
    except TypeError:
        return False


def _sort_issue(call, runner):
    node, args = call["fn"].node, call["args"]
    if not _words(node.name) & _SORT_WORDS or _words(node.name) & {"top", "topological", "topo", "is", "check"}:
        return ""
    if any(isinstance(k, ast.keyword) and k.arg == "key" for k in ast.walk(node)):
        return ""
    lists = [i for i, a in enumerate(args) if type(a) is list]
    if len(lists) != 1:
        return ""
    i = lists[0]
    src = args[i]
    inplace = call["result"] is None
    out = call["after"][i] if inplace else call["result"]
    if len(src) < 2 or len(src) > 50 or not _scalars(src) or type(out) is not list or not _same_items(src, out):
        return ""
    desc = _order(out)
    if desc is None:
        return ""
    if src == out:
        # An already ordered input does not reveal the direction; trust only the name.
        desc = bool(_words(node.name) & {"desc", "descending", "reverse"})
    lo, hi = min(src), max(src)
    cases = [src[::-1], sorted(src), sorted(src, reverse=True), [hi, lo, hi, lo], [lo], [hi, lo]]
    if all(_num(x) for x in src) and lo >= 0 and len(args) == 1:
        cases.append([hi, 0, lo])
    for case in cases:
        probe = _with(args, i, list(case))
        try:
            ok, res, after = runner.attempt(probe)
        except _Endless as exc:
            return _endless_issue(call, "reordered input", probe, exc)
        if not ok:
            continue
        got = after[i] if inplace else res
        want = sorted(case, reverse=desc)
        if got != want:
            return (PREFIX + f"`{_call_text(call, probe)}` gives {_show(got)} but a sort must return the same "
                    f"elements in order: {_show(want)}. Fix the partitioning, merging or loop bounds.")
        if not inplace:
            try:
                ok, again, _ = runner.attempt(_with(args, i, list(got)))
            except _Endless as exc:
                return _endless_issue(call, "already sorted input", probe, exc)
            if ok and again != got:
                return PREFIX + f"sorting the output of `{node.name}` again changes it to {_show(again)}."
    return ""


def _search_issue(call, runner):
    node, args, res = call["fn"].node, call["args"], call["result"]
    words = _words(node.name)
    if len(args) != 2 or not words & _SEARCH_WORDS or words & {"min", "max", "insert", "count", "all", "kth"}:
        return ""
    seq, target = args
    if type(seq) not in (list, tuple) or not 2 <= len(seq) <= 50 or not all(_num(x) for x in seq) or not _num(target):
        return ""
    if type(res) is not int or not 0 <= res < len(seq) or seq[res] != target or call["mutated"]:
        return ""
    missing = max(seq) + 1
    try:
        ok, absent, _ = runner.attempt([seq, missing])
    except _Endless as exc:
        return _endless_issue(call, "absent target", [seq, missing], exc)
    if not ok or (type(absent) is int and 0 <= absent <= len(seq)):
        return ""  # An insertion-point search legitimately returns an index.
    for x in dict.fromkeys([seq[0], seq[-1], seq[len(seq) // 2]]):
        try:
            ok, got, _ = runner.attempt([seq, x])
        except _Endless as exc:
            return _endless_issue(call, "boundary target", [seq, x], exc)
        if ok and not (type(got) is int and 0 <= got < len(seq) and seq[got] == x):
            return (PREFIX + f"`{_call_text(call, [seq, x])}` returns {_show(got)} although {x} is at index "
                    f"{list(seq).index(x)}. Include the first and last positions in the search bounds.")
    return ""


def _idempotence_issue(call, runner):
    node, args, res = call["fn"].node, call["args"], call["result"]
    if len(args) != 1 or call["mutated"] or not _words(node.name) & _NORMAL_WORDS:
        return ""
    if type(res) is not type(args[0]) or type(res) not in (list, tuple, str) or not res or _size(res) > 200:
        return ""
    try:
        ok, again, _ = runner.attempt([res])
    except _Endless as exc:
        return _endless_issue(call, "repeated application", [res], exc)
    if not ok:
        return ""
    if type(res) is str or not all(_num(x) for x in res):
        same = again == res
    else:
        same = type(again) is type(res) and len(again) == len(res) and all(
            _num(a) and math.isclose(a, b, rel_tol=1e-6, abs_tol=1e-9) for a, b in zip(again, res))
    if same:
        return ""
    return (PREFIX + f"applying `{node.name}` to its own output {_show(res)} changes it to {_show(again)}. "
            "A normalizing function should leave an already normalized value unchanged.")


def _repeat_issue(call, runner):
    """A function without visible state must give the same answer twice."""
    if call["mutated"] or call["result"] is None:
        return ""
    fn, args = runner.fresh()
    try:
        first = _clone(runner.run(fn, args))
        if repr(first) != repr(call["result"]):
            return ""
        second = runner.run(fn, _clone(call["args"]))
    except _Endless as exc:
        return _endless_issue(call, "repeated call", call["args"], exc)
    except Exception:
        return ""
    if repr(first) != repr(second):
        return (PREFIX + f"calling `{_call_text(call, call['args'])}` twice gives {_show(first)} and then "
                f"{_show(second)}. Keep per-call state in local variables.")
    return ""


# ---- monotonic clock and sequence state ----

def _names(e):
    return {x.id for x in ast.walk(e) if isinstance(x, ast.Name)}


def _reads_difference(scope, name):
    """True when `name` is used as the later side of an elapsed-time difference or ordering."""
    group = {name}
    for n in ast.walk(scope):
        if isinstance(n, ast.BinOp) and isinstance(n.op, ast.Sub) and isinstance(n.left, ast.Name) and n.left.id in group:
            return True
        if isinstance(n, ast.Compare) and len(n.ops) == 1 and isinstance(n.ops[0], (ast.Lt, ast.LtE, ast.Gt, ast.GtE)):
            sides = (n.left, n.comparators[0])
            if any(isinstance(s, ast.Name) and s.id in group for s in sides) and not any(isinstance(s, ast.Constant) for s in sides):
                return True
    return False


def _slots(container, path=()):
    if isinstance(container, dict):
        for k, v in list(container.items())[:50]:
            if _num(v):
                yield path + (k,), v
            elif isinstance(v, dict) and len(path) < 2:
                yield from _slots(v, path + (k,))
    elif isinstance(container, (list, tuple)) and len(container) <= 8:
        for k, v in enumerate(container):
            if _num(v):
                yield path + (k,), v


def _get(container, path):
    for k in path:
        container = container[k]
    return container


def _slot_text(base, path):
    return base + "".join(f"[{k!r}]" for k in path)


def _stores(node, name):
    """Whether the body stores the parameter itself (directly or through max) somewhere."""
    for n in ast.walk(node):
        if isinstance(n, (ast.Assign, ast.Return)) and n.value is not None:
            if isinstance(n, ast.Assign) and not any(isinstance(t, (ast.Subscript, ast.Tuple)) for t in n.targets):
                continue
            if name in _names(n.value):
                return True
    return False


def _clock_message(fn, what, before, earlier, after, fix):
    return (PREFIX + f"`{fn}` moves its stored time/sequence state {what} backwards from {before!r} to {after!r} "
            f"when given the earlier value {earlier!r}, so the same interval can be counted twice. "
            f"Keep that state monotonic, for example `{fix}`, and clamp any elapsed difference with `max(0, ...)`. "
            "No extra assertion is needed; the server re-runs this check.")


def _state_issue(call, runner):
    node, args = call["fn"].node, call["args"]
    params = _params(node)
    for i, (name, v) in enumerate(zip(params, args)):
        if not _num(v) or not _reads_difference(node, name) or not _stores(node, name):
            continue
        step = type(v)(1) if type(v) is float else 1
        later, earlier = v + 2 * step, v + step
        # Mutable state passed in a container.
        for j, holder in enumerate(args):
            if not isinstance(holder, (dict, list)) or not call["mutated"]:
                continue
            fn, live = runner.fresh()
            try:
                live[i] = later
                runner.run(fn, live)
                mid = dict(_slots(live[j]))
                live[i] = earlier
                runner.run(fn, live)
                end = dict(_slots(live[j]))
            except Exception:
                continue
            for path, value in mid.items():
                if value != later or end.get(path) != earlier:
                    continue
                key = next((k for k in reversed(path) if isinstance(k, str)), "")
                if not (_clocklike(name) or (key and _clocklike(key))):
                    continue
                slot = _slot_text(params[j], path)
                return _clock_message(node.name, f"`{slot}`", value, earlier, end[path], f"{slot} = max({slot}, {name})")
        # State carried through the return value.
        res = call["result"]
        if call["mutated"] or not _clocklike(name) or type(res) is not tuple:
            continue
        for k, out in enumerate(res):
            if not _num(out) or out != v:
                continue
            for j, prev in enumerate(args):
                if j == i or not _num(prev) or prev > v:
                    continue
                if not (_words(params[j]) & {"last", "prev", "previous", "old", "before"} or _clocklike(params[j])):
                    continue
                if not _subtracts(node, name, params[j]):
                    continue
                try:
                    ok, r1, _ = runner.attempt(_with(_with(args, i, later), j, v))
                    if not ok or r1[k] != later:
                        continue
                    ok, r2, _ = runner.attempt(_with(_with(args, i, earlier), j, later))
                except (_Endless, IndexError, TypeError):
                    continue
                if ok and r2[k] == earlier:
                    return _clock_message(node.name, f"result[{k}]", later, earlier, earlier,
                                          f"max({params[j]}, {name})")
    return ""


def _subtracts(scope, a, b):
    for n in ast.walk(scope):
        if (isinstance(n, ast.BinOp) and isinstance(n.op, ast.Sub) and isinstance(n.left, ast.Name)
                and isinstance(n.right, ast.Name) and n.left.id == a and n.right.id == b):
            return True
    return False


def _loop_trackers(node, param):
    """Find `for t in param: ... last = t` where `last` is compared with or subtracted from t."""
    for loop in ast.walk(node):
        if not isinstance(loop, ast.For) or not isinstance(loop.target, ast.Name):
            continue
        if not (isinstance(loop.iter, ast.Name) and loop.iter.id == param):
            continue
        t = loop.target.id
        for n in ast.walk(loop):
            if not isinstance(n, ast.Assign):
                continue
            pairs = []
            for target in n.targets:
                if isinstance(target, ast.Name):
                    pairs.append((target.id, n.value))
                elif isinstance(target, ast.Tuple) and isinstance(n.value, ast.Tuple):
                    pairs += [(a.id, b) for a, b in zip(target.elts, n.value.elts) if isinstance(a, ast.Name)]
            for last, value in pairs:
                if not (isinstance(value, ast.Name) and value.id == t) or last == t:
                    continue
                if not (_clocklike(param) or _clocklike(last) or (_clocklike(t) and t != "t")):
                    continue
                if _subtracts(loop, t, last) or _passes_pair(loop, t, last):
                    yield loop, t, last


def _passes_pair(loop, t, last):
    return any(isinstance(c, ast.Call) and {t, last} <= {a.id for a in c.args if isinstance(a, ast.Name)}
               for c in ast.walk(loop))


def _batch_issue(call, runner):
    node, args = call["fn"].node, call["args"]
    for i, (name, v) in enumerate(zip(_params(node), args)):
        if type(v) not in (list, tuple) or len(v) < 2 or not all(_num(x) for x in v) or list(v) != sorted(v):
            continue
        for loop, t, last in _loop_trackers(node, name):
            lo = v[0]
            gap = (v[-1] - lo) or type(lo)(2)
            hi, mid = lo + gap, lo + (gap / 2 if type(lo) is float else max(1, gap // 2))
            if mid >= hi:
                hi, mid = lo + 2, lo + 1
            seq = type(v)([lo, hi, mid, hi])
            seen = []

            def watch(n, env, loop=loop, last=last, seen=seen):
                if n is loop and _num(env.get(last)):
                    seen.append(env[last])

            fn, live = runner.fresh(_with(args, i, seq))
            try:
                runner.run(fn, live, watch)
            except Exception:
                continue
            for a, b in zip(seen, seen[1:]):
                if b < a and a == hi and b == mid:
                    return _clock_message(node.name, f"`{last}` (input {_show(list(seq), 40)})", a, mid, b,
                                          f"{last} = max({last}, {t})")
    return ""


def _check(code):
    checked = check_code(code)
    if checked.get("status") != "executed" or checked.get("language") != "Python":
        return ""
    tree = ast.parse(code)
    if not any(isinstance(n, ast.FunctionDef) for n in ast.walk(tree)):
        return ""
    deadline = time.monotonic() + TOTAL_SECONDS
    harness = _harness(tree)
    recorder = _Recorder(harness)
    recorder.deadline = deadline
    recorder.block(tree.body, {})
    if not recorder.results:
        return ""
    issue = _mutation_issue(tree, harness, deadline, recorder)
    if issue:
        return issue
    from . import code_recovery

    stale = code_recovery.find(recorder.calls, deadline)
    if stale:
        return code_recovery.message(stale)
    chosen, per = [], collections.Counter()
    # Prefer the richest call of each function, then one more.
    for call in sorted(recorder.calls, key=lambda c: -c["steps"]):
        if per[call["fn"].name] < 2 and call["steps"] <= PROBE_STEPS:
            per[call["fn"].name] += 1
            chosen.append(call)
    chosen = chosen[:MAX_CALLS]
    for check in (_state_issue, _batch_issue):
        for call in chosen:
            issue = check(call, _Runner(call, deadline))
            if issue:
                return issue
    for call in chosen:
        runner = _Runner(call, deadline)
        for check in (_sort_issue, _search_issue, _idempotence_issue, _repeat_issue, _termination_issue):
            if time.monotonic() > deadline:
                return ""
            issue = check(call, runner)
            if issue:
                return issue
    return ""


def corrected(code):
    """Syntax trees with a known boundary defect corrected. The caller verifies each again."""
    from . import code_recovery

    try:
        tree = ast.parse(code)
        recorder = _Recorder(_harness(tree))
        recorder.block(tree.body, {})
        stale = code_recovery.find(recorder.calls, time.monotonic() + TOTAL_SECONDS)
        return list(code_recovery.repairs(tree, stale)) if stale else []
    except Exception:
        return []


@lru_cache(maxsize=256)
def boundary_issue(code):
    """Describe a clear defect found by executing derived inputs, or return ''."""
    try:
        return _check(str(code))
    except Exception:
        # A probe that cannot run is never evidence of a defect.
        return ""
