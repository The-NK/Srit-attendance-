"""Persistent findings, unique bibliographies, complete sections and a bounded review budget,
exercised with adversarial fixtures across every report type."""

import asyncio
import copy

import pytest

from portal import job_metrics, providers, stage_budget
from portal.pdf_engine import (
    bibliography, entailment, evidence, finding_ledger as fl, independent_review as review,
    paragraph_repair as pr, reliability, review_speed, section_integrity as si,
)
from scripts import bench_critical_path as bench
from tests.test_v15_critical_path import Transport, clean_env, enforce  # noqa: F401
from tests.test_v15_grounded_repair import job

KINDS = ["caseStudy", "mini", "seminar"]
ON = {"coherence": pr.VERSION, "entailment": entailment.VERSION, "reliability": reliability.VERSION}


def marked(plan):
    plan = copy.deepcopy(plan)
    plan["evidenceContract"] = evidence.seal(dict(evidence.trusted(plan["evidenceContract"]), reliability=1))
    return plan


@pytest.fixture(params=KINDS)
def draft(request, monkeypatch):
    monkeypatch.setattr(review, "deterministic", lambda *a, **k: [])
    monkeypatch.setattr(review, "validate_content", lambda p, d: p)
    plan, d = bench.fixture(13)
    keys = [k for k in review._prose(plan) if not k.startswith(("0.", "5."))]
    return marked(plan), dict(d, kind=request.param), keys


def sec(sid, name, **blocks):
    return dict(id=sid, page=2, section=name, chapter=name, blocks={k.replace("_", "."): v for k, v in blocks.items()})


A = "Copper windings carry the stator current through laminated slots in the housing."
B = "Aluminium rotors cost less to cast but dissipate more heat under sustained overload."
C = "Bearing wear rises sharply when lubricant viscosity falls below the rated range."
E = "Cooling fins along the frame shed heat into the surrounding air by natural convection."


def inv(a=f"{A} {B} {C}", other=E, name="Construction"):
    return {"s1.0": {"id": "s1.0", "page": 2, "section": name, "chapter": name, "blocks": {"1.1": a}},
            "s2.0": {"id": "s2.0", "page": 3, "section": "Cooling", "chapter": "Cooling", "blocks": {"2.1": other}}}


def found(view, category="technical error", message="The stated relationship is reversed.", proof=B, key="1.1"):
    section = next(s for s in view.values() if key in s["blocks"])
    return review._finding(section, key, category, "major", message, proof)


def passing(view):
    return {sid: dict(verdict="pass", claims=[], findings=[]) for sid in view}


def held(ledger, view):
    out, _ = ledger.apply(view, passing(view), [])
    return [f for r in out.values() for f in r["findings"]]


# ------------------------------------------------------------------ persistence

CATEGORIES = [
    ("technical error", "The stated relationship is reversed."),
    ("unsupported claim", "No evidence supports this assertion."),
    ("misleading evidence", "The sentence treats throughput as availability."),
    ("factual inaccuracy", "The melting point given here is wrong."),
    ("repetition", "This repeats the explanation in 2.1."),
    ("inconsistency", "This contradicts the earlier section."),
    ("missing analysis", "The section omits the central mechanism."),
    ("heading mismatch", "The heading does not describe the paragraph."),
    ("incoherent paragraph", "dangling: the referent is unclear."),
    ("novel reviewer label", "Something substantive is off."),
]


@pytest.mark.parametrize("category,message", CATEGORIES)
def test_any_finding_survives_repeated_lenient_reviews(category, message):
    view, ledger = inv(), fl.Ledger("b")
    ledger.reconcile(view, {"review": [found(view, category, message)]})
    for _ in range(3):
        assert [f["message"] for f in held(ledger, view)] == [message]


