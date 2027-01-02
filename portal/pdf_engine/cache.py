"""Owner-scoped, revision-pinned, expiring immutable PDF cache.
Prevents regenerating a different PDF at download time and rasterizes pages on demand from the exact same bytes."""
import hashlib
import json
import shutil
import threading
import tempfile
import time
import uuid
from pathlib import Path
from typing import Any, Optional

from portal import host_limits
from portal.db import EXPORTS_DIR
from portal.pdf_engine.report import STYLES, get_pdf_page_count, rasterize_pdf_page

PDF_CACHE_DIR = EXPORTS_DIR / "pdf_cache"
DEFAULT_TTL_SECONDS = 2 * 3600  # 2 hours
MAX_DISK_BYTES = host_limits.RENDER_DISK_BYTES
# Renders this recent may still be undelivered, so they are never evicted for space.
EVICTION_GRACE_SECONDS = 900

_cache_lock = threading.Lock()


_MISSING = "Rendered PDF not found or expired."


def _read_manifest(meta_file: Path) -> dict[str, Any]:
    """Read a render manifest, refusing damaged or incomplete records."""
    try:
        meta = json.loads(meta_file.read_text(encoding="utf-8"))
        if not isinstance(meta, dict) or not isinstance(meta.get("pdfSha256", {}), dict):
            raise ValueError(_MISSING)
        if not all(isinstance(meta.get(k), str) for k in ("renderId", "ownerId", "draftId", "revisionHash")):
            raise ValueError(_MISSING)
        if meta["renderId"] != meta_file.parent.name:
            raise ValueError(_MISSING)
        int(meta["expiresAt"]), int(meta["totalPages"])
    except (ValueError, KeyError, TypeError, OverflowError, RecursionError):
        raise FileNotFoundError(_MISSING) from None
    return meta


def _cleanup_expired() -> None:
    if not PDF_CACHE_DIR.exists():
        return
    now = int(time.time())
    for entry in PDF_CACHE_DIR.iterdir():
        if not entry.is_dir():
            continue
        meta_file = entry / "meta.json"
        try:
            if not meta_file.exists():
                if now - int(entry.stat().st_mtime) > DEFAULT_TTL_SECONDS:
                    shutil.rmtree(entry, ignore_errors=True)
                continue
            try:
                meta = _read_manifest(meta_file)
            except FileNotFoundError:
                # A damaged manifest has no expiry; age it out like an orphaned folder.
                if now - int(meta_file.stat().st_mtime) > DEFAULT_TTL_SECONDS:
                    shutil.rmtree(entry, ignore_errors=True)
                continue
            if int(meta["expiresAt"]) < now:
                shutil.rmtree(entry, ignore_errors=True)
        except Exception:
            pass


def _enforce_disk_limit(keep) -> None:
    """Evict the oldest renders of other drafts while the cache exceeds its disk budget."""
    try:
        rows = []
        for entry in PDF_CACHE_DIR.iterdir():
            if not entry.is_dir() or entry.name.startswith("."):
                continue
            try:
                size = sum(f.stat().st_size for f in entry.iterdir() if f.is_file())
                meta = _read_manifest(entry / "meta.json")
                rows.append((int(meta.get("createdAt", 0)), size, entry, meta))
            except (OSError, ValueError, TypeError):
                continue
        total = sum(row[1] for row in rows)
        if total <= MAX_DISK_BYTES:
            return
        cutoff = time.time() - EVICTION_GRACE_SECONDS
        for created, size, entry, meta in sorted(rows, key=lambda row: row[0]):
            if total <= MAX_DISK_BYTES or created > cutoff:
                break
            if (meta["ownerId"], meta["draftId"]) == keep:
                continue
            shutil.rmtree(entry, ignore_errors=True)
            total -= size
    except OSError:
        pass  # Eviction is housekeeping and must not fail a published render.


def compute_draft_revision_hash(
    *,
    report_type: str,
    draft_data: dict[str, Any],
    template_revision: int,
    files: list[dict[str, Any]],
) -> str:
    """Compute stable hash over draft content + uploaded files + template revision (excluding active pdfStyle)."""
    canonical_draft = {k: v for k, v in draft_data.items() if k not in ("pdfStyle",)}
    file_sig = [
        (f.get("id"), f.get("sortOrder"), f.get("rotation"), f.get("caption"), f.get("isGeotagged"))
        for f in files
    ]
    blob = json.dumps(
        {
            "reportType": report_type,
            "templateRevision": template_revision,
            "draft": canonical_draft,
            "files": file_sig,
        },
        sort_keys=True,
        ensure_ascii=False,
    )
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()[:24]


