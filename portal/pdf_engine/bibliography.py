"""One bibliography entry per work, however the work was found or written."""

import copy
import re
import unicodedata
from difflib import SequenceMatcher
from urllib.parse import parse_qsl, unquote, urlencode, urlsplit

_DOI = re.compile(r"\b(10\.\d{4,9}/[^\s\"<>]+)", re.I)
_VERSION = re.compile(r"(?:\.v\d+|/v\d+)$")
_ARXIV = re.compile(r"(?:arxiv\.org/(?:abs|pdf|html)/|10\.48550/arxiv\.)([\w.\-/]+?)(?:v\d+)?(?:\.pdf)?$", re.I)
_TRACKING = re.compile(r"^(?:utm_\w+|fbclid|gclid|ref|ref_src|source|via|casa_token|rss)$", re.I)
_LEAD = re.compile(r"^.*?\((?:1[5-9]|20)\d\d[a-z]?\)\.?\s*")


def doi(value):
    found = _DOI.search(unquote(str(value or "")))
    if not found:
        return ""
    out = found[1].casefold().rstrip(".,;)]}")
    return _VERSION.sub("", out)


def address(url):
    """A comparable form of a web address."""
    url = str(url or "").strip()
    if not url:
        return ""
    try:
        parts = urlsplit(url if "://" in url else "https://" + url)
    except ValueError:
        return url.casefold()
    host = parts.netloc.casefold().removeprefix("www.").removeprefix("m.")
    path = unquote(parts.path).casefold().rstrip("/")
    path = re.sub(r"/(?:index\.\w+|full|abstract|pdf|epdf|fulltext)$", "", path)
    query = urlencode(sorted((k, v) for k, v in parse_qsl(parts.query) if not _TRACKING.match(k)))
    return host + path + ("?" + query if query else "") + ("#" + parts.fragment.casefold() if parts.fragment else "")


def words(title):
    text = unicodedata.normalize("NFKD", str(title or "")).casefold()
    text = "".join(c for c in text if not unicodedata.combining(c))
    return re.findall(r"\w+", text)


def _keys(work):
    keys = set()
    url = str(work.get("url") or "")
    ident = doi(work.get("doi")) or doi(url)
    arxiv = _ARXIV.search(url.strip().rstrip("/")) or _ARXIV.search(ident)
    if arxiv:
        keys.add("arxiv:" + arxiv[1].casefold())
    if ident:
        keys.add("doi:" + ident)
    elif url:
        keys.add("url:" + address(url))
    return keys


def _lead(work):
    authors = work.get("authors") or []
    if isinstance(authors, str):
        authors = [authors]
    first = words(authors[0]) if authors else []
    return set(w for w in first if len(w) > 2)


_ORDINALS = {w: i for i, w in enumerate(
    "first second third fourth fifth sixth seventh eighth ninth tenth eleventh twelfth".split(), 1)}
_EDITION = re.compile(r"\b(" + "|".join(_ORDINALS) + r"|\d{1,2})(?:st|nd|rd|th)?\s+(?:ed|edn|edition)\b"
                      r"|\b(?:edition|edn)\s+(\d{1,2})\b")
_PART = re.compile(r"\b(part|volume|vol|book)\s+(i{1,3}|iv|vi{0,3}|ix|x|one|two|three|four)\b")
_PREPRINT = ("10.48550/", "10.1101/", "10.2139/", "10.21203/", "10.20944/", "10.31219/", "10.31234/",
             "10.31235/", "10.31223/", "10.36227/", "10.22541/", "10.26434/", "10.5281/", "10.6084/",
             "10.32942/", "10.5194/egusphere", "10.1002/essoar", "10.13140/", "10.24124/", "10.32388/")


def _edition(work, tokens):
    text = " ".join(tokens)
    m = _EDITION.search(text) or _EDITION.search(" ".join(words(work.get("edition"))))
    if m:
        n = m[1] or m[2]
        return _ORDINALS.get(n) or int(n)
    raw = str(work.get("edition") or "").strip().casefold()
    return int(raw) if raw.isdigit() else _ORDINALS.get(raw)


def _distinct_editions(a, b, ta, tb):
    """Two editions or parts of one title, or one title reissued years apart under another DOI."""
    ea, eb = _edition(a, ta), _edition(b, tb)
    if ea and eb and ea != eb:
        return True
    pa, pb = _PART.search(" ".join(ta)), _PART.search(" ".join(tb))
    if pa and pb and pa[1][:3] == pb[1][:3] and pa[2] != pb[2]:
        return True
    da, db = (doi(w.get("doi")) or doi(w.get("url")) for w in (a, b))
    if not da or not db or da == db or any(x.startswith(_PREPRINT) for x in (da, db)):
        return False
    try:
        return abs(int(a.get("year")) - int(b.get("year"))) >= 3
    except (TypeError, ValueError):
        return False


