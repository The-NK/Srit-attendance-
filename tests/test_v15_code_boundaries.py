"""Generated examples face server-executed boundary checks while they are planned."""

import asyncio
import copy

import pytest

from portal.pdf_engine import academic_plan
from portal.pdf_engine.code_boundaries import boundary_issue
from portal.pdf_engine.code_evidence import demonstration_issue
from tests.test_v15_academic import ENTRIES, SECTIONS, planning_answer

BUCKET = """def allow(b, rate, cap, now, cost):
    elapsed = max(0, now - b['ts'])
    b['tokens'] = min(cap, b['tokens'] + elapsed * rate)
    b['ts'] = now
    if b['tokens'] >= cost:
        b['tokens'] -= cost
        return True
    return False
s = {'tokens': 5.0, 'ts': 0.0}
r, c = 100.0, 500.0
assert allow(s, r, c, 0, 1) is True
assert s['tokens'] == 4.0
assert allow(s, r, c, 1, 5) is True"""
FIXED_BUCKET = BUCKET.replace("b['ts'] = now", "b['ts'] = max(b['ts'], now)")

SEARCH = """def binary_search(xs, x):
    lo, hi = 0, len(xs) - 1
    while lo <= hi:
        mid = (lo + hi) // 2
        if xs[mid] == x: return mid
        if xs[mid] < x: lo = mid + 1
        else: hi = mid - 1
    return -1
assert binary_search([1, 3, 5, 7, 9], 5) == 2"""

SORT = """def quick_sort(xs):
    if len(xs) <= 1: return xs
    p = xs[0]
    return quick_sort([x for x in xs[1:] if x < p]) + [p] + quick_sort(
        [x for x in xs[1:] if x >= p])
assert quick_sort([3, 1, 2]) == [1, 2, 3]"""

BATCH = """def simulate(arrivals, cap):
    tokens, last, ok = cap, 0, 0
    for t in arrivals:
        tokens = min(cap, tokens + max(0, t - last))
        last = t
        if tokens >= 1:
            tokens -= 1
            ok += 1
    return ok
assert simulate([0, 0, 2, 4], 1) == 3"""

DEFECTS = {
    "token bucket": (BUCKET, "backwards"),
    "batch limiter": (BATCH, "backwards"),
    "sequence numbers": ("""def receive(peer, seq):
    gap = max(0, seq - peer['seq'])
    peer['seq'] = seq
    peer['seen'] += gap
    return gap
p = {'seq': 0, 'seen': 0}
assert receive(p, 3) == 3""", "backwards"),
    "returned clock state": ("""def refill(level, now, last):
    level = min(10, level + max(0, now - last))
    return level, now
assert refill(2, 5, 3) == (4, 5)""", "backwards"),
    "unconstrained assertion": ("""def total(xs):
    return sum(xs)
assert total([1, 2]) == total([1, 2])""", "every assertion"),
    "unrelated assertion": ("def sq(x):\n    return x * x\nsq(3)\nassert 2 + 2 == 4", "every assertion"),
    "endless search": (SEARCH.replace("lo = mid + 1", "lo = mid"), "never terminates"),
    "endless on duplicates": ("""def drain(xs):
    xs = list(xs)
    out = []
    while xs:
        if len(xs) == 1 or xs[0] != xs[1]:
            out.append(xs.pop(0))
    return out
assert drain([1, 2]) == [1, 2]""", "never terminates"),
    "endless recursion": ("""def fact(n):
    if n == 5: return 120
    if n > 1: return n * fact(n - 1)
    return fact(n)
assert fact(5) == 120""", "never terminates"),
    "sort drops duplicates": (SORT.replace("x >= p", "x > p"), "same elements in order"),
    "search misses last": (SEARCH.replace("hi = 0, len(xs) - 1", "hi = 0, len(xs) - 2"), "index 4"),
    "unstable normalization": ("""def normalize(text):
    return text.strip() + '!'
assert normalize(' a ') == 'a!'""", "own output"),
}

