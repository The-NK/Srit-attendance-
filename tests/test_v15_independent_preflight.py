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
    assert moved(2.5, 3.5, "Output values 7, 2.5 and 9.") == "Output values 7, 3.5 and 9."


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


# ------------------------------------------------------------------ second pass: other disciplines

FRESH_PAIRS = [
    ('Aspirin reduces platelet aggregation [1].', 'Aspirin inhibits platelet aggregation and reduces thrombus formation.'),
    ('Metformin lowers hepatic glucose production [1].', 'Metformin decreases hepatic glucose output and improves insulin sensitivity.'),
    ('Breastfeeding reduces infant infections [1].', 'Formula-fed infants have more infections; breastfeeding lowers the incidence of infant infections.'),
    ('Sleep deprivation impairs memory consolidation [1].', 'Adequate sleep improves memory consolidation.'),
    ('Obesity raises the risk of type 2 diabetes [1].', 'Weight loss lowers the risk of type 2 diabetes.'),
    ('Hand washing decreases transmission of pathogens [1].', 'Hand hygiene reduces pathogen transmission in hospitals.'),
    ('The drug was given at 10 mg/kg [1].', 'Mice received 10 mg per kg of the drug.'),
    ('Prevalence was 8% among women [1].', 'Among women, prevalence reached 8.0 per cent.'),
    ('Older adults are less responsive to the vaccine [1].', 'Vaccine responses decline with age.'),
    ('Children under five cannot consent to treatment [1].', 'Adults can consent to treatment.'),
    ('Statins do not cure atherosclerosis [1].', 'Statins slow atherosclerosis.'),
    ('The minimum wage increase did not reduce employment [1].', 'Employment was unchanged after the minimum wage rose.'),
    ('Quantitative easing lowers long-term yields [1].', 'Quantitative tightening raises long-term yields.'),
    ('An appreciation of the rupee reduces export competitiveness [1].', 'Depreciation of the rupee increases export competitiveness.'),
    ('Competition lowers prices for consumers [1].', 'Monopoly power raises prices for consumers.'),
    ('Education increases lifetime earnings [1].', 'Each additional year of schooling raises earnings by about 9%.'),
    ('Inflation expectations raise nominal interest rates [1].', 'Nominal interest rates fall when expected inflation declines.'),
    ('Open economies grow faster [1].', 'Closed economies grow more slowly than open economies.'),
    ('Public debt rose to 90% of GDP in 2020 [1].', 'In 2020, public debt climbed to 90 percent of GDP.'),
    ('Ricardian equivalence does not hold with liquidity constraints [1].', 'Ricardian equivalence holds when households face no liquidity constraints.'),
    ('The Corn Laws raised the price of bread [1].', 'Repeal of the Corn Laws lowered the price of bread.'),
    ('The East India Company increased land taxes in Bengal [1].', 'Land taxes in Bengal rose under Company rule.'),
    ('Printing lowered the cost of books [1].', 'The printing press made books cheaper and increased literacy.'),
    ('The plague increased the bargaining power of labourers [1].', "After the plague, labour shortages strengthened labourers' bargaining power and wages rose."),
    ('Akbar abolished the jizya in 1564 [1].', 'In 1564 Akbar abolished the jizya tax.'),
    ('Aurangzeb reimposed the jizya [1].', 'Akbar did not levy the jizya after 1564; Aurangzeb reimposed the jizya in 1679.'),
    ('The revolution did not enfranchise women [1].', 'The revolution enfranchised propertied men.'),
    ('Steam power increased coal consumption in Britain [1].', 'British coal consumption grew rapidly with the spread of steam power.'),
    ("Colonial rule reduced India's share of world output [1].", "India's share of world manufacturing output fell from 25% to 2% under colonial rule."),
    ('Catalysts do not alter the equilibrium constant [1].', 'Temperature alters the equilibrium constant.'),
    ('Increasing pressure shifts the equilibrium toward fewer moles [1].', 'Higher pressure favours the side with fewer gas moles.'),
    ('Impurities lower the melting point [1].', 'Pure substances have sharp melting points; impurities depress and broaden them.'),
    ('Intermolecular forces raise viscosity [1].', 'Stronger intermolecular forces increase viscosity.'),
    ('Oxidation increases the oxidation number [1].', 'Reduction decreases the oxidation number.'),
    ('Adding salt lowers the freezing point of water [1].', 'Dissolved salt depresses the freezing point of water.'),
    ('The half-life is 5730 years [1].', 'Carbon-14 has a half-life of 5,730 years.'),
    ('Methane does not dissolve readily in water [1].', 'Ammonia dissolves readily in water.'),
    ('Exothermic reactions release heat [1].', 'Endothermic reactions absorb heat.'),
    ('A buffer resists changes in pH [1].', 'Buffers keep pH nearly constant.'),
    ('Surface area increases reaction rate [1].', 'Powdered solids react faster because of their larger surface area.'),
    ('Statins reduce LDL cholesterol and lower cardiovascular risk [1].', 'Statins lower LDL cholesterol, which in turn reduces the risk of cardiovascular events.'),
    ('Lower blood pressure reduces stroke incidence in older adults [1].', 'Higher blood pressure increases stroke incidence in older adults.'),
    ('Smoking cessation reduces the risk of lung cancer [1].', 'Continued smoking increases the risk of lung cancer.'),
    ('Quitting smoking lowers cardiovascular mortality [1].', 'Smoking raises cardiovascular mortality.'),
    ('Exercise lowers resting heart rate in sedentary adults [1].', 'Sedentary adults who exercised had a lower resting heart rate.'),
    ('Anticoagulation increases bleeding risk in elderly patients [1].', 'Anticoagulation reduces thrombotic risk but increases bleeding in elderly patients.'),
    ('Vaccination reduces hospital admissions for influenza [1].', 'Hospital admissions for influenza increased among unvaccinated adults, and vaccination cut admissions.'),
    ('The incidence was 2 per 1,000 person-years [1].', 'The incidence was 200 per 100,000 person-years.'),
    ('Mortality was 12 per 1000 live births [1].', 'Mortality was 1.2 per 100 live births.'),
    ('Patients received 0.5 g of paracetamol [1].', 'Patients received 500 mg of paracetamol.'),
    ('The hazard ratio was 0.75, a 25% lower risk [1].', 'Treatment reduced risk (hazard ratio 0.75).'),
    ('Insulin lowers blood glucose in diabetic patients [1].', 'Insulin increases glucose uptake and lowers blood glucose in diabetic patients.'),
    ('Beta blockers decrease heart rate [1].', 'Beta blockers slow the heart rate and decrease myocardial oxygen demand.'),
    ('Oral rehydration therapy reduces child mortality from diarrhoea [1].', 'Child mortality from diarrhoea was high before oral rehydration therapy; the therapy has saved millions.'),
    ('Children do not metabolise the drug as adults do [1].', 'Adults metabolise the drug rapidly in the liver.'),
    ('The vaccine does not protect against influenza B [1].', 'The vaccine protects against influenza A.'),
    ('Hypertension increases the likelihood of stroke [1].', 'Controlling hypertension decreases the likelihood of stroke.'),
    ('Poor glycaemic control increases complications in diabetes [1].', 'Tight glycaemic control decreases complications in diabetes.'),
    ('Physical inactivity increases obesity prevalence [1].', 'Physical activity decreases obesity prevalence.'),
    ('Low vitamin D intake increases fracture risk [1].', 'Vitamin D intake decreases fracture risk.'),
    ('The trial enrolled 1800 patients between 2015 and 2018 [1].', 'From 2015 to 2018 we enrolled 1800 patients.'),
    ('A cohort of 1650 nurses was followed [1].', 'We followed 1650 nurses from 2004.'),
    ('Higher interest rates reduce borrowing by households [1].', 'Lower interest rates increase borrowing by households.'),
    ('A weaker currency raises export volumes [1].', 'A stronger currency reduces export volumes.'),
    ('Tariffs raise domestic prices of imported steel [1].', 'Removing tariffs lowers domestic prices of imported steel.'),
    ('Trade liberalisation lowers consumer prices [1].', 'Trade barriers raise consumer prices, while liberalisation lowers them.'),
    ('Inflation erodes real wages [1].', 'Inflation reduces the purchasing power of wages.'),
    ('Expansionary fiscal policy increases aggregate demand [1].', 'Contractionary fiscal policy decreases aggregate demand.'),
    ('Monetary tightening reduces inflation [1].', 'Monetary easing increases inflation.'),
    ('Unemployment falls when output grows [1].', 'When output grows, unemployment declines.'),
    ('GDP grew by 3.5% in 2019 [1].', 'GDP growth in 2019 was 3.5 per cent.'),
    ('The deficit reached 4.5% of GDP [1].', 'The fiscal deficit was 4.5 percent of gross domestic product.'),
    ('Real GDP per capita rose from $12,000 to $15,000 [1].', 'Real GDP per capita increased from US$12,000 to US$15,000.'),
    ('A price ceiling reduces the quantity supplied [1].', 'Raising the price ceiling increases the quantity supplied.'),
    ('Subsidies increase output of wheat [1].', 'The withdrawal of subsidies decreases output of wheat.'),
    ('Higher taxes on tobacco reduce cigarette consumption [1].', 'Lower taxes on tobacco increase cigarette consumption.'),
    ('Firms in perfect competition cannot earn supernormal profits in the long run [1].', 'Firms in perfect competition earn supernormal profits in the short run.'),
    ('Central banks do not set fiscal policy [1].', 'Central banks set monetary policy.'),
    ('The money supply grew by 2000 crore [1].', 'In 2020 the money supply grew by Rs 2,000 crore.'),
    ('Output per worker rose by 1600 dollars [1].', 'In 2005 output per worker rose.'),
    ('Inequality fell in 1995 [1].', 'Over 1990-99 inequality fell.'),
    ('Growth slowed in 2009 [1].', 'Growth slowed during 2008/09.'),
    ('Wages rose in 2017 [1].', 'Wages rose throughout FY2016-17 and 2018.'),
    ('Employment grew in 2012 [1].', 'Employment grew in the years 2010 through 2014.'),
    ('The revolt of 1857 shook British rule [1].', 'The Indian Rebellion began in May 1857.'),
    ('The famine of 1943 killed millions in Bengal [1].', 'The Bengal famine (1943-44) killed millions.'),
    ('Railways expanded in 1870 [1].', 'Railway mileage expanded rapidly in the period 1860 to 1880.'),
    ('In 1789 revolutionaries stormed the Bastille [1].', 'On 14 July 1789 a crowd stormed the Bastille.'),
    ('The army of 1600 men marched north [1].', 'In 1642 an army of sixteen hundred men marched north.'),
    ('A force of 2000 cavalry attacked [1].', 'In 1704 the cavalry attacked.'),
    ('The Mughal army did not capture the fort [1].', 'The Maratha army captured the fort.'),
    ('Napoleon did not invade Britain [1].', 'Napoleon invaded Russia.'),
    ('The British did not abolish the zamindari system [1].', 'Independent India abolished the zamindari system.'),
    ('Land revenue demands increased under Cornwallis [1].', 'Cornwallis fixed land revenue, and peasant indebtedness rose.'),
    ('The Black Death reduced the population of Europe [1].', "The Black Death killed a third of Europe's population, and wages rose."),
    ('Enclosure reduced common land available to villagers [1].', 'Enclosure increased the area of private farmland and took common land from villagers.'),
    ('Industrialisation increased urban populations in England [1].', 'Rural populations in England declined as industrialisation drew workers to towns.'),
    ('The decline of Mughal power increased regional autonomy [1].', 'As Mughal power weakened, regional states gained autonomy.'),
    ('The treaty proved a turning point [1].', 'The treaty may have marked a turning point.'),
    ('The reform proved short-lived [1].', 'The reform might not last.'),
    ('A catalyst lowers the activation energy of the reaction [1].', 'Catalysts increase reaction rates by lowering activation energy.'),
    ('Increasing temperature increases the rate of reaction [1].', 'Decreasing temperature decreases the rate of reaction.'),
    ('Adding an inert gas at constant volume does not shift the equilibrium [1].', 'Adding an inert gas at constant pressure shifts the equilibrium.'),
    ('Noble gases do not form compounds readily [1].', 'Halogens form compounds readily.'),
    ('Ionic compounds do not conduct electricity in the solid state [1].', 'Ionic compounds conduct electricity in the molten state.'),
    ('The solution had a concentration of 0.1 M [1].', 'A 100 mM solution was prepared.'),
    ('Water boils at 373 K [1].', 'Water boils at 100 °C.'),
    ('The reaction was cooled to -20 °C [1].', 'The reaction was cooled to −20 °C.'),
    ('Yield increased with temperature up to 80 °C [1].', 'Above 80 °C the yield decreased.'),
    ('Electronegativity increases across a period [1].', 'Electronegativity decreases down a group.'),
    ('Atomic radius decreases across a period [1].', 'Atomic radius increases down a group.'),
    ('Branching lowers the boiling point of alkanes [1].', 'Longer chains raise the boiling point of alkanes.'),
    ('Hydrogen bonding raises the boiling point of alcohols [1].', 'Ethers, which lack hydrogen bonding, have lower boiling points than alcohols.'),
    ('Electron-withdrawing groups increase the acidity of phenols [1].', 'Electron-donating groups decrease the acidity of phenols.'),
    ('The pH fell from 7 to 5 [1].', 'The pH dropped from 7 to 5.'),
    ('The sample contained 5 mg of copper [1].', 'Copper content was 5.0 mg.'),
    ('Benzene does not undergo addition reactions easily [1].', 'Alkenes undergo addition reactions easily.'),
    ('Ethanol is miscible with water [1].', 'Hexane is not miscible with water.'),
    ('Gold does not react with hydrochloric acid [1].', 'Zinc reacts with hydrochloric acid.'),
    ('The polymer degrades above 300 °C [1].', 'The polymer does not degrade below 300 °C.'),
    ('Enzymes increase the rate of hydrolysis [1].', 'Denatured enzymes decrease the rate of hydrolysis.'),
    ('Inhibitors reduce enzyme activity [1].', 'Activators increase enzyme activity.'),
]

