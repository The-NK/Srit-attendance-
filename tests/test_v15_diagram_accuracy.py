import copy

import pytest

from portal.pdf_engine import diagram_semantics as ds
from portal.pdf_engine.academic import graph


def g(labels, edges, title=""):
    out = {"nodes": [{"id": f"n{i}", "label": x} for i, x in enumerate(labels)],
           "edges": [dict({"from": f"n{e[0]}", "to": f"n{e[1]}", "type": e[2]},
                          **({"label": e[3]} if len(e) > 3 else {})) for e in edges]}
    if title:
        out["title"] = title
    return out


def chain(labels, kind, title=""):
    return g(labels, [(i, i + 1, kind) for i in range(len(labels) - 1)], title)


def types(data):
    return [e["type"] for e in data["edges"]]


def issues(kind, data, *args):
    return " | ".join(ds.diagram_issues(kind, data, *args))


BUCKET = g(["Incoming Request", "Token Bucket State", "Token Generator", "Process Request", "Rate Limit Error"],
           [(0, 1, "flow"), (2, 1, "power"), (1, 3, "relation"), (1, 4, "relation"), (3, 2, "feedback")],
           "Token Bucket Flow Architecture")
BUCKET_METHOD = "A system-level analysis of token replenishment and consumption rates."
BUCKET_PROSE = ("The token bucket algorithm operates by filling a virtual bucket with tokens at a constant "
                "replenishment rate. Each incoming API request requires the consumption of a token.")


def test_live_token_bucket_is_repaired_through_existing_entry_point():
    before = copy.deepcopy(BUCKET)
    out, removed = ds.correct_edges(BUCKET, "Token bucket rate limiting", BUCKET_METHOD, BUCKET_PROSE)
    assert removed and BUCKET == before
    assert types(out) == ["flow", "data", "relation", "relation"]
    assert graph(out) == out


def test_feedback_into_independent_source_fails_even_with_other_loop_wording():
    prose = BUCKET_PROSE + " Clients may use iterative retries."
    assert "independent source" in issues("architecture", BUCKET, "", "Rate limiting", "", prose)
    out, removed = ds.correct_edges(BUCKET, "Rate limiting", "", prose)
    assert removed and "feedback" not in types(out)


def test_feedback_into_given_input_is_removed_but_real_loops_stay():
    bad = g(["Annual Demand", "Order Model", "Total Cost"], [(0, 1, "data"), (1, 2, "data"), (2, 0, "feedback")])
    assert "takes as given" in issues("architecture", bad, "", "Inventory", "Iterative search", "")
    good = g(["Setpoint", "Controller", "Plant"], [(0, 1, "data"), (1, 2, "data"), (2, 1, "feedback")])
    assert ds.correct_edges(good, "Motor control", "Closed-loop control", "") == (good, False)
    stock = g(["Supplier", "Inventory", "Sales"], [(0, 1, "flow"), (1, 2, "flow"), (1, 0, "feedback")])
    assert ds.correct_edges(stock, "Stock", "Reorder stock", "Sales trigger replenishment from the supplier.")[1] is False


@pytest.mark.parametrize("labels, kind, subject, want", [
    (["Token Generator", "Token Bucket State", "Request Handler"], "power", "", "data"),
    (["Client Request", "Load Balancer", "Session Cache"], "load", "", "data"),
    (["Parser", "Syntax Tree", "Code Generator"], "power", "Compiler design", "data"),
    (["Ingest", "Shuffle", "Reduce"], "power", "MapReduce algorithm", "data"),
    (["Parliament", "Tax Reform", "Public Opinion"], "power", "", "relation"),
    (["Political Power", "Voter Trust", "Election Turnout"], "load", "", "relation"),
    (["User Query", "Search Engine", "Ranked Results"], "energy", "", "data"),
    (["User Query", "Search Engine", "Ranked Results"], "fluid", "", "data"),
    (["Order Service", "Payment Service", "Invoice Log"], "material", "", "data"),
    (["River", "Reservoir", "Canal"], "data", "", "flow"),
])
def test_domain_inappropriate_edges(labels, kind, subject, want):
    data = chain(labels, kind)
    assert "does not fit" in issues("architecture", data, "", subject)
    out, _, repairs = ds.normalize_diagram("architecture", data, "", subject)
    assert repairs and types(out) == [want, want]
    assert ds.diagram_issues("architecture", out, "", subject) == []


