"""An explicit map from each claim of a report to the evidence it depends on.

Claim and dependency IDs come from content: moving a section or renumbering a figure or
citation keeps them. Given the map of an earlier revision, a reworded claim keeps its ID too.
Each dependency records the verifiers that consumed it, and each claim carries a digest of the
exact content and evidence that was approved. `claim_tracker` stores and consumes the map
during review.
"""

import hashlib
import json
import re
from decimal import Decimal, InvalidOperation

from portal.claim_checks import concept_tokens, sentences
from . import entailment, evidence

_CITE = re.compile(r"\s*\[\d+(?:\s*,\s*\d+)*\]")
_POINTER = re.compile(r"\b(Figures?|Figs?\.|Tables?)\s?(\d{1,2}(?:\.\d+)?(?:\s*(?:,|and|&|or)\s*\d{1,2}(?![\d.]*\d))*)", re.I)
_SECTION = re.compile(r"\b(Section|Chapter)\s?\d+(?:\.\d+)*", re.I)
_ASSUMED = re.compile(r"\b(?:assum(?:e|es|ed|ing|ption|ptions)|suppose|let us take)\b", re.I)
_ILLUSTRATIVE = re.compile(r"\b(?:illustrative|hypothetical|for example|worked example|for instance)\b", re.I)
_PROPOSED = re.compile(r"\b(?:propos(?:e|ed|es|al)|would be|will be (?:measured|collected|tested|conducted|"
                       r"recorded|sampled)|planned (?:study|experiment|test))\b", re.I)
_PATTERNS = ((_ASSUMED, "assumption"), (_ILLUSTRATIVE, "illustrative"), (_PROPOSED, "proposed"))
_BASIS = {"illustrative": "illustrative", "proposed": "proposed", "scope": "proposed"}
_NUMBER = re.compile(r"(?<![\w.])(\d{1,3}(?:,\d{3})+|\d+)(\.\d+)?(?!\d)")
_SOURCE_FIELDS = ("title", "authors", "year", "evidenceScope", "passage", "metadataStatus", "limitation", "issues")


def _id(prefix, *parts):
    blob = json.dumps(parts, sort_keys=True, ensure_ascii=False, default=str)
    return prefix + hashlib.sha256(blob.encode("utf8")).hexdigest()[:12]


def _stable(text):
    text = _POINTER.sub(lambda m: m[1] + " #", _CITE.sub("", str(text)))
    return " ".join(_SECTION.sub(r"\1 #", text).casefold().split())


def _heading(text):
    return " ".join(re.sub(r"^\s*(?:chapter\s*)?[\d.]*\s*[:.-]?\s*", "", str(text), flags=re.I).casefold().split())


def _source_id(source):
    return _id("S", str(source.get("doi") or source.get("url") or source.get("title") or "").casefold())


def _number(value):
    try:
        out = Decimal(str(value).replace(",", ""))
    except InvalidOperation:
        return None
    return out if out.is_finite() else None


def _numbers(text):
    text = _SECTION.sub(" ", _POINTER.sub(" ", _CITE.sub(" ", str(text))))
    return {v for m in _NUMBER.finditer(text) if (v := _number(m[0])) is not None}


def _figures(text):
    return {v for v in _numbers(text) if v > 10 or v != int(v)}


def _words(text):
    return frozenset(t for t in concept_tokens(_stable(text)) if not t[0].isdigit())


def _overlap(a, b):
    shared = len(a & b)
    return shared, shared / min(len(a), len(b)) if a and b else 0.0


def _alike(a, b, least=3, share=0.6):
    shared, ratio = _overlap(a, b)
    return shared >= least and ratio >= share


def _strings(value):
    if isinstance(value, str):
        return [value] if value.strip() else []
    if isinstance(value, (list, tuple)):
        return [s for v in value for s in _strings(v)]
    return []


def _planned(plan):
    """Structured statements of the academic plan that a claim can rest on."""
    academic = plan.get("academicPlan") if isinstance(plan.get("academicPlan"), dict) else {}
    rows = []

    def add(kind, origin, slot, text, page=None, heading=""):
        if isinstance(text, str) and text.strip():
            rows.append(dict(kind=kind, origin=origin, slot=slot, text=text.strip(), page=page,
                             heading=_heading(heading), words=_words(text)))

    for i, text in enumerate(_strings(academic.get("assumptions"))):
        add("assumption", "academicPlan.assumptions", f"assumptions.{i}", text)
    add("proposed", "academicPlan.method", "method", academic.get("method"))
    add("proposed", "academicPlan.researchQuestion", "researchQuestion", academic.get("researchQuestion"))
    for text in _strings(academic.get("objectives")):
        add("proposed", "academicPlan.objectives", "objective:" + _stable(text), text)
    for row in academic.get("sections") or []:
        if isinstance(row, dict):
            where = (row.get("page"), row.get("heading") or "")
            slot = str(row.get("id", row.get("page")))
            add("illustrative", "academicPlan.sections.example", f"example:{slot}", row.get("example"), *where)
            add("proposed", "academicPlan.sections.objective", f"section:{slot}", row.get("objective"), *where)
            for i, text in enumerate(_strings(row.get("assumptions"))):
                add("assumption", "academicPlan.sections.assumptions", f"assumptions:{slot}.{i}", text, *where)
    return rows


