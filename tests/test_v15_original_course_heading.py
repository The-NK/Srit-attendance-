"""SRIT Original page 2 prints the course-page heading, on a subject other than the holdout cases."""

from portal.pdf_engine.quality_gate import _page_texts_and_geometry, audit_pdf_bytes, validate_and_polish_plan
from portal.pdf_engine.report import render, seed
from portal.pdf_engine.worked_examples import maintenance, oral_history
from tests.test_quality_gate import _make_render_input


def _page_two(pdf: bytes) -> str:
    pages = _page_texts_and_geometry(pdf)
    assert len(pages) >= 2
    return pages[1]["text"]


def test_original_case_study_page_two_draws_course_details_heading():
    plan = validate_and_polish_plan(
        "caseStudy",
        maintenance("Thermal and Inverter State Case Study", seed["caseStudy"]["sections"]),
    )
    d = _make_render_input("caseStudy", style="original")
    d["pages"] = 9
    d["title"] = plan["title"]
    pdf = render(d, plan)
    text = _page_two(pdf)
    assert "Course details" in text
    assert "Thermal and Inverter State Case Study" not in text.split("Course details", 1)[0]
    audit = audit_pdf_bytes(
        pdf, expected_pages=9, kind="caseStudy", style="original", plan=plan, strict_fill=True
    )
    assert audit["ok"], audit["errors"]


def test_original_seminar_page_two_draws_course_and_presentation_heading():
    plan = validate_and_polish_plan(
        "seminar",
        oral_history("Consent and Access in Oral History Archives", seed["seminar"]["sections"]),
    )
    d = _make_render_input("seminar", style="original")
    d["pages"] = 9
    d["title"] = plan["title"]
    pdf = render(d, plan)
    text = _page_two(pdf)
    assert "Course and presentation details" in text
    audit = audit_pdf_bytes(
        pdf, expected_pages=9, kind="seminar", style="original", plan=plan, strict_fill=True
    )
    assert audit["ok"], audit["errors"]


def test_original_certificate_page_keeps_its_own_layout():
    d = _make_render_input("mini", style="original", totalPages=16)
    from portal.pdf_engine.planner import build_offline_example

    plan = build_offline_example(d)
    pdf = render(d, plan)
    pages = _page_texts_and_geometry(pdf)
    certificate = pages[2]["text"]
    assert "CERTIFICATE" in certificate or "Certificate" in certificate
    assert "Course details" not in certificate
    audit = audit_pdf_bytes(pdf, expected_pages=16, kind="mini", style="original", plan=plan, strict_fill=True)
    assert audit["ok"], audit["errors"]
