"""Foundational evidence that keyword searches of journal abstracts miss.

Open textbooks supply established principles. The works cited by an established overview of the
subject lead to its foundational literature. When enabled and neither is enough, one overview is
admitted as labelled background. All text is retrieved by the server from fixed hosts.
"""

import logging
import os
import re
from urllib.parse import quote, unquote

from portal.host_limits import gather
from .research import _stem, clean_text, terms

logger = logging.getLogger(__name__)

TEXTBOOK_TYPE = "open textbook"
OVERVIEW_TYPE = "reference overview"
TYPES = (TEXTBOOK_TYPE, OVERVIEW_TYPE)
AGENT = {"User-Agent": "SRITAcademicReport/1.0 (https://github.com/The-NK/Srit-attendance-)"}

# University-level titles of the OpenStax catalogue.
CATALOGUE = (
    "Additive Manufacturing Essentials", "American Government 4e", "Anatomy and Physiology 2e", "Astronomy 2e",
    "Biology 2e", "Business Ethics", "Business Law I Essentials 2e", "Calculus Volume 1", "Calculus Volume 2",
    "Calculus Volume 3", "Chemistry 2e", "Entrepreneurship", "Foundations of Information Systems",
    "Introduction to Anthropology", "Introduction to Behavioral Neuroscience", "Introduction to Business 2e",
    "Introduction to Computer Science", "Introduction to Intellectual Property", "Introduction to Philosophy",
    "Introduction to Political Science", "Introduction to Python Programming", "Introduction to Sociology 3e",
    "Introductory Statistics 2e", "Lifespan Development", "Microbiology", "Organic Chemistry: A Tenth Edition",
    "Organizational Behavior", "Principles of Accounting, Volume 1: Financial Accounting",
    "Principles of Accounting, Volume 2: Managerial Accounting", "Principles of Data Science",
    "Principles of Economics 3e", "Principles of Finance 2e", "Principles of Management",
    "Principles of Marketing", "Psychology 2e", "U.S. History", "University Physics Volume 1",
    "University Physics Volume 2", "University Physics Volume 3", "World History, Volume 1: to 1500",
    "World History, Volume 2: from 1400",
)

_cache = {}
# A shared generic word is not enough to treat a textbook section as the requested topic.
_GENERIC_SECTION = {
    "system", "systems", "intelligence", "data", "computer", "science", "information",
    "technology", "introduction", "application", "applications",
}


def section_matches(choice, title, chapter=""):
    """True when a textbook section title supports the requested section, not a shared generic word."""
    wanted = {_stem(w) for w in terms(str(choice or ""))}
    if not wanted:
        return False
    title_stems, chapter_stems = _stems(title), _stems(chapter)
    distinctive = {w for w in wanted if w not in _GENERIC_SECTION and len(w) > 3}
    if distinctive:
        return distinctive <= (title_stems | chapter_stems)
    return bool(wanted & title_stems)
_SKIP = re.compile(r"\b(?:fig|figs|figure|table|eq|equation \d|section|chapter|example \d|below|above|following|"
                   r"shown|illustrated|depicted|we|our|us|you|your|let's|recall|consider|suppose|imagine|"
                   r"click|see also|citation needed)\b|[=<>{}|\\@^~_\[\]*$]|\(\s*\)", re.I)
_DEPENDENT = re.compile(r"^(?:However|Moreover|Furthermore|Thus|Hence|Therefore|Also|It|Its|They|Their|This|These|"
                        r"Those|Such|He|His|She|Her|Here|In addition|Additionally|Consequently|Similarly|Instead|"
                        r"Then|But|And|For (?:example|instance)|As a result|On the other|Overall|Finally|First|"
                        r"Second|Meanwhile|In contrast|Nevertheless|Next|Both|Each|Another|Other)\b")
_IMPERATIVE = re.compile(r"^(?:Sit|Take|Think|Look|Note|Notice|Try|Recall|Remember|Assume|Observe|Examine|"
                         r"Calculate|Find|Determine|Compare|Explain|Describe|Discuss|Identify|Review|Read|"
                         r"Write|Watch|Visit|Go|Start|Begin|Place|Put|Hold|Drop|Picture|Again|Instead|So|Yet)\b")


def overviews_enabled():
    """Citing a general overview directly is opt-in; its cited works are always followed."""
    return os.environ.get("SRIT_REFERENCE_OVERVIEWS", "0").strip().lower() not in ("0", "false", "no")


def _stems(text):
    return {_stem(w) for w in re.findall(r"[^\W_]+", str(text or "").casefold()) if len(w) > 2}


