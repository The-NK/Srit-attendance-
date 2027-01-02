"""Verify bibliographic metadata and collect the passages available for claim review."""

import asyncio
import html
import re
import unicodedata
from urllib.parse import quote, unquote

import httpx

from portal.host_limits import gather
from .research import _centuries, _stem, clean_text, terms

# Saved research holding an archival text from an older selection rule is rebuilt; raise when the rule changes.
ARCHIVE_CHECK = 2
# Raise when a saved ledger must be rebuilt so official statistics can outrank a preprint.
OFFICIAL_RANK = 1
_PREPRINT_URL = re.compile(
    r"zenodo\.org|arxiv\.org|biorxiv\.org|medrxiv\.org|ssrn\.com|researchsquare\.com|preprints\.org|"
    r"doi\.org/10\.(?:21203|48550|1101|2139|31219|5281)/",
    re.I,
)
_OFFICIAL_URL = re.compile(r"(?:^|\.)gov(?:\.|$)|gov\.in|\.nic\.in|^https://data\.worldbank\.org/indicator/", re.I)
_PREPRINT_LIMIT = (
    "This source is a preprint. A national or official total yields to official statistics when they differ."
)


def is_preprint(url):
    return bool(_PREPRINT_URL.search(str(url or "")))


def is_official_statistic(url):
    return bool(_OFFICIAL_URL.search(str(url or "")))


def rank_official_statistics(entries):
    """Official statistical sources come before preprints. Other sources keep their order."""
    official, ordinary, preprints = [], [], []
    for entry in entries:
        url = entry.get("url") if isinstance(entry, dict) else ""
        if is_official_statistic(url):
            official.append(entry)
        elif is_preprint(url):
            preprints.append(entry)
        else:
            ordinary.append(entry)
    return official + ordinary + preprints

def normalize(text):
    text = unicodedata.normalize("NFKC", clean_text(text)).casefold()
    return " ".join(re.findall(r"[^\W_]+", text))


def content_terms(text):
    return {_stem(w) for w in terms(text)}


def _overlap(topic, text):
    wanted = content_terms(topic)
    available = {_stem(w) for w in re.findall(r"[^\W_]+", clean_text(text).casefold())}
    return len(wanted & available) / len(wanted) if wanted else 0.0


def _year(data):
    for key in ("published", "published-print", "published-online", "issued", "created"):
        try:
            value = data[key]["date-parts"][0][0]
            if value:
                return int(value)
        except (KeyError, IndexError, TypeError, ValueError):
            continue
    return None


def _abstract(index):
    positions = {}
    for word, offsets in (index or {}).items():
        for offset in offsets:
            if isinstance(offset, int):
                positions[offset] = word
    return clean_text(" ".join(positions[i] for i in sorted(positions)))


_HONORIFIC = re.compile(r"^(?:dr|prof|professor|mr|mrs|ms|miss)\.?\s+", re.I)
_KEEP_UPPER_TOKENS = {
    "AI", "ML", "NLP", "LLM", "IEEE", "ACM", "DNA", "RNA", "CRISPR", "SQL", "CPU", "GPU",
    "DC", "AC", "RC", "SI", "EOQ", "WHO", "SDG", "SDGS", "USD", "INR", "EUR", "EU", "GDPR",
    "DPDP", "COVID", "HIV", "ICU", "DOT", "LCOE", "PV", "HVAC", "COP", "VCRC", "BFT",
    "POW", "POS", "TCP", "HTTP", "HTTPS", "URL", "API", "NASA", "NIST", "EPA", "CERN",
    "US", "USA", "UK", "UN", "UNESCO", "OECD", "II", "III", "IV", "VI", "VII", "VIII",
    "IX", "XI", "XII", "NF", "BCNF", "ER", "DBMS", "OS", "RAM", "LED", "LCD", "RF", "AM",
    "FM", "FFT", "DSP", "PID", "FEM", "CFD", "CAD", "GIS", "GPS", "IOT", "MDP", "RL",
    "PPV", "NPV", "ROC", "AUC", "IAP", "GSDP", "CPI", "GDP", "WTP", "WTW", "ACI", "IS",
    "EC2", "ISO", "ASTM", "ASME", "IJAR",
}
_SMALL_TITLE_WORDS = {
    "a", "an", "and", "as", "at", "by", "for", "from", "in", "into", "of", "on", "or",
    "per", "the", "to", "via", "vs", "with",
}


def _normalize_caps_word(word: str, *, is_first: bool = False) -> str:
    m = re.match(r"^([^A-Za-z]*)([A-Za-z]+)([^A-Za-z]*)$", word)
    if not m:
        return word
    lead, core, trail = m.groups()
    if core.upper() in _KEEP_UPPER_TOKENS and len(core) <= 6:
        if core.upper() == "POW":
            return f"{lead}PoW{trail}"
        if core.upper() == "POS":
            return f"{lead}PoS{trail}"
        if core.upper() == "SDGS":
            return f"{lead}SDGs{trail}"
        return f"{lead}{core.upper()}{trail}"
    if core.isupper() and len(core) >= 2:
        low = core.lower()
        if not is_first and low in _SMALL_TITLE_WORDS:
            return f"{lead}{low}{trail}"
        return f"{lead}{low.capitalize()}{trail}"
    return word


