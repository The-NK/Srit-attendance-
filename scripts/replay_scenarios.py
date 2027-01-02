"""Reconstructed full-path scenarios for the historical anchors.

Each scenario drives the production route with the reconstructed circuit breaker case study and
injects the defect class of one historical incident. Results are reconstructed integration
evidence. None of them shows that the original incident would have passed.
"""

import copy
import json
import re
from fractions import Fraction

from scripts import replay_content as content
from scripts.replay_flow import Author, Flow, norm

# Independent control values, computed with exact arithmetic.
UP = Fraction(10) / (1000 * Fraction(1, 2))
CYCLE = UP + 5
SHARE = Fraction(1, 2) * UP / CYCLE


class Run:
    def __init__(self, client, other, author, inject=None, adapter=None):
        self.client, self.other, self.author = client, other, author
        author.prepare()
        self.flow = Flow(client, adapter or author, author.ledger, notes=author.notes)
        self.flow.inject = inject
        self.record = dict(case=author.case, steps={}, seconds=0.0)

    def __enter__(self):
        self._iso = self.flow.isolated()
        self._iso.__enter__()
        self.flow.draft()
        return self

    def __exit__(self, *exc):
        return self._iso.__exit__(*exc)

    def submit(self, background=False, **extra):
        (self.flow.job if background else self.flow.submit)(**extra)
        self.record["seconds"] = round(self.record["seconds"] + self.flow.elapsed, 2)
        self.record.setdefault("submissions", []).append(dict(status=self.flow.status, code=self.code()))
        return self.flow.status

    def code(self):
        m = re.search(r'"code": "([A-Z_]+)"', json.dumps(self.flow.body)) if self.flow.status != 200 else None
        return m[1] if m else ""

    def step(self, n, text):
        self.record["steps"][str(n)] = text

    def why(self):
        return json.dumps(dict(status=self.flow.status, body=str(self.flow.body)[:500],
                               violations=self.author.violations[:4], events=self.flow.events[-6:],
                               calls=[c["kind"] for c in self.author.calls][-40:]), default=str)

    def ok(self):
        assert not self.author.violations, self.why()
        assert self.flow.status == 200, self.why()
        assert self.flow.flags and all(on for _, on in self.flow.flags), "V15.1 pipeline was not active"
        return self.flow.body["reportPlan"]

    def failed(self):
        assert not self.author.violations, self.why()
        assert self.flow.status != 200, "a persistently invalid report was published"
        self.flow.assert_unpublished()
        return self.code()

    def exports(self, present=(), absent=()):
        from scripts.replay_recorded import audit_export

        pdf, docx = self.flow.download(self.other)
        assert pdf["pages"] == 9
        for name, doc in (("pdf", pdf), ("docx", docx)):
            assert not audit_export(doc["text"]), (name, audit_export(doc["text"]))
            flat = norm(doc["text"])
            for s in ("5.02", "0.02", *present):
                assert norm(s) in flat, f"{name} lacks {s!r}"
            for s in absent:
                assert norm(s) not in flat, f"{name} still holds {s!r}"
        self.record["exports"] = dict(pdfPages=pdf["pages"], docxTables=docx["tables"], docxImages=docx["images"],
                                      otherUserDenied=self.other is not None)
        return pdf, docx

    def done(self):
        f = self.flow
        self.record.update(logicalCalls=len(self.author.calls), adapterCalls=f.wire, physicalCalls=0,
                           builds=f.builds, submissionCount=f.submissions,
                           trace=[[e[0], str(e[1])[:160]] for e in f.events])
        if f.verdict:
            self.record["ledger"] = (f.verdict.get("findingLedger") or {}).get("resolved")
        return self.record


# ------------------------------------------------------------------ helpers

def blocks(plan, chapter):
    return next(b for name, _, b in plan["body"] if chapter in name)


def prose(plan):
    return " ".join(b[1] for _, _, group in plan["body"] for b in group if b[0] == "p")


