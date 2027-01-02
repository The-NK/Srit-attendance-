"""V9 structural/semantic checks. Deterministic safeguards, not a truth oracle."""

import re, math
import json
from difflib import SequenceMatcher
from typing import Any

_CIT = re.compile(r"\[\s*\d+(?:\s*,\s*\d+)*\s*\]")
_ID = re.compile(
    r"\b(?:section|block|stage|checkpoint|check|step|audit)\s+\d+(?:[.\-]\d+){1,4}\b",
    re.I,
)
_SENT = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9])")
_WORD = re.compile(r"[\w’'-]+", re.UNICODE)


def sentence_key(s):
    s = _CIT.sub("", str(s))
    s = _ID.sub(lambda m: m.group(0).split()[0] + " ID", s)
    return " ".join(_WORD.findall(s.casefold()))


def similarity(a, b):
    if a == b:
        return 1.0
    if re.findall(r"\d+(?:\.\d+)?", a) != re.findall(r"\d+(?:\.\d+)?", b):
        return 0.0
    if not a or not b:
        return 0.0
    A = set(a.split())
    B = set(b.split())
    if len(A & B) / max(1, len(A | B)) < 0.72:
        return 0.0
    return SequenceMatcher(None, a, b, autojunk=False).ratio()


def repetition_issues(plan):
    """Ignore mechanical section/citation identifiers, but do not erase real numbers."""
    seen = []
    hits = []
    paragraphs = set()
    for i, entry in enumerate(plan.get("body", []), 1):
        if len(entry) < 3:
            continue
        for b in entry[2]:
            if b[0] != "p":
                continue
            pkey = sentence_key(b[1])
            if len(pkey.split()) >= 14 and pkey in paragraphs:
                return [f"Duplicate paragraph in body section {i}."]
            paragraphs.add(pkey)
            for sent in _SENT.split(" ".join(str(b[1]).split())):
                key = sentence_key(sent)
                if len(key.split()) < 14:
                    continue
                for prior_page, prior in seen:
                    if similarity(key, prior) >= 0.9:
                        hits.append(
                            f"Near-duplicate prose in body sections {prior_page} and {i}: {sent[:90]}"
                        )
                        break
                seen.append((i, key))
    # A single repeated sentence can be a deliberate recap; repeated filler or
    # same-section duplicate paragraphs is not acceptable.
    if len(hits) >= 3:
        return hits[:3]
    return []


def table_reuse_issues(plan):
    titles = set()
    sigs = {}
    blocks = list(plan.get("abstract") or [])
    for entry in plan.get("body", []):
        blocks.extend(entry[2])
    for b in blocks:
        if b[0] != "table" or len(b) < 2:
            continue
        rows = b[1]
        if len(rows) < 3:
            continue
        title = str(b[3] if len(b) > 3 else "").casefold().strip()
        # Only strip appended mechanical numbers from the first textual label
        # when every row uses the same suffix. Retain numerical measurement columns.
        raw = [str(row[0]) for row in rows[1:]]
        suffix = [re.search(r"\s+(\d+)$", x) for x in raw]
        mechanical = bool(
            suffix and all(suffix) and len({m.group(1) for m in suffix}) == 1
        )

        def norm_cell(v):
            return " ".join(str(v).casefold().split())

        data = tuple(
            tuple(
                norm_cell(
                    re.sub(r"\s+\d+$", "", str(v)) if col == 0 and mechanical else v
                )
                for col, v in enumerate(row)
            )
            for row in rows[1:]
        )
        if data in sigs:
            return [f"Duplicate table data: {sigs[data]} and {title}"]
        sigs[data] = title
        if title in titles and title:
            return [f"Duplicate table title: {title}"]
        titles.add(title)
    return []


def caption_type(caption):
    s = str(caption).casefold()
    if re.search(r"\b(?:entity[- ]relationship|er diagram|erd)\b", s):
        return "er"
    if re.search(
        r"\b(?:bar chart|histogram|latency (?:across|comparison)|comparison of query latency|quantitative comparison|storage size by)\b",
        s,
    ):
        return "bar"
    return None