FRESH_CHANGES = [
    'The pH fell from 7 to 5, a 28.6% decrease.',
    'Systolic pressure fell from 150 to 135 mmHg, a 10% reduction.',
    'GDP grew from 2.0 to 2.4 trillion dollars, a 20% increase.',
    'The population rose from 1.2 to 1.5 billion, a 25% increase.',
    'Exports rose from 50 to 75 crore, a 50% rise.',
    'The share of urban dwellers rose from 20% to 30%, an increase of 10 percentage points.',
    'Literacy rose from 18% to 74%, an increase of 56 percentage points.',
    'The yield increased from 60% to 90%, a 30% improvement.',
    'Output rose from 100 to 150 units, a 50% increase over the base year.',
    'Output rose from 100 to 150, an increase of 50% in absolute terms.',
    'Revenue rose from 400 to 500, a 25% jump.',
    'The index moved from 100 to 80, a 20% fall.',
    'Prices rose from 200 to 300, an increase of 50% in nominal terms.',
    'Wages rose from 100 to 120, a 5% increase in real terms.',
    'Cases fell from 1000 to 500, a 50% drop in incidence.',
    'The dose was reduced from 40 to 20 mg, a 50% reduction.',
    'Enrolment grew from 200 to 400, a 100% increase, doubling capacity.',
    'The money supply increased from 500 to 600, a 20% expansion.',
    'Concentration fell from 0.8 to 0.4 mol/L, a 50% decrease.',
    'The rate constant increased from 2 to 8, a 300% increase.',
    'Sales rose from 10 to 12 lakh, a 20% rise.',
    'Income rose from 1,00,000 to 1,50,000, a 50% increase.',
    'Unemployment rose from 5 to 7 percent, an increase of 2 percentage points.',
    'Inflation rose from 4 to 6, an increase of 2 percentage points.',
    'The count rose from 3 to 4, a 33% increase.',
    'Mortality fell from 30 to 20 per 1000, a 33% reduction.',
    'The exchange rate moved from 60 to 75 rupees per dollar, a 20% depreciation of the rupee.',
    'The rupee fell from 60 to 75 per dollar, a 20% decline.',
    'Bond yields rose from 4% to 5%, a 1% increase.',
    'The workforce grew from 80 to 100, a 25% increase in headcount.',
    'Tumour volume fell from 200 to 100 mm3, a 50% shrinkage.',
    'Heart rate increased from 60 to 90 bpm, a 50% increase in cardiac output.',
    'The value of the portfolio fell from 1000 to 800, a 20% loss.',
    'Membership grew from 100 to 400, a 300% increase over the decade.',
    'Output grew from 100 to 200, a 7.2% increase each year for ten years.',
    'Output grew from 100 to 200, a 7% rise per annum.',
    'Deposits grew from 1000 to 1210, a 10% increase compounded yearly.',
    'The price rose from 50 to 60, an increase of 20% (before tax).',
    'Supply rose from 100 to 130, a 30% increase that lowered prices.',
    'The stock fell from 80 to 40, a 50% decline in its market value.',
    'HbA1c fell from 9 to 7, a 22% reduction.',
    'Patients increased from 200 to 260, a 30% rise in caseload.',
]

