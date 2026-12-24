import asyncio
import base64
import logging
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any, Optional

from pypdf import PdfReader

from portal.docx_builder import build_report_docx

logger = logging.getLogger("srit-portal.layout")

# Isolate heavy LibreOffice subprocesses from attendance requests (strictly 1 concurrent conversion)
_CONVERT_SEMAPHORE = asyncio.Semaphore(1)
CONVERT_TIMEOUT_SECONDS = 35


def has_libreoffice() -> bool:
    return bool(shutil.which("soffice") or shutil.which("libreoffice"))


def has_pdftoppm() -> bool:
    return bool(shutil.which("pdftoppm"))


def detect_font_substitution(requested_font: str) -> dict[str, Any]:
    """Detect whether the requested font is installed or substituted on this Linux host."""
    fc_match = shutil.which("fc-match")
    if not fc_match:
        return {
            "requestedFont": requested_font,
            "resolvedFont": requested_font,
            "substituted": False,
        }
    try:
        resolved = subprocess.check_output(
            [fc_match, "-f", "%{family}", requested_font],
            text=True,
            timeout=3,
        ).strip()
        substituted = resolved.lower() != requested_font.lower()
        return {
            "requestedFont": requested_font,
            "resolvedFont": resolved or requested_font,
            "substituted": substituted,
            "notice": (
                f"Preview rendered with '{resolved}' in place of '{requested_font}' "
                f"(the downloaded .docx still specifies '{requested_font}')."
                if substituted
                else ""
            ),
        }
    except Exception:
        return {"requestedFont": requested_font, "resolvedFont": requested_font, "substituted": False}


def _soffice_binary() -> str:
    return shutil.which("soffice") or shutil.which("libreoffice") or "soffice"


def _convert_office_to_pdf_sync(src_path: Path, out_dir: Path) -> Path:
    """Run headless LibreOffice in an isolated temp user profile to produce a PDF."""
    profile_dir = out_dir / "lo_profile"
    profile_dir.mkdir(parents=True, exist_ok=True)
    cmd = [
        _soffice_binary(),
        "--headless",
        "--nologo",
        "--nofirststartwizard",
        f"-env:UserInstallation=file://{profile_dir}",
        "--convert-to",
        "pdf",
        "--outdir",
        str(out_dir),
        str(src_path),
    ]
    proc = subprocess.run(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=CONVERT_TIMEOUT_SECONDS,
        check=False,
    )
    pdf_path = out_dir / f"{src_path.stem}.pdf"
    if proc.returncode != 0 or not pdf_path.exists():
        err = (proc.stderr or proc.stdout).decode("utf-8", errors="replace")[:300]
        raise RuntimeError(f"LibreOffice conversion failed: {err}")
    return pdf_path


def _extract_bookmark_pages_from_pdf(pdf_path: Path, bookmarks: list[dict[str, str]]) -> tuple[dict[str, str], int]:
    """Scan rendered PDF pages to find the exact 1-based page number of each bookmarked heading."""
    reader = PdfReader(str(pdf_path))
    total_pages = len(reader.pages)
    page_texts: list[str] = []
    for p in reader.pages:
        raw = p.extract_text() or ""
        norm = re.sub(r"\s+", " ", raw).strip().lower()
        page_texts.append(norm)

    # Identify Contents page so we don't match TOC rows as the actual chapter/section headings!
    contents_page_idx = -1
    for idx, txt in enumerate(page_texts):
        if "contents" in txt and "pg no" in txt:
            contents_page_idx = idx
            break

    found: dict[str, str] = {}
    search_floor = 0
    for bm in bookmarks:
        bm_name = bm["bookmark"]
        needle = re.sub(r"\s+", " ", bm["searchText"]).strip().lower()
        matched_page = None
        start_idx = 0 if bm_name == "toc_abstract" else max(search_floor, contents_page_idx + 1)

        for p_idx in range(start_idx, total_pages):
            if p_idx == contents_page_idx:
                continue
            if needle in page_texts[p_idx]:
                matched_page = p_idx + 1
                if bm_name != "toc_abstract":
                    search_floor = p_idx
                break

        # Fallback: loose prefix match if line wrapping split the heading text
        if matched_page is None and len(needle) > 10:
            short_needle = needle[: min(24, len(needle))]
            for p_idx in range(start_idx, total_pages):
                if p_idx == contents_page_idx:
                    continue
                if short_needle in page_texts[p_idx]:
                    matched_page = p_idx + 1
                    if bm_name != "toc_abstract":
                        search_floor = p_idx
                    break

        if matched_page is not None:
            found[bm_name] = str(min(matched_page, total_pages))

    return found, total_pages


def _render_pdf_to_pngs_sync(pdf_path: Path, out_dir: Path, dpi: int = 120, max_pages: int = 30) -> list[Path]:
    if not has_pdftoppm():
        return []
    prefix = out_dir / "page"
    subprocess.run(
        ["pdftoppm", "-png", "-r", str(dpi), "-l", str(max_pages), str(pdf_path), str(prefix)],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=CONVERT_TIMEOUT_SECONDS,
        check=True,
    )
    return sorted(out_dir.glob("page-*.png"))


