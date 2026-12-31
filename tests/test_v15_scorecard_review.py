from portal.pdf_engine.scorecard import _apply_content_findings


def test_content_review_findings_reduce_relevant_scores():
    categories = {
        name: dict(score=9.5, status="assessed", findings=[])
        for name in (
            "academic_presentation", "technical_depth", "research_and_references",
            "diagrams_and_charts", "typography_and_alignment",
        )
    }
    categories["numerical_accuracy"] = dict(score=None, status="not-applicable", findings=[])
    findings = [
        dict(page=3, section="Results", category="repetition", severity="major",
             message="This section repeats an earlier example."),
        dict(page=4, section="Analysis", category="diagram", severity="major",
             message="The arrow reverses the direction of transfer."),
        dict(page=4, section="Analysis", category="arithmetic", severity="major",
             message="The calculation is incorrect."),
    ]
    _apply_content_findings(categories, findings)
    assert categories["academic_presentation"]["score"] == 8.0
    assert categories["technical_depth"]["score"] == 8.0
    assert categories["diagrams_and_charts"]["score"] == 8.0
    assert categories["typography_and_alignment"]["score"] == 9.5
    assert categories["numerical_accuracy"]["score"] is None
    assert "Page 3, Results" in categories["academic_presentation"]["findings"][0]
