"""Content validation for newly shared student notes."""

from __future__ import annotations

import io
import posixpath
import re
import struct
import unicodedata
import warnings
import zipfile
import zlib
from pathlib import PurePosixPath

from fastapi import HTTPException
from lxml import etree
from PIL import Image
from pypdf import PdfReader
from pypdf.generic import ArrayObject, DictionaryObject, IndirectObject, NameObject

ALLOWED_NOTE_TYPES: dict[str, tuple[str, tuple[bytes, ...]]] = {
    ".pdf": ("application/pdf", (b"%PDF-",)),
    ".docx": ("application/vnd.openxmlformats-officedocument.wordprocessingml.document", (b"PK\x03\x04",)),
    ".pptx": ("application/vnd.openxmlformats-officedocument.presentationml.presentation", (b"PK\x03\x04",)),
    ".png": ("image/png", (b"\x89PNG\r\n\x1a\n",)),
    ".jpg": ("image/jpeg", (b"\xff\xd8\xff",)),
    ".jpeg": ("image/jpeg", (b"\xff\xd8\xff",)),
    ".txt": ("text/plain; charset=utf-8", ()),
}

MAX_ARCHIVE_ENTRIES = 1500
MAX_ARCHIVE_EXPANDED = 60 * 1024 * 1024
MAX_ARCHIVE_ENTRY = 25 * 1024 * 1024
MAX_IMAGE_PIXELS = 40_000_000

_BIDI = {"\u202a", "\u202b", "\u202c", "\u202d", "\u202e", "\u2066", "\u2067", "\u2068", "\u2069", "\u200e", "\u200f"}
_DANGEROUS_EXT = {
    "exe", "dll", "com", "bat", "cmd", "scr", "msi", "ps1", "vbs", "vbe", "js", "jse",
    "wsf", "hta", "jar", "sh", "php", "phtml", "asp", "aspx", "jsp", "html", "htm",
    "svg", "docm", "pptm", "xlsm", "lnk",
}
_PDF_ACTIVE = {
    "/JavaScript", "/JS", "/Launch", "/EmbeddedFile", "/EmbeddedFiles", "/RichMedia",
    "/SubmitForm", "/ImportData", "/GoToR", "/GoToE", "/XFA", "/Rendition",
}


def bad(message: str, status: int = 400) -> HTTPException:
    return HTTPException(status_code=status, detail=message)


def validate_filename(filename: str) -> str:
    if not isinstance(filename, str) or not filename.strip():
        raise bad("Choose a file with a valid filename.")
    if len(filename) > 255:
        raise bad("The filename is too long. Rename the file to 255 characters or fewer.")
    if any(c in filename for c in '/\\:') or filename in (".", ".."):
        raise bad("The filename must not contain a folder path. Rename the file and upload it again.")
    for c in filename:
        if unicodedata.category(c) in ("Cc", "Cs") or c in _BIDI:
            raise bad("The filename contains unsupported characters. Rename the file and upload it again.")
    ext = PurePosixPath(filename).suffix.lower()
    if ext not in ALLOWED_NOTE_TYPES:
        raise bad("Unsupported file type. Allowed formats: PDF, DOCX, PPTX, PNG, JPG, TXT.")
    parts = filename.lower().strip().split(".")
    if any(p.strip() in _DANGEROUS_EXT for p in parts[1:-1]):
        raise bad("The filename contains a potentially unsafe double extension. Rename the file and upload it again.")
    return ext


def validate_mime(ext: str, declared: str | None) -> None:
    if declared is None or not declared.strip():
        return
    pieces = [p.strip().lower() for p in declared.split(";")]
    mime = pieces[0]
    expected = ALLOWED_NOTE_TYPES[ext][0].split(";")[0]
    accepted = {expected, "application/octet-stream"}
    if ext in (".jpg", ".jpeg"):
        accepted.update({"image/jpg", "image/pjpeg"})
    if ext in (".docx", ".pptx"):
        accepted.update({"application/zip", "application/x-zip-compressed"})
    if mime not in accepted:
        raise bad("The declared file type does not match the filename. Export the file again and retry.", 415)
    if ext == ".txt" and mime == "text/plain":
        for param in pieces[1:]:
            if param.startswith("charset="):
                charset = param.split("=", 1)[1].strip().strip('"')
                if charset not in ("utf-8", "utf8", "us-ascii"):
                    raise bad("Text files must be valid UTF-8.", 415)


