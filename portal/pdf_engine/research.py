"""Bounded topic-only scholarly lookup. Never fetch links supplied by results."""
import asyncio
import html
import re
from urllib.parse import quote

import httpx

_STOP = set("the and with for from into about using through study case project analysis effects impact how does design implementation research review based report seminar mini applications".split())


def terms(text):
    return list(dict.fromkeys(
        word for word in re.findall(r"[^\W_]+", text.casefold())
        if len(word) >= 2 and word not in _STOP and not word.isnumeric()
        and word not in {"of", "to", "on", "in", "an", "by", "at", "as", "is"}
    ))[:14]


def clean_text(value):
    return " ".join(re.sub(r"<[^>]*>", " ", html.unescape(str(value or ""))).split())


async def _query(client, service, query):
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


async def scholarly_sources(topic, *, retry=False):
    keywords = terms(canonical_topic(topic))
    if not keywords:
        return []
    query = " ".join(keywords)
    services = ("crossref-broad",) if retry else ("crossref", "europepmc")
    queries = [(service, query) for service in services]
    if "ai" in keywords:
        expanded = re.sub(r"\bai\b", "artificial intelligence", query)
        queries.append((services[0], expanded))
    async with httpx.AsyncClient(timeout=9) as client:
        results = await asyncio.gather(*(
            asyncio.wait_for(_query(client, service, phrase), 11)
            for service, phrase in queries
        ), return_exceptions=True)
    candidates = []
    for rows in results:
        if isinstance(rows, BaseException):
            continue
        for title, doi, abstract in rows:
            title = clean_text(title)
            abstract = clean_text(abstract)
            if not re.fullmatch(r"10\.\d{4,9}/[^\s?#]+", str(doi or "")) or len(abstract) < 100:
                continue
            if re.search(r"\b(retracted|retraction|erratum|corrigendum)\b", title, re.I):
                continue
            heading = set(terms(canonical_topic(title)))
            body = set(re.findall(r"\w+", canonical_topic(abstract).casefold()))
            matches = len(heading.intersection(keywords))
            coverage = len((heading | body).intersection(keywords))
            if matches < min(2, len(keywords)) or coverage * 3 < len(keywords) * 2:
                continue
            url = "https://doi.org/" + quote(doi.lower(), safe="/:().-")
            excerpt = abstract[:850]
            if len(abstract) > 850:
                endings = list(re.finditer(r"[.!?](?=\s|$)", excerpt))
                if endings and endings[-1].end() >= 100:
                    excerpt = excerpt[:endings[-1].end()]
                else:
                    excerpt = excerpt.rsplit(" ", 1)[0].rstrip(" ,;:") + "…"
            score = matches + coverage
            # Prefer titles that name the requested subject as a whole.
            phrases = fallback_phrases(topic)
            if phrases:
                primary = [_stem(w) for w in phrases[0]]
                title_words = [_stem(w) for w in re.findall(r"[^\W_]+", canonical_topic(title).casefold())]
                if any(title_words[i:i + len(primary)] == primary for i in range(len(title_words) - len(primary) + 1)):
                    score += 4
            # Among equally relevant titles, prefer those focused on the requested subject.
            if heading:
                score += 2 * matches / len(heading)
            # Prefer published work and introductory reviews when relevance is comparable.
            if re.search(r"10\.(?:21203|48550|1101|2139|31219|5281)/", str(doi), re.I):
                score -= 3
            if re.search(r"\b(?:review|introduction|fundamentals|overview|principles)\b", title, re.I):
                score += 1
            candidates.append((score, title, url, excerpt))
    return [(title, url, note) for _, title, url, note in sorted(candidates, reverse=True)]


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
    seen_titles, seen_dois = set(), set()
    for rows in results:
        if isinstance(rows, BaseException):
            continue
        for title, doi, abstract in rows:
            title, abstract = clean_text(title), clean_text(abstract)
            if not re.fullmatch(r"10\.\d{4,9}/[^\s?#]+", str(doi or "")) or len(abstract) < 100:
                continue
            if re.search(r"\b(retracted|retraction|erratum|corrigendum)\b", title, re.I):
                continue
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
                continue
            title_key = re.sub(r"\W+", "", title.casefold())
            if title_key in seen_titles or doi.lower() in seen_dois:
                continue
            seen_titles.add(title_key)
            seen_dois.add(doi.lower())
            excerpt = abstract[:850]
            if len(abstract) > 850:
                endings = list(re.finditer(r"[.!?](?=\s|$)", excerpt))
                excerpt = (
                    excerpt[:endings[-1].end()]
                    if endings and endings[-1].end() >= 100
                    else excerpt.rsplit(" ", 1)[0].rstrip(" ,;:") + "…"
                )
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
    return [(title, url, note) for _, title, url, note in sorted(candidates, reverse=True)]
