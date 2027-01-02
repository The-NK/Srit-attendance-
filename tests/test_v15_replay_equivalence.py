"""Coverage for the points where recorded replay evidence ends.

docs/live-verification-v15/accelerated/preflight-replay-equivalence.json names, for each anchor and each
inconclusive replay row, the scenario or test that covers the same property. These tests add the coverage
that was missing. They are component and reconstructed evidence, never a recorded full-flow pass.
"""

import asyncio
import copy
import json
import re
from pathlib import Path

import pytest

from portal import ai_provider
from portal.pdf_engine import (academic_plan, entailment, independent_review as review, paragraph_repair as pr,
                               recovery_budget, recovery_engine)
from scripts import index_failure_corpus as ic, replay_open_occurrences as ro, replay_scenarios as sc
from scripts.replay_flow import Author
from tests import test_v15_claim_entailment as pinned
from tests import test_v15_code_alignment as aligned
from tests import test_v15_paragraph_repair as para
from tests import test_v15_review_integrity as integ
from tests import test_v15_technical_check as tech
from tests.test_v15_entailment_wording import RUSSIAN
from tests.test_v15_grounded_repair import answer, job
from tests.test_v15_recovery_budget import ai_draft, failing_planner

MAPPING = ic.ACCEL / "preflight-replay-equivalence.json"
OPEN = ("DIVERGED", "NEEDS_JUDGE", "PARTIAL", "UNRESOLVED", "RECOVERED")


def run(coro):
    return asyncio.run(coro)


def source(passage):
    return {"1": dict(title="Source", url="https://doi.org/10.1234/eq1", passage=passage,
                      metadataStatus="verified", evidenceScope="abstract only")}


def judge(claims, sources, refuse=(), at=1):
    """Judge claims in one batch. Returns the verdicts and the batches sent."""
    batches = []

    async def call(prompt, payload):
        batches.append([c["claim"] for c in payload["claims"]])
        return {"results": [dict(id=c["id"], supported=not any(r in c["claim"] for r in refuse), evidence=[at],
                                 reason="Not stated." if any(r in c["claim"] for r in refuse) else "")
                            for c in payload["claims"]]}

    with entailment.scope({"entailment": entailment.VERSION}):
        run(entailment.judge(claims, sources, call))
        return [entailment.verdict(c, sources["1"]) for c in claims], batches


# ------------------------------------------------------------------ limits of the wording guards

ENGLISH = "The limiter drops excess traffic at the gateway before it reaches the backend service."


@pytest.mark.parametrize("stray", ["β", "Δt and μ", "Ж", "データ", "résumé naïve", "α β γ δ"])
def test_stray_non_latin_characters_keep_the_wording_guards(stray):
    passage = f"{ENGLISH} The ratio {stray} is reported."
    assert not entailment._foreign(passage)
    assert entailment.unsupported_addition("The limiter must drop excess traffic [1].", passage) == "must"
    assert entailment.unsupported_attachment(
        "This turbine contributes to dropping excess traffic at the gateway before the backend service [1].", passage) == "turbine"
    for number, claim in pinned.FAILURES:
        assert entailment.unsupported_addition(claim, f"{pinned.PASSAGES[number]} {stray}")


def test_the_supporting_half_of_a_bilingual_passage_decides():
    english = ("The limiter drops excess traffic at the gateway before it reaches the backend service, "
               "and the operators of the platform configure a separate quota for each of the tenants.")
    passage = f"{RUSSIAN} {RUSSIAN} {RUSSIAN} {english}"
    assert entailment._foreign(passage)
    added = "The limiter must drop excess traffic at the gateway [1]."
    moved = "This turbine contributes to dropping excess traffic at the gateway before the backend service [1]."
    # With no judged quote, the English stretch is read.
    assert entailment.unsupported_addition(added, passage) == "must"
    assert entailment.unsupported_attachment(moved, passage) == "turbine"
    assert entailment.unsupported_addition("The results must help [1].", RUSSIAN + " API gateway") == ""
    sources = source(passage)
    for claim in (added, moved):
        (verdict,), _ = judge([claim], sources, at=4)
        assert not verdict["ok"], verdict
    (verdict,), _ = judge([added], sources, at=1)
    assert verdict["ok"], verdict

    async def call(prompt, payload):
        return {"results": [dict(id=c["id"], supported=True, evidence=[1], reason="") for c in payload["claims"]]}

    with entailment.scope({"entailment": entailment.VERSION}):
        run(entailment.judge([added], sources, call))
        assert review.quote_supports_claim(added, RUSSIAN, sources["1"])
        assert review.supporting_passage_quote(added, sources["1"])


