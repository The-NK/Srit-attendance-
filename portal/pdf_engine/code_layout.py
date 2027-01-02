"""Deterministic layout of generated Python inside the page limits.

`compact` changes only whitespace, line breaks and the placement of statements on lines, so
its result parses to the same syntax tree. `rewrites` offers equivalent forms that inline a
single-use temporary or fold a two-way branch; the caller must execute them again. Neither
removes an assertion.
"""

import ast
import copy
import io
import tokenize

LINES = 18
CHARS = 1100
WIDTH = 75  # Longest permitted line.

_SIMPLE = (ast.Assign, ast.AugAssign, ast.AnnAssign, ast.Expr, ast.Return, ast.Assert, ast.Break,
           ast.Continue, ast.Pass, ast.Delete, ast.Import, ast.ImportFrom)
_EXIT = (ast.Return, ast.Break, ast.Continue)
_SETUP = (ast.Assign, ast.AugAssign, ast.Expr)


def fits(source):
    lines = source.splitlines()
    return bool(source) and len(lines) <= LINES and len(source) <= CHARS and all(
        len(x.expandtabs(8)) <= WIDTH for x in lines)


def same_program(a, b):
    try:
        return ast.dump(ast.parse(a)) == ast.dump(ast.parse(b))
    except (SyntaxError, ValueError, RecursionError):
        return False


def _tokens(line):
    try:
        return list(tokenize.generate_tokens(io.StringIO(line.strip() + "\n").readline))
    except (tokenize.TokenError, IndentationError, SyntaxError):
        return []


def _breaks(text):
    """(rank, cut, resume) positions where a bracketed expression may continue on the next line."""
    out, depth = [], 0
    tokens = _tokens(text)
    for i, tok in enumerate(tokens):
        s = tok.string
        if tok.type == tokenize.OP and s in "([{":
            depth += 1
        elif tok.type == tokenize.OP and s in ")]}":
            depth -= 1
        elif depth and tok.type == tokenize.OP and s == ",":
            out.append((depth, tok.end[1], tok.end[1]))
        elif depth and ((tok.type == tokenize.NAME and s in ("and", "or", "if", "else", "for"))
                        or (tok.type == tokenize.OP and s in ("+", "-", "*", "/", "==", "!=", "<=", ">=", "<", ">"))):
            prev = tokens[i - 1] if i else None
            if prev is None or (prev.type == tokenize.OP and prev.string not in ")]}"):
                continue
            out.append((depth + 10, tok.start[1], tok.start[1]))
    return out


def _split(text, pad):
    indent = " " * (pad + 4)
    cuts = _breaks(text)
    out, start, prefix = [], 0, " " * pad
    while len(prefix) + len(text) - start > WIDTH:
        room = [(rank, cut) for rank, cut, _ in cuts if start < cut and len(prefix) + cut - start <= WIDTH
                and cut - start >= 12]
        if not room:
            return None
        # Prefer a break that leaves both halves balanced over a shallow one near the start.
        best = min(rank for rank, _ in room)
        cut = max(c for rank, c in room if rank == best)
        if cut - start < (WIDTH - len(prefix)) // 2:
            cut = max(c for _, c in room)
        out.append(prefix + text[start:cut].rstrip())
        start = cut
        while start < len(text) and text[start] == " ":
            start += 1
        prefix = indent
    return out + [prefix + text[start:]]


def _bracketed(node):
    """The statement with its widest expression in parentheses, so it can break across lines."""
    def wrap(e):
        return "(" + ast.unparse(e) + ")"
    if isinstance(node, ast.Assert) and node.msg is None:
        return "assert " + wrap(node.test)
    if isinstance(node, ast.Return) and node.value is not None:
        return "return " + wrap(node.value)
    if isinstance(node, ast.Assign):
        return " = ".join(ast.unparse(t) for t in node.targets) + " = " + wrap(node.value)
    if isinstance(node, ast.AugAssign):
        head = ast.unparse(ast.AugAssign(target=node.target, op=node.op, value=ast.Name(id="Q")))[:-1]
        return head + wrap(node.value)
    return None