@pytest.mark.parametrize("labels, kind, subject", [
    (["Utility Grid", "Main Switchboard", "Induction Motor"], "power", ""),
    (["Battery", "Server", "Cooling Fan"], "power", "Data center software"),
    (["UPS", "Database Server", "Router"], "power", "Database hosting"),
    (["PID Controller", "Heater Coil", "Thermistor"], "power", ""),
    (["Thermal Bath", "Reaction Vial", "Spectrophotometer"], "power", ""),
    (["A", "B", "C"], "power", ""),
    (["Deck", "Members", "Supports"], "load", ""),
    (["Ground Motion", "Isolation Interface", "Hospital Mass"], "load", ""),
    (["Raw Dataset", "Model Training", "Performance Metric"], "flow", "Machine learning"),
    (["Axial Load", "Design Check", "Column Section"], "data", ""),
    (["Water Tank", "Level Sensor", "Controller"], "data", ""),
])
def test_legitimate_edges_are_untouched(labels, kind, subject):
    data = chain(labels, kind)
    assert ds.diagram_issues("architecture", data, "", subject) == []
    assert ds.normalize_diagram("architecture", data, "", subject) == (data, "", [])


def test_alias_types_become_canonical_without_an_issue():
    data = chain(["Reservoir", "Main Pipe", "Water Tank"], "fluid")
    assert ds.diagram_issues("architecture", data) == []
    assert types(ds.normalize_diagram("architecture", data)[0]) == ["flow", "flow"]


ABC = ["Order Intake", "Credit Review", "Dispatch Desk"]


def test_self_loops_and_duplicates_are_dropped():
    data = g(ABC, [(0, 1, "data"), (1, 1, "data"), (0, 1, "data", "orders"), (1, 2, "data")])
    text = issues("architecture", data)
    assert "edge to itself" in text and "drawn twice" in text
    out = ds.normalize_diagram("architecture", data)[0]
    assert len(out["edges"]) == 2 and out["edges"][0]["label"] == "orders"
    graph(out)


def test_contradictory_edges_are_reported_not_guessed():
    data = g(ABC, [(0, 1, "data", "increases risk"), (0, 1, "data", "decreases risk"), (1, 2, "data")])
    assert "contradicts" in issues("architecture", data)
    assert ds.normalize_diagram("architecture", data)[0] == data
    assert "opposite" in issues("architecture", g(ABC, [(0, 1, "flow"), (1, 0, "flow"), (1, 2, "flow")]))
    assert "duplicates" in issues("architecture", g(ABC, [(0, 1, "flow"), (0, 1, "data"), (1, 2, "flow")]))


def test_legacy_shapes():
    data = {"nodes": ["Client Request", "Auth Service", "Session Cache"], "edges": [[0, 1, "power"], [1, 2, "data"], [2, 2, "data"]]}
    out = ds.normalize_diagram("architecture", data)[0]
    assert out["edges"] == [[0, 1, "data"], [1, 2, "data"]]


def test_isolated_and_split_graphs():
    assert "not connected" in issues("architecture", g(ABC, [(0, 1, "data")]))
    assert "not connected" in issues("architecture", g(ABC, [(0, 1, "data"), (2, 2, "data")]))
    split = g(ABC + ["Audit Trail"], [(0, 1, "data"), (2, 3, "data")])
    assert "disconnected" in issues("architecture", split)


