"""Measure how often the preflight guards fire on previously accepted reports.

Usage: python scripts/audit_preflight_guards.py [docx-or-dir ...]
Every hit on accepted content is counted as a false positive.
"""

import collections
import glob
import gzip
import json
import re
import sys
import zipfile
from pathlib import Path
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from portal.claim_checks import sentences  # noqa: E402
from portal.pdf_engine import (analysis_chain, bibliography, claim_guards as cg, consistency_guards as kg,  # noqa: E402
                               diagram_semantics as ds, entailment, evidence, polarity_guards,
                               relation_guards as rg)

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def accepted_plans():
    for f in sorted(glob.glob(str(ROOT / "docs/live-verification-v15/run*/*-response.json.gz"))):
        rec = json.load(gzip.open(f, "rt", encoding="utf8"))
        plan = (rec.get("response") or {}).get("reportPlan")
        if plan and (plan.get("independentReview") or {}).get("status") == "passed":
            yield Path(f).parent.name + "/" + Path(f).name, plan


def docx_plan(path):
    """A rough plan rebuilt from a rendered report."""
    root = ElementTree.fromstring(zipfile.ZipFile(path).read("word/document.xml"))
    text = lambda e: "".join(t.text or "" for t in e.iter(W + "t")).strip()  # noqa: E731
    body, figs = [["Front", "", []]], 0
    for el in root.find(W + "body"):
        if el.tag == W + "tbl":
            rows = [[text(c) for c in r.iter(W + "tc")] for r in el.iter(W + "tr")]
            body[-1][2].append(["table", rows, [], ""])
        elif el.tag == W + "p":
            t = text(el)
            style = el.find(f"{W}pPr/{W}pStyle")
            style = style.get(W + "val") if style is not None else ""
            cap = re.match(r"(?:Figure|Fig\.)\s?\d+[.:]\s*(.*)", t)
            if cap:
                figs += 1
                body[-1][2].append(["fig", "rendered", cap[1], []])
            elif t and re.match(r"Heading ?1", style, re.I):
                body.append([t, "", []])
            elif t and re.match(r"Heading", style, re.I):
                body[-1][2].append(["h", t])
            elif t:
                body[-1][2].append(["p", t])
    return dict(title=Path(path).stem, body=body)


def _mutations(claim, quote, src):
    """Single-defect variants of an accepted claim, to show what the guards catch on real wording."""
    flip = {"increases": "decreases", "increased": "decreased", "increase": "decrease", "reduces": "increases",
            "reduced": "increased", "reduce": "increase", "decreased": "increased", "decreases": "increases"}
    m = re.search(r"\b(" + "|".join(flip) + r")\b", claim)
    if m and not cg._TWIST.search(claim):
        mutated = claim[:m.start()] + flip[m[1]] + claim[m.end():]
        yield "direction", mutated, lambda c: cg.reversed_direction(c, quote)
        if (cg._DOWN if flip[m[1]].startswith("inc") else cg._UP).search(quote):
            yield "direction stated in quote", mutated, lambda c: cg.reversed_direction(c, quote)
    m = re.search(r"\b(is|are|was|were|can|has|have)\s+(?=[a-z])", claim)
    if m and not polarity_guards._ANY_NEG.search(claim):
        yield "negation", claim[:m.end()] + "not " + claim[m.end():], lambda c: cg.flipped_negation(c, quote)
    for y in cg._YEAR.finditer(claim):
        if y[1] in str(src.get("passage")):
            yield "year", claim.replace(y[1], str(int(y[1]) - 7)), lambda c: cg.changed_year(c, src)
            break
    m = re.search(r"(\d)\s?%", claim)
    if m and "%" in quote:
        yield "points", claim[:m.start()] + m[1] + " percentage points" + claim[m.end():], \
            lambda c: cg.quantity_conflict(c, quote)
    for q in cg.quantities(claim):
        if q["unit"] and not q["compound"]:
            other = "kg" if q["unit"][0] != "mass" else "km"
            yield "unit", re.sub(rf"({re.escape(q['raw'])}\s?){re.escape(q['unit_name'])}", rf"\g<1>{other}",
                                 claim, count=1), lambda c: cg.quantity_conflict(c, quote)
            break
    m = re.search(r"\b(may|might|could)\s+", claim)
    if m:
        yield "certainty", claim[:m.start()] + "definitely " + claim[m.end():], \
            lambda c: cg.inflated_certainty(c, quote)
    # The mutants above often alter something the quote never states. These alter the quote's own words.
    first = (sentences(quote) or [""])[0]
    m = re.search(r"\b(is|are|was|were|can|has|have)\s+(?=[a-z])", first)
    if m and not polarity_guards._ANY_NEG.search(quote) and len(first.split()) >= 6:
        yield "negation of quoted sentence", first[:m.end()] + "not " + first[m.end():], \
            lambda c: cg.flipped_negation(c, quote)
    m = re.search(r"\b(" + "|".join(flip) + r")\b", first)
    if m and not cg._TWIST.search(quote):
        yield "direction of quoted sentence", first[:m.start()] + flip[m[1]] + first[m.end():], \
            lambda c: cg.reversed_direction(c, quote)
    swaps = {"children": "adults", "adults": "children", "women": "men", "men": "women", "rural": "urban",
             "urban": "rural", "mice": "humans", "rats": "humans", "India": "Brazil", "China": "Kenya"}
    for word, other in swaps.items():
        if re.search(rf"\b{word}\b", claim) and re.search(rf"\b{word}\b", quote):
            yield "population", re.sub(rf"\b{word}\b", other, claim), \
                lambda c: rg.swapped_population(c, quote, src.get("passage") or quote)
            break
    for a, b, at, bt, verb, _ in rg._causes(rg._clean(first)):
        if verb in first.casefold() and at.strip() and bt.strip():
            yield "causality", f"{bt.strip()} causes {at.strip()}.", \
                lambda c: rg.reversed_cause(c, quote, src.get("passage") or quote)
            break
    cmp_flip = {"higher": "lower", "lower": "higher", "greater": "lower", "faster": "slower", "better": "worse",
                "more": "less", "larger": "smaller", "smaller": "larger"}
    m = re.search(r"\b(" + "|".join(cmp_flip) + r")\b(?=[^.;]{0,40}\bthan\b)", first)
    if m:
        yield "comparator", first[:m.start()] + cmp_flip[m[1]] + first[m.end():], \
            lambda c: rg.reversed_comparison(c, quote, src.get("passage") or quote)