def validate_metadata(value: str, label: str, minimum: int, maximum: int, multiline: bool = False) -> str:
    clean = unicodedata.normalize("NFC", value or "").strip()
    if len(clean) < minimum:
        if label == "Title":
            raise bad("Please enter a descriptive note title (at least 3 characters).")
        raise bad(f"{label} must contain at least {minimum} character{'s' if minimum != 1 else ''}.")
    if len(clean) > maximum:
        raise bad(f"{label} must be {maximum} characters or fewer.")
    for c in clean:
        if multiline and c in "\n\r\t":
            continue
        if unicodedata.category(c) in ("Cc", "Cs") or c in _BIDI:
            raise bad(f"{label} contains unsupported characters.")
    if minimum and not any(c.isalnum() for c in clean):
        raise bad(f"{label} must contain letters or numbers.")
    return clean


class ActivePdfError(ValueError):
    pass


def check_pdf_active(data: bytes) -> PdfReader:
    normalized = re.sub(rb"#([0-9a-fA-F]{2})", lambda m: bytes([int(m.group(1), 16)]), data)
    for name in _PDF_ACTIVE:
        if re.search(re.escape(name.encode()) + rb"(?![A-Za-z0-9_.-])", normalized):
            raise ActivePdfError(name)

    reader = PdfReader(io.BytesIO(data), strict=False)
    if reader.is_encrypted:
        raise ActivePdfError("encrypted")

    stack: list[object] = [reader.trailer]
    count = 0
    for gen, entries in reader.xref.items():
        for num in entries:
            if num:
                stack.append(IndirectObject(num, gen, reader))
                count += 1
    for num in reader.xref_objStm:
        stack.append(IndirectObject(num, 0, reader))
        count += 1
    if count > 20000:
        raise ValueError("Too many PDF objects")

    seen_indirect: set[tuple[int, int]] = set()
    seen_direct: set[int] = set()
    visited = 0
    while stack:
        obj = stack.pop()
        visited += 1
        if visited > 200000:
            raise ValueError("PDF is too complex")
        if isinstance(obj, IndirectObject):
            key = (obj.idnum, obj.generation)
            if key in seen_indirect:
                continue
            seen_indirect.add(key)
            resolved = obj.get_object()
            if resolved is not None:
                stack.append(resolved)
            continue
        if isinstance(obj, NameObject):
            if str(obj) in _PDF_ACTIVE:
                raise ActivePdfError(str(obj))
        elif isinstance(obj, DictionaryObject):
            if id(obj) in seen_direct:
                continue
            seen_direct.add(id(obj))
            for k, v in obj.items():
                if str(k) in _PDF_ACTIVE:
                    raise ActivePdfError(str(k))
                stack.append(v)
        elif isinstance(obj, ArrayObject):
            if id(obj) in seen_direct:
                continue
            seen_direct.add(id(obj))
            stack.extend(obj)
    return reader


def _validate_pdf(data: bytes) -> None:
    if not re.match(rb"%PDF-(?:1\.[0-7]|2\.0)(?:\r|\n|\s)", data[:16]):
        raise bad("The PDF header is invalid. Export the PDF again and retry.")
    tail = data[-2048:]
    end = tail.rfind(b"%%EOF")
    if end < 0:
        raise bad("The PDF is incomplete or damaged. Export the PDF again and retry.")
    trailing = tail[end + 5:].strip(b"\x00\t\r\n ")
    if trailing:
        raise bad("The PDF contains unexpected data after the end of the document. Export the PDF again and retry.")
    try:
        reader = check_pdf_active(data)
        if len(reader.pages) < 1:
            raise ValueError("No pages")
    except ActivePdfError as exc:
        if str(exc) == "encrypted":
            raise bad("Encrypted PDFs cannot be checked. Upload an unencrypted copy of the PDF.") from None
        raise bad("This PDF contains active content or embedded files. Export a flattened PDF and upload it again.") from None
    except HTTPException:
        raise
    except Exception:
        raise bad("The PDF is incomplete or damaged. Export the PDF again and retry.") from None


def _xml(content: bytes):
    parser = etree.XMLParser(resolve_entities=False, no_network=True, load_dtd=False, huge_tree=False)
    # Reject declarations even when encoded as UTF-16.
    probe = content.replace(b"\x00", b"").upper()
    if b"<!DOCTYPE" in probe or b"<!ENTITY" in probe:
        raise bad("The Office document contains unsupported XML declarations.")
    root = etree.fromstring(content, parser=parser)
    if root.getroottree().docinfo.doctype:
        raise bad("The Office document contains unsupported XML declarations.")
    return root