def figure_contract(expected_type, block):
    if not isinstance(block, (list, tuple)) or len(block) < 3 or block[0] != "fig":
        raise ValueError("Invalid figure block.")
    actual = str(block[1])
    c = caption_type(block[2])
    if expected_type and actual != expected_type:
        raise ValueError(
            f"Figure contract: required {expected_type}, renderer received {actual}. Regenerate figure data."
        )
    if c and c != actual:
        raise ValueError(
            f"Figure caption promises {c}, but the rendered graphic is {actual}."
        )
    if actual in ("er", "bar", "line", "state") and (len(block) < 4 or not isinstance(block[3], dict)):
        raise ValueError("Structured figure payload is missing.")
    data = block[3] if len(block) > 3 else None
    if actual == "flow":
        if (
            not isinstance(data, (list, tuple))
            or not 3 <= len(data) <= 5
            or len(set(map(str.casefold, data))) != len(data)
        ):
            raise ValueError("Provide distinct flow labels.")
        if all(
            re.fullmatch(
                r"(?:stage|step)?\s*\d*\s*(?:input|model|check|output|process|setup|analysis|results?)?",
                x,
                re.I,
            )
            for x in data
        ):
            raise ValueError(
                "Generic stages cannot stand in for a subject-specific diagram."
            )
    if re.search(r"\b(?:partial|transitive)\s+rem\b", str(data), re.I):
        raise ValueError("Complete the truncated dependency label.")
    if actual == "compare" and (
        not isinstance(data, dict)
        or any(
            not data.get(side + "Title")
            or not 2 <= len(data.get(side + "Points", [])) <= 4
            for side in ("left", "right")
        )
    ):
        raise ValueError("Incomplete comparison figure.")
    if actual == "architecture" and isinstance(data, dict) and "nodes" in data:
        from .academic import graph
        graph(data)
    elif actual == "architecture" and (
        not isinstance(data, dict)
        or not 3 <= len(data.get("blocks", [])) <= 4
        or not data.get("feedback")
    ):
        raise ValueError("Incomplete architecture figure.")
    if actual == "bar":
        bars = block[3].get("bars", [])
        if (
            not 3 <= len(bars) <= 6
            or any(len(b) != 2 or not math.isfinite(float(b[1])) for b in bars)
            or len({b[0].casefold() for b in bars}) != len(bars)
            or type(data.get("highlight", 0)) is not int
            or not 0 <= data.get("highlight", 0) < len(bars)
        ):
            raise ValueError("Bar chart requires complete finite values.")
    if actual == "line":
        pts = block[3].get("points", [])
        if (
            not 3 <= len(pts) <= 8
            or any(len(pt) != 2 or not str(pt[0]).strip() or not math.isfinite(float(pt[1])) for pt in pts)
            or len({str(pt[0]).strip().casefold() for pt in pts}) != len(pts)
        ):
            raise ValueError("Line chart requires three to eight distinct finite points.")
    if actual == "state":
        states = block[3].get("states", [])
        trs = block[3].get("transitions", [])
        if (
            not isinstance(states, list)
            or not 2 <= len(states) <= 4
            or not isinstance(trs, list)
            or not trs
            or any(not isinstance(st, dict) or not str(st.get("name", "")).strip() for st in states)
        ):
            raise ValueError("State diagram requires two to four named states and explicit transitions.")
        if len({str(st["name"]).strip().casefold() for st in states}) != len(states):
            raise ValueError("Duplicate state names in state diagram.")
        for tr in trs:
            if not isinstance(tr, dict):
                raise ValueError("Invalid state transition.")
            a, b = tr.get("from"), tr.get("to")
            if (
                type(a) is not int
                or type(b) is not int
                or not (0 <= a < len(states) and 0 <= b < len(states))
                or not str(tr.get("label", "")).strip()
            ):
                raise ValueError("State transitions require valid endpoints and non-empty labels.")
    if actual == "er":
        ents = block[3].get("entities", [])
        rels = block[3].get("relationships", [])
        if (
            not isinstance(rels, list)
            or not isinstance(ents, list)
            or not 2 <= len(ents) <= 6
            or not rels
            or any(
                not isinstance(e, dict)
                or not e.get("name")
                or not re.search(r"\b(?:PK|primary key)\b", e.get("keys", ""), re.I)
                for e in ents
            )
        ):
            raise ValueError(
                "ER diagram requires two to six entities with primary keys and explicit relationships."
            )
        n_ent = len(ents)
        seen = set()
        for edge in rels:
            if not isinstance(edge, dict):
                raise ValueError("Invalid relationship.")
            a, b = edge.get("from"), edge.get("to")
            if (
                type(a) is not int
                or type(b) is not int
                or a == b
                or not (0 <= a < n_ent and 0 <= b < n_ent)
                or edge.get("cardinality") not in ("1:N", "N:1", "1:1", "N:M")
                or frozenset((a, b)) in seen
            ):
                raise ValueError(
                    "ER relationships must connect distinct valid entities with explicit cardinalities."
                )
            seen.add(frozenset((a, b)))
        if len({e["name"].casefold() for e in ents}) != n_ent:
            raise ValueError("Duplicate ER entities.")
    return block