def test_another_word_form_never_overrides_the_judge_or_other_guards():
    passage = "The limiter raises the reliability of usage for tenants of the gateway."
    claim = "The limiter keeps usage reliable for tenants of the gateway [1]."
    assert entailment.unsupported_addition(claim, passage) == ""
    (verdict,), _ = judge([claim], source(passage), refuse=["reliable"])
    assert not verdict["ok"]
    (verdict,), _ = judge(["The limiter keeps usage reliable for every tenant of the gateway [1]."], source(passage))
    assert not verdict["ok"] and "absolute" in verdict["reason"]
    # A matching form excuses only that word.
    assert entailment.unsupported_addition("The limiter must keep usage reliable [1].", passage) == "must"
    assert entailment.unsupported_addition("The reliable limiter fully drops traffic [1].", passage) == "fully"
    for number, failing in pinned.FAILURES:
        assert entailment.unsupported_addition(failing, pinned.PASSAGES[number])


@pytest.mark.parametrize("claim,passage,added", [
    ("The gateway is reliable under load [1].", "The gateway shows low reliability under load.", "reliable"),
    ("The gateway is reliable under load [1].", "Load reduces the reliability of the gateway.", "reliable"),
    ("The gateway is reliable under load [1].", "The gateway suffers from a lack of reliability under load.", "reliable"),
    ("The gateway is reliable under load [1].", "We study the reliability of the gateway under load.", "reliable"),
    ("The gateway is reliable under load [1].", "Reliability analysis of the gateway is future work.", "reliable"),
    ("The gateway is reliable under load [1].", "We ask whether the gateway has reliability under load.", "reliable"),
    ("The limiter improves reliability [1].", "The limiter is not reliable under load.", "reliability"),
    ("The limiter improves reliability [1].", "The limiter is less reliable under load.", "reliability"),
    ("The gateway is reliable under load [1].", "The design improves throughput but reduces reliability.", "reliable"),
])
def test_a_doubted_or_merely_studied_form_is_not_support(claim, passage, added):
    assert entailment.unsupported_addition(claim, passage) == added


# ------------------------------------------------------------------ mixed batches (PARTIAL)

ORCHARD = ("Mulching kept the orchard soil moist through the dry summer. "
           "Drip lines lowered water use in the northern plots.")


def test_each_claim_of_a_mixed_entailment_batch_keeps_its_own_verdict():
    good = "Mulching kept orchard soil moist over the dry summer [1]."
    bad = "Mulching doubled the harvest of every orchard in the region [1]."
    sources = source(ORCHARD)
    (a, b), batches = judge([good, bad], sources, refuse=["doubled"])
    assert len(batches) == 1 and len(batches[0]) == 2
    assert a["ok"] and not b["ok"]


def test_only_the_flagged_statement_of_a_mixed_technical_batch_is_a_finding():
    plan = tech.report_plan()
    plan["body"][1][2][1][1] = tech.WRONG
    sent = []

    async def call(prompt, payload):
        return tech.checker(sent=sent)(payload)

    [finding] = run(review.technical_findings(plan, tech.D, call))
    assert len(sent) == 1 and len(sent[0]) > 1 and finding["block"] == "2.1"


