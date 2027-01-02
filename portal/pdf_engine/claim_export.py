"""Carry the IDs of an approved claim map inside PDF and Word files, outside the visible page."""

import io
import json
import re
import zipfile
from xml.sax.saxutils import escape

PDF_KEY = "/SRITClaimMap"
PROPERTY = "SRITClaimMap"
_CUSTOM = "docProps/custom.xml"
_REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/custom-properties"
_TYPE = "application/vnd.openxmlformats-officedocument.custom-properties+xml"


def manifest(mapping):
    """The identifiers and approval digests that both exports carry."""
    return json.dumps(dict(
        v=mapping["version"], map=mapping["digest"], content=mapping["contentHash"],
        claims=[[c, r["approval"], r["location"], r["label"], r["dependsOn"]] for c, r in mapping["claims"].items()],
        deps=[[k, r["kind"], r["digest"]] for k, r in mapping["dependencies"].items()],
    ), separators=(",", ":"), ensure_ascii=True)


def stamp_pdf(data, text):
    """Append an incremental update holding the manifest; page content is untouched."""
    from pypdf import PdfWriter

    writer = PdfWriter(io.BytesIO(data), incremental=True)
    writer.add_metadata({PDF_KEY: text})
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def stamp_docx(data, text):
    """Add the manifest as a custom document property; every other part is copied unchanged."""
    entry = ('<property fmtid="{D5CDD505-2E9C-101B-9397-08002B2CF9AE}" pid="%d" name="' + PROPERTY
             + '"><vt:lpwstr>' + escape(text) + "</vt:lpwstr></property>")
    with zipfile.ZipFile(io.BytesIO(data)) as source:
        parts = [(info, source.read(info)) for info in source.infolist()]
    names = {info.filename for info, _ in parts}
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as target:
        for info, body in parts:
            if info.filename == _CUSTOM:
                xml = re.sub(rf'<property [^>]*name="{PROPERTY}".*?</property>', "", body.decode("utf8"), flags=re.S)
                pid = max([1, *map(int, re.findall(r'pid="(\d+)"', xml))]) + 1
                body = xml.replace("</Properties>", entry % pid + "</Properties>").encode("utf8")
            elif _CUSTOM not in names and info.filename == "[Content_Types].xml":
                body = body.decode("utf8").replace(
                    "</Types>", f'<Override PartName="/{_CUSTOM}" ContentType="{_TYPE}"/></Types>').encode("utf8")
            elif _CUSTOM not in names and info.filename == "_rels/.rels":
                body = body.decode("utf8").replace(
                    "</Relationships>",
                    f'<Relationship Id="rIdClaimMap" Type="{_REL}" Target="{_CUSTOM}"/></Relationships>').encode("utf8")
            target.writestr(info, body)
        if _CUSTOM not in names:
            target.writestr(_CUSTOM, (
                '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                '<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/custom-properties" '
                'xmlns:vt="http://schemas.openxmlformats.org/officeDocument/2006/docPropsVTypes">'
                + entry % 2 + "</Properties>").encode("utf8"))
    return out.getvalue()