def _lines(text, pad, node=None):
    if pad + len(text) <= WIDTH:
        return [" " * pad + text]
    done = _split(text, pad)
    if done is None and node is not None:
        alt = _bracketed(node)
        done = _split(alt, pad) if alt else None
    return done or [" " * pad + text]


def _header(node):
    if isinstance(node, ast.If):
        return f"if {ast.unparse(node.test)}:"
    if isinstance(node, ast.While):
        return f"while {ast.unparse(node.test)}:"
    if isinstance(node, ast.For):
        return f"for {ast.unparse(node.target)} in {ast.unparse(node.iter)}:"
    if isinstance(node, ast.FunctionDef):
        return ast.unparse(node).split("\n", 1)[0]
    return None


def _wrapped_header(node, head, pad):
    if pad + len(head) <= WIDTH:
        return [" " * pad + head]
    if isinstance(node, (ast.If, ast.While)):
        word = head.split(" ", 1)[0]
        return _split(f"{word} ({ast.unparse(node.test)}):", pad) or [" " * pad + head]
    return _lines(head, pad)


def _text(node):
    text = ast.unparse(node)
    if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.value, ast.Tuple) \
            and len(node.value.elts) > 1:
        target = node.targets[0]
        left = ", ".join(ast.unparse(e) for e in target.elts) if isinstance(target, ast.Tuple) and len(
            target.elts) > 1 else ast.unparse(target)
        text = f"{left} = {', '.join(ast.unparse(e) for e in node.value.elts)}"
    return text


def _simple(node):
    return isinstance(node, _SIMPLE) and "\n" not in ast.unparse(node)


class _Layout:
    def __init__(self, indent=4, inline=0, pairs=False, setup=False, drive=False):
        self.indent, self.inline, self.pairs, self.setup, self.drive = indent, inline, pairs, setup, drive

    def body(self, nodes, pad):
        out, i = [], 0
        while i < len(nodes):
            node = nodes[i]
            nxt = nodes[i + 1] if i + 1 < len(nodes) else None
            if _simple(node):
                text = _text(node)
                if nxt is not None and _simple(nxt) and self._joinable(node, nxt, pad):
                    joined = f"{text}; {_text(nxt)}"
                    if pad + len(joined) <= WIDTH:
                        out.append(" " * pad + joined)
                        i += 2
                        continue
                out += _lines(text, pad, node)
            else:
                out += self.compound(node, pad)
            i += 1
        return out

    def _joinable(self, a, b, pad):
        if self.pairs and isinstance(a, _SETUP) and isinstance(b, _EXIT):
            return True
        if self.drive and pad == 0 and isinstance(a, (ast.Assign, ast.Expr)) and isinstance(b, ast.Assert):
            return True  # A step of the test script beside the check of its effect.
        if self.drive and pad and isinstance(a, _SETUP) and isinstance(b, _SETUP):
            return True
        return self.setup and isinstance(a, ast.Assign) and isinstance(b, ast.Assign) and _initial(a) and _initial(b)

    def _one_line(self, head, nodes, pad):
        if not self.inline or not all(_simple(n) for n in nodes):
            return None
        ok = len(nodes) == 1 or (self.inline > 1 and len(nodes) == 2 and isinstance(nodes[0], _SETUP)
                                 and isinstance(nodes[1], _EXIT)) or (
            self.drive and len(nodes) == 3 and all(isinstance(n, _SETUP) for n in nodes[:2])
            and isinstance(nodes[2], _EXIT))
        line = " " * pad + head + " " + "; ".join(_text(n) for n in nodes)
        return [line] if ok and len(line) <= WIDTH else None

    def suite(self, node, head, nodes, pad):
        return self._one_line(head, nodes, pad) or (_wrapped_header(node, head, pad) + self.body(nodes, pad + self.indent))

    def compound(self, node, pad, head=None):
        head = head or _header(node)
        if head is None:
            return [" " * pad + x for x in ast.unparse(node).splitlines()]
        out = self.suite(node, head, node.body, pad)
        rest = getattr(node, "orelse", [])
        if rest:
            if isinstance(node, ast.If) and len(rest) == 1 and isinstance(rest[0], ast.If):
                out += self.compound(rest[0], pad, "el" + _header(rest[0]))
            else:
                out += self.suite(None, "else:", rest, pad)
        return out


