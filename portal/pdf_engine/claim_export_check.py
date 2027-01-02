"""Independent check that exported files carry the approved claim map.

It shares no code with the writer in `claim_export`: it rebuilds the expected manifest, reads
the files with other parsers and looks for the approved statements in the rendered text.
"""

import hashlib
import hmac
import io
import json
import re
import unicodedata
import zipfile

from lxml import etree

# Equations are left to the layout audit: Word stores them as math runs.
_CHECKED = ("p", "fig", "table", "code")


def _digest(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, default=str, ensure_ascii=False).encode()).hexdigest()


def approved_map(plan):
    """The signed map of a plan. None when the plan has none; ValueError when it is not valid."""
    from portal.auth import _signing_secret

    review = plan.get("independentReview") if isinstance(plan, dict) else None
    held = review.get("claimMap") if isinstance(review, dict) else None
    if held is None:
        return None
    if not isinstance(held, dict):
        raise ValueError("The approved claim map is malformed.")
    body = {k: v for k, v in held.items() if k != "signature"}
    raw = json.dumps(body, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    mac = hmac.new(_signing_secret(), b"assignment-evidence-v1\0" + raw, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(str(held.get("signature")), mac) or body.get("purpose") != "claim-map":
        raise ValueError("The approved claim map failed its signature check.")
    content = _digest(dict(title=plan.get("title"), abstract=plan.get("abstract", []),
                           body=plan.get("body", []), refs=plan.get("refs", [])))
    if body.get("contentHash") != content or review.get("contentHash") != content or review.get("status") != "passed":
        raise ValueError("The approved claim map covers different content.")
    if body.get("evidence") != (plan.get("evidenceContract") or {}).get("signature"):
        raise ValueError("The approved claim map covers different evidence.")
    if body.get("digest") != _digest([content, body["evidence"], body["claims"], body["dependencies"]]):
        raise ValueError("The approved claim map is inconsistent.")
    return body


def _read_pdf(data):
    import pymupdf
    from .report import pdf_lock

    with pdf_lock, pymupdf.open(stream=data, filetype="pdf") as doc:
        kind, ref = doc.xref_get_key(-1, "Info")
        held = None
        if kind == "xref":
            kind, value = doc.xref_get_key(int(ref.split()[0]), "SRITClaimMap")
            held = value if kind == "string" else None
        return held, "\n".join(page.get_text() for page in doc)


def _read_docx(data):
    parser = etree.XMLParser(resolve_entities=False, no_network=True)
    with zipfile.ZipFile(io.BytesIO(data)) as package:
        held = None
        if "docProps/custom.xml" in package.namelist():
            for prop in etree.fromstring(package.read("docProps/custom.xml"), parser):
                if prop.get("name") == "SRITClaimMap" and len(prop):
                    held = prop[0].text
        root = etree.fromstring(package.read("word/document.xml"), parser)
    w = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    return held, "\n".join("".join(t.text or "" for t in p.iter(w + "t")) for p in root.iter(w + "p"))


def _flat(text):
    """Letters and digits only, so wrapping, hyphenation and spacing do not matter."""
    return "".join(ch for ch in unicodedata.normalize("NFKC", str(text)).casefold() if ch.isalnum())


def missing(mapping, text):
    """(IDs of approved statements absent from rendered text, number checked)."""
    page, lost, checked = _flat(text), [], 0
    for ident, row in mapping["claims"].items():
        kind = row.get("kind")
        if kind not in _CHECKED or (str(row.get("location", "")).startswith("0.") and mapping.get("kind") != "mini"):
            continue
        body = str(row.get("text") or "")
        parts = body.split(" | ") if kind == "table" else [body]
        parts = [p for p in map(_flat, parts) if p]
        if not parts:
            continue
        checked += 1
        if any(p not in page for p in parts):
            lost.append(ident)
    return lost, checked


def check(data, kind, mapping):
    """Problems with one exported file; an empty list means it matches the approved map."""
    held, text = (_read_pdf if kind == "pdf" else _read_docx)(data)
    if not held:
        return [f"{kind}: no claim map"]
    try:
        seen = json.loads(held)
    except ValueError:
        return [f"{kind}: unreadable claim map"]
    expected = {
        "v": mapping["version"], "map": mapping["digest"], "content": mapping["contentHash"],
        "claims": [[c, r["approval"], r["location"], r["label"], r["dependsOn"]] for c, r in mapping["claims"].items()],
        "deps": [[k, r["kind"], r["digest"]] for k, r in mapping["dependencies"].items()],
    }
    if seen != expected:
        return [f"{kind}: claim map differs from the approved map"]
    lost, checked = missing(mapping, text)
    if lost:
        return [f"{kind}: {len(lost)} of {checked} approved statements are missing from the document ({lost[0]})"]
    return []


def require(data, kind, mapping):
    problems = check(data, kind, mapping)
    if problems:
        raise ValueError("; ".join(problems))
    return data


def intact(plan):
    """Whether a stored approval's map, if it has one, still verifies."""
    try:
        approved_map(plan)
        return True
    except (ValueError, KeyError, TypeError):
        return False
