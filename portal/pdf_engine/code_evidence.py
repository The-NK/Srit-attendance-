"""Bounded interpretation of small educational code samples.

No Python code is compiled or executed. Only explicitly supported syntax is
interpreted, and only allow-listed pure functions from heapq, math and
collections are reachable; SQL runs in a private in-memory database with
restricted operations.
"""

import ast
import collections
import hashlib
import heapq
import json
import math
import operator
import re
import sqlite3
import time
from contextlib import closing
from functools import lru_cache


class UnsupportedCode(ValueError):
    pass


class _Return(Exception):
    def __init__(self, value):
        self.value = value


class _Break(Exception):
    pass


class _Continue(Exception):
    pass


class _Function:
    """A function or lambda defined by the sample and evaluated by the interpreter."""

    def __init__(self, node, env):
        self.node = node
        self.env = env
        self.name = getattr(node, "name", "<lambda>")


class _Module:
    def __init__(self, name, members):
        self.name = name
        self.members = members


MAX_SOURCE = 1500
MAX_NODES = 900
MAX_STEPS = 30000
# Large enough for bit arrays and lookup tables of realistic size. Containers built in one
# operation are also charged to a per-run budget so that loops cannot retain many of them.
MAX_ITEMS = 1 << 16
MAX_ALLOCATED = 1 << 19
VALUE_LIMIT = f"Code value exceeded the verification limit of {MAX_ITEMS:,} items per list, string or collection."
ALLOCATION_LIMIT = (
    f"Code created more than {MAX_ALLOCATED:,} list, string or collection items in total; "
    "reuse containers instead of copying them."
)
_FRESH_METHODS = {
    "copy", "union", "intersection", "difference", "split", "join", "replace", "keys", "values",
    "items", "most_common", "lower", "upper", "strip", "lstrip", "rstrip",
    "deque", "Counter", "nsmallest", "nlargest",
}

_deque = collections.deque
_defaultdict = collections.defaultdict
_Counter = collections.Counter
_DICTS = (dict, _defaultdict, _Counter)
_INDEXABLE = (list, tuple, str, range, *_DICTS, _deque)
_ASSIGNABLE = (list, *_DICTS, _deque)
_ITERABLE = (list, tuple, range, str, set, frozenset, *_DICTS, _deque)
_OPERANDS = (int, float, bool, str, list, tuple, set, frozenset, type(None))
_DICT_METHODS = {"get", "keys", "values", "items", "copy", "pop", "setdefault", "update", "clear"}
_METHODS = {
    list: {"append", "extend", "pop", "insert", "remove", "count", "index", "copy", "reverse", "clear", "sort"},
    dict: _DICT_METHODS,
    _defaultdict: _DICT_METHODS,
    _Counter: _DICT_METHODS | {"most_common"},
    set: {"add", "remove", "discard", "copy", "union", "intersection", "difference", "issubset", "issuperset", "pop", "clear"},
    frozenset: {"copy", "union", "intersection", "difference", "issubset", "issuperset"},
    tuple: {"count", "index"},
    str: {
        "lower", "upper", "strip", "lstrip", "rstrip", "split", "join", "startswith", "endswith",
        "count", "find", "replace", "isdigit", "isalpha", "isalnum", "isspace",
    },
    _deque: {"append", "appendleft", "pop", "popleft", "extend", "clear", "copy", "count"},
}
_KEY_ARGS = {"key"}
_FORMAT_SPEC = re.compile(r"[<>^=]?[+\- ]?#?0?(\d{0,2})[,_]?(?:\.(\d{1,2}))?[bcdeEfFgGnosxX%]?")
_ALLOWED_NODES = (
    ast.Module, ast.Expr, ast.Assign, ast.AugAssign, ast.AnnAssign, ast.Return, ast.If, ast.For,
    ast.While, ast.Break, ast.Continue, ast.Pass, ast.FunctionDef, ast.Assert, ast.Delete,
    ast.Import, ast.ImportFrom, ast.alias, ast.arguments, ast.arg, ast.Constant, ast.Name,
    ast.List, ast.Tuple, ast.Set, ast.Dict, ast.BinOp, ast.UnaryOp, ast.BoolOp, ast.Compare,
    ast.IfExp, ast.Subscript, ast.Slice, ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp,
    ast.comprehension, ast.Call, ast.keyword, ast.Attribute, ast.Lambda, ast.JoinedStr,
    ast.FormattedValue, ast.expr_context, ast.operator, ast.cmpop, ast.boolop, ast.unaryop,
)


def _clip_repr(value):
    text = repr(value)
    if len(text) > 120:
        return text[:117] + "..."
    return text