def test_only_the_flagged_paragraph_of_a_mixed_coherence_batch_is_a_finding():
    plan = para.plan_for(para.REWORDED + " Cooperatives therefore choose sheltered ground before ordering stock.")
    plan["body"][1][2][1][1] = para.OTHER + " Such ground therefore needs preparation before any planting begins."
    sent = []

    async def call(prompt, payload):
        sent.append([s["id"] for s in payload["statements"]])
        return {"results": [dict(id=s["id"], correct="stock" not in s["text"], evidence="",
                                 reason="disjoint: unrelated closing sentence." if "stock" in s["text"] else "")
                            for s in payload["statements"]]}

    found = run(pr.model_findings(plan, para.D, call, set(), None))
    assert len(sent) == 1 and len(sent[0]) > 1
    assert [f["block"] for f in found] == ["1.1"]


GOOD = para.REWORDED + " Sheltered ground is therefore the safer choice for a first planting."
SECOND_GOOD = ("During the dry season, village cooperatives guard young plantations against grazing "
               "livestock [1].")
SECOND_BAD = "Village cooperatives guard young plantations, which also feeds the fishers of the estuary [1]."


def two_targets():
    plan = para.plan_for(para.COPIED)
    plan["body"][0][2].append(["p", para.FIRST.split(". ")[1] + " [1]."])
    inv = review.sections(plan, "caseStudy")
    targets = {}
    for f in pr.findings(plan, para.D, inv, para.sources(), None, set()):
        targets.setdefault(f["block"], []).append(f)
    assert set(targets) == {"1.1", "1.2"}
    return plan, inv, targets


@pytest.mark.parametrize("bad", [SECOND_BAD, para.FIRST.split(". ")[1] + " [1]."])
def test_a_mixed_rewrite_keeps_the_good_paragraph_and_retries_only_the_bad_one(bad):
    plan, inv, targets = two_targets()
    asked = []

    async def call(prompt, payload):
        if prompt == pr.REWRITE_PROMPT:
            asked.append(sorted(payload["paragraphs"]))
            reply = {"1.1": GOOD, "1.2": bad if len(asked) == 1 else SECOND_GOOD}
            return {"changes": {k: reply[k] for k in payload["paragraphs"]}}
        return {"results": [dict(id=s["id"], correct="feeds" not in s["text"],
                                 reason="It feeds a harvest." if "feeds" in s["text"] else "")
                            for s in payload["statements"]]}

    out = run(pr.rewrite(plan, para.D, call, targets, para.sources(), None, set(), [], inv))
    assert asked == [["1.1", "1.2"], ["1.2"]]
    assert out == {"1.1": GOOD, "1.2": SECOND_GOOD}


def test_a_rewrite_that_stays_unfaithful_is_never_installed_beside_a_good_one():
    plan, inv, targets = two_targets()

    async def call(prompt, payload):
        if prompt == entailment.PROMPT:
            return {"results": [dict(id=c["id"], supported=True, evidence=[1, 2], reason="")
                                for c in payload["claims"]]}
        if prompt == pr.MEANING_REWRITE_PROMPT:
            reply = {"1.1": GOOD, "1.2": SECOND_BAD}
            return {"changes": {k: reply[k] for k in payload["paragraphs"]}}
        return {"results": [dict(id=s["id"], correct="feeds" not in s["text"],
                                 reason="It feeds a harvest." if "feeds" in s["text"] else "")
                            for s in payload["statements"]]}

    with entailment.scope({"entailment": entailment.VERSION}):
        out = run(pr.rewrite(plan, para.D, call, targets, para.sources(), None, set(), [], inv))
    assert out.get("1.1") == GOOD and "feeds" not in out.get("1.2", "")


def test_restored_and_repeated_statements_are_refused_in_a_rewrite():
    extra = ("Coastal planners therefore survey sheltered estuarine ground carefully before ordering "
             "expensive nursery seedlings from distant growers.")

    def issues(removed=(), elsewhere=()):
        return " ".join(pr.problems_in(para.COPIED, f"{para.REWORDED} {extra}", para.sources(), para.TOPIC, None, list(removed),
                                       list(elsewhere), [], {"1"}))

    assert not issues()
    assert "restores a removed statement" in issues(removed=[extra])
    assert "repeats another paragraph" in issues(elsewhere=[extra])