def swap(plan, old, new):
    for _, _, group in plan["body"]:
        for i, b in enumerate(group):
            if b[0] == "p" and old in b[1]:
                group[i] = type(b)(("p", b[1].replace(old, new), *b[2:]))
                return plan
    raise AssertionError(f"{old!r} is not in the plan")


def put(author, section, index, sentence):
    author.prose[section][index] = sentence
    author.pinned.add(sentence)


def defect(author, section, index, sentence, repairs, message, category="technical error", **extra):
    put(author, section, index, sentence)
    author.defects[sentence] = dict(category=category, message=message, **extra)
    author.repairs[sentence] = list(repairs)


def rounds(author):
    """Section ids read in each review round."""
    out = {}
    for r in author.reviewed:
        out.setdefault(r["snapshot"], []).extend(r["sections"])
    return [sorted(v) for v in out.values()]


def section_of(author, text):
    for c in author.calls:
        if c["kind"] == "review":
            for sid, s in c["payload"]["sections"].items():
                if any(isinstance(t, str) and norm(text) in norm(t) for t in s["blocks"].values()):
                    return sid
    raise AssertionError(text)


def check_values(plan):
    steps = {s["symbol"]: s["value"] for s in plan["academicPlan"]["analysis"]["steps"]}
    assert abs(steps["tToOpen"] - float(UP)) < 1e-9 and abs(steps["totalCycle"] - float(CYCLE)) < 1e-9
    assert steps["reqSaved"] == 5000 and abs(steps["okShare"] - float(SHARE)) < 1e-9


def selective(run, changed, untouched="s4.0"):
    seen = rounds(run.author)
    assert len(seen) >= 2, seen
    later = set().union(*map(set, seen[1:]))
    assert changed in later and untouched not in later, seen
    run.record["reviewRounds"] = seen
    run.step(6, f"re-reviewed {sorted(later)}; {untouched} reused from the first round")


# ------------------------------------------------------------------ control

def control(client, other=None):
    with Run(client, other, Author("control")) as r:
        r.submit()
        plan = r.ok()
        check_values(plan)
        assert not r.author.rejections
        r.exports(present=("Successful share of offered requests",))
        r.step(1, "independent Fraction values 1/50 s, 251/50 s, 5000, 1/502 match the exported plan")
        return r.done()


def strict(client, other=None):
    """Freeze one recovery run into a cassette, then replay it strictly in a fresh draft."""
    from scripts import strict_replay as sr

    a = e_author("live9e-strict")
    rec = sr.Recorder("live9e-strict", a, "reconstructed")
    with Run(client, other, a, adapter=rec) as first:
        first.submit()
        first.ok()
    rec.entries[0].provenance = "recorded"
    cassette = rec.cassette()
    with Run(client, other, Author("live9e-strict"), adapter=cassette) as r:
        r.submit()
        check_values(r.ok())
        summary = cassette.finish()
        r.exports()
        out = r.done()
        out.update(logicalCalls=summary["calls"], provenance=summary["provenance"])
        return out


# ------------------------------------------------------------------ INC-00

CLAIM = "Adding the breaker raised throughput by 37%."
CLAIM2 = "The same deployment showed a throughput gain of 37%."
NOTES = ("Method: counted refused calls in the lab log. Dataset: one afternoon of checkout traffic on the lab "
         "bench. Results: the student observed 42 refused calls during the outage.")
OBSERVED = "The student observed 42 refused calls during the outage."
PUBLISHED_Q = "In the evaluated prototype the adaptive window reduced latency by 18%."
PUBLISHED = "In the evaluated prototype the adaptive window reduced latency by 18% [3]."


def extend_source(author, n, sentence):
    entry = author.ledger["entries"][n - 1]
    old = entry["passage"]
    entry["passage"] = old.rstrip() + " " + sentence
    tail = old.rstrip()[-60:]
    reading = author.ledger["reading"]
    assert tail in reading
    author.ledger["reading"] = reading.replace(tail, tail + " " + sentence, 1)


