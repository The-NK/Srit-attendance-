"""Drive the production V15.1 report route offline.

External I/O is replaced at three boundaries: the model adapter below `planner.provider_call`
(so stage routing, retry and outage accounting stay real), scholarly lookup, and the research
retrieval stage, which returns the recorded research ledger. Validators, recovery, checkpoints,
rendering and export are the production code. Wrappers around them only observe or inject a defect.
"""

import collections
import copy
import io
import json
import re
import time
import zipfile
from contextlib import ExitStack, contextmanager
from pathlib import Path
from unittest.mock import patch

from scripts import replay_content as content
from scripts import strict_replay as sr

FORM = {
    "contentSource": "ai", "inputMode": "title", "branchCode": "CSE", "academicYear": "2026-2027",
    "studentName": "Example Student", "rollNumber": "TEST01", "guideName": "Example Guide",
    "guideDesignation": "Assistant Professor", "hodName": "Dr. A. Example",
    "coordinatorName": "Example Coordinator", "assessmentLabel": "CAA", "place": "Ananthapuramu", "date": "",
    "courseTitle": "Computer Science", "courseCode": "GEN101", "courseType": "Theory",
    "classLine": "II B.Tech, Semester I", "regulation": "SRIT R23", "presentationDate": "2026-12-25",
    "durationValue": "20", "duration": "20 minutes", "mode": "Offline", "sdgs": ["9"],
}
_SPLIT = re.compile(r"(?<=[.!?])\s+(?=[A-Z(\[])")


def sentences(text):
    return [s.strip() for s in _SPLIT.split(str(text)) if s.strip()]


def norm(text):
    text = re.sub(r"\s*\[\d+(?:\s*[,–-]\s*\d+)*\]", "", str(text))
    return re.sub(r"[^a-z0-9]+", " ", text.casefold()).strip()


def words(items):
    return sum(len(s.split()) for s in items)


# ------------------------------------------------------------------ scenario author

