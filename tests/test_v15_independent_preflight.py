"""Independent review of the preflight candidate: valid content must survive the new guards.

Every input is synthetic. Each fix pairs a valid case that was wrongly refused or damaged with a
nearby defective case that must still be refused.
"""

import ast
import asyncio
import copy
import json
import os
from pathlib import Path

import httpx
import pytest

from portal import attempt_ledger, auth, job_metrics
from portal.pdf_engine import (
    academic_plan, analysis_chain, analysis_validity, attempt_need, circular_checks, claim_guards as cg,
    code_alignment, consistency_guards as kg, duty_model, entailment, evidence, guard_repair, metric_dependents,
    publication,
)
from tests.legacy_pipeline import pipeline_for
from tests.test_v15_preflight_mutations import D, accepted, analysed, clean, refused, rejected, report

ROOT = Path(__file__).resolve().parent.parent
ALIGNED = json.loads((ROOT / "tests/fixtures/live9e_aligned.json").read_text(encoding="utf8"))


def test_this_module_runs_the_production_pipeline():
    assert os.environ["SRIT_ACADEMIC_PIPELINE"] == "1" and academic_plan.enabled()


def test_every_new_preflight_module_selects_the_production_pipeline():
    names = [p.stem for p in (ROOT / "tests").glob("test_*.py")]
    new = [n for n in names if any(w in n for w in ("preflight", "guard_repair", "attempt_cap", "early_stop",
                                                     "strict_replay", "duty_model", "circular_checks"))]
    assert len(new) >= 10
    for n in new:
        with pipeline_for(f"tests.{n}"):
            assert academic_plan.enabled(), n


# ------------------------------------------------------------------ claim guards

@pytest.mark.parametrize("claim,passage", [
    ("The survey covered a sample of 1500 households [1].", "A survey of 1,500 households was conducted in 2017."),
    ("The engine runs at a speed of 1500 rpm [1].", "In 2012 the engine was tested at 1,500 rpm."),
    ("The cost rose by 1800 rupees [1].", "In 2010 the cost rose by 1,800 rupees."),
    ("The network uses a key of 2048 bits [1].", "Since 2015, RSA keys of 2,048 bits are recommended."),
    ("Data collected in 2019 were used [1].", "Data were collected from March 2018 to June 2020."),
    ("Output fell in 2020 [1].", "Between 2019 and March 2021 output fell."),
])
def test_counts_and_spanned_years_are_not_changed_dates(claim, passage):
    assert cg.changed_year(claim, {"passage": passage}) == ""


@pytest.mark.parametrize("claim,passage", [
    ("The survey was conducted in 2019 [1].", "A survey of 1,500 households was conducted in 2017."),
    ("The floods of 2019 damaged homes [1].", "The floods of 2016 damaged 1,500 homes."),
    ("Data collected in 2023 were used [1].", "Data were collected from March 2018 to June 2020."),
])
def test_changed_dates_are_still_refused(claim, passage):
    assert "does not mention" in cg.changed_year(claim, {"passage": passage})


def test_space_grouped_denominator_is_the_same_denominator():
    assert cg.quantity_conflict("The rate is 30 per 100 000 people.", "The rate is 30 per 100,000 people.") == ""
    assert cg.quantity_conflict("There are 3 beds per 1000 people.", "There are 3 beds per 1 000 people.") == ""
    assert "denominator" in cg.quantity_conflict("The rate is 30 per 10 000 people.",
                                                 "The rate is 30 per 100,000 people.")


