"""Bounded topic-only scholarly lookup. Never fetch links supplied by results."""
import asyncio
import html
import re
from urllib.parse import quote

import httpx

from portal import job_metrics
from portal.host_limits import gather

_STOP = set("the and with for from into about using through study case project analysis effects impact how does design implementation research review based report seminar mini applications".split())


def terms(text):
    return list(dict.fromkeys(
        word for word in re.findall(r"[^\W_]+", text.casefold())
        if len(word) >= 2 and word not in _STOP and not word.isnumeric()
        and word not in {"of", "to", "on", "in", "an", "by", "at", "as", "is"}
    ))[:14]


def clean_text(value):
    return " ".join(re.sub(r"<[^>]*>", " ", html.unescape(str(value or ""))).split())


def grounding_blocked():
    """Whether model-grounded web search is configured but known to be unavailable."""
    from portal import ai_provider

    return ai_provider.grounded_search_blocked()


# Crossref work types that stand in for what web grounding used to find.
REFERENCE_TYPES = "type:book,type:monograph,type:book-chapter,type:reference-entry,type:report,type:standard,type:dissertation"


async def _query(client, service, query):
    if service == "openalex":
        return await _openalex(client, query)
    if service == "crossref-reference":
        response = await client.get("https://api.crossref.org/works", params={
            "query.bibliographic": query, "rows": 15, "filter": "has-abstract:true," + REFERENCE_TYPES,
            "select": "title,DOI,abstract",
        })
        response.raise_for_status()
        return [((row.get("title") or [""])[0], row.get("DOI"), row.get("abstract"))
                for row in response.json()["message"]["items"]]
    if service.startswith("crossref"):
        response = await client.get("https://api.crossref.org/works", params={
            ("query.title" if service == "crossref" else "query.bibliographic"): query, "rows": 20, "select": "title,DOI,abstract",
        })
        response.raise_for_status()
        return [((row.get("title") or [""])[0], row.get("DOI"), row.get("abstract"))
                for row in response.json()["message"]["items"]]
    response = await client.get("https://www.ebi.ac.uk/europepmc/webservices/rest/search",
                                params={"query": query, "format": "json", "resultType": "core", "pageSize": 15})
    response.raise_for_status()
    return [(row.get("title"), row.get("doi"), row.get("abstractText"))
            for row in response.json()["resultList"]["result"] if row.get("isRetracted") not in ("Y", True)]


def canonical_topic(text):
    # Match abbreviations and expanded titles without dropping subject terms.
    text = re.sub(r"\bartificial intelligence\b", "AI", text, flags=re.I)
    return re.sub(r"\bhealth care\b", "healthcare", text, flags=re.I)


def _doi(value):
    return re.sub(r"^https?://(?:dx\.)?doi\.org/", "", str(value or ""), flags=re.I).strip()


def _excerpt(abstract):
    excerpt = abstract[:850]
    if len(abstract) > 850:
        endings = list(re.finditer(r"[.!?](?=\s|$)", excerpt))
        if endings and endings[-1].end() >= 100:
            excerpt = excerpt[:endings[-1].end()]
        else:
            excerpt = excerpt.rsplit(" ", 1)[0].rstrip(" ,;:") + "…"
    return excerpt


def _scholarly_score(topic, keywords, title, abstract, doi):
    """Score a retrieved paper, or return None when the title or passage is off topic."""
    heading = set(terms(canonical_topic(title)))
    body = set(re.findall(r"\w+", canonical_topic(abstract).casefold()))
    matches = len(heading.intersection(keywords))
    coverage = len((heading | body).intersection(keywords))
    if matches < min(2, len(keywords)) or coverage * 3 < len(keywords) * 2:
        return None
    score = matches + coverage
    phrases = fallback_phrases(topic)
    if phrases:
        primary = [_stem(w) for w in phrases[0]]
        title_words = [_stem(w) for w in re.findall(r"[^\W_]+", canonical_topic(title).casefold())]
        if any(title_words[i:i + len(primary)] == primary for i in range(len(title_words) - len(primary) + 1)):
            score += 4
    if heading:
        score += 2 * matches / len(heading)
    if re.search(r"10\.(?:21203|48550|1101|2139|31219|5281)/", str(doi), re.I):
        score -= 3
    if re.search(r"\b(?:review|introduction|fundamentals|overview|principles)\b", title, re.I):
        score += 1
    return score


