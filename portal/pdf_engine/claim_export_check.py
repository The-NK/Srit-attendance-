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

# Share of the checked statements that must be found in the rendered text of a file.
FLOOR = 0.8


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


def _letters(text):
    return re.sub(r"[^a-z]", "", unicodedata.normalize("NFKD", str(text)).casefold())


def coverage(mapping, text):
    """(found, checked) approved prose statements present in rendered text."""
    page = _letters(text)
    found = checked = 0
    for row in mapping["claims"].values():
        if row.get("kind") != "p":
            continue
        runs = sorted((r for r in re.findall(r"[A-Za-z][A-Za-z ,]{20,}", row["text"])), key=len, reverse=True)
        if not runs:
            continue
        checked += 1
        probe = _letters(runs[0])
        # Either half may sit beside a line or page break.
        found += probe[:16] in page or probe[-16:] in page
    return found, checked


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
    found, checked = coverage(mapping, text)
    if checked >= 5 and found < FLOOR * checked:
        return [f"{kind}: only {found} of {checked} approved statements are in the document"]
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