def _ground(rows, kind, words, page, heading, explicit):
    """The planned statement a claim rests on, or None."""
    best, score = None, 0.0
    for row in rows:
        if row["kind"] != kind:
            continue
        local = row["page"] is None or row["page"] == page or (row["heading"] and row["heading"] == heading)
        shared, ratio = _overlap(words, row["words"])
        if row["page"] is not None and not local and not _alike(words, row["words"], 4, 0.75):
            continue
        fits = _alike(words, row["words"]) or (explicit and local and (
            shared >= 2 and ratio >= 0.3 or kind == "illustrative" and row["page"] is not None
            or row["slot"] == "method" or kind == "assumption" and shared >= 1))
        rank = ratio + (0.5 if row["page"] is not None and local else 0) + 0.01
        if fits and rank > score:
            best, score = row, rank
    return best


def _computations(spec, analysis):
    """[(slot, values, content, parents)] for each input and step of the verified analysis."""
    from . import analysis_chain

    if not analysis:
        return []
    if not isinstance(spec, dict) or analysis.get("type") != "chain":
        return [("whole", _figures(analysis_chain.evidence_text(analysis)), spec, [])]
    assumed = ["assumptions"] if spec.get("assumptions") else []
    out, known = [], {}
    for row in analysis.get("inputs") or []:
        slot = f"input:{row.get('symbol')}"
        known[str(row.get("symbol"))] = slot
        out.append((slot, _figures(f"{row.get('value'):g}" if isinstance(row.get("value"), float) else row.get("value")),
                    [row.get(k) for k in ("value", "unit", "meaning")], assumed))
    for row in analysis.get("steps") or []:
        slot = f"step:{row.get('symbol')}"
        parents = [known[s] for s in dict.fromkeys(re.findall(r"[A-Za-z]\w*", str(row.get("expression")))) if s in known]
        known[str(row.get("symbol"))] = slot
        shown = " ".join(str(r[-1]) for r in (analysis.get("table") or {}).get("rows", [])[1:]
                         if r and str(r[0]) == str(row.get("label")))
        out.append((slot, _figures(shown or row.get("value")),
                    [row.get(k) for k in ("expression", "unit", "label", "value")], assumed + parents))
    covered = set().union(*(o[1] for o in out)) if out else set()
    rest = _figures(analysis_chain.evidence_text(analysis)) - covered
    if rest or not out:
        out.append(("whole", rest, spec, assumed))
    return out


def _pointers(text):
    for m in _POINTER.finditer(str(text)):
        kind = "table" if m[1].lower().startswith("t") else "fig"
        for n in re.findall(r"\d+(?:\.\d+)?", m[2]):
            if n.isdigit():
                yield kind, int(n)


def _content(b):
    if b[0] == "fig":
        return [b[1], b[3] if len(b) > 3 else None]
    if b[0] == "table":
        return [b[1], b[3] if len(b) > 3 else None]
    return None


