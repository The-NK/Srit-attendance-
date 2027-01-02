"""Strict full-path replays for the other AI report sizes.

The author below serves the content of scripts/replay_content_sizes.py through the same closed-set
oracle as the 9-page control. Every style's PDF and DOCX pair is checked by the independent
inspectors of scripts/preflight_report_matrix.py, and every body page must reach 85% fill.
"""

import copy
import json
import re

from scripts import preflight_report_matrix as matrix
from scripts import replay_content as content
from scripts import replay_content_sizes as sizes
from scripts.replay_flow import Author, Flow, norm, sentences, words
from scripts.replay_scenarios import Run

_KEEP = re.compile(r"\d|\[|\b(?:Figure|Table|SDG)\b")


def _count(paras):
    return sum(words(p) for p in paras)


def fit(paras, target):
    """Drop trailing plain sentences, longest paragraph first, until the text is near `target`."""
    out = [list(p) for p in paras]
    while _count(out) > target:
        options = [p for p in out if len(p) > 2 and not _KEEP.search(p[-1])]
        if not options:
            break
        p = max(options, key=words)
        if _count(out) - words([p[-1]]) < target - words([p[-1]]) / 2:
            break
        p.pop()
    return out


class SizeAuthor(Author):
    def __init__(self, name, spec=None):
        super().__init__("size-" + name)
        self.name = name
        self.kind, self.pages = sizes.SIZES[name]
        self.spec = spec or content.sized(name)
        self.topic = self.spec["topic"]
        self.ledger = sizes.research(name)
        self.sections = copy.deepcopy(self.spec["sections"])
        self.accepted_specs = [self.spec["analysis"]]
        self.prose = {str(i): [s for p in sec["paras"] for s in p] for i, sec in enumerate(self.sections)}
        self.cited = {s: v for sec in self.sections for s, v in sec["cites"].items()}
        self.spare, self.extra = [], []
        self.slots = {}         # (page, index) -> section number
        self.owner = {}         # normalized sentence -> section number
        self.layout = []
        self.problems = []
        for i, sec in enumerate(self.sections):
            for s in self.prose[str(i)]:
                self.owner[norm(s)] = i
        self.summary = {k: sizes.paras(self.spec[k]) for k in ("abstract", "conclusion")}
        for p in self.summary["conclusion"]:
            for s in p:
                self.owner.setdefault(norm(s), "conclusion")
        self.reserve = {"conclusion": [s for p in self.summary["conclusion"] for s in p]}

    def learn(self, text):
        super().learn(text)
        super().learn(re.sub(r"\^\d+(?!\d)", "", text))

    def prepare(self):
        from portal.pdf_engine import analysis_chain, performance_recovery as pr

        for group in list(self.prose.values()) + [sum(v, []) for v in self.summary.values()]:
            for s in group:
                self.learn(s)
        solved = analysis_chain.solve(analysis_chain.with_sensitivity(self.spec["analysis"]))
        for p in solved["paragraphs"]:
            self.learn(p)
        series = analysis_chain.chart_series(solved)
        if series:
            self.learn(analysis_chain.chart_sentence(series))
        self.learn(pr._LIMIT)
        for n in range(1, 8):
            self.learn(f"Figure {n} shows the structure named in its caption.")

    # ------------------------------------------------------------ planning
    def on_plan(self, prompt, payload, n):
        if n:
            self.fail("missing", "plan rejected: " + prompt[-500:])
        rows = payload["sections"]
        got = [r["requirement"] for r in rows]
        want = [s["req"] for s in self.sections]
        if got != want:
            self.fail("wrong-scope", f"layout differs: {[(r['id'], r['requirement']) for r in rows]}")
        self.slots = {r["id"]: i for i, r in enumerate(rows)}
        uses = {}
        for _, (c, q) in self.cited.items():
            uses.setdefault(c, q)
        return dict(
            researchQuestion=self.spec["question"], objectives=self.spec["objectives"], method=self.spec["method"],
            sections=[dict(id=r["id"], heading=s["heading"], objective=s["objective"], example=s["example"],
                           sources=sorted({c for c, _ in s["cites"].values()}))
                      for r, s in zip(rows, self.sections)],
            sourceUse=[dict(citation=c, relevant=True, use=self.spec["uses"][c], quote=q)
                       for c, q in sorted(uses.items())],
            limitations=self.spec["limitations"], analysis=self.spec["analysis"], code=None)

    def on_range(self, prompt, payload, n):
        known = self.spec.get("ranges", {})
        out = []
        for row in payload["inputs"]:
            if row["symbol"] not in known:
                self.fail("missing", f"no accepted range declared for {row}")
            low, high, basis = known[row["symbol"]]
            out.append(dict(symbol=row["symbol"], low=low, high=high, basis=basis))
        return {"results": out}

    def on_outline(self, prompt, payload, n):
        if n:
            self.fail("missing", "outline rejected: " + prompt.split("REPAIR REQUIRED:")[-1][:400])
        out = dict(title=self.topic, spellingSuggestion="", chapter3=self.spec.get("chapter3", ""),
                   abstract=[" ".join(p) for p in self.summary["abstract"]],
                   conclusion=[" ".join(p) for p in self.summary["conclusion"]])
        if self.kind == "mini":
            out.update(units=self.spec["units"], table=self.spec["table"])
        return out

    def on_summary(self, prompt, payload, n):
        return dict(abstract=[" ".join(p) for p in self.summary["abstract"]],
                    conclusion=[" ".join(p) for p in self.summary["conclusion"]], table=self.spec["table"])

    # ------------------------------------------------------------ writing
    def on_writing(self, prompt, payload, n):
        pages = []
        for sp in payload["pages"]:
            if sp.get("repairNote"):
                self.problems.append(sp["repairNote"][:300])
                self.fail("missing", sp["repairNote"][:300])
            pid, reqs = sp["pageId"], sp["requirements"]
            secs = [self.sections[self.slots[f"{pid}.{i}"]] for i in range(len(reqs))]
            self.layout.append({k: v for k, v in sp.items()})
            scale = self.spec.get("scale", {}).get(pid, 1.0)
            written = [dict(heading=s["heading"], paragraphs=[
                " ".join(p) for p in fit(s["paras"], sp["sectionWords"][i] * scale * s["scale"])])
                for i, s in enumerate(secs)]
            page = dict(pageId=pid, sections=written, nodes=[], caption="")
            if sp.get("draw"):
                fig = next((s["figure"] for s in secs if s["figure"]), None)
                if not fig:
                    self.fail("missing", f"page {pid} needs a {sp['diagramType']} figure")
                page.update(copy.deepcopy(fig))
            if sp.get("includeTable") and not sp.get("serverAnalysisTable"):
                tbl = next((s["table"] for s in secs if s["table"]), None)
                if not tbl:
                    self.fail("missing", f"page {pid} needs a table")
                page["table"] = tbl
            pages.append(page)
        return {"pages": pages}

    def on_figure_repair(self, prompt, payload, n):
        self.fail("missing", f"figure rejected ({payload.get('requiredType')}): {payload.get('problem')}")

    def on_table_repair(self, prompt, payload, n):
        self.fail("missing", f"table rejected: {payload.get('tableError')} {payload.get('requirements')}")

    def _owner(self, text):
        for s in sentences(text):
            hit = self.owner.get(norm(s))
            if hit is not None:
                return hit
        flat = norm(text)
        return next((i for k, i in self.owner.items() if k in flat), None)

    def _grow(self, text, low, high):
        """Append unused authored sentences of the same section."""
        text, added = list(text), []
        used = norm(" ".join(text))
        pool = []
        for j, para in enumerate(text):
            i = self._owner(para)
            if i is None:
                continue
            for s in self.reserve.get(i) or self.prose[str(i)]:
                if norm(s) not in used and not _KEEP.search(s) and all(s != x for _, x in pool):
                    pool.append((j, s))
        for j, s in pool:
            if words(added) >= low:
                break
            if words(added + [s]) <= high:
                added.append(s)
                text[j] += " " + s
        return text

    def on_expand(self, prompt, payload, n):
        out = []
        for row in payload["pages"]:
            text = list(row["paragraphs"])
            low, high = (int(x) for x in re.findall(r"\d+", str(row.get("addWords") or row["targetWords"]))[:2])
            if "addWords" not in row:
                low, high = low - words(text), high - words(text)
            out.append({"page": row["page"], "paragraphs": self._grow(text, low, high)})
        return {"pages": out}

    def on_condense(self, prompt, payload, n):
        text = list(payload["paragraphs"])
        total = words(text)
        if "Expand" in prompt[:120]:
            return {"paragraphs": self._grow(text, int(total * 0.2), max(60, int(total * 0.4)))}
        goal = int(re.search(r"about (\d+) words", prompt)[1])
        parts = [sentences(t) for t in text]
        while _count(parts) > goal:
            options = [p for p in parts if len(p) > 1 and not _KEEP.search(p[-1])]
            if not options:
                break
            max(options, key=words).pop()
        return {"paragraphs": [" ".join(p) for p in parts]}

    def on_balance(self, prompt, payload, n):
        out = {}
        for k, v in payload["blocks"].items():
            text = v if isinstance(v, str) else json.dumps(v)
            grown = self._grow([text], 1, 60)[0]
            if grown == text:
                self.fail("missing", f"no spare sentence to balance {k}: {text[:200]}")
            out[k] = grown[len(text):].strip()
        return {"additions": out}


