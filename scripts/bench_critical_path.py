"""Synthetic benchmark of a multi-round review and repair run with a deterministic fake transport.

Usage: python scripts/bench_critical_path.py [repo_root] [--compare other_root] [--policy]

--policy marks the fixture with the systemic reliability policy.

The script imports the engine from the given checkout and uses only entry points that exist in
both the baseline and the changed code, so one workload measures either revision. Every model
call takes one virtual round, and calls in flight together share that round. Deterministic
content checks are stubbed because the fixture text is synthetic. No figure here is a live
measurement.
"""

import asyncio
import collections
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

ARGS = sys.argv[1:] if __name__ == "__main__" else []
ROOT = Path(ARGS[0] if ARGS and not ARGS[0].startswith("--") else Path(__file__).resolve().parents[1]).resolve()
if __name__ == "__main__":
    sys.dont_write_bytecode = True  # Leave a baseline checkout untouched.
    sys.path.insert(0, str(ROOT))
    for _name in [n for n in os.environ if "API_KEY" in n or n.startswith("SRIT_MAX_PROVIDER")]:
        del os.environ[_name]
    os.environ.setdefault("PORTAL_SESSION_SECRET", "synthetic-benchmark-secret-0123456789abcdef")

from portal.pdf_engine import (  # noqa: E402
    checkpoints, entailment, evidence, independent_review as review, paragraph_repair as pr,
)

PROVIDER_SLOTS = 4
SYLLABLES = "ka lo mi ru te sa no vi pe du ga fe zo bi ha jo wu xe".split()
FRAMES = ["The {} {} carries {} {} across {} {} near {} {} {}.", "Beside {} {} {} {} {} gathers {} {} under {} {}.",
          "When {} {} meets {} {}, {} {} shelters {} {} {}."]