def build(plan, d, review=None, previous=None, checked=None):
    """{"claims": {id: row}, "dependencies": {id: row}} for the current content of the plan.

    ``previous`` lends its IDs to revised claims. ``checked`` is given inside a review run:
    {"failed": {block: [verifier]}, "protected": set, "sections": {block: sid}}.
    """
    from .independent_review import _summary_ids, citation_numbers, sections, source_evidence

    contract, sources, analysis = source_evidence(plan, d)
    review = review if review is not None else plan.get("independentReview") or {}
    spec = contract.get("analysisSpec")
    notes = str(d.get("notes") or "")
    supplied = _figures(notes)
    computations = _computations(spec, analysis)
    planned = _planned(plan)
    assumed = " ".join(_strings(spec.get("assumptions"))) if isinstance(spec, dict) else ""
    assumed_words = _words(assumed)
    records = [r for r in plan.get("numericEvidence") or [] if isinstance(r, dict)]
    origins = [r for r in plan.get("quantitySources") or [] if isinstance(r, dict)]
    reviewed = {}
    for section in (review.get("sections") or {}).values():
        for c in section.get("claims") or []:
            if isinstance(c, dict):
                reviewed.setdefault(str(c.get("block")), []).append(c)

    claims, deps = {}, {}

    def dep(ident, kind, content, **extra):
        row = deps.setdefault(ident, dict(kind=kind, digest=_id("H", content), consumedBy=[], **extra))
        return ident

    def consume(ident, verifier):
        if verifier not in deps[ident]["consumedBy"]:
            deps[ident]["consumedBy"].append(verifier)

    def source(n):
        src = sources[n]
        return dep(_source_id(src), "source", [src.get(k) for k in _SOURCE_FIELDS],
                   citation=n, scope=src.get("evidenceScope") or "", origin="researchLedger")

    def notes_dep():
        return dep(_id("U", "notes"), "supplied", notes, origin="notes")

    def assumption():
        return dep(_id("D", "analysisSpec.assumptions"), "assumption", assumed,
                   origin="analysisSpec.assumptions", text=assumed[:300])

    slots = {}
    for slot, _, content, parents in computations:
        above = [assumption() if p == "assumptions" else slots[p] for p in parents if p == "assumptions" or p in slots]
        slots[slot] = dep(_id("A", slot), "computed", content, origin=f"analysisSpec.{slot}", dependsOn=above)
        consume(slots[slot], "analysis_chain")

    def plan_dep(row):
        return dep(_id("D", row["slot"]), row["kind"], row["text"], origin=row["origin"], text=row["text"][:300])

    # Figures and tables are dependencies of the prose that points at them.
    groups = list(evidence.blocks(plan))
    targets, labels, count = {}, {}, {"fig": 0, "table": 0}
    for g, _, blocks in groups:
        for j, b in enumerate(blocks):
            if g and b and b[0] in count:
                count[b[0]] += 1
                key = f"{g}.{j}"
                labels[key] = f"{'Figure' if b[0] == 'fig' else 'Table'} {count[b[0]]}"
                targets[b[0], count[b[0]]] = (key, b)

    def figure(key, b):
        title = str(b[2] if b[0] == "fig" and len(b) > 2 else b[3] if len(b) > 3 else "")
        ident = _id("F", b[0], _stable(title) or _content(b))
        if ident in deps and deps[ident]["location"] != key:
            ident = _id("F", ident, _content(b))
        return dep(ident, "figure" if b[0] == "fig" else "table", [_stable(title), _content(b)],
                   location=key, label=labels[key], origin="block")

    inventory = sections(plan, d.get("kind")) if checked is not None else {}
    summaries = {k for sid in _summary_ids(inventory) for k in inventory[sid]["blocks"]} if inventory else set()
    stated = {}  # value -> the first body statement that introduced it
    if checked is not None:
        for g, _, blocks in groups:
            for j, b in enumerate(blocks):
                key = f"{g}.{j}"
                if g and b and b[0] == "p" and key not in summaries:
                    for part in sentences(b[1]):
                        for v in _figures(part):
                            if not (1900 <= v <= 2100 and v == int(v)):
                                stated.setdefault(v, (key, part))

    rows = []

    def walk():
        for g, chapter, blocks in groups:
            heading = _heading(chapter)
            for j, b in enumerate(blocks):
                if b and b[0] == "h":
                    heading = _heading(b[1])
                if not b or b[0] not in ("p", "fig", "table", "eq", "code"):
                    continue
                if b[0] == "code" and checked is None:
                    continue
                key, text = f"{g}.{j}", evidence.block_text(b)
                data = b[3] if b[0] == "fig" and len(b) > 3 and isinstance(b[3], dict) else {}
                parts = sentences(text) if b[0] == "p" else [text]
                for part in parts:
                    uses, checks, links = [], [], {}

                    def use(ident, verifier=None, **verdict):
                        if ident not in uses:
                            uses.append(ident)
                        if verifier:
                            consume(ident, verifier)
                            links.setdefault(ident, [])
                            if verifier not in links[ident]:
                                links[ident].append(verifier)
                            row = {"verifier": verifier, "ok": True, **verdict}
                            if row not in checks:
                                checks.append(row)

                    for n in dict.fromkeys(citation_numbers(part, sources)):
                        if n not in sources:
                            continue
                        ident = source(n)
                        verdict = entailment.verdict(part, sources[n])
                        if verdict:
                            use(ident, "entailment", ok=bool(verdict.get("ok")), quote=verdict.get("quote", ""))
                            if verdict.get("quote"):
                                consume(ident, "claim_guards")
                                links[ident].append("claim_guards")
                        else:
                            use(ident)
                    mine = _figures(part)
                    if mine & supplied:
                        use(notes_dep(), "provenance")
                    for slot, values, _, _ in computations:
                        if mine & values:
                            use(slots[slot], "analysis_chain")
                    for r in records:
                        if r.get("basis") == "computed" and _number(r.get("value")) in mine:
                            ident = dep(_id("N", r.get("label") or r.get("unit"), r.get("derivation")), "computed",
                                        [r.get(k) for k in ("value", "unit", "derivation")], origin="numericEvidence",
                                        dependsOn=[notes_dep()] if notes else [])
                            use(ident, "provenance")
                    if b[0] == "p":
                        for pointer in _pointers(part):
                            if pointer in targets:
                                use(figure(*targets[pointer]), "consistency_guards" if pointer[0] == "fig" else None)
                    words = _words(part)
                    said = [(c, _stable(c.get("claim") or "")) for c in reviewed.get(key, [])]
                    stable = _stable(part)
                    said = [(c, s) for c, s in said if s and (s in stable or stable in s or (
                        b[0] != "p" and len(parts) == 1 and checked is not None))]
                    bases = {str(c.get("basis")) for c, _ in said}

                    if assumed and b[0] == "p" and (_alike(words, assumed_words) or (
                            text in analysis["paragraphs"] and _ASSUMED.search(part)) or (
                            _ASSUMED.search(part) and not uses and _overlap(words, assumed_words)[0] >= 2)):
                        use(assumption(), "analysis_chain")
                    if data.get("basis") == "illustrative":
                        use(dep(_id("D", "chart", _stable(data.get("title"))), "illustrative",
                                data.get("dataExplanation"), origin="figure.dataExplanation"), "provenance")
                    elif data.get("basis") == "computed" and slots and not any(u in slots.values() for u in uses):
                        use(list(slots.values())[-1], "analysis_chain")
                    if b[0] == "code":
                        code = (plan.get("academicPlan") or {}).get("code") if isinstance(plan.get("academicPlan"), dict) else None
                        use(dep(_id("D", "code"), "illustrative", code or text,
                                origin="academicPlan.code" if code else "block"), "code_evidence")
                    if not uses and mine:
                        for r in origins:
                            if _number(r.get("value")) in mine and r.get("source") == "illustrative example":
                                use(dep(_id("Q", r.get("value"), r.get("unit")), "illustrative",
                                        [r.get("value"), r.get("unit")], origin="quantitySources"), "provenance")
                            elif _number(r.get("value")) in mine and r.get("source") == "draft notes" and notes:
                                use(notes_dep(), "provenance")
                    if b[0] == "p" and not any(deps[u]["kind"] in ("source", "supplied", "computed") for u in uses):
                        for pattern, kind in _PATTERNS:
                            if any(deps[u]["kind"] == kind for u in uses):
                                continue
                            explicit = bool(pattern.search(part)) or kind in {_BASIS.get(x) for x in bases}
                            row = _ground(planned, kind, words, g - 1, heading, explicit)
                            if row:
                                use(plan_dep(row))
                                break
                            if not uses and pattern.search(part):
                                use(dep(_id("D", kind, stable), kind, stable, origin="wording"))
                                break
                    if checked is not None and key in summaries and b[0] == "p" and not any(
                            deps[u]["kind"] in ("source", "supplied", "computed") for u in uses):
                        for v in sorted(mine):
                            if v in stated:
                                where, origin = stated[v]
                                use(dep(_id("R", str(v)), "restated", _stable(origin), location=where, origin="block"))
                    for c, s in said:
                        checks.append(dict(verifier="independent_review", ok=bool(c.get("supported", True)),
                                           basis=c.get("basis")))
                        cited = str(c.get("citation") or "").strip("[] ")
                        if cited in sources and c.get("basis") in ("published", "foundational"):
                            use(source(cited))
                        if not uses:
                            if c.get("basis") == "user-supplied" and notes:
                                use(notes_dep())
                            elif c.get("basis") == "computed" and slots:
                                use(list(slots.values())[-1])
                            else:
                                kind = _BASIS.get(str(c.get("basis")), str(c.get("basis")))
                                use(dep(_id("D", c.get("basis"), s), kind, s, origin="reviewer"))
                    if checked is not None and not uses and b[0] in ("fig", "table") and key in labels:
                        use(figure(key, b))
                    if not uses:
                        continue
                    if checked is not None:
                        failed = checked["failed"].get(key, ())
                        ran = ["deterministic"]
                        if key not in checked["protected"]:
                            ran.append("consistency_guards")
                            if b[0] == "p" and len(text.split()) >= 8:
                                ran.append("technical_check")
                        ran.append("independent_review")
                        for name in ran:
                            if not any(c["verifier"] == name for c in checks):
                                checks.append(dict(verifier=name, ok=name not in failed))
                        for u in uses:
                            for name in ran:
                                consume(u, name)
                                links.setdefault(u, [])
                                if name not in links[u]:
                                    links[u].append(name)
                    content = _content(b) if b[0] == "fig" else None
                    rows.append(dict(base=_id("C", b[0], stable, content), kind=b[0], location=key,
                                     section=chapter, label=labels.get(key, ""), text=part[:500], dependsOn=uses,
                                     verifiers=checks, consumedBy=links, stable=stable, content=content))

    record = review.get("citationVerdicts")
    if record and not entailment.active():
        with entailment.replay(contract, record):
            walk()
    else:
        walk()

    def closure(ident, seen=()):
        row = deps[ident]
        return [row["digest"]] + [h for p in row.get("dependsOn") or [] if p not in seen
                                  for h in closure(p, (*seen, ident))]

    for ident, row in zip(_identify(rows, previous), rows):
        stable, content = row.pop("stable"), row.pop("content")
        row["content"] = row.pop("base")
        row["approval"] = _id("V", stable, content, sorted(h for u in row["dependsOn"] for h in closure(u)))
        if checked is not None:
            row["sectionId"] = checked["sections"].get(row["location"], "")
            row["status"] = "open" if checked["failed"].get(row["location"]) or not all(
                c["ok"] for c in row["verifiers"]) else "approved"
        claims[ident] = row
    return dict(claims=claims, dependencies=deps)