_PERF = re.compile(
    r"\b(?:latency|throughput|cache hit(?: rate)?|response time|query time|execution time|validation time|join operation|query operation|transactions per second)\b",
    re.I,
)
_QUANTITY = re.compile(
    r"(?<![\w.])([+-]?\d+(?:,\d{3})*(?:\.\d+)?)\s*(ms|milliseconds?|seconds?|s|%|percent|tps|transactions/s)(?![\w])",
    re.I,
)


def _unit(unit):
    u = str(unit).casefold().strip()
    return {
        "millisecond": "ms",
        "milliseconds": "ms",
        "second": "s",
        "seconds": "s",
        "percent": "%",
        "transactions/s": "tps",
    }.get(u, u)


def _evidence_supported(record, value, unit):
    if not isinstance(record, dict):
        return False
    try:
        if float(record.get("value")) != value or _unit(record.get("unit")) != _unit(
            unit
        ):
            return False
    except (TypeError, ValueError):
        return False
    basis = str(record.get("basis", "")).lower()
    if basis == "measured":
        return all(
            len(str(record.get(k, ""))) >= 8
            for k in ("method", "dataset", "result_artifact")
        )
    if basis == "cited":
        return bool(
            re.fullmatch(r"\[\d+\]", str(record.get("citation", "")).strip())
        ) and str(record.get("url", "")).startswith("https://")
    if basis in ("computed", "illustrative"):
        # Structural evidence: integration must independently execute the derivation.
        return (
            len(str(record.get("inputs", ""))) > 8
            and len(str(record.get("derivation", ""))) > 8
        )
    return False


class PerformanceEvidenceError(ValueError):
    """The claim is local to one sentence or cell, never to a global number."""

    def __init__(self, message, locations):
        self.locations = locations
        super().__init__("Semantic quality gate: " + message)

    @property
    def location(self):
        group, block, item, column = next(iter(self.locations))
        section = f"body section {group}" if group else "the abstract"
        where = f"sentence {item + 1}" if column is None else f"row {item + 1}, column {column + 1}"
        return f"{section}, block {block + 1}, {where}"


def performance_parts(text):
    """Keep the separators so an accepted adjacent sentence is never rewritten."""
    from .provenance import claim_parts

    return claim_parts(text)


def performance_metrics(text):
    """Canonical metric names for local checks. Full entailment still runs downstream."""
    aliases = {"transactions per second": "throughput", "cache hit": "cache hit rate"}
    return {aliases.get(m[0].casefold(), m[0].casefold()) for m in _PERF.finditer(text)}