def _clean_person_name(text: str) -> str:
    text = _HONORIFIC.sub("", clean_text(text)).strip()
    if not text:
        return ""
    tokens = []
    for w in text.split():
        m = re.match(r"^([^A-Za-z]*)([A-Za-z]+)([^A-Za-z]*)$", w)
        if m and m.group(2).isupper() and len(m.group(2)) >= 4 and m.group(2) not in _KEEP_UPPER_TOKENS:
            tokens.append(f"{m.group(1)}{m.group(2).capitalize()}{m.group(3)}")
        else:
            tokens.append(w)
    return " ".join(tokens)


def _clean_reference_title(title: str) -> str:
    title = clean_text(title)
    if not title:
        return ""
    title = re.sub(r"\?\.\s*", "? ", title)
    title = re.sub(r",([A-Za-z])", r", \1", title)
    # Strip unbalanced single straight or curly quote at outer boundary.
    if title.count('"') == 1 and (title.startswith('"') or title.endswith('"')):
        title = title.strip('"').strip()
    if title.count("“") + title.count("”") == 1:
        title = title.strip("“”").strip()
    letters = [ch for ch in title if ch.isalpha()]
    words = title.split()
    if len(words) >= 3 and letters and sum(ch.isupper() for ch in letters) / len(letters) >= 0.65:
        out = []
        after_colon = True
        for i, w in enumerate(words):
            cleaned = _normalize_caps_word(w, is_first=(i == 0 or after_colon))
            out.append(cleaned)
            after_colon = w.endswith((":", "?", "—", "–"))
        title = " ".join(out)
    return title.strip()


def clean_reference_text(line: str) -> str:
    """Clean citation formatting artifacts outside URLs while preserving links and order."""
    if not line:
        return ""
    line = re.sub(r"([?.!])(https?://)", r"\1 \2", str(line))
    parts = re.split(r"(https?://\S+)", line)
    out = []
    for idx, part in enumerate(parts):
        if idx % 2 == 1:
            out.append(part)
            continue
        p = part
        p = re.sub(r"^\s*(?:dr|prof|professor|mr|mrs|ms|miss)\.?\s+", "", p, flags=re.I)
        p = re.sub(r",([A-Za-z])", r", \1", p)
        p = re.sub(r"\?\.\s*", "? ", p)
        # Normalize ALL-CAPS personal surnames immediately before year/comma in author prefix.
        def _fix_surname(m):
            tok = m.group(1)
            if tok in _KEEP_UPPER_TOKENS or len(tok) < 4:
                return m.group(0)
            return tok.capitalize() + m.group(2)
        p = re.sub(r"\b([A-Z]{4,})(\s*(?:\(\d{4}\)|,))", _fix_surname, p)
        # Clean shouting ALL-CAPS title segment after "(YYYY). "
        m_title = re.search(r"(\(\d{4}\)\.\s+)([^.]+\.?)(.*)$", p, flags=re.S)
        if m_title:
            cleaned_t = _clean_reference_title(m_title.group(2))
            p = p[:m_title.start(2)] + cleaned_t + m_title.group(3)
        elif p.strip() and len(p.split()) >= 3:
            letters = [ch for ch in p if ch.isalpha()]
            if letters and sum(ch.isupper() for ch in letters) / len(letters) >= 0.65:
                p = _clean_reference_title(p)
        out.append(p)
    return re.sub(r"([?.!])(https?://)", r"\1 \2", "".join(out))


def registry_author(author):
    """Keep a usable personal name when the registry stores only an initial as the family name."""
    if not isinstance(author, dict):
        return _clean_person_name(author)
    family = _clean_person_name(author.get("family") or "")
    given = _clean_person_name(author.get("given") or "")
    name = _clean_person_name(author.get("name") or "")
    letters = re.sub(r"[^A-Za-z]", "", family)
    if given and family and len(letters) <= 2:
        return clean_text(f"{given} {family}")
    return family or name or given


def compare_metadata(citation, url, metadata):
    """Compare the recorded citation with registry metadata; resolving a DOI is not enough."""
    issues = []
    doi = unquote(url[len("https://doi.org/"):]) if url.startswith("https://doi.org/") else ""
    if not doi or doi.casefold() != str(metadata.get("doi") or "").casefold():
        issues.append("The registered DOI does not match the citation.")
    title = normalize(metadata.get("title", ""))
    recorded = normalize(citation)
    if not title:
        issues.append("The registry did not provide a title.")
    elif title not in recorded:
        wanted = set(title.split())
        actual = set(recorded.split())
        if len(wanted & actual) / max(1, len(wanted)) < 0.85:
            issues.append("The cited title differs from the registered title.")
    year = metadata.get("year")
    if year:
        # Years can also occur inside a publication title.
        remainder = recorded.replace(title, " ") if title else recorded
        years = re.findall(r"\b(?:1[5-9]\d{2}|20\d{2})\b", remainder)
        if years and str(year) not in years:
            issues.append("The cited year differs from the registered publication year.")
    authors = [normalize(a) for a in metadata.get("authors", []) if a]
    # Only check an author when the citation explicitly identifies one before the title.
    if authors and title and title in recorded:
        prefix = recorded.split(title, 1)[0].strip()
        if prefix and not any(a and a in prefix for a in authors):
            issues.append("The cited author differs from the registered authors.")
    if metadata.get("retracted"):
        issues.append("The publication has been retracted.")
    return issues


async def _crossref(client, doi):
    r = await client.get("https://api.crossref.org/works/" + quote(doi, safe="/"))
    r.raise_for_status()
    data = r.json()["message"]
    updates = data.get("updated-by") or []
    return dict(
        doi=data.get("DOI", ""),
        title=clean_text((data.get("title") or [""])[0]),
        authors=[registry_author(a) for a in data.get("author") or []],
        year=_year(data),
        type=data.get("type", ""),
        venue=clean_text((data.get("container-title") or [""])[0]),
        abstract=clean_text(data.get("abstract")),
        retracted=any(
            isinstance(u, dict) and u.get("type") in ("retraction", "withdrawal")
            for u in updates
        ),
        registry="Crossref",
    )