SOUND = {
    "fixed bucket": FIXED_BUCKET,
    "guarded bucket": BUCKET.replace("    elapsed", "    if now < b['ts']: return False\n    elapsed"),
    "fixed batch": BATCH.replace("last = t", "last = max(last, t)"),
    "search": SEARCH,
    "sort": SORT,
    "lower bound": """def bisect_left(xs, x):
    lo, hi = 0, len(xs)
    while lo < hi:
        mid = (lo + hi) // 2
        if xs[mid] < x: lo = mid + 1
        else: hi = mid
    return lo
assert bisect_left([1, 3, 5], 3) == 1""",
    "collatz": """def collatz(n):
    steps = 0
    while n != 1:
        n = n // 2 if n % 2 == 0 else 3 * n + 1
        steps += 1
    return steps
assert collatz(6) == 8""",
    "step precondition": """def climb(goal, stride):
    pos = 0
    while pos < goal:
        pos += stride
    return pos
assert climb(10, 3) == 12""",
    "previous reading": """def change(state, value):
    diff = value - state['prev']
    state['prev'] = value
    return diff
s = {'prev': 2}
assert change(s, 5) == 3""",
    "mean needs input": "def mean(xs):\n    return sum(xs) / len(xs)\nassert mean([2, 4]) == 3",
    "none result": "def nothing(xs):\n    return None if not xs else xs[0]\nassert nothing([]) is None",
    "range assertion": "def ratio(a, b):\n    return a / b\nassert 0 < ratio(1, 4) < 1",
    "harness": """def add(a, b):
    return a + b
def check():
    assert add(2, 3) == 5
check()""",
    "counter state": "def bump(s):\n    s[0] += 1\n    return s[0]\ns = [0]\nassert bump(s) == 1",
    "memo": """def fib(n, memo):
    if n < 2: return n
    if n not in memo: memo[n] = fib(n - 1, memo) + fib(n - 2, memo)
    return memo[n]
assert fib(10, {}) == 55""",
    "nested loops": """def pairs(xs):
    n = 0
    for x in xs:
        while False:
            n += 1
        n += x
    return n
assert pairs([1, 2]) == 3""",
    "newton": """def root(x):
    g = x
    while abs(g * g - x) > 1e-6:
        g = (g + x / g) / 2
    return round(g, 3)
assert root(9.0) == 3.0""",
    "no functions": "values = [3, 1, 2]\nassert sorted(values) == [1, 2, 3]",
}


@pytest.mark.parametrize("name", DEFECTS)
def test_defects_are_rejected_with_actionable_messages(name):
    source, reason = DEFECTS[name]
    assert demonstration_issue(source) == ""
    issue = boundary_issue(source)
    assert issue.startswith("Boundary check failed:") and reason in issue


@pytest.mark.parametrize("name", SOUND)
def test_sound_examples_pass(name):
    assert demonstration_issue(SOUND[name]) == ""
    assert boundary_issue(SOUND[name]) == ""


def test_only_planning_applies_boundary_checks():
    assert academic_plan.code_issue(BUCKET, None) == ""
    assert "backwards" in academic_plan.code_issue(BUCKET, None, planning=True)


def test_validate_routes_defects_to_code_repair():
    answer = planning_answer(code={"language": "Python", "source": BUCKET})
    with pytest.raises(academic_plan.CodeIssue, match="backwards"):
        academic_plan.validate(answer, SECTIONS, ENTRIES, "Token bucket", ["software"])
    answer = planning_answer(code={"language": "Python", "source": FIXED_BUCKET})
    plan = academic_plan.validate(answer, SECTIONS, ENTRIES, "Token bucket", ["software"])
    assert plan["code"]["status"] == "executed"


def test_repair_loop_reports_and_fixes_the_defect():
    prompts = []

    async def call(prompt, payload):
        prompts.append(prompt)
        return {"code": {"language": "Python", "source": FIXED_BUCKET}}

    plan = dict(code={"language": "Python", "source": BUCKET}, analysis=None, disciplines=["software"])
    fixed = asyncio.run(academic_plan.repair_saved_code(copy.deepcopy(plan), {"input": "Limiter"}, call, "x"))
    assert fixed["code"]["source"] == FIXED_BUCKET
    assert "max(b['ts'], now)" in prompts[0]