FRESH_TABLES = [
    [['Group', 'Patients'], ['Treatment', '120'], ['Control', '118'], ['Total', '238']],
    [['Cause of death', 'Deaths'], ['Heart disease', '300'], ['Cancer', '250'], ['Total', '550']],
    [['Item', 'Amount (Rs crore)'], ['Tax revenue', '500'], ['Non-tax revenue', '100'], ['Total', '600']],
    [['Item', 'Amount'], ['Receipts', '1000'], ['Payments', '600'], ['Total', '400']],
    [['Item', 'Cash flow'], ['Inflow', '1000'], ['Outflow', '600'], ['Total', '400']],
    [['Account', 'Amount'], ['Assets', '900'], ['Liabilities', '400'], ['Total', '500']],
    [['Component', 'Mass (g)'], ['Reactant A', '10'], ['Reactant B', '5'], ['Total', '15']],
    [['Element', 'Mass'], ['Carbon', '12'], ['Oxygen', '32'], ['Total', '44']],
    [['Sector', 'Share of GDP (%)'], ['Agriculture', '18'], ['Industry', '28'], ['Services', '55'], ['Total', '100']],
    [['Region', 'Population (millions)'], ['North', '10.2'], ['South', '8.1'], ['Total', '18.3']],
    [['Region', 'Households (in hundreds)'], ['North', '12'], ['South', '8'], ['East', '7'], ['Total', '28']],
    [['Condition', 'Patients'], ['Diabetes', '40'], ['Hypertension', '55'], ['Total', '70']],
    [['Adverse event', 'Participants'], ['Nausea', '20'], ['Headache', '15'], ['Total', '28']],
    [['Crop grown', 'Households'], ['Rice', '80'], ['Wheat', '60'], ['Total', '100']],
    [['Source of credit', 'Respondents'], ['Bank', '50'], ['Moneylender', '40'], ['Total', '70']],
    [['Year', 'Revenue'], ['2019', '100'], ['2020', '120'], ['Total', '220']],
    [['Item', 'Cost'], ['Land', '500'], ['Buildings', '300'], ['Total', '800']],
    [['Item', 'Revenue'], ['Product A', '500'], ['Product B', '300'], ['Returns and allowances', '100'], ['Total', '700']],
    [['Item', 'Amount'], ['Opening stock', '100'], ['Purchases', '400'], ['Closing stock', '150'], ['Total', '350']],
    [['Item', 'Income'], ['Wages', '500'], ['Rent', '200'], ['Total', '700']],
    [['Item', 'Budget'], ['Allocated', '1000'], ['Spent', '700'], ['Total', '300']],
    [['Item', 'Energy (kJ)'], ['Bonds broken', '500'], ['Bonds formed', '700'], ['Total', '-200']],
    [['Item', 'Number'], ['Born', '100'], ['Died', '40'], ['Total', '60']],
    [['Particulars', 'Amount'], ['Gross profit', '800'], ['Operating costs', '300'], ['Total', '500']],
    [['Item', 'Marks'], ['Theory', '70'], ['Practical', '30'], ['Total', '100']],
    [['Country', 'Emissions (Gt)'], ['A', '5'], ['B', '3'], ['C', '2'], ['Total', '11']],
    [['Item', 'Consumption (TWh)'], ['A', '5'], ['B', '3'], ['C', '2'], ['Total', '11']],
    [['Item', "Area ('000 ha)"], ['A', '5'], ['B', '3'], ['Total', '9']],
    [['Item', 'Cost (Rs.)'], ['A', '1,00,000'], ['B', '50,000'], ['Total', '1,50,000']],
    [['Occupation', 'Workers'], ['Farming', '50'], ['Weaving', '30'], ['Total', '60']],
    [['Drug', 'Users'], ['Aspirin', '50'], ['Statin', '30'], ['Total', '60']],
]

