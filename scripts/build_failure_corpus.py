"""Collect every captured V15 failure into one compact replay corpus.

Usage: python scripts/build_failure_corpus.py [live_capture_dir ...]

Sources: failed attempts, recorded run failures, blocking findings in archived review histories,
unresolved reviews in saved checkpoints and, optionally, live capture folders holding
logical.jsonl. Only report text and reviewer output are kept.
"""

import gzip
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from portal.pdf_engine import checkpoints, independent_review as review  # noqa: E402

DOCS = ROOT / "docs" / "live-verification-v15"
OUT = ROOT / "tests" / "fixtures" / "v15_failure_corpus.json.gz"
BLOCKING = ("critical", "major")


def load(path):
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8") as handle:
        return json.load(handle)


def unpack(value):
    if isinstance(value, list) and len(value) == 2 and isinstance(value[0], str):
        try:
            return checkpoints.unpack(value[1])
        except Exception:
            return None
    return value


class Corpus:
    def __init__(self):
        self.failures, self.findings, self.rounds, self.plans, self.seen = [], [], [], [], set()

    def once(self, *parts):
        mark = hashlib.sha256(json.dumps(parts, sort_keys=True, default=str).encode()).hexdigest()
        new = mark not in self.seen
        self.seen.add(mark)
        return new

    def failure(self, origin, case, status, error):
        detail = error
        code = ""
        if isinstance(error, str):
            hit = re.match(r"HTTP (\d+): (.*)", error, re.S)
            if hit:
                status = status or int(hit[1])
                try:
                    error = json.loads(hit[2])
                except ValueError:
                    detail = hit[2]
        if isinstance(error, dict):
            inner = error.get("error") if isinstance(error.get("error"), dict) else {}
            detail, code = inner.get("message") or error.get("detail") or "", inner.get("code") or ""
        detail = " ".join(str(detail or "").split())
        if detail and self.once("failure", origin, case, detail):
            self.failures.append(dict(origin=origin, case=case, status=status, code=code, message=detail[:1500]))

    def finding(self, origin, kind, f, inventory=None):
        if not isinstance(f, dict) or f.get("severity") not in BLOCKING or not f.get("message"):
            return
        row = {k: f.get(k) for k in ("sectionId", "page", "section", "block", "category", "severity", "message", "evidence")}
        row["category"] = str(row["category"] or "other")
        row["evidence"] = str(row["evidence"] or "")
        if not self.once("finding", row["category"], row["message"], row["evidence"]):
            return
        content = None
        for section in (inventory or {}).values():
            if row["block"] in section["blocks"]:
                content = section["blocks"][row["block"]]
                row["section"], row["sectionId"] = section["section"], section["id"]
                row["chapter"] = section.get("chapter") or section["section"]
        self.findings.append(dict(origin=origin, kind=kind, finding=row, content=content))

    def history(self, origin, kind, record, inventory=None):
        for h in record.get("history") or []:
            for f in (h.get("findings") or []) if isinstance(h, dict) else []:
                self.finding(origin, kind, f, inventory)
        for f in record.get("findings") or []:
            self.finding(origin, kind, f, inventory)


def kind_of(plan):
    return (plan.get("generatedFor") or {}).get("kind") or (plan.get("evidenceContract") or {}).get("kind") or "caseStudy"


def inventory(plan):
    try:
        return review.sections(plan, kind_of(plan))
    except Exception:
        return {}


def live(corpus, folder):
    metrics = load(folder / "metrics.json")
    kind, origin = metrics["kind"], folder.name
    if metrics.get("error"):
        corpus.failure(origin, origin, metrics.get("status"), metrics["error"])
    rounds = []
    for line in (folder / "logical.jsonl").read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        if not isinstance(row.get("out"), dict):
            continue
        payload = json.loads(row["payload"]) if isinstance(row["payload"], str) else row["payload"]
        if row.get("stage") != "review":
            checks(corpus, origin, kind, row, payload)
            continue
        inv = {s["id"]: dict(s, chapter=s["section"]) for s in payload.get("context") or []}
        index = {}
        for sid, s in payload["sections"].items():
            inv[sid] = {k: s[k] for k in ("id", "page", "section", "chapter", "blocks", "codeBlocks") if k in s}
            index.update({k: v for k, v in (s.get("statementIndex") or {}).items()})
        found = []
        for sid, answer in (row["out"].get("reviews") or {}).items():
            if sid not in inv or not isinstance(answer, dict):
                continue
            for f in answer.get("findings") or []:
                if not isinstance(f, dict) or f.get("severity") not in BLOCKING:
                    continue
                proof = str(f.get("evidence") or "")
                hit = index.get(proof) or {}
                block = str(hit.get("block") or f.get("block") or next(iter(inv[sid]["blocks"])))
                if block not in inv[sid]["blocks"]:
                    block = next(iter(inv[sid]["blocks"]))
                item = review._finding(inv[sid], block, f.get("category") or "other", f["severity"],
                                       f.get("message") or "", hit.get("text") or proof)
                found.append(item)
                corpus.finding(origin, kind, item, inv)
        rounds.append(dict(inventory=inv, read=sorted(payload["sections"]), findings=found))
    corpus.rounds.append(dict(origin=origin, kind=kind, rounds=rounds))
    response = load(folder / "response.json") if (folder / "response.json").exists() else {}
    plan = response.get("reportPlan")
    if plan:
        contract = plan.get("evidenceContract") or {}
        corpus.plans.append(dict(origin=origin, kind=kind, title=plan.get("title"), body=plan.get("body"),
                                 abstract=plan.get("abstract") or [], refs=plan.get("refs") or [],
                                 ledger=contract.get("researchLedger") or []))