@pytest.mark.parametrize("edit", [
    lambda t: t.replace(B, B.upper()),
    lambda t: t.replace(B, B.replace(" ", "  ")),
    lambda t: t.replace(B, B.replace("cast but", "cast, but")),
    lambda t: t.replace(C, "Shaft seals keep dust away from the inner race of each bearing."),
    lambda t: f"{C} {B} {A}",
    lambda t: t + " End shields hold the bearings concentric with the bore.",
])
def test_cosmetic_or_neighbouring_edits_do_not_clear_a_finding(edit):
    view, ledger = inv(), fl.Ledger("b")
    ledger.reconcile(view, {"review": [found(view)]})
    assert held(ledger, inv(edit(view["s1.0"]["blocks"]["1.1"])))


def test_finding_follows_moved_text():
    view, ledger = inv(), fl.Ledger("b")
    ledger.reconcile(view, {"review": [found(view)]})
    moved = inv(f"{A} {C}", f"{E} {B}")
    assert [f["block"] for f in held(ledger, moved)] == ["2.1"]


def test_changed_statement_resolves_with_a_reason():
    view, ledger = inv(), fl.Ledger("b")
    ledger.reconcile(view, {"review": [found(view)]})
    assert not held(ledger, inv(f"{A} Rotor cages are cast from an aluminium alloy in one piece. {C}"))
    assert ledger.summary()["resolved"] == {"content changed": 1}


def test_relational_finding_closes_only_when_related_content_changes():
    view, ledger = inv(), fl.Ledger("b")
    view["s3.0"] = {"id": "s3.0", "page": 4, "section": "Use", "chapter": "Use", "blocks": {"3.1": "Pumps run daily."}}
    ledger.reconcile(view, {"review": [found(view, "repetition", "This repeats 2.1.")]})
    other = copy.deepcopy(view)
    other["s3.0"]["blocks"]["3.1"] = "Fans run nightly."
    assert held(ledger, other) and not ledger.needs_review(other, "s1.0")
    other["s2.0"]["blocks"]["2.1"] = "A shaft-mounted fan forces air over the frame."
    assert ledger.needs_review(other, "s1.0")
    assert not held(ledger, other)
    assert ledger.summary()["resolved"] == {"related content changed": 1}


def test_whole_block_and_structured_findings_persist():
    table = {"title": "Losses", "rows": [["Part", "Loss"], ["Stator", "High"], ["Rotor", "Low"]]}
    view = inv()
    view["s1.0"]["blocks"]["1.2"] = table
    ledger = fl.Ledger("b")
    ledger.reconcile(view, {"review": [found(view, proof="Stator | High", key="1.2"),
                                       found(view, proof="general concern")]})
    assert len(held(ledger, copy.deepcopy(view))) == 2


SOURCE = {"1": dict(title="Rotors", url="https://doi.org/10.1/x", passage="Cast aluminium rotors are cheaper "
                    "to produce than copper rotors but run hotter under overload.", evidenceScope="abstract only")}
CITED = "Aluminium rotors cost less to cast but run hotter under overload [1]."


def judged(ok):
    return {entailment._source_id(SOURCE["1"]): {entailment._key(CITED): dict(
        ok=ok, quote=SOURCE["1"]["passage"] if ok else "", reason="")}}


@pytest.mark.parametrize("ok,category,cleared", [
    (True, "unsupported claim", True), (False, "unsupported claim", False), (True, "technical error", False)])
def test_only_independent_support_clears_unchanged_text(ok, category, cleared):
    view, ledger = inv(f"{A} {CITED}"), fl.Ledger("b", SOURCE)
    with entailment.scope(ON) as state:
        state.update(judged(ok))
        ledger.reconcile(view, {"review": [found(view, category, "The source does not establish this.", CITED)]})
        assert bool(held(ledger, view)) is not cleared
    if cleared:
        assert ledger.summary()["evidence"][0]["proof"].startswith("[1] Cast aluminium")


def test_ledger_survives_restart_and_is_bound_to_its_basis():
    view = inv()
    with job() as saved:
        fl.Ledger("b", job=saved).reconcile(view, {"review": [found(view)]})
        assert held(fl.Ledger("b", job=saved), view)
        assert not held(fl.Ledger("other", job=saved), view)