def store_rendered_variants(
    *,
    owner_id: str,
    draft_id: str,
    revision_hash: str,
    template_revision: int,
    report_title: str,
    binaries: dict[str, bytes],
    snapshot: Optional[dict[str, Any]] = None,
    expected_pages: Optional[int] = None,
    guard=None,
    keep_previous: bool = False,
    documents: Optional[dict[str, bytes]] = None,
) -> dict[str, Any]:
    """Persist all 3 immutable PDF binaries under one owner-scoped renderId."""
    with _cache_lock:
        PDF_CACHE_DIR.mkdir(parents=True, exist_ok=True)
        _cleanup_expired()

        # Prepare all variants in a private sibling on the same filesystem.
        # A failed write cannot revoke the last complete render.
        with tempfile.TemporaryDirectory(dir=PDF_CACHE_DIR, prefix=".pending-") as temp:
            render_id = uuid.uuid4().hex[:18]
            target_dir = Path(temp) / render_id
            target_dir.mkdir(parents=True, exist_ok=True)

            page_counts: dict[str, int] = {}
            for style_id, pdf_bytes in binaries.items():
                if style_id not in STYLES:
                    raise ValueError(f"Unsupported PDF style: {style_id}")
                if not pdf_bytes.startswith(b"%PDF"):
                    raise ValueError("Renderer did not produce a valid PDF.")
                (target_dir / f"{style_id}.pdf").write_bytes(pdf_bytes)
                page_counts[style_id] = get_pdf_page_count(pdf_bytes)

            counts_set = set(page_counts.values())
            if len(counts_set) != 1:
                raise ValueError(f"Page count mismatch across styles: {page_counts}")

            total_pages = next(iter(counts_set))
            if expected_pages is not None and total_pages != expected_pages:
                raise ValueError(f"Expected {expected_pages} pages, rendered {total_pages}.")
            now = int(time.time())
            snapshot_hash = None
            if snapshot is not None:
                from portal.pdf_engine.checkpoints import pack

                encoded = json.dumps(pack(snapshot), ensure_ascii=False, separators=(",", ":")).encode("utf-8")
                (target_dir / "content.json").write_bytes(encoded)
                snapshot_hash = hashlib.sha256(encoded).hexdigest()
            meta = {
                "renderId": render_id,
                "ownerId": owner_id,
                "draftId": draft_id,
                "revisionHash": revision_hash,
                "templateRevision": template_revision,
                "title": report_title,
                "totalPages": total_pages,
                "styles": sorted(binaries.keys()),
                "createdAt": now,
                "expiresAt": now + DEFAULT_TTL_SECONDS,
            }
            meta["pdfSha256"] = {style: hashlib.sha256(data).hexdigest() for style, data in binaries.items()}
            if snapshot_hash:
                meta["contentSha256"] = snapshot_hash
            if documents is not None:
                if set(documents) != set(binaries) or not all(v.startswith(b"PK") for v in documents.values()):
                    raise ValueError("The Word documents do not match the rendered PDF files.")
                for style_id, data in documents.items():
                    (target_dir / f"{style_id}.docx").write_bytes(data)
                meta["docxSha256"] = {style: hashlib.sha256(data).hexdigest() for style, data in documents.items()}
            (target_dir / "meta.json").write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
            # `guard` raises when the publisher was cancelled or replaced while files were written.
            if guard is None:
                target_dir.rename(PDF_CACHE_DIR / render_id)
            else:
                with guard():
                    target_dir.rename(PDF_CACHE_DIR / render_id)

        if not keep_previous:
            _remove_renders(owner_id, draft_id, keep=render_id)
            _enforce_disk_limit((owner_id, draft_id))

        return meta


def _remove_renders(owner_id: str, draft_id: str, keep: Optional[str] = None) -> None:
    """Invalidate older renders for this exact owner + draft so stale downloads cannot linger."""
    for entry in PDF_CACHE_DIR.iterdir():
        if not entry.is_dir() or entry.name == keep:
            continue
        meta_file = entry / "meta.json"
        try:
            if meta_file.exists():
                old_meta = json.loads(meta_file.read_text(encoding="utf-8"))
                if old_meta.get("ownerId") == owner_id and old_meta.get("draftId") == draft_id:
                    shutil.rmtree(entry, ignore_errors=True)
        except Exception:
            pass


def invalidate_draft_renders(owner_id: str, draft_id: str) -> None:
    """Immediately invalidate cached PDF renders when draft content/metadata/files change."""
    if not PDF_CACHE_DIR.exists():
        return
    with _cache_lock:
        _remove_renders(owner_id, draft_id)