FRESH_NOTES = [
    ('The supplied notes describe a 21st-century clinic with 40 beds.', '40 beds'),
    ('According to the student notes, the clinic opens at 14:00.', 'clinic opens 2 pm'),
    ('According to the student notes, the clinic opens at 2:30 pm.', 'clinic opens 14:30'),
    ('According to the supplied data, the mass is 1500 g.', 'mass 1.5 kg'),
    ('According to the supplied data, the volume is 250 mL.', 'volume 0.25 litres'),
    ('According to the supplied data, revenue was 4500000.', 'revenue 45 lakh'),
    ('According to the supplied data, revenue was 4500000.', 'revenue 4.5m'),
    ('According to the supplied data, the dose is 500 mg.', 'dose 0.5gm'),
    ('According to the supplied data, the duration is 90 minutes.', 'duration 1.5 hours'),
    ('According to the supplied data, the duration is 120 minutes.', 'duration 2hrs'),
    ('According to the supplied data, the distance is 1500 metres.', 'distance 1.5 kms'),
    ('According to the supplied data, the sample had 1200 cells.', '1.2 thousand cells'),
    ('According to the supplied data, there were 1500 cells.', '1.5e3 cells'),
    ('According to the supplied data, the firm employs 1500 workers.', 'employs 1 500 workers'),
    ('The given data show that COVID-19 affected 40 patients.', '40 patients had covid'),
    ('The provided data concern 40 firms listed on the NIFTY 50.', '40 firms'),
    ('According to the student notes, the 1947 partition displaced 40 families.', '40 families displaced at partition'),
    ('According to the student notes, the survey ran in FY 2023-24 with 40 firms.', '40 firms surveyed'),
    ('The given records indicate that 35 patients were over 60.', '35 patients aged above sixty'),
    ('According to the supplied data, the solution is 100 mM.', '0.1 M solution'),
    ('According to the supplied data, water was heated to 373 K.', 'heated to 100 C'),
    ('According to the supplied data, the loan was 250000 rupees.', 'loan 2.5L'),
    ('According to the supplied data, the cost is 30000000.', 'cost 3 cr'),
    ('According to the supplied data, the trial lasted 84 days.', 'trial lasted 12 weeks'),
    ('According to the supplied data, the reaction took 1800 seconds.', 'reaction took 30 min'),
    ('According to the supplied notes, the 1857 revolt involved 300 sepoys.', '300 sepoys'),
    ('The supplied data for the 2011 census list 450 villages.', '450 villages'),
    ('According to the student notes, the ward had 24 beds on the 12th floor.', '24 beds, twelfth floor'),
    ('We recorded 36 readings.', '36 readings'),
    ('In the given data, ISO 9001 certification covers 25 plants.', '25 plants certified'),
    ('According to the supplied data, the rate was 12 per 1000.', 'rate 1.2%'),
    ('Our survey of the literature covers 45 studies.', 'topic: inflation, 2010-2020'),
    ('Our records of the period begin in the 1760s.', 'topic on industrial revolution'),
    ('The given data structure stores 128 keys per node.', 'explain b trees'),
    ('Given data from 64 sensors, the model predicts faults.', 'explain predictive maintenance'),
]