def inc00_author(case):
    a = Author(case)
    a.notes = NOTES
    extend_source(a, 3, PUBLISHED_Q)
    a.cited[PUBLISHED] = (3, PUBLISHED_Q)
    put(a, "Scope", 0, PUBLISHED)
    put(a, "Case study overview", 3, OBSERVED)
    return a


def inc00_inject(plan):
    swap(plan, content.PROSE["Results & Benefits"][2], CLAIM)
    swap(plan, content.PROSE["Conclusion"][1], CLAIM2)
    group = blocks(plan, "Challenges")
    i = next(i for i, b in enumerate(group) if b[0] == "table")
    group[i] = ("table", [["Setting", "Throughput gain (%)"], ["Breaker on the checkout path", "37"],
                             ["Breaker on the payment path", "29"], ["Breaker on the shipping path", "24"]],
                [0.6, 0.4], "Throughput gain of 37% with the breaker")
    group = blocks(plan, "Results")
    i = next(i for i, b in enumerate(group) if b[0] == "fig")
    group[i] = ("fig", "bar", "Throughput gain by setting.", dict(
        title="Throughput gain (%)", unit="%", basis="illustrative",
        dataExplanation="Throughput gain for each setting.", bars=[["With breaker", 37], ["Half", 20], ["None", 5]],
        highlight=0))
    return plan


def inc00_clean(r):
    plan = r.ok()
    check_values(plan)
    flat = json.dumps(plan["body"])
    assert not re.search(r"\b37\b", prose(plan)) and "Throughput gain of" not in flat and "by setting" not in flat
    assert "Test required" in flat and '"bar"' not in flat
    assert "42 refused calls" in flat and "18%" in flat
    r.exports(present=("42 refused calls", "reduced latency by 18%", "Test required"), absent=("by 37%", "gain of 37%", "Throughput gain by setting"))
    return plan


def inc00(client, other=None):
    a = inc00_author("INC-00")
    with Run(client, other, a, lambda p, n: inc00_inject(p)) as r:
        r.submit()
        inc00_clean(r)
        rej = [e for e in r.flow.events if e[0] == "performance-rejected"]
        assert len(rej) == 1 and "37 %" in rej[0][1] and len(rej[0][2]) >= 3, rej
        assert r.flow.submissions == 1 and r.flow.builds == 1
        r.record["rejection"] = rej[0]
        r.step(2, f"{rej[0][1]} at {rej[0][2]}")
        r.step(5, "paragraph, table, chart and conclusion withdrawn in the first submission")
        r.step(7, "PDF and DOCX lack 37% and keep the student observation and the published 18%")
        return r.done()


def inc00_resume(client, other=None):
    a = inc00_author("INC-00-resume")
    a.outage = lambda kind, n: "AI_BUDGET_EXCEEDED" if kind == "review" else ""
    with Run(client, other, a, lambda p, n: inc00_inject(p)) as r:
        r.submit()
        code = r.failed()
        saved = r.flow.saved()
        assert "validated_plan" in saved, list(saved)
        r.step(3, f"interrupted with {code}; nothing published")
        r.record["savedKeys"] = sorted({k.split(":")[0] for k in saved})
        r.record["savedStillHoldsClaim"] = CLAIM in json.dumps(saved["validated_plan"])
        assert r.client.get(r.flow.base + "/render-pdf/jobs").json()["resumable"]
        if other is not None:
            other.post("/api/tools/assignments/drafts", json={"reportType": "caseStudy"})
            assert other.post(r.flow.base + "/render-pdf/start", json={"action": "generate"}).status_code in (403, 404)
        a.outage = None
        before = len(a.calls)
        r.submit(background=True)
        inc00_clean(r)
        again = [c["kind"] for c in a.calls[before:]]
        assert r.flow.builds == 1 and not {"plan", "writing", "outline"} & set(again), again
        r.step(6, "explicit Resume reused research, plan and written sections")
        return r.done()


