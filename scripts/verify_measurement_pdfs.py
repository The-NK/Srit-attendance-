"""Run python -m scripts.verify_measurement_pdfs for a local check with a stubbed rewrite."""
import asyncio
import io
from unittest.mock import AsyncMock, patch

from pypdf import PdfReader
from portal import routes_assignments as routes
from portal.pdf_engine import academic_plan, planner, report, semantic_v9, worked_examples
from portal.pdf_engine.claim_recovery import verify_generated
from tests.test_pdf_contracts import BASE_SYNTHETIC
from tests.test_v15_academic import ENTRIES, SECTIONS, planning_answer


async def combined_case():
    """Exercise the three corrections together in the 24-page software fixture."""
    topic, count = worked_examples.TOPICS["mini"]
    raw = dict(BASE_SYNTHETIC, totalPages=count, topicInput=topic, courseTitle="Database Systems")
    data = routes._prepare_render_input(dict(reportType="mini", pinnedTemplate=report.seed, draft=raw), "modern")
    plan = planner.build_offline_example(data)
    source = "keys = [(101, 1), (101, 2)]\nassert len(set(keys)) == len(keys)"
    answer = planning_answer(code={"language": "Python", "source": "# Check line keys\n" * 18 + source})
    model = AsyncMock(return_value=answer)
    with patch.object(academic_plan, "outline", return_value=SECTIONS):
        checked = await academic_plan.create(
            {"kind": "mini", "input": topic, "notes": ""}, [], {"disciplines": ["software"]},
            {"entries": ENTRIES}, model, [], [], [],
        )
    assert checked["code"]["source"] == source and checked["code"]["status"] == "executed"
    bad = "We observed a delay of 20 ms. The query latency was 0.5 s."
    draft = {"body": [("Evaluation", "", [("p", bad), ("code", checked["code"]["source"])])]}
    await verify_generated(draft, "", "", [], "", model)
    assert model.await_count == 1
    semantic_v9.validate_semantics(draft)
    paragraph, code = draft["body"][0][2]
    blocks = plan["body"][13][2]
    assert blocks[3][1].startswith("A separate benchmark")
    blocks[3:4] = [paragraph, code]
    semantic_v9.validate_semantics(plan)
    outputs, _, _, strict = routes._render_binaries_sync(data, plan, list(report.STYLES), report.seed)
    assert strict and set(outputs) == set(report.STYLES)
    for style, pdf in outputs.items():
        pages = [" ".join(page.extract_text().split()) for page in PdfReader(io.BytesIO(pdf)).pages]
        text = " ".join(pages)
        assert len(pages) == count and all(pages)
        assert "0.5 s" not in text and "We observed a delay" not in text
        assert "assert len(set(keys)) == len(keys)" in text and paragraph[1] in text
        print("combined", style, count, "pages. Both claims corrected and verified code present.", flush=True)


async def run():
    await combined_case()
    for kind, count in (("mini", 17), ("caseStudy", 9), ("seminar", 9)):
        record = dict(reportType=kind, pinnedTemplate=report.seed, draft=dict(BASE_SYNTHETIC, totalPages=count))
        data = routes._prepare_render_input(record, "modern")
        plan = planner.build_offline_example(data)
        # Exercise one newly generated statement separately from unrelated sample equations.
        bad = "We measured a tower height of 30.37 m."
        good = "A proposed study would compare the estimated tower height with an independent survey."
        candidate = {"body": [("Introduction", "", [("p", bad)])]}
        provider = AsyncMock(return_value={"replacements": [good]})
        await verify_generated(candidate, "", "Illustrative calculated height of 30.37 m.", [], "", provider)
        replacement = candidate["body"][0][2][0][1]
        assert replacement == good
        assert bad not in replacement and "30.37" not in replacement
        blocks = plan["body"][0][2]
        pos = next(i for i, block in enumerate(blocks) if block[0] == "p")
        blocks[pos] = ("p", blocks[pos][1] + " " + replacement)
        outputs, qa, checks, strict = routes._render_binaries_sync(data, plan, list(report.STYLES), report.seed)
        assert strict and set(outputs) == set(report.STYLES)
        for style, pdf in outputs.items():
            doc = PdfReader(io.BytesIO(pdf))
            pages = [" ".join(p.extract_text().split()) for p in doc.pages]
            assert len(pages) == count and all(pages)
            text = " ".join(pages)
            assert replacement in text and bad not in text
            print(kind, style, len(pages), "pages. Strict layout and corrected text passed.", flush=True)


if __name__ == "__main__":
    asyncio.run(run())