def _identify(rows, previous):
    """IDs for the rows: unchanged content keeps its ID, then reworded content inherits one."""
    old = (previous or {}).get("claims") or {}
    ids = [None] * len(rows)
    free = {}
    for ident, row in old.items():
        free.setdefault(row.get("content", ident), []).append(ident)
    taken = set()
    for i, row in enumerate(rows):
        options = free.get(row["base"])
        if options:
            pick = next((o for o in options if old[o].get("location") == row["location"]), options[0])
            options.remove(pick)
            ids[i] = pick
            taken.add(pick)
    left = {o: _words(old[o].get("text")) for opts in free.values() for o in opts}
    if left:
        pairs = []
        for i, row in enumerate(rows):
            if ids[i]:
                continue
            mine = _words(row["text"])
            for o, theirs in left.items():
                prior = old[o]
                if prior.get("kind", row["kind"]) != row["kind"]:
                    continue
                here = prior.get("location") == row["location"]
                near = _heading(prior.get("section")) == _heading(row["section"])
                score = len(mine & theirs) / len(mine | theirs) if mine | theirs else 0
                if row["kind"] != "p" and here and near:
                    score = max(score, 0.5)
                if score >= (0.35 if here and near else 0.5 if near else 0.7):
                    pairs.append((-(score + 0.2 * here), i, o))
        for _, i, o in sorted(pairs):
            if ids[i] is None and o not in taken:
                ids[i] = o
                taken.add(o)
    for i, row in enumerate(rows):
        if ids[i] is None:
            ident, k = row["base"], 1
            while ident in taken or ident in left:
                k += 1
                ident = f"{row['base']}.{k}"
            ids[i] = ident
            taken.add(ident)
    return ids


def dependents(mapping, dependency):
    """Claims that rest on one dependency, directly or through another."""
    deps, hit, grew = mapping["dependencies"], {dependency}, True
    while grew:
        more = {k for k, row in deps.items() if k not in hit and hit & set(row.get("dependsOn") or [])}
        hit |= more
        grew = bool(more)
    return [c for c, row in mapping["claims"].items() if hit & set(row["dependsOn"])]


def invalidated(before, after):
    """Claims of the newer map whose earlier approval no longer covers them."""
    old = before["claims"]
    return [c for c, row in after["claims"].items() if (old.get(c) or {}).get("approval") != row["approval"]]


def changed(before, after):
    """Dependencies present in both maps whose content differs."""
    old = before["dependencies"]
    return [k for k, row in after["dependencies"].items() if k in old and old[k]["digest"] != row["digest"]]


def undermined(before, after):
    """Unchanged claims whose evidence changed or disappeared."""
    old = before["claims"]
    return [c for c, row in after["claims"].items() if c in old
            and old[c].get("content") == row.get("content") and old[c]["approval"] != row["approval"]]
