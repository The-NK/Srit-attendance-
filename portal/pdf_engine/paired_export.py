"""Validate the Word document of a reviewed report before its PDF is published."""

import io
import json
import zipfile


def checked_word(snapshot, style):
    """Build one complete Word package, retrying once after a truncated or interrupted build."""
    from docx import Document
    from portal import report_docx
    from .code_export_check import docx_plan_issue
    from . import claim_export, claim_export_check

    mapping = claim_export_check.approved_map(snapshot.get("plan"))
    for attempt in range(2):
        try:
            data = report_docx.build(snapshot["input"], snapshot["plan"], snapshot["template"], style)
            if not isinstance(data, bytes):
                raise zipfile.BadZipFile("Incomplete Word package")
            with zipfile.ZipFile(io.BytesIO(data)) as package:
                if "word/document.xml" not in package.namelist() or package.testzip() is not None:
                    raise zipfile.BadZipFile("Incomplete Word package")
            lost = docx_plan_issue(Document(io.BytesIO(data)), snapshot["plan"], (snapshot["input"] or {}).get("kind"))
            if lost:
                raise ValueError(lost)
            if mapping is not None:
                data = claim_export_check.require(
                    claim_export.stamp_docx(data, claim_export.manifest(mapping)), "docx", mapping)
            return data
        except (zipfile.BadZipFile, TimeoutError):
            if attempt:
                raise


def prepare(snapshot, styles):
    """Build every style from the same serialized content that is stored beside the PDF."""
    from .checkpoints import pack, unpack

    encoded = json.dumps(pack(snapshot), ensure_ascii=False, separators=(",", ":"))
    return {style: checked_word(unpack(json.loads(encoded)), style) for style in styles}


def pair(snapshot, binaries):
    """(PDFs, Word documents) that both carry the approved claim map of this snapshot."""
    documents = prepare(snapshot, list(binaries))
    return stamp_pdfs(snapshot.get("plan"), binaries), documents


def stamp_pdfs(plan, binaries):
    """The PDFs carrying the approved claim map of the plan, each checked independently."""
    from . import claim_export, claim_export_check

    mapping = claim_export_check.approved_map(plan)
    if mapping is None:
        return binaries
    text = claim_export.manifest(mapping)
    return {style: claim_export_check.require(claim_export.stamp_pdf(data, text), "pdf", mapping)
            for style, data in binaries.items()}
