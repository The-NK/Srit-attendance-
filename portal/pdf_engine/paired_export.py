"""Validate the Word document of a reviewed report before its PDF is published."""

import io
import json
import zipfile


def checked_word(snapshot, style):
    """Build one complete Word package, retrying once after a truncated or interrupted build."""
    from docx import Document
    from portal import report_docx
    from .code_export_check import docx_plan_issue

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
            return data
        except (zipfile.BadZipFile, TimeoutError):
            if attempt:
                raise


def prepare(snapshot, styles):
    """Build every style from the same serialized content that is stored beside the PDF."""
    from .checkpoints import pack, unpack

    encoded = json.dumps(pack(snapshot), ensure_ascii=False, separators=(",", ":"))
    return {style: checked_word(unpack(json.loads(encoded)), style) for style in styles}