@pytest.mark.parametrize("claim,quote", [
    ("A decrease in interest rates raises investment spending by firms [1].",
     "An increase in interest rates reduces investment spending by firms."),
    ("Reducing class size increases student achievement in primary schools [1].",
     "Increasing class size reduces student achievement in primary schools."),
    ("The scheme increased energy efficiency of motors [1].", "The scheme reduced energy use of motors."),
    ("The new design increased fuel economy of trucks [1].", "The new design reduced fuel consumption of trucks."),
    ("The policy increased price stability in grain markets [1].",
     "The policy reduced price volatility in grain markets."),
    ("The therapy increased sleep quality in adults [1].", "The therapy reduced sleep latency in adults."),
    ("Crop rotation increases soil fertility on small farms [1].",
     "Soil fertility declines on small farms; crop rotation replenishes soil fertility."),
    ("Mangroves reduce wave energy along shorelines [1].",
     "Wave energy increases along shorelines during storms; mangroves absorb wave energy."),
    ("Disabling encryption reduces computational overhead on servers [1].",
     "Encryption increases computational overhead on servers."),
    ("Untreated wastewater increases nitrate levels in rivers [1].",
     "Treated wastewater reduces nitrate levels in rivers."),
])
def test_equivalent_restatements_of_direction_pass(claim, quote):
    assert cg.reversed_direction(claim, quote) == ""


@pytest.mark.parametrize("claim,quote", [
    ("An increase in interest rates raises investment spending by firms [1].",
     "An increase in interest rates reduces investment spending by firms."),
    ("The scheme decreased energy efficiency of motors [1].", "The scheme increased energy efficiency of motors."),
    ("Encryption reduces computational overhead on servers [1].",
     "Encryption increases computational overhead on servers."),
    ("Crop rotation increases soil fertility on small farms [1].",
     "Soil fertility declines on small farms under crop rotation."),
])
def test_reversed_direction_is_still_refused(claim, quote):
    assert "opposite direction" in cg.reversed_direction(claim, quote)


@pytest.mark.parametrize("claim,quote", [
    ("Antibiotics do not treat viral infections [1].", "Antibiotics treat bacterial infections."),
    ("Diesel engines do not use spark plugs [1].", "Petrol engines use spark plugs."),
    ("Female mosquitoes transmit malaria [1].", "Male mosquitoes do not transmit malaria."),
    ("Solar panels do not generate electricity at night [1].", "Solar panels generate electricity in daytime."),
    ("The algorithm does not converge for large step sizes [1].", "The algorithm converges for small step sizes."),
    ("Sound cannot propagate through a vacuum [1].", "Sound propagates through air."),
    ("The bank lends to small firms [1].", "The bank does not lend to large firms."),
    ("HTTPS encrypts traffic between browser and server [1].",
     "HTTP does not encrypt traffic between browser and server."),
])
def test_contrasting_negations_pass(claim, quote):
    assert cg.flipped_negation(claim, quote) == ""


@pytest.mark.parametrize("claim,quote", [
    ("Antibiotics do not treat bacterial infections [1].", "Antibiotics treat bacterial infections."),
    ("Diesel engines use spark plugs [1].", "Diesel engines do not use spark plugs."),
    ("Solar panels do not generate electricity in daytime [1].", "Solar panels generate electricity in daytime."),
])
def test_flipped_negation_is_still_refused(claim, quote):
    assert "reverses the negation" in cg.flipped_negation(claim, quote)


def test_contrasting_negation_survives_the_judge():
    passage = "Antibiotics treat bacterial infections in hospital patients."
    accepted("Antibiotics do not treat viral infections in hospital patients [1].", passage)
    rejected("Antibiotics do not treat bacterial infections in hospital patients [1].", passage, "negation")


@pytest.mark.parametrize("aim", ["systematically review", "critically review", "provide an overview of",
                                 "conduct a systematic review of", "give an overview of"])
def test_survey_aims_in_other_words_are_not_proposals(aim):
    quote = f"This paper aims to {aim} Six Sigma in manufacturing industry."
    assert entailment.practice_shift("Industry commonly uses Six Sigma in manufacturing [1].", quote) == ""


def test_design_aims_are_still_not_practice():
    quote = "This paper aims to significantly improve Six Sigma scheduling in manufacturing industry."
    assert entailment.practice_shift("Industry commonly uses Six Sigma in manufacturing [1].", quote)