def test_settled_text_is_not_reopened_but_conflicts_still_count():
    view, ledger = inv(), fl.Ledger("b")
    ledger.reconcile(view, {"review": []})
    late = found(view)
    _, aside = ledger.reconcile(view, {"review": [late]})
    assert id(late) in aside and not ledger.open_entries()
    clash = found(view, "inconsistency", "This contradicts 2.1.")
    _, aside = ledger.reconcile(view, {"review": [clash]})
    assert not aside and ledger.open_entries()


class Fickle(bench.Model):
    """Raises one finding on the first reading only and never repairs that paragraph."""

    def __init__(self, plan, key, others=(), category="scope violation"):
        super().__init__(plan, others)
        self.key, self.category, self.raised = key, category, False

    def __call__(self, prompt, payload):
        out = super().__call__(prompt, payload)
        if bench.stage(prompt) == "review" and not self.raised:
            for sid, section in payload["sections"].items():
                if self.key in section["blocks"]:
                    self.raised = True
                    out["reviews"][sid].update(verdict="fail", findings=[dict(
                        block=self.key, severity="major", category=self.category,
                        evidence=pr.sentences(section["blocks"][self.key])[-1],
                        message="The sentence equates throughput with service availability.")])
        return out


def test_enforce_never_passes_a_forgotten_finding(draft):
    plan, d, keys = draft
    model = Fickle(plan, keys[0], others=keys[4:5])
    with job() as saved:
        with pytest.raises(review.RecoverableAcademicError, match="throughput"):
            enforce(plan, d, Transport(model))
        resumed = review.review_input(plan, saved)
        with pytest.raises(review.RecoverableAcademicError, match="throughput"):
            enforce(resumed, d, Transport(model))


# ------------------------------------------------------------------ fewer reviews

def test_repair_rereads_only_changed_sections(draft):
    plan, d, keys = draft
    transport = Transport(bench.Model(plan, keys[:1]))
    with job():
        _, result = enforce(plan, d, transport)
    total = len(review.sections(plan, d["kind"]))
    assert result["status"] == "passed" and result["reviewedSections"] == total
    assert transport.reviewed()[total:] == ["s1.0"]
    assert result["findingLedger"]["resolved"] == {"content changed": 1}


def test_summary_is_reread_when_it_rests_on_removed_material():
    body = "The measured leakage current of the prototype reached 47 mA at full load."
    before = inv(f"{A} {body}", "Leakage current reached 47 mA, so insulation needs redesign.")
    before["s2.0"]["section"] = "Conclusion"
    after = copy.deepcopy(before)
    after["s1.0"]["blocks"]["1.1"] = f"{A} {C}"
    assert fl.dependents(before, after, {"s2.0"}) == {"s2.0"}
    after["s1.0"]["blocks"]["1.1"] = f"{A} {body} {C}"
    assert not fl.dependents(before, after, {"s2.0"})
    unrelated = inv(f"{A} {B}", "Thermal design governs motor lifetime in enclosed cabinets.")
    changed = inv(f"{A} {C}", unrelated["s2.0"]["blocks"]["2.1"])
    assert not fl.dependents(unrelated, changed, {"s2.0"})


def test_unchanged_sections_reuse_their_review_in_a_new_run(draft):
    plan, d, keys = draft
    with job():
        enforce(plan, d, Transport(bench.Model(plan, ())))
        edited = copy.deepcopy(plan)
        group, i = review._locate(edited, keys[0])
        group[i] = ["p", group[i][1] + " " + bench.sentence(9000)]
        again = Transport(bench.Model(edited, ()))
        enforce(edited, d, again)
    assert "s1.0" in again.reviewed() and "s2.0" not in again.reviewed()


