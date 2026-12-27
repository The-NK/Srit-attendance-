import pytest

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


def dated_plan(second):
    first = (
        "On the morning of June 3, 1887, the weavers of Kestrel Mill left Harwick to petition "
        "the district board for shorter shifts."
    )
    return dict(
        title="Labour petitions", abstract=[],
        academicPlan=dict(disciplines=["interpretive"]),
        body=[
            ("Overview", "", [("p", first)]),
            ("Outcomes", "", [("p", second)]),
        ],
    )


def test_interpretive_report_flags_retold_dated_episode():
    d = dict(input="Labour petitions in industrial towns", kind="seminar", notes="")
    retold = dated_plan(
        "From the moment the weavers left Harwick on June 3, 1887, the petition drew wide support."
    )
    found = independent_review.deterministic(retold, d, {}, None)
    assert [f["section"] for f in found if f["category"] == "repetition"] == ["Outcomes"]

    distinct = dated_plan(
        "By 3 September 1889 the district board had adopted a ten-hour limit for Harwick mills."
    )
    found = independent_review.deterministic(distinct, d, {}, None)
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


@pytest.mark.parametrize("sentence, flagged", [
    ("Controlled pH and substrate concentration ensure that observed variations stem strictly from thermal exposure.", True),
    ("The resulting kinetic profiles reflect purely thermal impacts on enzyme conformation.", True),
    ("Replicated curves represent thermal sensitivity, thereby eliminating ambiguity in practicums.", True),
    ("Controlled pH and substrate concentration reduce, but cannot remove, the influence of other variables.", False),
    ("Replication reduces random error in the estimated reaction rates.", False),
])
def test_proposed_experiment_overclaims_are_flagged(sentence, flagged):
    plan = dict(title="Proposed experiment", abstract=[], body=[
        ("Methodology", "", [("p", sentence)]),
        ("Conclusion", "", [("p", "The proposed experiment would compare reaction rates at several temperatures.")]),
    ])
    d = dict(input="Proposed Experiment on the Effect of Temperature on Catalase Activity", kind="caseStudy", notes="")
    found = independent_review.deterministic(plan, d, {}, None)
    assert any(f["category"] == "unsupported control claim" for f in found) is flagged
