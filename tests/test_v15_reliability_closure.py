"""Interactions between verification rules, checkpoint repair, recurring defects and the call budget."""

import asyncio
import copy

import pytest

from portal import routes_assignments as routes
from portal.pdf_engine import (
    analysis_chain, assertion_repair, checkpoints, content_recovery, display_consistency, entailment, evidence,
    independent_review as review, layout_recovery, paragraph_repair as pr, planner, recovery_budget,
    recurrence, review_speed, semantic_v9, verified_analysis as va,
)
from portal.pdf_engine.academic_plan import RecoverableAcademicError as Incomplete
from portal.pdf_engine.performance_recovery import recover_generated_performance
from portal.reliability import ReliabilityError
from scripts import bench_critical_path as bench
from tests.test_report_reliability import wait_job
from tests.test_v15_critical_path import Transport, clean_env, enforce, report  # noqa: F401
from tests.test_v15_grounded_repair import job
from tests.test_v15_live_findings import SPEC
from tests.test_v15_recovery_budget import ai_draft, failing_planner
from tests.test_v15_recovery_engine import academic, drive, history, outage, run, store  # noqa: F401

ASSUMED = "The illustrative workload keeps a steady arrival pattern across every lookup in the model."
MODEL = dict(SPEC, assumptions=ASSUMED)
ANALYSIS = analysis_chain.solve(MODEL)
D = dict(kind="caseStudy", input="Caching in web applications", notes="", source="ai")
FILLER = "Caches keep recently used responses close to the application so that repeated requests avoid the backend."


def contract(**extra):
    return dict(dict(academicVersion=15, topic=D["input"], kind=D["kind"], disciplines=["quantitative"],
                     analysisSpec=MODEL, researchLedger=[], coherence=pr.VERSION), **extra)


def table(analysis=ANALYSIS):
    return ("table", copy.deepcopy(analysis["table"]["rows"]), [0.4, 0.4, 0.2], analysis["table"]["title"])


def draft(analysis=ANALYSIS, spec=MODEL, before=FILLER, **extra):
    return dict(title="Caching in web applications", abstract=[], refs=[], numericEvidence=[],
                academicPlan=dict(analysis=copy.deepcopy(analysis)),
                evidenceContract=evidence.seal(contract(analysisSpec=spec, **extra)),
                body=[("Introduction", "", [("p", before)]),
                      ("Method", "", [("p", p) for p in analysis["paragraphs"]] + [table(analysis)]),
                      ("Conclusion", "", [("p", "The worked model shows how hit rate shapes latency.")])])


def method(plan):
    return plan["body"][1][2]


def texts(plan):
    return [b[1] for _, _, blocks in plan["body"] for b in blocks if b[0] == "p"]


def blocking(plan, analysis=ANALYSIS):
    return review._blocking(review.deterministic(plan, D, {}, analysis))


def intact(plan, analysis=ANALYSIS):
    assert not va.missing(plan, analysis, D["kind"])
    assert not [f for f in blocking(plan, analysis) if f["message"] == va.MISSING]


# ------------------------------------------------------------------ rule interactions

@pytest.mark.parametrize("kind", ["caseStudy", "mini", "seminar"])
def test_every_gate_recognises_the_same_verified_text(kind):
    plan = draft(kind=kind)
    for i, p in enumerate(ANALYSIS["paragraphs"]):
        method(plan)[i] = ("p", display_consistency.display_notation(planner.clean_soft(p, p, kind=kind)))
    n = len(ANALYSIS["paragraphs"])
    assert planner._protected_analysis_indices(plan, method(plan)) == set(range(n))
    assert {f"2.{i}" for i in range(n + 1)} == review.protected_blocks(plan, ANALYSIS, kind)
    assert not va.missing(plan, ANALYSIS, kind)
    token = evidence.active.set(evidence.trusted(plan["evidenceContract"]))
    try:
        assert not semantic_v9.performance_claim_issues(plan)
    finally:
        evidence.active.reset(token)


def test_repetition_cleanup_drops_the_copy_outside_the_analysis():
    plan = draft(before=f"{FILLER} {ASSUMED}")
    found = [f for f in blocking(plan) if f["category"] == "repetition"]
    assert [f["block"] for f in found] == ["1.0"]
    assert content_recovery.drop_exact_repeats(plan)
    assert texts(plan)[0] == FILLER
    intact(plan)
    assert not [f for f in blocking(plan) if f["category"] == "repetition"]