async def _openalex(client, doi):
    r = await client.get(
        "https://api.openalex.org/works/https://doi.org/" + quote(doi, safe="/"),
        params={"select": "doi,title,publication_year,authorships,type,abstract_inverted_index,is_retracted,primary_location"},
    )
    r.raise_for_status()
    data = r.json()
    location = data.get("primary_location") or {}
    source = location.get("source") or {}
    return dict(
        doi=re.sub(r"^https?://(?:dx\.)?doi\.org/", "", str(data.get("doi") or "")),
        title=clean_text(data.get("title")),
        authors=[
            clean_text((a.get("author") or {}).get("display_name"))
            for a in data.get("authorships") or []
        ],
        year=data.get("publication_year"),
        type=data.get("type", ""),
        venue=clean_text(source.get("display_name")),
        abstract=_abstract(data.get("abstract_inverted_index")),
        retracted=bool(data.get("is_retracted")),
        registry="OpenAlex",
    )


def relevant_excerpts(text, topic, limit=2200):
    """Select complete passages from retrieved full text by relevance to the topic."""
    paragraphs = [
        clean_text(p) for p in re.findall(r"<p(?:\s[^>]*)?>(.*?)</p>", text, flags=re.S | re.I)
    ]
    if not paragraphs:
        paragraphs = [clean_text(p) for p in re.split(r"\n\s*\n", text)]
    wanted = content_terms(topic)
    method = re.compile(
        r"\b(?:sampl\w*|control\w*|method\w*|protocol|washed|washing|replicat\w*|"
        r"limitations?|primary source\w*)\b", re.I,
    )
    ranked = []
    for i, paragraph in enumerate(paragraphs):
        if len(paragraph) < 80:
            continue
        words = {_stem(w) for w in re.findall(r"[^\W_]+", paragraph.casefold())}
        score = 2 * len(words & wanted) + min(3, len(method.findall(paragraph)))
        if score:
            ranked.append((-score, i, paragraph))
    chosen = []
    size = 0
    for _, i, paragraph in sorted(ranked):
        if len(paragraph) > 1100:
            sentences = re.split(r"(?<=[.!?])\s+", paragraph)
            kept = ""
            for sentence in sentences:
                if len(kept) + len(sentence) + 1 > 1100:
                    break
                kept = (kept + " " + sentence).strip()
            paragraph = kept
        if paragraph and size + len(paragraph) <= limit:
            chosen.append((i, paragraph))
            size += len(paragraph)
        if size >= limit * 0.8:
            break
    return "\n".join(p for _, p in sorted(chosen))


async def _full_text(client, doi, topic):
    r = await client.get(
        "https://www.ebi.ac.uk/europepmc/webservices/rest/search",
        params={"query": f'DOI:"{doi}"', "format": "json", "resultType": "core", "pageSize": 2},
    )
    r.raise_for_status()
    for row in r.json().get("resultList", {}).get("result", []):
        if str(row.get("doi") or "").casefold() != doi.casefold():
            continue
        pmcid = str(row.get("pmcid") or "")
        if row.get("isOpenAccess") == "Y" and re.fullmatch(r"PMC\d+", pmcid):
            full = await client.get(
                f"https://www.ebi.ac.uk/europepmc/webservices/rest/{pmcid}/fullTextXML"
            )
            full.raise_for_status()
            body = re.search(r"<body(?:\s[^>]*)?>(.*?)</body>", full.text, flags=re.S | re.I)
            if body:
                return relevant_excerpts(body[1], topic)
        return ""
    return ""


async def verify_source(client, index, citation, url, record, topic, disciplines):
    result = dict(
        citation=index,
        recordedCitation=str(citation),
        url=str(url or ""),
        title=str(citation),
        authors=[],
        year=None,
        doi="",
        metadataStatus="unverified",
        evidenceScope="none",
        passage=str(record.get("passage") or ""),
        issues=[],
    )
    if url and str(url).startswith("https://doi.org/"):
        doi = unquote(str(url)[len("https://doi.org/"):])
        metadata = None
        for lookup in (_crossref, _openalex):
            try:
                metadata = await asyncio.wait_for(lookup(client, doi), 8)
                break
            except (httpx.HTTPError, ValueError, KeyError, TypeError, asyncio.TimeoutError):
                continue
        if metadata:
            # Crossref often omits abstracts that OpenAlex or the original search retained.
            if not metadata.get("abstract") and not result["passage"] and metadata["registry"] == "Crossref":
                try:
                    other = await asyncio.wait_for(_openalex(client, doi), 6)
                    if str(other.get("doi", "")).casefold() == doi.casefold():
                        metadata["abstract"] = other.get("abstract", "")
                except (httpx.HTTPError, ValueError, KeyError, TypeError, asyncio.TimeoutError):
                    pass
            issues = compare_metadata(citation, url, metadata)
            result.update(
                title=metadata["title"],
                authors=metadata["authors"],
                year=metadata["year"],
                doi=metadata["doi"],
                type=metadata["type"],
                venue=metadata["venue"],
                registry=metadata["registry"],
                issues=issues,
                metadataStatus="mismatch" if issues else "verified",
            )
            passage = metadata.get("abstract") or result["passage"]
            result["passage"] = passage[:2400]
            result["evidenceScope"] = "abstract only" if passage else "none"
            if "experimental" in disciplines and not issues:
                try:
                    full = await asyncio.wait_for(_full_text(client, doi, topic), 8)
                except (httpx.HTTPError, ValueError, KeyError, TypeError, asyncio.TimeoutError):
                    full = ""
                if full:
                    result["passage"] = (result["passage"] + "\n" + full).strip()
                    result["evidenceScope"] = "abstract and open-access full-text excerpts"
        else:
            result["issues"] = ["Publication metadata could not be retrieved."]
            if result["passage"]:
                result["evidenceScope"] = "previously retrieved abstract only"
    else:
        result["metadataStatus"] = record.get("status", "discovered")
        if record.get("foundational"):
            result["passage"] = record["foundational"]
            result["evidenceScope"] = "established relations only"
        elif record.get("passage"):
            result["passage"] = record["passage"]
            result["evidenceScope"] = record.get("scope", "retrieved passage")

    evidence = result["title"] + " " + result["passage"]
    result["relevance"] = round(_overlap(topic, evidence), 3)
    requested = _centuries(topic)
    found = _centuries(evidence)
    if requested and found and not requested.intersection(found):
        result["issues"].append("The source discusses a different historical period.")
        result["periodMismatch"] = True
    if not result["passage"]:
        result["limitation"] = "No source passage is available; do not use this reference to support detailed claims."
    elif result["evidenceScope"] in ("abstract only", "previously retrieved abstract only"):
        result["limitation"] = "Only the abstract is available. Do not infer methods, measurements or findings absent from it."
    else:
        result["limitation"] = "Use only the statements established by the supplied passage."
    return result


