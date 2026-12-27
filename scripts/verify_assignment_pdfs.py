"""Exercise the real HTTP routes with isolated synthetic records, save proofs and render every page."""

import argparse
import hashlib
import io
import json
import os
import sys
import sqlite3
from contextlib import closing
import tempfile
from pathlib import Path
import pymupdf
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw, ImageFont
import pypdfium2 as pdfium

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def exhibit_image(public):
    """Synthetic landscape/portrait attachments for consent workflow testing."""
    w, h = (1280, 740) if public else (900, 1100)
    ink, accent = "#102f44", "#14655e" if public else "#8c4124"
    im = Image.new("RGB", (w, h), "#f7f4ec")
    pen = ImageDraw.Draw(im)

    def label(x, y, s, sz, col=ink, face="Sans-Regular"):
        pen.text(
            (x, y),
            s,
            font=ImageFont.truetype(
                str(
                    Path(__file__).resolve().parents[1]
                    / "portal/pdf_engine/fonts"
                    / ("Liberation" + face + ".ttf")
                ),
                sz,
            ),
            fill=col,
        )

    pen.rectangle((0, 0, w, 102), fill=accent)
    label(
        55, 30, "ORAL HISTORY      /      CLASSROOM EXERCISE", 33, "white", "Sans-Bold"
    )
    label(
        55,
        158,
        "The morning market" if public else "Access decision",
        68,
        ink,
        "Serif-Bold",
    )
    label(
        55,
        264,
        (
            "Exhibit panel   /   Fictional account"
            if public
            else "Review record   /   Fictional request"
        ),
        36,
        accent,
    )
    lines = (
        [
            "By dawn the vendors had rolled their carts",
            "to the old entrance. We knew the market",
            "was open by the sound of wheels on stone.",
        ]
        if public
        else [
            "Approved for the gallery",
            "Edited text and chosen name",
            "Restricted to the archive",
            "Voice recording and review notes",
            "Requires a new decision",
            "Online reuse or distribution",
        ]
    )
    for i, line in enumerate(lines):
        label(
            55,
            370 + i * (67 if public else 96),
            line,
            48 if public else 39,
            ink if public or i % 2 else accent,
            "Serif-Regular" if public else "Sans-Regular" if i % 2 else "Sans-Bold",
        )
    pen.line((55, h - 102, w - 55, h - 102), fill=accent, width=3)
    label(
        55,
        h - 78,
        "SYNTHETIC ATTACHMENT     /     NO FIELDWORK",
        27,
        accent,
        "Sans-Bold",
    )
    out = io.BytesIO()
    im.save(out, "JPEG", quality=95)
    return out.getvalue()


def verify_printed_sql(doc):
    """Run only exact matches to trusted constants in the fixed offline example."""
    from portal.pdf_engine.database_demo import DDL, QUERY, run_demo

    schema, query = (" ".join(doc[index].get_text().split()) for index in (18, 19))
    with closing(sqlite3.connect(":memory:")) as db:
        db.execute("PRAGMA foreign_keys=ON")
        for sql in [q + ";" for q in DDL] + [QUERY]:
            source = query if sql == QUERY else schema
            pos = source.index(sql)
            literal = source[pos : pos + len(sql)]
            if literal != sql:
                raise ValueError("Printed SQL differs from the tested statement.")
            db.execute(literal)
        return run_demo()


DEFAULT_CASES = ["orders", "policy", "survey", "archive"]
LIVE_CHALLENGES = ["motor", "beam", "roots", "algorithm", "protocol", "history"]

# Additional offline cases use deterministic subject-specific content while
# exercising the same HTTP rendering, validation, PDF and Word export routes.
EXTRA_CASES = {
    "truss": ("mini", "truss", 17, "Structural Engineering", "title", ""),
    "truss-detailed": (
        "mini", "truss", 17, "Structural Engineering", "title",
        "Assume an ideal planar steel truss with loads applied at the joints. Compare tension members and compression members, and explain the limitations of the model.",
    ),
    "motor": ("mini", "motor", 16, "Electrical Machines", "topic", ""),
    "normalization": ("caseStudy", "normalization", 9, "Database Systems", "topic", ""),
    "algorithm": ("mini", "algorithm", 12, "Computer Science", "title", ""),
    "mathematics": ("caseStudy", "mathematics", 9, "Linear Algebra", "topic", ""),
    "experiment": ("caseStudy", "experiment", 9, "Biology", "topic", ""),
    "humanities": ("seminar", "humanities", 9, "History", "topic", ""),
    "title-only": ("caseStudy", "mathematics", 6, "Linear Algebra", "title", ""),
    "detailed-notes": (
        "caseStudy", "humanities", 9, "History", "topic",
        "Compare parliamentary leadership with pressure from commercial campaigners. Use qualitative analysis and distinguish primary accounts from later interpretations.",
    ),
}