def stuck(plan):
    """A claim that overlaps a student-supplied quantity cannot be withdrawn automatically."""
    return swap(plan, content.PROSE["Results & Benefits"][2], "The breaker raised throughput by 42%.")


def inc00_interrupted(client, other=None):
    """The job stops as the claim is rejected, so the checkpoint still holds the rejected plan."""
    a = inc00_author("INC-00-rejected-resume")
    with Run(client, other, a, lambda p, n: inc00_inject(p)) as r:
        r.flow.interrupt = True
        r.submit(background=True)
        r.failed()
        assert CLAIM in json.dumps(r.flow.saved()["validated_plan"])
        r.step(3, "job interrupted at rejection; the rejected plan stayed private in the checkpoint")
        r.submit(background=True)
        inc00_clean(r)
        assert r.flow.builds == 1 and a.count["plan"] == 1
        r.step(6, "explicit Resume healed the saved plan without rebuilding")
        return r.done()


def inc00_auto(client, other=None, persistent=False):
    a = inc00_author("INC-00-exhaust" if persistent else "INC-00-auto")
    a.notes += " The student also noted that 42% of the refused calls came from one client."
    with Run(client, other, a, lambda p, n: stuck(p) if persistent or n == 1 else p) as r:
        r.submit()
        if persistent:
            assert r.code() == "PERFORMANCE_EVIDENCE_REQUIRED"
            code = r.failed()
            assert r.flow.builds <= 2
            r.step(8, f"{code} after {r.flow.builds} builds")
            for _ in range(4):
                r.submit()
                last = r.failed()
                if last == "RECOVERY_EXHAUSTED":
                    break
            assert last == "RECOVERY_EXHAUSTED", last
            r.step(3, "nothing published; repeated resubmission ends in RECOVERY_EXHAUSTED")
        else:
            r.ok()
            assert r.flow.builds == 2 and a.count["plan"] == 1
            r.exports(absent=("throughput by 42%",))
            r.step(4, "the unwithdrawable claim was refused and its plan discarded")
            r.step(5, "automatic continuation rebuilt assembled content once and reused the plan")
        return r.done()


# ------------------------------------------------------------------ live9b

def b_author(case):
    a = Author(case)
    spec = content.corrected_spec()
    spec["assumptions"] += " The assumed response time of a served call is 0.2 s."
    a.plans[0]["analysis"] = spec
    a.accepted_specs = [spec]
    return a


B_CLAIM = "The breaker cut response time to 0.7 s and Figure 3 contrasts calls with and without it."


def live9b(client, other=None):
    from portal.pdf_engine import analysis_chain, independent_review as review, verified_analysis as va

    a = b_author("live9b")
    fig = next(s for s in content.PROSE["Results & Benefits"] if s.startswith("Figure 3"))

    def inject(plan, n):
        r.record["figuresBefore"] = review.figure_index(plan)
        return swap(plan, fig, B_CLAIM)

    with Run(client, other, a, inject) as r:
        r.submit()
        plan = r.ok()
        analysis = analysis_chain.solve(a.accepted_specs[0])
        assert not va.missing(plan, analysis, "caseStudy")
        assert "assumed response time of a served call is 0.2 s" in prose(plan)
        after = review.figure_index(plan)
        assert [v["caption"] for v in after.values()] == [v["caption"] for v in r.record["figuresBefore"].values()]
        for c in a.calls:
            if c["kind"] == "review":
                assert [v["caption"] for v in c["payload"]["figureIndex"].values()] == \
                    [v["caption"] for v in after.values()]
        rej = [e for e in r.flow.events if e[0] == "performance-rejected"]
        assert rej, r.why()
        r.step(2, f"{rej[0][1]} at {rej[0][2]}")
        r.step(5, "claim withdrawn; verified assumptions kept verbatim")
        r.step(6, f"{len(after)} figure identities kept and shown to every review batch")
        r.exports(present=("response time of a served call is 0.2 s", "Figure 3"), absent=("0.7 s",))
        return r.done()


GHOST = "Figure 7 details the fallback path used during an outage."