def incomplete_author_name(authors):
    """A bibliography name that is only an initial is not a usable citation."""
    return any(len(re.sub(r"[^A-Za-z]", "", str(author))) <= 1 for author in authors or [])


async def refresh_incomplete_authors(plan, lookup=None):
    """Replace an initial-only author with the registry name, without rewriting the report."""
    from . import evidence

    contract = evidence.trusted(plan.get("evidenceContract"))
    if not contract:
        return plan
    ledger = contract.get("researchLedger") or []
    if not any(isinstance(entry, dict) and incomplete_author_name(entry.get("authors")) for entry in ledger):
        return plan
    lookup = lookup or _crossref
    changed = False
    own_client = lookup is _crossref
    client = httpx.AsyncClient(timeout=8) if own_client else None
    try:
        for entry in ledger:
            if not isinstance(entry, dict) or not incomplete_author_name(entry.get("authors")):
                continue
            doi = str(entry.get("doi") or "")
            url = str(entry.get("url") or "")
            if not doi and url.startswith("https://doi.org/"):
                doi = unquote(url[len("https://doi.org/"):])
            if not doi:
                continue
            try:
                metadata = await lookup(client, doi) if own_client else await lookup(doi)
            except (httpx.HTTPError, ValueError, KeyError, TypeError, asyncio.TimeoutError):
                continue
            authors = [author for author in (metadata or {}).get("authors") or [] if author]
            if not authors or incomplete_author_name(authors):
                continue
            entry["authors"] = authors
            citation = entry.get("citation")
            refs = plan.get("refs")
            if isinstance(refs, list) and isinstance(citation, int) and 1 <= citation <= len(refs):
                refs[citation - 1] = _reference_line(entry)
            changed = True
    finally:
        if client is not None:
            await client.aclose()
    if changed:
        plan["evidenceContract"] = evidence.seal(contract)
    return plan


def _reference_line(entry):
    """Citation text plus the ledger URL, matching the planner's printable reference."""
    citation = bibliography(entry)
    url = str(entry.get("url") or "").strip()
    if url and url not in citation:
        return f"{citation}  {url}"
    return citation


def restore_reference_links(plan):
    """Put a ledger URL back on a saved reference that lost it when the author line was refreshed."""
    from . import evidence
    from .quality_gate import REFERENCE_WIDTH

    contract = evidence.trusted(plan.get("evidenceContract"))
    if not contract:
        return plan
    ledger = [entry for entry in (contract.get("researchLedger") or []) if isinstance(entry, dict)]
    refs = plan.get("refs")
    if isinstance(refs, list):
        for entry in ledger:
            citation = entry.get("citation")
            url = str(entry.get("url") or "").strip()
            title = str(entry.get("title") or "").strip()
            if not (isinstance(citation, int) and 1 <= citation <= len(refs) and url and title):
                continue
            current = str(refs[citation - 1])
            if url in current or title not in current:
                continue
            restored = f"{current}  {url}"
            if len(restored) <= REFERENCE_WIDTH:
                refs[citation - 1] = restored
    for _, _, group in evidence.blocks(plan):
        for position, block in enumerate(group):
            if not block or block[0] != "ref" or len(block) < 3:
                continue
            number = re.search(r"\d+", str(block[1]))
            if not number:
                continue
            index = int(number.group())
            entry = next((row for row in ledger if row.get("citation") == index), None)
            if not entry:
                continue
            url = str(entry.get("url") or "").strip()
            title = str(entry.get("title") or "").strip()
            citation_text = str(block[2])
            current_url = str(block[3]).strip() if len(block) > 3 else ""
            if url and title and title in citation_text and not current_url and isinstance(group, list):
                group[position] = [block[0], block[1], block[2], url]
    return plan