@pytest.mark.parametrize("claim,quote", FRESH_PAIRS)
def test_fresh_faithful_claims_pass(claim, quote):
    assert cg.conflict(claim, quote, {"passage": quote}) == ""


@pytest.mark.parametrize("s", FRESH_CHANGES)
def test_fresh_valid_changes_pass(s):
    assert kg.change_issue(s) == ""


@pytest.mark.parametrize("rows", FRESH_TABLES)
def test_fresh_valid_totals_pass(rows):
    assert kg.total_issue(rows) == ""


@pytest.mark.parametrize("s,notes", FRESH_NOTES)
def test_fresh_supplied_figures_pass(s, notes):
    assert kg.invented_student_figure(s, notes) == ""


@pytest.mark.parametrize("claim,quote", [
    ("Insulin raises blood glucose in diabetic patients [1].", "Insulin lowers blood glucose in diabetic patients."),
    ("Tight monetary policy increases borrowing by households [1].",
     "Tight monetary policy reduces borrowing by households."),
    ("The vaccine does not protect against influenza A [1].", "The vaccine protects against influenza A."),
    ("Ionic compounds do not conduct electricity in the molten state [1].",
     "Ionic compounds conduct electricity in the molten state."),
    ("The revolt of 1867 shook British rule [1].", "The Indian Rebellion began in May 1857."),
    ("The trial proves that the drug lowers mortality [1].", "The drug may lower mortality."),
    ("The incidence was 2 per 1,000 person-years [1].", "The incidence was 2 per 100,000 person-years."),
    ("The incidence was 5 per 1,000 person-years [1].", "The incidence was 200 per 100,000 person-years."),
])
def test_fresh_defects_are_still_refused(claim, quote):
    assert cg.conflict(claim, quote, {"passage": quote})