def word(n):
    n = (n * 7919) % 104976
    return "".join(SYLLABLES[(n // 18 ** i) % 18] for i in range(4))


def sentence(seed, frame=0):
    words = [word(seed * 9 + i) for i in range(9)]
    return FRAMES[frame].format(*(words[::-1] if frame else words))


def outage(code="AI_RATE_LIMIT"):
    error = ValueError("Synthetic quota exhausted")
    error.provider_failure = True
    error.provider_code = code
    return error


def stage(prompt):
    for name, known in (("entailment", entailment.PROMPT), ("technical", review.TECHNICAL_PROMPT),
                        ("coherence", pr.COHERENCE_PROMPT), ("fidelity", pr.FIDELITY_PROMPT),
                        ("substance", pr.SUBSTANCE_PROMPT), ("rewrite", pr.MEANING_REWRITE_PROMPT),
                        ("repair", review.REPAIR_PROMPT), ("review", review.REVIEW_PROMPT)):
        if prompt.startswith(known):
            return name
    return "other"


class Clock:
    def __init__(self, respond):
        self.respond, self.waiting, self.gate = respond, [], None
        self.calls = self.rounds = self.sections = 0
        self.stages = collections.Counter()

    async def call(self, prompt, payload):
        self.gate = self.gate or asyncio.Semaphore(PROVIDER_SLOTS)
        async with self.gate:
            self.calls += 1
            self.stages[stage(prompt)] += 1
            if stage(prompt) == "review":
                self.sections += len(payload["sections"])
            future = asyncio.get_running_loop().create_future()
            self.waiting.append(future)
            await future
        return self.respond(prompt, payload)

    async def run(self, coro):
        task = asyncio.ensure_future(coro)
        while not task.done():
            for _ in range(60):
                await asyncio.sleep(0)
            if self.waiting:
                batch, self.waiting = self.waiting, []
                self.rounds += 1
                for future in batch:
                    future.set_result(None)
        return await task

    def row(self):
        return dict(calls=self.calls, rounds=self.rounds, sectionsReviewed=self.sections,
                    stages=dict(sorted(self.stages.items())))


def fixture(pages=17):
    ledger = [dict(citation=i, title=f"Study {word(900 + i)}", url=f"https://doi.org/10.1234/c{i}",
                   authors=[word(950 + i).title()], year=2018, metadataStatus="verified",
                   evidenceScope="abstract only",
                   passage=" ".join(sentence(1000 * i + j) for j in range(40))) for i in range(1, 5)]
    body, n = [], 0
    for p in range(pages - 9):
        blocks = []
        for s in range(2):
            blocks.append(["h", f"{word(700 + p * 2 + s).title()} habitat"])
            for _ in range(2):
                n += 1
                src = n % 4 + 1
                cited = sentence(1000 * src + n // 4, 1)[:-1] + f" [{src}]."
                blocks.append(["p", " ".join([cited] + [sentence(n * 5 + k) for k in range(4)])])
        body.append([f"Chapter {word(800 + p)}", "", blocks])
    body.append(["Conclusion", "", [["p", " ".join(sentence(600 + k) for k in range(5))]]])
    contract = {"academicVersion": 15, "disciplines": ["interpretive"], "researchLedger": ledger,
                "coherence": pr.VERSION, "entailment": entailment.VERSION}
    plan = {"title": "Synthetic habitats", "abstract": [["p", " ".join(sentence(650 + k) for k in range(5))]],
            "body": body, "refs": [f"{e['authors'][0]} (2018). {e['title']}. {e['url']}" for e in ledger],
            "evidenceContract": evidence.seal(contract)}
    return plan, {"kind": "mini", "input": "Synthetic habitats", "notes": ""}


class Model:
    """Flags chosen paragraphs, then repairs them. Each repair swaps the last sentence and adds one citation."""

    def __init__(self, plan, flagged, stubborn=(), slow=(), mode="fix", down=None):
        self.prose = review._prose(plan)
        self.flagged, self.stubborn, self.slow, self.mode, self.down = set(flagged), set(stubborn), set(slow), mode, down
        self.bad = {k: pr.sentences(self.prose[k])[-1] for k in self.flagged}
        self.tries = collections.Counter()
        self.repaired = 0

    def fresh(self, key, turn):
        index = sorted(self.prose).index(key)
        src = index % 4 + 1
        cited = sentence(1000 * src + 10 + (index // 4) * 3 + turn % 3, 2)[:-1] + f" [{src}]."
        return " ".join(pr.sentences(self.prose[key])[:-2] + [cited, sentence(6000 + index * 7 + turn)])

    def __call__(self, prompt, payload):
        name = stage(prompt)
        if self.down and self.down(name, self):
            raise outage()
        if name == "entailment":
            return {"results": [dict(id=c["id"], supported=True, evidence=[1], reason="") for c in payload["claims"]]}
        if name == "substance":
            return {"defects": []}
        if name == "technical" and self.mode != "unchanged":
            return {"results": [dict(id=s["id"], correct=self.bad.get(s["id"], "\0") not in s["text"],
                                     evidence=self.bad.get(s["id"], ""), reason="The mechanism is reversed.")
                                for s in payload["statements"]]}
        if name == "fidelity":
            rows = []
            for s in payload["statements"]:
                wrong = s["id"] in self.slow and self.tries[s["id"]] == 1
                rows.append(dict(id=s["id"], correct=not wrong, reason="The defect remains." if wrong else ""))
            return {"results": rows}
        if name in ("rewrite", "repair"):
            asked = payload["paragraphs"] if name == "rewrite" else payload["blocks"]
            changes = {}
            for key in asked:
                if key not in self.flagged:
                    continue
                self.tries[key] += 1
                self.repaired += 1
                if self.mode == "unchanged":
                    changes[key] = self.prose[key]
                    continue
                if self.mode == "empty" and name == "rewrite":
                    continue
                text = self.fresh(key, self.tries[key])
                if key in self.stubborn:
                    self.stubborn.discard(key)
                    self.bad[key] = pr.sentences(text)[-1]
                changes[key] = text
            return {"changes": changes}
        if name == "review":
            out = {}
            for sid, section in payload["sections"].items():
                claims = []
                for block, content in section["blocks"].items():
                    for part in pr.sentences(content):
                        cited = review.citation_numbers(part)
                        claims.append(dict(block=block, claim=part, basis="published", citation=cited[0], quote="")
                                      if cited else dict(block=block, claim=part, basis="foundational"))
                gaps = [dict(block=k, severity="major", category="missing analysis", evidence=self.bad[k],
                             message="The section omits the central mechanism.")
                        for k in section["blocks"] if self.mode == "unchanged" and k in self.bad]
                out[sid] = dict(verdict="fail" if gaps else "pass", assessment="The section addresses its heading.",
                                claims=claims, findings=gaps)
            return {"reviews": out}
        if "statements" in payload:
            return {"results": [dict(id=s["id"], correct=True, figures=[]) for s in payload["statements"]]}
        return {}


def measure(model, make):
    clock = Clock(model)
    try:
        _, result = asyncio.run(clock.run(make(clock.call)))
        outcome = f"{result['status']} {result['reviewedSections']}/{result['totalSections']}"
    except ValueError as exc:
        outcome = "provider outage" if getattr(exc, "provider_failure", False) else "academic failure"
    return dict(clock.row(), outcome=outcome)


def scenarios():
    plan, d = fixture()
    if "--policy" in ARGS:
        from portal.pdf_engine import reliability

        plan["evidenceContract"] = evidence.seal(
            dict(evidence.trusted(plan["evidenceContract"]), **{reliability.FIELD: reliability.VERSION}))
    keys = [k for k in review._prose(plan) if not k.startswith(("0.", "9."))]
    wide, narrow = keys[::2][:14], keys[3::10][:3]

    def enforce(candidate=plan, **kw):
        return lambda call: review.enforce(candidate, d, call, grounded=True, **kw)

    rows = {}
    with checkpoints.scope("cold", {"n": 0}):
        rows["clean review"] = measure(Model(plan, ()), enforce())
        rows["duplicate review of the same draft"] = measure(Model(plan, ()), enforce())
    with checkpoints.scope("wide", {"n": 1}):
        rows["14 flagged paragraphs, 2 repair rounds"] = measure(
            Model(plan, wide, stubborn=wide[:2], slow=wide[::3]), enforce())
    with checkpoints.scope("narrow", {"n": 2}):
        rows["3 flagged paragraphs, 2 repair rounds"] = measure(Model(plan, narrow, stubborn=narrow[:1]), enforce())
    with checkpoints.scope("resume", {"n": 3}):
        model = Model(plan, narrow, down=lambda name, m: name == "review" and m.repaired)
        rows["outage during re-review"] = measure(model, enforce())
        model.down = None
        draft = review.review_input(plan, checkpoints.current.get())
        rows["resume after that outage"] = measure(model, enforce(draft))
    with checkpoints.scope("quota", {"n": 4}):
        rows["quota during targeted repair"] = measure(
            Model(plan, narrow, mode="empty", down=lambda name, m: name == "repair"), enforce())
    with checkpoints.scope("check", {"n": 6}):
        rows["quota during the technical check"] = measure(
            Model(plan, (), down=lambda name, m: name == "technical"), enforce())
    with checkpoints.scope("same", {"n": 5}):
        rows["repair returns the unchanged paragraph"] = measure(Model(plan, narrow, mode="unchanged"), enforce())
    return rows


def main():
    if "--compare" in ARGS:
        other = ARGS[ARGS.index("--compare") + 1]
        run = lambda root: json.loads(subprocess.check_output([sys.executable, __file__, str(root)], text=True))
        print(json.dumps(dict(synthetic=True, baseline=run(other)["rows"], changed=run(ROOT)["rows"]), indent=1))
        return
    with tempfile.TemporaryDirectory() as tmp, \
            patch("portal.db.get_db_path", return_value=str(Path(tmp) / "bench.db")), \
            patch.object(review, "deterministic", return_value=[]), \
            patch.object(review, "validate_content", side_effect=lambda p, d: p):
        rows = scenarios()
    print(json.dumps(dict(synthetic=True, rows=rows), indent=1))


if __name__ == "__main__":
    main()