def test_only_the_defective_page_of_a_batch_is_rewritten(client):
    author = Author("mixed-pages")
    bad = "Operators measured a 24.9 % drop in refused calls."
    hit = {}

    def writing(a, prompt, payload, n):
        out = a.on_writing(prompt, payload, n)
        if not hit and len(payload["pages"]) > 1:
            hit.update(page=payload["pages"][0]["pageId"], other=payload["pages"][1]["pageId"])
            out["pages"][0]["sections"][0]["paragraphs"][0] += " " + bad
        return out

    author.hooks["writing"] = writing
    author.outage = lambda kind, n: "AI_BUDGET_EXCEEDED" if kind in ("review", "entailment", "substance") else ""
    with sc.Run(client, None, author) as r:
        r.submit()
        assert hit and not author.violations, r.why()
        again = [sp for c in author.calls if c["kind"] == "writing" for sp in c["payload"]["pages"]
                 if sp.get("repairNote")]
        assert [sp["pageId"] for sp in again] == [hit["page"]], r.why()
        assert "24.9" in again[0]["repairNote"]
        assert r.flow.built and "24.9" not in json.dumps(r.flow.built[0]["body"])


# ------------------------------------------------------------------ review retries (DIVERGED, PARTIAL)

def test_a_settled_review_is_not_asked_again_and_a_valid_sibling_is_kept():
    plan = integ.plain_plan()
    plan["body"].append(["Roofs", "", [["h", "Roofs"], ["p", "Slate tiles overlap along the slope."]]])
    asked = []

    async def call(prompt, payload):
        asked.append(sorted(payload["sections"]))
        out = {}
        for sid, section in payload["sections"].items():
            block, text = next(iter(section["blocks"].items()))
            out[sid] = integ.row(dict(block=block, claim=text.split(". ")[0].rstrip(".") + ".", basis="foundational"))
            if sid == "s1.0" and len(asked) == 1:
                out[sid]["verdict"] = "fail"
        return {"reviews": out}

    out = run(review.review_sections(plan, integ.W, call))
    assert asked == [["s1.0", "s2.0"], ["s1.0"]]
    assert out["s1.0"]["verdict"] == out["s2.0"]["verdict"] == "pass"


# ------------------------------------------------------------------ waiting for a judge (NEEDS_JUDGE)

def test_a_validated_plan_stops_when_the_formula_judge_refuses_it(client):
    author = Author("formula-refused")
    author.accepted_specs = []
    author.plan_repairs = [copy.deepcopy(author.plans[0])]
    with sc.Run(client, None, author) as r:
        r.submit()
        assert author.count["formula"] >= 1, r.why()
        assert r.failed() == "ACADEMIC_VERIFICATION_INCOMPLETE"
        assert not author.count["writing"] and not r.flow.builds


def test_an_incomplete_formula_verdict_fails_closed():
    calls = []

    async def call(prompt, payload):
        calls.append(prompt)
        return {"results": []}

    with pytest.raises(academic_plan.RecoverableAcademicError):
        run(academic_plan.formula_check(aligned.GOOD_SPEC, aligned.CASE["topic"], call))
    assert len(calls) == 2


@pytest.mark.parametrize("approves", [True, False])
def test_a_targeted_repair_counts_only_after_the_reviewer_reads_it(approves):
    plan = tech.report_plan()
    plan["body"][1][2][1][1] = tech.WRONG
    read = []

    async def call(prompt, payload):
        if "statements" in payload:
            return answer(payload)
        if prompt == review.REPAIR_PROMPT:
            return {"changes": {"2.1": tech.FIXED}}
        out = tech.passing_review(payload)
        for sid, section in payload["sections"].items():
            text = section["blocks"].get("2.1")
            if text is None:
                continue
            read.append(text)
            if text == tech.WRONG or not approves:
                out["reviews"][sid].update(verdict="fail", findings=[dict(
                    block="2.1", severity="major", category="technical error", evidence=text,
                    message="The account of how printers handled type is wrong.")])
        return out

    with job():
        if approves:
            fixed, result = run(review.enforce(plan, tech.D, call))
            assert result["status"] == "passed" and fixed["body"][1][2][1][1] == tech.FIXED
        else:
            with pytest.raises(academic_plan.RecoverableAcademicError):
                run(review.enforce(plan, tech.D, call))
    assert tech.FIXED in read