def live9b_ghost(client, other=None):
    """One sentence cites a figure the report does not contain. The engine withdraws it without a model."""
    from unittest.mock import patch
    from portal.pdf_engine import consistency_guards as kg, guard_repair

    a = b_author("live9b-ghost-figure")
    anchor = content.PROSE["Introduction"][3]
    a.learn(GHOST)
    seen, real = [], guard_repair.settle

    def settle(plan, d, sources, analysis, protected=(), shift=True):
        found = [f for f in kg.scan(plan, d, analysis, protected, guard_repair.known_evidence(d, sources, analysis))
                 if f[1] == "cross-reference"]
        changed = real(plan, d, sources, analysis, protected, shift)
        seen.extend((f, changed) for f in found)
        return changed

    with Run(client, other, a, lambda p, n: swap(p, anchor, anchor + " " + GHOST)) as r, \
            patch.object(guard_repair, "settle", settle):
        r.submit()
        plan = r.ok()
        assert len(seen) == 1, seen
        (key, category, message, proof), changed = seen[0]
        assert "Figure 7" in message and "has 3" in message and GHOST in proof and key in changed, seen
        r.step(2, f"{category} at {key}: {message}")
        assert "Figure 7" not in prose(plan) and anchor in prose(plan)
        assert not a.count["rewrite"] and not a.count["repair"] and r.flow.submissions == 1
        assert not any("Figure 7" in json.dumps(x["blocks"]) for x in a.reviewed)
        r.step(5, "the sentence was withdrawn deterministically before review; its neighbour stayed")
        r.exports(present=(anchor,), absent=("Figure 7", "fallback path used"))
        r.step(7, "neither PDF nor DOCX holds Figure 7")
        return r.done()


LONE = "Figure 7 details the fallback path that answers callers during an outage of the dependency."
LONE_BAD = "Figure 7 shows how a fallback path answers callers while the dependency is down."
LONE_FIX = "A fallback path can answer callers with a default reply while the dependency is unavailable."


def live9b_lone(client, other=None, good=True):
    """A paragraph holds only a dangling pointer. Withdrawing it would empty the block, so a model must rewrite it."""
    a = b_author("live9b-lone-figure" if good else "live9b-ghost-exhaust")
    a.learn(" ".join([LONE, LONE_BAD, LONE_FIX]))
    a.block_repairs.append(("Figure 7", [LONE_BAD, LONE_FIX] if good else [LONE_BAD]))

    def inject(plan, n):
        group = blocks(plan, "Introduction")
        assert not any(b[0] == "fig" for b in group)
        group.append(("p", LONE))
        return plan

    with Run(client, other, a, inject) as r:
        r.submit()
        asked = [row for kind, rows in a.rejections if kind == "rewrite" for row in rows.values()]
        assert any("points to Figure 7" in " ".join(row.get("problems", [])) for row in asked), r.why()
        refused = [row["previousAttemptRejected"] for row in asked if row.get("previousAttempt") == LONE_BAD]
        assert refused, r.why()
        r.step(4, "a reworded pointer to the same missing figure was refused: " + refused[0][:160])
        if not good:
            r.step(3, "nothing published")
            r.step(8, f"{r.failed()} after {len(a.calls)} calls")
            return r.done()
        plan = r.ok()
        found = [f for h in r.flow.verdict["history"] for f in h["findings"] if "Figure 7" in f["message"]]
        assert found and "Figure 7" not in prose(plan) and LONE_FIX in prose(plan), r.why()
        assert r.flow.submissions == 1
        r.step(2, f"{found[0]['category']} at {found[0]['block']}: {found[0]['message']}")
        r.step(5, "the paragraph was rewritten in the same submission")
        selective(r, found[0]["sectionId"])
        r.exports(present=(LONE_FIX,), absent=("Figure 7",))
        return r.done()


