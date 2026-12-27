"""Bounded interpretation of small educational code samples.

No Python code is compiled or executed. Only explicitly supported syntax is
interpreted; SQL runs in a private in-memory database with restricted operations.
"""

import ast
import hashlib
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
    def __init__(self, node, env):
        self.node = node
        self.env = env


class Interpreter:
    def __init__(self):
        self.steps = 0
        self.depth = 0
        self.output = []
        self.called_functions = set()
        self.assertions = 0
        self.deadline = time.monotonic() + 0.25
        self.builtins = {
            "len": len, "sum": sum, "min": min, "max": max, "abs": abs,
            "sorted": sorted, "list": list, "tuple": tuple, "set": set,
            "dict": dict, "int": int, "float": float, "str": str, "bool": bool,
            "round": round, "any": any, "all": all, "divmod": divmod,
            "range": self._range, "enumerate": lambda x, start=0: list(enumerate(x, start)),
            "zip": lambda *xs: list(zip(*xs)), "reversed": lambda x: list(reversed(x)),
            "print": self._print,
            "ord": self._ord,
        }

    def tick(self):
        self.steps += 1
        if self.steps > 12000 or time.monotonic() > self.deadline:
            raise UnsupportedCode("Code exceeded the verification limit.")

    def bound(self, value):
        if isinstance(value, (str, list, tuple, set, dict, range)):
            if len(value) > 1000:
                raise UnsupportedCode("Code value exceeded the verification limit.")
        elif isinstance(value, (int, float)) and not isinstance(value, bool):
            if isinstance(value, int) and value.bit_length() > 256:
                raise UnsupportedCode("Code number exceeded the verification limit.")
            if isinstance(value, float) and not math.isfinite(value):
                raise UnsupportedCode("Code produced a non-finite number.")
        return value

    def _ord(self, value):
        if type(value) is not str or len(value) != 1:
            raise UnsupportedCode("ord requires one character.")
        return ord(value)

    def _range(self, *args):
        return self.bound(range(*args))

    def _print(self, *args):
        text = " ".join(str(a) for a in args)
        if len(self.output) >= 30 or len(text) > 1000:
            raise UnsupportedCode("Code output exceeded the verification limit.")
        self.output.append(text)

    def run(self, code):
        tree = ast.parse(code)
        if sum(1 for _ in ast.walk(tree)) > 400:
            raise UnsupportedCode("Code is too large to verify.")
        self.block(tree.body, {})
        return self.output

    def assign(self, target, value, env):
        self.bound(value)
        if isinstance(target, ast.Name):
            if target.id.startswith("_"):
                raise UnsupportedCode("Unsupported variable name.")
            env[target.id] = value
        elif isinstance(target, (ast.Tuple, ast.List)):
            if not isinstance(value, (list, tuple, range)) or len(value) != len(target.elts):
                raise UnsupportedCode("Unsupported unpacking.")
            for t, v in zip(target.elts, value):
                self.assign(t, v, env)
        elif isinstance(target, ast.Subscript):
            obj = self.expr(target.value, env)
            if type(obj) not in (list, dict):
                raise UnsupportedCode("Unsupported assignment.")
            obj[self.expr(target.slice, env)] = value
            self.bound(obj)
        else:
            raise UnsupportedCode("Unsupported assignment.")

    def block(self, nodes, env):
        for node in nodes:
            self.tick()
            if isinstance(node, ast.Assign):
                value = self.expr(node.value, env)
                for target in node.targets:
                    self.assign(target, value, env)
            elif isinstance(node, ast.AugAssign):
                if isinstance(node.target, ast.Name):
                    current = self.lookup(node.target.id, env)
                elif isinstance(node.target, ast.Subscript):
                    current = self.expr(node.target, env)
                else:
                    raise UnsupportedCode("Unsupported assignment.")
                self.assign(node.target, self.binary(node.op, current, self.expr(node.value, env)), env)
            elif isinstance(node, ast.Expr):
                self.expr(node.value, env)
            elif isinstance(node, ast.Return):
                raise _Return(self.expr(node.value, env) if node.value else None)
            elif isinstance(node, ast.If):
                self.block(node.body if self.expr(node.test, env) else node.orelse, env)
            elif isinstance(node, (ast.For, ast.While)):
                broken = False
                if isinstance(node, ast.For):
                    items = self.expr(node.iter, env)
                    if type(items) not in (list, tuple, range, str, dict, set):
                        raise UnsupportedCode("Unsupported iteration.")
                    iterator = iter(list(items))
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
                a = node.args
                if (
                    node.decorator_list or a.vararg or a.kwarg or a.kwonlyargs
                    or a.defaults or node.name.startswith("_")
                ):
                    raise UnsupportedCode("Unsupported function definition.")
                self.assign(ast.Name(id=node.name), _Function(node, env), env)
            elif isinstance(node, ast.Assert):
                if not self.expr(node.test, env):
                    raise AssertionError("An assertion in the code sample failed.")
                if not isinstance(node.test, ast.Constant):
                    self.assertions += 1
            else:
                raise UnsupportedCode("Unsupported code statement.")

    def lookup(self, name, env):
        if name in env:
            return env[name]
        if name in self.builtins:
            return self.builtins[name]
        raise UnsupportedCode("Undefined name.")

    def binary(self, op, left, right):
        if type(left) not in (int, float, bool, str, list, tuple, set, type(None)) or type(right) not in (
            int, float, bool, str, list, tuple, set, type(None)
        ):
            raise UnsupportedCode("Unsupported operand.")
        if isinstance(op, ast.Mult):
            for seq, count in ((left, right), (right, left)):
                if isinstance(seq, (str, list, tuple)) and isinstance(count, int):
                    if len(seq) * max(0, count) > 1000:
                        raise UnsupportedCode("Code value exceeded the verification limit.")
        if isinstance(op, ast.Pow):
            if not isinstance(right, (int, float)) or abs(right) > 32:
                raise UnsupportedCode("Exponent exceeded the verification limit.")
            if isinstance(left, (int, float)) and abs(left) > 1e12:
                raise UnsupportedCode("Code number exceeded the verification limit.")
        if isinstance(op, ast.Mod) and isinstance(left, str):
            raise UnsupportedCode("Unsupported string formatting.")
        fn = {
            ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
            ast.Div: operator.truediv, ast.FloorDiv: operator.floordiv,
            ast.Mod: operator.mod, ast.Pow: operator.pow,
        }.get(type(op))
        if fn is None:
            raise UnsupportedCode("Unsupported operator.")
        return self.bound(fn(left, right))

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
                if not fn(left, right):
                    return False
                left = right
            return True
        if isinstance(node, ast.IfExp):
            return self.expr(node.body if self.expr(node.test, env) else node.orelse, env)
        if isinstance(node, ast.Subscript):
            obj = self.expr(node.value, env)
            if type(obj) not in (list, tuple, str, dict):
                raise UnsupportedCode("Unsupported indexing.")
            if isinstance(node.slice, ast.Slice):
                s = node.slice
                index = slice(*(self.expr(x, env) if x is not None else None for x in (s.lower, s.upper, s.step)))
            else:
                index = self.expr(node.slice, env)
            return obj[index]
        if isinstance(node, (ast.ListComp, ast.GeneratorExp, ast.SetComp)):
            result = []

            def walk(i, scope):
                if i == len(node.generators):
                    result.append(self.expr(node.elt, scope))
                    self.bound(result)
                    return
                gen = node.generators[i]
                if gen.is_async:
                    raise UnsupportedCode("Unsupported comprehension.")
                items = self.expr(gen.iter, scope)
                if type(items) not in (list, tuple, range, str, dict, set):
                    raise UnsupportedCode("Unsupported iteration.")
                for item in list(items):
                    self.tick()
                    self.assign(gen.target, item, scope)
                    if all(self.expr(c, scope) for c in gen.ifs):
                        walk(i + 1, scope)

            walk(0, dict(env))
            return set(result) if isinstance(node, ast.SetComp) else result
        if isinstance(node, ast.Call):
            if any(k.arg is None for k in node.keywords) or any(isinstance(a, ast.Starred) for a in node.args):
                raise UnsupportedCode("Unsupported call.")
            args = [self.expr(a, env) for a in node.args]
            kwargs = {k.arg: self.expr(k.value, env) for k in node.keywords}
            if isinstance(node.func, ast.Attribute):
                obj = self.expr(node.func.value, env)
                name = node.func.attr
                allowed = {
                    list: {"append", "extend", "pop", "insert", "remove", "count", "index", "copy", "reverse", "clear"},
                    dict: {"get", "keys", "values", "items", "copy", "pop", "setdefault"},
                    set: {"add", "remove", "discard", "copy", "union", "intersection", "difference"},
                    str: {"lower", "upper", "strip", "split", "join", "startswith", "endswith", "count", "find", "replace"},
                }.get(type(obj), set())
                if name not in allowed or kwargs:
                    raise UnsupportedCode("Unsupported method.")
                if isinstance(obj, str) and name in ("join", "replace"):
                    if name == "join":
                        if not args or type(args[0]) not in (list, tuple) or any(type(x) is not str for x in args[0]):
                            raise UnsupportedCode("Unsupported join.")
                        if sum(len(x) for x in args[0]) + len(obj) * len(args[0]) > 1000:
                            raise UnsupportedCode("Code value exceeded the verification limit.")
                    else:
                        if len(args) < 2 or any(type(x) is not str for x in args[:2]):
                            raise UnsupportedCode("Unsupported replacement.")
                        if len(obj) * (len(args[1]) + 1) + len(args[1]) > 1000:
                            raise UnsupportedCode("Code value exceeded the verification limit.")
                value = getattr(obj, name)(*args)
                self.bound(obj)
                if name in ("keys", "values", "items"):
                    value = list(value)
                return self.bound(value)
            if not isinstance(node.func, ast.Name):
                raise UnsupportedCode("Unsupported call.")
            fn = self.lookup(node.func.id, env)
            if isinstance(fn, _Function):
                params = [a.arg for a in [*fn.node.args.posonlyargs, *fn.node.args.args]]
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
                self.called_functions.add(fn.node.name)
                self.depth += 1
                try:
                    if self.depth > 30:
                        raise UnsupportedCode("Recursion exceeded the verification limit.")
                    try:
                        self.block(fn.node.body, local)
                    except _Return as ret:
                        return ret.value
                    return None
                finally:
                    self.depth -= 1
            if any(fn is b for b in self.builtins.values()):
                if kwargs and not (fn is sorted and set(kwargs) <= {"reverse"}):
                    raise UnsupportedCode("Unsupported keyword argument.")
                if fn is str or fn is int or fn is float:
                    if any(type(a) not in (str, int, float, bool) for a in args):
                        raise UnsupportedCode("Unsupported conversion.")
                return self.bound(fn(*args, **kwargs))
            raise UnsupportedCode("Unsupported call.")
        raise UnsupportedCode("Unsupported expression.")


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
        if len(code) > 950:
            raise UnsupportedCode("Code is too large to verify.")
        output = _sql(code) if sql else Interpreter().run(code)
        return json.dumps({**result, "status": "executed", "language": "SQL" if sql else "Python", "output": output})
    except AssertionError:
        return json.dumps({**result, "status": "failed", "detail": "An assertion in the code sample failed."})
    except Exception:
        # Fragments, pseudocode and unsupported languages remain proposals.
        return json.dumps({**result, "status": "not-executed"})


def check_code(code):
    return json.loads(_check(str(code)))


def demonstration_issue(code):
    """Require planned Python examples to execute their functions and check an actual result."""
    code = str(code)
    checked = check_code(code)
    if checked["status"] != "executed":
        return "The code example could not be executed: " + (checked.get("detail") or diagnostic(code))
    if checked["language"] == "SQL":
        return ""
    tree = ast.parse(code)
    for node in ast.walk(tree):
        if isinstance(node, (ast.Lambda, ast.ClassDef, ast.Import, ast.ImportFrom)):
            return diagnostic(code)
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
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef):
            return "Classes are unsupported."
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            return "Imports are unsupported."
        if isinstance(node, ast.Lambda):
            return "Lambda expressions are unsupported."
    try:
        Interpreter().run(str(code))
    except UnsupportedCode as exc:
        return str(exc)
    except Exception as exc:
        return f"{type(exc).__name__}: verification failed."
    return "Use basic Python or SQLite syntax."