def test_reread_after_related_change_is_not_served_from_cache(draft):
    plan, d, keys = draft
    contract = evidence.trusted(plan["evidenceContract"])
    view = review.sections(plan, d["kind"])
    with job() as saved, entailment.scope(contract), reliability.scope(contract):
        asyncio.run(review.review_sections(plan, d, Transport(bench.Model(plan, ()))))
        key = next(iter(view["s2.0"]["blocks"]))
        fl.Ledger("b", job=saved).reconcile(view, {"review": [found(
            view, "inconsistency", f"This contradicts {keys[0]}.", "general concern", key)]})
        edited = copy.deepcopy(plan)
        group, i = review._locate(edited, keys[0])
        group[i] = ["p", group[i][1] + " " + bench.sentence(9000)]
        again = Transport(bench.Model(edited, ()))
        asyncio.run(review.review_sections(edited, d, again, {"s2.0"}))
    assert again.reviewed() == ["s2.0"]


def test_inexact_quote_costs_no_retry(draft):
    plan, d, _ = draft
    model = bench.Model(plan, ())

    def loose(prompt, payload):
        out = model(prompt, payload)
        if bench.stage(prompt) == "entailment":
            for r in out["results"]:
                r.update(supported=False, evidence=[], reason="Not stated.")
        if bench.stage(prompt) == "review":
            for r in out["reviews"].values():
                for c in r["claims"]:
                    if c.get("citation"):
                        c["quote"] = "An invented quotation ... that appears nowhere."
        return out

    transport = Transport(loose)
    contract = evidence.trusted(plan["evidenceContract"])
    with entailment.scope(contract), reliability.scope(contract):
        out = asyncio.run(review.review_sections(plan, d, transport))
    assert len(transport.reviewed()) == len(out)
    assert all(not c["supported"] for r in out.values() for c in r["claims"] if c.get("citation"))


def test_passed_repair_shares_its_coherence_verdict():
    text = "Copper windings carry stator current through laminated slots. Varnish insulates each turn."
    extra = {"title": "Motors"}
    assert pr._shareable("Construction", text, extra)
    assert not pr._shareable("Advantages", text, extra)
    assert not pr._shareable("Construction", "These windings carry current.", extra)
    assert not pr._shareable("Construction", "The analysis shows that heat rises in windings.",
                             dict(extra, verifiedResults=[1], variedCases=False))


def test_capped_runs_overlap_until_the_budget_is_near(monkeypatch):
    monkeypatch.setenv("SRIT_MAX_PROVIDER_CALLS", "50")
    monkeypatch.setattr(providers, "BUDGET", providers.ProviderBudget())
    flying = peak = 0

    async def call(prompt, payload):
        nonlocal flying, peak
        flying += 1
        peak = max(peak, flying)
        await asyncio.sleep(0.01)
        flying -= 1
        return {}

    async def burst(limited):
        await review_speed.together([lambda: limited("p", {}) for _ in range(6)])

    with reliability.scope(ON), review_speed.scope(call) as limited:
        assert review_speed.parallel()
        asyncio.run(burst(limited))
        assert 1 < peak <= review_speed.DEFAULT_CONCURRENCY
        peak = 0
        providers.BUDGET.calls = 45
        asyncio.run(burst(limited))
        assert peak == 1
    monkeypatch.setenv("SRIT_MAX_PROVIDER_TOKENS", "1000")
    providers.BUDGET.reset()
    with reliability.scope(ON), review_speed.scope(call):
        assert not review_speed.parallel()


# ------------------------------------------------------------------ budget

def snapshot(**stages):
    rows = {k.replace("_", "-"): {"wallSeconds": s, "calls": {"byStatus": {"ok": c}}} for k, (c, s) in stages.items()}
    return {"wallSeconds": sum(s for _, s in stages.values()),
            "calls": {"byStatus": {"ok": sum(c for c, _ in stages.values())}}, "stages": rows}


def test_budget_reports_each_stage_and_scales():
    report = stage_budget.assess(snapshot(review=(30, 10), planning=(1, 200), writing=(2, 5)))
    assert report["over"] == ["planning", "review"] and not report["within"]
    assert report["stages"]["review"]["over"] == ["calls"]
    assert stage_budget.assess(snapshot(review=(1, 5)))["within"]
    assert stage_budget.limits(18)["review"]["calls"] == 2 * stage_budget.limits(9)["review"]["calls"]
    assert stage_budget.limits(18)["planning"] == stage_budget.limits(9)["planning"]


