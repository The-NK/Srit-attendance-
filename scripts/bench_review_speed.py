"""Synthetic before/after benchmark of the independent review path with a fake model transport.

Usage: python scripts/bench_review_speed.py [repo_root]

Every model call takes one virtual round. Calls in flight together share that round, so the
result is deterministic and independent of machine speed. Simulated seconds scale each round
by the mean successful-call latency seen in saved runs. Deterministic checks are stubbed out
because the fixture text is synthetic. These numbers are not live measurements.
"""

import asyncio
import json
import os
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

ROOT = Path(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).resolve().parents[1]).resolve()
sys.path.insert(0, str(ROOT))
for name in [n for n in os.environ if n.startswith("GEMINI_API_KEY") or n.startswith("SRIT_MAX_PROVIDER")]:
    del os.environ[name]
os.environ.setdefault("PORTAL_SESSION_SECRET", "synthetic-benchmark-secret-0123456789abcdef")

from portal.pdf_engine import (  # noqa: E402
    checkpoints, entailment, evidence, independent_review as review, paragraph_repair as pr, research,
)

SECONDS_PER_ROUND = 4.5  # Approximate mean of saved successful calls, runs 111-143.
PROVIDER_SLOTS = 4  # Default AI_MAX_CONCURRENT.
WORDS = ("alder birch cedar dogwood elm fir ginkgo hazel ilex juniper katsura larch maple nutmeg oak pine "
         "quince rowan spruce teak upas viburnum willow xanthium yew zelkova").split()