def performance_claim_issues(plan, *, locations=None):
    """Require traceable metadata on numerical performance claims.
    Proof records must still be independently verified; matching metadata isn't proof.
    """
    records = plan.get("numericEvidence") or []
    if not isinstance(records, list):
        return ["Malformed numericEvidence list."]
    from . import evidence
    from .provenance import equivalent_quantity, number as prov_number, quantities as prov_quantities, unit as prov_unit

    contract = evidence.active.get() or evidence.trusted(plan.get("evidenceContract"))
    ledger = (contract.get("researchLedger") or []) if isinstance(contract, dict) else []
    groups = [plan.get("abstract", [])] + [
        blocks for _, _, blocks in plan.get("body", [])
    ]
    sources = [b[3] for group in groups for b in group if b[0] == "ref" and len(b) > 3]
    if not sources:
        sources = [
            (re.findall(r"https://\S+", ref) or [""])[-1]
            for ref in plan.get("refs", [])
        ]

    first_person_measure = re.compile(
        r"\b(?:we|our|i|the students?)\b.{0,60}"
        r"\b(?:measured|observed|recorded|benchmark(?:ed)?|conducted|performed)\b",
        re.I,
    )

    checked_lines = None

    def checked_calculation(sentence):
        nonlocal checked_lines
        if (
            not contract or not contract.get("analysisSpec") or sentence.count("=") < 2
            or first_person_measure.search(sentence)
            or re.search(r"\b(?:observed|measured|recorded|benchmarked)\b", sentence, re.I)
        ):
            return False
        if checked_lines is None:
            from .analysis_chain import solve

            # Match only the exact worked step recomputed from the active server contract.
            # Neither a repeated number nor a client-supplied analysis result is proof.
            solved = solve(contract["analysisSpec"])
            paragraphs = solved.get("paragraphs") or []
            checked_lines = set()
            if solved.get("type") == "chain" and len(paragraphs) > 1:
                checked_lines = {" ".join(line.split()) for line in performance_parts(paragraphs[1])[::2]}
        return " ".join(sentence.split()) in checked_lines

    checked_paragraphs = None

    def checked_paragraph(text):
        """True for a whole paragraph recomputed from the server contract, such as its assumptions.

        Independent review requires these paragraphs verbatim, so rejecting one here would
        make every analysis of latency or hit rate unpublishable. Only the complete paragraph
        qualifies: a detached sentence loses the illustrative label that justifies it.
        """
        nonlocal checked_paragraphs
        if not contract or not contract.get("analysisSpec") or not _PERF.search(text):
            return False
        if checked_paragraphs is None:
            from .analysis_chain import solve
            from .display_consistency import display_notation
            from .planner import clean_soft

            solved = solve(contract["analysisSpec"])
            checked_paragraphs = set()
            if solved.get("type") == "chain":
                for line in solved.get("paragraphs") or []:
                    for form in (line, clean_soft(line, line)):
                        checked_paragraphs.add(" ".join(display_notation(str(form)).split()))
        if not checked_paragraphs:
            return False
        from .display_consistency import display_notation

        return " ".join(display_notation(text).split()) in checked_paragraphs

    def _ledger_supported(sentence: str, value_str: str, raw_unit: str) -> bool:
        if not ledger or not sources or first_person_measure.search(sentence):
            return False
        pair = (prov_number(value_str), prov_unit(raw_unit))
        for group_cites in re.findall(r"\[(\d+(?:\s*,\s*\d+)*)\]", sentence):
            for n in map(int, re.findall(r"\d+", group_cites)):
                if not 1 <= n <= len(sources):
                    continue
                for entry in ledger:
                    if (
                        entry.get("citation") != n
                        or not entry.get("url")
                        or entry.get("url") != sources[n - 1]
                        or entry.get("metadataStatus") != "verified"
                        or entry.get("periodMismatch")
                    ):
                        continue
                    # A matching number elsewhere in the passage is insufficient.
                    # Bind to the same metric in a single sentence or table-like clause.
                    wanted = performance_metrics(sentence)
                    for line in performance_parts(str(entry.get("passage") or ""))[::2]:
                        for clause in re.split(r"[;|]", line):
                            if not wanted or not wanted.issubset(performance_metrics(clause)):
                                continue
                            available = prov_quantities(clause)
                            if pair in available or equivalent_quantity(pair, available):
                                return True
        return False

    def chunks():
        for gi, group in enumerate(groups):
            for bi, block in enumerate(group):
                if block[0] == "p":
                    verified = checked_paragraph(str(block[1]))
                    for si, sentence in enumerate(performance_parts(str(block[1]))[::2]):
                        if verified and not (
                            first_person_measure.search(sentence)
                            or re.search(r"\b(?:observed|measured|recorded|benchmarked)\b", sentence, re.I)
                        ):
                            continue
                        yield (gi, bi, si, None), sentence
                elif block[0] == "table" and block[1]:
                    for col, head in enumerate(block[1][0]):
                        if not _PERF.search(str(head)):
                            continue
                        unit = re.search(r"\((ms|seconds?|s|%|tps)\)", str(head), re.I)
                        for ri, row in enumerate(block[1][1:], 1):
                            if col >= len(row):
                                continue
                            cites = " ".join(_CIT.findall(" ".join(map(str, row))))
                            # Citation numbers are not observed quantities.
                            cell = _CIT.sub("", str(row[col]))
                            if unit and not _QUANTITY.search(cell):
                                cell = re.sub(r"(\d+(?:,\d{3})*(?:\.\d+)?)", r"\1 " + unit[1], cell)
                            yield (gi, bi, ri, col), f"{head} {cell} {cites}"

    err = []
    for location, sentence in chunks():
        metric = _PERF.search(sentence)
        if not metric or checked_calculation(sentence):
            continue
        markers = {int(x) for group in _CIT.findall(sentence) for x in re.findall(r"\d+", group)}
        for m in _QUANTITY.finditer(sentence):
            value, unit = float(m[1].replace(",", "")), m[2]

            def locally_supported(record):
                if not _evidence_supported(record, value, unit):
                    return False
                if str(record.get("basis", "")).lower() == "cited":
                    number = int(str(record["citation"]).strip()[1:-1])
                    return (
                        not first_person_measure.search(sentence)
                        and number in markers and 1 <= number <= len(sources)
                        and sources[number - 1] == record.get("url")
                        and _ledger_supported(sentence, m[1], unit)
                    )
                return True

            if any(locally_supported(r) for r in records) or _ledger_supported(sentence, m[1], unit):
                continue
            if locations is not None:
                locations.setdefault(location, set()).add((prov_number(m[1]), prov_unit(unit)))
            err.append(f"Unsupported performance quantity {m[1]} {unit}: supply independently verified evidence.")
    return list(dict.fromkeys(err))[:6]