def live9b_missing(client, other=None):
    """A genuinely unreferenced figure is detected and bound."""
    from portal.pdf_engine import content_recovery

    a = b_author("live9b-missing-figure")
    fig = next(s for s in content.PROSE["Objective"] if s.startswith("Figure 2"))

    def inject(plan, n):
        swap(plan, fig, "")
        assert content_recovery.missing_figure_references(plan) == [2]
        return plan

    with Run(client, other, a, inject) as r:
        r.submit()
        plan = r.ok()
        assert not content_recovery.missing_figure_references(plan)
        r.exports(present=("Figure 2 shows the structure named in its caption",))
        r.step(2, "Figure 2 had no reference and was detected")
        return r.done()


# ------------------------------------------------------------------ live9c

C_BAD = "In the half-open state the breaker forwards every waiting call to the dependency at once."
C_GOOD = "In the half-open state the breaker admits only a small trial of traffic to test the dependency."
C_MSG = "The half-open state admits limited trial traffic, so forwarding every call is wrong."


def c_author(case, repairs):
    a = Author(case)
    defect(a, "Background", 10, C_BAD, repairs, C_MSG, stages=("review",), once=True)
    return a


def live9c(client, other=None):
    a = c_author("live9c", [C_BAD.replace("state the", "state, the"), C_GOOD])
    with Run(client, other, a) as r:
        r.submit()
        plan = r.ok()
        assert C_GOOD in prose(plan) and "every waiting call" not in prose(plan)
        assert len(a.raised) == 1 and r.flow.submissions == 1
        r.step(2, f"{C_MSG} at {a.raised[0][2]}")
        assert a.count["repair:" + C_BAD] == 2
        r.step(4, "a cosmetic edit was refused although the reviewer had turned lenient")
        r.step(5, "the statement was corrected in the same submission")
        selective(r, section_of(a, C_BAD))
        r.exports(present=(C_GOOD,), absent=("every waiting call",))
        return r.done()


def live9c_withdrawn(client, other=None):
    """When no usable repair arrives, the engine may withdraw the sentence but never publish it."""
    a = c_author("live9c-withdrawn", [C_BAD.replace("state the", "state, the")])
    with Run(client, other, a) as r:
        r.submit()
        plan = r.ok()
        assert "every waiting call" not in prose(plan)
        r.exports(absent=("every waiting call",))
        r.step(4, "repeated cosmetic repairs led to withdrawal of the disputed sentence")
        return r.done()


def live9c_exhaust(client, other=None):
    """Every sentence of one section is disputed and every repair is cosmetic."""
    a = Author("live9c-exhaust")
    msg = "The section omits the limits on traffic shape that its heading promises."
    for i, text in enumerate(a.prose["Scope"][1:], 1):
        defect(a, "Scope", i, text, [text], msg, category="missing analysis", stages=("review",), once=True)
    a.block_repairs.append(("", [lambda t: t]))
    with Run(client, other, a) as r:
        r.submit()
        code = r.failed()
        r.step(3, "nothing published")
        r.step(8, f"{code} after {len(a.calls)} calls")
        return r.done()


def conflict(settle):
    def hook(a, prompt, payload, n):
        out = a.on_review(prompt, payload, n)
        s = payload["sections"].get("s4.0")
        if s:
            again = (s.get("retry") or {}).get("conflictingVerdict")
            if again:
                a.count["conflict-retry"] += 1
            if not again or not settle:
                out["reviews"]["s4.0"]["verdict"] = "fail"
        return out
    return hook


def live9c_conflict(client, other=None, settle=True):
    a = Author("live9c-conflict" if settle else "live9c-conflict-exhaust")
    a.hooks["review"] = conflict(settle)
    with Run(client, other, a) as r:
        r.submit()
        assert a.count["conflict-retry"] >= 1
        if settle:
            r.ok()
            r.exports()
            r.step(5, "contradictory verdict settled by one targeted retry")
        else:
            r.step(8, f"unsettled contradictory verdict ended in {r.failed()}")
        return r.done()


# ------------------------------------------------------------------ live9d