def bibliography(entry):
    authors = [a for a in entry.get("authors", []) if a]
    if len(authors) > 3:
        author = authors[0] + " et al."
    else:
        author = ", ".join(authors)
    title = _clean_reference_title(entry["title"].rstrip("."))
    year = f" ({entry['year']})" if entry.get("year") else ""
    if author:
        return _fit_citation(f"{author}{year}. ", title, ".", entry.get("url"))
    return _fit_citation("", title, year + ".", entry.get("url"))


def saved_research_issue(record):
    """Describe a saved research record that the current reference width or archive selection would reject."""
    from .quality_gate import REFERENCE_WIDTH

    for citation, url in (record or {}).get("sources") or []:
        reference = f"{citation}  {url}" if url else str(citation)
        if len(reference) > REFERENCE_WIDTH:
            return f"A saved reference has {len(reference)} characters; the printable width is {REFERENCE_WIDTH}."
    if (record or {}).get("archiveCheck") != ARCHIVE_CHECK and any(
        isinstance(e, dict) and e.get("type") == "archival text" for e in (record or {}).get("entries") or []
    ):
        return "The saved research includes an archival text selected before the current topic-phrase check."
    if (record or {}).get("officialRank") != OFFICIAL_RANK and any(
        isinstance(e, dict) and is_preprint(e.get("url")) for e in (record or {}).get("entries") or []
    ):
        return "The saved research includes a preprint ranked before official statistics for a national figure."
    if any(
        isinstance(e, dict) and any(
            len(re.sub(r"[^A-Za-z]", "", str(author))) <= 1 for author in (e.get("authors") or [])
        )
        for e in (record or {}).get("entries") or []
    ):
        return "The saved research records an author name that is only an initial."
    return ""


def _citation_budget(url):
    from .quality_gate import REFERENCE_WIDTH

    return min(240, REFERENCE_WIDTH - 2 - len(url or ""))


def _fit_citation(prefix, title, suffix, url):
    """Keep the citation and its URL within the printable reference width, shortening only the title."""
    from .quality_gate import trim_complete

    budget = _citation_budget(url)
    if len(prefix + title + suffix) <= budget:
        return prefix + title + suffix
    main = re.split(r"\s*[:;]\s+", title, maxsplit=1)[0].strip()
    if len(main) >= 12 and len(prefix + main + suffix) <= budget:
        return prefix + main + suffix
    if budget - len(prefix + suffix) < 40:
        prefix = ""
    return prefix + trim_complete(main, budget - len(prefix + suffix) - 1) + "…" + suffix


def historical(topic, disciplines):
    return bool(
        re.search(
            r"\b(?:histor\w*|centur\w*|medieval|ancient|renaissance|revolution\w*|"
            r"colonial\w*|empire|dynast\w*|reformation|enlightenment)\b",
            topic, re.I,
        )
        or ("interpretive" in disciplines and _centuries(topic))
    )