def judged_pairs(path):
    """(claim, quote, supported) from a recorded logical.jsonl of entailment calls."""
    for line in Path(path).read_text("utf8").splitlines():
        row = json.loads(line)
        if row.get("stage") != "entailment-check":
            continue
        load = lambda v: json.loads(v) if isinstance(v, str) else v  # noqa: E731
        try:
            payload, out = load(row.get("payload")), load(row.get("out"))
        except ValueError:
            continue
        claims = {c["id"]: c for c in payload.get("claims") or []}
        for r in (out or {}).get("results") or [] if isinstance(out, dict) else []:
            c = claims.get(str(r.get("id")))
            if not c:
                continue
            parts = list(payload["sources"][c["source"]]["sentences"].values())
            if r.get("supported"):
                quote = entailment._window(parts, r.get("evidence") or [], c["claim"])
            else:  # A refused claim names no evidence; use the closest sentence.
                quote = max(parts, key=lambda p: len(cg._stems(p) & cg._stems(c["claim"])), default="")
            if quote:
                yield c["claim"], quote, bool(r.get("supported"))


def main(extra):
    n, hits = collections.Counter(), collections.defaultdict(list)

    def hit(rule, where, what):
        hits[rule].append(f"{where}: {what}")

    seen = set()
    for name, plan in accepted_plans():
        n["plans"] += 1
        con = plan.get("evidenceContract") or {}
        ledger = {str(e.get("citation")): e for e in con.get("researchLedger") or []}
        spec = con.get("analysisSpec")
        try:
            analysis = analysis_chain.solve(spec) if spec else None
        except Exception:
            analysis = None
        d = dict(plan.get("generatedFor") or {})
        # Exercise the proposed-work and student-data rules on every plan, whatever its request was.
        for _, cat, msg, ev in kg.scan(plan, d, analysis):
            hit(cat, name, f"{msg} << {ev[:160]}")
        forced = dict(d, notes="This is a proposed experiment. Count was 99999.")
        for _, cat, msg, ev in kg.scan(plan, forced, None):
            if cat in ("proposed work", "unsupported claim"):
                hit("forced " + cat, name, f"{msg} << {ev[:160]}")
        for _, _, bl in evidence.blocks(plan):
            prose = " ".join(str(b[1]) for b in bl if b and b[0] == "p")
            for b in bl:
                if b[0] == "p":
                    for s in sentences(b[1]):
                        n["sentences"] += 1
                        n["change statements"] += bool(kg._CHANGE.search(s))
                        n["certain statements"] += bool(cg.certainty(s))
                elif b[0] == "table":
                    n["tables"] += 1
                    n["tables with total"] += bool(b[1] and kg._TOTAL.match(str(b[1][-1][0]).strip()))
                elif b[0] == "fig" and len(b) > 3:
                    n["figures"] += 1
                    for msg, _ in ds._caption_findings(b[1], b[3], b[2]):
                        if "but edge" in msg:
                            hit("caption path", name, msg)
                    view = ds._view(b[1], b[3]) if b[1] == "architecture" else None
                    if view:
                        n["graphs"] += 1
                        for msg in ds._contradicted_edges(view, view["edges"], prose):
                            hit("edge vs prose", name, msg)
        works = list(ledger.values())
        for i, a in enumerate(works):
            for b in works[i + 1:]:
                n["reference pairs"] += 1
                if bibliography._distinct_editions(a, b, bibliography.words(a.get("title")),
                                                   bibliography.words(b.get("title"))):
                    real = bibliography._distinct_editions
                    bibliography._distinct_editions = lambda *x: False
                    try:
                        if bibliography.same_work(a, b):
                            hit("edition split", name, f"{a.get('title')} | {b.get('title')}")
                    finally:
                        bibliography._distinct_editions = real
        for sec in ((plan.get("independentReview") or {}).get("sections") or {}).values():
            for c in sec.get("claims") or []:
                src = ledger.get(str(c.get("citation")))
                if c.get("basis") != "published" or not c.get("supported") or not c.get("quote") \
                        or not entailment._eligible(src) or entailment._relations(src):
                    continue
                pair = (c["claim"], c["quote"])
                if pair in seen:
                    continue
                seen.add(pair)
                n["cited claims"] += 1
                n["claims with figures"] += bool(re.search(r"\d", cg._clean(c["claim"])))
                for rule, mutated, check in _mutations(pair[0], pair[1], src):
                    n[f"mutants {rule}"] += 1
                    n[f"killed {rule}"] += bool(check(mutated))
                for rule, msg in (("quantity", cg.quantity_conflict(*pair)), ("year", cg.changed_year(pair[0], src)),
                                  ("direction", cg.reversed_direction(*pair)),
                                  ("certainty", cg.inflated_certainty(*pair)),
                                  ("negation", cg.flipped_negation(*pair)),
                                  ("relation", cg.relation_conflict(*pair, src))):
                    if msg:
                        hit(rule, name, f"{msg} << {pair[0][:200]} || {pair[1][:240]}")
    for item in extra:
        p = Path(item)
        if p.suffix == ".jsonl":
            for claim, quote, ok in judged_pairs(p):
                label = "live accepted" if ok else "live refused"
                n[label] += 1
                msg = cg.reversed_direction(claim, quote) or cg.flipped_negation(claim, quote)
                if msg:
                    hit(f"{label} polarity", p.parent.name, f"{msg} << {claim[:200]} || {quote[:240]}")
                msg = cg.inflated_certainty(claim, quote) or cg.relation_conflict(claim, quote, {"passage": quote})
                if msg:
                    hit(f"{label} relation", p.parent.name, f"{msg} << {claim[:200]} || {quote[:240]}")
                if ok:
                    for rule, mutated, check in _mutations(claim, quote, {}):
                        if rule in ("direction", "negation"):
                            n[f"live mutants {rule}"] += 1
                            n[f"live killed {rule}"] += bool(check(mutated))
            continue
        for f in sorted(p.glob("*.docx")) if p.is_dir() else [p]:
            plan = docx_plan(f)
            n["rendered reports"] += 1
            n["rendered blocks"] += sum(len(b[2]) for b in plan["body"])
            for _, cat, msg, ev in kg.scan(plan, dict(input=plan["title"]), {"type": "chain"}):
                hit("rendered " + cat, f.name, f"{msg} << {ev[:160]}")
    corpus = json.loads(gzip.decompress((ROOT / "tests/fixtures/v15_failure_corpus.json.gz").read_bytes()))
    for row in corpus["findings"]:
        text = row.get("content")
        if isinstance(text, str):
            n["corpus blocks"] += 1
            for s in sentences(text):
                msg = kg.zero_division(s) or kg.change_issue(s)
                if msg:
                    hit("corpus arithmetic (not accepted content)", row.get("origin"), f"{msg} << {s[:160]}")
    print(json.dumps(dict(n), indent=1))
    for rule, rows in hits.items():
        print(f"\n== {rule}: {len(rows)}")
        for r in rows[:25]:
            print(" -", r)
    if not hits:
        print("no hits")


if __name__ == "__main__":
    main(sys.argv[1:])