HOLLOW = "However, the values are listed here."
OVER = "Engineers widely use an adaptive sliding data collection window to raise fault tolerance [3]."
D_BAD = "The share of time spent closed equals the share of offered requests that succeed in this model."
D_GOOD = content.PROSE["Results & Benefits"][4]
D_MSG = "The sentence equates the closed-time fraction with the success rate."


def d_author(case, good=True):
    a = Author(case)
    twin = copy.deepcopy(a.ledger["entries"][1])
    twin.update(citation=4, url="https://doi.org/10.9999/replay-duplicate", doi="10.9999/replay-duplicate")
    a.ledger["entries"].append(twin)
    a.ledger["sources"].append([a.ledger["sources"][1][0], twin["url"]])
    a.ledger["reading"] += "\n\nSource [4] abstract excerpt: " + twin["passage"]
    use = copy.deepcopy(a.plans[0]["sourceUse"][1])
    a.plans[0]["sourceUse"].append(dict(use, citation=4))
    a.plans[0]["sections"][0]["sources"] = list(a.plans[0]["sections"][0]["sources"]) + [4]

    full = " ".join(content.PROSE["Results & Benefits"][:6]).replace(D_GOOD, D_BAD)
    a.learn(full)
    a.block_repairs.append((HOLLOW, [HOLLOW + " They matter."] + ([full] if good else [])))
    a.cited[OVER] = content.CITED[content.C[10]]
    put(a, "Scope", 0, OVER)
    a.block_repairs.append((OVER, [(lambda t: t.replace(OVER, content.C[10])) if good else (lambda t: t)]))
    a.defects[D_BAD] = dict(category="misleading evidence", message=D_MSG, stages=("review",), once=True)
    a.repairs[D_BAD] = [D_GOOD]
    return a


def hollow(plan, n):
    group = blocks(plan, "Results")
    assert group[0][1].endswith("Results") and group[1][0] == "p"
    group[1] = ("p", HOLLOW)
    return plan


def live9d(client, other=None):
    from portal.pdf_engine import bibliography, evidence

    a = d_author("live9d")
    with Run(client, other, a, hollow) as r:
        r.submit()
        plan = r.ok()
        assert not bibliography.printed(evidence.references(plan))
        assert len(plan["refs"]) == 3
        text = prose(plan)
        assert HOLLOW not in text and OVER not in text and D_BAD not in text and len(a.raised) == 1
        r.record["rejections"] = [[f["category"], f["block"], f["message"][:200]]
                                  for h in r.flow.verdict["history"] for f in h["findings"]]
        cats = {x[0] for x in r.record["rejections"]}
        assert {"dangling reference", "incomplete section", "misleading evidence"} <= cats, cats
        assert any("established practice" in x[2] for x in r.record["rejections"]), r.record["rejections"]
        r.step(2, "duplicate source merged; hollow results, overstatement and lost finding rejected")
        r.step(5, "all four defect classes corrected in one submission")
        selective(r, "s6.0", "s2.0")
        r.exports(present=(content.PROSE["Results & Benefits"][1],), absent=(HOLLOW, "Engineers widely use", "replay-duplicate"))
        return r.done()


def live9d_exhaust(client, other=None):
    a = d_author("live9d-exhaust", good=False)
    with Run(client, other, a, hollow) as r:
        r.submit()
        r.step(8, f"{r.failed()} after {len(a.calls)} calls")
        return r.done()


# ------------------------------------------------------------------ live9e

def wrong_reply():
    reply = content.aligned_reply()
    reply["code"]["source"] = reply["code"]["source"].replace(">= 10", ">= 9").replace(
        "range(8)] == ['FAILURE'] * 8", "range(7)] == ['FAILURE'] * 7")
    return reply


def e_author(case, variant="CODE-00", analysis=True, replies=None):
    a = Author(case)
    answer = copy.deepcopy(content.CASE["answer"])
    answer["code"] = content.code(content.VARIANTS[variant])
    if not analysis:
        answer["analysis"] = content.corrected_spec()
    a.plans = [answer]
    a.plan_repairs = replies or [content.aligned_reply()]
    return a


