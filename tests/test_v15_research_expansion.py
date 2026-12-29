"""Evidence is broadened, screened and deepened before a report is planned."""

import asyncio
import tempfile
from pathlib import Path
from unittest.mock import patch

import httpx
import pytest

from portal.pdf_engine import checkpoints, evidence, provenance, research_expansion as rx, research_ledger

TOPIC = "Urban sanitation reform in Ghana"
D = {"kind": "seminar", "input": TOPIC, "pages": 9, "course": "Public Policy"}


def abstract(subject):
    return (
        f"Urban sanitation reform in Ghana changed how {subject} were organised in the growing towns of the coast. "
        f"Municipal councils relied on {subject} to extend the reach of public services to poorer neighbourhoods. "
        f"The financing of {subject} remained uneven because tariffs collected from households covered only part of the cost. "
        f"Community committees later negotiated with officials over the maintenance of {subject} in the inland districts."
    )


SUBJECTS = {"a": "drainage channels", "b": "communal latrines", "c": "waste collection crews",
            "d": "spacecraft filters", "e": "water kiosks"}
TITLES = {k: f"Urban sanitation reform in Ghana and {v}" for k, v in SUBJECTS.items()}
FULL = " ".join([
    "Households in coastal towns organised monthly cleaning of the drainage channels through sanitation committees.",
    "The sanitation budget of inland councils depended heavily on transfers from the central government in Accra.",
    "Landlords resisted the sanitation reform when inspectors demanded that every compound provide its own latrine.",
    "Urban tenants often shared a single courtyard latrine with several unrelated families before the reform.",
    "Reform officers trained local masons to build ventilated pits suited to the sandy soils of the sanitation districts.",
    "However, this was not the case for the sanitation reform in every town of the region.",
    "Table 2 shows that sanitation reform reached 45 towns in the urban region of the country.",
])


def entry(key, n=1):
    return dict(citation=n, url=f"https://doi.org/10.1234/{key}", doi=f"10.1234/{key}", title=TITLES[key],
                authors=["Mensah"], year=2015, type="journal-article", venue="Policy Review",
                metadataStatus="verified", evidenceScope="abstract only", passage=abstract(SUBJECTS[key]), issues=[])


def record():
    e = entry("d")
    return dict(sources=[(research_ledger.bibliography(e), e["url"])], reading="old", entries=[e], excluded=[],
                limitations=["Few retrieved sources provide readable evidence for this topic."],
                archiveCheck=research_ledger.ARCHIVE_CHECK, officialRank=research_ledger.OFFICIAL_RANK)


def handler(request):
    url = str(request.url)
    if "api.crossref.org/works/" in url:
        key = url.rsplit("/", 1)[1]
        return httpx.Response(200, json={"message": {
            "DOI": f"10.1234/{key}", "title": [TITLES[key]], "author": [{"family": "Mensah"}],
            "issued": {"date-parts": [[2015]]}, "type": "journal-article", "container-title": ["Policy Review"],
            "abstract": abstract(SUBJECTS[key])}})
    if "api.crossref.org" in url:
        return httpx.Response(200, json={"message": {"items": [
            {"DOI": f"10.1234/{k}", "title": [TITLES[k]], "abstract": abstract(v), "container-title": ["Policy Review"],
             "issued": {"date-parts": [[2015]]}, "is-referenced-by-count": 20} for k, v in SUBJECTS.items()]}})
    if "api.openalex.org" in url:
        return httpx.Response(429)
    if "europepmc" in url:
        if 'DOI:"10.1234/a"' in request.url.params.get("query", ""):
            return httpx.Response(200, json={"resultList": {"result": [
                {"doi": "10.1234/a", "isOpenAccess": "Y", "pmcid": "PMC123"}]}})
        return httpx.Response(200, json={"resultList": {"result": []}})
    if "eutils" in url:
        return httpx.Response(200, text=f"<article><body><p>{FULL}</p></body></article>")
    if url.split("?")[0].endswith("/country"):
        return httpx.Response(200, json=[{}, [{"id": "GHA", "iso2Code": "GH", "name": "Ghana"}]])
    if "indicator?" in url:
        return httpx.Response(200, json=[{}, [{"id": "SH.STA", "name": "Access to basic sanitation (% of population)"}]])
    if "/indicator/SH.STA" in url:
        return httpx.Response(200, json=[{"lastupdated": "2025-10-01"}, [
            {"date": str(y), "value": 10.0 + (y - 2000)} for y in range(2000, 2021)]])
    return httpx.Response(404)