def test_layout_duplicate_repair_drops_the_copy_outside_the_analysis():
    plan = draft(before=f"{FILLER} {ASSUMED}")
    assert layout_recovery.drop_later_duplicate(plan, "caseStudy", 9, 2, 3, ASSUMED)
    assert texts(plan)[0] == FILLER
    intact(plan)


def test_display_normalisation_keeps_verified_text():
    spec = dict(SPEC, assumptions="The values in the table above are illustrative.")
    analysis = analysis_chain.solve(spec)
    plan = draft(analysis, spec, before="The table above lists the results of the worked model.")
    display_consistency.normalize_generated_display(plan)
    assert "below" in texts(plan)[0]
    intact(plan, analysis)


@pytest.mark.parametrize("wording", ["Figures 1 and 2 show the flow.", "Figures 1–2 show the flow.",
                                     "Figure 1 and Figure 2 show the flow."])
def test_grouped_figure_references_satisfy_the_figure_rule(wording):
    plan = draft(before=wording)
    plan["body"][0][2].append(("fig", "flow", "Request flow.", ["Client", "Cache"]))
    method(plan).insert(1, ("fig", "flow", "Lookup flow.", ["Lookup", "Backend"]))
    assert not content_recovery.missing_figure_references(plan)
    assert not content_recovery.ensure_figure_references(plan)
    intact(plan)


def test_figure_gap_is_anchored_where_a_repair_can_act():
    plan = draft()
    method(plan).insert(0, ("p", FILLER))
    method(plan).insert(0, method(plan).pop(1))
    method(plan).append(("fig", "flow", "Lookup flow.", ["Lookup", "Backend"]))
    fixed = review.protected_blocks(plan, ANALYSIS)
    gap = [f for f in blocking(plan) if f["category"] == "figure reference"]
    assert gap and gap[0]["block"] == "2.1" and gap[0]["block"] not in fixed
    assert review.repair_local_defects(plan, gap, fixed, "caseStudy")
    intact(plan)


def test_citation_attachment_leaves_analysis_quantities_alone(monkeypatch):
    monkeypatch.setattr(pr, "_source_of_figure", lambda *a: "1")
    ledger = [dict(citation=1, title="Caching", url="https://doi.org/10.1234/c", passage="Backend misses take 0.05 s.")]
    plan = draft(before="A backend miss takes 0.05 s in this model. Another system took 0.9 s.",
                 researchLedger=ledger)
    pr.cite_restated_figures(plan, evidence.trusted(plan["evidenceContract"]))
    assert texts(plan)[0] == "A backend miss takes 0.05 s in this model. Another system took 0.9 s [1]."
    intact(plan)


def test_code_echo_and_dependent_repairs_keep_verified_text():
    plan = draft()
    code = assertion_repair.synthesized_example(ANALYSIS)
    assert code
    method(plan).append(("code", code))
    content_recovery.prepare_generated_plan(plan, D)
    review._replace_report_dependents(plan, [("0.05", "0.06")], review.protected_blocks(plan, ANALYSIS))
    intact(plan)


def test_performance_recovery_under_benefits_adds_no_off_role_test():
    claim = "The query latency was 0.7 s."
    plan = dict(abstract=[], refs=[], body=[("Results", "", [("h", "7.2 Benefits"), ("p", f"{FILLER} {claim}")])])
    assert recover_generated_performance(plan, "")
    assert texts(plan) == [FILLER]


@pytest.mark.parametrize("assumptions, expected", [
    ("The measured response time was 0.4 s.", "illustrative or assumed"),
    ("The inputs follow the study in [1].", "citation markers"),
])
def test_unrepairable_analysis_text_is_rejected_while_planning(assumptions, expected):
    assert va.preflight(MODEL, D) == ""
    assert expected in va.preflight(dict(SPEC, assumptions=assumptions), D)


# ------------------------------------------------------------------ checkpoint repair

