import asyncio
from unittest.mock import AsyncMock

from portal.pdf_engine import evidence, foundational_equations, provenance


def test_foundational_symbolic_equations_are_reviewed_and_recorded():
    good = "d(v) = min(d(v), d(u) + w(u, v))"
    bad = "d(v) = d(u) - w(u, v)"
    numeric = "P = 450"
    plan = {
        "abstract": [],
        "body": [("Method", "", [
            ("p", "Relaxation retains the shorter of the current distance and the distance through an adjacent vertex."),
            ("eq", good),
            ("eq", bad),
            ("eq", numeric),
        ])],
        "refs": [],
    }
    contract = {"topic": "Shortest paths", "disciplines": ["software"], "standardEquations": [], "sources": []}
    call = AsyncMock(return_value={"equations": [
        {"id": "0", "approved": True, "name": "Edge relaxation",
         "explanation": "d is the current distance and w is the edge weight; Dijkstra requires nonnegative weights."},
        {"id": "1", "approved": False, "name": "Incorrect relaxation",
         "explanation": "Subtracting the edge weight does not compute the path distance."},
    ]})
    asyncio.run(foundational_equations.verify(plan, contract, "", "", call))
    assert len(call.await_args.args[1]["equations"]) == 2
    assert [b[1] for b in plan["body"][0][2] if b[0] == "eq"] == [good]
    assert evidence.equation_key(good) in evidence.allowed_equations(contract)
    token = evidence.active.set(contract)
    try:
        provenance.verify_claims(plan, "", "")
    finally:
        evidence.active.reset(token)


def test_documented_equations_do_not_need_another_review():
    plan = {"abstract": [], "body": [("Method", "", [("eq", "F = m a")])], "refs": []}
    call = AsyncMock()
    asyncio.run(foundational_equations.verify(
        plan, {"standardEquations": [{"equation": "F = m a"}]}, "", "", call,
    ))
    call.assert_not_awaited()
