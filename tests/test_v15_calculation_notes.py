"""Notes that ask for a calculation from supplied figures make the report quantitative."""

from portal.pdf_engine import academic_plan, evidence

NOTES = "Compute the break-even quantity from a fixed cost of 40000, a price of 25 and a variable cost of 15."


def test_calculation_request_puts_quantitative_work_first():
    assert evidence.classify("Break-even analysis for a small bakery business", "", "", NOTES) == (
        ["quantitative", "interpretive"], "topic",
    )


def test_notes_without_a_calculation_request_keep_the_topic_classification():
    notes = "The bakery sells 25 products and employs 15 staff; discuss its pricing choices."
    assert evidence.classify("Break-even analysis for a small bakery business", "", "", notes) == (
        ["interpretive"], "topic",
    )


def test_a_request_without_figures_keeps_the_topic_classification():
    notes = "Compute the break-even point once the costs are known."
    assert evidence.classify("Break-even analysis for a small bakery business", "", "", notes)[0] == ["interpretive"]


def test_experimental_work_keeps_its_classification():
    assert evidence.classify("Titration of vinegar to determine acetic acid content", "", "", NOTES)[0] == [
        "experimental",
    ]


def test_contract_for_calculation_notes_requires_a_chain_analysis():
    contract = evidence.build_contract({
        "input": "Break-even analysis for a small bakery business", "kind": "caseStudy", "notes": NOTES,
    })
    assert contract["disciplines"] == ["quantitative", "interpretive"]


def test_saved_plan_from_an_older_classification_is_rebuilt():
    plan = {"disciplines": ["interpretive"], "analysis": None}
    issue = academic_plan.classification_issue(plan, ["quantitative", "interpretive"])
    assert issue == (
        "The saved plan was written as interpretive work; the subject is now classified as "
        "quantitative, interpretive."
    )
    assert academic_plan.classification_issue(plan, ["interpretive"]) == ""
    assert academic_plan.classification_issue(plan, []) == ""