# ------------------------------------------------------------------ consistency guards

@pytest.mark.parametrize("s", [
    "Speed increased from 40 to 60 km/h, a 20% reduction in travel time.",
    "The dose increased from 10 to 20 mg, a 30% reduction in symptoms.",
    "The load changed from 10 to 20 kW, an increase of 10% in efficiency.",
    "Revenue grew from 100 to 200, a 15% increase a year.",
    "Revenue grew from 100 to 200, a 7% growth rate.",
    "The value rose from 800 to 1.2k, a 50% increase.",
])
def test_changes_of_another_quantity_or_period_pass(s):
    assert kg.change_issue(s) == ""


@pytest.mark.parametrize("s", [
    "Demand grew from 200 to 250, an increase of 50% in demand.",
    "Demand grew from 200 to 250, a 50% increase in 2020.",
    "Speed increased from 40 to 60 km/h, a 20% reduction.",
    "Speed increased from 40 to 60 km/h, a 20% increase.",
])
def test_miscomputed_changes_are_still_refused(s):
    assert kg.change_issue(s)


def test_valid_change_is_not_trimmed_by_repair():
    s = "Speed increased from 40 to 60 km/h, a 20% reduction in travel time."
    plan = report(s)
    guard_repair.settle(plan, D, {}, None)
    assert plan["body"][1][2][1][1] == s


@pytest.mark.parametrize("rows", [
    [["Item", "Cost"], ["Pump", "100"], ["Pipes", "200"], ["Total (incl. GST)", "354"]],
    [["Item", "Cost"], ["Pump", "100"], ["Pipes", "200"], ["Subsidy", "50"], ["Total", "250"]],
    [["Item", "Amount"], ["Revenue", "500"], ["Expenses", "300"], ["Net total", "200"]],
    [["Source", "Count"], ["PubMed", "100"], ["Scopus", "80"], ["Duplicates removed", "30"], ["Total", "150"]],
    [["Source", "Emissions (million tonnes)"], ["Coal", "12"], ["Oil", "12"], ["Gas", "12"], ["Total", "37"]],
    [["Symptom", "Participants"], ["Fever", "40"], ["Cough", "35"], ["Fatigue", "30"], ["Total", "50"]],
])
def test_qualified_net_rounded_and_overlapping_totals_pass(rows):
    assert kg.total_issue(rows) == ""


@pytest.mark.parametrize("rows", [
    [["Item", "Cost"], ["Pump", "100"], ["Pipes", "200"], ["Total", "354"]],
    [["Item", "Cost"], ["Pump", "100"], ["Pipes", "200"], ["Total (INR)", "354"]],
    [["Source", "Emissions (million tonnes)"], ["Coal", "12"], ["Oil", "12"], ["Gas", "12"], ["Total", "45"]],
    [["Village", "Participants"], ["North", "40"], ["South", "35"], ["Total", "90"]],
])
def test_wrong_totals_are_still_refused(rows):
    assert "adds up to" in kg.total_issue(rows)


@pytest.mark.parametrize("caption", [
    "Data collected from field sensors flows to the gateway.",
    "Feedback loop in which measured values return to the controller.",
    "The controller corrects the actual value toward the setpoint.",
    "Readings collected by IoT nodes reach the broker.",
])
def test_diagrams_of_data_handling_keep_their_captions(caption):
    fig = ["fig", "flow", caption, ["Roof surface", "Gutter", "Cistern"]]
    plan = analysed("Figure 1 traces the path.", fig)
    assert [f for f in kg.scan(plan, D, {"type": "chain"}) if f[1] == "unsupported claim"] == []


@pytest.mark.parametrize("kind,caption", [
    ("flow", "Measured outcomes of the charcoal filter trial."),
    ("flow", "Experimentally measured path of harvested rainwater."),
    ("bar", "Measured values of runoff volume."),
    ("line", "Data collected from field sensors."),
])
def test_claimed_observations_in_captions_are_still_refused(kind, caption):
    plan = report(["fig", kind, caption, ["Roof surface", "Gutter", "Cistern"]])
    assert [f for f in kg.scan(plan, D, {"type": "chain"}) if f[1] == "unsupported claim"]


