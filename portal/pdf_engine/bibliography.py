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
    if apart and strangers:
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
                          authors=lead, year=source.get("year")))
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