def _validate_chart_workbook(data: bytes) -> None:
    """Allow chart data workbooks while rejecting macros and excessive expansion."""
    with zipfile.ZipFile(io.BytesIO(data)) as book:
        infos = book.infolist()
        if len(infos) > 300 or sum(i.file_size for i in infos) > 20 * 1024 * 1024:
            raise bad("An embedded chart workbook expands beyond the allowed size.")
        total = 0
        for info in infos:
            lower = info.filename.lower()
            if (
                info.flag_bits & 1 or lower.startswith("/") or "\\" in lower
                or ".." in lower.split("/") or "vbaproject" in lower
                or "/activex/" in "/" + lower or "/embeddings/" in "/" + lower
                or info.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED)
            ):
                raise bad("An embedded chart workbook contains unsupported or unsafe content.")
            content = bytearray()
            with book.open(info) as stream:
                while True:
                    chunk = stream.read(64 * 1024)
                    if not chunk:
                        break
                    total += len(chunk)
                    if total > 20 * 1024 * 1024:
                        raise bad("An embedded chart workbook expands beyond the allowed size.")
                    content.extend(chunk)
            if lower.endswith((".xml", ".rels")):
                root = _xml(bytes(content))
                if lower == "[content_types].xml":
                    if b"macroenabled" in bytes(content).lower() or b"vbaproject" in bytes(content).lower():
                        raise bad("An embedded chart workbook contains macros.")
                if lower.endswith(".rels"):
                    for rel in root:
                        if str(rel.attrib.get("TargetMode", "")).lower() == "external":
                            raise bad("An embedded chart workbook links to external content.")


def _validate_office(ext: str, data: bytes) -> None:
    main = "word/document.xml" if ext == ".docx" else "ppt/presentation.xml"
    expected_type = (
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"
        if ext == ".docx"
        else "application/vnd.openxmlformats-officedocument.presentationml.presentation.main+xml"
    )
    expected_root = "document" if ext == ".docx" else "presentation"
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            infos = archive.infolist()
            if not infos or len(infos) > MAX_ARCHIVE_ENTRIES:
                raise bad("The Office document contains too many archive entries or is empty.")
            names: set[str] = set()
            total = 0
            for info in infos:
                name = info.filename
                lower = name.lower()
                parts = name.rstrip("/").split("/")
                if (
                    not name or name.startswith("/") or "\\" in name or ":" in name
                    or any(p in ("", ".", "..") for p in parts)
                    or any(ord(c) < 32 for c in name)
                ):
                    raise bad("The Office document contains an unsafe archive path.")
                if lower in names:
                    raise bad("The Office document contains duplicate archive entries.")
                names.add(lower)
                if info.flag_bits & 0x1:
                    raise bad("Encrypted Office documents are not supported. Upload an unencrypted copy.")
                if info.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
                    raise bad("The Office document uses an unsupported compression method.")
                if ((info.external_attr >> 16) & 0o170000) == 0o120000:
                    raise bad("The Office document contains an unsafe symbolic link.")
                total += info.file_size
                if info.file_size > MAX_ARCHIVE_ENTRY or total > MAX_ARCHIVE_EXPANDED:
                    raise bad("The Office document expands beyond the allowed size.")
                if info.file_size > 1024 * 1024 and info.file_size / max(1, info.compress_size) > 200:
                    raise bad("The Office document has an unsafe compression ratio.")
                base = posixpath.basename(lower)
                suffix = posixpath.splitext(base)[1].lstrip(".")
                printer_settings = bool(re.fullmatch(r"(?:word|ppt)/printersettings/printersettings\d+\.bin", lower))
                chart_workbook = bool(re.fullmatch(r"(?:word|ppt)/embeddings/[^/]+\.xlsx", lower))
                if (
                    "vbaproject" in lower or "vbadata" in lower or "/activex/" in "/" + lower
                    or ("/embeddings/" in "/" + lower and not chart_workbook)
                    or (suffix in (_DANGEROUS_EXT - {"html", "htm", "svg"}) | {"zip", "docm", "pptm", "bin", "ole"}
                        and not printer_settings)
                ):
                    raise bad("The Office document contains macros, active content, or embedded objects. Save it as a standard DOCX or PPTX file.")
            if "[content_types].xml" not in names or "_rels/.rels" not in names or main not in names:
                raise bad("File content does not match its declared Office document type.")

            actual_total = 0
            for info in infos:
                if info.is_dir():
                    continue
                lower = info.filename.lower()
                is_xml = lower.endswith((".xml", ".rels", ".vml"))
                chunks = bytearray()
                size = 0
                with archive.open(info) as stream:
                    while True:
                        chunk = stream.read(64 * 1024)
                        if not chunk:
                            break
                        size += len(chunk)
                        actual_total += len(chunk)
                        if size > MAX_ARCHIVE_ENTRY or actual_total > MAX_ARCHIVE_EXPANDED:
                            raise bad("The Office document expands beyond the allowed size.")
                        if is_xml:
                            chunks.extend(chunk)
                        elif size == len(chunk):
                            if chunk.startswith((b"MZ", b"\x7fELF", b"\xd0\xcf\x11\xe0", b"PK\x03\x04")):
                                # JPEG/PNG never start with these; reject nested executable or archive content.
                                raise bad("The Office document contains an embedded executable or archive.")
                if size != info.file_size:
                    raise bad("The Office document is incomplete or damaged.")
                if re.fullmatch(r"(?:word|ppt)/embeddings/[^/]+\.xlsx", lower):
                    _validate_chart_workbook(archive.read(info))
                if not is_xml:
                    continue
                root = _xml(bytes(chunks))
                if lower == "[content_types].xml":
                    types = []
                    main_ok = False
                    for child in root:
                        ct = str(child.attrib.get("ContentType", ""))
                        types.append(ct.lower())
                        if child.attrib.get("PartName", "").lower() == "/" + main and ct == expected_type:
                            main_ok = True
                    if any("macroenabled" in t or "vbaproject" in t or "activex" in t for t in types):
                        raise bad("Macro-enabled Office documents are not supported. Save the file as DOCX or PPTX.")
                    if not main_ok:
                        raise bad("File content does not match its declared Office document type.")
                if lower == main:
                    if etree.QName(root).localname != expected_root:
                        raise bad("File content does not match its declared Office document type.")
                if lower.endswith(".rels"):
                    for rel in root:
                        kind = str(rel.attrib.get("Type", "")).rsplit("/", 1)[-1].lower()
                        target = str(rel.attrib.get("Target", ""))
                        external = str(rel.attrib.get("TargetMode", "")).lower() == "external"
                        if kind == "package" and not external and re.search(r"(?:^|/)embeddings/[^/]+\.xlsx$", target, re.I):
                            continue
                        if kind in {"vbaproject", "oleobject", "activexcontrol", "package", "attachedtemplate", "afchunk"}:
                            raise bad("The Office document contains macros or embedded active content.")
                        if external:
                            scheme = target.split(":", 1)[0].lower() if ":" in target else ""
                            if kind != "hyperlink" or scheme not in ("http", "https", "mailto"):
                                raise bad("The Office document links to external active content. Embed the required content and retry.")
    except HTTPException:
        raise
    except (zipfile.BadZipFile, zipfile.LargeZipFile, OSError, RuntimeError, ValueError,
            EOFError, zlib.error, NotImplementedError, etree.XMLSyntaxError, struct.error):
        raise bad("The Office document is incomplete or damaged. Export it again and retry.") from None