@pytest.mark.parametrize("s,notes", [
    ("The supplied notes record a budget of 150000 rupees.", "Budget Rs 1,50,000 for the project"),
    ("The supplied notes record a budget of 1,50,000 rupees.", "Budget Rs 150000 for the project"),
    ("The student notes list 15 participants.", "fifteen participants took part"),
    ("The application encrypts user data with a 256-bit key.", "Build a chat app for 40 classmates"),
    ("According to the student notes, the delay is 500 ms.", "delay 0.5 s"),
    ("According to the student notes, the cost is 25000.", "cost 25k"),
    ("According to the student notes, the cost is 250000.", "cost 2.5 lacs"),
])
def test_supplied_figures_in_other_notation_pass(s, notes):
    assert kg.invented_student_figure(s, notes) == ""


@pytest.mark.parametrize("s,notes", [
    ("The supplied notes record a budget of 250000 rupees.", "Budget Rs 1,50,000 for the project"),
    ("The user-supplied data lists 57 households.", "I counted 42 households"),
    ("According to the student notes, the delay is 700 ms.", "delay 0.5 s"),
    ("According to the student notes, the cost is 35000.", "cost 25k"),
])
def test_invented_supplied_figures_are_still_refused(s, notes):
    assert "attributed to the supplied notes" in kg.invented_student_figure(s, notes)


def test_supplied_figure_through_review():
    d = dict(D, notes="I counted 1,50,000 households in the district.")
    clean(report("The student notes report 150000 households in the district."), d)
    refused(report("The student notes report 170000 households in the district."),
            r"unsupported claim: .*170000", d)


# ------------------------------------------------------------------ analysis guards

def chain(inputs, steps, assumptions="Illustrative values."):
    return dict(type="chain", assumptions=assumptions,
                inputs={k: dict(value=v, unit=u, meaning=m) for k, (v, u, m) in inputs.items()},
                steps=[dict(symbol=s, label=l, expression=e, unit=u) for s, l, e, u in steps])


def one(value, meaning):
    return analysis_chain.solve(chain({"a": (value, "1", meaning)},
                                      [("b", "Doubled quantity", "2 * a", "1"), ("c", "Tripled quantity", "3 * a", "1")]))


@pytest.mark.parametrize("value,meaning", [
    (100, "Trials in the probability experiment"), (400, "Sample size for the probability estimate"),
    (-0.1, "Change in probability"), (5, "Mean of the probability distribution"),
    (4, "States of the transition probability matrix"), (-0.05, "Difference in default probability"),
])
def test_quantities_about_probability_are_not_probabilities(value, meaning):
    assert analysis_validity.issue(one(value, meaning)) == ""


@pytest.mark.parametrize("value,meaning", [
    (1.2, "Failure probability"), (50, "Probability of failure per request"), (-0.1, "Service failure probability"),
    (20, "Probability that a link fails"),
])
def test_invalid_probabilities_are_still_refused(value, meaning):
    assert "not a valid probability" in analysis_validity.issue(one(value, meaning))


def test_huge_integer_input_does_not_crash_the_guard():
    spec = chain({"a": (10 ** 400, "1", "Failure probability")}, [("b", "B", "a", "1"), ("c", "C", "a", "1")])
    assert duty_model.input_issue(spec) == ""


def duty(**fields):
    spec = copy.deepcopy(ALIGNED["analysis"])
    spec["checks"] = []
    if "assumptions" in fields:
        spec["assumptions"] = fields.pop("assumptions")
    spec["steps"][-1].update(fields)
    return analysis_chain.solve(spec)