def damage(plan, how):
    blocks = method(plan)
    if how == "removed":
        del blocks[0]
    elif how == "altered":
        blocks[0] = ("p", blocks[0][1].replace("0.002", "0.003"))
    elif how == "appended":
        blocks[1] = ("p", blocks[1][1] + " Figure 1 shows the structure named in its caption.")
    elif how == "table":
        blocks[-1][1][1][2] = "9 s"
    return plan


@pytest.mark.parametrize("how", ["removed", "altered", "appended", "table"])
def test_damaged_checkpoint_is_restored_from_the_signed_analysis(how):
    plan = damage(draft(), how)
    plan["academicPlan"]["analysis"]["paragraphs"] = ["Invented analysis."]
    with job() as saved:
        saved.put("validated_plan", plan)
        saved.put(review.PENDING_REVIEW, dict(plan=copy.deepcopy(plan), findings=[], failedRuns=2,
                                              history=[dict(attempt=0, findings=[])]))
        routes._restore_saved_analysis(saved, plan, D)
        pending = saved.get(review.PENDING_REVIEW)
        assert pending["failedRuns"] == 0 and pending["history"] == [] and pending["layoutPending"]
        for restored in (saved.get("validated_plan"), pending["plan"]):
            intact(restored)
            assert "Invented analysis." not in texts(restored)
            assert [b[1] for b in method(restored) if b[0] == "p"][:1] == ANALYSIS["paragraphs"][:1]
            if how == "appended":
                assert "Figure 1 shows the structure named in its caption." in texts(restored)


def test_unsigned_or_foreign_evidence_restores_nothing():
    plan = damage(draft(), "removed")
    forged = copy.deepcopy(plan)
    forged["evidenceContract"]["analysisSpec"] = SPEC
    before = copy.deepcopy(forged)
    assert review.restore_saved_analysis(forged, D) == 0 and forged == before
    assert review.restore_saved_analysis(plan, dict(D, input="Another topic")) == 0
    unsigned = damage(draft(), "removed")
    del unsigned["evidenceContract"]
    assert review.restore_saved_analysis(unsigned, D) == 0 and va.missing(unsigned, ANALYSIS)


def hopeless():
    plan = draft()
    method(plan)[:] = [("p", "Nothing of the worked model remains on this page.")]
    return plan


def test_unrecoverable_checkpoint_spends_no_model_call():
    with pytest.raises(va.Unrecoverable):
        review.restore_saved_analysis(hopeless(), D)
    calls = []

    async def call(prompt, payload):
        calls.append(prompt)
        return {}
    with pytest.raises(Incomplete, match="multi-step analysis") as caught:
        enforce(hopeless(), D, call)
    assert not calls and caught.value.unrepairable


def stuck(message="The saved report cannot be repaired."):
    error = Incomplete(message)
    error.defects, error.unrepairable = ["verified-analysis"], True
    return error


def test_unrecoverable_work_is_rebuilt_once_then_offers_one_fresh_start(client, monkeypatch):
    base = ai_draft(client)
    calls = failing_planner(monkeypatch, lambda n: stuck())
    started = client.post(base + "/render-pdf/start", json={}).json()
    error = wait_job(client, base, started["jobId"])["error"]
    assert error["code"] == "RECOVERY_EXHAUSTED" and error["freshStart"] and error["resumable"] is False
    assert len(calls) == 2
    assert client.get(base + "/render-pdf/jobs").json()["freshStart"] is True
    for body in ({}, {"force": True}):
        assert client.post(base + "/render-pdf", json=body).json()["error"]["code"] == "RECOVERY_EXHAUSTED"
    assert len(calls) == 2
    assert client.post(base + "/render-pdf", json={"freshStart": True}).json()["error"]["code"] == "RECOVERY_EXHAUSTED"
    assert len(calls) == 4
    assert "freshStart" not in client.get(base + "/render-pdf/jobs").json()
    client.post(base + "/render-pdf", json={"freshStart": True})
    assert len(calls) == 4


def test_fresh_start_cannot_reset_an_ordinary_exhausted_budget(store):
    budget = recovery_budget.Budget("o", "d", D)
    for _ in range(recovery_budget.MAX_UNCHANGED):
        budget.record("A", "same")
    assert budget.exhausted() and not budget.take_fresh_start()


# ------------------------------------------------------------------ recurrence