def _bounded_int(limit):
    def check(*args):
        if any(type(a) is not int or abs(a) > limit for a in args):
            raise UnsupportedCode("Code number exceeded the verification limit.")
    return check


def _heap(fn):
    def call(heap, *args):
        if type(heap) is not list:
            raise UnsupportedCode("heapq functions require a list.")
        return fn(heap, *args)
    return call


def _math_members():
    small = _bounded_int(1000)
    members = {
        name: getattr(math, name) for name in (
            "sqrt", "log", "log2", "log10", "exp", "floor", "ceil", "fabs", "hypot", "isclose",
            "isfinite", "isinf", "sin", "cos", "tan", "asin", "acos", "atan", "atan2",
            "radians", "degrees", "gcd", "trunc",
        )
    }
    members.update(inf=math.inf, pi=math.pi, e=math.e, tau=math.tau)

    def factorial(n):
        _bounded_int(170)(n)
        return math.factorial(n)

    def comb(n, k):
        small(n, k)
        return math.comb(n, k)

    def perm(n, k=None):
        small(n, *(() if k is None else (k,)))
        return math.perm(n, k)

    members.update(factorial=factorial, comb=comb, perm=perm)
    return members


class Interpreter:
    # Subclasses that probe generated examples may watch each loop iteration.
    observe_loops = False

    def loop_iteration(self, node, env):
        pass

    def __init__(self, record_assertions=False):
        self.steps = 0
        self.allocated = 0
        self.depth = 0
        self.output = []
        self.called_functions = set()
        self.assertions = 0
        self.record_assertions = record_assertions
        self.assertion_records = []
        self.deadline = time.monotonic() + 0.5
        self.builtins = {
            "len": len, "sum": sum, "min": min, "max": max, "abs": abs,
            "sorted": sorted, "list": list, "tuple": tuple, "set": set, "frozenset": frozenset,
            "dict": dict, "int": int, "float": float, "str": str, "bool": bool,
            "round": round, "any": any, "all": all, "divmod": divmod,
            "range": self._range, "enumerate": lambda x, start=0: list(enumerate(x, start)),
            "zip": lambda *xs: list(zip(*xs)), "reversed": lambda x: list(reversed(x)),
            "map": self._map, "filter": self._filter,
            "print": self._print, "ord": self._ord, "chr": self._chr,
        }
        self.modules = {
            "math": _Module("math", _math_members()),
            "heapq": _Module("heapq", {
                "heappush": _heap(heapq.heappush), "heappop": _heap(heapq.heappop),
                "heapify": _heap(heapq.heapify), "heappushpop": _heap(heapq.heappushpop),
                "heapreplace": _heap(heapq.heapreplace),
                "nsmallest": self._nselect(heapq.nsmallest), "nlargest": self._nselect(heapq.nlargest),
            }),
            "collections": _Module("collections", {
                "deque": self._deque, "defaultdict": self._defaultdict, "Counter": self._counter,
            }),
        }
        self.module_functions = {
            id(fn): (module, name)
            for module in self.modules.values() for name, fn in module.members.items() if callable(fn)
        }

    def tick(self):
        self.steps += 1
        if self.steps > MAX_STEPS or time.monotonic() > self.deadline:
            raise UnsupportedCode("Code exceeded the verification limit.")

    def bound(self, value):
        if isinstance(value, (str, list, tuple, set, frozenset, dict, range, _deque)):
            if len(value) > MAX_ITEMS:
                raise UnsupportedCode(VALUE_LIMIT)
        elif isinstance(value, (int, float)) and not isinstance(value, bool):
            if isinstance(value, int) and value.bit_length() > 256:
                raise UnsupportedCode("Code number exceeded the verification limit.")
            if isinstance(value, float) and math.isnan(value):
                raise UnsupportedCode("Code produced an undefined number.")
        return value

    def fresh(self, value):
        """Bound a value created in a single operation and charge its items to the run."""
        self.bound(value)
        if isinstance(value, (str, list, tuple, set, frozenset, dict, _deque)):
            self.allocated += len(value)
            if self.allocated > MAX_ALLOCATED:
                raise UnsupportedCode(ALLOCATION_LIMIT)
        return value

    def _items(self, value):
        if type(value) not in _ITERABLE:
            raise UnsupportedCode("Unsupported iteration.")
        return list(value)

    def _ord(self, value):
        if type(value) is not str or len(value) != 1:
            raise UnsupportedCode("ord requires one character.")
        return ord(value)

    def _chr(self, value):
        if type(value) is not int or not 0 <= value <= 0x10FFFF:
            raise UnsupportedCode("chr requires a valid code point.")
        return chr(value)

    def _range(self, *args):
        if any(type(a) is not int for a in args):
            raise UnsupportedCode("range requires integers.")
        return self.bound(range(*args))

    def _print(self, *args, sep=" "):
        if type(sep) is not str:
            raise UnsupportedCode("Unsupported print separator.")
        text = sep.join(str(a) for a in args)
        if len(self.output) >= 30 or len(text) > 1000:
            raise UnsupportedCode("Code output exceeded the verification limit.")
        self.output.append(text)

    def _map(self, fn, *iterables):
        fn = self.callable(fn)
        return self.bound(list(map(fn, *(self._items(x) for x in iterables))))

    def _filter(self, fn, iterable):
        fn = bool if fn is None else self.callable(fn)
        return self.bound(list(filter(fn, self._items(iterable))))

    def _nselect(self, fn):
        def call(n, iterable, key=None):
            if type(n) is not int:
                raise UnsupportedCode("Unsupported heap selection.")
            return fn(n, self._items(iterable), key=None if key is None else self.callable(key))
        return call

    def _deque(self, iterable=(), maxlen=None):
        if maxlen is not None and (type(maxlen) is not int or not 0 <= maxlen <= MAX_ITEMS):
            raise UnsupportedCode("Unsupported deque length.")
        return self.bound(_deque(self._items(iterable) if iterable != () else (), maxlen))

    def _defaultdict(self, factory=None):
        if factory not in (None, list, int, set, float, str, dict):
            raise UnsupportedCode("defaultdict requires a built-in container or number type.")
        return _defaultdict(factory)

    def _counter(self, iterable=()):
        return self.bound(_Counter(self._items(iterable) if iterable != () else ()))

    def callable(self, fn):
        if isinstance(fn, _Function):
            return lambda *args: self.call(fn, list(args), {})
        if any(fn is b for b in self.builtins.values()) or fn in (list, int, set, float, str, dict, tuple):
            return fn
        raise UnsupportedCode("Unsupported callable argument.")

    def call(self, fn, args, kwargs):
        a = fn.node.args
        params = [x.arg for x in [*a.posonlyargs, *a.args]]
        if len(args) > len(params):
            raise UnsupportedCode("Too many arguments.")
        local = dict(fn.env)
        local.update(zip(params, args))
        for key, value in kwargs.items():
            if key not in params or key in params[:len(args)]:
                raise UnsupportedCode("Invalid function argument.")
            local[key] = value
        if any(p not in params[:len(args)] and p not in kwargs for p in params):
            raise UnsupportedCode("Missing function argument.")
        self.called_functions.add(fn.name)
        self.depth += 1
        try:
            if self.depth > 30:
                raise UnsupportedCode("Recursion exceeded the verification limit.")
            if isinstance(fn.node, ast.Lambda):
                return self.expr(fn.node.body, local)
            try:
                self.block(fn.node.body, local)
            except _Return as ret:
                return ret.value
            return None
        finally:
            self.depth -= 1

    def run(self, code):
        tree = ast.parse(code)
        if sum(1 for _ in ast.walk(tree)) > MAX_NODES:
            raise UnsupportedCode("Code is too large to verify.")
        issue = static_issue(tree)
        if issue:
            raise UnsupportedCode(issue)
        self.block(tree.body, {})
        return self.output

    def assign(self, target, value, env):
        self.bound(value)
        if isinstance(target, ast.Name):
            if target.id.startswith("_"):
                raise UnsupportedCode(
                    f"Unsupported variable name {target.id}: names may not start with an underscore."
                )
            env[target.id] = value
        elif isinstance(target, (ast.Tuple, ast.List)):
            if not isinstance(value, (list, tuple, range)) or len(value) != len(target.elts):
                raise UnsupportedCode("Unsupported unpacking.")
            for t, v in zip(target.elts, value):
                self.assign(t, v, env)
        elif isinstance(target, ast.Subscript):
            obj = self.expr(target.value, env)
            if type(obj) not in _ASSIGNABLE or isinstance(target.slice, ast.Slice) and type(obj) is not list:
                raise UnsupportedCode("Unsupported assignment.")
            if isinstance(target.slice, ast.Slice):
                obj[self.slice(target.slice, env)] = self._items(value)
            else:
                obj[self.expr(target.slice, env)] = value
            self.bound(obj)
        else:
            raise UnsupportedCode("Unsupported assignment.")

    def bind_import(self, node, env):
        if isinstance(node, ast.Import):
            for alias in node.names:
                module = self.modules.get(alias.name)
                if module is None:
                    raise UnsupportedCode(IMPORT_MESSAGE)
                self.assign(ast.Name(id=alias.asname or alias.name), module, env)
            return
        module = self.modules.get(node.module or "")
        if module is None or node.level:
            raise UnsupportedCode(IMPORT_MESSAGE)
        for alias in node.names:
            if alias.name not in module.members:
                raise UnsupportedCode(f"{node.module}.{alias.name} is unsupported.")
            self.assign(ast.Name(id=alias.asname or alias.name), module.members[alias.name], env)

    def block(self, nodes, env):
        for node in nodes:
            self.tick()
            if isinstance(node, ast.Assign):
                value = self.expr(node.value, env)
                for target in node.targets:
                    self.assign(target, value, env)
            elif isinstance(node, ast.AnnAssign):
                if node.value is not None:
                    self.assign(node.target, self.expr(node.value, env), env)
            elif isinstance(node, ast.AugAssign):
                if isinstance(node.target, ast.Name):
                    current = self.lookup(node.target.id, env)
                elif isinstance(node.target, ast.Subscript):
                    current = self.expr(node.target, env)
                else:
                    raise UnsupportedCode("Unsupported assignment.")
                self.assign(node.target, self.binary(node.op, current, self.expr(node.value, env)), env)
            elif isinstance(node, ast.Delete):
                for target in node.targets:
                    if isinstance(target, ast.Name) and target.id in env:
                        del env[target.id]
                    elif isinstance(target, ast.Subscript) and not isinstance(target.slice, ast.Slice):
                        obj = self.expr(target.value, env)
                        if type(obj) not in _ASSIGNABLE:
                            raise UnsupportedCode("Unsupported deletion.")
                        del obj[self.expr(target.slice, env)]
                    else:
                        raise UnsupportedCode("Unsupported deletion.")
            elif isinstance(node, ast.Expr):
                self.expr(node.value, env)
            elif isinstance(node, ast.Return):
                raise _Return(self.expr(node.value, env) if node.value else None)
            elif isinstance(node, ast.If):
                self.block(node.body if self.expr(node.test, env) else node.orelse, env)
            elif isinstance(node, (ast.For, ast.While)):
                broken = False
                if isinstance(node, ast.For):
                    iterator = iter(self._items(self.expr(node.iter, env)))
                while True:
                    self.tick()
                    if isinstance(node, ast.For):
                        try:
                            item = next(iterator)
                        except StopIteration:
                            break
                        self.assign(node.target, item, env)
                    elif not self.expr(node.test, env):
                        break
                    if self.observe_loops:
                        self.loop_iteration(node, env)
                    try:
                        self.block(node.body, env)
                    except _Break:
                        broken = True
                        break
                    except _Continue:
                        continue
                if not broken:
                    self.block(node.orelse, env)
            elif isinstance(node, ast.Break):
                raise _Break()
            elif isinstance(node, ast.Continue):
                raise _Continue()
            elif isinstance(node, ast.Pass):
                pass
            elif isinstance(node, ast.FunctionDef):
                if node.decorator_list or not _plain_arguments(node.args) or node.name.startswith("_"):
                    raise UnsupportedCode("Unsupported function definition.")
                self.assign(ast.Name(id=node.name), _Function(node, env), env)
            elif isinstance(node, (ast.Import, ast.ImportFrom)):
                self.bind_import(node, env)
            elif isinstance(node, ast.Assert):
                if self.record_assertions:
                    self.assertion_records.append(self._record_assertion(node.test, env))
                    if self.assertion_records[-1]["passed"] and not isinstance(node.test, ast.Constant):
                        self.assertions += 1
                    continue
                if not self.expr(node.test, env):
                    raise AssertionError(self.assertion_detail(node.test, env))
                if not isinstance(node.test, ast.Constant):
                    self.assertions += 1
            else:
                raise UnsupportedCode("Unsupported code statement.")

    def _record_assertion(self, test, env):
        record = {"passed": False, "left": None, "right": None, "op": ""}
        try:
            record["passed"] = bool(self.expr(test, env))
            if isinstance(test, ast.Compare) and len(test.ops) == 1 and len(test.comparators) == 1:
                record["left"] = self.expr(test.left, env)
                record["right"] = self.expr(test.comparators[0], env)
                record["op"] = type(test.ops[0]).__name__
        except Exception:
            record["passed"] = False
        return record

    def assertion_detail(self, test, env):
        """Describe a failed check with the values the program actually produced."""
        detail = "An assertion in the code sample failed."
        if not isinstance(test, ast.Compare) or len(test.ops) != 1 or len(test.comparators) != 1:
            return detail
        try:
            left = self.expr(test.left, env)
            right = self.expr(test.comparators[0], env)
        except Exception:
            return detail
        return (
            detail
            + " The check compared "
            + _clip_repr(left)
            + " with "
            + _clip_repr(right)
            + "."
        )

    def lookup(self, name, env):
        if name in env:
            return env[name]
        if name in self.builtins:
            return self.builtins[name]
        raise UnsupportedCode("Undefined name.")

    def binary(self, op, left, right):
        if type(left) not in _OPERANDS or type(right) not in _OPERANDS:
            raise UnsupportedCode("Unsupported operand.")
        if isinstance(op, ast.Mult):
            for seq, count in ((left, right), (right, left)):
                if isinstance(seq, (str, list, tuple)) and isinstance(count, int):
                    if len(seq) * max(0, count) > MAX_ITEMS:
                        raise UnsupportedCode(VALUE_LIMIT)
        if isinstance(op, ast.Pow):
            if not isinstance(right, (int, float)) or abs(right) > 64:
                raise UnsupportedCode("Exponent exceeded the verification limit.")
            if isinstance(left, (int, float)) and abs(left) > 1e12:
                raise UnsupportedCode("Code number exceeded the verification limit.")
        if isinstance(op, ast.LShift) and (type(right) is not int or not 0 <= right <= 256):
            raise UnsupportedCode("Shift exceeded the verification limit.")
        if isinstance(op, ast.Mod) and isinstance(left, str):
            raise UnsupportedCode("Unsupported string formatting.")
        fn = {
            ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
            ast.Div: operator.truediv, ast.FloorDiv: operator.floordiv,
            ast.Mod: operator.mod, ast.Pow: operator.pow, ast.BitAnd: operator.and_,
            ast.BitOr: operator.or_, ast.BitXor: operator.xor, ast.LShift: operator.lshift,
            ast.RShift: operator.rshift,
        }.get(type(op))
        if fn is None:
            raise UnsupportedCode("Unsupported operator.")
        return self.fresh(fn(left, right))

    def slice(self, node, env):
        return slice(*(self.expr(x, env) if x is not None else None for x in (node.lower, node.upper, node.step)))

    def format_value(self, node, env):
        value = self.expr(node.value, env)
        if type(value) not in (int, float, str, bool, type(None), list, tuple):
            raise UnsupportedCode("Unsupported formatted value.")
        if node.conversion in (114, 97):
            value = repr(value)
        elif node.conversion == 115:
            value = str(value)
        spec = self.expr(node.format_spec, env) if node.format_spec is not None else ""
        match = _FORMAT_SPEC.fullmatch(spec)
        if not match:
            raise UnsupportedCode("Unsupported format specification.")
        text = format(value, spec)
        if len(text) > MAX_ITEMS:
            raise UnsupportedCode(VALUE_LIMIT)
        return text

    def comprehension(self, node, env):
        result = []

        def walk(i, scope):
            if i == len(node.generators):
                if isinstance(node, ast.DictComp):
                    result.append((self.expr(node.key, scope), self.expr(node.value, scope)))
                else:
                    result.append(self.expr(node.elt, scope))
                self.bound(result)
                return
            gen = node.generators[i]
            if gen.is_async:
                raise UnsupportedCode("Unsupported comprehension.")
            for item in self._items(self.expr(gen.iter, scope)):
                self.tick()
                self.assign(gen.target, item, scope)
                if all(self.expr(c, scope) for c in gen.ifs):
                    walk(i + 1, scope)

        walk(0, dict(env))
        if isinstance(node, ast.DictComp):
            return self.bound(dict(result))
        return set(result) if isinstance(node, ast.SetComp) else result

    def method(self, obj, name, args, kwargs):
        if isinstance(obj, _Module):
            if name not in obj.members or not callable(obj.members[name]):
                raise UnsupportedCode(f"{obj.name}.{name} is unsupported.")
            fn = obj.members[name]
            if kwargs and not (set(kwargs) <= {"key", "maxlen"}):
                raise UnsupportedCode("Unsupported keyword argument.")
            result = fn(*args, **kwargs)
            for value in args:
                self.bound(value)
            return self.fresh(result) if name in _FRESH_METHODS else self.bound(result)
        if name not in _METHODS.get(type(obj), set()):
            raise UnsupportedCode("Unsupported method.")
        if kwargs and not (type(obj) is list and name == "sort" and set(kwargs) <= {"key", "reverse"}):
            raise UnsupportedCode("Unsupported method.")
        if "key" in kwargs:
            kwargs = dict(kwargs, key=self.callable(kwargs["key"]))
        if isinstance(obj, str) and name in ("join", "replace"):
            if name == "join":
                if not args or type(args[0]) not in (list, tuple) or any(type(x) is not str for x in args[0]):
                    raise UnsupportedCode("Unsupported join.")
                if sum(len(x) for x in args[0]) + len(obj) * len(args[0]) > MAX_ITEMS:
                    raise UnsupportedCode(VALUE_LIMIT)
            else:
                if len(args) < 2 or any(type(x) is not str for x in args[:2]):
                    raise UnsupportedCode("Unsupported replacement.")
                if len(obj) * (len(args[1]) + 1) + len(args[1]) > MAX_ITEMS:
                    raise UnsupportedCode(VALUE_LIMIT)
        if name in ("extend", "update", "union", "intersection", "difference") and args:
            args = [self._items(args[0]) if type(args[0]) not in _DICTS else args[0], *args[1:]]
        value = getattr(obj, name)(*args, **kwargs)
        self.bound(obj)
        if name in ("keys", "values", "items"):
            value = list(value)
        return self.fresh(value) if name in _FRESH_METHODS else self.bound(value)

    def expr(self, node, env):
        self.tick()
        if isinstance(node, ast.Constant):
            if type(node.value) in (int, float, str, bool, type(None)):
                return self.bound(node.value)
            raise UnsupportedCode("Unsupported constant.")
        if isinstance(node, ast.Name):
            return self.lookup(node.id, env)
        if isinstance(node, (ast.List, ast.Tuple, ast.Set)):
            values = [self.expr(x, env) for x in node.elts]
            return values if isinstance(node, ast.List) else tuple(values) if isinstance(node, ast.Tuple) else set(values)
        if isinstance(node, ast.Dict):
            if any(k is None for k in node.keys):
                raise UnsupportedCode("Unsupported dictionary.")
            return {self.expr(k, env): self.expr(v, env) for k, v in zip(node.keys, node.values)}
        if isinstance(node, ast.BinOp):
            return self.binary(node.op, self.expr(node.left, env), self.expr(node.right, env))
        if isinstance(node, ast.UnaryOp):
            value = self.expr(node.operand, env)
            if isinstance(node.op, ast.Not):
                return not value
            if type(value) in (int, float):
                if isinstance(node.op, ast.USub):
                    return -value
                if isinstance(node.op, ast.UAdd):
                    return value
            if type(value) is int and isinstance(node.op, ast.Invert):
                return ~value
            raise UnsupportedCode("Unsupported unary operator.")
        if isinstance(node, ast.BoolOp):
            value = None
            for part in node.values:
                value = self.expr(part, env)
                if isinstance(node.op, ast.And) and not value:
                    break
                if isinstance(node.op, ast.Or) and value:
                    break
            return value
        if isinstance(node, ast.Compare):
            left = self.expr(node.left, env)
            ops = {
                ast.Eq: operator.eq, ast.NotEq: operator.ne, ast.Lt: operator.lt,
                ast.LtE: operator.le, ast.Gt: operator.gt, ast.GtE: operator.ge,
                ast.In: lambda a, b: a in b, ast.NotIn: lambda a, b: a not in b,
                ast.Is: operator.is_, ast.IsNot: operator.is_not,
            }
            for op, part in zip(node.ops, node.comparators):
                right = self.expr(part, env)
                fn = ops.get(type(op))
                if fn is None:
                    raise UnsupportedCode("Unsupported comparison.")
                if isinstance(op, (ast.In, ast.NotIn)) and type(right) not in _ITERABLE:
                    raise UnsupportedCode("Unsupported membership test.")
                if not fn(left, right):
                    return False
                left = right
            return True
        if isinstance(node, ast.IfExp):
            return self.expr(node.body if self.expr(node.test, env) else node.orelse, env)
        if isinstance(node, ast.Subscript):
            obj = self.expr(node.value, env)
            if type(obj) not in _INDEXABLE:
                raise UnsupportedCode("Unsupported indexing.")
            if isinstance(node.slice, ast.Slice):
                if type(obj) not in (list, tuple, str, range):
                    raise UnsupportedCode("Unsupported slicing.")
                return self.fresh(obj[self.slice(node.slice, env)])
            value = obj[self.expr(node.slice, env)]
            self.bound(obj)
            return value
        if isinstance(node, (ast.ListComp, ast.GeneratorExp, ast.SetComp, ast.DictComp)):
            return self.comprehension(node, env)
        if isinstance(node, ast.Lambda):
            if not _plain_arguments(node.args):
                raise UnsupportedCode("Unsupported lambda arguments.")
            return _Function(node, env)
        if isinstance(node, ast.JoinedStr):
            parts = []
            for value in node.values:
                parts.append(
                    self.format_value(value, env) if isinstance(value, ast.FormattedValue)
                    else str(self.expr(value, env))
                )
            return self.fresh("".join(parts))
        if isinstance(node, ast.Attribute):
            obj = self.expr(node.value, env)
            if isinstance(obj, _Module) and node.attr in obj.members:
                return obj.members[node.attr]
            raise UnsupportedCode("Unsupported attribute.")
        if isinstance(node, ast.Call):
            if any(k.arg is None for k in node.keywords) or any(isinstance(a, ast.Starred) for a in node.args):
                raise UnsupportedCode("Unsupported call.")
            args = [self.expr(a, env) for a in node.args]
            kwargs = {k.arg: self.expr(k.value, env) for k in node.keywords}
            if isinstance(node.func, ast.Attribute):
                return self.method(self.expr(node.func.value, env), node.func.attr, args, kwargs)
            if isinstance(node.func, ast.Name):
                fn = self.lookup(node.func.id, env)
            else:
                # A function, builtin or imported helper may be called after lookup.
                fn = self.expr(node.func, env)
            if isinstance(fn, _Function):
                return self.call(fn, args, kwargs)
            if id(fn) in self.module_functions and self.module_functions[id(fn)][0].members.get(
                self.module_functions[id(fn)][1]
            ) is fn:
                module, name = self.module_functions[id(fn)]
                return self.method(module, name, args, kwargs)
            if any(fn is b for b in self.builtins.values()):
                allowed = {
                    sorted: {"key", "reverse"}, min: {"key", "default"}, max: {"key", "default"},
                    self._print: {"sep"},
                }.get(fn, set())
                if set(kwargs) - allowed:
                    raise UnsupportedCode("Unsupported keyword argument.")
                if "key" in kwargs and kwargs["key"] is not None:
                    kwargs["key"] = self.callable(kwargs["key"])
                if fn is str or fn is int or fn is float:
                    if any(type(a) not in (str, int, float, bool) for a in args):
                        raise UnsupportedCode("Unsupported conversion.")
                if fn in (list, tuple, set, frozenset, dict, sum, any, all, sorted) and args:
                    args = [self._items(args[0]) if type(args[0]) not in _DICTS else args[0], *args[1:]]
                if fn in (min, max) and len(args) == 1:
                    args = [self._items(args[0])]
                result = fn(*args, **kwargs)
                return self.bound(result) if fn in (min, max) else self.fresh(result)
            raise UnsupportedCode("Unsupported call.")
        raise UnsupportedCode("Unsupported expression.")