def _split(text):
    out = []
    for part in re.split(r"(?<=[.!?])\s+(?=[A-Z\"“(])", " ".join(str(text or "").split())):
        if out and re.search(r"(?:\b[A-Z]|\b(?:Mr|Mrs|Dr|St|Prof|e\.g|i\.e|c|ca|vs))\.$", out[-1]):
            out[-1] += " " + part
        elif part:
            out.append(part)
    return out


def _usable(sentence, follower=False):
    words = sentence.split()
    if not 7 <= len(words) <= 45 or not re.match(r"[A-Z]", sentence) or not sentence.endswith("."):
        return False
    if _SKIP.search(sentence) or sentence.count("(") != sentence.count(")"):
        return False
    if _IMPERATIVE.match(sentence) or (not follower and _DEPENDENT.match(sentence)):
        return False
    # Measurements from background texts stay out; years and small counts may remain.
    if re.search(r"%|\d\.\d|\d{5,}|\d,\d", sentence) or any(
            not re.fullmatch(r"1\d{3}|20\d\d|[1-9]", n) for n in re.findall(r"\d+", sentence)):
        return False
    return not any(ord(ch) > 0x17F and ch not in "–—‘’“”" for ch in sentence)


def passages(paragraphs, focus, limit=3600):
    """Runs of consecutive sentences, so that each keeps the context that gives it meaning."""
    wanted = {_stem(w) for w in terms(focus) if len(w) > 3}
    runs = []
    for p, paragraph in enumerate(paragraphs):
        paragraph = re.sub(r"\s*\[[^\]]{0,30}\]", "", paragraph)
        paragraph = re.sub(r"\s*\((?:see )?(?:Figure|Fig\.|Table)[^)]*\)", "", paragraph)
        run = []
        for s in _split(paragraph) + [""]:
            if s and len(run) < 3 and _usable(s, bool(run)):
                run.append(s)
                continue
            if run:
                text = " ".join(run)
                runs.append((len(_stems(text) & wanted), len(runs), p, text))
            run = [s] if s and _usable(s) else []
    chosen, size, seen = [], 0, []
    for hits, i, p, text in sorted(runs, key=lambda r: (-(r[0] + (2 if r[2] == 0 else 0)), r[1])):
        if size + len(text) > limit:
            continue
        stems = _stems(text)
        if any(len(stems & o) / max(1, min(len(stems), len(o))) > 0.7 for o in seen):
            continue
        chosen.append((i, text))
        seen.append(stems)
        size += len(text) + 1
    return " ".join(t for _, t in sorted(chosen))


def _entry(url, title, authors, year, kind, registry, scope, passage, limitation):
    return dict(citation=0, url=url, title=title, authors=authors, year=year, doi="", type=kind,
                registry=registry, metadataStatus="verified", evidenceScope=scope, passage=passage,
                issues=[], relevance=1.0, limitation=limitation)


# ---------------------------------------------------------------- open textbooks

async def _json(client, url, **params):
    r = await client.get(url, params=params or None, headers=AGENT)
    r.raise_for_status()
    return r.json()


async def _catalogue(client):
    if "books" not in _cache:
        release, listing = await gather(
            _json(client, "https://openstax.org/rex/release.json"),
            _json(client, "https://openstax.org/apps/cms/api/v2/pages/", type="books.Book", limit=250,
                  book_state="live", fields="title,cnx_id,authors,publish_date"))
        books = {}
        for item in listing.get("items") or []:
            version = (release.get("books", {}).get(item.get("cnx_id")) or {}).get("defaultVersion")
            if version and item.get("title") in CATALOGUE:
                authors = [str((a.get("value") or {}).get("name") or "").split(",")[0].strip()
                           for a in item.get("authors") or [] if (a.get("value") or {}).get("senior_author")]
                books[item["title"]] = dict(
                    base=f"https://openstax.org{release['archiveUrl']}/contents/{item['cnx_id']}@{version}",
                    authors=[a for a in authors if a][:4] or ["OpenStax"],
                    year=int(str(item.get("publish_date") or "0")[:4] or 0) or None)
        _cache["books"] = books
    return _cache["books"]


def _sections(node, trail=""):
    title = clean_text(node.get("title"))
    if node.get("contents"):
        for child in node["contents"]:
            yield from _sections(child, title)
    elif node.get("toc_target_type") == "numbered-section" and node.get("slug"):
        yield dict(id=str(node["id"]).split("@")[0], slug=node["slug"], title=title, chapter=trail)