def load_verified_render(
    *,
    render_id: str,
    owner_id: str,
    draft_id: str,
    style: str,
    expected_revision_hash: Optional[str] = None,
) -> tuple[Path, dict[str, Any]]:
    """Return immutable PDF file path and metadata after enforcing ownership, expiry, style, and revision match."""
    safe_id = Path(render_id).name
    if safe_id != render_id or style not in STYLES:
        raise FileNotFoundError("Invalid render reference.")
    target_dir = PDF_CACHE_DIR / safe_id
    meta_file = target_dir / "meta.json"
    pdf_file = target_dir / f"{style}.pdf"
    if not meta_file.exists() or not pdf_file.exists():
        raise FileNotFoundError("Rendered PDF not found or expired.")
    meta = _read_manifest(meta_file)
    if meta.get("ownerId") != owner_id or meta.get("draftId") != draft_id:
        raise PermissionError("Access denied.")
    if int(meta["expiresAt"]) < int(time.time()):
        shutil.rmtree(target_dir, ignore_errors=True)
        raise FileNotFoundError("Rendered PDF expired. Please re-render.")
    if expected_revision_hash and meta.get("revisionHash") != expected_revision_hash:
        raise ValueError("Draft changed after this PDF was rendered. Please generate or update the PDF again.")
    # Every live render was stored with digests, so a missing one is damage.
    expected = meta.get("pdfSha256", {}).get(style)
    if not expected or hashlib.sha256(pdf_file.read_bytes()).hexdigest() != expected:
        raise ValueError("The stored PDF could not be verified. Update the PDF to restore it.")
    return pdf_file, meta


def get_or_rasterize_page_png(
    *,
    render_id: str,
    owner_id: str,
    draft_id: str,
    style: str,
    page_num_1based: int,
    expected_revision_hash: Optional[str] = None,
    scale: float = 1.65,
) -> bytes:
    """Return cached PNG bytes for 1-based page_num rasterized directly from the exact immutable PDF bytes."""
    pdf_file, meta = load_verified_render(
        render_id=render_id,
        owner_id=owner_id,
        draft_id=draft_id,
        style=style,
        expected_revision_hash=expected_revision_hash,
    )
    total = int(meta["totalPages"])
    if page_num_1based < 1 or page_num_1based > total:
        raise IndexError("Page out of range.")
    png_path = pdf_file.parent / f"{style}_p{page_num_1based:03d}.png"
    if png_path.exists():
        cached = png_path.read_bytes()
        if cached.startswith(b"\x89PNG\r\n\x1a\n") and cached.rstrip().endswith(b"IEND\xaeB`\x82"):
            return cached
    png_bytes = rasterize_pdf_page(pdf_file.read_bytes(), page_num_1based - 1, scale=scale)
    # The preview cache is optional: serve the page even when it cannot be stored.
    # The folder is never recreated, so a withdrawn render stays gone.
    partial = png_path.with_name(f".{uuid.uuid4().hex}.tmp")
    try:
        partial.write_bytes(png_bytes)
        partial.replace(png_path)
    except OSError:
        try:
            partial.unlink(missing_ok=True)
        except OSError:
            pass
    return png_bytes


def stored_document(folder: Path, meta: dict, style: str) -> Optional[bytes]:
    """The Word document published with this render, or None when it must be rebuilt."""
    digests = meta.get("docxSha256")
    expected = digests.get(style) if isinstance(digests, dict) else None
    if not expected:
        return None
    try:
        data = (folder / f"{style}.docx").read_bytes()
    except OSError:
        return None
    return data if hashlib.sha256(data).hexdigest() == expected else None


def available(render_id, style=None) -> bool:
    """Whether a published render can still be downloaded."""
    try:
        meta = _read_manifest(PDF_CACHE_DIR / Path(str(render_id)).name / "meta.json")
        styles = meta.get("styles") or [next(iter(STYLES))]
        load_verified_render(render_id=str(render_id), owner_id=meta["ownerId"], draft_id=meta["draftId"],
                             style=style or styles[0])
    except (OSError, ValueError, TypeError, KeyError, IndexError):
        return False
    return True


def withdraw(render_id) -> None:
    with _cache_lock:
        shutil.rmtree(PDF_CACHE_DIR / Path(str(render_id)).name, ignore_errors=True)


def supersede_older(meta) -> None:
    """Revoke the draft's other renders once `meta` is the delivered one."""
    with _cache_lock:
        if (PDF_CACHE_DIR / meta["renderId"]).is_dir():
            _remove_renders(meta["ownerId"], meta["draftId"], keep=meta["renderId"])
            _enforce_disk_limit((meta["ownerId"], meta["draftId"]))