@pytest.mark.parametrize("approves", [True, False])
def test_a_repaired_diagram_counts_only_after_the_reviewer_reads_it(approves):
    plan = tech.report_plan()
    group = plan["body"][1][2]
    group[1][1] += " Figure 1 shows the order of the work."
    wrong = ["Bind sheets", "Cast type", "Set the lines", "Print pages"]
    right = ["Cast type", "Set the lines", "Print pages", "Bind sheets"]
    group.append(["fig", "flow", "Order of the work in a print shop.", wrong])
    key = f"2.{len(group) - 1}"
    read = []

    async def call(prompt, payload):
        if "statements" in payload:
            return answer(payload)
        if prompt == review.REPAIR_PROMPT:
            return {"changes": {key: {"caption": "Order of the work in a print shop.", "data": right}}}
        out = tech.passing_review(payload)
        for sid, section in payload["sections"].items():
            fig = section["blocks"].get(key)
            if fig is None:
                continue
            read.append(fig["data"])
            if fig["data"] == wrong or not approves:
                out["reviews"][sid].update(verdict="fail", findings=[dict(
                    block=key, severity="major", category="diagram", evidence=fig["data"][0],
                    message="The diagram puts the steps of printing in the wrong order.")])
        return out

    with job():
        if approves:
            fixed, result = run(review.enforce(plan, tech.D, call))
            assert result["status"] == "passed" and list(fixed["body"][1][2][-1][3]) == right
        else:
            with pytest.raises(academic_plan.RecoverableAcademicError):
                run(review.enforce(plan, tech.D, call))
    assert right in read


# ------------------------------------------------------------------ live9e (RECOVERED, UNRESOLVED)

@pytest.mark.parametrize("case", ["CODE-01", "CODE-04", "CODE-05", "CODE-07", "CODE-08"])
def test_recovered_live9e_code_cannot_carry_the_refused_analysis(case):
    recovered = academic_plan.recover_code(aligned.INPUTS[aligned.IDS.index(case)], aligned.BEFORE)
    assert academic_plan.code_issue(recovered, aligned.BEFORE, planning=True) == ""
    with pytest.raises(ValueError, match="availEff"):
        aligned.validate(recovered, aligned.SPEC)
    # With the corrected analysis the same code is still refused, because its threshold disagrees.
    with pytest.raises(ValueError):
        aligned.validate(recovered, aligned.GOOD_SPEC)
    assert aligned.validate(aligned.GOOD, aligned.GOOD_SPEC)["code"]["status"] == "executed"


def test_live9e_planning_asks_for_an_analysis_repair_first_and_is_bounded():
    same = {"analysis": copy.deepcopy(aligned.SPEC), "code": aligned.code(aligned.ORIGINAL)}
    result, calls = aligned.drive(aligned.CASE["answer"], [same] * 12)
    assert calls[1][0].startswith("ACADEMIC ANALYSIS REPAIR") and "availEff" in calls[1][0]
    assert isinstance(result, academic_plan.RecoverableAcademicError) and len(calls) < 12


# ------------------------------------------------------------------ failures recorded without a code

def mapped_failures():
    rows = {r["occurrence_id"]: r for r in ic.load(ic.ACCEL / ic.INDEX_NAME)}
    archive, out = ro.Archive(), []
    for oid, got in ic.load(ic.ACCEL / ic.REPLAY_NAME)["results"].items():
        if ":mapped-" not in got.get("check", ""):
            continue
        r = rows[oid]
        data = archive.load(r["source"])
        c = data[r["locator"]] if r["family"] == "run_audits" else data["attempts"][ro._index(r["locator"])]
        _, row = archive.ex.failure("x", "x", c.get("status", c.get("httpStatus")), c.get("error"))
        out.append((oid, r["family"], row))
    return out


MAPPED = mapped_failures()


def raised(family, message):
    """The exception current code raises for this message."""
    if "The AI returned an incomplete section" in message:
        return ai_provider.AIProviderError(message, "AI_INVALID_SCHEMA", 502)
    return academic_plan.RecoverableAcademicError(message) if family == "run_audits" else ValueError(message)


