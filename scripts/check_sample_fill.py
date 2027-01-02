"""Render every size of the bundled Trigonometry sample and check body-page fill.

    python scripts/check_sample_fill.py [--out result.json] [--save DIR]
"""
import argparse
import copy
import json
import logging
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import preflight_report_matrix as matrix  # noqa: E402

TARGET = 85.0
SIZES = [("mini", n) for n in range(12, 18)] + [("caseStudy", n) for n in range(6, 12)] + [("seminar", 9)]


def measure(kind, pages, styles=matrix.STYLES, save=None):
    from portal import routes_assignments as routes
    from portal.pdf_engine import planner, report
    from portal.pdf_engine.quality_gate import audit_pdf_bytes

    seed = json.loads((matrix.ROOT / "data/SRIT_Template_Seed.json").read_text(encoding="utf-8"))
    d = routes._prepare_render_input({"reportType": kind, "pinnedTemplate": seed,
                                      "draft": {**matrix.FORM, "totalPages": pages}, "files": []}, "modern")
    plan = planner.build_offline_example(d)
    rows = []
    for style in styles:
        pdf = report.render({**d, "style": style}, copy.deepcopy(plan), template=seed)
        qa = audit_pdf_bytes(pdf, expected_pages=pages, kind=kind, style=style, plan=plan, strict_fill=True)
        if save:
            (Path(save) / f"{kind}-{pages}-{style}.pdf").write_bytes(pdf)
        rows += [dict(kind=kind, pages=pages, style=style, page=r["page"], fill=r["vertical_fill_pct"])
                 for r in qa["page_metrics"] if r["body"]]
    return rows


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--save", type=Path)
    args = parser.parse_args(argv)
    if args.save:
        args.save.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        matrix.isolate(tmp)
        logging.disable(logging.INFO)
        rows = [r for kind, pages in SIZES for r in measure(kind, pages, save=args.save)]
    low = [r for r in rows if r["fill"] < TARGET]
    result = dict(sizes=len(SIZES), bodyPages=len(rows), minFill=min(r["fill"] for r in rows),
                  maxFill=max(r["fill"] for r in rows), below85=low, rows=rows)
    if args.out:
        args.out.write_text(json.dumps(result, indent=1), encoding="utf-8")
    print({k: v for k, v in result.items() if k != "rows"})
    return 1 if low else 0


if __name__ == "__main__":
    raise SystemExit(main())