def subject_queries(topic, disciplines=()):
    """Discipline-appropriate recovery queries that keep the requested subject."""
    base = " ".join(terms(canonical_topic(topic)))
    queries = [base] if base else []
    primary = (list(disciplines or []) or [""])[0]
    literary = bool(re.search(
        r"\b(?:novel|poem|poetry|play|literary|literature|fiction|narrative|irony)\b", topic, re.I,
    ) or re.search(r"[A-Za-z]['’]s\s+[A-Z]", topic))
    interpretive = ("primary source", "literary criticism") if literary else (
        "official statistics", "government publication",
    )
    extra = {
        "interpretive": interpretive,
        "software": ("specification", "technical documentation"),
        "quantitative": ("standard method", "engineering principles"),
        "experimental": ("experimental method", "review"),
    }.get(primary, ())
    for suffix in extra:
        if base:
            queries.append(f"{base} {suffix}")
    queries.extend(" ".join(phrase) for phrase in fallback_phrases(topic)[:2])
    return [query for query in dict.fromkeys(queries) if len(query) > 3][:5]


async def hydrate_passage(doi, topic=""):
    """Retrieve a usable passage when a search abstract is missing or too short to support a claim."""
    doi = _doi(doi)
    if not re.fullmatch(r"10\.\d{4,9}/[^\s?#]+", doi):
        return ""
    from . import research_ledger as ledger

    passage = ""
    try:
        async with httpx.AsyncClient(
            timeout=8, follow_redirects=True,
            headers={"User-Agent": "SRIT-academic-report/1.0 (educational report research)"},
        ) as client:
            for lookup in (ledger._crossref, ledger._openalex):
                try:
                    metadata = await asyncio.wait_for(lookup(client, doi), 8)
                except (httpx.HTTPError, ValueError, KeyError, TypeError, asyncio.TimeoutError):
                    continue
                if metadata.get("retracted"):
                    return ""
                passage = clean_text(metadata.get("abstract"))
                if len(passage) >= 100:
                    break
            if len(passage) < 100:
                try:
                    full = await asyncio.wait_for(ledger._full_text(client, doi, topic), 8)
                except (httpx.HTTPError, ValueError, KeyError, TypeError, asyncio.TimeoutError):
                    full = ""
                passage = (passage + " " + clean_text(full)).strip()
    except (httpx.HTTPError, ValueError, KeyError, TypeError, asyncio.TimeoutError, OSError):
        return ""
    return passage if len(passage) >= 100 else ""


async def _hydrate_all(dois, topic, limit=3):
    """Fetch each distinct DOI once, a few at a time."""
    gate = asyncio.Semaphore(limit)

    async def one(doi):
        async with gate:
            return await hydrate_passage(doi, topic)

    unique = list(dict.fromkeys(dois))
    return dict(zip(unique, await gather(*(one(doi) for doi in unique))))


async def _recover_short_abstracts(topic, keywords, pending, accepted):
    """Verify title-relevant papers whose search abstract was too short to use as evidence."""
    known = {url for _, _, url, _ in accepted}
    hydrated = []
    passages = await _hydrate_all([doi for _, doi, url in pending[:6] if url not in known], topic)
    for title, doi, url in pending[:6]:
        if url in known:
            continue
        passage = passages[doi]
        score = _scholarly_score(topic, keywords, title, passage, doi) if passage else None
        if score is None:
            continue
        hydrated.append((score, title, url, _excerpt(passage)))
        known.add(url)
    return hydrated


