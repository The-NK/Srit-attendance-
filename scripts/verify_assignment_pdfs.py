"""Exercise the real HTTP routes with isolated synthetic records, save proofs and render every page."""

import argparse
import hashlib
import io
import json
import os
import re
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


CUSTOM_PAGES = {"mini": (12, 24), "caseStudy": (6, 18), "seminar": (9, 9)}
CUSTOM_FIELDS = {"name", "kind", "pages", "topic", "course", "mode", "notes", "branch"}


def custom_case(name, case):
    """Validate one custom report request: any title or topic, notes, report type and page count."""
    if not isinstance(case, dict):
        raise ValueError(f"Custom case '{name}' must be a JSON object.")
    name = str(case.get("name") or name or "").strip()
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,39}", name):
        raise ValueError(f"Custom case name '{name}' must use 1-40 lowercase letters, digits or hyphens.")
    if name in DEFAULT_CASES + LIVE_CHALLENGES or name in EXTRA_CASES:
        raise ValueError(f"Custom case name '{name}' is already a built-in case.")
    unknown = set(case) - CUSTOM_FIELDS
    if unknown:
        raise ValueError(f"Custom case '{name}' has unknown fields: {', '.join(sorted(unknown))}.")
    kind = case.get("kind", "caseStudy")
    if kind not in CUSTOM_PAGES:
        raise ValueError(f"Custom case '{name}': kind must be one of {', '.join(CUSTOM_PAGES)}.")
    low, high = CUSTOM_PAGES[kind]
    pages = case.get("pages", low)
    if isinstance(pages, bool) or not isinstance(pages, int) or not low <= pages <= high:
        raise ValueError(f"Custom case '{name}': a {kind} report needs {low}-{high} pages.")
    topic = " ".join(str(case.get("topic") or "").split())
    if not 3 <= len(topic) <= 240:
        raise ValueError(f"Custom case '{name}': topic must contain 3-240 characters.")
    mode = case.get("mode", "title")
    if mode not in ("title", "topic"):
        raise ValueError(f"Custom case '{name}': mode must be 'title' or 'topic'.")
    notes = str(case.get("notes") or "").strip()
    if len(notes) > 4000:
        raise ValueError(f"Custom case '{name}': notes must contain at most 4000 characters.")
    course = " ".join(str(case.get("course") or "General Studies").split())[:80]
    branch = str(case.get("branch") or "").strip().upper()
    return name, dict(kind=kind, pages=pages, topic=topic, course=course, mode=mode, notes=notes, branch=branch)


def load_custom_cases(values):
    """Read custom cases from JSON files or inline JSON: an object keyed by case name or a list of objects."""
    cases = {}
    for value in values or []:
        try:
            text = Path(value).read_text(encoding="utf-8") if Path(value).is_file() else value
        except OSError:
            text = value
        try:
            data = json.loads(text)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Custom cases must be a JSON file or JSON text ({exc.msg}).") from None
        if isinstance(data, dict):
            items = list(data.items())
        elif isinstance(data, list):
            items = [(None, case) for case in data]
        else:
            raise ValueError("Custom cases must be a JSON object or list.")
        for name, case in items:
            name, case = custom_case(name, case)
            if name in cases:
                raise ValueError(f"Custom case '{name}' is defined more than once.")
            cases[name] = case
    return cases


def select_cases(parser, selected, live=False, custom=()):
    available = list(dict.fromkeys(DEFAULT_CASES + LIVE_CHALLENGES + list(EXTRA_CASES) + list(custom)))
    if not selected:
        if custom:
            return list(custom)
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


HUMANITIES_DEPARTMENTS = {
    "History", "Sociology", "Political Science", "Economics", "English Literature", "Psychology", "Geography",
}


def custom_department(course):
    """Give a humanities course its own department on the cover of a live verification report."""
    if course not in HUMANITIES_DEPARTMENTS:
        return {}
    return dict(branchCode="CUSTOM", customBranch=course, customDepartment=f"Department of {course}")