def reason(prompt):
    return " ".join(prompt.rsplit("Correct this", 1)[-1].split())[:1500]


def live9e(client, other=None, variant="CODE-00", bad=True, analysis=True):
    from portal.pdf_engine import code_alignment, code_export_check

    replies = ([wrong_reply()] if bad else []) + [content.aligned_reply()]
    a = e_author(f"live9e-{variant}" + ("" if analysis else "-code"), variant, analysis, replies)
    with Run(client, other, a) as r:
        r.submit()
        plan = r.ok()
        check_values(plan)
        assert r.flow.submissions == 1 and a.count["plan"] == 1
        reasons = [reason(p) for k, p in a.rejections if k in ("analysis-repair", "code-repair")]
        assert len(reasons) == len(replies), reasons
        if analysis:
            assert "availEff" in reasons[0], reasons
        else:
            assert "nFailMax = 10" in reasons[0], reasons
        if bad:
            assert "trips after 9" in reasons[1], reasons
            r.step(4, "an off-by-one repair was refused: " + reasons[1][:160])
        r.record["rejections"] = reasons
        r.step(2, reasons[0])
        r.step(5, "aligned analysis and code accepted in the same submission")
        code = plan["academicPlan"]["code"]
        assert code["source"] == content.CORRECTED_CODE
        assert "availEff" not in json.dumps(plan["academicPlan"])
        for kind in ("formula", "realism", "validity"):
            seen = [c["payload"] for c in a.calls if c["kind"] == kind]
            assert seen and a._accepted(seen[-1], kind != "realism"), kind
        r.step(6, "formula, realism and validity checks ran on the corrected analysis; no stale availEff remains")
        r.exports(present=("Successful share of offered requests",), absent=("availEff", "Effective system availability"))
        v = r.flow.body["variants"]["modern"]
        label = code_alignment.label(code)
        assert not code_export_check.pdf_issue(client.get(v["downloadUrl"]).content, code["source"], label)
        assert not code_export_check.docx_issue(client.get(v["docxUrl"]).content, code["source"], label)
        r.step(7, "listing and label intact in PDF and DOCX")
        return r.done()


def live9e_exhaust(client, other=None):
    a = e_author("live9e-exhaust", replies=[wrong_reply()])
    with Run(client, other, a) as r:
        r.submit()
        code = r.failed()
        r.step(3, "nothing published")
        r.step(8, f"{code} after {len(a.calls)} calls")
        return r.done()


SCENARIOS = {
    "control": control, "strict-roundtrip": strict,
    "INC-00": inc00, "INC-00-resume": inc00_resume, "INC-00-auto": inc00_auto,
    "INC-00-rejected-resume": inc00_interrupted,
    "INC-00-exhaust": lambda c, o=None: inc00_auto(c, o, True),
    "live9b": live9b, "live9b-missing-figure": live9b_missing, "live9b-ghost-figure": live9b_ghost,
    "live9b-lone-figure": live9b_lone,
    "live9b-ghost-exhaust": lambda c, o=None: live9b_lone(c, o, False),
    "live9c": live9c, "live9c-withdrawn": live9c_withdrawn, "live9c-exhaust": live9c_exhaust, "live9c-conflict": live9c_conflict,
    "live9c-conflict-exhaust": lambda c, o=None: live9c_conflict(c, o, False),
    "live9d": live9d, "live9d-exhaust": live9d_exhaust,
    "live9e": live9e, "live9e-exhaust": live9e_exhaust,
    **{f"live9e-{v}": (lambda c, o=None, v=v: live9e(c, o, v, bad=False, analysis=False)) for v in content.VARIANTS},
}


def _sized(name):
    def run(client, other=None):
        from scripts import replay_sizes

        return replay_sizes.SCENARIOS["size-" + name](client, other)
    return run


# Other report sizes; see scripts/replay_sizes.py.
SIZE_SCENARIOS = {"size-" + n: _sized(n) for n in content.sized_names()}