class Author:
    """Writes the responses of one reconstructed scenario.

    Its reviewer is an oracle over a closed set: it approves only sentences declared for the
    scenario (or produced by the engine's own deterministic recovery) and rejects declared defects.
    Unknown request kinds and unknown content fail the run.
    """

    def __init__(self, case="control"):
        self.case = case
        self.topic = content.TOPIC
        self.ledger = content.research()
        self.plans = [content.control_answer()]
        self.plan_repairs = []          # replies to analysis and code repair, last one repeats
        self.accepted_specs = [content.corrected_spec()]
        self.prose = copy.deepcopy(content.PROSE)
        self.cited = dict(content.CITED)
        self.spare = list(content.SPARE)
        self.defects = {}               # sentence -> dict(category, message, stages)
        self.repairs = {}               # defect sentence -> list of replacement sentences (last repeats)
        self.calls, self.violations, self.unknown = [], [], []
        self.count = collections.Counter()
        self.hooks = {}
        self.tables, self.diagrams = {}, {}
        self.used_spare = 0
        self.known = set()
        self.reviewed = []
        self.judged = collections.defaultdict(list)
        self.allow_unknown = False
        self.notes = ""
        self.pinned = set()
        self.extra = list(content.EXTRA)
        self.block_repairs = []         # (marker in block, [replacement blocks]) for engine-detected defects
        self.raised = []                # findings this reviewer raised
        self.outage = None              # callable(kind, n) -> provider error code or ''
        self.evidence = {}              # section -> numericEvidence rows
        self.rejections = []

    # ---------------------------------------------------------- knowledge
    def learn(self, text):
        for s in sentences(text):
            self.known.add(norm(s))

    def prepare(self):
        from portal.pdf_engine import analysis_chain, performance_recovery as pr

        for group in list(self.prose.values()) + [self.spare, list(self.cited), content.ABSTRACT, content.EXTRA]:
            for s in group:
                self.learn(s)
        for group in self.repairs.values():
            for s in group:
                if s and s not in self.defects:
                    self.learn(s)
        for spec in self.accepted_specs:
            for p in analysis_chain.solve(spec)["paragraphs"]:
                self.learn(p)
        for metric in ("latency", "throughput", "cache hit rate", "response time", "query time", "execution time"):
            self.learn(pr._proposed_method(metric))
        self.learn(pr._LIMIT)
        for n in range(1, 6):
            self.learn(f"Figure {n} shows the structure named in its caption.")
        for _, options in self.block_repairs:
            for s in options:
                if isinstance(s, str):
                    self.learn(s)

    def defect_in(self, text, stage):
        flat = norm(text)
        for s, d in self.defects.items():
            if norm(s) in flat and stage in d.get("stages", ("review", "technical", "fidelity")):
                return s, d
        return None

    def check_known(self, text, stage):
        for s in sentences(text):
            n = norm(s)
            if not n or n in self.known or any(norm(d) in n for d in self.defects):
                continue
            if any(n in k or (len(k) > 30 and k in n) for k in self.known):
                continue
            self.unknown.append((stage, s))
            if not self.allow_unknown:
                self.fail("unrecognized", f"{stage}: no declared verdict for {s[:160]!r}")

    def fail(self, kind, message):
        self.violations.append(f"{kind}: {message}")
        raise sr.ReplayViolation(kind, message)

    # ---------------------------------------------------------- dispatch
    async def __call__(self, prompt, payload, search=False, timeout=60.0):
        kind = sr.kind_of(prompt, search)
        if not kind:
            self.fail("unrecognized", f"unknown request {prompt[:120]!r}")
        n = self.count[kind]
        self.count[kind] += 1
        self.calls.append(dict(kind=kind, n=n, prompt=prompt, payload=copy.deepcopy(payload)))
        code = self.outage(kind, n) if self.outage else ""
        if code:
            raise sr.provider_error(code)
        hook = self.hooks.get(kind)
        answer = hook(self, prompt, payload, n) if hook else None
        if answer is None:
            handler = getattr(self, "on_" + kind.replace("-", "_"), None)
            if handler is None:
                self.fail("missing", f"{self.case}: no response declared for {kind}: {prompt[:100]!r}")
            try:
                answer = handler(prompt, payload, n)
            except sr.ReplayViolation:
                raise
            except (KeyError, TypeError, AttributeError, IndexError) as exc:
                self.fail("schema", f"{kind}: {exc!r} in {json.dumps(payload, default=str)[:400]}")
        record = next(c for c in reversed(self.calls) if c["kind"] == kind and c["n"] == n)
        record["answer"] = copy.deepcopy(answer)
        return copy.deepcopy(answer)

    # ---------------------------------------------------------- planning
    def on_plan(self, prompt, payload, n):
        return self.plans[min(n, len(self.plans) - 1)]

    def _plan_repair(self, kind):
        if not self.plan_repairs:
            self.fail("missing", f"{self.case}: unexpected {kind}: {self.calls[-1]['prompt'][-300:]}")
        i = self.count["analysis-repair"] + self.count["code-repair"] - 1
        self.rejections.append((kind, self.calls[-1]["prompt"]))
        reply = self.plan_repairs[min(i, len(self.plan_repairs) - 1)]
        return {"code": reply.get("code")} if kind == "code-repair" else reply

    def on_analysis_repair(self, prompt, payload, n):
        return self._plan_repair("analysis-repair")

    def on_code_repair(self, prompt, payload, n):
        return self._plan_repair("code-repair")

    def _accepted(self, payload, with_expression=True):
        for spec in self.accepted_specs:
            want = {s["symbol"]: s["expression"].replace(" ", "") for s in spec["steps"]}
            got = {s["symbol"]: str(s.get("expression", "")).replace(" ", "") for s in payload["steps"]}
            if want == got or (not with_expression and set(want) == set(got)):
                return True
        return False

    def on_formula(self, prompt, payload, n):
        ok = self._accepted(payload)
        return {"results": [dict(symbol=s["symbol"], correct=ok, reason="" if ok else "Undeclared formula.")
                            for s in payload["steps"]]}

    def on_realism(self, prompt, payload, n):
        if not self._accepted(payload, False):
            self.fail("wrong-scope", "realism check for an undeclared analysis")
        return {"results": [dict(symbol=s["symbol"], low=None, high=None, reason="Chosen design value.")
                            for s in payload["steps"]]}

    def on_validity(self, prompt, payload, n):
        ok = self._accepted(payload)
        return {"coupled": [], "sound": ok, "problem": "" if ok else "Undeclared analysis."}

    def on_credibility(self, prompt, payload, n):
        titles = {norm(e["title"]) for e in self.ledger["entries"]}
        return {"results": [dict(citation=s["citation"], credible=norm(s["title"]) in titles, reason="Declared.")
                            for s in payload["sources"]]}

    def on_equations(self, prompt, payload, n):
        return {"equations": [dict(id=e["id"], approved=False) for e in payload["equations"]]}

    # ---------------------------------------------------------- writing
    def on_outline(self, prompt, payload, n):
        self.spare, self.extra, self.used_spare = list(content.SPARE), list(content.EXTRA), 0
        return dict(title=self.topic, spellingSuggestion="", chapter3="Case study overview",
                    abstract=[" ".join(content.ABSTRACT)],
                    conclusion=[" ".join(self.prose["Conclusion"])],
                    table=self.table("Challenges & Solutions"))

    def table(self, req):
        if req in self.tables:
            return self.tables[req]
        if req == "Challenges & Solutions":
            return dict(title="Breaker challenges and mitigations", rows=[
                ["Challenge", "Mitigation"], ["Trips on brief glitches", "Tune thresholds per dependency"],
                ["Burst after recovery", "Ramp traffic gradually"], ["Unnoticed open circuit", "Expose state on a dashboard"]])
        return dict(title="Placement options for a breaker", rows=[
            ["Placement", "Where state lives"], ["Library", "Inside the caller process"],
            ["Embedded pattern", "In service and client modules"], ["Proxy", "In a separate shared component"]])

    def diagram(self, kind, req):
        if req in self.diagrams:
            return self.diagrams[req]
        if kind == "architecture":
            labels = ["Calling service", "Circuit breaker", "Failure counter", "Dependency"]
            return dict(type="architecture", title="Breaker on the call path",
                        nodes=[dict(id=i, label=l) for i, l in zip("abcd", labels)],
                        edges=[{"from": "a", "to": "b", "type": "flow"}, {"from": "b", "to": "c", "type": "flow"},
                               {"from": "b", "to": "d", "type": "flow"}]), \
                "Position of the circuit breaker between caller and dependency.", labels
        if kind == "compare":
            return dict(type="compare", leftTitle="Without a breaker", rightTitle="With a breaker",
                        leftPoints=["Callers wait on failures", "Load reaches the dependency"],
                        rightPoints=["Callers get a local refusal", "Load is held back while open"]), \
                "Comparison of calls without and with a circuit breaker.", []
        nodes = ["Describe states", "Write the program", "Compute the cycle", "Interpret the share"]
        return dict(type="flow", nodes=nodes), "Order of the steps followed in this case study.", nodes

    def fill(self, req, target):
        pool, out = list(self.prose[req]), []
        pinned = [s for s in pool if s in self.defects or s in self.pinned or s.startswith("Figure")]
        room = target - words(pinned)
        for s in pool:
            if s in pinned or words([o for o in out if o not in pinned]) < room:
                out.append(s)
        return out

    def next_spare(self):
        if self.used_spare >= len(self.spare):
            self.fail("missing", "spare sentences exhausted")
        self.used_spare += 1
        return self.spare[self.used_spare - 1]

    def paragraphs(self, items, target):
        k = max(1, min(3, round(words(items) / 85)))
        size, out, cur = words(items) / k, [], []
        for s in items:
            cur.append(s)
            if words(cur) >= size and len(out) < k - 1:
                out.append(" ".join(cur))
                cur = []
        if cur:
            out.append(" ".join(cur))
        return out

    def on_writing(self, prompt, payload, n):
        pages = []
        for sp in payload["pages"]:
            reqs = sp["requirements"]
            budget = sp.get("sectionWords") or [sp.get("targetWords", 240) // len(reqs)] * len(reqs)
            objectives = sp.get("sectionObjectives") or [{}] * len(reqs)
            secs = []
            for i, req in enumerate(reqs):
                if req not in self.prose:
                    self.fail("wrong-scope", f"no prose declared for section {req!r}")
                target = budget[i] if i < len(budget) else budget[-1]
                secs.append(dict(heading=objectives[i].get("heading") or req,
                                 paragraphs=self.paragraphs(self.fill(req, target), target)))
            page = dict(pageId=sp["pageId"], sections=secs, nodes=[], caption="")
            if sp.get("draw"):
                page["diagram"], page["caption"], page["nodes"] = self.diagram(sp["diagramType"], reqs[0])
            if reqs[0] in self.evidence:
                page["numericEvidence"] = self.evidence[reqs[0]]
            if sp.get("includeTable"):
                page["table"] = self.table(reqs[0])
            pages.append(page)
        return {"pages": pages}

    def on_table_repair(self, prompt, payload, n):
        return {"table": self.table("Challenges & Solutions" if "hallenge" in json.dumps(payload) else "x")}

    def on_expand(self, prompt, payload, n):
        out = []
        for row in payload["pages"]:
            text = list(row["paragraphs"])
            low, high = (int(x) for x in re.findall(r"\d+", str(row.get("addWords") or row["targetWords"]))[:2])
            if "addWords" not in row:
                low, high = low - words(text), high - words(text)
            added = []
            pool = list(self.extra) + list(self.spare[self.used_spare:])
            for s in pool if low < 20 else pool[::-1]:
                if words(added + [s]) <= high and words(added) < low:
                    added.append(s)
                    if s in self.extra:
                        self.extra.remove(s)
                    else:
                        self.spare.remove(s)
            text[-1] = " ".join([text[-1]] + added)
            out.append({"page": row["page"], "paragraphs": text})
        return {"pages": out}

    def on_condense(self, prompt, payload, n):
        text = list(payload["paragraphs"])
        if "Expand" in prompt[:120]:
            text[-1] += " " + self.next_spare()
        else:
            i = max(range(len(text)), key=lambda j: len(text[j]))
            text[i] = " ".join(sentences(text[i])[:-1]) or text[i]
        return {"paragraphs": text}

    def on_claim_recovery(self, prompt, payload, n):
        return {"replacements": [self.replacement(i.get("text", ""), i.get("kind")) for i in payload["items"]]}

    def replacement(self, text, kind=None):
        hit = self.defect_in(text, "claim")
        if hit:
            return self.next_repair(hit[0])
        for marker, options in self.block_repairs:
            if marker in text:
                return self._next(marker, options)
        self.fail("missing", f"no claim replacement declared for {text[:200]!r}")

    # ---------------------------------------------------------- judging
    def support(self, claim, number=None):
        n = norm(claim)
        for s, (c, quote) in self.cited.items():
            if norm(s) == n or norm(s) in n or (len(n) > 30 and n in norm(s)):
                if number is None or str(c) == str(number):
                    return c, quote
        return None

    def on_entailment(self, prompt, payload, n):
        out = []
        for c in payload["claims"]:
            self.judged["entailment"].append(norm(c["claim"]))
            hit = self.support(c["claim"], c["source"])
            ids = []
            if hit:
                q = norm(hit[1])
                for k, s in payload["sources"][str(c["source"])]["sentences"].items():
                    if q in norm(s) or norm(s) in q:
                        ids.append(int(k))
            out.append(dict(id=c["id"], supported=bool(ids), evidence=ids,
                            reason="" if ids else "The source does not state this."))
        return {"results": out}

    def _body(self, text):
        return text.split("Paragraph: ", 1)[-1].split("\nSources:")[0].split("\n")[0] if "Paragraph: " in text else text

    def _judge(self, stage, payload):
        out = []
        for s in payload["statements"]:
            body = self._body(s["text"])
            self.judged[stage].append(norm(body))
            hit = self.defect_in(body, stage)
            if hit and hit[1].get("once") and any(x[1] == hit[0] for x in self.raised):
                hit = None
            if hit:
                self.raised.append((stage, hit[0], s["id"]))
                out.append(dict(id=s["id"], correct=False, evidence=hit[0], reason=hit[1]["message"]))
                continue
            self.check_known(body, stage)
            row = dict(id=s["id"], correct=True, evidence="", reason="")
            if stage == "absolute":
                row.update(rulesOut="none", exceptionAllows="none", consequence="none", sameOutcome=False)
            out.append(row)
        return {"results": out}

    def on_technical(self, prompt, payload, n):
        return self._judge("technical", payload)

    def on_coherence(self, prompt, payload, n):
        return self._judge("coherence", payload)

    def on_fidelity(self, prompt, payload, n):
        return self._judge("fidelity", payload)

    def on_absolute(self, prompt, payload, n):
        return self._judge("absolute", payload)

    def on_statistic(self, prompt, payload, n):
        return {"results": [dict(id=s["id"], figures=[]) for s in payload["statements"]]}

    def on_substance(self, prompt, payload, n):
        out = []
        for b in payload["report"]:
            text = b["content"] if isinstance(b["content"], str) else json.dumps(b["content"])
            hit = self.defect_in(text, "substance")
            if hit and b["block"] not in (payload.get("fixedBlocks") or []):
                out.append(dict(block=b["block"], kind=hit[1].get("kind", "distortion"), evidence=hit[0],
                                reason=hit[1]["message"]))
        return {"defects": out[:8]}

    def review_section(self, sid, section, payload):
        from portal.pdf_engine.independent_review import citation_numbers

        claims, findings = [], []
        code = set(section.get("codeBlocks") or [])
        index = section.get("statementIndex") or {}
        for ref, item in index.items():
            block = section["blocks"].get(item["block"])
            if not isinstance(block, str) or item["block"] in code:
                continue
            for c in citation_numbers(item["text"]):
                hit = self.support(item["text"], c)
                if hit:
                    claims.append(dict(block=item["block"], statement=ref, basis="published", citation=int(c),
                                       quote=hit[1]))
                else:
                    claims.append(dict(block=item["block"], statement=ref, basis="published", citation=int(c),
                                       quote=""))
                    findings.append(dict(block=item["block"], severity="major", category="unsupported claim",
                                         evidence=item["text"], message="The cited source does not establish this."))
        if not claims and index:
            ref, item = next(iter(index.items()))
            claims.append(dict(block=item["block"], statement=ref, basis="foundational", citation=None, quote=""))
        for block, text in section["blocks"].items():
            if not isinstance(text, str) or block in code:
                continue
            hit = self.defect_in(text, "review")
            if hit and hit[1].get("once") and any(x[1] == hit[0] for x in self.raised):
                hit = None
            if hit:
                self.raised.append(("review", hit[0], block))
                findings.append(dict(block=block, severity="major", category=hit[1].get("category", "technical error"),
                                     evidence=hit[0], message=hit[1]["message"]))
            self.check_known(text, "review")
        return dict(verdict="fail" if findings else "pass", assessment="Checked against the declared scenario.",
                    claims=claims, findings=findings)

    def on_review(self, prompt, payload, n):
        self.reviewed.append(dict(snapshot=payload.get("snapshot"), sections=sorted(payload["sections"]),
                                  blocks={b: t for s in payload["sections"].values() for b, t in s["blocks"].items()}))
        out = {sid: self.review_section(sid, s, payload) for sid, s in payload["sections"].items()}
        return {"snapshot": payload.get("snapshot"), "reviews": out}

    # ---------------------------------------------------------- repair
    def next_repair(self, defect):
        options = self.repairs.get(defect)
        if not options:
            self.fail("missing", f"no repair declared for {defect!r}")
        i = self.count["repair:" + defect]
        self.count["repair:" + defect] += 1
        return options[min(i, len(options) - 1)]

    def _next(self, marker, options):
        i = self.count["repair:" + marker]
        self.count["repair:" + marker] += 1
        return options[min(i, len(options) - 1)]

    def repaired(self, text):
        for s in self.defects:
            if s in text:
                return text.replace(s, self.next_repair(s)).strip()
        for marker, options in self.block_repairs:
            if marker in text:
                new = self._next(marker, options)
                return new(text) if callable(new) else new
        return None

    def on_rewrite(self, prompt, payload, n):
        out = {}
        self.rejections.append(("rewrite", payload["paragraphs"]))
        for key, row in payload["paragraphs"].items():
            new = self.repaired(row["paragraph"])
            if new is None:
                self.fail("missing", f"no rewrite declared for {key}: {json.dumps(row)[:700]}")
            out[key] = new
        return {"changes": out}

    def on_repair(self, prompt, payload, n):
        out = {}
        self.rejections.append(("repair", payload["findings"]))
        for f in payload["findings"]:
            key = f["block"]
            old = out.get(key, payload["blocks"].get(key))
            new = self.repaired(old) if isinstance(old, str) else None
            if new is None and key not in out:
                self.fail("missing", f"no repair declared for {json.dumps(f)[:600]}")
            if new is not None:
                out[key] = new
        return {"changes": out}

    def on_balance(self, prompt, payload, n):
        return {"additions": {k: self.next_spare() for k in payload["blocks"]}}


# ------------------------------------------------------------------ isolation and driving

class Flow:
    def __init__(self, client, adapter, ledger, topic=content.TOPIC, notes="", course="Computer Science",
                 branch="CSE", pages=9, kind="caseStudy", form=None):
        self.client, self.adapter, self.ledger = client, adapter, ledger
        self.kind, self.form = kind, form or {}
        self.topic, self.notes, self.course, self.branch, self.pages = topic, notes, course, branch, pages
        self.events, self.flags, self.submissions = [], [], 0
        self.inject = None      # callable(plan, build_number) -> plan
        self.builds = 0
        self.wire = 0
        self.clock = sr.VirtualClock()  # recovery deadlines advance only with adapter calls
        self.research_calls = 0
        self.verdict, self.final, self.built = None, None, []
        self.interrupt = False  # stop the job once, right after a claim rejection

    @contextmanager
    def isolated(self):
        from portal import ai_provider, routes_assignments as routes
        from portal.pdf_engine import (academic_plan, checkpoints, independent_review as review, planner,
                                       recovery_engine, reliability, research_expansion, research_ledger)

        status = lambda *a, **k: {"configured": True, "provider": "replay", "providerChain": []}

        async def llm(instruction, encoded, timeout=60.0, **kw):
            self.wire += 1
            self.clock.advance(0.5)
            self.flags.append(("adapter", academic_plan.enabled()))
            try:
                return await self.adapter(instruction, json.loads(encoded))
            except ValueError as exc:
                if getattr(exc, "provider_code", ""):
                    raise ai_provider.AIProviderError(str(exc), exc.provider_code) from None
                raise

        async def grounded(query, timeout=16.0):
            return [], ""

        async def scholarly(topic, **kw):
            self.research_calls += 1
            return [(e["title"], e["url"], e["passage"]) for e in self.ledger["entries"]]

        async def build(d, sources, reading, disciplines):
            self.research_calls += 1
            return {k: copy.deepcopy(v) for k, v in self.ledger.items() if k != "expansion"}

        async def expand(d, record, disciplines, call, client=None, rejected=()):
            self.research_calls += 1
            return copy.deepcopy(self.ledger)

        async def same(plan):
            return plan

        real_build, real_enforce, real_check = routes.build_plan_async, review.enforce, routes.check_performance

        async def builder(*a, **k):
            self.flags.append(("build", academic_plan.enabled()))
            plan = await real_build(*a, **k)
            self.builds += 1
            self.events.append(("built", review.content_digest(plan)))
            self.built.append(copy.deepcopy(plan))
            return self.inject(plan, self.builds) if self.inject else plan

        async def enforce(plan, *a, **k):
            self.flags.append(("review", academic_plan.enabled() and bool(reliability.for_plan(plan))))
            self.events.append(("review", review.content_digest(plan)))
            try:
                done, verdict = await real_enforce(plan, *a, **k)
            except Exception as exc:
                self.events.append(("review-failed", str(exc)[:600]))
                raise
            self.events.append(("reviewed", review.content_digest(done)))
            self.verdict, self.final = verdict, copy.deepcopy(done)
            return done, verdict

        def check(plan):
            try:
                return real_check(plan)
            except ValueError as exc:
                self.events.append(("performance-rejected", str(exc), sorted(map(str, getattr(exc, "locations", {})))))
                if self.interrupt:
                    import asyncio

                    self.interrupt = False
                    self.events.append(("interrupted", review.content_digest(plan)))
                    raise asyncio.CancelledError()
                raise

        with ExitStack() as stack:
            for target, name, value in (
                    (ai_provider, "get_ai_provider_status", status), (routes, "get_ai_provider_status", status),
                    (planner, "get_ai_provider_status", status), (planner, "_call_llm_json", llm),
                    (planner, "call_llm_grounded_sources", grounded), (planner, "scholarly_sources", scholarly),
                    (research_ledger, "build", build), (research_expansion, "expand", expand),
                    (research_ledger, "refresh_incomplete_authors", same),
                    (routes, "build_plan_async", builder), (review, "enforce", enforce),
                    (routes, "check_performance", check), (recovery_engine, "clock", self.clock)):
                stack.enter_context(patch.object(target, name, value))
            stack.enter_context(patch.dict("os.environ", {"SRIT_ACADEMIC_PIPELINE": "1"}))
            self.network = stack.enter_context(sr.no_network())
            yield self

    def draft(self):
        did = self.client.post("/api/tools/assignments/drafts", json={"reportType": self.kind}).json()["id"]
        form = dict(FORM, topicInput=self.topic, title=self.topic, notes=self.notes, totalPages=self.pages,
                    courseTitle=self.course, branchCode=self.branch, **self.form)
        r = self.client.put(f"/api/tools/assignments/drafts/{did}", json=form)
        assert r.status_code == 200, r.text
        self.did, self.base = did, f"/api/tools/assignments/drafts/{did}"
        return self.base

    def submit(self, **extra):
        self.submissions += 1
        start = time.monotonic()
        r = self.client.post(self.base + "/render-pdf", json={"action": "generate", "style": "modern", **extra})
        self.elapsed = time.monotonic() - start
        self.status, self.body = r.status_code, r.json()
        return r

    def job(self, **extra):
        """Submit through the background job route that the Resume button uses."""
        self.submissions += 1
        start = time.monotonic()
        r = self.client.post(self.base + "/render-pdf/start", json={"action": "generate", "style": "modern", **extra})
        assert r.status_code == 202, r.text
        jid = r.json()["jobId"]
        while True:
            state = self.client.get(f"{self.base}/render-pdf/jobs/{jid}").json()
            if state["status"] != "running":
                break
            assert time.monotonic() - start < 180, state
            time.sleep(0.05)
        self.elapsed = time.monotonic() - start
        self.status = {"done": 200, "canceled": 499}.get(state["status"]) or state.get("statusCode", 500)
        self.body = state["result"] if self.status == 200 else state
        return state

    def saved(self):
        from portal.db import db_session
        from portal.pdf_engine import checkpoints

        with db_session() as conn:
            owner = conn.execute("SELECT owner_id FROM assignment_drafts WHERE id = ?", (self.did,)).fetchone()[0]
        out = {}
        for path in Path(checkpoints.draft_folder(owner, self.did)).glob("*.json"):
            state = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(state, dict):
                continue
            out.update({k: checkpoints.unpack(v[1]) for k, v in state.get("outputs", {}).items()})
        return out

    def assert_unpublished(self):
        from portal.db import db_session
        from portal.pdf_engine import cache

        assert self.status != 200 and "variants" not in self.body
        with db_session() as conn:
            row = conn.execute("SELECT draft_json FROM assignment_drafts WHERE id = ?", (self.did,)).fetchone()[0]
        assert not json.loads(row).get("reportPlan"), "a rejected plan reached the draft"
        assert not self.saved().get("independent-review-passed-v15")
        root = Path(cache.PDF_CACHE_DIR)
        for meta in root.rglob("*.json") if root.exists() else ():
            assert self.did not in meta.read_text(encoding="utf-8", errors="ignore"), "rejected render was cached"

    def download(self, other=None, style="modern"):
        v = self.body["variants"][style]
        pdf, docx = self.client.get(v["downloadUrl"]), self.client.get(v["docxUrl"])
        assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF"), pdf.status_code
        assert "attachment" in pdf.headers.get("content-disposition", "")
        assert docx.status_code == 200 and docx.content.startswith(b"PK"), docx.text[:300]
        if other is not None:
            other.post("/api/tools/assignments/drafts", json={"reportType": "caseStudy"})
            for url in (v["downloadUrl"], v["docxUrl"], v["pageUrls"][0]):
                assert other.get(url).status_code in (403, 404), url
        return inspect_pdf(pdf.content), inspect_docx(docx.content)


def inspect_pdf(data):
    import pymupdf

    with pymupdf.open(stream=data, filetype="pdf") as doc:
        pages = [" ".join(p.get_text().split()) for p in doc]
    return dict(pages=len(pages), text=" ".join(pages), per_page=pages)


def inspect_docx(data):
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        xml = z.read("word/document.xml").decode("utf-8")
        media = [n for n in z.namelist() if n.startswith("word/media/")]
    import html

    paras = [html.unescape("".join(re.findall(r"<w:t(?: [^>]*)?>([^<]*)</w:t>", p)))
             for p in re.findall(r"<w:p[ >].*?</w:p>", xml, re.S)]
    return dict(text=" ".join(" ".join(paras).split()), tables=xml.count("<w:tbl>"), images=len(media))
