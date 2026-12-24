#!/usr/bin/env python3
"""
Generate synthetic SRIT Student Portal sample exports:
  - 3 editable Word (.docx) documents: Mini Project (MEC), Case Study, Seminar Report (mixed portrait + landscape photos)
  - 2 editable PowerPoint (.pptx) decks: 6-slide Simple/Simple (Emerald) & 10-slide Detailed/Technical (Cobalt)
  - Optional LibreOffice + pdftoppm PNG page previews under samples_out/pages/

All data is 100% synthetic (no real student records or reference scans).
"""
import json
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from portal.ai_provider import build_deterministic_ppt_slides
from portal.diagram_renderer import sanitize_and_save_photo
from portal.layout_engine import build_and_stabilize_docx_sync, has_libreoffice
from portal.pptx_builder import build_deck_pptx

SEED_PATH = REPO_ROOT / "data" / "SRIT_Template_Seed.json"
OUT_DIR = REPO_ROOT / "samples_out"
PAGES_DIR = OUT_DIR / "pages"


def _make_synthetic_photo(path: Path, width: int, height: int, bg: tuple[int, int, int], label: str) -> Path:
    img = Image.new("RGB", (width, height), bg)
    draw = ImageDraw.Draw(img)
    draw.rectangle((24, 24, width - 24, height - 24), outline=(255, 255, 255), width=6)
    draw.rectangle((48, height // 2 - 48, width - 48, height // 2 + 48), fill=(18, 30, 52))
    draw.text((70, height // 2 - 14), label, fill=(255, 255, 255))
    raw = OUT_DIR / f"_raw_{path.name}"
    img.save(raw, format="JPEG", quality=92)
    raw_bytes = raw.read_bytes()
    raw.unlink(missing_ok=True)
    sanitize_and_save_photo(raw_bytes, path)
    return path


def _render_office_to_pngs(office_file: Path, sub_name: str) -> list[Path]:
    if not has_libreoffice():
        return []
    sub = PAGES_DIR / sub_name
    sub.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        ["soffice", "--headless", "--convert-to", "pdf", "--outdir", str(sub), str(office_file)],
        check=True,
        capture_output=True,
        timeout=45,
    )
    pdf_file = sub / f"{office_file.stem}.pdf"
    subprocess.run(
        ["pdftoppm", "-png", "-r", "140", str(pdf_file), str(sub / "page")],
        check=True,
        capture_output=True,
        timeout=45,
    )
    return sorted(sub.glob("page-*.png"))


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    PAGES_DIR.mkdir(parents=True, exist_ok=True)
    tpl = json.loads(SEED_PATH.read_text(encoding="utf-8"))

    # 1. Synthetic Mini Project (MEC branch -> showcases all 4 DM 1..DM 4 statements + diagram + PAGEREF TOC)
    mini_draft = {
        "branchCode": "MEC",
        "academicYear": "2026-2027",
        "title": "Compact Solar-Assisted Desalination Telemetry Rig",
        "studentName": "A. SYNTHETIC ENGINEER",
        "rollNumber": "234G1A0399",
        "courseCode": "23ME502",
        "courseTitle": "Applied Heat Transfer",
        "classLine": "III B.Tech – I Semester",
        "guideName": "Dr. R. Narayana",
        "guideQualifications": "M.Tech, Ph.D.",
        "guideDesignation": "Associate Professor",
        "coordinatorName": "Dr. R. Narayana",
        "coordinatorQualifications": "M.Tech, Ph.D.",
        "coordinatorDesignation": "Associate Professor",
        "hodName": "Dr. V. Lakshmi",
        "hodQualifications": "M.Tech, Ph.D.",
        "hodDesignation": "Professor & Head",
        "principalName": "Dr. M. Principal",
        "chairpersonName": "Smt. A. Chairperson",
        "secretaryName": "Sri B. Secretary",
        "style": {"fontFamily": "Times New Roman", "fontSize": 12, "lineSpacing": 1.5},
        "diagram": {
            "title": "System Architecture — Solar Thermal Desalination Loop",
            "type": "flow",
            "nodes": [
                {"id": "n1", "label": "Solar Collector"},
                {"id": "n2", "label": "Evaporator Tank"},
                {"id": "n3", "label": "Condenser Coil"},
                {"id": "n4", "label": "Telemetry Node"},
            ],
            "edges": [["n1", "n2"], ["n2", "n3"], ["n3", "n4"]],
        },
        "sections": {
            "abstract": (
                "Access to clean potable water in semi-arid regions requires energy-efficient desalination methods. "
                "This mini project designs and benchmarks a compact solar-assisted thermal desalination rig instrumented "
                "with temperature and conductivity telemetry sensors. Experimental runs confirm steady distillate output "
                "with low auxiliary electrical demand."
            ),
            "chapter1": (
                "Conventional reverse-osmosis plants rely heavily on continuous grid power and high-pressure membranes. "
                "Solar thermal stills offer a resilient alternative for decentralized rural communities, though passive basins "
                "suffer from modest daily yield.\n\n"
                "This study investigates an active heat-recovery loop paired with insulated phase-change thermal storage "
                "to sustain evaporation well past peak solar irradiance."
            ),
            "chapter2": (
                "The architecture integrates four modular stages: a selective-coated solar collector, a vacuum-insulated "
                "evaporator chamber, a counter-flow copper condenser coil, and a microcontroller telemetry unit sampling "
                "inlet temperature, vapor temperature, and distillate conductivity at 10-second intervals.\n\n"
                "Modular mechanical couplings simplify periodic descaling and allow direct thermal-balance instrumentation."
            ),
            "chapter3": (
                "A bench-scale prototype was assembled using food-grade stainless steel tubing, closed-cell elastomeric "
                "insulation, and calibrated K-type thermocouples. Sensor streams were logged over six 8-hour simulated "
                "irradiance cycles using controlled halogen heating profiles."
            ),
            "chapter4": (
                "Across synthetic benchmark cycles, the counter-flow condenser recovered 24% of latent heat to preheat "
                "incoming saline feedwater. Distillate conductivity remained below 45 uS/cm while daily yield rose by 18% "
                "relative to an unassisted single-slope reference still."
            ),
            "conclusion": (
                "The compact solar-assisted desalination rig demonstrates measurable thermal recovery and reliable real-time "
                "monitoring. Future extensions can evaluate low-cost Fresnel reflectors and automated brine-flush valves."
            ),
            "references": (
                "[1] F. P. Incropera and D. P. DeWitt, Fundamentals of Heat and Mass Transfer, Wiley.\n"
                "[2] G. N. Tiwari, Solar Energy: Fundamentals, Design, Modelling and Applications, Narosa."
            ),
        },
    }
    mini_path = OUT_DIR / "Mini_Project_Synthetic.docx"
    mini_meta = build_and_stabilize_docx_sync("mini", mini_draft, tpl, mini_path, attached_files=[])
    mini_pngs = _render_office_to_pngs(mini_path, "mini_project")
    print(f"Mini Project DOCX -> {mini_path} ({mini_meta['totalPages']} pages, {len(mini_pngs)} PNGs, converged={mini_meta['converged']})")

    # 2. Synthetic Case Study (Letter, 9-row table, 9 sections, 10-mark rubric blank Marks Obtained)
    cs_draft = {
        "academicYear": "2026-2027",
        "title": "Cold-Chain Pharmaceutical Sensor Reliability Case Study",
        "studentName": "B. SYNTHETIC ANALYST",
        "rollNumber": "234G1A0598",
        "department": "Computer Science & Engineering",
        "courseCode": "23CS404",
        "courseTitle": "Software Engineering",
        "courseType": "Theory",
        "regulation": "SRIT R23",
        "yearOfStudy": "II B.Tech",
        "semester": "II Semester",
        "section": "A",
        "assessmentLabel": "CAA",
        "sections": {
            "1": "Temperature-sensitive vaccines require uninterrupted 2–8 C storage from manufacturer to rural clinics.",
            "2": "Intermittent cellular coverage along highway corridors caused unlogged thermal excursions during transit.",
            "3": "Quantify packet loss causes and design a store-and-forward edge buffering protocol with zero silent gaps.",
            "4": "An embedded SQLite ring buffer paired with MQTT QoS 2 telemetry and signed sequence numbers was designed.",
            "5": "Threshold breaches trigger local buzzer alarms and prioritized SMS fallback packets on dual-SIM modems.",
            "6": "Compared against stateless HTTP polling, buffered MQTT reduced missed alerts from 11.4% to 0.0%.",
            "7": "Across a 30-day synthetic fleet trace, end-to-end data completeness reached 99.8% with 14% lower radio power.",
            "8": "Local durable persistence combined with idempotent server ingestion eliminates blind spots in mobile telemetry.",
            "9": "Deploy signed edge ring buffers and periodic health heartbeats for all regulated cold-chain vehicles.",
            "references": "[1] OASIS MQTT Version 5.0 Specification.\n[2] WHO Vaccine Cold Chain Monitoring Guidelines.",
        },
    }
    cs_path = OUT_DIR / "Case_Study_Synthetic.docx"
    cs_meta = build_and_stabilize_docx_sync("caseStudy", cs_draft, tpl, cs_path, attached_files=[])
    cs_pngs = _render_office_to_pngs(cs_path, "case_study")
    print(f"Case Study DOCX   -> {cs_path} ({cs_meta['totalPages']} pages, {len(cs_pngs)} PNGs)")

    # 3. Synthetic Seminar Report (Letter, 13-row table, mixed portrait + landscape photos)
    p1 = _make_synthetic_photo(OUT_DIR / "_photo_portrait.jpg", 640, 960, (24, 87, 192), "PORTRAIT 2:3 PHOTO")
    p2 = _make_synthetic_photo(OUT_DIR / "_photo_landscape.jpg", 1040, 620, (15, 107, 84), "LANDSCAPE 16:10 PHOTO")
    sem_files = [
        {"kind": "seminar_photo", "storedPath": str(p1), "caption": "Synthetic portrait presentation setup", "isGeotagged": False, "rotation": 0},
        {"kind": "seminar_photo", "storedPath": str(p2), "caption": "Synthetic landscape seminar hall overview", "isGeotagged": False, "rotation": 0},
    ]
    sem_draft = {
        "academicYear": "2026-2027",
        "title": "Federated Learning for Privacy-Preserving Medical Diagnostics",
        "studentName": "C. SYNTHETIC PRESENTER",
        "rollNumber": "234G1A3298",
        "department": "Computer Science & Engineering (Artificial Intelligence & Data Science)",
        "courseCode": "23AD605",
        "courseTitle": "Technical Seminar",
        "courseType": "Seminar",
        "regulation": "SRIT R23",
        "yearOfStudy": "III B.Tech",
        "semester": "II Semester",
        "section": "A",
        "guideName": "Dr. S. Guide",
        "guideDesignation": "Associate Professor",
        "presentationDate": "2026-10-18",
        "duration": "20 Minutes",
        "mode": "Offline",
        "sdgs": ["SDG 3", "SDG 9"],
        "sections": {
            "1": "Clinical AI models benefit from multi-hospital datasets, yet privacy regulations restrict centralizing patient scans.",
            "2": "Examine how federated averaging trains shared models across distributed hospitals without exporting raw records.",
            "3": "Clients compute local stochastic gradient updates and transmit only encrypted parameter deltas to an aggregator.",
            "4": "Differential privacy noise and secure aggregation protect individual patient samples against gradient inversion.",
            "5": "Multi-center radiology triage, diabetic retinopathy screening, and cross-institution ICU early warning models.",
            "6": "Non-IID data distributions, communication bottlenecks, and heterogeneous hospital compute budgets remain challenges.",
            "7": "Federated learning enables collaborative medical AI while keeping sensitive patient data inside hospital walls.",
            "references": "[1] B. McMahan et al., Communication-Efficient Learning of Deep Networks from Decentralized Data, AISTATS.",
        },
    }
    sem_path = OUT_DIR / "Seminar_Report_Synthetic.docx"
    sem_meta = build_and_stabilize_docx_sync("seminar", sem_draft, tpl, sem_path, attached_files=sem_files)
    sem_pngs = _render_office_to_pngs(sem_path, "seminar_report")
    p1.unlink(missing_ok=True)
    p2.unlink(missing_ok=True)
    print(f"Seminar DOCX      -> {sem_path} ({sem_meta['totalPages']} pages, {len(sem_pngs)} PNGs)")

    # 4 & 5. Two Synthetic PPTX Decks with different slide counts, simplicity, tones, and themes
    slides_6 = build_deterministic_ppt_slides(
        topic="Edge Computing in Smart Agriculture",
        course_title="IoT Systems",
        slide_count=6,
        simplicity="Simple",
        tone="Simple",
    )
    deck_6 = {
        "title": "Edge Computing in Smart Agriculture",
        "presenterName": "C. SYNTHETIC PRESENTER",
        "presenterRoll": "234G1A3298",
        "department": "Department of CSE (AI & DS)",
        "slideCount": 6,
        "simplicity": "Simple",
        "tone": "Simple",
        "theme": "emerald",
        "slides": slides_6,
    }
    ppt6_path = OUT_DIR / "Deck_6_Simple.pptx"
    m6 = build_deck_pptx(deck_6, ppt6_path)
    ppt6_pngs = _render_office_to_pngs(ppt6_path, "ppt_6_simple")
    print(f"PPTX 6-slide      -> {ppt6_path} (slides={m6['slideCount']}, warnings={len(m6['layoutWarnings'])}, {len(ppt6_pngs)} PNGs)")

    slides_10 = build_deterministic_ppt_slides(
        topic="Zero-Knowledge Proofs in Distributed Verification",
        course_title="Applied Cryptography",
        slide_count=10,
        simplicity="Detailed",
        tone="Technical",
    )
    deck_10 = {
        "title": "Zero-Knowledge Proofs in Distributed Verification",
        "presenterName": "A. SYNTHETIC ENGINEER",
        "presenterRoll": "234G1A0599",
        "department": "Department of CSE",
        "slideCount": 10,
        "simplicity": "Detailed",
        "tone": "Technical",
        "theme": "cobalt",
        "slides": slides_10,
    }
    ppt10_path = OUT_DIR / "Deck_10_Technical_Detailed.pptx"
    m10 = build_deck_pptx(deck_10, ppt10_path)
    ppt10_pngs = _render_office_to_pngs(ppt10_path, "ppt_10_technical")
    print(f"PPTX 10-slide     -> {ppt10_path} (slides={m10['slideCount']}, warnings={len(m10['layoutWarnings'])}, {len(ppt10_pngs)} PNGs)")


if __name__ == "__main__":
    main()
