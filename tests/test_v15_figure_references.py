"""Generated figure references keep each figure's own number and position."""

from portal.pdf_engine.content_recovery import ensure_figure_references, missing_figure_references


def ref(n):
    return f"Figure {n} shows the structure named in its caption."


def test_consecutive_figures_after_a_heading_are_numbered_once():
    a, b, c = ("fig", "A"), ("fig", "B"), ("fig", "C")
    plan = {"body": [["One", "", [("h", "One"), a, b]], ["Two", "", [("p", "Loads act."), c]]]}
    assert ensure_figure_references(plan)
    assert plan["body"][0][2] == [("h", "One"), ("p", ref(1)), a, ("p", ref(2)), b]
    assert plan["body"][1][2] == [("p", "Loads act. " + ref(3)), c]
    assert not missing_figure_references(plan)
    assert not ensure_figure_references(plan)


def test_already_referenced_figure_is_left_alone():
    a, b = ("fig", "A"), ("fig", "B")
    plan = {"body": [["One", "", [("p", "Figure 2 shows the load path."), a, b]]]}
    assert ensure_figure_references(plan)
    assert plan["body"][0][2] == [("p", "Figure 2 shows the load path. " + ref(1)), a, b]