def build_and_stabilize_docx_sync(
    report_type: str,
    draft_data: dict[str, Any],
    template: dict[str, Any],
    out_docx_path: Path,
    attached_files: Optional[list[dict[str, Any]]] = None,
    render_preview_pngs: bool = False,
    preview_dpi: int = 110,
) -> dict[str, Any]:
    """Build editable DOCX, then if headless LibreOffice is installed, repaginate in a bounded
    loop (max 3 iterations) until every PAGEREF in Contents stabilizes, store exact cached field
    results inside the DOCX, and optionally render paginated PNG previews from that exact revision."""
    meta = build_report_docx(
        report_type=report_type,
        draft_data=draft_data,
        template=template,
        out_path=out_docx_path,
        attached_files=attached_files,
    )
    font_info = detect_font_substitution(meta["font"])

    if not has_libreoffice():
        return {
            **meta,
            "engineAvailable": False,
            "paginated": False,
            "totalPages": None,
            "pagerefMap": {},
            "converged": False,
            "iterations": 0,
            "fontInfo": font_info,
            "wordRefreshHint": (
                "Server-side LibreOffice pagination is unavailable in this environment. "
                "Your editable .docx contains live Word PAGEREF fields — open it in Microsoft Word "
                "and press Ctrl+A then F9 (Update Field) to refresh Contents page numbers."
            ),
            "previewImagesBase64": [],
        }

    bookmarks = meta.get("bookmarks") or []
    prev_map: dict[str, str] = {}
    final_map: dict[str, str] = {}
    total_pages = 0
    converged = False
    iterations = 0
    preview_b64: list[str] = []

    with tempfile.TemporaryDirectory(prefix="srit_lo_") as tmp_str:
        tmp_dir = Path(tmp_str)
        max_iters = 3 if (report_type == "mini" and bookmarks) else 1
        last_pdf: Optional[Path] = None

        for i in range(1, max_iters + 1):
            iterations = i
            iter_dir = tmp_dir / f"iter_{i}"
            iter_dir.mkdir(parents=True, exist_ok=True)
            pdf_path = _convert_office_to_pdf_sync(out_docx_path, iter_dir)
            last_pdf = pdf_path

            if report_type == "mini" and bookmarks:
                cur_map, total_pages = _extract_bookmark_pages_from_pdf(pdf_path, bookmarks)
                final_map = cur_map
                if cur_map and cur_map == prev_map:
                    converged = True
                    break
                prev_map = dict(cur_map)
                # Rebuild the DOCX with exact stabilized PAGEREF cached results inside word/document.xml
                build_report_docx(
                    report_type=report_type,
                    draft_data=draft_data,
                    template=template,
                    out_path=out_docx_path,
                    attached_files=attached_files,
                    pageref_overrides=cur_map,
                )
            else:
                reader = PdfReader(str(pdf_path))
                total_pages = len(reader.pages)
                converged = True
                break

        # If we rebuilt on the last iteration without re-converting, do one final PDF pass so preview matches the exact exported DOCX
        if report_type == "mini" and bookmarks and not converged:
            final_dir = tmp_dir / "iter_final"
            final_dir.mkdir(parents=True, exist_ok=True)
            last_pdf = _convert_office_to_pdf_sync(out_docx_path, final_dir)
            final_map, total_pages = _extract_bookmark_pages_from_pdf(last_pdf, bookmarks)
            converged = final_map == prev_map

        if render_preview_pngs and last_pdf and last_pdf.exists():
            png_dir = tmp_dir / "pngs"
            png_dir.mkdir(parents=True, exist_ok=True)
            png_paths = _render_pdf_to_pngs_sync(last_pdf, png_dir, dpi=preview_dpi)
            for p in png_paths:
                preview_b64.append(base64.b64encode(p.read_bytes()).decode("ascii"))

    return {
        **meta,
        "engineAvailable": True,
        "paginated": True,
        "totalPages": total_pages,
        "pagerefMap": final_map,
        "converged": converged,
        "iterations": iterations,
        "fontInfo": font_info,
        "wordRefreshHint": "",
        "previewImagesBase64": preview_b64,
    }


async def build_and_stabilize_docx(
    report_type: str,
    draft_data: dict[str, Any],
    template: dict[str, Any],
    out_docx_path: Path,
    attached_files: Optional[list[dict[str, Any]]] = None,
    render_preview_pngs: bool = False,
    preview_dpi: int = 110,
) -> dict[str, Any]:
    async with _CONVERT_SEMAPHORE:
        return await asyncio.to_thread(
            build_and_stabilize_docx_sync,
            report_type,
            draft_data,
            template,
            out_docx_path,
            attached_files,
            render_preview_pngs,
            preview_dpi,
        )


def render_pptx_preview_sync(pptx_path: Path, out_dir: Path, dpi: int = 110) -> tuple[int, list[Path]]:
    if not has_libreoffice():
        return 0, []
    pdf_path = _convert_office_to_pdf_sync(pptx_path, out_dir)
    reader = PdfReader(str(pdf_path))
    pngs = _render_pdf_to_pngs_sync(pdf_path, out_dir, dpi=dpi)
    return len(reader.pages), pngs


async def render_pptx_preview(pptx_path: Path, out_dir: Path, dpi: int = 110) -> tuple[int, list[Path]]:
    async with _CONVERT_SEMAPHORE:
        return await asyncio.to_thread(render_pptx_preview_sync, pptx_path, out_dir, dpi)
