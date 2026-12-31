"""Algorithm demonstrations use ordinary Python idioms inside the restricted interpreter."""

import pytest

from portal.pdf_engine import academic_plan
from portal.pdf_engine.code_evidence import check_code, demonstration_issue
from tests.test_v15_academic import ENTRIES, SECTIONS, planning_answer

HEAP_DIJKSTRA = """import heapq
def dijkstra(graph, source):
    dist = {node: float("inf") for node in graph}
    dist[source] = 0
    queue = [(0, source)]
    while queue:
        d, u = heapq.heappop(queue)
        if d > dist[u]:
            continue
        for v, w in graph[u]:
            if d + w < dist[v]:
                dist[v] = d + w
                heapq.heappush(queue, (dist[v], v))
    return dist
g = {"A": [("B", 4), ("C", 1)], "B": [("D", 1)], "C": [("B", 2)], "D": []}
assert dijkstra(g, "A") == {"A": 0, "B": 3, "C": 1, "D": 4}"""

# The live run 15 plan selected the next vertex with a lambda key and built
# distances with a dict comprehension.
ARRAY_DIJKSTRA = """def shortest(g, s):
 r = {n: 9e9 for n in g}
 r[s] = 0
 v = set()
 while len(v) < len(g):
  u = min((n for n in g if n not in v), key=lambda x: r[x])
  v.add(u)
  for n, w in g[u]:
   if r[u] + w < r[n]: r[n] = r[u] + w
 return r
g = {"A": [("B", 4), ("C", 1)], "B": [], "C": [("B", 2)]}
assert shortest(g, "A") == {"A": 0, "B": 3, "C": 1}"""


@pytest.mark.parametrize("source", [HEAP_DIJKSTRA, ARRAY_DIJKSTRA])
def test_standard_dijkstra_implementations_are_verified(source):
    assert demonstration_issue(source) == ""
    assert check_code(source)["status"] == "executed"


def test_dijkstra_plan_is_accepted_with_heap_priority_queue():
    plan = academic_plan.validate(
        planning_answer(code={"language": "Python", "source": HEAP_DIJKSTRA}),
        SECTIONS, ENTRIES, "Dijkstra's Algorithm for Shortest Paths", ["software"],
    )
    assert plan["code"]["status"] == "executed"


def test_incorrect_algorithm_result_still_fails():
    wrong = HEAP_DIJKSTRA.replace('"B": 3', '"B": 4')
    assert check_code(wrong)["status"] == "failed"
    assert demonstration_issue(wrong)


@pytest.mark.parametrize("source", [
    "from collections import deque, defaultdict, Counter\n"
    "q = deque([1, 2])\nq.appendleft(0)\nadj = defaultdict(list)\nadj['a'].append(1)\n"
    "c = Counter('abca')\nassert q.popleft() == 0 and adj['a'] == [1] and c.most_common(1) == [('a', 2)]",
    "import math\nassert math.isclose(math.log2(8), 3) and math.inf > 10 ** 9",
    "words = ['bb', 'a', 'ccc']\nwords.sort(key=len)\nassert words == ['a', 'bb', 'ccc']",
    "pairs = sorted({'x': 2, 'y': 1}.items(), key=lambda kv: kv[1])\nassert pairs[0] == ('y', 1)",
    "bits = 0\nfor i in (1, 3):\n    bits |= 1 << i\nassert bits == 10 and f'{bits:04b}' == '1010'",
    "squares = {n: n * n for n in range(4)}\nassert list(map(lambda n: squares[n], [2, 3])) == [4, 9]",
])
def test_common_safe_idioms_are_supported(source):
    assert check_code(source)["status"] == "executed", source
    assert demonstration_issue(source) == ""


@pytest.mark.parametrize("source", [
    "import os\nassert os.getcwd()",
    "import heapq\nassert heapq.__dict__",
    "from math import *\nassert pi",
    "f = lambda: open('x', 'w')\nf()\nassert True",
    "x = (1).__class__\nassert x",
    "from collections import defaultdict\nd = defaultdict(lambda: 0)\nassert d",
    "assert f'{1:>100000}'",
    "assert 2 << 100000",
    "import math\nassert math.factorial(100000)",
])
def test_unsafe_or_unbounded_code_is_not_executed(source):
    assert check_code(source)["status"] == "not-executed", source