async def archival_sources(client, topic):
    """Retrieve public archival texts for interpretive subjects from Internet Archive."""
    words = [w for w in terms(topic) if w not in {
        "history", "historical", "spread", "development", "social", "cultural", "impact", "effects"
    }]
    if not words:
        return []
    centuries = sorted(_centuries(topic))
    subject = [w for w in words if not re.fullmatch(r"\d+(?:st|nd|rd|th)?|centur\w*", w)
               and w not in {"fifteenth", "sixteenth", "seventeenth", "eighteenth", "nineteenth",
                             "twentieth", "fourteenth", "thirteenth", "twelfth"}]
    if not subject:
        return []
    subject = subject[:8]
    required = min(2, len(subject))
    if len(subject) == 1:
        query_terms = f"title:({subject[0]})"
    else:
        pairs = [
            f"(title:({subject[i]}) AND title:({subject[j]}))"
            for i in range(len(subject)) for j in range(i + 1, len(subject))
        ]
        query_terms = " OR ".join(pairs)
    query = f"({query_terms}) AND mediatype:texts"
    specific_years = [int(y) for y in re.findall(r"\b(1[0-9]{3}|20[0-9]{2})\b", topic)]
    if specific_years:
        start = min(specific_years) - 5
        end = max(specific_years) + 10
    elif centuries:
        start = (min(centuries) - 1) * 100 + 1
        end = max(centuries) * 100
    else:
        start, end = 1000, 1928
    # Later historical accounts are eligible only when no contemporary text is usable.
    latest = max(end, 1928)
    query += f" AND year:[{start} TO {latest}]"
    r = await client.get(
        "https://archive.org/advancedsearch.php",
        params=[
            ("q", query), ("fl[]", "identifier"), ("fl[]", "title"),
            ("fl[]", "creator"), ("fl[]", "year"), ("fl[]", "description"),
            ("rows", "25"), ("output", "json"),
        ],
    )
    r.raise_for_status()
    docs = r.json().get("response", {}).get("docs", [])

    def matches(text):
        return len(content_terms(" ".join(subject)) & {
            _stem(w) for w in re.findall(r"[^\W_]+", clean_text(text).casefold())
        })

    from .research import fallback_phrases

    phrases = fallback_phrases(topic)
    primary = [
        _stem(w) for w in (phrases[0] if phrases else subject)
        if w in subject
    ] or [_stem(w) for w in subject]
    # The main subject phrase must be represented; matching only a place or a generic word is insufficient.
    primary_required = max(1, (len(primary) + 1) // 2)

    def primary_matches(text):
        available = {_stem(w) for w in re.findall(r"[^\W_]+", clean_text(text).casefold())}
        return sum(w in available for w in primary)

    def year_of(doc):
        try:
            return int(doc.get("year"))
        except (TypeError, ValueError):
            return None

    docs = [
        d for d in docs
        if re.fullmatch(r"[A-Za-z0-9_-]+(?:\.[A-Za-z0-9_-]+)*", str(d.get("identifier") or ""))
        and matches(str(d.get("title") or "")) >= required
        and primary_matches(str(d.get("title") or "")) >= primary_required
        and year_of(d) is not None
        and start <= year_of(d) <= latest
    ]
    docs.sort(key=lambda d: (
        not (start <= year_of(d) <= end),
        -matches(str(d.get("title") or "")),
    ))

    async def retrieve(doc):
        identifier = doc["identifier"]
        try:
            meta = await client.get(f"https://archive.org/metadata/{identifier}")
            meta.raise_for_status()
            data = meta.json()
            if str((data.get("metadata") or {}).get("access-restricted-item", "")).lower() == "true":
                return None
            names = [
                f.get("name", "") for f in data.get("files", [])
                if str(f.get("name", "")).endswith("_djvu.txt")
            ]
            if not names:
                return None
            url = f"https://archive.org/download/{identifier}/" + quote(names[0], safe="/")
            chunks = []
            size = 0
            async with client.stream("GET", url) as response:
                response.raise_for_status()
                async for chunk in response.aiter_bytes():
                    chunks.append(chunk)
                    size += len(chunk)
                    if size >= 600000:
                        break
            text = b"".join(chunks).decode("utf-8", errors="replace")
            excerpt = relevant_excerpts(text, " ".join(subject), limit=1800)
            if (
                len(excerpt) < 150 or matches(excerpt) < required
                or primary_matches(excerpt) < primary_required
            ):
                return None
            # The excerpt itself must discuss the main subject, not merely share a word with its title.
            excerpt_words = {
                _stem(w) for w in re.findall(r"[^\W_]+", excerpt.casefold())
            }
            subject_phrases = [
                [_stem(w) for w in phrase if w in subject]
                for phrase in phrases[:3]
                if phrase and all(w in subject for w in phrase)
            ] or [primary]
            if not any(
                phrase and sum(w in excerpt_words for w in phrase) >= min(2, len(phrase))
                and (
                    len(phrase) <= 2
                    or sum(w in excerpt_words for w in phrase) >= len(phrase) - 1
                )
                for phrase in subject_phrases
            ):
                return None
            # A compound subject must appear as a phrase: "Green Mountain" and "the revolution" in one text do
            # not discuss the Green Revolution.
            compound = [_stem(w) for w in phrases[0] if w in subject] if phrases else []
            if len(compound) >= 2:
                sequence = [
                    _stem(w) for w in re.findall(r"[^\W_]+", (str(doc.get("title") or "") + " " + excerpt).casefold())
                ]
                pairs = set(zip(sequence, sequence[1:]))
                if not any(pair in pairs for pair in zip(compound, compound[1:])):
                    return None
            requested_periods = set(centuries)
            if not requested_periods and specific_years:
                requested_periods = {(y - 1) // 100 + 1 for y in specific_years}
            if (
                requested_periods
                and year_of(doc) > end
                and not requested_periods.intersection(
                    _centuries(str(doc.get("title") or "") + " " + excerpt)
                )
            ):
                return None
            # Reject excerpts written predominantly in a language different from the report.
            english = len(re.findall(r"\b(?:the|and|of|to|in|was|were|which|by)\b", excerpt, re.I))
            foreign = len(re.findall(
                r"\b(?:le|la|les|des|du|une|est|dans|qui|et|der|die|das|und|ist|nicht|"
                r"el|los|las|del|una|por|che|della|gli)\b", excerpt, re.I,
            ))
            if english < max(5, len(excerpt.split()) * 0.08) or foreign > english:
                return None
            creator = doc.get("creator") or ""
            if isinstance(creator, list):
                creator = ", ".join(map(str, creator))
            if clean_text(creator).casefold() in {"not available", "unknown", "n/a", "none"}:
                creator = ""
            # Catalogue records may carry an empty role note ("[translated by ]") and unspaced name parts.
            creator = re.sub(r"\[\s*(?:translated|edited|compiled|illustrated|introduced)\s+by\s*\]", "", str(creator), flags=re.I)
            creator = re.sub(r",(?=\S)", ", ", clean_text(creator)).strip(" ,")
            title = clean_text(doc.get("title"))
            year = doc.get("year")
            url = f"https://archive.org/details/{identifier}"
            budget = _citation_budget(url)
            prefix = creator + ". " if creator else ""
            suffix = (f" ({year})" if year else "") + ". Internet Archive."
            if len(prefix + title + suffix) > budget:
                # Use the complete main title when a long archival record appends a subtitle.
                main = re.split(r"\s*[:;]\s+|(?<=[a-z])\.\s+", title, maxsplit=1)[0].strip()
                if len(main) >= 12 and matches(main) >= required:
                    title = main
            citation = prefix + title + suffix
            if len(citation) > budget:
                return None
            contemporary = bool(centuries) and start <= year_of(doc) <= end
            limitation = (
                "This archival text dates from the requested period. Interpret it in its own context."
                if contemporary else
                "This archival text is a later account or its relation to the requested period is unverified. "
                "Do not present it as a contemporary primary source."
            )
            return dict(
                citationText=citation,
                url=url,
                title=title,
                authors=[clean_text(creator)] if creator else [],
                year=year,
                doi="",
                metadataStatus="verified",
                registry="Internet Archive",
                type="archival text",
                evidenceScope="archival text excerpts",
                passage=excerpt,
                issues=[],
                relevance=round(_overlap(topic, title + " " + excerpt), 3),
                limitation=limitation,
            )
        except (httpx.HTTPError, ValueError, KeyError, TypeError):
            return None

    tasks = [asyncio.create_task(retrieve(doc)) for doc in docs[:5]]
    try:
        if tasks:
            pending = set(tasks)
            deadline = asyncio.get_running_loop().time() + 10
            while pending:
                done, pending = await asyncio.wait(
                    pending, timeout=max(0, deadline - asyncio.get_running_loop().time()),
                    return_when=asyncio.FIRST_COMPLETED,
                )
                if not done:
                    break
                for task in tasks:
                    if not task.done():
                        break
                    if task.result():
                        return [task.result()]
            for task in tasks:
                if task.done() and not task.cancelled() and task.result():
                    return [task.result()]
        return []
    finally:
        for task in tasks:
            if not task.done():
                task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)


async def build(d, sources, reading, disciplines):
    """Return verified sources, reading text and a citation-aligned research ledger."""
    from . import evidence
    from .research import broader_scholarly_sources, scholarly_sources

    topic = str(d.get("input") or "")
    sources = [tuple(s) for s in sources]
    records = evidence.source_records(sources, reading, d.get("userRefs"))
    laws = evidence.standard_laws(topic)
    for record in records:
        foundational = [
            f'{law["name"]}: {law["equation"]}'
            for law in laws if record["title"].strip() == law["source"]
        ]
        if foundational:
            record["foundational"] = "; ".join(foundational)

    async with httpx.AsyncClient(
        timeout=8, follow_redirects=True,
        headers={"User-Agent": "SRIT-academic-report/1.0 (educational report research)"},
    ) as client:
        ledger = list(await gather(*(
            verify_source(client, i, title, url, records[i - 1], topic, disciplines)
            for i, (title, url) in enumerate(sources, 1)
        )))

        def unsuitable(entry):
            return (
                entry["metadataStatus"] == "mismatch"
                or entry.get("periodMismatch", False)
                or (
                    entry.get("doi")
                    and entry["relevance"] == 0
                    and not entry.get("foundational")
                )
            )

        user_records = {
            i for i, record in enumerate(records, 1) if record.get("status") == "user-supplied"
        }
        # Preserve user-supplied references, but never present mismatched metadata as verified.
        retained = [
            entry for entry in ledger
            if entry["citation"] in user_records or not unsuitable(entry)
        ]
        excluded = [
            dict(title=e["title"], url=e["url"], issues=e["issues"] or ["Unrelated to the requested topic."])
            for e in ledger if e not in retained
        ]

        usable = [
            e for e in retained
            if e["passage"] and e["metadataStatus"] != "mismatch" and not e.get("periodMismatch")
        ]
        is_history = historical(topic, disciplines)
        need_more = len(usable) < 2 or (is_history and len(usable) < 3)
        if need_more:
            try:
                candidates = await asyncio.wait_for(broader_scholarly_sources(topic), 18)
            except (httpx.HTTPError, ValueError, asyncio.TimeoutError):
                candidates = []
            if not candidates:
                try:
                    candidates = await asyncio.wait_for(scholarly_sources(topic, retry=True), 12)
                except (httpx.HTTPError, ValueError, asyncio.TimeoutError):
                    candidates = []
            if len(candidates) < 2:
                try:
                    recovered = await asyncio.wait_for(scholarly_sources(topic, recover=True), 18)
                except (httpx.HTTPError, ValueError, asyncio.TimeoutError):
                    recovered = []
                known_urls = {url.casefold() for _, url, _ in candidates}
                candidates = list(candidates) + [
                    row for row in recovered if row[1].casefold() not in known_urls
                ]
            known = {e["url"].casefold() for e in retained}
            selected = []
            for title, url, abstract in candidates:
                if url.casefold() in known:
                    continue
                requested = _centuries(topic)
                periods = _centuries(title + " " + abstract)
                if requested and periods and not requested.intersection(periods):
                    continue
                if _overlap(topic, title + " " + abstract) < min(0.4, 1 / max(1, len(content_terms(topic)))):
                    continue
                selected.append((title, url, abstract))
                known.add(url.casefold())
                if len(selected) >= 3:
                    break
            extra = await gather(*(
                verify_source(
                    client, 0, title, url, dict(passage=abstract), topic, disciplines
                )
                for title, url, abstract in selected
            ))
            for entry in extra:
                if len(retained) >= 5:
                    break
                if not unsuitable(entry) and entry["metadataStatus"] == "verified":
                    retained.append(entry)

        if is_history or disciplines[:1] == ["interpretive"]:
            try:
                archives = await asyncio.wait_for(archival_sources(client, topic), 12)
            except (httpx.HTTPError, ValueError, KeyError, TypeError, asyncio.TimeoutError):
                archives = []
            if archives:
                archive = archives[0]
                if len(retained) < 5:
                    retained.append(archive)
                else:
                    # Replace the least relevant automatically discovered source.
                    replaceable = [
                        (e.get("relevance", 0), i) for i, e in enumerate(retained)
                        if e.get("citation") not in user_records
                        and e.get("evidenceScope") != "established relations only"
                    ]
                    if replaceable:
                        _, position = min(replaceable)
                        old = retained[position]
                        excluded.append(dict(
                            title=old["title"], url=old["url"],
                            issues=["Replaced by a retrieved archival text for primary-source analysis."],
                        ))
                        retained[position] = archive

    if any(is_official_statistic(e.get("url")) for e in retained) and any(is_preprint(e.get("url")) for e in retained):
        retained = rank_official_statistics(retained)
    for entry in retained:
        if is_preprint(entry.get("url")) and _PREPRINT_LIMIT not in str(entry.get("limitation") or ""):
            entry["limitation"] = (str(entry.get("limitation") or "").rstrip() + " " + _PREPRINT_LIMIT).strip()

    final_sources = []
    facts = []
    for i, entry in enumerate(retained, 1):
        entry["citation"] = i
        if entry.get("citationText"):
            citation = entry.pop("citationText")
        elif entry["metadataStatus"] == "verified" and entry.get("doi"):
            citation = bibliography(entry)
        else:
            citation = entry.get("recordedCitation") or entry["title"]
        entry.pop("recordedCitation", None)
        if entry["metadataStatus"] == "mismatch":
            # Keep the user's bibliography entry without allowing it to establish claims.
            entry["passage"] = ""
            entry["evidenceScope"] = "none"
        final_sources.append((citation, entry["url"]))
        if entry["passage"]:
            facts.append(
                f'Source [{i}] ({entry["evidenceScope"]}): {entry["passage"]} '
                f'Limitation: {entry["limitation"]}'
            )
        else:
            facts.append(f"Source [{i}]: no verified passage is available. Do not infer findings from this reference.")

    # Preserve the original reading format for DOI abstracts used by existing evidence checks.
    compatible = []
    for entry in retained:
        if entry["url"].startswith("https://doi.org/") and entry["passage"]:
            compatible.append(f'Source [{entry["citation"]}] abstract excerpt: {entry["passage"]}')
        elif entry["passage"]:
            compatible.append(
                f'Source [{entry["citation"]}] ({entry["evidenceScope"]}): {entry["passage"]}'
            )
    limitations = []
    supported = sum(bool(e["passage"]) for e in retained)
    if supported < 2:
        limitations.append(
            "Few retrieved sources provide readable evidence for this topic. State this limitation and avoid unsupported detailed findings."
        )
    archives_retained = [e for e in retained if e.get("type") == "archival text"]
    if is_history and not archives_retained:
        limitations.append(
            "No primary archival text was retrieved. Distinguish secondary scholarship from primary evidence and do not invent primary quotations."
        )
    elif is_history and all(
        str(e.get("limitation") or "").startswith("This archival text is a later account")
        for e in archives_retained
    ):
        limitations.append(
            "The retrieved archival text is a later account or has an unverified relation to the requested period. "
            "No contemporary primary text was confirmed; do not invent primary quotations."
        )
    return dict(
        sources=final_sources,
        reading=" ".join(compatible),
        entries=retained,
        excluded=excluded,
        limitations=limitations,
        archiveCheck=ARCHIVE_CHECK,
        officialRank=OFFICIAL_RANK,
    )


def remove_rejected(research, plan, kind, user_refs=None):
    """Remove sources rejected during planning and renumber citations before writing."""
    import copy

    rejected = set(plan.get("rejectedSources") or [])
    if not rejected:
        return research, plan
    user_text = str(user_refs or "")
    entries = research["entries"]
    removed = {
        i for i, entry in enumerate(entries, 1)
        if i in rejected and not (
            user_text and (
                (entry.get("url") and entry["url"] in user_text)
                or (entry.get("title") and entry["title"] in user_text)
            )
        )
    }
    if not removed:
        return research, plan
    kept = [i for i in range(1, len(entries) + 1) if i not in removed]
    minimum = 3 if kind == "mini" else 1
    if len(kept) < minimum:
        from .academic_plan import RecoverableAcademicError

        raise RecoverableAcademicError(
            "Too few retrieved sources are relevant to this topic. Retry to search for additional evidence."
        )
    mapping = {old: new for new, old in enumerate(kept, 1)}
    research, plan = copy.deepcopy(research), copy.deepcopy(plan)
    excluded = list(research.get("excluded") or [])
    reasons = plan.get("rejectionReasons") or {}
    for i in sorted(removed):
        excluded.append(dict(
            title=entries[i - 1]["title"], url=entries[i - 1]["url"],
            issues=[
                str(reasons.get(str(i)) or "").strip()
                or "Rejected during academic planning as unrelated to the topic or period."
            ],
        ))
    plan.pop("rejectionReasons", None)
    research["entries"] = [research["entries"][i - 1] for i in kept]
    research["sources"] = [research["sources"][i - 1] for i in kept]
    compatible = []
    for i, entry in enumerate(research["entries"], 1):
        entry["citation"] = i
        if entry["url"].startswith("https://doi.org/") and entry["passage"]:
            compatible.append(f"Source [{i}] abstract excerpt: {entry['passage']}")
        elif entry["passage"]:
            compatible.append(f"Source [{i}] ({entry['evidenceScope']}): {entry['passage']}")
        else:
            compatible.append(
                f"Source [{i}]: no verified passage is available; do not infer findings from this reference."
            )
    research["reading"] = " ".join(compatible)
    research["excluded"] = excluded
    for section in plan["sections"]:
        section["sources"] = [mapping[n] for n in section["sources"] if n in mapping]
    plan["sourceUse"] = [
        dict(use, citation=mapping[use["citation"]])
        for use in plan["sourceUse"] if use["citation"] in mapping
    ]
    plan["rejectedSources"] = sorted(
        mapping[n] for n in rejected if n in mapping
    )
    if any(entries[i - 1].get("type") == "archival text" for i in removed) and not any(
        e.get("type") == "archival text" for e in research["entries"]
    ):
        research.setdefault("limitations", []).append(
            "No relevant primary archival text was retrieved. Distinguish secondary scholarship from primary evidence."
        )
    return research, plan
