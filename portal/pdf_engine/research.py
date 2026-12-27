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
            # Among equally relevant titles, prefer those focused on the requested subject.
            if heading:
                score += 2 * matches / len(heading)
            # Prefer published work and introductory reviews when relevance is comparable.
            if re.search(r"10\.(?:21203|48550|1101|2139|31219)/", str(doi), re.I):
                score -= 3
            if re.search(r"\b(?:review|introduction|fundamentals|overview|principles)\b", title, re.I):
                score += 1
            candidates.append((score, title, url, excerpt))
    return [(title, url, note) for _, title, url, note in sorted(candidates, reverse=True)]