def test_every_model_stage_has_a_budget():
    from portal import model_tiers

    assert {s for s, _, _ in model_tiers._STAGES} <= set(stage_budget.BUDGET)


def test_spent_budget_ends_model_repairs_without_passing(draft, monkeypatch):
    plan, d, keys = draft
    monkeypatch.setenv("SRIT_REVIEW_CALL_BUDGET", "1")
    model = Fickle(plan, keys[0], others=keys[4:5])
    transport = Transport(model)
    with job() as saved:
        job_metrics.start()
        try:
            job_metrics.record_call(200, stage="review")
            with pytest.raises(review.RecoverableAcademicError):
                enforce(plan, d, transport)
        finally:
            job_metrics.stop()
        history = saved.get(review.PENDING_REVIEW)["history"]
    assert history[-1].get("budgetSpent") and len(history) == 2


# ------------------------------------------------------------------ bibliography

WORK = dict(title="Thermal management of induction motors in enclosed industrial drives",
            authors=["Asha Rao"], year=2020, doi="10.1109/tie.2020.123456", url="https://doi.org/10.1109/tie.2020.123456")


@pytest.mark.parametrize("twin", [
    dict(WORK),
    dict(title="Another rendering", url="http://dx.doi.org/10.1109/TIE.2020.123456"),
    dict(title="x y", doi="doi:10.1109/TIE.2020.123456."),
    dict(WORK, doi="", url="https://mirror.example/paper/9", title=WORK["title"].upper()),
    dict(WORK, doi="", url="https://mirror.example/paper/9", title="Thermal Management of Induction Motors in Enclosed Industrial Drive"),
    dict(WORK, doi="10.48550/arxiv.2001.00001", url="", year=2019, authors=["A. Rao"]),
    dict(WORK, doi="", url="https://repo.example/1", title=WORK["title"] + ": a review"),
])
def test_duplicate_works_are_recognised(twin):
    assert bibliography.duplicates([WORK, twin]) == {1: 0}


@pytest.mark.parametrize("a,b", [
    (dict(url="https://arxiv.org/abs/2101.00001v1"), dict(url="https://arxiv.org/pdf/2101.00001v3.pdf")),
    (dict(url="https://www.example.org/guide/?utm_source=x"), dict(url="http://example.org/guide")),
    (dict(doi="10.20944/preprints202602.1689.v1"), dict(doi="10.20944/preprints202602.1689.v2")),
])
def test_address_variants_are_one_work(a, b):
    assert bibliography.same_work(a, b)


@pytest.mark.parametrize("a,b", [
    (WORK, dict(WORK, doi="10.1109/tie.2021.9", url="", title="Thermal management of permanent magnet motors for traction")),
    (dict(title="Fatigue of welded steel bridge girders part 1", authors=["Lee"]),
     dict(title="Fatigue of welded steel bridge girders part 2", authors=["Lee"])),
    (dict(title="Introduction", authors=["Rao"]), dict(title="Introduction", authors=["Smith"])),
])
def test_distinct_works_stay(a, b):
    assert not bibliography.duplicates([a, b])


def research(n=4):
    entries = [dict(citation=i, title=f"Distinct study number {i} on subject {bench.word(i)}", authors=[f"Author{i}"],
                    year=2020, doi=f"10.1000/w{i}", url=f"https://doi.org/10.1000/w{i}", passage="Text.",
                    evidenceScope="abstract only") for i in range(1, n + 1)]
    entries.append(dict(entries[0], citation=n + 1))
    return dict(entries=entries, sources=[(e["title"], e["url"]) for e in entries])