def finding(message, block="2.1", category="incoherent paragraph", section="3. Method", proof=""):
    return dict(message=message, block=block, category=category, section=section, evidence=proof,
                severity="major", sectionId="s2.0", page=3)


def test_reworded_and_renumbered_findings_are_one_defect():
    a = finding("This sentence repeats the cache eviction argument from 1.0.")
    b = finding("Redundant restatement of the cache eviction argument (see 1.4).", "2.3", "repetition", "4. Method")
    assert recurrence.same(a, b)
    assert not recurrence.same(a, dict(b, section="Background"))
    assert not recurrence.same(a, finding("The formula is wrong.", category="technical error"))
    assert recurrence.key(finding(va.MISSING, category="missing analysis")) == recurrence.key(
        finding(va.MISSING, "7.0", "missing analysis", "Scope"))


def test_reworded_failure_has_one_budget_signature():
    one, two = Incomplete("Page 3: repeats 1.2."), Incomplete("Page 4: redundant.")
    one.defects = two.defects = ["repetition@method"]
    assert recovery_budget.signature("C", academic("x", one)) == recovery_budget.signature("C", academic("y", two))


def test_futile_passes_stop_even_when_the_text_changes(store, monkeypatch):
    budget = recovery_budget.Budget("o", "d", D)

    def steps(n, saved):
        saved.put("validated_plan", {"body": [f"text {n}"]})
        cause = Incomplete(f"Wording {n}")
        cause.defects = ["repetition@method"]
        raise academic("x", cause)
    calls = drive(monkeypatch, steps)
    with pytest.raises(ReliabilityError):
        run(budget)
    assert len(calls) == 2 and history(budget) == 2


def test_recurring_defect_changes_the_remedy(report, monkeypatch):
    plan, d, keys = report
    monkeypatch.setattr(review, "_leaves_gap", lambda *a: True)
    transport = Transport(bench.Model(plan, keys[:1], stubborn=keys[:1]))
    with job():
        _, result = enforce(plan, d, transport, max_repairs=3)
    assert result["status"] == "passed" and result["history"][1]["recurring"]
    first, second = (p["paragraphs"][keys[0]] for p in transport.of("rewrite"))
    assert "recurringDefect" not in first and second["strategy"] == "rebuild"


def test_recurring_rewrite_rebuilds_with_fewer_attempts(report):
    plan, d, keys = report
    transport = Transport(bench.Model(plan, keys[:1], mode="empty"))
    _, sources, _ = review.source_evidence(plan, d)
    targets = {keys[0]: [finding("The section omits the central mechanism.", keys[0], "missing analysis")]}
    with entailment.scope(evidence.trusted(plan["evidenceContract"])):
        asyncio.run(pr.rewrite(plan, d, transport, targets, sources, None, set(), [],
                               review.sections(plan, d["kind"]), recurring=set(targets)))
    asked = transport.of("rewrite")
    assert len(asked) == 2 and asked[0]["paragraphs"][keys[0]]["strategy"] == "rebuild"


# ------------------------------------------------------------------ call budget

def test_final_cleanup_reviews_only_changed_and_dependent_sections(report):
    plan, d, keys = report
    transport = Transport(bench.Model(plan, keys[:1]))
    with job():
        _, result = enforce(plan, d, transport, max_repairs=0)
    inventory = review.sections(plan, d["kind"])
    assert result["status"] == "passed" and set(result["sections"]) == set(inventory)
    assert set(transport.reviewed()[len(inventory):]) == {"s1.0"} | review._summary_ids(inventory)


def test_open_defect_follows_a_block_that_moved(report, monkeypatch):
    plan, d, keys = report
    first, second = keys[:2]
    del plan["body"][0][2][3]
    prose = review._prose(plan)
    gone = finding("Unsupported.", first, "technical error", proof=prose[first])
    kept = finding("The section omits a mechanism.", second, "missing analysis", proof=prose[second])
    asked = []

    async def substance(candidate, d_, call, protected, analysis, only=None):
        asked.append(only)
        return [gone, kept] if only is None else []

    def clear(candidate, rows, sources, protected):
        if any(f["message"] == "Unsupported." for f in rows):
            del candidate["body"][0][2][1]
            return True, [prose[first]]
        return False, []
    monkeypatch.setattr(pr, "substance_findings", substance)
    monkeypatch.setattr(review, "clear_removable_defects", clear)
    with job(), pytest.raises(Incomplete, match="omits a mechanism") as caught:
        enforce(plan, d, Transport(bench.Model(plan, ())), max_repairs=0)
    assert asked[1] == set() and caught.value.defects