async def model(prompt, payload):
    if prompt == rx.PLAN_PROMPT:
        return {"queries": ["urban sanitation reform Ghana", "sanitation finance Ghana"], "country": "Ghana",
                "indicators": ["Access to basic sanitation"], "fromYear": 2000, "toYear": 2020}
    if prompt == rx.INDICATOR_PROMPT:
        return {"indicators": ["SH.STA", "INVENTED"]}
    return {"results": [dict(id=c["id"], fit="peripheral" if "spacecraft" in c["title"] else "core", credible=True,
                             aspect=c["title"].split(" and ")[1], reason="Another field.") for c in payload["candidates"]]}


def expand(call=model, transport=handler):
    rx._catalog.clear()

    async def go():
        async with httpx.AsyncClient(transport=httpx.MockTransport(transport)) as client:
            return await rx.expand(D, record(), ["interpretive"], call, client)
    return asyncio.run(go())


def outage():
    error = ValueError("quota exhausted")
    error.provider_failure = True
    return error


def test_expansion_screens_deepens_and_adds_official_statistics():
    out = expand()
    entries = out["entries"]
    assert out["expansion"] == rx.VERSION and len(entries) == 5
    assert [e["citation"] for e in entries] == [1, 2, 3, 4, 5]
    assert [e["url"] for e in entries] == [url for _, url in out["sources"]]
    assert entries[0]["type"] == rx.OFFICIAL_TYPE and entries[0]["indicators"] == ["SH.STA"]
    assert "In 2000, access to basic sanitation in Ghana was 10.0% of population." in entries[0]["passage"]
    assert research_ledger.is_official_statistic(entries[0]["url"])
    assert not any("spacecraft" in e["title"] for e in entries)
    assert any("spacecraft" in e["title"] for e in out["excluded"])
    deep = next(e for e in entries if e["doi"] == "10.1234/a")
    assert "full-text" in deep["evidenceScope"] and "every compound" in deep["passage"]
    assert "Table 2" not in deep["passage"] and "However" not in deep["passage"]
    assert not out["limitations"] and not research_ledger.saved_research_issue(out)
    records = evidence.source_records(out["sources"], out["reading"])
    assert records[1]["status"] == "retrieved"


@pytest.mark.parametrize("bad", [None, [], {"queries": "text"}, "nonsense"])
def test_malformed_planning_keeps_the_original_evidence(bad):
    async def call(prompt, payload):
        return bad
    out = expand(call)
    assert out["entries"] == record()["entries"] and out["evidenceBudget"]["status"] == "unscreened"


def test_incomplete_screen_and_unreachable_services_fall_back():
    async def partial(prompt, payload):
        return {"results": []} if prompt == rx.SCREEN_PROMPT else await model(prompt, payload)
    assert expand(partial)["evidenceBudget"]["status"] == "unscreened"
    assert expand(transport=lambda r: httpx.Response(503))["evidenceBudget"]["status"] == "unavailable"

    async def odd(prompt, payload):
        return {"indicators": 7} if prompt == rx.INDICATOR_PROMPT else await model(prompt, payload)
    assert all(e["type"] != rx.OFFICIAL_TYPE for e in expand(odd)["entries"])


@pytest.mark.parametrize("stage", [rx.PLAN_PROMPT, rx.SCREEN_PROMPT, rx.INDICATOR_PROMPT])
def test_exhausted_capacity_stops_expansion_without_saving_a_fallback(stage):
    async def call(prompt, payload):
        if prompt == stage:
            raise outage()
        return await model(prompt, payload)

    with tempfile.TemporaryDirectory() as tmp, patch("portal.db.get_db_path", return_value=str(Path(tmp) / "f.db")):
        with checkpoints.scope("expand", {"t": TOPIC}):
            async def run(c):
                rx._catalog.clear()
                async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
                    return await rx.expand(D, record(), ["interpretive"], c, client)
            with pytest.raises(ValueError):
                asyncio.run(checkpoints.stage("expanded", run, call))
            assert checkpoints.current.get().get("expanded") is None
            assert len(asyncio.run(checkpoints.stage("expanded", run, model))["entries"]) == 5


