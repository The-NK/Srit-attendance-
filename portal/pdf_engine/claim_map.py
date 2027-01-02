"""An explicit map from each claim of a report to the evidence it depends on.

The map is derived from the plan, its signed evidence and its review record, so it adds no
state to the pipeline. Claim and dependency IDs come from content alone: moving a section or
renumbering a figure or citation keeps them. Each claim records the verifiers that consumed
its dependencies and a digest of the exact content and evidence that was approved.
"""

import hashlib
import json
import re

from portal.claim_checks import sentences
from . import consistency_guards, entailment, evidence

_CITE = re.compile(r"\s*\[\d+(?:\s*,\s*\d+)*\]")
_POINTER = re.compile(r"\b(Figure|Fig\.|Table)\s?\d+(?:\.\d+)?", re.I)
_ASSUMED = re.compile(r"\b(?:assum(?:e|es|ed|ing|ption|ptions)|suppose|let us take)\b", re.I)
_ILLUSTRATIVE = re.compile(r"\b(?:illustrative|hypothetical|for example|worked example|for instance)\b", re.I)
_PROPOSED = re.compile(r"\b(?:propos(?:e|ed|es|al)|would be|will be (?:measured|collected|tested|conducted|"
                       r"recorded|sampled)|planned (?:study|experiment|test))\b", re.I)


def _id(prefix, *parts):
    blob = json.dumps(parts, sort_keys=True, ensure_ascii=False, default=str)
    return prefix + hashlib.sha256(blob.encode("utf8")).hexdigest()[:12]


def _stable(text):
    return " ".join(_POINTER.sub(r"\1 #", _CITE.sub("", str(text))).casefold().split())


def _source_id(source):
    return _id("S", str(source.get("doi") or source.get("url") or source.get("title") or "").casefold())


def _figures(text):
    return {v for v in consistency_guards._figures(text) if v > 10 or v != int(v)}


def build(plan, d, review=None):
    """{"claims": {id: row}, "dependencies": {id: row}} for the current content of the plan."""
    from . import analysis_chain
    from .independent_review import citation_numbers, source_evidence

    contract, sources, analysis = source_evidence(plan, d)
    review = review if review is not None else plan.get("independentReview") or {}
    notes = str(d.get("notes") or "")
    supplied = _figures(notes)
    computed = _figures(analysis_chain.evidence_text(analysis)) if analysis else set()
    reviewed = {}
    for section in (review.get("sections") or {}).values():
        for c in section.get("claims") or []:
            reviewed.setdefault(str(c.get("block")), []).append(c)

    claims, deps = {}, {}

    def dep(ident, kind, content, **extra):
        deps.setdefault(ident, dict(kind=kind, digest=_id("H", content), **extra))
        return ident

    def walk():
        figure = 0
        for g, chapter, blocks in evidence.blocks(plan):
            for j, b in enumerate(blocks):
                if not b or b[0] not in ("p", "fig", "table", "eq"):
                    continue
                key, text = f"{g}.{j}", evidence.block_text(b)
                label = ""
                if b[0] == "fig" and g:
                    figure += 1
                    label = f"Figure {figure}"
                for part in sentences(text) if b[0] == "p" else [text]:
                    uses, checks = [], []
                    for n in dict.fromkeys(citation_numbers(part, sources)):
                        src = sources.get(n)
                        if not src:
                            continue
                        uses.append(dep(_source_id(src), "source", [src.get(k) for k in (
                            "title", "authors", "year", "evidenceScope", "passage", "metadataStatus")],
                            citation=n, scope=src.get("evidenceScope") or ""))
                        verdict = entailment.verdict(part, src)
                        if verdict:
                            checks.append(dict(verifier="entailment", ok=bool(verdict.get("ok")),
                                               quote=verdict.get("quote", "")))
                    mine = _figures(part)
                    if mine & supplied:
                        uses.append(dep(_id("U", notes), "supplied", notes))
                        checks.append(dict(verifier="provenance", ok=True))
                    if mine & computed:
                        uses.append(dep(_id("A", contract.get("analysisSpec")), "computed",
                                        contract.get("analysisSpec")))
                        checks.append(dict(verifier="analysis_chain", ok=True))
                    for pattern, kind in ((_ASSUMED, "assumption"), (_ILLUSTRATIVE, "illustrative"),
                                          (_PROPOSED, "proposed")):
                        if not uses and pattern.search(part):
                            uses.append(dep(_id("D", kind, _stable(part)), kind, _stable(part)))
                    for c in reviewed.get(key, []):
                        said = _stable(c.get("claim") or "")
                        if said and (said in _stable(part) or _stable(part) in said):
                            checks.append(dict(verifier="independent_review", ok=bool(c.get("supported", True)),
                                               basis=c.get("basis")))
                            if not uses:
                                uses.append(dep(_id("D", c.get("basis"), said), str(c.get("basis")), said))
                    if not uses:
                        continue
                    content = [b[1], b[3] if len(b) > 3 else None] if b[0] == "fig" else None
                    ident = base = _id("C", b[0], _stable(part), content)
                    k = 1
                    while ident in claims:
                        k += 1
                        ident = f"{base}.{k}"
                    claims[ident] = dict(
                        location=key, section=chapter, label=label, text=part[:500], dependsOn=uses,
                        verifiers=checks, approval=_id("V", _stable(part), content, sorted(
                            deps[u]["digest"] for u in uses)))

    record = review.get("citationVerdicts")
    if record and not entailment.active():
        with entailment.replay(contract, record):
            walk()
    else:
        walk()
    return dict(claims=claims, dependencies=deps)


def dependents(mapping, dependency):
    """Claims that rest on one dependency."""
    return [c for c, row in mapping["claims"].items() if dependency in row["dependsOn"]]


def invalidated(before, after):
    """Claims of the newer map whose earlier approval no longer covers them."""
    old = before["claims"]
    return [c for c, row in after["claims"].items() if (old.get(c) or {}).get("approval") != row["approval"]]