@pytest.mark.parametrize("text", [
    "Consecutive failures are not required.", "Results may differ from observed performance.",
    "A sliding window is outside the scope of this model.", "Results may diverge from actual performance.",
])
def test_disclaimers_are_not_overclaims(text):
    assert analysis_validity.issue(duty(assumptions=text)) == ""


@pytest.mark.parametrize("text", ["The breaker trips after consecutive failures.",
                                  "This is the observed performance of the service."])
def test_overclaims_are_still_refused(text):
    assert analysis_validity.issue(duty(assumptions=text))


def test_per_success_ratio_is_not_a_success_share():
    # 10 failures for 10 successes per cycle.
    r = duty(expression="nFailMax / ((1 - failRate) * lambdaReq * (totalCycle - tSleep))",
             label="Errors per successful request")
    assert r["steps"][-1]["value"] == pytest.approx(1.0)
    assert analysis_validity.issue(r) == ""
    assert "okShare" in analysis_validity.issue(duty(expression="tToOpen / totalCycle", label="Availability"))


def moved(old, new, text):
    f = lambda v: chain({"a": (v, "1", "Input quantity")},  # noqa: E731
                        [("b", "Output value", "a * 1.0", "1"), ("c", "Other value", "a * 1000", "1")])
    return metric_dependents.update(dict(method=text, analysis=f(new)), f(old))["method"]


@pytest.mark.parametrize("text", ["The plant cost 1,234.5 units.", "The offset is -234.5 units.",
                                  "See Section 234.5 of the code."])
def test_dependent_rewrite_leaves_other_numbers_alone(text):
    assert moved(234.5, 300.5, text) == text


def test_dependent_rewrite_still_moves_the_metric():
    assert moved(234.5, 300.5, "The output value is 234.5 units.") == "The output value is 300.5 units."
    assert moved(2.5, 3.5, "Values 7, 2.5 and 9.") == "Values 7, 3.5 and 9."


LOCK = ("def call(ok, st):\n    if st['n'] >= 4: return 'BLOCKED'\n    if not ok: st['n'] += 1\n"
        "    return 'OK' if ok else 'FAIL'\nst = {'n': 0}\nassert call(False, st) == 'FAIL'")


def threshold(meaning):
    return analysis_chain.solve(chain({"k": (8, "1", meaning), "t": (60, "s", "Period length")},
                                      [("a", "Event rate", "k / t", "1/s"), ("b", "Events in two periods", "2 * k", "1")]))


@pytest.mark.parametrize("meaning", ["Bits required to detect errors", "Required parity bits for error detection",
                                     "Maximum errors corrected by the Hamming code"])
def test_unrelated_error_counts_are_not_trip_thresholds(meaning):
    assert code_alignment.issue(LOCK, threshold(meaning)) == ""


def test_real_trip_threshold_mismatch_is_still_refused():
    assert "k = 8" in code_alignment.issue(LOCK, threshold("Failed login attempts before lockout"))


def test_circular_check_controls():
    spec = chain({"a": (6, "1", "First"), "b": (3, "1", "Second")},
                 [("m", "Sum", "a + b", "1"), ("n", "Rest", "m - b", "1")])
    spec["checks"] = [dict(label="Balance", left="n", right="a", relation="=")]
    assert circular_checks.issue(spec) == ""
    spec["checks"] = [dict(label="Same", left="m", right="b + a", relation="=")]
    assert "no independent verification" in circular_checks.issue(spec)


# ------------------------------------------------------------------ sealing

def approved(owner="o1", draft="d1"):
    plan = {"evidenceContract": evidence.seal({"academicVersion": 15}),
            "independentReview": {"status": "passed", "version": 15, "contentHash": "h", "reviewedSections": 3,
                                  "totalSections": 3, "findings": [{"message": "नोट"}]}}
    publication.seal(plan, plan["independentReview"], owner, draft)
    return plan


def test_seal_survives_storage_round_trip_and_binds_owner():
    plan = json.loads(json.dumps(approved(), ensure_ascii=True))
    assert publication.sealed(plan, "o1", "d1")
    assert not publication.sealed(plan, "o2", "d1") and not publication.sealed(plan, "o1", "d2")