@job_metrics.timed("academic-discovery")
async def scholarly_sources(topic, *, retry=False, recover=False):
    keywords = terms(canonical_topic(topic))
    if not keywords:
        return []
    query = " ".join(keywords)
    if recover:
        services = ("crossref-broad", "openalex", "europepmc")
        phrases = subject_queries(topic)[:3] or [query]
    else:
        services = ("crossref-broad",) if retry else ("crossref", "europepmc", "openalex")
        phrases = [query]
    queries = [(service, phrase) for service in services for phrase in phrases]
    if "ai" in keywords and not recover:
        expanded = re.sub(r"\bai\b", "artificial intelligence", query)
        queries.append((services[0], expanded))
    if not retry and grounding_blocked():
        job_metrics.event("academic_fallback")
        queries.append(("crossref-reference", query))
    async with httpx.AsyncClient(timeout=9) as client:
        results = await asyncio.gather(*(
            asyncio.wait_for(_query(client, service, phrase), 11)
            for service, phrase in queries
        ), return_exceptions=True)
    candidates = []
    pending = []
    seen = set()
    for rows in results:
        if isinstance(rows, BaseException):
            continue
        for title, doi, abstract in rows:
            title = clean_text(title)
            abstract = clean_text(abstract)
            doi = _doi(doi)
            if not re.fullmatch(r"10\.\d{4,9}/[^\s?#]+", doi):
                continue
            if re.search(r"\b(retracted|retraction|erratum|corrigendum)\b", title, re.I):
                continue
            url = "https://doi.org/" + quote(doi.lower(), safe="/:().-")
            if url in seen:
                continue
            if len(abstract) < 100:
                heading = set(terms(canonical_topic(title)))
                if len(heading.intersection(keywords)) >= min(2, len(keywords)):
                    pending.append((title, doi, url))
                    seen.add(url)
                continue
            score = _scholarly_score(topic, keywords, title, abstract, doi)
            if score is None:
                continue
            seen.add(url)
            candidates.append((score, title, url, _excerpt(abstract)))
    if recover or len(candidates) < 3:
        candidates.extend(await _recover_short_abstracts(topic, keywords, pending, candidates))
    unique = {}
    for row in candidates:
        unique.setdefault(row[2], row)
    return [(title, url, note) for _, title, url, note in sorted(unique.values(), reverse=True)]


_FRAMING = set(
    "spread development role roles history historical detecting detecting introduction overview "
    "understanding exploring examining evaluation evaluating improving optimization".split()
)


def _stem(word):
    if len(word) > 4 and word.endswith("ies"):
        return word[:-3] + "y"
    if len(word) > 3 and word.endswith("s") and not word.endswith(("ss", "us", "is")):
        return word[:-1]
    return word


def fallback_phrases(topic):
    """Derive coherent shorter subjects while preserving the words of the request."""
    phrases = []
    parts = re.split(
        r"\b(?:for|in|on|of|and|with|using|during|across|between|to|through|from)\b|[:,;]",
        canonical_topic(topic), flags=re.I,
    )
    groups = []
    for part in parts:
        words = [w for w in terms(part) if w not in _FRAMING]
        if words:
            groups.append(words)
    for words in groups:
        if len(words) >= 2:
            phrases.append(tuple(words[:4]))
    for words in groups:
        for i in range(len(words) - 1):
            phrases.append(tuple(words[i:i + 2]))
    if not phrases:
        words = terms(canonical_topic(topic))
        if len(words) == 1:
            phrases.append(tuple(words))
        elif len(words) > 1:
            phrases.extend(tuple(words[i:i + 2]) for i in range(len(words) - 1))
    unique = {}
    for phrase in phrases:
        unique.setdefault(tuple(_stem(w) for w in phrase), phrase)
    return list(unique.values())


async def _openalex(client, query):
    response = await client.get("https://api.openalex.org/works", params={
        "search": query,
        "per-page": 15,
        "filter": "has_abstract:true",
        "select": "title,doi,abstract_inverted_index,is_retracted",
    })
    response.raise_for_status()
    rows = []
    for row in response.json().get("results", []):
        if row.get("is_retracted"):
            continue
        index = row.get("abstract_inverted_index") or {}
        positions = {}
        for word, offsets in index.items():
            for offset in offsets:
                if isinstance(offset, int) and 0 <= offset < 3000:
                    positions[offset] = word
        abstract = " ".join(positions[i] for i in sorted(positions))
        doi = re.sub(r"^https?://(?:dx\.)?doi\.org/", "", str(row.get("doi") or ""), flags=re.I)
        rows.append((row.get("title"), doi, abstract))
    return rows