def word(n):
    return WORDS[n % 26] + WORDS[(n // 26) % 26]


class Clock:
    def __init__(self, respond):
        self.respond, self.waiting = respond, []
        self.calls = self.rounds = self.items = self.peak = 0
        self.gate = None

    async def call(self, prompt, payload):
        self.gate = self.gate or asyncio.Semaphore(PROVIDER_SLOTS)
        async with self.gate:
            self.calls += 1
            self.items += len(payload.get("statements") or payload.get("claims") or payload.get("sections") or {})
            future = asyncio.get_running_loop().create_future()
            self.waiting.append(future)
            await future
        return self.respond(prompt, payload)

    async def run(self, coro):
        task = asyncio.ensure_future(coro)
        while not task.done():
            for _ in range(50):
                await asyncio.sleep(0)
            if self.waiting:
                batch, self.waiting = self.waiting, []
                self.rounds += 1
                self.peak = max(self.peak, len(batch))
                for future in batch:
                    future.set_result(None)
        return await task

    def row(self):
        return dict(calls=self.calls, items=self.items, rounds=self.rounds, peak=self.peak,
                    simulatedSeconds=self.rounds * SECONDS_PER_ROUND)


def fixture(pages, kind, duplicates=0):
    body_pages = pages - 1 if kind == "caseStudy" else pages - 8
    ledger, body, n = [], [], 0
    for i in range(1, 5):
        passage = " ".join(f"The {word(i * 40 + j)} grove shelters {word(i * 40 + j + 200)} beetles near the river bank."
                           for j in range(30))
        ledger.append(dict(citation=i, title=f"Grove study {word(i)}", url=f"https://doi.org/10.1234/g{i}",
                           authors=[word(i + 300).title()], year=2018, passage=passage,
                           metadataStatus="verified", evidenceScope="abstract only"))
    for p in range(body_pages):
        blocks = []
        for s in range(2):
            blocks.append(["h", f"{word(p * 2 + s).title()} habitat"])
            for _ in range(2):
                n += 1
                src = n % 4 + 1
                parts = ledger[src - 1]["passage"].split(". ")
                cited = parts[(n // 4) % 30].rstrip(".") + f" [{src}]."
                extra = " ".join(f"Walkers around {word(n * 3 + k)} follow shaded paths beside quiet water in spring."
                                 for k in range(3))
                blocks.append(["p", f"{cited} {extra}"])
        body.append([f"Chapter {word(p)}", "", blocks])
    body[0][2][1][1] += " The grove never floods although water may rise in winter."
    body[0][2][2][1] += " In 1990 the regional timber harvest reached 40 million tonnes."
    for k in range(duplicates):
        body[-1][2].append(list(body[k % body_pages][2][1]))
    contract = {"academicVersion": 15, "disciplines": ["interpretive"], "researchLedger": ledger,
                "coherence": pr.VERSION, "entailment": entailment.VERSION}
    plan = {"title": "Synthetic groves", "abstract": [], "body": body,
            "refs": [f"{e['authors'][0]} (2018). {e['title']}. {e['url']}" for e in ledger],
            "evidenceContract": evidence.seal(contract)}
    return plan, {"kind": kind, "input": "Synthetic groves", "notes": ""}


def respond(prompt, payload):
    if prompt == entailment.PROMPT:
        return {"results": [dict(id=c["id"], supported=True, evidence=[1], reason="") for c in payload["claims"]]}
    if prompt == pr.SUBSTANCE_PROMPT:
        return {"defects": []}
    if prompt == review.STATISTIC_PROMPT:
        return {"results": [dict(id=s["id"], figures=[]) for s in payload["statements"]]}
    if "statements" in payload:
        return {"results": [dict(id=s["id"], correct=True) for s in payload["statements"]]}
    out = {}
    for sid, section in payload["sections"].items():
        claims = []
        for block, content in section["blocks"].items():
            for sentence in pr.sentences(content):
                cited = review.citation_numbers(sentence)
                claims.append(dict(block=block, claim=sentence, basis="published", citation=cited[0], quote="")
                              if cited else dict(block=block, claim=sentence, basis="foundational"))
        out[sid] = dict(verdict="pass", assessment="The section addresses its heading.", claims=claims, findings=[])
    return {"reviews": out}


def measure(make, responder=respond):
    clock = Clock(responder)
    try:
        result = asyncio.run(clock.run(make(clock.call)))
    except review.RecoverableAcademicError:
        return dict(clock.row(), outcome="failed closed"), {}
    return clock.row(), result


def main():
    rows = {}
    with tempfile.TemporaryDirectory() as tmp, \
            patch("portal.db.get_db_path", return_value=str(Path(tmp) / "bench.db")), \
            patch.object(review, "deterministic", return_value=[]), \
            patch.object(review, "validate_content", side_effect=lambda p, d: p):
        for pages, kind in ((9, "caseStudy"), (17, "mini"), (24, "mini")):
            plan, d = fixture(pages, kind)
            with checkpoints.scope(f"bench{pages}", {"pages": pages}):
                row, (_, result) = measure(lambda c: review.enforce(plan, d, c, grounded=True))
                row["coverage"] = f"{result['reviewedSections']}/{result['totalSections']}"
                rows[f"cold review {pages}p {kind}"] = row
                rows[f"warm review {pages}p {kind}"], _ = measure(lambda c: review.enforce(plan, d, c, grounded=True))

        items = {f"{i}.1": f"Synthetic statement number {i % 30} about grove ecology and river paths." for i in range(48)}
        on = {"entailment": entailment.VERSION}

        async def batched(call, job=None, data=items):
            with entailment.scope(on):
                return await review._batched_verdicts(review.TECHNICAL_PROMPT, data, call, lambda k: "k:" + data[k], job)

        row, out = measure(batched)
        row["coverage"] = f"{len(out)}/{len(items)}"
        rows["48 statements, 30 unique"] = row

        distinct = {f"{i}.1": f"Synthetic statement number {i} about grove ecology." for i in range(12)}

        def flaky(prompt, payload):
            answer = respond(prompt, payload)
            if len(payload["statements"]) == 12:
                answer["results"] = answer["results"][:8]
            return answer

        row, out = measure(lambda c: batched(c, data=distinct), flaky)
        row["coverage"] = f"{len(out)}/{len(distinct)}"
        rows["partial batch (8 of 12 answered)"] = row

        def broken(prompt, payload):
            return {"results": respond(prompt, payload)["results"][:8]}

        with checkpoints.scope("resume", {"x": 1}):
            job = checkpoints.current.get()
            measure(lambda c: batched(c, job, distinct),
                    lambda p, pl: broken(p, pl) if len(pl["statements"]) == 12 else {"results": []})
            rows["resume after 8 of 12 answered"], _ = measure(lambda c: batched(c, job, distinct))

        plan, d = fixture(17, "mini")
        sources = review.source_evidence(plan, d)[1]
        texts = {"1.1": plan["body"][0][2][1][1]}
        requests = {"1.1": {"section": "Habitat", "problems": ["Too vague."]}}

        async def fidelity(call):
            for _ in range(3):
                await pr._unfaithful(call, texts, requests, sources, "Synthetic groves")

        with checkpoints.scope("fidelity", {"x": 1}):
            rows["same repaired paragraph checked 3 times"], _ = measure(fidelity)

        async def shared(call):
            with entailment.scope(on):
                await asyncio.gather(*(entailment.judge(list(texts.values()), sources, call, "t") for _ in range(3)))

        rows["same claim judged by 3 concurrent callers"], _ = measure(shared)

        keys = [f"{i}.1" for i in range(16)]
        payload = dict(blocks={k: "text" for k in keys}, findings=[], mustRemove={}, affectedSections={})
        row, out = measure(lambda c: review._chunked_repair(c, payload),
                           lambda p, pl: {"changes": {k: "fixed" for k in pl["blocks"]}})
        row["coverage"] = f"{len(out['changes'])}/16"
        rows["chunked repair of 16 blocks"] = row

        clock = Clock(lambda p, pl: "")

        async def hydrate(doi, topic=""):
            return await clock.call("hydrate", {})

        pending = [(f"Title {i}", f"10.1234/{i % 4}", f"https://doi.org/10.1234/{i % 4}") for i in range(6)]
        with patch.object(research, "hydrate_passage", hydrate):
            asyncio.run(clock.run(research._recover_short_abstracts("grove", ["grove"], pending, [])))
        rows["hydrate 6 short abstracts, 4 unique"] = clock.row()
    print(json.dumps(dict(synthetic=True, secondsPerRound=SECONDS_PER_ROUND, rows=rows), indent=1))


if __name__ == "__main__":
    main()