IMPORT_MESSAGE = "Only the heapq, math and collections modules can be imported."


def _plain_arguments(a):
    return not (a.vararg or a.kwarg or a.kwonlyargs or a.defaults or a.kw_defaults)


def static_issue(tree):
    """Reject syntax the interpreter cannot evaluate, including branches that never run."""
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef):
            return "Classes are unsupported."
        if isinstance(node, ast.Import):
            if any(alias.name not in ("heapq", "math", "collections") for alias in node.names):
                return IMPORT_MESSAGE
        elif isinstance(node, ast.ImportFrom):
            if node.level or node.module not in ("heapq", "math", "collections"):
                return IMPORT_MESSAGE
            if any(alias.name == "*" for alias in node.names):
                return "Wildcard imports are unsupported."
        if not isinstance(node, _ALLOWED_NODES):
            return f"Unsupported Python syntax: {type(node).__name__}."
        if isinstance(node, ast.Attribute) and node.attr.startswith("_"):
            return "Private attributes are unsupported."
        if isinstance(node, ast.Name) and node.id.startswith("__"):
            return "Private names are unsupported."
        if isinstance(node, (ast.FunctionDef, ast.Lambda)) and not _plain_arguments(node.args):
            return "Default, variable and keyword-only function arguments are unsupported."
        if isinstance(node, ast.FunctionDef) and node.decorator_list:
            return "Decorators are unsupported."
    return ""


