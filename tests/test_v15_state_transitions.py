"""Independent state-transition tables for recovered guards, run only in the restricted interpreter."""

import ast
import collections
import copy
import itertools
import json
from pathlib import Path

import pytest

from portal.pdf_engine import academic_plan as plan
from portal.pdf_engine import code_boundaries, code_layout
from portal.pdf_engine.code_evidence import Interpreter, _Function, check_code, static_issue

FIXTURES = Path(__file__).parent / "fixtures"
CASE = json.loads((FIXTURES / "live9e_code_recovery.json").read_text(encoding="utf8"))
GOOD = json.loads((FIXTURES / "live9e_aligned.json").read_text(encoding="utf8"))["code"]["source"]

# Vocabulary of each recorded example: (pass, fail, trip, block, fixed, reopen, key, half).
A = ("OK", "FAIL", "OPENED", "REJECT", "FIXED", "REOPEN", "s", "HALF")
B = ("PASS", "FAIL", "OPENED", "BLOCKED", "FIXED", "REOPEN", "s", "HALF")
WORDS = [A, A, A, A, B, B, B, B]


class Machine:
    """One instance of the example's function, driven through the restricted interpreter."""

    def __init__(self, source):
        tree = ast.parse(source)
        assert not static_issue(tree)
        self.interp, self.env = Interpreter(), {}
        setup = []
        for stmt in tree.body:
            if isinstance(stmt, ast.Assert):
                break
            setup.append(stmt)
        self.interp.block(setup, self.env)
        self.fn = next(v for v in self.env.values() if isinstance(v, _Function))
        call = next(n for n in ast.walk(tree) if isinstance(n, ast.Call) and getattr(n.func, "id", "") == self.fn.name)
        self.args = [None if isinstance(a, ast.Constant) or a.id not in self.env else self.env[a.id]
                     for a in call.args]
        self.state = next(a for a in self.args if isinstance(a, dict))
        self.window = next((a for a in self.args if isinstance(a, collections.deque)), None)

    def call(self, ok):
        self.interp = Interpreter()
        return self.interp.call(self.fn, [ok] + self.args[1:], {})

    def snapshot(self):
        return copy.deepcopy(self.args[1:])


class Reference:
    """The intended breaker, written independently of every generated example."""

    def __init__(self, k, size, words):
        self.k, self.size, self.w = k, size, words
        self.mode, self.hist = "closed", []

    def force(self):
        self.mode = "half"

    def call(self, ok):
        ok_, fail, trip, block, fixed, reopen = self.w[:6]
        if self.mode == "open":
            return block
        if self.mode == "half":
            self.mode = "closed" if ok else "open"
            if ok:
                self.hist = []
            return fixed if ok else reopen
        self.hist = (self.hist + [ok])[-self.size:] if self.size else self.hist + [ok]
        if self.hist.count(False) >= self.k:
            self.mode = "open"
            return trip
        return ok_ if ok else fail


def recovered(i):
    return plan.recover_code(CASE["repairs"][i], None)


class Pair:
    def __init__(self, source, k, size, words):
        self.m, self.r = Machine(source), Reference(k, size, words)
        self.key, self.half, self.size = words[6], words[7], size
        self.names = {"closed": "CLOSED", "open": "OPEN", "half": self.half}

    def force(self):
        self.m.state[self.key] = self.half
        self.r.force()

    def step(self, ok):
        before = self.m.snapshot()
        blocked = self.r.mode == "open"
        got, want = self.m.call(ok), self.r.call(ok)
        assert got == want
        assert self.m.state[self.key] == self.names[self.r.mode]
        if blocked:
            assert self.m.snapshot() == before
        if self.r.mode == "closed":
            if self.size:
                assert len(self.m.window) == len(self.r.hist)
            else:
                assert self.m.state["n"] == self.r.hist.count(False)
        return got

    def run(self, script):
        out = []
        for c in script:
            if c == "H":
                self.force()
            else:
                out.append(self.step(c == "S"))
        return out


SCRIPTS = {
    "below threshold": "FF",
    "at threshold": "FFF",
    "mixed": "FSFSF",
    "eviction": "FFSSSSFF",
    "eviction then trip": "FFSSSSFFF",
    "blocked": "FFFSSFF",
    "failed probe": "FFFHFS",
    "successful probe": "FFFHS",
    "first call after recovery": "FFFHSF",
    "fresh threshold": "FFFHSFFF",
    "repeated cycles": "FFFHSFFFHFHSFFFHSF",
}