def _validate_image(ext: str, data: bytes) -> None:
    expected = "PNG" if ext == ".png" else "JPEG"
    try:
        if expected == "PNG":
            pos = 8
            ended = False
            while pos + 12 <= len(data):
                length = struct.unpack(">I", data[pos:pos + 4])[0]
                kind = data[pos + 4:pos + 8]
                finish = pos + 12 + length
                if finish > len(data):
                    raise ValueError("Truncated chunk")
                crc = struct.unpack(">I", data[pos + 8 + length:finish])[0]
                if zlib.crc32(data[pos + 4:pos + 8 + length]) & 0xFFFFFFFF != crc:
                    raise ValueError("Invalid CRC")
                pos = finish
                if kind == b"IEND":
                    ended = True
                    break
            if not ended or pos != len(data):
                raise ValueError("Invalid PNG ending")
        else:
            if b"\xff\xd9" not in data[-4096:]:
                raise ValueError("Invalid JPEG ending")
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(data)) as image:
                if image.format != expected:
                    raise ValueError("Wrong image format")
                width, height = image.size
                if width <= 0 or height <= 0 or width * height > MAX_IMAGE_PIXELS:
                    raise bad("The image dimensions are too large. Upload an image with at most 40 million pixels.")
                if getattr(image, "n_frames", 1) > 1:
                    raise bad("Animated images are not supported. Upload a still image.")
                image.verify()
            with Image.open(io.BytesIO(data)) as image:
                image.load()
    except HTTPException:
        raise
    except Exception:
        raise bad("The image is incomplete, damaged, or does not match its file extension.") from None


def _validate_text(data: bytes) -> None:
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise bad("Text files must be valid UTF-8.") from None
    if any((ord(c) < 32 and c not in "\t\n\r\f") or ord(c) == 127 for c in text):
        raise bad("The text file contains binary or unsupported control characters.")
    start = text.lstrip().lower()
    if re.match(r"(?:<!doctype\s+html|<html\b|<script\b|<svg\b|<\?php\b)", start):
        raise bad("HTML and script documents cannot be shared as text notes.")
    if not text.strip():
        raise bad("The text file is empty. Upload a file containing study notes.")


def validate_content(ext: str, data: bytes) -> None:
    if ext == ".pdf":
        _validate_pdf(data)
    elif ext in (".docx", ".pptx"):
        _validate_office(ext, data)
    elif ext in (".png", ".jpg", ".jpeg"):
        _validate_image(ext, data)
    elif ext == ".txt":
        _validate_text(data)