def verify(root, live, selected=None, custom=None):
    from main import app
    from portal.ai_provider import get_ai_provider_status
    from portal.pdf_engine.worked_examples import TOPICS
    from tests.test_pdf_contracts import _create_and_fill

    custom = custom or {}
    if custom and not live:
        raise SystemExit(
            "Custom topics need --live: offline content exists only for the bundled fixtures."
        )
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
            if key in custom:
                chosen.append((custom[key]["kind"], key, custom[key]["course"], "GEN101"))
            elif not live and key in EXTRA_CASES:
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
            if key in custom:
                case = custom[key]
                topic, n = case["topic"], case["pages"]
                extra = dict(inputMode=case["mode"], notes=case["notes"])
                if case["mode"] == "title":
                    extra["title"] = topic
                if case["branch"]:
                    extra["branchCode"] = case["branch"]
            elif selected is not None and key in EXTRA_CASES and (fixture or key not in challenges):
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
                    "Civil Engineering": "CIVIL", "Transportation Engineering": "CIVIL",
                    "Agricultural Engineering": "CIVIL",
                    "Electrical Machines": "EEE", "Machines": "EEE",
                    "Electrical Engineering": "EEE",
                    "Renewable Energy": "MEC", "Mechanical Engineering": "MEC",
                    "Electronics Engineering": "ECE",
                    "Electronics and Communication Engineering": "ECE",
                    "Computer Science": "CSE", "Database Systems": "CSE", "Algorithms": "CSE",
                    "Data Science": "CAD",
                }
                if course in branches and "branchCode" not in extra:
                    extra["branchCode"] = branches[course]
                elif (key in EXTRA_CASES or key in custom) and "branchCode" not in extra:
                    extra.update(custom_department(course))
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
                    # Fixed layout fixtures carry no signed evidence.
                    case_stack.enter_context(patch("portal.pdf_engine.publication.required", lambda: False))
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
    attempted = [job[1] for job in jobs]
    summary = dict(
        attempted=len(attempted), passed=len(attempted) - len(failures),
        successRate=f"{len(attempted) - len(failures)}/{len(attempted)}",
        failed=sorted(failures), custom={k: v for k, v in custom.items() if k in attempted},
    )
    (root / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print("Cases passed:", summary["successRate"], flush=True)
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
    parser.add_argument(
        "--custom", action="append", metavar="JSON",
        help="Custom cases as a JSON file or JSON text: an object keyed by case name, or a list of objects "
             "with name, kind (mini, caseStudy or seminar), pages, topic, course, mode (title or topic), "
             "notes and branch. Requires --live.",
    )
    single = parser.add_argument_group("single custom case")
    single.add_argument("--topic", help="Report title or topic for one custom case")
    single.add_argument("--name", default="custom", help="Name of the custom case (default: custom)")
    single.add_argument("--kind", choices=sorted(CUSTOM_PAGES), default="caseStudy")
    single.add_argument("--pages", type=int)
    single.add_argument("--course", default="General Studies")
    single.add_argument("--mode", choices=["title", "topic"], default="title")
    single.add_argument("--notes", default="")
    single.add_argument("--branch", default="")
    args = parser.parse_args(argv)
    if args.list_cases:
        return parser, args
    if args.path is None:
        parser.error("the following arguments are required: path")
    try:
        args.custom = load_custom_cases(args.custom)
        if args.topic:
            name, case = custom_case(args.name, dict(
                kind=args.kind, topic=args.topic, course=args.course, mode=args.mode,
                notes=args.notes, branch=args.branch,
                **({"pages": args.pages} if args.pages is not None else {}),
            ))
            if name in args.custom:
                raise ValueError(f"Custom case '{name}' is defined more than once.")
            args.custom[name] = case
    except ValueError as exc:
        parser.error(str(exc))
    if args.custom and not args.live:
        parser.error("custom topics need --live: offline content exists only for the bundled fixtures")
    chosen = args.cases or args.live or args.custom
    args.cases = select_cases(parser, args.cases, args.live, args.custom) if chosen else None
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
        verify(args.path, args.live, args.cases, args.custom)


if __name__ == "__main__":
    main()