@pytest.mark.parametrize("s", ["The treaty proved a turning point.", "The drug proved fatal in overdose.",
                               "Proven reserves of coal lie in Jharkhand."])
def test_prove_meaning_turned_out_is_not_certainty(s):
    assert cg.certainty(s) == ""


@pytest.mark.parametrize("aim", ["estimate", "compare", "determine the prevalence of", "discuss", "trace",
                                 "better understand", "shed light on", "quantify", "elucidate"])
def test_descriptive_aims_are_not_proposals(aim):
    quote = f"This study aims to {aim} prescribing patterns in hospitals."
    assert entailment.practice_shift("Hospitals commonly use electronic prescribing [1].", quote) == ""


@pytest.mark.parametrize("aim", ["develop", "design", "propose", "reduce", "optimise"])
def test_intervention_aims_are_still_proposals(aim):
    quote = f"This study aims to {aim} electronic prescribing in hospitals."
    assert entailment.practice_shift("Hospitals commonly use electronic prescribing [1].", quote)


@pytest.mark.parametrize("caption", ["Pathway of measured data in a hospital information system",
                                     "Flow of recorded data through the civil registration system",
                                     "How observed values enter a regression",
                                     "Data obtained from patients enters the registry"])
def test_fresh_diagram_captions_pass(caption):
    assert kg.observed_caption(caption, "flow") == ""
    assert kg.observed_caption(caption, "bar")