@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("rejected", [[], [1]])
def test_merge_moves_citations_to_the_kept_record(kind, rejected):
    plan = dict(sections=[dict(sources=[1, 5, 2]), dict(sources=[5])], rejectedSources=rejected,
                sourceUse=[dict(citation=1, relevant=not rejected), dict(citation=5, relevant=True, quote="q")])
    out, merged = bibliography.merge(research(), plan, kind, "https://doi.org/10.1000/w1")
    assert [e["citation"] for e in out["entries"]] == [1, 2, 3, 4]
    assert [s["sources"] for s in merged["sections"]] == [[1, 2], [1]]
    assert [(u["citation"], u["relevant"]) for u in merged["sourceUse"]] == [(1, True)]


def test_printed_check_agrees_with_the_check_before_writing():
    works = [dict(title="Fatigue of welded steel bridge girders", url="https://a.example/1", authors=[], year=2020),
             dict(title="Fatigue of welded steel bridge girders", url="https://b.example/2", authors=["Lee"], year=2020)]
    refs = [("Rao (2020). Fatigue of welded steel bridge girders.", w["url"]) for w in works]
    assert bibliography.printed(refs, {str(i): w for i, w in enumerate(works, 1)}) == {2: 1}
    assert bibliography.duplicates(works) == {1: 0}
    assert not bibliography.same_work(dict(url="https://a.example/book#ch1"), dict(url="https://a.example/book#ch2"))


def test_printed_duplicates_block_review_without_model_calls(monkeypatch):
    monkeypatch.setattr(review, "validate_content", lambda p, d: p)
    plan, d = bench.fixture(11)
    plan = marked(plan)
    plan["refs"] = plan["refs"] + [plan["refs"][0]]
    transport = Transport(bench.Model(plan, ()))
    with pytest.raises(review.RecoverableAcademicError, match="twice") as caught:
        enforce(plan, d, transport)
    assert caught.value.unrepairable and not transport.seen


# ------------------------------------------------------------------ sections

def body(*blocks, name="2. Thermal behaviour"):
    return {"title": "Induction motors", "abstract": [], "body": [[name, "", [list(b) for b in blocks]]]}


def issues(plan, kind):
    return si.findings(plan, review.sections(plan, kind), (), kind)


FULL = f"{A} {B} {C} {E}"


@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("text", [
    "Heat matters in motors.",
    "Figure 2 shows the structure named in its caption.",
    f"{FULL} [insert citation here]",
    f"{FULL} Lorem ipsum dolor sit amet.",
    f"{FULL} The main losses arise from the",
    f"{FULL} Further losses include copper, iron...",
    f"{FULL} The principal loss mechanisms are as follows:",
    f"This regulation keeps temperatures predictable across the duty cycle. {FULL}",
    f"However, rotor cages heat unevenly during starting. {FULL}",
    f"This ensures stable operation over long shifts. {FULL}",
])
def test_incomplete_or_incoherent_sections_are_flagged(kind, text):
    assert issues(body(("p", text)), kind)


@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("text", [
    FULL, f"This report examines losses in squirrel-cage machines. {FULL}",
    f"These motors drive most industrial pumps. {FULL}",
    f"{FULL} The volume of coolant to be added depends on the task to be completed.", f"{FULL} Figure 1 shows the structure named in its caption.",
])
def test_complete_sections_pass(kind, text):
    assert not issues(body(("p", text)), kind)


def test_short_lead_in_to_a_table_is_allowed():
    plan = body(("p", "Measured losses are listed below:"), ("table", [["a", "b"], ["c", "d"]], [1, 1], "T"))
    assert not issues(plan, "caseStudy")


def test_deletion_may_not_hollow_out_a_section():
    plan = body(("h", "2.1 Losses"), ("p", f"{A} {B} {C}"), ("h", "2.2 Other"), ("p", FULL))
    assert si.keeps_enough(plan, "1.1", f"{A} {B} {C}")
    assert not si.keeps_enough(plan, "1.1", A)


def test_policy_is_adopted_only_by_eligible_drafts():
    plan, _ = bench.fixture(10)
    assert not reliability.for_plan(plan)
    assert reliability.for_plan(reliability.adopt(plan))
    old = {"evidenceContract": evidence.seal({"academicVersion": 15})}
    assert not reliability.for_plan(reliability.adopt(old))