def _sql(code):
    allowed = {
        sqlite3.SQLITE_SELECT, sqlite3.SQLITE_READ, sqlite3.SQLITE_INSERT,
        sqlite3.SQLITE_UPDATE, sqlite3.SQLITE_DELETE, sqlite3.SQLITE_CREATE_TABLE,
        sqlite3.SQLITE_CREATE_INDEX, sqlite3.SQLITE_FUNCTION, sqlite3.SQLITE_TRANSACTION,
        sqlite3.SQLITE_RECURSIVE, sqlite3.SQLITE_REINDEX,
    }

    def authorize(action, a, b, db, trigger):
        if action == sqlite3.SQLITE_FUNCTION and str(b or a or "").lower() in (
            "load_extension", "randomblob", "zeroblob", "printf", "format"
        ):
            return sqlite3.SQLITE_DENY
        return sqlite3.SQLITE_OK if action in allowed else sqlite3.SQLITE_DENY

    output = []
    deadline = time.monotonic() + 0.25
    with closing(sqlite3.connect(":memory:")) as db:
        db.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, 100000)
        db.setlimit(sqlite3.SQLITE_LIMIT_SQL_LENGTH, 2000)
        db.execute("PRAGMA foreign_keys=ON")
        db.set_authorizer(authorize)
        db.set_progress_handler(lambda: int(time.monotonic() > deadline), 1000)
        statement = ""
        statements = []
        for char in code:
            statement += char
            if char == ";" and sqlite3.complete_statement(statement):
                statements.append(statement)
                statement = ""
        if statement.strip():
            statements.append(statement)
        for statement in statements:
            cursor = db.execute(statement)
            if cursor.description:
                rows = cursor.fetchmany(31)
                if len(rows) > 30:
                    raise UnsupportedCode("SQL output exceeded the verification limit.")
                output.append(json.dumps(rows, ensure_ascii=False, default=str))
    return output


