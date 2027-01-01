"""Replay the latest successful *archived response* per case, never a live benchmark.

These are fixtures from version control, not trusted student requests or necessarily
the subsequent polished exports. Do not sign them, publish them or persist them as jobs.
"""
import argparse
import gzip
import json
import re
from pathlib import Path
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from portal.pdf_engine import academic, evidence, provenance, subject_review  # noqa: E402


def accepted_cases(root):
    """Read the release partition, including cases carried forward from Milestone 55."""
    scorecard = (root / "scorecards-final.md").read_text(encoding="utf-8")
    partition = scorecard.split("### Disjoint 48-Case Partition", 1)[1].split("### Fixes NOT", 1)[0]
    cases = re.findall(r"^\| `([a-z0-9-]+)` \|", partition, re.M)
    carried = next(line for line in partition.splitlines() if line.startswith("- **Carried forward"))
    cases.extend(re.findall(r"`([a-z0-9-]+)`", re.sub(r"\*\(.*?\)\*", "", carried).split("cases):**", 1)[1]))
    if len(cases) != 48 or len(set(cases)) != 48:
        raise ValueError("Cannot identify all original cases in the release partition.")
    return set(cases)


def responses(root):
    found = {}
    for folder in sorted((p for p in root.glob("run*") if p.name[3:].isdigit()),
                         key=lambda p: int(p.name[3:])):
        for path in sorted(folder.glob("*-response.json.gz")):
            case = path.name.removesuffix("-response.json.gz")
            with gzip.open(path, "rt", encoding="utf-8") as f:
                record = json.load(f)
            if record.get("status") == 200 and record.get("response", {}).get("ok"):
                found[case] = path
    return found


def check(record):
    plan = record["reportPlan"]
    fixture = plan["evidenceContract"]
    if (fixture["topic"] != plan["generatedFor"]["input"]
            or fixture["kind"] != plan["generatedFor"]["kind"]):
        raise ValueError("The archive contains a different topic or report type.")
    token = evidence.active.set(fixture)
    policy = provenance.extended_checks.set(plan.get("quantityPolicy") == 2)
    try:
        with patch.object(academic, "publication", side_effect=ValueError("offline DOI unavailable")):
            teaching = academic.example(fixture["topic"]) or subject_review.validate_example(plan)
            provenance.verify_claims(plan, record["draft"].get("notes", ""), teaching)
    finally:
        provenance.extended_checks.reset(policy)
        evidence.active.reset(token)


def exports(record):
    """Render offline in memory. Never write a student file or create an authorized job."""
    import io
    from docx import Document
    import pymupdf
    from portal import report_docx
    from portal.routes_assignments import _prepare_render_input, render_pdf_bytes, audit_pdf_bytes, STYLES
    from scripts.verify_assignment_pdfs import exhibit_image

    template = json.loads((ROOT / "data/SRIT_Template_Seed.json").read_text(encoding="utf-8"))
    d = _prepare_render_input(dict(record, pinnedTemplate=template, files=[]), "modern")
    if d["kind"] == "seminar":
        # The response archive does not include uploads. Use the repository's two test photos.
        d["photos"] = [exhibit_image(public) for public in (True, False)]
    plan = record["reportPlan"]
    errors = []
    for style in STYLES:
        data = dict(d, style=style)
        pdf = render_pdf_bytes(data, plan, template=template)
        qa = audit_pdf_bytes(pdf, expected_pages=record["totalPages"], kind=d["kind"],
                             style=style, plan=plan, photo_pages=(len(d["photos"]) + 1) // 2,
                             strict_fill=True)
        if not qa["ok"] or qa.get("errors"):
            errors.append(style + " PDF audit")
        with pymupdf.open(stream=pdf, filetype="pdf") as doc:
            if len(doc) != record["totalPages"] or any(not page.get_text().strip() for page in doc):
                errors.append(style + " PDF pages")
        word = Document(io.BytesIO(report_docx.build(data, plan, template, style)))
        if not word.tables or plan["title"] not in [p.text for p in word.paragraphs]:
            errors.append(style + " Word structure")
    return errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT / "docs/live-verification-v15")
    parser.add_argument("--exports", action="store_true", help="also audit all styles with synthetic seminar photos")
    args = parser.parse_args()
    saved = responses(args.root)
    expected = accepted_cases(args.root)
    if set(saved) != expected:
        print("Archive case names differ from the release scorecard.", file=sys.stderr)
        return 1
    passed = exported = 0
    for case, path in sorted(saved.items()):
        with gzip.open(path, "rt", encoding="utf-8") as stream:
            response = json.load(stream)["response"]
        try:
            check(response)
        except Exception as exc:
            print(case, path.parent.name, "FAIL", type(exc).__name__)
        else:
            passed += 1
            problems = []
            if args.exports:
                try:
                    problems = exports(response)
                except Exception as exc:
                    problems = [type(exc).__name__]
                if not problems:
                    exported += 1
            print(case, path.parent.name, "PASS" if not problems else "EXPORT FAIL", *problems, flush=True)
    print(f"Archived provenance checks: {passed}/{len(saved)} passed (48 expected)")
    if args.exports:
        print(f"Archived export checks: {exported}/{len(saved)} passed (synthetic seminar photos)")
    return 0 if passed == len(saved) == 48 and (not args.exports or exported == 48) else 1


if __name__ == "__main__":
    raise SystemExit(main())