def check_performance(plan):
    locations = {}
    errors = performance_claim_issues(plan, locations=locations)
    if errors:
        if locations:
            raise PerformanceEvidenceError(errors[0], locations)
        raise ValueError(errors[0])


def semantic_issues(plan, *, strict=False):
    errors = repetition_issues(plan) + table_reuse_issues(plan)
    if strict:
        check_performance(plan)
    else:
        errors += performance_claim_issues(plan)
    from .calculations import check_worked_tables, check_domain_claims

    try:
        check_worked_tables(plan)
        check_domain_claims(plan)
    except (ValueError, ArithmeticError, TypeError, IndexError) as exc:
        errors.append(str(exc))
    seen = set()
    for entry in plan.get("body", []):
        for b in entry[2]:
            if b[0] == "fig":
                try:
                    figure_contract(None, b)
                    if len(b) > 3 and b[3]:

                        sig = json.dumps([b[1], b[3]], sort_keys=True)
                        if sig in seen:
                            errors.append("Duplicate figure payload.")
                        seen.add(sig)
                    if b[1] == "bar":
                        from .provenance import check_chart, unit as canonical_unit

                        prose = " ".join(x[1] for x in entry[2] if x[0] == "p")
                        chart = b[3]
                        check_chart(chart, prose, prose)
                        chart_u = canonical_unit(str(chart["unit"]))
                        evidence_pool = list(plan.get("numericEvidence") or []) + list(
                            plan.get("quantitySources") or []
                        )

                        def _matches_bar(rec, target_val):
                            if not isinstance(rec, dict):
                                return False
                            try:
                                return (
                                    canonical_unit(str(rec.get("unit", ""))) == chart_u
                                    and math.isclose(float(rec["value"]), float(target_val), rel_tol=1e-9, abs_tol=1e-9)
                                )
                            except (TypeError, ValueError, KeyError):
                                return False

                        if not all(
                            any(_matches_bar(r, v) for r in evidence_pool)
                            for _, v in chart["bars"]
                        ):
                            errors.append(
                                "Bar chart requires evidence for every plotted quantity."
                            )
                    if b[1] == "line":
                        from .provenance import unit as canonical_unit

                        chart = b[3]
                        if (
                            chart.get("basis") not in ("illustrative", "computed", "cited")
                            or len(str(chart.get("dataExplanation", ""))) < 20
                        ):
                            errors.append("Line chart needs an explicit basis and derivation.")
                        else:
                            chart_u = canonical_unit(str(chart.get("unit", "")))
                            evidence_pool = list(plan.get("numericEvidence") or []) + list(
                                plan.get("quantitySources") or []
                            )

                            def _matches_pt(rec, target_val):
                                if not isinstance(rec, dict):
                                    return False
                                try:
                                    return (
                                        (not chart_u or canonical_unit(str(rec.get("unit", ""))) == chart_u)
                                        and math.isclose(float(rec["value"]), float(target_val), rel_tol=1e-9, abs_tol=1e-9)
                                    )
                                except (TypeError, ValueError, KeyError):
                                    return False

                            if not all(
                                any(_matches_pt(r, v) for r in evidence_pool)
                                for _, v in chart["points"]
                            ):
                                errors.append(
                                    "Line chart requires evidence for every plotted quantity."
                                )

                except (ValueError, TypeError, KeyError, AttributeError) as e:
                    errors.append(str(e))
    return errors


def validate_semantics(plan):
    errors = semantic_issues(plan, strict=True)
    if errors:
        raise ValueError("Semantic quality gate: " + errors[0])
    return plan