def _initial(node):
    """An assignment of fresh setup data to one plain name."""
    if len(node.targets) != 1 or not isinstance(node.targets[0], ast.Name):
        return False
    v = node.value
    if isinstance(v, (ast.Dict, ast.List, ast.Set, ast.Tuple)):
        return True
    return isinstance(v, ast.Call) and (getattr(v.func, "attr", None) or getattr(v.func, "id", "")) in (
        "deque", "defaultdict", "Counter", "set", "dict", "list")


# Least invasive first.
_STYLES = (
    dict(),
    dict(inline=1),
    dict(inline=1, pairs=True),
    dict(inline=2, pairs=True),
    dict(inline=2, pairs=True, setup=True),
    dict(indent=2, inline=1, pairs=True),
    dict(indent=2, inline=2, pairs=True),
    dict(indent=2, inline=2, pairs=True, setup=True),
    dict(inline=2, pairs=True, setup=True, drive=True),
    dict(indent=2, inline=2, pairs=True, setup=True, drive=True),
)


def render(tree):
    """The most readable layout of a tree that fits, or None."""
    want = ast.dump(tree)
    for style in _STYLES:
        try:
            text = "\n".join(_Layout(**style).body(tree.body, 0))
            if fits(text) and ast.dump(ast.parse(text)) == want:
                return text
        except (SyntaxError, ValueError, RecursionError, AttributeError, TypeError):
            continue
    return None


def compact(source):
    """The same program laid out within the limits, or ''."""
    try:
        tree = ast.parse(source)
    except (SyntaxError, ValueError, RecursionError):
        return ""
    return (render(tree) or "") if tree.body else ""


def excess(source, tree=None):
    """How far the tightest readable layout is over the limits, as guidance for a rewrite."""
    try:
        tree = tree if tree is not None else ast.parse(source)
        tree = ([tree] + list(rewrites(tree)))[-1]
        lines = _Layout(**_STYLES[-1]).body(tree.body, 0)
    except (SyntaxError, ValueError, RecursionError):
        return ""
    over = len(lines) - LINES
    wide = [x for x in lines if len(x) > WIDTH]
    parts = []
    if over > 0:
        parts.append(f"Even after the server compacted it, the example needs {len(lines)} lines; remove at least "
                     f"{over} by simplifying the implementation (fewer branches, one state container, no temporary "
                     "variables) while keeping every assertion as its own statement.")
    if wide:
        parts.append(f"This line cannot be wrapped under {WIDTH + 1} characters: {wide[0].strip()[:90]}")
    return " ".join(parts)


# ------------------------------------------------------------------ equivalent rewrites

_PURE_CALLS = {"len", "sum", "min", "max", "abs", "round", "int", "float", "str", "bool", "sorted", "any", "all"}
_PURE_METHODS = {"count", "get", "index", "keys", "values", "items", "lower", "upper", "strip", "startswith",
                 "endswith", "find"}


def _pure(e):
    for n in ast.walk(e):
        if isinstance(n, ast.Call):
            f = n.func
            if not ((isinstance(f, ast.Name) and f.id in _PURE_CALLS)
                    or (isinstance(f, ast.Attribute) and f.attr in _PURE_METHODS)):
                return False
    return True


