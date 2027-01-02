"""Recognise the same defect when its wording, numbers or block identifiers change."""

import hashlib
import json
import re

from portal.claim_checks import concept_tokens

# Defect families, most specific first. Reviewers name and phrase one defect in many ways.
_FAMILIES = (
    ("verified-analysis", r"multi-step analysis|verified analysis (?:table )?(?:is|was|could not)|"
                          r"(?:analysis|results table)[^.]{0,40}(?:missing|altered)"),
    ("figure-reference", r"figure reference|refer to each figure|figure \d+ (?:is|does) not|missing figure"),
    ("sdg", r"sdg|sustainable development goal"),
    ("heading", r"heading mismatch|heading \"|promises a sensitivity"),
    ("role", r"off[- ]?role|headed (?:as )?(?:benefits|limitations)|does not (?:explain|state) any"),
    ("dangling", r"dangling|antecedent|not introduced|no clear referent|unclear referen"),
    ("repetition", r"repeat|repetit|redundan|restat|duplicat|reiterat|already (?:established|discussed|covered|stated)"),
    ("copied", r"copied wording|verbatim|reproduces the wording"),
    ("code", r"\bcode\b|assertion|listing"),
    ("calculation", r"calculat|arithmet|rounding|equation|formula|numeric|quantit"),
    ("diagram", r"diagram|figure|caption|chart"),
    ("layout", r"too long|sparse|overflow|fitted to its pages|could not be rendered"),
    ("citation", r"citation|cited|source|attribut|reference|unsupported|not (?:supported|established)|evidence"),
    ("gap", r"missing|omit|absent|lacks|incomplete|does not (?:address|cover|explain)"),
    ("empty", r"empty|vague|filler|generic|disjoint|incoheren"),
    ("technical", r"technical|incorrect|inaccura|contradict|wrong|error|factual|reversed"),
)
_FAMILIES = tuple((name, re.compile(pattern, re.I)) for name, pattern in _FAMILIES)
# Families that describe one defect of the whole report, wherever it is anchored.
GLOBAL = {"verified-analysis", "figure-reference", "sdg"}
_IDS = re.compile(r"\b(?:s?\d+\.\d+(?:#\d+)?(?:@\w+)?)\b|\b(?:page|block|paragraph|section|attempt|pass)\s+\d+\b|"
                  r"\[\d+(?:\s*,\s*\d+)*\]|\b[0-9a-f]{8,}\b", re.I)


def _family(text):
    return next((name for name, pattern in _FAMILIES if pattern.search(text)), "")


def family(finding):
    category = str(finding.get("category") or "")
    message = str(finding.get("message") or "")
    if _FAMILIES[0][1].search(message):
        return "verified-analysis"
    if category.casefold() in ("incoherent paragraph", "academic content", "content", "coherence", "consistency",
                               "other", "missing analysis", ""):
        return _family(message) or _family(category) or "other"
    return _family(category) or _family(message) or category.casefold()


def section_key(name):
    return " ".join(re.findall(r"[a-z]+", re.sub(r"\(continued\)", "", str(name or "").casefold())))


def key(finding):
    """Identity of a defect that survives rewording and renumbering."""
    kind = family(finding)
    return kind if kind in GLOBAL else f"{kind}@{section_key(finding.get('section'))}"


def keys(findings):
    return sorted({key(f) for f in findings or [] if isinstance(f, dict)})


def _terms(text):
    return set(concept_tokens(re.sub(r"\d+", " ", _IDS.sub(" ", str(text or "")))))


_NEGATION = re.compile(r"\b(?:not|no|never|none|neither|nor|without|cannot)\b|n['’]t\b", re.I)
_QUANTITY = re.compile(r"(?:(?<![\w.)])([-−+]))?\d+(?:\.\d+)?\s*(%|°\s*[CFK]?|[A-Za-zµμ]+(?:/[A-Za-z]+)?)?")
_UNIT = re.compile(r"^(?:%|°.*|[kKmMgGµμunpM]?(?:m|s|g|W|Wh|J|V|A|Hz|Pa|N|L|l|B|b|mol|bar|eV|cal)|"
                   r"ms|min|h|hr|hrs|kg|km|cm|mm|rpm|dB|bps|K|C|F)$")


def meaning(text):
    """Polarity, signs and units: what a paraphrase of the same claim keeps."""
    text = re.sub(r"\[\s*\d+(?:\s*[,–-]\s*\d+)*\s*\]|\b(?:page|block|paragraph|section|attempt|pass)\s+\d+\b",
                  " ", str(text or ""), flags=re.I)
    signs, units = set(), set()
    for sign, unit in _QUANTITY.findall(text):
        if sign in ("-", "−"):
            signs.add("-")
        if unit and all(_UNIT.match(part) for part in unit.split("/")):
            units.add(unit.replace(" ", ""))
    return [bool(_NEGATION.search(text)), sorted(signs), sorted(units)]


def _conflicts(a, b):
    (na, sa, ua), (nb, sb, ub) = meaning(a), meaning(b)
    return na != nb or sa != sb or bool(ua and ub and not set(ua) & set(ub))


def fingerprint(location, claim, evidence, invariant, unit=""):
    """Identity of one defect: where, which claim, on what evidence, against which rule, in which unit."""
    from .recovery_budget import normalize

    basis = evidence if not isinstance(evidence, str) else " ".join(evidence.split())
    raw = json.dumps([section_key(location), normalize(claim), basis, str(invariant).casefold().strip(),
                      str(unit).strip()], sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(raw.encode()).hexdigest()[:20]


def similar(a, b, threshold=0.6):
    x, y = _terms(a), _terms(b)
    return bool(x and y) and len(x & y) / min(len(x), len(y)) >= threshold


def same(a, b):
    """Whether two findings report one defect."""
    ka, kb = key(a), key(b)
    if ka != kb:
        return False
    if ka in GLOBAL or a.get("block") == b.get("block"):
        return True
    x, y = a.get("evidence"), b.get("evidence")
    if x and y and _conflicts(x, y):
        return False
    return similar(x, y) or similar(a.get("message"), b.get("message"))


def recurring(findings, earlier):
    """Findings that an earlier round already reported."""
    return [f for f in findings if any(same(f, old) for old in earlier)]


def futile(defects, earlier):
    """Whether a whole further pass left the same defects, or a subset of them, in place."""
    return bool(defects) and any(set(defects) <= set(old) for old in earlier)