def test_short_tail_joins_the_other_batches():
    items = {str(i): "x" * 100 for i in range(26)}
    assert [len(b) for b in review.verdict_batches(list(items), items, 12, 6500)] == [12, 12, 2]
    merged = review.verdict_batches(list(items), items, 12, 6500, slack=True)
    assert len(merged) == 2 and [i for b in merged for i in b] == list(items)
    many = {str(i): "x" * 100 for i in range(20)}
    assert len(review.verdict_batches(list(many), many, 12, 6500, slack=True)) == 2


@pytest.mark.parametrize("text, reused", [
    ("Cache servers hold popular responses in memory, which lowers backend load during busy afternoon periods.", True),
    ("These servers hold popular responses in memory, which lowers backend load during busy afternoon periods.", False),
])
def test_coherence_verdict_survives_only_for_self_contained_text(text, reused):
    plan = draft(entailment=entailment.VERSION)
    plan["body"][0][2].append(("p", text))
    asked = []

    async def call(prompt, payload):
        asked.extend(s["id"] for s in payload["statements"])
        return {"results": [dict(id=s["id"], correct=True) for s in payload["statements"]]}
    with job(), entailment.scope(evidence.trusted(plan["evidenceContract"])):
        asyncio.run(pr.model_findings(plan, D, call, set(), None))
        asked.clear()
        plan["body"][0][2][0] = ("p", "Web applications answer many repeated requests for identical content every day.")
        asyncio.run(pr.model_findings(plan, D, call, set(), None))
    assert ("1.1" not in asked) is reused


def test_fidelity_judge_sees_the_verified_analysis():
    seen = []

    async def call(prompt, payload):
        seen.extend(s["text"] for s in payload["statements"])
        return {"results": [dict(id=s["id"], correct=True) for s in payload["statements"]]}
    asyncio.run(pr._unfaithful(call, {"1.0": "The model calculates a lower latency."},
                               {"1.0": dict(section="Results", problems=["x"])}, {}, "Caching", ANALYSIS))
    assert ANALYSIS["paragraphs"][1] in seen[0]


# ------------------------------------------------------------------ outages

@pytest.mark.parametrize("code", ["AI_RATE_LIMIT", "AI_BUDGET_EXCEEDED", "AI_UNAVAILABLE", "AI_TIMEOUT"])
def test_outage_in_final_cleanup_keeps_work_and_attempts(report, code):
    plan, d, keys = report
    model = bench.Model(plan, keys[:1])
    rounds = []

    def respond(prompt, payload):
        if bench.stage(prompt) == "review":
            rounds.append(1)
            if len(rounds) > 1 and len(payload["sections"]) < 6:
                raise bench.outage(code)
        return model(prompt, payload)
    with job() as saved:
        saved.put(review.PENDING_REVIEW, dict(plan=plan, findings=[], history=[], failedRuns=1))
        with pytest.raises(ValueError) as caught:
            enforce(plan, d, Transport(respond), max_repairs=0)
        assert review_speed.outage(caught.value)
        held = saved.get(review.PENDING_REVIEW)
        assert held["interrupted"] and held["failedRuns"] == 1 and held["plan"]


@pytest.mark.parametrize("code", ["AI_RATE_LIMIT", "AI_BUDGET_EXCEEDED", "AI_UNAVAILABLE", "AI_KEY_MISSING"])
def test_outage_never_discards_or_budgets_marked_work(store, monkeypatch, code):
    budget = recovery_budget.Budget("o", "d", D)

    def steps(n, saved):
        saved.put("validated_plan", {"body": ["kept"]})
        cause = stuck()
        cause.provider_failure, cause.provider_code = True, code
        raise academic("x", cause)
    drive(monkeypatch, steps)
    with pytest.raises(ReliabilityError):
        run(budget)
    assert history(budget) == 0 and not budget.exhausted()
    with checkpoints.scope(("o", "d", "j"), "k"):
        assert checkpoints.current.get().get("validated_plan") == {"body": ["kept"]}