@lru_cache(maxsize=256)
def _check(code):
    result = {"sha256": hashlib.sha256(code.encode("utf-8")).hexdigest()}
    sql = bool(re.match(r"\s*(?:CREATE\s+TABLE|SELECT\s+|INSERT\s+INTO|UPDATE\s+|DELETE\s+FROM|WITH\s+)", code, re.I))
    try:
        if len(code) > MAX_SOURCE:
            raise UnsupportedCode("Code is too large to verify.")
        output = _sql(code) if sql else Interpreter().run(code)
        return json.dumps({**result, "status": "executed", "language": "SQL" if sql else "Python", "output": output})
    except AssertionError as exc:
        detail = str(exc).strip() or "An assertion in the code sample failed."
        if not detail.startswith("An assertion in the code sample failed."):
            detail = "An assertion in the code sample failed."
        return json.dumps({**result, "status": "failed", "detail": detail[:400]})
    except Exception:
        # Fragments, pseudocode and unsupported languages remain proposals.
        return json.dumps({**result, "status": "not-executed"})


def check_code(code):
    return json.loads(_check(str(code)))


def assertion_records(code):
    """Re-run the sample and record each comparison assertion, including failed checks."""
    interpreter = Interpreter(record_assertions=True)
    try:
        interpreter.run(str(code))
    except Exception:
        return interpreter.assertion_records
    return interpreter.assertion_records