def select_cases(parser, selected, live=False):
    available = list(dict.fromkeys(DEFAULT_CASES + LIVE_CHALLENGES + list(EXTRA_CASES)))
    if not selected:
        return list(dict.fromkeys(list(EXTRA_CASES) + LIVE_CHALLENGES + DEFAULT_CASES)) if live else list(DEFAULT_CASES)
    names = []
    for value in selected:
        for name in value.split(","):
            name = name.strip()
            if name == "all":
                group = list(dict.fromkeys(DEFAULT_CASES + list(EXTRA_CASES)))
            elif name == "default":
                group = DEFAULT_CASES
            elif name in available:
                group = [name]
            else:
                parser.error(f"unknown case '{name}'. Choose from: {', '.join(available)}, default, all")
            for item in group:
                if item not in names:
                    names.append(item)
    return names


def verify(root, live, selected=None):
    from main import app
    from portal.ai_provider import get_ai_provider_status
    from portal.pdf_engine.worked_examples import TOPICS
    from tests.test_pdf_contracts import _create_and_fill

    if live and not get_ai_provider_status()["configured"]:
        raise SystemExit("Live matrix blocked. No configured AI provider.")
    jobs = [
        ("mini", "orders", "Database Systems", "DB101"),
        ("caseStudy", "policy", "Artificial Intelligence", "AI101"),
        ("caseStudy", "survey", "Engineering Mathematics", "MATH101"),
        ("seminar", "archive", "Oral History", "HIST101"),
    ]
    challenges = {
        "motor": ("Electromechanical Design and Transient Analysis of Three Phase Induction Motors", 24),
        "beam": ("Simply supported beam with central point load", 16),
        "roots": ("Bisection method and error bounds", 16),
        "algorithm": ("A stable event coalescing algorithm for delayed sensor streams", 16),
        "protocol": ("Proposed experimental comparison of insulation cooling rates", 16),
        "history": ("Competing interpretations of the abolition of the Corn Laws", 9),
    }
    if live:
        jobs = [(kind,key,course,"GEN101") for kind,key,course in [
            ("mini","motor","Machines"), ("mini","beam","Structures"),
            ("caseStudy","roots","Numerical Methods"), ("mini","algorithm","Algorithms"),
            ("caseStudy","protocol","Physics"), ("seminar","history","History")
        ]] + jobs
    # The live request supplies known inputs. The provider still builds every section.
    notes = {
        "orders": (
            "Synthetic schema with Customers, Products, Orders and OrderLines. Key (OrderID, LineNo). "
            "Catalogue price and historical sale price differ. Show SQLite DDL and reproducible test cases. "
            "Assume decimal MB. Flat order lines 50000 × 240 bytes = 12000000 bytes. "
            "Assume Customers 10000 × 100 bytes, Products 2000 × 90 bytes, Orders 10000 × 40 bytes, "
            "OrderLines 50000 × 24 bytes. Illustrative tuple volumes, no latency measurements.\n"
            "Customers 1 MB\nProducts 0.18 MB\nOrders 0.4 MB\nOrderLines 1.2 MB\n"
            "Normalized 2780000 bytes. Saving 9220000 bytes. "
            "(12000000 − 2780000) / 12000000 × 100 = 76.83%"
        ),
        "policy": (
            "Assume discount 0.80. Ready run yields 6 points then equal chances of ready or worn. "
            "Ready throttle earns 4 points then ready. Worn repair yields 2 points then ready. "
            "Worn wait earns 1 point then worn. Run and repair policy values satisfy "
            "x = 6 + 0.40x + 0.40y and y = 2 + 0.80x. "
            "Ready 24.29 points, worn 21.43 points. Alternative throttle 23.43 points, wait 18.14 points."
        ),
        "survey": (
            "Level baseline 50 m, instrument 1.50 m above datum, illustrative angles. "
            "H = 1.50 + 50 × tan 30° = 30.37 m. Rises for 29.5°, 30° and 30.5° are "
            "28.29 m, 28.87 m and 29.45 m. Corresponding heights 29.79 m, 30.37 m and 30.95 m."
        ),
        "archive": "Fictional market account. Consent covers displaying edited text but excludes audio and online reuse. No fieldwork.",
    }
    from contextlib import ExitStack
    from unittest.mock import patch
    from portal import routes_assignments
    from scripts.assignment_fixtures import TOPICS as FIXTURES, build as build_fixture

    if selected is not None:
        chosen = []
        for key in selected:
            if not live and key in EXTRA_CASES:
                kind, fixture, n, course, mode, note = EXTRA_CASES[key]
                chosen.append((kind, key, course, "GEN101"))
            else:
                existing = {job[1]: job for job in jobs}
                if key in existing:
                    chosen.append(existing[key])
                elif key in EXTRA_CASES:
                    kind, fixture, n, course, mode, note = EXTRA_CASES[key]
                    chosen.append((kind, key, course, "GEN101"))
                elif key in challenges:
                    kind = {"beam": "mini", "roots": "caseStudy", "protocol": "caseStudy",
                            "history": "seminar"}[key]
                    chosen.append((kind, key, "General Studies", "GEN101"))
        jobs = chosen

    for folder in ("reports", "pages", "sheets"):
        (root / folder).mkdir(parents=True, exist_ok=True)

    results = {}
    failures = {}
    with TestClient(app, base_url="http://localhost:8000") as client, ExitStack() as stack:
        if not live:
            # Offline fixtures must remain deterministic even when the host has AI credentials.
            from portal.pdf_engine import planner, subject_review

            async def offline_review(plan, call, ledger=None):
                return {"status": "unreviewed"}

            async def offline_provider(*args, **kwargs):
                raise ValueError(
                    "The AI service is not configured on the server. Use the included Trigonometry example "
                    "or set GEMINI_API_KEY / OPENAI_API_KEY in server environment variables."
                )

            stack.enter_context(patch.object(subject_review, "review", offline_review))
            stack.enter_context(patch.object(planner, "provider_call", offline_provider))
        for kind, key, course, code in jobs:
            fixture = not live and selected is not None and key in EXTRA_CASES
            extra = {}
            if selected is not None and key in EXTRA_CASES and (fixture or key not in challenges):
                _, fixture_key, n, _, mode, note = EXTRA_CASES[key]
                topic = FIXTURES[fixture_key]["topic"]
                extra = dict(inputMode=mode, notes=note)
                if mode == "title":
                    extra["title"] = topic
            else:
                topic, n = challenges.get(key, TOPICS[kind])
            if key == "survey":
                topic = "Trigonometry"
            if live:
                branches = {
                    "Structural Engineering": "CIVIL", "Structures": "CIVIL",
                    "Electrical Machines": "EEE", "Machines": "EEE",
                    "Renewable Energy": "MEC",
                    "Computer Science": "CSE", "Database Systems": "CSE", "Algorithms": "CSE",
                }
                if course in branches:
                    extra["branchCode"] = branches[course]
            did = _create_and_fill(
                client,
                kind,
                topicInput=topic,
                totalPages=n,
                notes=extra.pop("notes", notes.get(key, "") if live else ""),
                courseTitle=course,
                courseCode=code,
                guideName="Example Guide",
                hodName="Dr. A. Example",
                coordinatorName="Example Coordinator" if kind != "mini" else "",
                contentSource="ai" if live or fixture else "sample",
                sdgs=["11"] if kind == "seminar" else ["9"],
                **extra,
            )
            base = f"/api/tools/assignments/drafts/{did}"
            if kind == "seminar":
                for public in [True, False]:
                    up = client.post(
                        base + "/files",
                        files={
                            "file": (
                                "exercise.jpg",
                                exhibit_image(public),
                                "image/jpeg",
                            )
                        },
                    )
                    up.raise_for_status()
            with ExitStack() as case_stack:
                if fixture:
                    from portal.db import db_session
                    from scripts.assignment_fixtures import fit as fit_fixture

                    with db_session() as conn:
                        owner = conn.execute(
                            "SELECT owner_id FROM assignment_drafts WHERE id = ?", (did,)
                        ).fetchone()[0]
                    template = routes_assignments._load_owned_draft(did, owner)["pinnedTemplate"]

                    async def fixture_plan(d, progress_cb=None, _key=fixture_key, _template=template):
                        return fit_fixture(_key, d, build_fixture(_key, d), _template)

                    case_stack.enter_context(patch.object(routes_assignments, "build_plan_async", fixture_plan))
                r = client.post(
                    base + "/render-pdf",
                    json={"action": "generate", "style": "modern", "includeAll": True},
                )
            if r.status_code != 200:
                if selected is None:
                    raise RuntimeError(key + " " + r.text[:500])
                failures[key] = f"HTTP {r.status_code}: {r.text[:1500]}"
                print(key, "FAILED", failures[key], flush=True)
                (root / "failures.json").write_text(json.dumps(failures, indent=2), encoding="utf-8")
                continue
            response = r.json()
            assert len(response["variants"]) == 3
            for style, v in response["variants"].items():
                name = key + "-" + style
                binary = client.get(v["downloadUrl"]).content
                assert (
                    binary.startswith(b"%PDF")
                    and binary == client.get(v["openUrl"]).content
                )
                qa = response["qa"]["styles"][style]
                assert qa["ok"] and qa["pages"] == n + (kind == "seminar")
                (root / "reports" / (name + ".pdf")).write_bytes(binary)
                word = client.get(v["docxUrl"])
                assert word.status_code == 200, word.text[:500]
                from docx import Document

                document = Document(io.BytesIO(word.content))
                assert response["reportPlan"]["title"] in [p.text for p in document.paragraphs]
                assert document.tables
                (root / "reports" / (name + ".docx")).write_bytes(word.content)
                if fixture:
                    contract = response["reportPlan"]["evidenceContract"]
                    assert FIXTURES[fixture_key]["discipline"] in contract["disciplines"]
                    assert response["reportPlan"]["evidenceLedger"]["entries"]
                    if extra.get("inputMode") == "title":
                        assert response["title"] == topic
                results[name] = {
                    **qa, "academicReview": response["qa"].get("academicReview", {"status": "unreviewed"}),
                    "source": "live" if live else ("offline-fixture" if fixture else "offline"),
                    "docx": name + ".docx",
                    "sha256": hashlib.sha256(binary).hexdigest(),
                }
                pages = []
                with pymupdf.open(stream=binary, filetype="pdf") as doc:
                    assert len(doc) == qa["pages"]
                    if not live and key == "orders":
                        results[name]["sql"] = verify_printed_sql(doc)
                    results[name]["bookmarks"] = len(doc.get_toc())
                    links = [l for pg in doc for l in pg.get_links()]
                    assert all(
                        0 <= l["page"] < len(doc) for l in links if l["kind"] == 1
                    )
                    results[name]["links"] = len(links)
                    for i, pg in enumerate(doc):
                        pix = pg.get_pixmap(dpi=144)
                        img = Image.frombytes(
                            "RGB", (pix.width, pix.height), pix.samples
                        )
                        img.save(root / "pages" / f"{name}-{i+1:02d}.png")
                        img.thumbnail((535, 757))
                        pages.append(img)
                assert len(v["pageUrls"]) == qa["pages"]
                doc = pdfium.PdfDocument(binary)
                for idx, url in enumerate(v["pageUrls"]):
                    page = doc[idx]
                    bmp = page.render(scale=1.65)
                    assert (
                        Image.open(io.BytesIO(client.get(url).content))
                        .convert("RGB")
                        .tobytes()
                        == bmp.to_pil().convert("RGB").tobytes()
                    )
                    bmp.close()
                    page.close()
                doc.close()
                for start in range(0, len(pages), 9):
                    group = pages[start : start + 9]
                    out = Image.new(
                        "RGB",
                        (544 * min(3, len(group)), 766 * ((len(group) + 2) // 3)),
                        "#adb6bd",
                    )
                    for i, img in enumerate(group):
                        out.paste(img, (5 + 544 * (i % 3), 5 + 766 * (i // 3)))
                    out.save(root / "sheets" / f"{name}-{start//9+1}.jpg", quality=92)
                print(
                    name,
                    qa["pages"],
                    "pages passed, matching preview and download",
                    flush=True,
                )
                (root / "metrics.json").write_text(json.dumps(results, indent=2))
    if failures:
        raise SystemExit("Verification failed for: " + ", ".join(failures))
    return results


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path, nargs="?", help="Directory for PDFs, Word documents and rendered pages")
    parser.add_argument("--live", action="store_true", help="Generate reports using the configured live AI provider")
    parser.add_argument(
        "--case", "--cases", dest="cases", action="append", metavar="CASE",
        help="Select a case; repeat or separate names with commas. Use 'all' for every offline case.",
    )
    parser.add_argument("--list-cases", action="store_true", help="List available verification cases and exit")
    args = parser.parse_args(argv)
    if args.list_cases:
        return parser, args
    if args.path is None:
        parser.error("the following arguments are required: path")
    args.cases = select_cases(parser, args.cases, args.live) if args.cases or args.live else None
    return parser, args


def main(argv=None):
    parser, args = parse_args(argv)
    if args.list_cases:
        print("Default: " + ", ".join(DEFAULT_CASES))
        print("Additional: " + ", ".join(EXTRA_CASES))
        print("Live challenges: " + ", ".join(LIVE_CHALLENGES))
        return
    with tempfile.TemporaryDirectory() as tmp:
        os.environ.update(
            PORTAL_DATA_DIR=tmp,
            PORTAL_DB_PATH=str(Path(tmp) / "fixture.db"),
            ENABLE_STUDENT_TOOLS="true",
        )
        verify(args.path, args.live, args.cases)


if __name__ == "__main__":
    main()