def _count(scope, name):
    return sum(isinstance(n, ast.Name) and n.id == name for n in ast.walk(scope))


class _Swap(ast.NodeTransformer):
    def __init__(self, name, value):
        self.name, self.value = name, value

    def visit_Name(self, node):
        return copy.deepcopy(self.value) if node.id == self.name else node


def _blocks(scope):
    for n in ast.walk(scope):
        for field in ("body", "orelse"):
            inner = getattr(n, field, None)
            if isinstance(inner, list) and inner and isinstance(inner[0], ast.stmt):
                yield inner


def _evaluated_once(stmt):
    """The part of a statement that runs exactly once, before any effect of the statement."""
    if isinstance(stmt, (ast.If, ast.Return)):
        return "test" if isinstance(stmt, ast.If) else "value"
    if isinstance(stmt, ast.Assign) and all(isinstance(t, ast.Name) for t in stmt.targets):
        return "value"
    return None


def _inline(tree):
    changed = False
    for fn in [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)]:
        if any(isinstance(n, (ast.Lambda, ast.FunctionDef, ast.comprehension)) and n is not fn for n in ast.walk(fn)):
            continue
        params = {a.arg for a in fn.args.args}
        for nodes in list(_blocks(fn)):
            i = 0
            while i + 1 < len(nodes):
                a, b = nodes[i], nodes[i + 1]
                field = _evaluated_once(b)
                expr = getattr(b, field, None) if field else None
                if (isinstance(a, ast.Assign) and len(a.targets) == 1 and isinstance(a.targets[0], ast.Name)
                        and expr is not None and a.targets[0].id not in params
                        and _count(fn, a.targets[0].id) == 2 and _count(expr, a.targets[0].id) == 1
                        and _pure(a.value) and _pure(expr)):
                    setattr(b, field, _Swap(a.targets[0].id, a.value).visit(expr))
                    del nodes[i]
                    changed = True
                    continue
                i += 1
    return changed


def _fold(tree):
    """`if c: return x` followed by `return y`, and two-way assignments, become conditional expressions."""
    changed = False

    def single(nodes):
        return nodes[0] if len(nodes) == 1 else None

    def same_target(a, b):
        return (isinstance(a, ast.Assign) and isinstance(b, ast.Assign) and len(a.targets) == len(b.targets) == 1
                and ast.dump(a.targets[0]) == ast.dump(b.targets[0]) and _pure(a.targets[0]))

    for nodes in list(_blocks(tree)):
        i = 0
        while i < len(nodes):
            s = nodes[i]
            if isinstance(s, ast.If) and not isinstance(s.test, ast.IfExp):
                a, b = single(s.body), single(s.orelse)
                if b is not None and same_target(a, b):
                    nodes[i] = ast.Assign(targets=a.targets, value=ast.IfExp(s.test, a.value, b.value))
                    changed = True
                elif isinstance(a, ast.Return) and a.value is not None:
                    if isinstance(b, ast.Return) and b.value is not None:
                        nodes[i] = ast.Return(ast.IfExp(s.test, a.value, b.value))
                        changed = True
                    elif not s.orelse and i + 1 == len(nodes) - 1 and isinstance(nodes[i + 1], ast.Return) \
                            and nodes[i + 1].value is not None and not isinstance(nodes[i + 1].value, ast.IfExp):
                        nodes[i:i + 2] = [ast.Return(ast.IfExp(s.test, a.value, nodes[i + 1].value))]
                        changed = True
            i += 1
    return changed


