"""Audit saved report exports without calling an AI provider.

Usage: python scripts/audit_academic_exports.py <run-directory>
The run directory contains <case>-response.json and <case>/reports/*.pdf.
"""

import hashlib
import json
import re
import sys
from pathlib import Path

import pymupdf
from docx import Document

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def norm(text):
    return " ".join(re.findall(r"\w+", str(text).casefold()))


_RAW_MARKUP_RE = re.compile(r"\\[A-Za-z]+|\*\*|```|\b(?:TODO|lorem ipsum)\b|\ufffd|[\u25a0\u25aa]", re.I)
_PY_POW_RE = re.compile(r"(?<=[\w)\]])\s*\*\*\s*(?=[\w(\-+])")


def raw_markup_issues(page) -> list[str]:
    found: list[str] = []
    for block in page.get_text("dict").get("blocks", []):
        if block.get("type") != 0:
            continue
        for line in block.get("lines", []):
            for span in line.get("spans", []):
                text = span.get("text") or ""
                if not text:
                    continue
                font_name = str(span.get("font") or "").lower()
                is_mono = any(tok in font_name for tok in ("mono", "courier", "consolas", "dejavusansmono"))
                if is_mono:
                    cleaned = _PY_POW_RE.sub("  ", text)
                    found.extend(_RAW_MARKUP_RE.findall(cleaned))
                else:
                    found.extend(_RAW_MARKUP_RE.findall(text))
    return found


def audit(root):
    from portal.pdf_engine import evidence, scorecard

    root = Path(root)
    revision_file = root / "revision.json"
    revision = json.loads(revision_file.read_text(encoding="utf8")) if revision_file.exists() else {}
    output = {}
    for response_file in sorted(root.glob("*-response.json")):
        case = response_file.name[: -len("-response.json")]
        saved = json.loads(response_file.read_text(encoding="utf8"))
        response = saved["response"]
        entry = dict(status=saved["status"], seconds=saved["seconds"], revision=revision)
        output[case] = entry
        if saved["status"] != 200:
            entry["error"] = response.get("detail") or response
            continue
        plan = response["reportPlan"]
        review = response.get("qa", {}).get("academicReview", {})
        entry.update(
            title=plan["title"],
            pagination=response.get("pagination"),
            reviewStatus=review.get("status"),
            reviewedSections=review.get("reviewedSections"),
            totalSections=review.get("totalSections"),
            findings=review.get("findings", []),
            styles={},
        )
        from portal.pdf_engine import independent_review

        generated = plan.get("generatedFor") or {}
        data = dict(
            input=generated.get("input") or plan["title"],
            kind=response.get("reportType") or generated.get("kind"),
            notes=generated.get("notes") or "",
        )
        try:
            contract, sources, analysis = independent_review.source_evidence(plan, data)
        except (ValueError, KeyError, TypeError):
            entry["currentChecks"] = dict(
                status="incomplete",
                reason="The signed source evidence could not be read in this process.",
            )
        else:
            from portal.pdf_engine import entailment

            with entailment.replay(contract, review.get("citationVerdicts")) as judged:
                entry["currentChecks"] = dict(
                    status="completed",
                    citationSupport="recorded meaning verdicts" if judged else "shared wording",
                    findings=independent_review.deterministic(plan, data, sources, analysis),
                )
        for pdf in sorted((root / case / "reports").glob("*.pdf")):
            binary = pdf.read_bytes()
            style = pdf.stem[len(case) + 1:]
            card = scorecard.assess(
                binary, kind=response.get("reportType"), style=style, plan=plan, review=review
            )
            current = entry.get("currentChecks", {}).get("findings") or []
            if current:
                from copy import deepcopy
                from portal.pdf_engine.scorecard import _apply_content_findings

                existing = review.get("findings") or []
                additional = [f for f in deepcopy(current) if f not in existing]
                _apply_content_findings(card["categories"], additional)
                card["scores"] = {k: v["score"] for k, v in card["categories"].items()}
            from portal.pdf_engine.quality_gate import audit_pdf_bytes

            qa = audit_pdf_bytes(
                binary, kind=response.get("reportType"), style=style, plan=plan, strict_fill=True
            )
            metrics = {m["page"]: m for m in qa.get("page_metrics") or []}
            pages = []
            fonts = {}
            with pymupdf.open(stream=binary, filetype="pdf") as doc:
                for index, page in enumerate(doc, 1):
                    text = page.get_text()
                    issues = []
                    for word in page.get_text("words"):
                        if (
                            word[0] < 20 or word[1] < 15
                            or word[2] > page.rect.width - 20
                            or word[3] > page.rect.height - 15
                        ):
                            issues.append("Text near or beyond page edge: " + word[4])
                    for match in raw_markup_issues(page):
                        issues.append("Raw markup or missing glyph: " + match)
                    for font in page.get_fonts(full=True):
                        xref, ext, kind, name = font[:4]
                        if name not in fonts:
                            embedded = False
                            if xref:
                                try:
                                    embedded = bool(doc.extract_font(xref)[3])
                                except Exception:
                                    embedded = False
                            fonts[name] = dict(type=kind, embedded=embedded)
                    metric = metrics.get(index, {})
                    pages.append(dict(
                        page=index,
                        words=len(text.split()),
                        body=bool(metric.get("body")),
                        verticalFill=metric.get("vertical_fill_pct"),
                        bandCoverage=metric.get("band_coverage_pct"),
                        vectorDrawings=len(page.get_drawings()),
                        issues=issues,
                    ))
            word_file = pdf.with_suffix(".docx")
            word = None
            if word_file.exists():
                document = Document(word_file)
                content = [p.text for p in document.paragraphs]
                for table in document.tables:
                    for row in table.rows:
                        content.extend(cell.text for cell in row.cells)
                combined = norm(" ".join(content))
                missing = []
                paragraphs = 0
                for _, _, group in evidence.blocks(plan):
                    for block in group:
                        if block[0] == "p":
                            paragraphs += 1
                            if norm(block[1]) not in combined:
                                missing.append(str(block[1])[:200])
                word = dict(
                    file=word_file.name,
                    sha256=hashlib.sha256(word_file.read_bytes()).hexdigest(),
                    editableParagraphs=len(document.paragraphs),
                    editableTables=len(document.tables),
                    reportParagraphs=paragraphs,
                    paragraphsNotMatchedExactly=missing,
                )
            entry["styles"][style] = dict(
                pdf=pdf.name,
                sha256=hashlib.sha256(binary).hexdigest(),
                scores=card["scores"],
                categories={k: v["status"] for k, v in card["categories"].items()},
                auditErrors=qa.get("errors", []),
                fonts=fonts,
                pages=pages,
                docx=word,
            )
    (root / "audit.json").write_text(json.dumps(output, indent=2, ensure_ascii=False), encoding="utf8")
    return output


if __name__ == "__main__":
    result = audit(sys.argv[1])
    for case, entry in result.items():
        print(case, entry["status"], entry.get("reviewStatus"), entry.get("error", ""))
        for style, data in entry.get("styles", {}).items():
            issues = [(p["page"], p["issues"]) for p in data["pages"] if p["issues"]]
            sparse = [
                (p["page"], p["verticalFill"]) for p in data["pages"]
                if p["body"] and p["verticalFill"] is not None and p["verticalFill"] < 85
            ]
            print(
                " ", style, data["scores"], "errors", data["auditErrors"],
                "issues", issues, "sparse", sparse,
                "unembedded", [n for n, f in data["fonts"].items() if not f["embedded"]],
                "docx missing", len((data["docx"] or {}).get("paragraphsNotMatchedExactly", [])),
            )