def test_decision_branches():
    labels = ["Read Card", "PIN Valid?", "Accept Payment", "Reject Payment"]
    same = g(labels, [(0, 1, "flow"), (1, 2, "flow", "Yes"), (1, 3, "flow", "yes.")])
    assert "same condition" in issues("architecture", same)
    swapped = g(labels, [(0, 1, "flow"), (1, 2, "flow", "No"), (1, 3, "flow", "Yes")])
    assert "branch conditions" in issues("architecture", swapped)
    bare = g(labels, [(0, 1, "flow"), (1, 2, "flow"), (1, 3, "flow")])
    out = ds.normalize_diagram("architecture", bare)[0]
    assert [e.get("label") for e in out["edges"]] == [None, "Yes", "No"]
    vague = g(["Read Card", "Balance Check?", "Ledger A", "Ledger B"], [(0, 1, "flow"), (1, 2, "flow"), (1, 3, "flow")])
    assert "unlabelled" in issues("architecture", vague)
    assert "only one" in issues("architecture", chain(labels[:3], "flow"))
    # A negated question legitimately sends "Yes" to the rejection.
    neg = g(["Read Card", "Card Expired?", "Reject Payment", "Accept Payment"],
            [(0, 1, "flow"), (1, 2, "flow", "Yes"), (1, 3, "flow", "No")])
    assert ds.diagram_issues("architecture", neg) == []


def test_duplicate_labels():
    assert "repeats the label" in issues("architecture", chain(["Hash-Table", "hash tables", "Probe"], "data"))
    assert "repeats the label" in issues("flow", ["1. Mix slurry", "Pour mould", "Mix slurry.", "Cure"])
    assert not issues("flow", ["Heat to 20 C", "Heat to 40 C", "x < 5", "x > 5"])
    assert not issues("architecture", chain(["Server A", "Server B", "C++"], "data"))


def cmp(lt, lp, rt, rp):
    return dict(leftTitle=lt, leftPoints=lp, rightTitle=rt, rightPoints=rp)


def test_comparison_overlap():
    assert "titled" in issues("compare", cmp("TCP", ["Reliable", "Ordered"], "tcp.", ["Fast", "Lossy"]))
    assert "same points" in issues("compare", cmp("A1", ["Low cost", "Fast setup"], "B1", ["fast setup", "Low costs"]))
    half = cmp("A1", ["Low cost", "Fast setup", "Open code", "Small team"], "B1",
               ["Low cost", "Setup fast", "Vendor lock", "Large team"])
    assert "share 2" in issues("compare", half)
    out = ds.normalize_diagram("compare", half)[0]
    assert out["leftPoints"] == ["Open code", "Small team"] and not issues("compare", out)
    rep = cmp("A1", ["Low cost", "Low cost.", "Fast"], "B1", ["High cost", "Slow"])
    assert ds.normalize_diagram("compare", rep)[0]["leftPoints"] == ["Low cost", "Fast"]


def test_comparison_allows_one_shared_trait_and_numeric_contrasts():
    ok = cmp("Bloom", ["Zero false negatives", "Fixed memory", "Fast"], "Set", ["Zero false negatives", "Exact", "Large"])
    assert not issues("compare", ok)
    nums = cmp("Thin", ["Flux 6.9 W", "R 2.9", "No cavity"], "Thick", ["Flux 4.8 W", "R 4.1", "Cavity"])
    assert not issues("compare", nums)


def test_cycles_in_sequential_flows():
    labels = ["Collect Forms", "Scan Forms", "Index Forms", "Archive Forms"]
    loop = g(labels, [(0, 1, "flow"), (1, 2, "flow"), (2, 3, "flow"), (2, 0, "flow")], "Sequential Intake")
    assert "cycle" in issues("architecture", loop)
    out = ds.normalize_diagram("architecture", loop)[0]
    assert len(out["edges"]) == 3 and graph(out)
    cyc = dict(loop, title="Refrigeration Cycle")
    assert not issues("architecture", cyc)
    assert not issues("architecture", dict(loop, title="Intake System"))
    assert "loops back" in issues("flow", ["Mix", "Heat batch", "Cool", "Return to mix"])
    assert not issues("flow", ["Mix", "Heat batch", "Cool", "Return to mix"], "Iterative mixing cycle.")
    assert "chronological" in issues("flow", ["1857 Revolt", "1947 Partition", "1919 Massacre", "1950 Republic"])