def checks(corpus, origin, kind, row, payload):
    """Defects from the per-paragraph and whole-report checks of a live run."""
    out = row["out"]
    if row.get("stage") == "substance-review":
        body = {b["block"]: b for b in payload.get("report") or []}
        for f in out.get("defects") or []:
            b = body.get(str(f.get("block")))
            if b:
                section = dict(id="s" + b["block"], page=None, section=b["section"], blocks={b["block"]: b["content"]})
                category = {"repetition": "repetition", "empty": "incoherent paragraph", "diagram": "diagram"}.get(
                    f.get("kind"), "technical error")
                corpus.finding(origin, kind, review._finding(section, b["block"], category, "major", f.get("reason"),
                                                             f.get("evidence") or ""), {section["id"]: section})
        return
    if row.get("stage") not in ("technical-check", "coherence-check"):
        return
    texts = {str(s["id"]): s["text"] for s in payload.get("statements") or []}
    for r in out.get("results") or []:
        text = texts.get(str(r.get("id")))
        if r.get("correct") is not False or not text or not r.get("reason"):
            continue
        heading = "Captured paragraph"
        hit = re.match(r"Heading: (.*)\n", text)
        if hit:
            heading = hit[1]
            text = text.split("Paragraph: ", 1)[-1].split("\nSources:")[0]
        key = str(r["id"]) if re.fullmatch(r"\d+\.\d+", str(r["id"])) else "1.0"
        section = dict(id="s" + key, page=None, section=heading, blocks={key: text})
        category = "technical error" if row["stage"] == "technical-check" else "incoherent paragraph"
        corpus.finding(origin, kind, review._finding(section, key, category, "major", r["reason"],
                                                     r.get("evidence") or text), {section["id"]: section})


def main():
    corpus = Corpus()
    for a in load(DOCS / "attempts.json"):
        if a.get("error") or (a.get("status") or 200) >= 400:
            corpus.failure(a.get("run"), a.get("case"), a.get("status"), a.get("error"))
    for path in sorted(DOCS.rglob("*failures*")):
        if path.is_file():
            for case, error in load(path).items():
                corpus.failure(path.relative_to(DOCS).as_posix(), case, None, error)
    for path in sorted(DOCS.rglob("*-response.json.gz")):
        record = load(path)
        origin, case = path.parent.name, path.name.removesuffix("-response.json.gz")
        response = record.get("response") or {}
        if (record.get("status") or 200) >= 400:
            corpus.failure(origin, case, record.get("status"), response)
        plan = response.get("reportPlan") if isinstance(response, dict) else None
        if plan and isinstance(plan.get("independentReview"), dict):
            corpus.history(f"{origin}/{case}", kind_of(plan), plan["independentReview"], inventory(plan))
    for path in sorted(DOCS.rglob("checkpoints/*.json.gz")):
        outputs = load(path).get("outputs") or {}
        origin = path.relative_to(DOCS).as_posix()
        for name, value in outputs.items():
            if "unresolved" in name:
                record = unpack(value)
                if isinstance(record, dict):
                    plan = record.get("plan") or {}
                    corpus.history(origin, kind_of(plan), record, inventory(plan))
    for folder in sys.argv[1:]:
        live(corpus, Path(folder))
    data = dict(failures=corpus.failures, findings=corpus.findings, liveRounds=corpus.rounds, plans=corpus.plans)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    raw = json.dumps(data, ensure_ascii=False, sort_keys=True).encode("utf-8")
    OUT.write_bytes(gzip.compress(raw, 9, mtime=0))
    print({k: len(v) for k, v in data.items()}, len(raw), OUT.stat().st_size)


if __name__ == "__main__":
    main()