class SizeRun(Run):
    def __init__(self, client, other, author):
        self.client, self.other, self.author = client, other, author
        author.prepare()
        spec = author.spec
        self.flow = Flow(client, author, author.ledger, topic=author.topic, course=spec["course"],
                         branch=spec["branch"], pages=author.pages, kind=author.kind,
                         form={"sdgs": spec.get("sdgs", ["9"])})
        self.record = dict(case=author.case, steps={}, seconds=0.0)

    def why(self):
        return super().why() + " " + json.dumps(self.author.rejections[:3], default=str)[:1500]


def inspect(run, styles=matrix.STYLES):
    """Download and inspect each style's pair. Returns (run dict for the matrix, per-style findings)."""
    import pymupdf

    a, body = run.author, run.flow.body
    files, issues = matrix.download(run.client, body, styles)
    plan, fields = body["reportPlan"], matrix.render_fields(run.flow.did)
    seed = json.loads((matrix.ROOT / "data/SRIT_Template_Seed.json").read_text(encoding="utf-8"))
    found = {}
    for style, (pdf, docx) in files.items():
        p = matrix.inspect_pdf(pdf, plan, a.kind, a.pages, style, 0, fields, seed)
        with pymupdf.open(stream=pdf, filetype="pdf") as doc:
            text = "\n".join(page.get_text() for page in doc)
        w = matrix.inspect_docx(docx, plan, a.kind, a.pages, style, 0, fields, seed, text)
        fills = {r["page"]: r.get("fill", 0) for r in p["pages"] if r["body"]}
        strict = dict(plan=plan, evidence="strict-replay")
        mapped, facts = matrix.claim_map_issues(strict, pdf, docx), matrix.claim_map_facts(strict)["claimMap"]
        found[style] = dict(pages=len(p["pages"]), minFill=min(fills.values(), default=0), fills=fills,
                            issues=p["issues"] + w["issues"] + matrix.check_plan(plan, a.kind) + mapped,
                            docx=w["facts"], claimMap=facts)
    return dict(plan=plan, files=files, issues=issues, fields=fields), found