def test_state_and_er():
    states = [{"name": "Idle"}, {"name": "Busy"}, {"name": "Done"}]
    ok = {"states": states, "transitions": [{"from": 0, "to": 0, "label": "poll"}, {"from": 0, "to": 1, "label": "go"},
                                            {"from": 1, "to": 2, "label": "end"}, {"from": 1, "to": 0, "label": "abort"}]}
    assert not issues("state", ok)
    bad = copy.deepcopy(ok)
    bad["transitions"][3]["label"] = "end"
    assert "different" in issues("state", bad)
    ents = [{"name": "Student"}, {"name": "Course"}]
    er = {"entities": ents, "relationships": [{"from": 0, "to": 1, "cardinality": "1:N"},
                                              {"from": 1, "to": 0, "cardinality": "N:1"}]}
    assert len(ds.normalize_diagram("er", er)[0]["relationships"]) == 1
    er["relationships"][1]["cardinality"] = "1:N"
    assert "conflicting" in issues("er", er)


FLOW = ["Gather Samples", "Dry Samples", "Weigh Residue", "Record Mass"]


def test_caption_mismatches():
    assert "shows 4" in issues("flow", FLOW, "A five-stage drying procedure.")
    assert ds.normalize_diagram("flow", FLOW, "Five steps of drying.")[1] == "Four steps of drying."
    assert "other way" in issues("flow", FLOW, "Procedure from record mass to gather samples.")
    assert "Pie chart" in issues("flow", FLOW, "Pie chart of drying.")
    assert "Bar chart" in issues("flow", FLOW, "Bar chart of drying.")
    arch = chain(ABC, "data")
    assert "other way" in issues("architecture", arch, "Path from Dispatch Desk to Order Intake.")
    assert "no return path" in issues("architecture", arch, "Intake with a feedback loop.")
    assert "feedback" not in ds.normalize_diagram("architecture", arch, "Intake with a feedback loop.")[1]
    soft = chain(["Client Request", "Auth Service", "User Database"], "data")
    assert "informational" in issues("architecture", soft, "Power flow through the service.")


@pytest.mark.parametrize("caption", [
    "Four-stage drying procedure.", "Procedure from gather samples to record mass.",
    "The first two steps prepare the residue.", "Drying runs two steps per batch.",
    "Unlike a bar chart, this sequence shows order.",
])
def test_caption_tolerance(caption):
    assert not issues("flow", FLOW, caption)


def test_enforce_block():
    fig = ("fig", "architecture", "Request handling.", chain(["Client Request", "Auth Service", "Session Cache"], "power"))
    fixed = ds.enforce_diagram(fig)
    assert isinstance(fixed, tuple) and types(fixed[3]) == ["data", "data"]
    assert ds.enforce_diagram(fixed) is fixed
    bad = ["fig", "compare", "Two options.", cmp("Same", ["a b", "c d"], "Same", ["e f", "g h"])]
    with pytest.raises(ValueError):
        ds.enforce_diagram(bad)
    assert ds.enforce_diagram(bad, strict=False) is bad


@pytest.mark.parametrize("kind, data", [
    ("architecture", None), ("architecture", {"nodes": "x", "edges": 3}), ("flow", None), ("flow", [None, {}]),
    ("architecture", {"nodes": ["a", "b"], "edges": [[0, 9, "power"]]}), ("compare", {"leftPoints": 4}),
    ("er", {"entities": None}), ("state", {"states": [1, 2], "transitions": [None]}), ("bar", {"bars": [[]]}),
    ("truss", {"spec": {}}), ("architecture", {"blocks": [["a", "b"]], "feedback": "x"}),
])
def test_malformed_input_is_ignored(kind, data):
    assert ds.diagram_issues(kind, data, "Three steps.") == [] or kind == "state"
    ds.normalize_diagram(kind, data, "Three steps.")


def test_assignment_fixtures_are_clean():
    from scripts import assignment_fixtures as af

    for key, spec in af.TOPICS.items():
        prose = " ".join(spec["sections"][1][1])
        cap = "Sequence of analysis for " + spec["short"] + "."
        assert ds.diagram_issues("flow", spec["nodes"], cap, spec["topic"], "", prose) == []
        rows = af.REVIEWS[key]
        for i, a in enumerate(rows):
            b = rows[(i + 3) % len(rows)]
            data = cmp(a[0], [a[1], a[2]], b[0], [b[1], b[2]])
            assert ds.diagram_issues("compare", data, "Comparison of review considerations.", spec["topic"]) == []
