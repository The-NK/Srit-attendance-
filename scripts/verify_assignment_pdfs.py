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


def verify(root, live):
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
    for folder in ("reports", "pages", "sheets"):
        (root / folder).mkdir(parents=True, exist_ok=True)

    results = {}
    with TestClient(app, base_url="http://localhost:8000") as client:
        for kind, key, course, code in jobs:
            topic, n = challenges.get(key, TOPICS[kind])
            if key == "survey":
                topic = "Trigonometry"
            did = _create_and_fill(
                client,
                kind,
                topicInput=topic,
                totalPages=n,
                notes=notes.get(key, "") if live else "",
                courseTitle=course,
                courseCode=code,
                guideName="Example Guide",
                hodName="Dr. A. Example",
                coordinatorName="Example Coordinator" if kind != "mini" else "",
                contentSource="ai" if live else "sample",
                sdgs=["11"] if kind == "seminar" else ["9"],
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
            r = client.post(
                base + "/render-pdf",
                json={"action": "generate", "style": "modern", "includeAll": True},
            )
            if r.status_code != 200:
                raise RuntimeError(key + " " + r.text[:500])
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
                results[name] = {
                    **qa, "academicReview": response["qa"].get("academicReview", {"status": "unreviewed"}),
                    "source": "live" if live else "offline",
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


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("path", type=Path)
    parser.add_argument("--live", action="store_true")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        os.environ.update(
            PORTAL_DATA_DIR=tmp,
            PORTAL_DB_PATH=str(Path(tmp) / "fixture.db"),
            ENABLE_STUDENT_TOOLS="true",
        )
        verify(args.path, args.live)