def textbook_paragraphs(markup):
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(markup, "lxml")
    for node in soup.select('[data-type="abstract"], [data-type="example"], [data-type="exercise"], '
                            '[data-type="note"], [data-type="equation"], figure, table, sup'):
        node.decompose()
    for node in soup.find_all("math"):
        node.replace_with(" = ")  # Marks the sentence as carrying a formula that plain text would lose.
    return [" ".join(p.get_text("").split()) for p in soup.find_all("p")]


async def textbook(client, choice, focus):
    """Candidate passages from the best-matching sections of one named open textbook."""
    if not isinstance(choice, dict) or choice.get("book") not in CATALOGUE:
        return []
    book = (await _catalogue(client)).get(choice["book"])
    if not book:
        return []
    if book["base"] not in _cache:
        _cache[book["base"]] = await _json(client, book["base"] + ".json")
    toc = _cache[book["base"]]
    wanted = {_stem(w) for w in terms(str(choice.get("section") or ""))}
    scored = []
    for s in _sections(toc.get("tree") or {}):
        if not section_matches(choice.get("section"), s["title"], s["chapter"]):
            continue
        own = len(wanted & _stems(s["title"]))
        scored.append((-(2 * own + len(wanted & _stems(s["chapter"]))), len(s["title"]), s))
    scored.sort(key=lambda r: r[:2])

    async def load(s):
        page = await _json(client, f"{book['base']}:{s['id']}.json")
        text = passages(textbook_paragraphs(page.get("content") or ""), f"{focus} {choice.get('section')}")
        if len(text) < 900:
            return None
        name = re.sub(r"^\d+(?:\.\d+)*\s*", "", s["title"])
        url = f"https://openstax.org/books/{toc['slug']}/pages/{s['slug']}"
        return _entry(url, f"{name}, in {choice['book']} (OpenStax)", book["authors"], book["year"], TEXTBOOK_TYPE,
                      "OpenStax", "open textbook section excerpts", text,
                      "Established textbook principles. State them directly with the citation; do not call this a study.")

    return [e for e in await gather(*(load(s) for _, _, s in scored[:2])) if e]


# ---------------------------------------------------------------- overviews

_WIKI = "https://en.wikipedia.org/w/api.php"


def fallback_overview(query):
    """An exact article name to try when the search plan named none and web grounding is unavailable."""
    words = " ".join(str(query or "").split())
    return words[:1].upper() + words[1:] if 1 <= len(words.split()) <= 4 else ""


async def overview(client, name, focus):
    """(entry or None, DOIs cited) for the overview article with exactly this name."""
    name = " ".join(str(name or "").split())[:120]
    if len(name) < 3:
        return None, []
    data = await _json(client, _WIKI, action="query", prop="extracts|info|pageprops|revisions", titles=name,
                       explaintext=1, exsectionformat="wiki", inprop="url", redirects=1, rvprop="timestamp",
                       format="json", formatversion=2)
    page = ((data.get("query") or {}).get("pages") or [{}])[0]
    text = page.get("extract") or ""
    if page.get("missing") or "disambiguation" in (page.get("pageprops") or {}) or len(text) < 4000:
        return None, []
    title = page["title"]
    links = await _json(client, _WIKI, action="query", prop="extlinks", titles=title, ellimit=500,
                        format="json", formatversion=2)
    dois = []
    for link in ((links.get("query") or {}).get("pages") or [{}])[0].get("extlinks") or []:
        m = re.match(r"https?://(?:dx\.)?doi\.org/(10\.\d{4,9}/[^\s,|?#]+)", unquote(str(link.get("url") or "")))
        if m and m[1].lower() not in dois:
            dois.append(m[1].lower())
    body = re.split(r"\n==+\s*(?:See also|References|Notes|Further reading|External links|Bibliography)\s*==+", text)[0]
    paragraphs = [p.strip() for p in body.split("\n") if len(p.strip()) > 120 and not p.startswith("=")]
    excerpt = passages(paragraphs, f"{focus} {title}", 4200)
    if len(excerpt) < 1500 or not overviews_enabled():
        return None, dois[:50]
    stamp = str(((page.get("revisions") or [{}])[0]).get("timestamp") or "")
    url = "https://en.wikipedia.org/wiki/" + quote(title.replace(" ", "_"), safe="_()',-")
    return _entry(url, f"{title}, Wikipedia", ["Wikipedia contributors"], int(stamp[:4]) if stamp[:4].isdigit() else None,
                  OVERVIEW_TYPE, "Wikipedia", "general reference overview excerpts", excerpt,
                  "General background only. Prefer the scholarly sources for findings and interpretations, and do "
                  "not call this a study."), dois[:50]