@pytest.mark.parametrize("value,meaning", [
    (20, "Probability sample of households"), (5, "Probability (%)"), (-0.2, "Probability difference"),
    (30, "Observations used to estimate probability"), (200, "Monte Carlo runs per probability"),
    (4, "Elasticity of demand with respect to probability"), (10, "Years over which probability applies"),
    (50, "Probability of default in basis points"), (-1.5, "Probit of probability"),
])
def test_fresh_non_probability_inputs_pass(value, meaning):
    assert analysis_validity.issue(one(value, meaning)) == ""


@pytest.mark.parametrize("rows", [
    [["Item", "Cost"], ["Land", "500"], ["Buildings", "300"], ["Fittings", "200"], ["Total", "1100"]],
    [["Group", "Participants"], ["Treatment", "120"], ["Control", "118"], ["Total", "250"]],
    [["Item", "Amount"], ["Rent", "1000"], ["Power", "600"], ["Water", "300"], ["Total", "2100"]],
])
def test_fresh_wrong_totals_are_still_refused(rows):
    assert kg.total_issue(rows)


@pytest.mark.parametrize("s,notes", [
    ("According to the student notes, the clinic has 60 beds.", "clinic has 40 beds"),
    ("According to the supplied data, the duration is 75 minutes.", "duration 1.5 hours"),
    ("The user-supplied data lists 57 households on the 12th floor.", "I counted 42 households"),
])
def test_fresh_invented_figures_are_still_refused(s, notes):
    assert kg.invented_student_figure(s, notes)