@pytest.mark.parametrize("name", SCRIPTS)
@pytest.mark.parametrize("i", range(8))
def test_recovered_window_breakers_follow_the_table(i, name):
    Pair(recovered(i), 3, 5, WORDS[i]).run(SCRIPTS[name])


def test_explicit_table_for_one_cycle():
    m = Machine(recovered(0))
    table = [(False, "FAIL", "CLOSED", 1), (False, "FAIL", "CLOSED", 2), (False, "OPENED", "OPEN", 3),
             (True, "REJECT", "OPEN", 3), (None, None, "HALF", 3), (True, "FIXED", "CLOSED", 0),
             (False, "FAIL", "CLOSED", 1)]
    for ok, want, mode, held in table:
        if ok is None:
            m.state["s"] = "HALF"
        else:
            assert m.call(ok) == want
        assert (m.state["s"], len(m.window)) == (mode, held)


@pytest.mark.parametrize("i", [0, 5])
def test_every_short_sequence_matches(i):
    source = recovered(i)
    for seq in itertools.product("FS", repeat=6):
        Pair(source, 3, 5, WORDS[i]).run("".join(seq) + "FFFHS" + "".join(seq[:4]))


def test_unrepaired_original_violates_the_table():
    with pytest.raises(AssertionError):
        Pair(CASE["repairs"][0], 3, 5, A).run("FFFHSF")


G = ("SUCCESS", "FAILURE", "OPENED", "REJECTED", "RECOVERED", "RE-OPENED", "s", "HALF-OPEN")


@pytest.mark.parametrize("script", [
    "F" * 9, "F" * 10, "FS" * 10, "F" * 5 + "S" * 60 + "F" * 5, "F" * 10 + "SFS", "F" * 10 + "HFS",
    "F" * 10 + "HSF", "F" * 10 + "HS" + "F" * 10, ("F" * 10 + "HFHS") * 3,
])
def test_aligned_breaker_follows_the_accumulation_table(script):
    Pair(GOOD, 10, 0, G).run(script)


@pytest.mark.parametrize("source,k,size,words", [(recovered(1), 3, 5, A), (GOOD, 10, 0, G)])
def test_instances_are_isolated(source, k, size, words):
    one, two = Pair(source, k, size, words), Pair(source, k, size, words)
    # Share one interpreter environment so hidden global state would show.
    two.m.fn = one.m.fn
    untouched = two.m.snapshot()
    one.run("F" * k + "HS" + "F" * k)
    assert two.m.snapshot() == untouched
    two.run("F" * k)


@pytest.mark.parametrize("i", range(8))
def test_full_boundary_suite_accepts_recovered_examples(i):
    out = recovered(i)
    assert check_code(out)["status"] == "executed"
    assert code_boundaries._check(out) == ""


def test_structural_rewrite_matches_the_original_table():
    source = ("def door(push, d):\n    n = d['n']\n    if n > 2:\n        return 'stuck'\n    d['n'] = n + push\n"
              "    if d['n'] == 0:\n        return 'idle'\n    return 'moved'")
    tree = ast.parse(source)
    shorter = list(code_layout.rewrites(tree))[-1]
    for seq in itertools.product((0, 1), repeat=5):
        traces = []
        for body in (tree, shorter):
            interp, env, d, seen = Interpreter(), {}, {"n": 0}, []
            interp.block(body.body, env)
            for push in seq:
                seen.append((interp.call(env["door"], [push, d], {}), dict(d)))
            traces.append(seen)
        assert traces[0] == traces[1]


ODOMETER = """def drive(moving, car):
    if moving:
        car['km'] += 1
        car['mode'] = 'moving' if car['km'] < 3 else 'touring'
    else:
        car['mode'] = 'parked'
    return car['km']
c = {'mode': 'parked', 'km': 0}
assert [drive(True, c) for i in range(3)] == [1, 2, 3]
assert drive(False, c) == 3
assert drive(True, c) == 4"""


def test_legitimately_persistent_counter_is_kept():
    assert code_boundaries.boundary_issue(ODOMETER) == ""
    assert plan.recover_code(ODOMETER, None) == ODOMETER
    m = Machine(ODOMETER)
    table = [(True, 1, "moving"), (True, 2, "moving"), (True, 3, "touring"), (False, 3, "parked"),
             (True, 4, "touring")]
    for moving, km, mode in table:
        assert m.call(moving) == km and m.state == {"mode": mode, "km": km}