def _direct_imports(tree):
    """`import collections` with one member used becomes `from collections import deque`."""
    changed = False
    for idx, node in enumerate(tree.body):
        if not isinstance(node, ast.Import) or len(node.names) != 1 or node.names[0].asname:
            continue
        mod = node.names[0].name
        uses = [n for n in ast.walk(tree) if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name)
                and n.value.id == mod]
        members = {u.attr for u in uses}
        if len(members) != 1 or len(uses) != _count(tree, mod):
            continue
        member = members.pop()
        if _count(tree, member) or any(getattr(n, "arg", getattr(n, "name", None)) == member for n in ast.walk(tree)):
            continue

        class Direct(ast.NodeTransformer):
            def visit_Attribute(self, n):
                if isinstance(n.value, ast.Name) and n.value.id == mod:
                    return ast.Name(id=member, ctx=ast.Load())
                return self.generic_visit(n)
        Direct().visit(tree)
        tree.body[idx] = ast.ImportFrom(module=mod, names=[ast.alias(name=member)], level=0)
        changed = True
    return changed


def assertions(tree):
    return [ast.dump(n) for n in ast.walk(tree) if isinstance(n, ast.Assert)]


def rewrites(tree):
    """Equivalent, shorter trees. Each keeps every assertion unchanged."""
    want = sorted(assertions(tree))
    current = copy.deepcopy(tree)
    for step in (_inline, _fold, _direct_imports):
        current = copy.deepcopy(current)
        if step(current):
            ast.fix_missing_locations(current)
            if sorted(assertions(current)) == want:
                yield current


def behaviour(source):
    """What running a program observably does: output, checks, calls and final state."""
    from .code_evidence import Interpreter, _Function, _Module

    class Trace(Interpreter):
        def __init__(self):
            super().__init__(record_assertions=True)
            self.calls = []

        def call(self, fn, args, kwargs):
            out = super().call(fn, args, kwargs)
            if isinstance(fn.node, ast.FunctionDef):
                self.calls.append((fn.name, show(out)))
            return out

    def show(v):
        if isinstance(v, _Function):
            return "fn:" + v.name
        if isinstance(v, _Module) or callable(v):
            return "builtin"
        return repr(v)

    try:
        trace, env = Trace(), {}
        trace.block(ast.parse(source).body, env)
    except Exception:
        return None
    return (trace.output, trace.assertions, [r["passed"] for r in trace.assertion_records], trace.calls,
            sorted((k, show(v)) for k, v in env.items()))


# ------------------------------------------------------------------ safe normalisation

def renamed_discards(source):
    """The source with each unused `_` loop variable given a plain name, or the source unchanged."""
    if "_" not in source:
        return source
    try:
        tree = ast.parse(source)
    except (SyntaxError, ValueError, RecursionError):
        return source
    names = [n for n in ast.walk(tree) if isinstance(n, ast.Name) and n.id == "_"]
    if not names or any(not isinstance(n.ctx, ast.Store) for n in names):
        return source
    targets = [x for n in ast.walk(tree) if isinstance(n, (ast.For, ast.comprehension))
               for x in ast.walk(n.target) if isinstance(x, ast.Name) and x.id == "_"]
    if len(targets) != len(names):
        return source
    taken = {getattr(n, "id", None) or getattr(n, "arg", None) or getattr(n, "name", None)
             or getattr(n, "asname", None) for n in ast.walk(tree)}
    taken |= {n.asname for n in ast.walk(tree) if isinstance(n, ast.alias)}
    fresh = next((c for c in "ijkmnxyz" if c not in taken), None)
    if fresh is None:
        return source
    lines = [line.encode("utf8") for line in source.splitlines(keepends=True)]
    for n in targets:
        line = lines[n.lineno - 1]
        if line[n.col_offset:n.end_col_offset] != b"_":
            return source
        lines[n.lineno - 1] = line[:n.col_offset] + fresh.encode() + line[n.end_col_offset:]
    return b"".join(lines).decode("utf8")


def crowded_assertions(source):
    """Whether two assertion statements start on one line."""
    if source.count("assert") < 2 or ";" not in source:
        return False
    try:
        rows = [n.lineno for n in ast.walk(ast.parse(source)) if isinstance(n, ast.Assert)]
    except (SyntaxError, ValueError, RecursionError):
        return False
    return len(rows) != len(set(rows))