def generate(run):
    """Submit once and require a clean first-pass publication."""
    run.submit(includeAll=True)
    plan = run.ok()
    a = run.author
    assert not a.rejections, run.why()
    assert not run.flow.network, "network access attempted"
    got = {s["symbol"]: s["value"] for s in plan["academicPlan"]["analysis"]["steps"]}
    for symbol, want in a.spec["expect"].items():
        assert abs(got[symbol] - want) <= 1e-3 * max(1, abs(want)), (symbol, got[symbol], want)
    text = norm(" ".join(b[1] for b in matrix.all_blocks(plan) if b[0] == "p"))
    used = {c for b in matrix.all_blocks(plan) if b[0] == "p" for c in matrix.citations(b[1])}
    assert used == {e["citation"] for e in a.ledger["entries"]}, f"sources cited: {sorted(used)}"
    lost = [s for s in a.cited if norm(s) not in text]
    assert not lost, f"cited sentences dropped: {lost}"
    return plan


def matrix_run(client, name, styles=matrix.STYLES):
    """One strict replay in the form scripts/preflight_report_matrix.py inspects."""
    with SizeRun(client, None, SizeAuthor(name)) as r:
        plan = generate(r)
        files, issues = matrix.download(client, r.flow.body, styles)
        return dict(plan=plan, files=files, issues=issues, fields=matrix.render_fields(r.flow.did),
                    seconds=r.flow.elapsed, evidence="strict-replay", source="size-" + name,
                    calls=len(r.author.calls))


def scenario(name):
    def run(client, other=None):
        with SizeRun(client, other, SizeAuthor(name)) as r:
            generate(r)
            data, found = inspect(r)
            assert not data["issues"] and set(found) == set(matrix.STYLES), data["issues"]
            r.record["styles"] = {s: {k: v for k, v in f.items() if k != "fills"} for s, f in found.items()}
            for style, f in found.items():
                assert f["pages"] == r.author.pages and not f["issues"], (style, f["issues"])
                low = {p: v for p, v in f["fills"].items() if v < matrix.SPARSE_TARGET}
                assert not low, f"{style}: body pages below 85%: {low}"
            r.flow.download(r.other)
            r.step(1, f"{r.author.kind} {r.author.pages} pages published in {len(found)} styles")
            return r.done()
    return run


SCENARIOS = {"size-" + name: scenario(name) for name in sizes.SIZES}