def demonstration_issue(code):
    """Require planned Python examples to execute their functions and check an actual result."""
    code = str(code)
    checked = check_code(code)
    if checked["status"] != "executed":
        return "The code example could not be executed: " + (checked.get("detail") or diagnostic(code))
    if checked["language"] == "SQL":
        return ""
    tree = ast.parse(code)
    interpreter = Interpreter()
    try:
        interpreter.run(code)
    except Exception:
        return "The code example could not be executed: " + diagnostic(code)
    defined = {node.name for node in ast.walk(tree) if isinstance(node, ast.FunctionDef)}
    unused = sorted(defined - interpreter.called_functions)
    if unused:
        return (
            "The code defines functions that are never called: " + ", ".join(unused)
            + ". Add a small input and call each function."
        )
    if not interpreter.assertions:
        return "Add an assertion that checks the result of the code on a small example input."
    return ""


def diagnostic(code):
    """Describe why a restricted example could not be verified."""
    try:
        tree = ast.parse(str(code))
    except SyntaxError as exc:
        return f"Syntax error on line {exc.lineno}."
    issue = static_issue(tree)
    if issue:
        return issue
    try:
        Interpreter().run(str(code))
    except UnsupportedCode as exc:
        return str(exc)
    except Exception as exc:
        return f"{type(exc).__name__}: verification failed."
    return "Use basic Python, the heapq, math and collections modules, or SQLite syntax."


SANDBOX_RULES = (
    "Use plain functions, lists, tuples, dictionaries, sets, comprehensions, lambda sort keys, f-strings and assertions. "
    "A function, lambda, builtin or imported helper stored in a dictionary or list may be called after lookup. "
    "You may import only heapq, math and collections (deque, defaultdict, Counter). "
    "Do not use classes, other imports, exceptions, with blocks, hash(), file access or random functions. "
    "Names may not start with an underscore, so name every loop variable, including unused ones. "
    "Functions that index into lists or sequences should explicitly guard empty inputs (for example `if not items: return None`) and test that boundary case whenever prose claims empty-input handling."
)