# ------------------------------------------------------------------ residual repairs

@pytest.mark.parametrize("text", ["The tank holds 234.5 litres.", "Values 7, 2.5 and 9.",
                                  "A value of 234.5 was assumed for the tariff."])
def test_coincidental_decimals_are_not_rewritten(text):
    old = 2.5 if "2.5 " in text else 234.5
    assert moved(old, old + 1, text) == text


def test_share_is_not_confused_with_the_same_digits_in_percent():
    assert moved(0.25, 0.4, "The output value is 0.25%.") == "The output value is 0.25%."
    assert moved(0.25, 0.4, "The output value is 25.0%.") == "The output value is 40.0%."
    assert moved(0.25, 0.4, "Here b = 0.25.") == "Here b = 0.40."


@pytest.mark.parametrize("s,fixed", [
    ("Demand grew from 200 to 250 an increase of 50%.", "Demand grew from 200 to 250."),
    ("Demand grew from 200 to 250 which is an increase of 50%.", "Demand grew from 200 to 250."),
    ("Demand grew from 200 to 250 units an increase of 50%.", "Demand grew from 200 to 250 units."),
    ("Demand grew from 200 to 250 (an increase of 50%).", "Demand grew from 200 to 250."),
    ("Demand grew from 200 to 250, an increase of 50%, last spring.", "Demand grew from 200 to 250, last spring."),
])
def test_trim_change_leaves_a_clean_sentence(s, fixed):
    assert guard_repair.trim_change(s) == fixed


@pytest.mark.parametrize("s,fixed", [
    ("Filters definitely can reduce turbidity.", "Filters may reduce turbidity."),
    ("Filters definitely will reduce turbidity.", "Filters may reduce turbidity."),
    ("Filters can definitely reduce turbidity.", "Filters may reduce turbidity."),
    ("Filters definitely do reduce turbidity.", "Filters may reduce turbidity."),
    ("Filters definitely have reduced turbidity.", "Filters may have reduced turbidity."),
    ("The filter definitely has spare capacity.", "The filter may have spare capacity."),
    ("The filter definitely is effective.", "The filter may be effective."),
    ("Filters definitely should reduce turbidity.", ""),
    ("Filters definitely not only reduce turbidity.", ""),
    ("This is definitely the cause.", "This may be the cause."),
    ("The data proves that filters work.", "The data suggests that filters work."),
])
def test_soften_leaves_a_grammatical_sentence(s, fixed):
    assert guard_repair.soften(s) == fixed
