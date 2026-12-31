"""Deterministically re-export saved SRIT reports (0 LLM calls) through the real portal pipeline.

Usage:
    python3 docs/live-verification-v15/runner/reexport_saved.py <out_dir> <src_run_dir>:<case> [...]
"""

from __future__ import annotations

import copy
import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path

_run_root = Path(
    os.environ.get("SRIT_RUN_ROOT")
    or (r"C:\tmp\srit-v15" if os.name == "nt" else "/tmp/srit-v15")
)
_secret_file = Path(
    os.environ.get("SRIT_SECRET_FILE")
    or (
        r"C:\cursor\stores\self\srit-v15\verification-session-secret"
        if os.name == "nt"
        else str(_run_root / "verification-session-secret")
    )
)
if not os.environ.get("PORTAL_SESSION_SECRET") and not os.environ.get("ADMIN_SECRET"):
    os.environ["PORTAL_SESSION_SECRET"] = _secret_file.read_text(encoding="utf8").strip()

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO))
os.chdir(REPO)

from portal import report_docx, routes_assignments  # noqa: E402
from portal.pdf_engine import display_consistency  # noqa: E402
from scripts.verify_assignment_pdfs import exhibit_image  # noqa: E402

STYLES = ["modern", "classic", "original"]


def _find_response(src_dir: Path, case: str) -> Path:
    candidates = [
        src_dir / f"{case}-response.json",
        src_dir / case / f"{case}-response.json",
    ]
    for path in candidates:
        if path.exists():
            return path
    raise FileNotFoundError(f"Could not find response JSON for {case} under {src_dir}")


def _write_revision(out_dir: Path) -> dict:
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=REPO, text=True).strip()
    diff = subprocess.check_output(["git", "diff", "HEAD"], cwd=REPO)
    info = {
        "commit": commit,
        "workingTreeDirty": bool(diff),
        "workingTreeChangesSha256": hashlib.sha256(diff).hexdigest() if diff else None,
        "started": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "mode": "deterministic-reexport-0-llm",
    }
    (out_dir / "revision.json").write_text(json.dumps(info, indent=2), encoding="utf8")
    return info


def _load_seminar_photos(src_dir: Path) -> list[bytes]:
    found = sorted(src_dir.glob("data/**/*"))
    img_bytes = []
    for f in found:
        if f.is_file() and f.suffix.lower() in (".jpg", ".jpeg", ".png"):
            img_bytes.append(f.read_bytes())
    if len(img_bytes) >= 2:
        return img_bytes[:2]
    return [exhibit_image(True), exhibit_image(False)]


def main() -> int:
    if len(sys.argv) < 3:
        print("Usage: reexport_saved.py <out_dir> <src_run_dir>:<case> [...]", file=sys.stderr)
        return 2

    out_dir = Path(sys.argv[1]).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    # Keep re-export caches isolated from live checkpoints/data.
    tmp_data = out_dir / "data"
    tmp_data.mkdir(exist_ok=True)
    os.environ["PORTAL_DATA_DIR"] = str(tmp_data)
    os.environ["PORTAL_DB_PATH"] = str(tmp_data / "reexport.db")

    template_seed = json.loads((REPO / "data" / "SRIT_Template_Seed.json").read_text(encoding="utf8"))
    _write_revision(out_dir)

    failures: list[tuple[str, str]] = []
    for spec in sys.argv[2:]:
        src_str, case = spec.rsplit(":", 1)
        src_dir = Path(src_str).resolve()
        started = time.time()
        try:
            resp_path = _find_response(src_dir, case)
            saved = json.loads(resp_path.read_text(encoding="utf8"))
            response = copy.deepcopy(saved["response"])
            if saved.get("status") != 200:
                raise RuntimeError(f"Source response status is {saved.get('status')}")

            plan = copy.deepcopy(response["reportPlan"])
            draft = copy.deepcopy(response.get("draft") or {})
            kind = response.get("reportType") or (plan.get("generatedFor") or {}).get("kind") or "mini"
            if "reportPlan" not in draft:
                draft["reportPlan"] = plan

            existing = {
                "reportType": kind,
                "pinnedTemplate": template_seed,
                "draft": draft,
                "files": [],
            }
            # Temporarily bypass disk-backed photo loader for seminar cases so we use saved/fixture exhibits.
            if kind == "seminar":
                orig_loader = routes_assignments._load_prepared_seminar_photos
                photos = _load_seminar_photos(src_dir)
                routes_assignments._load_prepared_seminar_photos = lambda _files, _p=photos: _p
                try:
                    d = routes_assignments._prepare_render_input(existing, None)
                finally:
                    routes_assignments._load_prepared_seminar_photos = orig_loader
            else:
                d = routes_assignments._prepare_render_input(existing, None)

            display_consistency.normalize_generated_display(plan, d.get("notes", ""))

            binaries, primary_qa, qa_by_style, _strict = routes_assignments._render_binaries_sync(
                d, plan, STYLES, template_seed
            )

            case_reports = out_dir / case / "reports"
            case_reports.mkdir(parents=True, exist_ok=True)
            for st in STYLES:
                pdf_bytes = binaries[st]
                (case_reports / f"{case}-{st}.pdf").write_bytes(pdf_bytes)
                docx_bytes = report_docx.build(d, plan, template_seed, st)
                (case_reports / f"{case}-{st}.docx").write_bytes(docx_bytes)

            # Preserve signed academicReview/pagination metadata from the baseline export while storing updated plan/qa.
            old_review = (response.get("qa") or {}).get("academicReview")
            new_qa = copy.deepcopy(primary_qa)
            if isinstance(old_review, dict):
                new_qa["academicReview"] = old_review
            response["qa"] = new_qa
            response["reportPlan"] = plan
            response["draft"]["reportPlan"] = plan
            if "variants" in response and isinstance(response["variants"], dict):
                for st in STYLES:
                    if st in response["variants"] and isinstance(response["variants"][st], dict):
                        st_qa = copy.deepcopy(qa_by_style.get(st) or {})
                        if isinstance(old_review, dict):
                            st_qa["academicReview"] = old_review
                        response["variants"][st]["qa"] = st_qa

            out_saved = {
                "status": 200,
                "seconds": round(time.time() - started, 2),
                "source": str(resp_path),
                "response": response,
            }
            (out_dir / f"{case}-response.json").write_text(
                json.dumps(out_saved, indent=2, ensure_ascii=False), encoding="utf8"
            )
            print(
                f"OK {case} ({kind}, {d['pages']}p, {time.time() - started:.2f}s) "
                f"fills={[round(float(min((qa_by_style[s].get('fill') or {1: 0}).values())), 1) for s in STYLES]}",
                flush=True,
            )
        except Exception as exc:
            failures.append((case, f"{type(exc).__name__}: {exc}"))
            print(f"FAIL {case}: {type(exc).__name__}: {exc}", flush=True)

    print(f"DONE {len(sys.argv) - 2 - len(failures)}/{len(sys.argv) - 2} ok, {len(failures)} failed", flush=True)
    if failures:
        for c, err in failures:
            print(f"  {c}: {err}", flush=True)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