@pytest.mark.parametrize("family,row", [m[1:] for m in MAPPED], ids=[m[0].split("docs/")[1] for m in MAPPED])
def test_the_route_gives_each_uncoded_failure_its_mapped_code_and_a_bound(client, monkeypatch, family, row):
    code, _ = ro.current_code(row["message"], row["status"])
    base = ai_draft(client)
    calls = failing_planner(monkeypatch, lambda n: raised(family, row["message"]))
    codes = []
    for _ in range(recovery_budget.MAX_UNCHANGED + 3):
        response = client.post(base + "/render-pdf", json={"action": "generate"})
        assert response.status_code >= 400 and "variants" not in response.json()
        codes.append(response.json()["error"]["code"])
        if len(codes) == 1:
            assert len(calls) <= recovery_engine.MAX_RECOVERIES + 1
        if codes[-1] == "RECOVERY_EXHAUSTED":
            break
    assert codes[0] == code and codes[-1] == "RECOVERY_EXHAUSTED", codes
    spent = len(calls)
    client.post(base + "/render-pdf", json={"action": "generate"})
    assert len(calls) == spent


def test_research_without_enough_sources_stops_after_bounded_searches(monkeypatch):
    from portal.pdf_engine import planner
    from tests import test_v15_research_intelligence as found

    calls = []

    async def nothing(*args, **kwargs):
        calls.append(1)
        return []

    monkeypatch.setattr(planner, "scholarly_sources", nothing)
    monkeypatch.setattr(found.research, "broader_scholarly_sources", nothing)
    monkeypatch.setattr(planner, "provider_call", nothing)
    monkeypatch.setattr(planner, "_cached_call", nothing)
    with pytest.raises(ValueError, match="could not verify enough relevant sources"):
        run(planner.discover_sources(found.TOPIC, kind="mini"))
    assert 1 < len(calls) < 20


def test_a_page_without_paragraphs_is_refused_with_the_recorded_message():
    from portal.pdf_engine import planner

    spec = {"requirements": ["Introduction"], "role": "body"}
    for sections in ([], [{"heading": "Introduction", "paragraphs": []}]):
        with pytest.raises(ValueError, match="Missing paragraphs for Introduction"):
            planner._reconcile_page_sections({"sections": sections}, spec, "Report", 0)
    kept = planner._reconcile_page_sections({"sections": [{"heading": "Introduction", "paragraphs": [ENGLISH]}]},
                                            spec, "Report", 0)
    assert kept[0]["paragraphs"] == [ENGLISH]


# ------------------------------------------------------------------ the mapping itself

def test_every_open_point_is_mapped_to_existing_coverage():
    doc = ic.load(MAPPING)
    results = ic.load(ic.ACCEL / ic.REPLAY_NAME)["results"]
    want = {k for k, v in results.items() if v.get("outcome") in OPEN or ":mapped-" in v.get("check", "")}
    assert set(doc["occurrences"]) == want
    assert set(doc["anchors"]) == {"INC-00", "live9b", "live9c", "live9d", "live9e"}
    scenarios = {r["scenario"]: r for r in ic.load(ic.ACCEL / "preflight-replay-results.json")["results"]}
    for oid, row in doc["occurrences"].items():
        assert row["outcome"] == results[oid]["outcome"] and row["evidence_ends"]
        assert row["property"] in doc["properties"]
    for entry in [*doc["anchors"].values(), *doc["properties"].values()]:
        assert entry["property"] and (entry["scenarios"] or entry["tests"])
        for name in entry["scenarios"]:
            assert name in sc.SCENARIOS and scenarios[name]["passed"] is True
        for node in entry["tests"]:
            path, name = node.split("::")
            assert re.search(rf"^def {name.split('[')[0]}\(", (ic.ROOT / path).read_text(encoding="utf-8"), re.M), node
    for entry in doc["anchors"].values():
        assert entry["evidence_ends"] and entry["recorded_full_flow"] == "BLOCKED_EXTERNAL"
    assert doc["recorded_full_flow"] == "BLOCKED_EXTERNAL"