def test_ephemeral_secret_keeps_the_seal_within_one_process(monkeypatch):
    monkeypatch.delenv("PORTAL_SESSION_SECRET", raising=False)
    monkeypatch.delenv("ADMIN_SECRET", raising=False)
    plan = approved()
    assert publication.reviewable(plan) and publication.sealed(plan, "o1", "d1")
    monkeypatch.setattr(auth, "_EPHEMERAL_SECRET", "another-process")
    # After a restart the evidence contract itself is no longer trusted, as before sealing existed.
    assert not publication.reviewable(plan)


def test_approval_follows_transferred_guest_work(client):
    from portal.db import db_session
    from tests.test_accounts_reliability import register

    ids = [client.post("/api/tools/assignments/drafts", json={"reportType": "mini"}).json()["id"] for _ in range(2)]
    with db_session() as conn:
        for i, did in enumerate(ids):
            row = conn.execute("SELECT owner_id, draft_json FROM assignment_drafts WHERE id=?", (did,)).fetchone()
            guest, body = row[0], json.loads(row[1])
            body["reportPlan"] = approved(guest if i == 0 else "someone-else", did)
            conn.execute("UPDATE assignment_drafts SET draft_json=? WHERE id=?", (json.dumps(body), did))
    register(client, "seal-transfer@example.com")
    assert client.post("/api/tools/auth/guest-work").status_code == 200
    with db_session() as conn:
        rows = [conn.execute("SELECT owner_id, draft_json FROM assignment_drafts WHERE id=?", (d,)).fetchone()
                for d in ids]
    (owner, good), (_, forged) = [(r[0], json.loads(r[1])["reportPlan"]) for r in rows]
    assert owner != guest
    assert publication.sealed(good, owner, ids[0])
    assert not publication.sealed(forged, owner, ids[1])


# ------------------------------------------------------------------ attempt ledger

def test_every_inference_post_goes_through_the_meter():
    sites = 0
    for path in (ROOT / "portal").rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf8"))
        for fn in ast.walk(tree):
            if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            posts = [n for n in ast.walk(fn) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
                     and n.func.attr in ("post", "send", "stream", "request")
                     and isinstance(n.func.value, ast.Name) and n.func.value.id in ("client", "httpx", "http", "session")
                     and not (n.func.attr == "stream" and n.args and getattr(n.args[0], "value", "") == "GET")]
            if not posts:
                continue
            sites += 1
            source = ast.unparse(fn)
            if "_metered_provider_call" in source or "job_metrics.measure" in source:
                continue
            # An inner sender must be handed to the meter by its enclosing function.
            outer = [o for o in ast.walk(tree) if isinstance(o, (ast.FunctionDef, ast.AsyncFunctionDef))
                     and o is not fn and fn in ast.walk(o)]
            assert any(k in ast.unparse(o) for o in outer for k in ("_metered_provider_call", "job_metrics.measure")), \
                f"{path.name}:{fn.name}"
    assert sites >= 5


def test_every_configured_provider_endpoint_is_metered():
    from portal import providers
    for spec in providers.PROVIDERS.values():
        assert attempt_ledger._classify(httpx.Request("POST", spec.default_url)) == "inference", spec.name


def test_uncapped_path_is_untouched(monkeypatch):
    def boom(*a, **k):
        raise AssertionError("ledger touched")
    monkeypatch.setattr(attempt_ledger, "_connect", boom)
    monkeypatch.setattr(attempt_ledger, "install", boom)

    async def send():
        return httpx.Response(200)
    assert asyncio.run(job_metrics.measure(send, provider="gemini")).status_code == 200
    assert attempt_need.planning_call(send, 10) is send
    attempt_need.ahead(24, True, planning=True)
    attempt_need.writing(iter(boom_iter()), True)


def boom_iter():
    raise AssertionError("inspected")
    yield