_ORDINALS = {
    word: i for i, word in enumerate(
        ("first second third fourth fifth sixth seventh eighth ninth tenth eleventh twelfth "
         "thirteenth fourteenth fifteenth sixteenth seventeenth eighteenth nineteenth twentieth "
         "twenty-first").split(), 1
    )
}


def _centuries(text):
    """Identify explicitly named historical centuries or years."""
    found = set()
    for match in re.finditer(
        r"\b(twenty[- ]first|\d{1,2}(?:st|nd|rd|th)|[a-z]+)[-\s]+centur(?:y|ies)\b",
        text.casefold(),
    ):
        word = match[1].replace(" ", "-")
        if word in _ORDINALS:
            found.add(_ORDINALS[word])
        elif word[0].isdigit():
            found.add(int(re.match(r"\d+", word)[0]))
    for year in re.findall(r"\b(1[0-9]{3}|20[0-9]{2})\b", text):
        found.add((int(year) - 1) // 100 + 1)
    return found


@job_metrics.timed("academic-discovery")
async def broader_scholarly_sources(topic):
    """Recover sources for long or application-specific titles without accepting unrelated papers."""
    phrases = fallback_phrases(topic)
    if not phrases:
        return []
    keywords = {_stem(w) for w in terms(canonical_topic(topic))}
    queries = [" ".join(p) for p in phrases[:3]]
    full = " ".join(terms(canonical_topic(topic)))
    primary = {_stem(w) for w in phrases[0]}
    primary_groups = [primary]
    topic_canon = canonical_topic(topic)
    if re.search(r"\band\b", topic_canon, re.I):
        coord_groups = []
        for seg in re.split(r"\band\b", topic_canon, flags=re.I):
            seg_words = [w for w in terms(seg) if w not in _FRAMING]
            if len(seg_words) >= 2:
                coord_groups.append({_stem(w) for w in seg_words[:4]})
        if len(coord_groups) >= 2:
            primary_groups = coord_groups
    head = _stem(phrases[0][-1])
    context_words = [
        w for w in terms(topic_canon)
        if _stem(w) not in primary and w not in _FRAMING
    ]
    if context_words and len(head) >= 5:
        queries.insert(1, " ".join([phrases[0][-1], *context_words]))
    poss = re.search(
        r"((?:[A-Z]\.\s*)*[A-Z][\w-]*(?:\s+[A-Z][\w-]*){0,2})\s*['’]s\s+([A-Z][\w-]*(?:\s+[A-Z][\w-]*){0,4})",
        topic,
    )
    anchor = tuple(terms(f"{poss.group(1)} {poss.group(2)}")) if poss else ()
    if len(anchor) < 2:
        anchor = ()
    anchor_stems = {_stem(w) for w in anchor}
    if anchor:
        if anchor_stems not in [{_stem(w) for w in p} for p in phrases]:
            phrases.insert(0, anchor)
        queries = list(dict.fromkeys([" ".join(anchor), *queries]))
    possessive_queries = []
    for m in re.finditer(
        r"\b([A-Za-z]{2,})['’]s\s+([A-Za-z]{2,}(?:\s+(?!(?:and|or|of|in|on|for|with|to|from|by|as|at|the)\b)[A-Za-z]{2,})?)",
        topic,
        flags=re.I,
    ):
        poss_q = f"{m.group(1)}'s {m.group(2)}"
        if poss_q not in queries:
            possessive_queries.append(poss_q)
    if possessive_queries:
        queries = list(dict.fromkeys([*possessive_queries, *queries]))
    async with httpx.AsyncClient(timeout=9) as client:
        async def crossref(query):
            response = await client.get("https://api.crossref.org/works", params={
                "query.bibliographic": query,
                "rows": 15,
                "filter": "has-abstract:true",
                "select": "title,DOI,abstract",
            })
            response.raise_for_status()
            return [
                ((row.get("title") or [""])[0], row.get("DOI"), row.get("abstract"))
                for row in response.json()["message"]["items"]
            ]

        tasks = [_openalex(client, q) for q in dict.fromkeys([full] + queries)]
        tasks += [crossref(q) for q in queries[:4]]
        results = await asyncio.gather(
            *(asyncio.wait_for(task, 11) for task in tasks), return_exceptions=True
        )

    candidates = []
    pending = []
    seen_titles, seen_dois = set(), set()

    def consider(title, doi, abstract):
        title, abstract = clean_text(title), clean_text(abstract)
        doi = _doi(doi)
        if not re.fullmatch(r"10\.\d{4,9}/[^\s?#]+", doi) or len(abstract) < 100:
            return
        if re.search(r"\b(retracted|retraction|erratum|corrigendum)\b", title, re.I):
            return
        heading = {_stem(w) for w in re.findall(r"[^\W_]+", canonical_topic(title).casefold())}
        body = {_stem(w) for w in re.findall(r"[^\W_]+", canonical_topic(abstract).casefold())}
        matched = [
            p for p in phrases
            if {_stem(w) for w in p} <= heading
        ]
        # A shared period or application does not make a paper about the main subject.
        matched = [
            p for p in matched
            if any({_stem(w) for w in p} & g for g in primary_groups)
        ]
        anchor_hit = bool(anchor_stems) and len(heading & anchor_stems) >= min(2, len(anchor_stems))
        if anchor_hit and anchor not in matched:
            matched.append(anchor)
        if not matched and len(head) >= 5 and head in heading and (
            (heading | body) & {_stem(w) for w in context_words}
        ):
            matched = [(phrases[0][-1],)]
        if not matched:
            return
        title_key = re.sub(r"\W+", "", title.casefold())
        if title_key in seen_titles or doi.lower() in seen_dois:
            return
        seen_titles.add(title_key)
        seen_dois.add(doi.lower())
        excerpt = _excerpt(abstract)
        score = 2 * len(heading & keywords) + 2 * len((body - heading) & keywords)
        score += 2 * max(len(p) for p in matched)
        if anchor_hit:
            score += 12
        # Prefer papers that also address the context or period named in the request.
        context = keywords - {_stem(w) for w in phrases[0]} - {_stem(w) for w in _FRAMING}
        score += 2 * len((heading | body) & context)
        score += 3 * len(heading & context)
        # A paper about the same subject in a different period or setting is weaker evidence.
        if len(primary_groups) == 1 and context and not anchor_hit and not ((heading | body) & context):
            score -= 100
        requested_centuries = _centuries(topic)
        if requested_centuries:
            source_centuries = _centuries(title + " " + excerpt)
            if source_centuries and not (requested_centuries & source_centuries):
                score -= 100
        if phrases[0] in matched:
            score += 4
        if re.search(r"10\.(?:21203|48550|1101|2139|31219|59350)/", doi, re.I):
            score -= 4
        url = "https://doi.org/" + quote(doi.lower(), safe="/:().-")
        candidates.append((score, title, url, excerpt))

    for rows in results:
        if isinstance(rows, BaseException):
            continue
        for title, doi, abstract in rows:
            title, abstract = clean_text(title), clean_text(abstract)
            doi = _doi(doi)
            if len(abstract) < 100 and re.fullmatch(r"10\.\d{4,9}/[^\s?#]+", doi or ""):
                heading = {_stem(w) for w in re.findall(r"[^\W_]+", canonical_topic(title).casefold())}
                if any({_stem(w) for w in phrase} <= heading for phrase in phrases):
                    pending.append((title, doi))
                continue
            consider(title, doi, abstract)
    if sum(score > -50 for score, *_rest in candidates) < 2:
        passages = await _hydrate_all([doi for _, doi in pending[:6]], topic)
        for title, doi in pending[:6]:
            consider(title, doi, passages[doi])
    return [(title, url, note) for _, title, url, note in sorted(candidates, reverse=True)]