@pytest.mark.parametrize("url, ok", [
    ("https://www.mdpi.com/1/2/pdf", True), ("https://aclanthology.org/P1.pdf", True),
    ("http://www.mdpi.com/x.pdf", False), ("https://mdpi.com.evil.test/x.pdf", False),
    ("https://evilmdpi.com/x.pdf", False), ("https://127.0.0.1/x.pdf", False),
    ("https://user@mdpi.com/x.pdf", False), ("https://mdpi.com:8443/x.pdf", False), (None, False),
])
def test_full_text_hosts_are_allowlisted(url, ok):
    assert rx.allowed_host(url) is ok


def test_redirect_to_another_host_is_not_followed(monkeypatch):
    seen = []

    async def public(url):
        return True
    monkeypatch.setattr(rx, "_public", public)

    def redirect(request):
        seen.append(request.url.host)
        return httpx.Response(302, headers={"location": "https://169.254.169.254/latest"})

    async def go():
        async with httpx.AsyncClient(transport=httpx.MockTransport(redirect), follow_redirects=True) as client:
            return await rx._download(client, "https://www.mdpi.com/a.pdf")
    assert asyncio.run(go()) == b"" and seen == ["www.mdpi.com"]
    assert not rx.belongs_to("An unrelated page about cooking.", TITLES["a"])


def test_budget_follows_report_length_and_discipline():
    long = rx.budget(dict(kind="mini", pages=20), ["interpretive"])
    short = rx.budget(dict(kind="caseStudy", pages=5), ["interpretive"])
    calc = rx.budget(dict(kind="caseStudy", pages=8), ["quantitative"])
    assert long["sources"] > short["sources"] and long["words"] > short["words"] and long["minimum"] == 3
    assert calc["sources"] < long["sources"] and not calc["qualitative"]


def test_statistics_keep_one_scale_and_skip_unclear_units():
    lines = rx.statistic_sentences("Peru", "Fish production (metric tons)", [(1990, 900000), (2010, 4200000)])
    assert lines == ["In 1990, fish production in Peru was 0.9 million tonnes.",
                     "In 2010, fish production in Peru was 4.2 million tonnes."]
    assert rx.statistic_sentences("Peru", "GDP (current LCU)", [(1990, 1), (2000, 2)]) == []
    assert [y for y, _ in rx._sample([(y, 1.0) for y in range(1961, 2021)])] == [1961, 1990, 2020]


def test_only_repeatedly_failing_old_drafts_are_researched_again():
    failed = dict(findings=[{"x": 1}], failedRuns=2)
    assert rx.saved_issue({"academicVersion": 15}, failed)
    assert not rx.saved_issue({"researchExpansion": rx.VERSION}, failed)
    assert not rx.saved_issue({}, dict(failed, failedRuns=0)) and not rx.saved_issue({}, None)
    assert rx.applicable(record()) and not rx.applicable({"entries": []})


def test_official_figure_needs_its_citation_and_no_model_record():
    out = expand()
    contract = dict(researchExpansion=1, researchLedger=out["entries"])
    url = out["entries"][0]["url"]

    def plan(text):
        return dict(body=[("A", "", [("p", text)])], refs=[f"{c}  {u}" for c, u in out["sources"]],
                    numericEvidence=[dict(basis="cited", citation="[1]", url=url, value="10.0", unit="%")])
    token = evidence.active.set(contract)
    try:
        good = plan("In 2000, access to basic sanitation in Ghana was 10.0% of population [1].")
        provenance.verify_claims(good, "")
        assert good["numericEvidence"] == [] and good["quantitySources"][0]["source"] == url
        with pytest.raises(provenance.UnsupportedQuantity):
            provenance.verify_claims(plan("In 2000, access to basic sanitation in Ghana was 10.0% of population."), "")
    finally:
        evidence.active.reset(token)