def same_work(a, b):
    """Whether two records describe one work."""
    if _keys(a) & _keys(b):
        return True
    ta, tb = words(a.get("title")), words(b.get("title"))
    if not ta or not tb:
        return False
    la, lb = _lead(a), _lead(b)
    strangers = bool(la and lb and not la & lb)
    try:
        apart = abs(int(a.get("year")) - int(b.get("year"))) > 2
    except (TypeError, ValueError):
        apart = False
    if apart and strangers or _distinct_editions(a, b, ta, tb):
        return False
    if "".join(ta) == "".join(tb):
        # Short generic titles such as "Introduction" need the same author.
        return len(ta) >= 4 or not strangers
    if strangers or min(len(ta), len(tb)) < 5:
        return False
    na, nb = [w for w in ta if w.isdigit()], [w for w in tb if w.isdigit()]
    if na != nb:
        return False  # Numbered parts of a series are distinct works.
    ja, jb = " ".join(ta), " ".join(tb)
    if SequenceMatcher(None, ja, jb).ratio() >= 0.93:
        return True
    # A preprint often drops or adds the subtitle.
    for short, long_, raw in ((ta, tb, b.get("title")), (tb, ta, a.get("title"))):
        head = words(re.split(r"[:?—–]| - ", str(raw))[0])
        if len(short) >= 6 and head == short and la & lb:
            return True
    return False


def duplicates(works):
    """{later index: index of the first record of the same work}."""
    kept, out = [], {}
    for i, work in enumerate(works):
        first = next((k for k in kept if same_work(works[k], work)), None)
        if first is None:
            kept.append(i)
        else:
            out[i] = first
    return out


def printed(refs, sources=None):
    """Duplicates in a printed reference list of (text, url) pairs, as {later number: first number}."""
    works = []
    for i, (text, url) in enumerate(refs, 1):
        source = dict((sources or {}).get(str(i)) or {})
        if source.get("title") and source.get("metadataStatus") != "unverified" and "authors" in source:
            # A recorded work is compared exactly as it was before writing.
            works.append(source)
            continue
        title = str(source.get("title") or "")
        if not title or title == text:
            title = _LEAD.sub("", str(text)).strip(" .")
        lead = source.get("authors") or ([str(text).split("(")[0]] if _LEAD.match(str(text)) else [])
        works.append(dict(title=title, url=url or source.get("url"), doi=source.get("doi") or doi(text),
                          authors=lead, year=source.get("year"), edition=source.get("edition")))
    return {i + 1: k + 1 for i, k in duplicates(works).items()}


def merge(research, plan, kind, user_refs=None):
    """Fold duplicate sources into the first record before writing. Citations follow the kept record."""
    from . import research_ledger

    entries = research.get("entries") or []
    twins = {i + 1: k + 1 for i, k in duplicates(entries).items()}
    if not twins:
        return research, plan
    plan = copy.deepcopy(plan)
    rejected = set(plan.get("rejectedSources") or [])
    reasons = dict(plan.get("rejectionReasons") or {})
    for twin, first in twins.items():
        if first in rejected and twin not in rejected:
            # One record of the work was accepted, so the work stays.
            rejected.discard(first)
            reasons.pop(str(first), None)
        reasons[str(twin)] = "Duplicate of another retrieved source."
    for section in plan.get("sections") or []:
        section["sources"] = list(dict.fromkeys(twins.get(n, n) for n in section.get("sources") or []))
    uses = {}
    for use in plan.get("sourceUse") or []:
        n = twins.get(use.get("citation"), use.get("citation"))
        if n not in uses or (use.get("relevant") and not uses[n].get("relevant")):
            uses[n] = dict(use, citation=n)
    plan["sourceUse"] = list(uses.values())
    plan["rejectedSources"] = sorted(rejected | set(twins))
    plan["rejectionReasons"] = reasons
    # A student who supplied one work twice still gets it once.
    kept_refs = str(user_refs or "")
    for twin in twins:
        entry = research["entries"][twin - 1]
        for field in ("url", "title"):
            if entry.get(field):
                kept_refs = kept_refs.replace(entry[field], "")
    return research_ledger.remove_rejected(research, plan, kind, kept_refs)
