"""Academic assessment independent of the PDF layout acceptance decision."""

from __future__ import annotations

import re
from collections import Counter

from . import evidence

LABELS = {
    "academic_presentation": "Academic presentation",
    "typography_and_alignment": "Typography and alignment",
    "page_utilization": "Page utilization",
    "diagrams_and_charts": "Diagrams and charts",
    "numerical_accuracy": "Numerical accuracy",
    "technical_depth": "Technical depth",
    "research_and_references": "Research and references",
}

# Automated checks cannot establish that a report is ready for academic submission.
AUTOMATED_MAX = 9.5


def assess(pdf_bytes, *, kind=None, style=None, plan=None, audit=None, review=None):
    from .quality_gate import audit_pdf_bytes, check_inline_arithmetic, score_pdf_v10
    from .semantic_v9 import figure_contract, repetition_issues

    res = audit if audit is not None else audit_pdf_bytes(
        pdf_bytes, kind=kind, style=style, plan=plan, strict_fill=True
    )
    layout = score_pdf_v10(pdf_bytes, kind=kind, style=style, plan=plan, audit=res)
    categories = {}

    def record(name, score, findings, status="assessed"):
        if score is not None:
            score = round(max(0.0, min(AUTOMATED_MAX, float(score))), 1)
        categories[name] = dict(label=LABELS[name], score=score, status=status, findings=list(findings))

    errors = list(res.get("errors") or [])
    warnings = list(res.get("warnings") or [])

    # Typography: inspect the printed document itself.
    typography = []
    typo_score = 10.0
    body_pages = set(res.get("bodyPages") or [])
    small = total_chars = outside = 0
    try:
        import pymupdf
        from .report import pdf_lock

        with pdf_lock, pymupdf.open(stream=pdf_bytes, filetype="pdf") as doc:
            for index, page in enumerate(doc, 1):
                if body_pages and index not in body_pages:
                    continue
                for block in page.get_text("dict").get("blocks", []):
                    for line in block.get("lines", []):
                        x0, y0, x1, y1 = line["bbox"]
                        if x0 < 20 or x1 > page.rect.width - 20 or y0 < 15 or y1 > page.rect.height - 15:
                            outside += 1
                        for span in line.get("spans", []):
                            count = len(span.get("text", "").strip())
                            total_chars += count
                            if span.get("size", 12) < 7:
                                small += count
    except Exception:
        typography.append("The printed typography could not be inspected.")
        typo_score = None
    if typo_score is not None:
        typo_errors = [e for e in errors if any(k in e.lower() for k in (
            "glyph", "raw latex", "broken punctuation", "snake_case", "overlapping text",
            "outside the printable", "extends outside page", "collides with diagram frame",
        ))]
        if typo_errors:
            typo_score -= min(6, 1.5 * len(typo_errors))
            typography.extend(typo_errors[:4])
        if outside:
            typo_score -= min(3, outside * 0.5)
            typography.append(f"{outside} text lines are too close to the page edge.")
        if total_chars and small / total_chars > 0.02:
            typo_score -= 2
            typography.append("More than 2% of the body text is smaller than 7 pt.")
        if not total_chars:
            typo_score = None
            typography.append("No printed text was available to assess.")
        elif not typography:
            typography.append("Printed text is readable and remains within the page margins.")
    record("typography_and_alignment", typo_score, typography,
           "assessed" if typo_score is not None else "unassessed")

    metrics = [m for m in res.get("page_metrics") or [] if m.get("body")]
    if metrics:
        ordinary = metrics[:-1] or metrics
        values = []
        for m in ordinary:
            span = float(m.get("vertical_fill_pct", 0))
            coverage = float(m.get("band_coverage_pct", 0))
            gap = float(m.get("largest_internal_gap_pt", 0))
            value = 10.0
            if span < 88:
                value -= min(5.0, (88 - span) / 6)
            if coverage < 45:
                value -= 2
            if gap > 65:
                value -= min(2.0, (gap - 65) / 35)
            values.append(max(0, value))
        score = sum(values) / len(values)
        sparse = [m["page"] for m in ordinary if m.get("vertical_fill_pct", 0) < 85]
        findings = [f"Pages with limited content: {', '.join(map(str, sparse))}."] if sparse else [
            f"Assessed {len(ordinary)} body pages for content span, coverage and internal gaps."
        ]
        if any("sparse" in e.lower() for e in errors):
            score -= 2
        record("page_utilization", score, findings)
    else:
        record("page_utilization", None, ["No body-page measurements were available."], "unassessed")

    if not plan or not plan.get("body"):
        for name in ("academic_presentation", "diagrams_and_charts", "numerical_accuracy",
                     "technical_depth", "research_and_references"):
            record(name, None, ["Report content was not supplied; layout alone cannot assess this category."],
                   "unassessed")
        return _finish(res, categories, layout)

    groups = list(evidence.blocks(plan))
    all_blocks = [b for _, _, group in groups for b in group]
    paragraphs = [str(b[1]) for b in all_blocks if b[0] == "p"]
    text = " ".join(paragraphs)
    headings = [str(name) for name, _, _ in plan["body"]] + [str(b[1]) for b in all_blocks if b[0] == "h"]
    kind = kind or (plan.get("generatedFor") or {}).get("kind")

    # Academic presentation
    presentation = 10.0
    findings = []
    if not str(plan.get("title") or "").strip():
        presentation -= 2
        findings.append("The report has no title.")
    if kind == "mini" and not plan.get("abstract"):
        presentation -= 2
        findings.append("The mini project has no abstract.")
    if not re.search(r"\b(conclusion|concluding|summary|closing)\b", " ".join(headings), re.I):
        presentation -= 1.5
        findings.append("No distinct conclusion or summary section was found.")
    incomplete = [p for p in paragraphs if p.strip() and not re.search(r"[.!?。][\"'”’)\]]*$", p.strip())]
    if incomplete:
        presentation -= min(2, 0.4 * len(incomplete))
        findings.append(f"{len(incomplete)} paragraphs do not end with sentence punctuation.")
    placeholders = re.findall(r"\b(?:lorem ipsum|TODO|TBD|placeholder)\b|\[insert[^\]]*\]", text, re.I)
    if placeholders:
        presentation -= min(4, len(placeholders))
        findings.append("Placeholder text remains in the report.")
    short = [p for p in paragraphs if len(p.split()) < 12]
    if paragraphs and len(short) / len(paragraphs) > 0.25:
        presentation -= 1.5
        findings.append("Many paragraphs are too short to develop an academic argument.")
    structural = [e for e in errors if any(k in e.lower() for k in (
        "contents", "footer", "page count", "list of figures", "list of tables", "caption"
    ))]
    if structural:
        presentation -= min(3, len(structural))
        findings.extend(structural[:3])
    if not findings:
        findings.append("The report has an organized structure, complete paragraphs and a conclusion.")
    record("academic_presentation", presentation, findings)

    # Diagrams and charts
    figures = [b for b in all_blocks if b[0] == "fig"]
    if figures:
        score = 10.0
        findings = []
        captions = Counter()
        for b in figures:
            caption = str(b[2]).strip() if len(b) > 2 else ""
            captions[caption.casefold()] += 1
            if len(caption.split()) < 4:
                score -= 1
                findings.append("A figure has a missing or uninformative caption.")
            try:
                figure_contract(None, b)
            except (ValueError, TypeError, KeyError, IndexError) as exc:
                score -= 2
                findings.append(str(exc))
            if b[1] in ("bar", "line"):
                data = b[3] if len(b) > 3 and isinstance(b[3], dict) else {}
                if data.get("basis") not in ("illustrative", "computed", "cited") or not data.get("dataExplanation"):
                    score -= 2
                    findings.append("A chart does not explain the basis of its data.")
        duplicates = sum(n - 1 for n in captions.values() if n > 1)
        if duplicates:
            score -= duplicates
            findings.append("Some figures repeat the same caption.")
        figure_errors = [e for e in errors if any(k in e.lower() for k in ("figure", "chart", "diagram"))]
        if figure_errors:
            score -= min(4, 1.5 * len(figure_errors))
            findings.extend(figure_errors[:3])
        referenced = re.search(r"\b(?:figure|fig\.|diagram|chart)\s*\d*\b", text, re.I)
        if not referenced:
            score -= 1
            findings.append("The prose does not explicitly refer to the figures or diagrams.")
        if not findings:
            findings.append(f"{len(figures)} figures have captions and consistent structures.")
        record("diagrams_and_charts", score, findings)
    else:
        record("diagrams_and_charts", 4.0, ["The report contains no diagrams or charts."])

    ledger = plan.get("evidenceLedger") if isinstance(plan.get("evidenceLedger"), dict) else None
    if ledger is None:
        generated = plan.get("generatedFor") or {}
        ledger = evidence.build_ledger(plan, dict(
            input=generated.get("input") or plan.get("title", ""),
            kind=kind or "mini", notes="",
        ))
    entries = ledger.get("entries", [])

    # Numerical accuracy
    numeric_errors = [e for e in errors if any(k in e.lower() for k in (
        "arithmetic", "calculation", "disagrees", "incorrect tower", "invoice total", "unsupported quantity"
    ))]
    checked = 0
    for b in all_blocks:
        if b[0] in ("p", "eq", "table"):
            content = evidence.block_text(b)
            numeric_errors.extend(check_inline_arithmetic(content))
            checked += sum(1 for s in re.split(r"(?<=[.!?])\s+", content) if evidence._arithmetic(s))
    formula = plan.get("workedFormula")
    if formula:
        from .subject_review import compute

        try:
            compute(formula)
            checked += 1
        except ValueError as exc:
            numeric_errors.append(str(exc))
    signed = evidence.trusted(plan.get("evidenceContract"))
    if signed and signed.get("analysisSpec"):
        from .analysis_chain import solve

        try:
            analysis = solve(signed["analysisSpec"])
            checked += len(analysis.get("steps") or analysis.get("members") or [])
        except ValueError as exc:
            numeric_errors.append(str(exc))
    from .calculations import check_worked_tables

    try:
        check_worked_tables(plan)
    except (ValueError, ArithmeticError, TypeError, IndexError, KeyError) as exc:
        numeric_errors.append(str(exc))

    numeric_entries = [
        e for e in entries if e.get("type") == "eq" or e.get("basis") == "computed"
        or any(isinstance(x, dict) and x.get("quantity") for x in e.get("evidence", []))
    ]
    numeric_errors = list(dict.fromkeys(numeric_errors))
    disciplines = ledger.get("disciplines") or []
    if numeric_errors:
        record("numerical_accuracy", max(0, 7 - 2 * len(numeric_errors)), numeric_errors[:6])
    elif checked or numeric_entries:
        unsupported = [e for e in numeric_entries if e.get("status") in ("needs-review", "failed")]
        score = 10.0
        findings = [f"{checked} calculations or worked formulas were recomputed; {len(numeric_entries)} numerical or equation entries were traced."]
        if unsupported:
            score -= min(4, 4 * len(unsupported) / max(1, len(numeric_entries)))
            findings.append(f"{len(unsupported)} numerical entries need evidence review.")
        if not checked:
            score -= 1
            findings.append("No explicit numerical calculation was available for independent recomputation.")
        record("numerical_accuracy", score, findings)
    elif disciplines and all(d == "interpretive" for d in disciplines):
        record("numerical_accuracy", None,
               ["This qualitative report does not require numerical calculations."], "not-applicable")
    else:
        record("numerical_accuracy", None,
               ["No numerical calculations or equations were available to verify."], "unassessed")

    # Technical or disciplinary depth
    coverage = ledger.get("coverage") or {}
    depth = 10.0
    findings = []
    missing = [name for name, present in coverage.items() if not present]
    if coverage:
        depth -= 5 * len(missing) / len(coverage)
    if missing:
        findings.append("Subject requirements needing more development: " + ", ".join(missing) + ".")
    repeats = repetition_issues(plan)
    if repeats:
        depth -= min(4, 1.5 * len(repeats))
        findings.extend(repeats[:3])
    reasoning = len(re.findall(
        r"\b(?:because|therefore|consequently|however|whereas|in contrast|as a result|thus|"
        r"implies|depends|trade-?off|limitation\w*|alternativ\w*)\b", text, re.I
    ))
    if reasoning < max(2, len(plan["body"]) // 2):
        depth -= 2
        findings.append("The discussion contains few explanations of causes, contrasts or consequences.")
    words = len(text.split())
    if words < 100 * max(1, len(plan["body"])):
        depth -= 1.5
        findings.append("The amount of explanatory discussion is limited for the number of sections.")
    depth_errors = [e for e in errors if any(k in e.lower() for k in ("duplicate", "placeholder", "unrelated"))]
    if depth_errors:
        depth -= min(3, len(depth_errors))
        findings.extend(depth_errors[:2])
    if isinstance(review, dict) and review.get("status") == "automated":
        rubric = review.get("rubricScore")
        if isinstance(rubric, (int, float)):
            depth = min(depth, (depth + rubric) / 2)
            findings.append(f"Separate content review: {rubric}/10; {review.get('flagged', 0)} blocks flagged.")
    if not findings:
        findings.append("The discussion covers the subject requirements and explains relationships and limitations.")
    record("technical_depth", depth, findings)

    # Research and references
    refs = evidence.references(plan)
    if not refs:
        record("research_and_references", 0, ["The report lists no references."])
    else:
        score = 10.0
        findings = []
        cited = set()
        invalid = set()
        for b in all_blocks:
            if b[0] == "p":
                for group in evidence._CITE.findall(str(b[1])):
                    for n in map(int, re.findall(r"\d+", group)):
                        (cited if 1 <= n <= len(refs) else invalid).add(n)
        if invalid:
            score -= min(4, 2 * len(invalid))
            findings.append("Citations without references: " + ", ".join(map(str, sorted(invalid))) + ".")
        uncited = [i for i in range(1, len(refs) + 1) if i not in cited]
        if uncited:
            score -= 3 * len(uncited) / len(refs)
            findings.append("References not cited in the prose: " + ", ".join(map(str, uncited)) + ".")
        normalized = [re.sub(r"\W+", "", (u or t).casefold()) for t, u in refs]
        if len(set(normalized)) < len(normalized):
            score -= 1.5
            findings.append("The reference list contains duplicates.")
        minimum = 3 if kind == "mini" else 1
        if len(refs) < minimum:
            score -= 2
            findings.append(f"This report type should list at least {minimum} references.")
        sources = ledger.get("sources") or []
        verified = sum(s.get("status") == "retrieved" for s in sources)
        cited_entries = [e for e in entries if e.get("basis") == "source"]
        supported = sum(e.get("status") in ("verified", "partially-supported") for e in cited_entries)
        if not verified:
            score -= 1.5
            findings.append("No reference has a retrieved passage recorded by the server.")
        if cited_entries and supported < len(cited_entries):
            ratio = supported / len(cited_entries)
            score -= 2 * (1 - ratio)
            findings.append(f"{len(cited_entries) - supported} cited claims could not be matched to a recorded source passage.")
        ref_errors = [e for e in errors if any(k in e.lower() for k in ("reference", "citation"))]
        if ref_errors:
            score -= min(3, len(ref_errors))
            findings.extend(ref_errors[:3])
        if any("never cited" in w.lower() for w in warnings) and not uncited:
            score -= 1
            findings.extend(w for w in warnings if "never cited" in w.lower())
        if not findings:
            findings.append(f"All {len(refs)} references are cited and have traceable supporting material.")
        record("research_and_references", score, findings)

    from . import substance_audit

    try:
        flaws = substance_audit.audit(plan, signed)
    except (ValueError, TypeError, KeyError, IndexError, AttributeError):
        flaws = {}
    for name, items in flaws.items():
        row = categories[name]
        if row["score"] is None:
            continue
        row["score"] = round(max(0.0, row["score"] - sum(p for p, _ in items)), 1)
        row["findings"] = [f for f in row["findings"] if not re.match(
            r"The report has an organized|The discussion covers the subject|\d+ figures have captions|"
            r"All \d+ references are cited", f)] + [m for _, m in items]

    # Include defects identified by the separate content review.
    content_review = review if isinstance(review, dict) and "sections" in review else plan.get("independentReview")
    if isinstance(content_review, dict) and content_review.get("version") == 15:
        from .independent_review import content_digest

        if content_review.get("contentHash") == content_digest(plan):
            _apply_content_findings(categories, content_review.get("findings") or [])

    return _finish(res, categories, layout)


def _apply_content_findings(categories, findings):
    deductions = {}
    for finding in findings:
        category = str(finding.get("category") or "").casefold()
        severity = finding.get("severity")
        if severity not in ("critical", "major", "minor"):
            continue
        if re.search(r"diagram|figure|chart|caption", category):
            targets = ["diagrams_and_charts"]
        elif re.search(r"arithmetic|calculation|numeric|unit", category) and "repeat" not in category:
            targets = ["numerical_accuracy"]
        elif re.search(r"citation|source|unsupported|proposed|safety|control claim", category):
            targets = ["research_and_references", "technical_depth"]
        else:
            targets = ["academic_presentation", "technical_depth"]
        penalty = {"critical": 3.0, "major": 1.5, "minor": 0.2}[severity]
        for target in targets:
            row = categories.get(target)
            if not row or row["score"] is None:
                continue
            deductions[target] = deductions.get(target, 0.0) + penalty
            row["findings"] = [
                item for item in row["findings"]
                if item not in (
                    "The report has an organized structure, complete paragraphs and a conclusion.",
                    "The discussion covers the subject requirements and explains relationships and limitations.",
                    "All references are cited and have traceable supporting material.",
                )
            ]
            message = (
                f'Page {finding.get("page")}, {finding.get("section")}: '
                f'{finding.get("message")}'
            )
            if message not in row["findings"]:
                row["findings"].append(message)
    for target, penalty in deductions.items():
        row = categories[target]
        row["score"] = round(max(0.0, row["score"] - penalty), 1)


def _finish(res, categories, layout):
    categories = {name: categories[name] for name in LABELS}
    scores = {name: row["score"] for name, row in categories.items()}
    assessed = [v for v in scores.values() if v is not None]
    return {
        "version": 2,
        "ok": bool(res.get("ok")),
        "academicPass": None,
        "status": "requires-review",
        "scope": "Independent automated assessment of content, evidence and layout. Human academic review is required.",
        "scores": scores,
        "categories": categories,
        "average": round(sum(assessed) / len(assessed), 2) if assessed else None,
        "metrics": layout["metrics"],
        "layoutScores": layout["scores"],
    }