def test_entities_units_and_agreement_are_cleaned():
    assert rx._tidy("Loss&amp;nbsp; of soil") == "Loss of soil"
    lines = rx.statistic_sentences("Peru", "Freshwater withdrawals (kilograms per day)", [(1990, 20), (2000, 30)])
    assert lines[0] == "In 1990, freshwater withdrawals in Peru were 20.0 kg per day."
    assert " was " in rx.statistic_sentences("Peru", "Access to electricity (% of population)", [(1990, 20), (2000, 30)])[0]
    assert rx.allowed_host("https://repository.example.edu/a.pdf") and not rx.allowed_host("https://example.com/a.pdf")
    assert not asyncio.run(rx._public("https://127.0.0.1/a.pdf"))


def test_rejected_sources_and_stray_excerpts_stay_out():
    rx._catalog.clear()

    async def go():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await rx.expand(D, record(), ["interpretive"], model, client, rejected=["https://doi.org/10.1234/a"])
    assert not any(e["doi"] == "10.1234/a" for e in asyncio.run(go())["entries"])
    assert not rx._readable("Mensah and Owusu developed a new model of sanitation finance for the coastal towns.")


def test_technical_verification_is_not_an_approval():
    assert not evidence._APPROVAL.search("Estimates must be verified by experiment.")
    for text in ("Verified by the guide.", "This was verified by Kumar.", "Approved by the board."):
        assert evidence._APPROVAL.search(text)


def test_open_copies_are_found_behind_an_egress_proxy():
    assert rx._reachable("198.18.4.2", "www.mdpi.com") and rx._reachable("8.8.8.8", "repo.example.edu")
    assert not rx._reachable("198.18.4.2", "repo.example.edu") and not rx._reachable("10.0.0.1", "www.mdpi.com")
    assert not rx._readable("Comparison of the sanitation outcomes The sanitation budget of councils was small.")
    assert not rx._readable("Better financing is an important way to solve this problem in the towns.")
    whole = abstract("latrines")
    assert rx._tidy(whole + " After the reform,") == whole
    asked = []

    def lookup(request):
        asked.append(str(request.url))
        if "openalex" in str(request.url):
            return httpx.Response(200, json={"locations": [{"is_oa": True, "pdf_url": "https://www.mdpi.com/x.pdf"}]})
        return httpx.Response(404)

    async def go():
        async def download(client, url):
            asked.append(url)
            return b""
        with patch.object(rx, "_download", download):
            async with httpx.AsyncClient(transport=httpx.MockTransport(lookup)) as client:
                return await rx._full_text(client, dict(doi="10.1234/b", title="T"))
    assert asyncio.run(go()) == "" and asked[-1] == "https://www.mdpi.com/x.pdf"


def test_placeholder_and_echoed_paragraphs_are_dropped():
    from portal.pdf_engine import planner

    assert planner._coerce_paragraph_list(["Water flows downhill.", "...", "."], 3) == ["Water flows downhill."]
    page = {"sections": [{"paragraphs": ["Flow follows the head.", "Q = A v"], "equation": "Q = A v"}]}
    assert planner._drop_code_echo(page)["sections"][0]["paragraphs"] == ["Flow follows the head."]


def test_excerpts_for_computed_reports_favour_principles():
    text = ("Introduction The sanitation reform in Ghana depends on steady municipal revenue from urban households. "
            "The sanitation samples were collected from urban drains in the towns of Ghana by inspectors.")
    out = rx.select_excerpts(text, TOPIC, quantitative=True)
    assert out.startswith("The sanitation reform") and "collected" not in out


def test_general_sources_outrank_narrow_variants():
    base = dict(abstract="Pumps move water.", cited=20, venue="Journal", url="https://doi.org/10.1234/p")
    general = dict(base, title="Efficiency of centrifugal water pumps")
    narrow = dict(base, title="Efficiency of centrifugal water pumps with graphene coated impellers under cryogenic slurry")
    assert rx.rank(general, "centrifugal water pumps") > rx.rank(narrow, "centrifugal water pumps")
    assert rx.search_terms("Design of a Centrifugal Pump") == "Centrifugal Pump design"
    assert rx.search_terms("A study on harbour dredging") == "harbour dredging"
    assert rx.search_terms("harbour dredging") == "harbour dredging"
    assert rx._tidy("This‘paradox’ persists.") == "This ‘paradox’ persists."
