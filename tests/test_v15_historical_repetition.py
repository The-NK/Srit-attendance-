from portal.pdf_engine import independent_review


def test_interpretive_report_flags_retold_named_example():
    first = (
        "The council of North Harbor relied on Maria Ellis and Thomas Green "
        "to organize the distribution of printed pamphlets."
    )
    second = (
        "As demonstrated by Maria Ellis and Thomas Green, local organizers "
        "helped pamphlets reach readers outside the council."
    )
    plan = dict(
        title="Pamphlet distribution", abstract=[],
        academicPlan=dict(disciplines=["interpretive"]),
        body=[
            ("Introduction", "", [("p", first)]),
            ("Distribution", "", [("p", second)]),
            ("Conclusion", "", [("p", second)]),
        ],
    )
    d = dict(input="Pamphlet distribution", kind="seminar", notes="")
    found = independent_review.deterministic(plan, d, {}, None)
    assert [f["section"] for f in found if f["category"] == "repetition"] == ["Distribution"]

    plan["body"][1][2][0] = (
        "p", "Parish libraries recorded donations of books and restricted access to registered members.",
    )
    found = independent_review.deterministic(plan, d, {}, None)
    assert not any(f["category"] == "repetition" for f in found)


def test_proposed_controls_cannot_ensure_isolation_of_confounders():
    plan = dict(title="Proposed study", abstract=[], body=[
        ("Methods", "", [(
            "p", "This structured approach ensures that potential confounding variables are systematically isolated.",
        )]),
        ("Conclusion", "", [("p", "The proposed study would compare the selected sites.")]),
    ])
    d = dict(input="Proposed study", kind="caseStudy", notes="No field measurements have been collected.")
    found = independent_review.deterministic(plan, d, {}, None)
    assert any(f["category"] == "unsupported control claim" for f in found)
